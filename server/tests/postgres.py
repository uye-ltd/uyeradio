"""Test Postgres server: an external one from the environment, or a throwaway container."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Final

import psycopg
from psycopg import sql
from sqlalchemy import make_url

from app.infra.db import RUNTIME_DRIVER, with_driver
from app.infra.models import Base

URL_VARIABLE: Final[str] = "UYERADIO_TEST_DATABASE_URL"
IMAGE: Final[str] = "postgres:18"

# Durability is irrelevant for throwaway test data.
FAST_COMMAND: Final[str] = "postgres -c fsync=off -c synchronous_commit=off -c full_page_writes=off"


def libpq_url(url: str) -> str:
    """Render a SQLAlchemy URL as a libpq connection string for psycopg."""
    return make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)


def database_url(server: str, name: str) -> str:
    """Point a server URL at another database, with the runtime driver."""
    url = make_url(server).set(database=name)
    return with_driver(url.render_as_string(hide_password=False), RUNTIME_DRIVER)


@contextmanager
def admin(server: str) -> Iterator[psycopg.Connection]:
    """Connect to the server's maintenance database in autocommit mode."""
    with psycopg.connect(libpq_url(server), autocommit=True) as connection:
        yield connection


def create_database(server: str, prefix: str) -> str:
    """Create an empty database with a unique name and return its runtime URL."""
    name = f"{prefix}_{uuid.uuid4().hex[:12]}"
    with admin(server) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    return database_url(server, name)


def drop_database(server: str, url: str) -> None:
    """Drop a test database, closing whatever connections are left."""
    name = make_url(url).database
    with admin(server) as connection:
        connection.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name or ""))
        )


def truncate(url: str) -> None:
    """Delete every row of the application tables."""
    names = [sql.Identifier(table.name) for table in Base.metadata.sorted_tables]
    if not names:
        return
    statement = sql.SQL("TRUNCATE {} RESTART IDENTITY CASCADE").format(sql.SQL(", ").join(names))
    with psycopg.connect(libpq_url(url), autocommit=True) as connection:
        connection.execute("SET lock_timeout = '10s'")
        connection.execute(statement)


@contextmanager
def container() -> Iterator[str]:
    """Run a throwaway Postgres container and yield its superuser URL."""
    from testcontainers.community.postgres import PostgresContainer  # noqa: PLC0415

    postgres = PostgresContainer(IMAGE, driver="psycopg").with_command(FAST_COMMAND)
    with postgres:
        yield postgres.get_connection_url(host="127.0.0.1")
