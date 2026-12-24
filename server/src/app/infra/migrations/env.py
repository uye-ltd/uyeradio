from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool, text

from app.config import load_settings
from app.infra.db import MIGRATION_DRIVER, MIGRATION_LOCK, render_item, with_driver
from app.infra.models import Base

config = context.config
target_metadata = Base.metadata


def resolve_url() -> str:
    """Use the URL passed by `upgrade_database`, or the settings' owner DSN for the CLI."""
    url = config.get_main_option("sqlalchemy.url")
    if url:
        return url
    settings = load_settings().database
    secret = settings.migration_url or settings.url
    if secret is None:
        raise RuntimeError("Set UYERADIO_DATABASE__MIGRATION_URL or UYERADIO_DATABASE__URL")
    return with_driver(secret.get_secret_value(), MIGRATION_DRIVER)


def run_migrations_offline() -> None:
    """Generate SQL without connecting to the database."""
    context.configure(
        url=resolve_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        render_item=render_item,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run every pending migration in one transaction, holding the migration advisory lock."""
    engine = create_engine(resolve_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_item=render_item,
        )
        with context.begin_transaction():
            # A second process starting at the same time waits here, then finds head applied.
            connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": MIGRATION_LOCK})
            context.run_migrations()
    engine.dispose()


if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
