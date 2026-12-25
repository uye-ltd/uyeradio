from collections.abc import Iterator
from datetime import time
from pathlib import Path
from typing import Final, Literal, Self

from pydantic import BaseModel, Field, SecretStr, model_validator
from pydantic.fields import FieldInfo
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseModel):
    """Postgres connection for the runtime and for migrations."""

    url: SecretStr | None = Field(
        default=None,
        description=(
            "Runtime DSN of the app role, postgresql+asyncpg://user:password@host:port/db;"
            " the server does not start without it"
        ),
    )
    migration_url: SecretStr | None = Field(
        default=None,
        description=(
            "DSN of the owner role that runs migrations at startup,"
            " postgresql+psycopg://...; the runtime DSN when unset"
        ),
    )
    pool_size: int = Field(default=5, ge=1, description="Connections kept open in the runtime pool")
    max_overflow: int = Field(
        default=5,
        ge=0,
        description="Extra connections opened above pool_size under load",
    )


class BrokerSettings(BaseModel):
    """RabbitMQ shared with uyecast."""

    url: SecretStr | None = Field(
        default=None,
        min_length=1,
        description=(
            "AMQP URL of uyeradio's user, amqp://user:password@host:port/;"
            " nothing is exchanged with uyecast when unset"
        ),
    )


REALM_URL_PATTERN: Final[str] = r"^https?://[^\s?#]+[^\s?#/]$"
USERNAME_PATTERN: Final[str] = r"^[A-Za-z0-9][A-Za-z0-9_-]{1,31}$"


class KeycloakSettings(BaseModel):
    """Keycloak realm whose access tokens open the private API."""

    issuer: str = Field(
        pattern=REALM_URL_PATTERN,
        description="Public URL of the realm, equal to the `iss` claim",
    )
    internal_url: str = Field(
        pattern=REALM_URL_PATTERN,
        description="URL of the realm on the container network, for the signing keys",
    )
    audience: str = Field(
        default="uyeradio-api",
        min_length=1,
        description="Required member of the `aud` claim",
    )
    client_id: str = Field(
        default="uyeradio",
        min_length=1,
        description="Client that must have obtained the token (`azp`)",
    )
    timeout: float = Field(default=3.0, gt=0, description="Seconds to fetch the signing keys")


class ScheduleSettings(BaseModel):
    """Daily background jobs: playlist rebuild and cleanup."""

    enabled: bool = Field(default=True, description="Run the background jobs")
    daily_at: time = Field(
        default=time(4, 0),
        description="UTC time of the daily run; the jobs also run at startup",
    )


