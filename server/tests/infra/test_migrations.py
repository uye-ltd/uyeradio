import io
import logging
from pathlib import Path
from typing import Final

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import Column, Integer
from sqlalchemy.types import TypeDecorator

from app.infra.db import alembic_config, render_item
from tests import postgres
from tests.conftest import DatabaseFactory

ALEMBIC_INI: Final[Path] = Path(__file__).parents[2] / "alembic.ini"


class Number(TypeDecorator[int]):
    """A custom column type, as a model could declare."""

    impl = Integer
    cache_ok = True


def test_models_match_the_migrations(create_database: DatabaseFactory) -> None:
    config = alembic_config(create_database())

    command.upgrade(config, "head")

    command.check(config)


def test_plays_from_before_the_air_log_are_not_sent(create_database: DatabaseFactory) -> None:
    url = create_database()
    config = alembic_config(url)
    command.upgrade(config, "0003")
    with psycopg.connect(postgres.libpq_url(url)) as connection:
        connection.execute(
            "INSERT INTO plays"
            " (id, channel_id, path, started_at, cover, title, artist, album, year, label)"
            " VALUES (gen_random_uuid(), 1, '/a', now(), '', '', '', '', '', '')"
        )

    command.upgrade(config, "head")

    with psycopg.connect(postgres.libpq_url(url)) as connection:
        [(waiting,)] = connection.execute(
            "SELECT count(*) FROM plays WHERE published_at IS NULL"
        ).fetchall()
    assert waiting == 0


def test_offline_mode_renders_sql(create_database: DatabaseFactory) -> None:
    config = alembic_config(create_database())
    config.output_buffer = io.StringIO()

    command.upgrade(config, "head", sql=True)

    assert "BEGIN;" in config.output_buffer.getvalue()


@pytest.mark.parametrize(
    "variable",
    ["UYERADIO_DATABASE__URL", "UYERADIO_DATABASE__MIGRATION_URL"],
)
def test_cli_reads_the_url_from_settings(
    monkeypatch: pytest.MonkeyPatch,
    create_database: DatabaseFactory,
    variable: str,
) -> None:
    monkeypatch.setenv(variable, SecretStr(create_database()).get_secret_value())

    command.current(Config(str(ALEMBIC_INI)))


def test_cli_requires_a_url() -> None:
    with pytest.raises(RuntimeError, match="UYERADIO_DATABASE__URL"):
        command.current(Config(str(ALEMBIC_INI)))


def test_the_cli_keeps_the_loggers_of_the_process() -> None:
    # Alembic configures logging in-process; loggers that exist already must stay enabled.
    logger = logging.getLogger("app.probe")

    with pytest.raises(RuntimeError, match="UYERADIO_DATABASE__URL"):
        command.current(Config(str(ALEMBIC_INI)))

    assert not logger.disabled


def test_custom_types_are_rendered_by_their_implementation() -> None:
    assert render_item("type", Column("number", Number()).type, None) == "sa.Integer()"
    assert render_item("column", None, None) is False
