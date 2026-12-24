# Infrastructure

- `src/app/infra/` holds database and external clients, readiness checks, and adapters for service ports. It never imports FastAPI, Starlette, or `app.api`.
- `src/app/infra/db.py`: `Database` owns the async SQLAlchemy engine for Postgres (`postgresql+asyncpg`, the `database` settings section) and its `async_sessionmaker`. `open()` applies migrations with the owner DSN (`psycopg`, under an advisory lock) and creates a pool of at most `pool_size + max_overflow` connections with pre-ping; `close()` disposes it; `check()` backs `/ready` and the `app_storage_available` metric.
- `SqlUnitOfWork` implements the `UnitOfWork` port from `app.services.unit_of_work`: one session per unit, `commit()` and `rollback()` explicit, and exit closes the session, discarding uncommitted work.
- `src/app/infra/models.py` holds the SQLAlchemy ORM models and the constraint naming convention. Schema changes need a revision; see the [migrations guide](../../migrations.md).
- Repositories live in `src/app/infra/repositories.py`; `SqlRepositories` is the unit of work that carries them. Avatars are rows, so the profile form is one transaction; covers are files (`covers.py`) that the daily cleanup prunes.
- Adapters implement ports defined in `app/services/`. `open_container()` in `src/app/container.py` owns client lifecycles and places them in `AppContainer`; HTTP code reaches them through `app/api/dependencies/`.
- Client creation must not require a reachable external service at startup, except Postgres; an outage affects `/ready` only.
- Test infrastructure on the real test Postgres database (`tests/infra/`, the `database` fixture).
- Every package with more than one module gets an exhaustive import-linter `layers` contract in `pyproject.toml`.