class Settings(BaseSettings):
    """Load application settings from the environment."""

    model_config = SettingsConfigDict(
        env_prefix="UYERADIO_",
        env_file=".env",
        env_nested_delimiter="__",
        extra="ignore",
        # A startup error must not print the values, which include secrets.
        hide_input_in_errors=True,
    )

    name: str = Field(default="uyeradio", description="OpenAPI title and telemetry service name")
    environment: Literal["development", "production", "test"] = Field(
        default="development",
        description="Deployment environment",
    )
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO",
        description="Root log level",
    )
    log_format: Literal["json", "console"] | None = Field(
        default=None,
        description="Log renderer; console in development and json otherwise",
    )
    docs_enabled: bool | None = Field(
        default=None,
        description="Serve /docs and /openapi.json; disabled in production",
    )
    cors_origins: list[str] = Field(
        default_factory=list,
        description="Browser origins allowed by CORS; empty disables CORS",
    )
    cors_allow_credentials: bool = Field(
        default=False,
        description="Allow cookies and credentials in CORS requests",
    )
    cors_allow_headers: list[str] = Field(
        default_factory=lambda: ["Authorization", "Content-Type", "X-Request-ID"],
        description="Request headers allowed by CORS",
    )
    allowed_hosts: list[str] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1"],
        description="Accepted Host headers; localhost is always allowed for probes",
    )
    otlp_endpoint: str | None = Field(
        default=None,
        description="OTLP/HTTP traces endpoint; tracing is off when unset",
    )
    database: DatabaseSettings = Field(
        default_factory=DatabaseSettings,
        description="Postgres database",
    )
    broker: BrokerSettings = Field(
        default_factory=BrokerSettings,
        description="RabbitMQ",
    )
    stream_secret: SecretStr | None = Field(
        default=None,
        min_length=1,
        description="Shared secret of the track webhook; every report is refused when unset",
    )
    music_dir: Path = Field(
        default=Path("/music"),
        description="Music directory, at the same path as in liquidsoap",
    )
    playlists_dir: Path = Field(
        default=Path("/playlists"),
        description="Directory of the generated files that liquidsoap reads",
    )
    data_dir: Path = Field(
        default=Path("data"),
        description="Writable directory of covers and the avatar library",
    )
    demo_audio_dir: Path | None = Field(
        default=None,
        description=(
            "Directory of mp3 files, inside the music directory, played for the tracks of the"
            " schedule; the schedule is not played when unset"
        ),
    )
    channels_file: Path = Field(
        default=Path("../channels/channels.json"),
        description="Default channel list, until uyecast sends one; required in production",
    )
    playlist_rules_file: Path | None = Field(
        default=None,
        description="Rules of the playlist generator; no playlist is generated when unset",
    )
    icecast_status_url: str | None = Field(
        default=None,
        description="Icecast status-json.xsl URL for listener metrics; off when unset",
    )
    keycloak: KeycloakSettings | None = Field(
        default=None,
        description="Keycloak realm; without it no access token is accepted",
    )
    schedule: ScheduleSettings = Field(
        default_factory=ScheduleSettings,
        description="Background jobs",
    )
    play_retention_days: int = Field(
        default=30,
        ge=1,
        description="Days a reported track stays available for saving",
    )
    dev_user: str | None = Field(
        default=None,
        pattern=USERNAME_PATTERN,
        description="Demo user of local /auth/ routes; refused in production",
    )

    @model_validator(mode="after")
    def refuse_dev_user_in_production(self) -> Self:
        """Never serve the passwordless demo login to the public."""
        if self.environment == "production" and self.dev_user is not None:
            raise ValueError("UYERADIO_DEV_USER must not be set in production")
        return self

    @model_validator(mode="after")
    def keep_demo_audio_in_the_music(self) -> Self:
        """Liquidsoap sees only the music directory, and reports from outside it are refused."""
        if self.demo_audio_dir and not self.demo_audio_dir.is_relative_to(self.music_dir):
            raise ValueError("UYERADIO_DEMO_AUDIO_DIR must be inside UYERADIO_MUSIC_DIR")
        return self

    @property
    def resolved_log_format(self) -> Literal["json", "console"]:
        """Select the explicit log format or the environment default."""
        if self.log_format is not None:
            return self.log_format
        return "console" if self.environment == "development" else "json"

    @property
    def resolved_docs_enabled(self) -> bool:
        """Select the explicit docs setting or the environment default."""
        if self.docs_enabled is not None:
            return self.docs_enabled
        return self.environment != "production"


def nested_model(field: FieldInfo) -> type[BaseModel] | None:
    """Return the settings model of an optional nested section, if the field is one."""
    for candidate in getattr(field.annotation, "__args__", (field.annotation,)):
        if isinstance(candidate, type) and issubclass(candidate, BaseModel):
            return candidate
    return None


def env_fields(
    model: type[BaseModel] = Settings,
    prefix: str = "UYERADIO_",
) -> Iterator[tuple[str, FieldInfo]]:
    """Yield every leaf setting with its environment variable name."""
    for name, field in model.model_fields.items():
        variable = f"{prefix}{name.upper()}"
        section = nested_model(field)
        if section is None:
            yield variable, field
        else:
            yield from env_fields(section, f"{variable}__")


def load_settings() -> Settings:
    """Load environment and .env settings for one application instance."""
    return Settings()
