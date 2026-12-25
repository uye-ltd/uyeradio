# Architecture and layer boundaries

The service exposes `/live`, `/ready`, `/metrics`, the `/api/v1` public and private routes, the internal `/internal/tracks` webhook, and, only with a demo user, `/auth/` ([radio.md](radio.md)); it does not serve the client or the audio. Persistence is Postgres (`app/infra/db.py`, models in `app/infra/models.py`, Alembic revisions in `app/infra/migrations/`).

## Layers

| Layer | Location | Responsibility | Allowed inward imports |
| --- | --- | --- | --- |
| Services | `app/services/` | Use cases, their transport-independent types, errors, and ports (`Protocol` interfaces) | Services and the Python standard library |
| HTTP interface | `app/api/v1/`, `app/api/errors.py` and other routers | Pydantic wire schemas, status codes, error mapping, auth and thin HTTP handlers | Services and result types |
| Infrastructure | `app/infra/` | Database and external clients, connection lifecycle, readiness, and adapters for service ports | Service ports, types, configuration, and operational support |
| Composition | `app/main.py`, `app/container.py`, and `app/api/dependencies/` | Build the FastAPI app and connect HTTP dependencies to adapters | All layers as needed |
| Configuration | `app/config/` | Typed Pydantic Settings, environment loading, and code defaults | No business-layer dependency |
| Operational support | `app/core/` | Logging, ASGI middleware, problem details, metrics, and tracing | No business-layer, HTTP-router, or infrastructure dependency |

Business dependencies follow **HTTP → services ← infrastructure**.

### Rules

- A module or package whose name starts with `_` is imported only by modules in the same package and its subpackages.
- Services import no FastAPI, Starlette, Pydantic Settings, SQLAlchemy, asyncpg, psycopg, or other application layers. Infrastructure imports no HTTP code. Configuration and `app/core/` import no business, HTTP, or infrastructure code.
- A new third-party dependency belongs to the lowest layer that needs it.
- Every package with more than one module has an exhaustive `layers` contract: a new module must be added to it.
- Packages installed only as transitive dependencies are not imported directly.

Import-linter checks these boundaries with `uv run poe lint-imports`; contracts are in `pyproject.toml`.

`app.config.Settings` holds defaults in code and reads `UYERADIO_*` values from `.env` and the process environment. `create_app()` loads a fresh settings instance unless one is supplied. During lifespan, `open_container()` opens the `Database` and yields an `AppContainer` as lifespan state, which Starlette copies into each `request.state`, so two application instances have separate resources. Lifespan closes resources on shutdown, including after a failed startup.

## A request through the layers

1. An `app/api/` router validates HTTP input and calls a use case in `app/services/`, then maps the result to a response model.
2. The use case applies business rules. If it needs persistence, it accepts a port defined in `app/services/`.
3. An adapter in `app/infra/` implements the port. A dependency in `app/api/dependencies/` builds it from the resources in `AppContainer`.
4. `/live`, `/ready`, and `/metrics` may access infrastructure state directly because they are not business use cases.

## Errors

Use cases raise service errors; `app/api/errors.py` renders them as RFC 9457 `application/problem+json` responses.

| Error | Base class | HTTP status |
| --- | --- | --- |
| `ServiceError` | `Exception` | Base for expected use-case failures; has no handler of its own |
| `UnauthorizedError` | `ServiceError` | 401 |
| `ForbiddenError` | `ServiceError` | 403 |
| `NotFoundError` | `ServiceError` | 404 |
| `ConflictError` | `ServiceError` | 409 |
| `TooLargeError` | `ServiceError` | 413 |
| `InvalidInputError` | `ServiceError` | 422 |
| `UnavailableError` | `ServiceError` | 503 |

An error class with a `code` adds it to the problem body.

Request validation failures return 422, other HTTP exceptions keep their status, and unhandled exceptions return 500; a missing or unavailable backend returns 503. Add a `ServiceError` subclass and one `ERROR_STATUS` entry in `app/api/errors.py` for each new kind of expected failure; subclasses inherit the status of the nearest mapped base class.

## Adding a feature

- Put use cases and their transport-independent rules and types in `app/services/`.
- Define a `Protocol` beside the use case when it needs persistence or an external service.
- Implement that port in `app/infra/`, open its client in `open_container()`, and expose it through `app/api/dependencies/`.
- Add schemas and a thin router in `app/api/v1/`, and include it in `app/api/v1/__init__.py`. Document extra error statuses with `problem_responses(404)`.

## Background tasks

Tasks created during a request inherit its context, including the structlog `request_id`. Start lifespan-scoped tasks with `context=contextvars.Context()` so request IDs do not leak into their logs:

```python
task = asyncio.create_task(worker(), context=contextvars.Context())
```

## Background work

`open_container()` starts the daily scheduler (`app/infra/scheduler.py`), with a broker the [exchange with uyecast](broker.md) (`app/infra/rabbitmq.py`), the watch for silent channels (`Radio.watch()`) and the refresh of the files for liquidsoap (`keep_playout_fresh()`) and, on `SIGINT` or `SIGTERM`, ends the event streams before the server waits for open requests (`app/infra/signals.py`). The tools in `app/tools/` run the same adapters from the command line.

## Resource and transaction ownership

`app/container.py` creates the clients and closes them in reverse order. A use case decides which operations form one transaction through the `UnitOfWork` port; leaving it without a commit discards the work.
