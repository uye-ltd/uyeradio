import subprocess
import sys

import psycopg
import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import AsyncAdaptedQueuePool

from app.config.settings import DatabaseSettings
from app.infra.db import Database, SqlUnitOfWork, describe_url, with_driver
from app.services.unit_of_work import UnitOfWork
from tests import postgres
from tests.conftest import DatabaseFactory


async def test_open_uses_asyncpg_with_a_bounded_pool(database: Database) -> None:
    engine = database.engine
    pool = engine.pool

    assert engine.dialect.driver == "asyncpg"
    assert isinstance(pool, AsyncAdaptedQueuePool)
    assert pool.size() + pool._max_overflow <= 10
    assert await database.check() is True


async def test_open_requires_a_url() -> None:
    with pytest.raises(RuntimeError, match="UYERADIO_DATABASE__URL"):
        await Database(DatabaseSettings()).open()


async def test_migrations_run_with_the_migration_url(database_url: str) -> None:
    broken = with_driver(database_url, "postgresql+asyncpg").replace("/uyeradio_", "/missing_")
    database = Database(
        DatabaseSettings(url=SecretStr(broken), migration_url=SecretStr(database_url))
    )

    await database.open()
    try:
        assert await database.check() is False
    finally:
        await database.close()


def test_concurrent_startups_migrate_once(create_database: DatabaseFactory) -> None:
    url = create_database()
    command = [
        sys.executable,
        "-c",
        "import sys; from app.infra.db import upgrade_database as u; u(sys.argv[1])",
        url,
    ]

    processes = [subprocess.Popen(command, stderr=subprocess.PIPE, text=True) for _ in range(3)]  # noqa: S603
    errors = [process.communicate(timeout=20)[1] for process in processes]

    assert [process.returncode for process in processes] == [0, 0, 0], errors
    with psycopg.connect(postgres.libpq_url(url)) as connection:
        versions = connection.execute("SELECT version_num FROM alembic_version").fetchall()
    assert versions == [("0001",)]


def test_urls_get_the_driver_and_hide_the_password() -> None:
    url = "postgresql://app:p%40ss@db:5432/uyeradio"

    assert (
        with_driver(url, "postgresql+asyncpg") == "postgresql+asyncpg://app:p%40ss@db:5432/uyeradio"
    )
    assert describe_url(url) == "postgresql://app:***@db:5432/uyeradio"


async def test_closed_database_is_not_ready(database_settings: DatabaseSettings) -> None:
    database = Database(database_settings)

    assert await database.check() is False
    with pytest.raises(RuntimeError, match="not open"):
        _ = database.engine
    with pytest.raises(RuntimeError, match="not open"):
        _ = database.sessions

    await database.close()


async def test_check_reports_driver_failures(database: Database) -> None:
    await database.engine.dispose()
    database._engine = create_async_engine("postgresql+asyncpg://nobody:x@127.0.0.1:1/missing")

    assert await database.check() is False


async def test_unit_of_work_commits_and_rolls_back(database: Database) -> None:
    async with database.engine.begin() as connection:
        await connection.execute(text("CREATE TABLE IF NOT EXISTS probe (name text)"))

    uow: UnitOfWork = database.unit_of_work()
    async with uow:
        assert isinstance(uow, SqlUnitOfWork)
        await uow.session.execute(text("INSERT INTO probe VALUES ('kept')"))
        await uow.commit()

    async with database.unit_of_work() as discarded:
        await discarded.session.execute(text("INSERT INTO probe VALUES ('discarded')"))

    async with database.unit_of_work() as rolled_back:
        await rolled_back.session.execute(text("INSERT INTO probe VALUES ('rolled back')"))
        await rolled_back.rollback()

    async with database.unit_of_work() as reader:
        names = (await reader.session.scalars(text("SELECT name FROM probe"))).all()
    async with database.engine.begin() as connection:
        await connection.execute(text("DROP TABLE probe"))

    assert names == ["kept"]
    with pytest.raises(RuntimeError, match="not active"):
        _ = reader.session
