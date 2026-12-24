import asyncio
import zlib
from pathlib import Path
from types import TracebackType
from typing import Final, Literal, Self, final

import structlog
from alembic import command
from alembic.config import Config
from sqlalchemy import TypeDecorator, make_url, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config.settings import DatabaseSettings
from app.core.metrics import STORAGE_AVAILABLE

MIGRATIONS: Final[Path] = Path(__file__).parent / "migrations"
RUNTIME_DRIVER: Final[str] = "postgresql+asyncpg"
MIGRATION_DRIVER: Final[str] = "postgresql+psycopg"

# Session-level advisory lock key that serializes `upgrade head` across starting processes.
MIGRATION_LOCK: Final[int] = zlib.crc32(b"uyeradio:alembic")

logger = structlog.get_logger()


def with_driver(url: str, driver: str) -> str:
    """Return a Postgres DSN with the SQLAlchemy driver replaced, password included."""
    return make_url(url).set(drivername=driver).render_as_string(hide_password=False)


def describe_url(url: str) -> str:
    """Render a DSN for logs, without its password."""
    return make_url(url).render_as_string(hide_password=True)


def alembic_config(url: str) -> Config:
    """Build an Alembic configuration for a database without reading alembic.ini."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))

    # ConfigParser interpolates `%`, which may appear in a URL-encoded password.
    config.set_main_option("sqlalchemy.url", with_driver(url, MIGRATION_DRIVER).replace("%", "%%"))

    return config


def render_item(type_: str, obj: object, _: object) -> str | Literal[False]:
    """Render custom column types by their implementation so revisions never import app code."""
    if type_ == "type" and isinstance(obj, TypeDecorator):
        return f"sa.{obj.impl_instance!r}"
    return False


def upgrade_database(url: str) -> None:
    """Apply every pending migration; concurrent callers wait on an advisory lock."""
    command.upgrade(alembic_config(url), "head")


@final
class Database:
    """Own the Postgres engine and session factory for one application lifespan."""

    def __init__(self, settings: DatabaseSettings) -> None:
        self._settings = settings
        self._engine: AsyncEngine | None = None
        self._sessions: async_sessionmaker[AsyncSession] | None = None

    @property
    def engine(self) -> AsyncEngine:
        """Return the open engine."""
        if self._engine is None:
            raise RuntimeError("Database is not open")
        return self._engine

    @property
    def sessions(self) -> async_sessionmaker[AsyncSession]:
        """Return the session factory of the open engine."""
        if self._sessions is None:
            raise RuntimeError("Database is not open")
        return self._sessions

    async def open(self) -> None:
        """Migrate the database to the latest revision as the owner and create the engine."""
        settings = self._settings
        if settings.url is None:
            raise RuntimeError("Set UYERADIO_DATABASE__URL to the Postgres DSN of the app role")
        url = settings.url.get_secret_value()
        migration = settings.migration_url.get_secret_value() if settings.migration_url else url

        await asyncio.to_thread(upgrade_database, migration)
        engine = create_async_engine(
            with_driver(url, RUNTIME_DRIVER),
            pool_size=settings.pool_size,
            max_overflow=settings.max_overflow,
            pool_pre_ping=True,
        )
        self._engine = engine
        self._sessions = async_sessionmaker(engine, expire_on_commit=False)
        logger.info("database_opened", url=describe_url(url))

    async def close(self) -> None:
        """Dispose of the engine and its connections."""
        if self._engine is not None:
            await self._engine.dispose()
        self._engine = None
        self._sessions = None

    async def check(self) -> bool:
        """Report whether the database answers a trivial query, and record it as a metric."""
        available = await self._ping()
        STORAGE_AVAILABLE.labels(backend="postgres").set(available)
        return available

    async def _ping(self) -> bool:
        if self._engine is None:
            return False
        try:
            async with self._engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        except Exception:
            logger.warning("database_check_failed", exc_info=True)
            return False
        return True

    def unit_of_work(self) -> SqlUnitOfWork:
        """Start a unit of work on a new session."""
        return SqlUnitOfWork(self.sessions)


@final
class SqlUnitOfWork:
    """Run one transaction on an SQLAlchemy session; implements `UnitOfWork`."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions
        self._session: AsyncSession | None = None

    @property
    def session(self) -> AsyncSession:
        """Return the session of the active unit of work."""
        if self._session is None:
            raise RuntimeError("Unit of work is not active")
        return self._session

    async def __aenter__(self) -> Self:
        self._session = self._sessions()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        session = self.session
        self._session = None

        # Closing rolls back an uncommitted transaction and detaches loaded objects unexpired.
        await session.close()

    async def commit(self) -> None:
        """Commit the current transaction."""
        await self.session.commit()

    async def rollback(self) -> None:
        """Roll back the current transaction."""
        await self.session.rollback()
