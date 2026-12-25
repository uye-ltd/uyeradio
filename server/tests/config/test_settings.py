import os
import re
from pathlib import Path
from typing import Annotated, Final

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.dependencies.config import get_config
from app.api.dependencies.database import get_database
from app.config import DatabaseSettings, Settings, load_settings
from app.config.settings import env_fields
from app.infra.db import Database
from app.main import create_app

ENV_EXAMPLE: Final[Path] = Path(__file__).parents[2] / ".env.example"


def add_probe(application: FastAPI) -> None:
    """Add a route that exposes the application's bound settings and database identity."""

    @application.get("/_probe")
    def probe(
        config: Annotated[Settings, Depends(get_config)],
        database: Annotated[Database, Depends(get_database)],
    ) -> dict[str, str]:
        return {"name": config.name, "database": str(id(database))}


def test_settings_use_code_defaults_and_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    defaults = load_settings()
    assert defaults.name == "uyeradio"
    assert defaults.log_level == "INFO"
    assert defaults.database == DatabaseSettings()
    assert defaults.allowed_hosts == ["localhost", "127.0.0.1"]

    monkeypatch.setenv("UYERADIO_NAME", "From environment")
    monkeypatch.setenv("UYERADIO_DATABASE__URL", "postgresql://app:hunter2@db:5432/uyeradio")
    monkeypatch.setenv("UYERADIO_DATABASE__POOL_SIZE", "9")
    configured = load_settings()

    assert configured.name == "From environment"
    assert configured.database.pool_size == 9
    assert configured.database.url is not None
    assert configured.database.url.get_secret_value().endswith("@db:5432/uyeradio")
    assert "hunter2" not in repr(configured)


def test_process_environment_overrides_dotenv(monkeypatch: pytest.MonkeyPatch) -> None:
    Path(".env").write_text("UYERADIO_NAME=From file\nUYERADIO_LOG_LEVEL=WARNING\n")
    monkeypatch.setenv("UYERADIO_NAME", "From process")

    settings = Settings()

    assert settings.name == "From process"
    assert settings.log_level == "WARNING"


def test_environment_derived_defaults() -> None:
    development = Settings()
    production = Settings(environment="production")

    assert development.resolved_log_format == "console"
    assert development.resolved_docs_enabled is True
    assert production.resolved_log_format == "json"
    assert production.resolved_docs_enabled is False
    assert Settings(environment="production", docs_enabled=True).resolved_docs_enabled is True


def test_settings_and_database_are_bound_per_application(settings: Settings) -> None:
    first = create_app(settings.model_copy(update={"name": "First"}))
    second = create_app(settings.model_copy(update={"name": "Second"}))
    add_probe(first)
    add_probe(second)

    with (
        TestClient(first, base_url="http://localhost") as first_client,
        TestClient(second, base_url="http://localhost") as second_client,
    ):
        first_probe = first_client.get("/_probe").json()
        second_probe = second_client.get("/_probe").json()

    assert first_probe["name"] == "First"
    assert second_probe["name"] == "Second"
    assert first_probe["database"] != second_probe["database"]
    assert not first.dependency_overrides
    assert not second.dependency_overrides


def test_lifespan_preserves_test_dependency_overrides(settings: Settings) -> None:
    application = create_app(settings)
    replacement = Settings(environment="test", name="Overridden")
    application.dependency_overrides[get_config] = lambda: replacement
    add_probe(application)

    with TestClient(application, base_url="http://localhost") as client:
        assert client.get("/_probe").json()["name"] == "Overridden"

    assert application.dependency_overrides[get_config]() is replacement


def test_env_example_documents_every_setting() -> None:
    documented = set(re.findall(r"^#? ?(UYERADIO_[A-Z_]+)=", ENV_EXAMPLE.read_text(), re.MULTILINE))
    settings = {name for name, _ in env_fields()}

    assert settings - documented == set(), "add new settings to .env.example"
    assert documented - settings == set(), "remove stale settings from .env.example"


def test_no_app_variables_leak_into_tests() -> None:
    assert not [name for name in os.environ if name.startswith("UYERADIO_")]


def test_every_setting_has_a_description() -> None:
    assert [name for name, field in env_fields() if not field.description] == []


def test_the_demo_user_is_refused_in_production() -> None:
    assert Settings().dev_user is None
    assert Settings(dev_user="demo").dev_user == "demo"

    with pytest.raises(ValueError, match="UYERADIO_DEV_USER"):
        Settings(environment="production", dev_user="demo")


def test_secrets_stay_out_of_reprs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UYERADIO_STREAM_SECRET", "hunter2")

    assert "hunter2" not in repr(load_settings())


def test_startup_errors_do_not_print_values() -> None:
    with pytest.raises(ValueError, match="UYERADIO_DEV_USER") as error:
        Settings(environment="production", dev_user="demo", stream_secret=SecretStr("hunter2"))

    assert "input_value" not in str(error.value)
    assert "demo" not in str(error.value)


def test_demo_audio_must_be_inside_the_music() -> None:
    inside = Path("/music/demo")
    assert Settings(demo_audio_dir=inside).demo_audio_dir == inside

    with pytest.raises(ValueError, match="UYERADIO_DEMO_AUDIO_DIR"):
        Settings(demo_audio_dir=Path("/srv/demo"))
