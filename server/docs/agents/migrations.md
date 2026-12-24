# Migrations

- The Alembic environment lives in `src/app/infra/migrations/` so the wheel ships it; `alembic.ini` points to it, and mypy checks it. It is not a Python package, so import-linter and `pkgutil` skip it.
- `src/app/infra/migrations/env.py` targets `app.infra.models.Base.metadata`. It uses the URL passed by `app.infra.db.upgrade_database`, or, from the CLI, the settings' `UYERADIO_DATABASE__MIGRATION_URL` (else `UYERADIO_DATABASE__URL`), always through psycopg. All pending revisions run in one transaction that first takes `pg_advisory_xact_lock`, so processes starting together migrate once.
- Lifespan runs `upgrade head` on startup in a worker thread (`Database.open()`) as the owner role. `uv run poe migrate` does the same from the CLI.
- There are no revisions yet. Add one for every ORM schema change: `uv run alembic revision --autogenerate --rev-id 0001 -m '<message>'` with `UYERADIO_DATABASE__URL` pointing at a scratch Postgres database upgraded to head. Review the output: Enum columns carry their CHECK constraints, so delete duplicated `sa.CheckConstraint` lines, and keep revisions free of `app` imports (`render_item` renders custom types by their implementation).
- Number revisions sequentially. Each `upgrade` and `downgrade` has a one-line docstring (the template adds them).
- `tests/infra/test_migrations.py` upgrades an empty database and asserts that autogenerate finds no difference from the metadata; it must stay green after each schema change. `tests/infra/test_db.py` expects the applied versions after concurrent startups; update it with each revision.
