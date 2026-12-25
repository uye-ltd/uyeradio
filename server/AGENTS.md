# AGENTS.md

The uyeradio backend: a FastAPI service.

Distribution name: `uyeradio` | Python package: `app` | Environment prefix: `UYERADIO_` | Port: 8020

## Load instructions by path

For each area of the task, mirror its repo-relative path under [docs/agents](docs/agents/) and read the matching guide before editing: for `src/app/infra/__init__.py`, read the [infrastructure guide](docs/agents/src/app/infra.md). For any code change, also read [docs/architecture.md](docs/architecture.md); for any Python change, read the [Python style guide](docs/agents/python-style.md). A feature that spans layers gets its own `docs/agents/features/<name>.md`. The [Read when](#read-when) table lists every guide.

## Commands

This project uses [uv](https://docs.astral.sh/uv/) for package management; Python 3.14+ is required.

```bash
uv sync --all-groups
uv run poe serve            # uvicorn on 127.0.0.1:8020 with reload
uv run poe check            # fmt-check, lint, lint-imports, typecheck, test (95% branch coverage)
uv run poe quick            # lint, lint-imports, typecheck (no formatting check or tests)
uv run poe test-fast        # pytest without coverage, parallel, random order
uv run poe fmt              # ruff format . (rewrites files)
uv run poe audit            # pip-audit over locked dependencies
```

Other tasks: `fmt-check`, `lint`, `lint-imports`, `typecheck`, `test`, `migrate` (`alembic upgrade head` on the configured Postgres database), `openapi` (export the schema to the client).

Tests need Postgres: set `UYERADIO_TEST_DATABASE_URL` to a superuser DSN (CI does), or keep Docker running and the suite starts a throwaway `postgres:18` container. The broker tests need RabbitMQ in the same way: `UYERADIO_TEST_RABBITMQ_URL` and `UYERADIO_TEST_RABBITMQ_CONTAINER` name a broker that they may wipe and restart.

If the default uv cache is not writable (for example, in an agent sandbox) and dependencies are synced, run `UV_CACHE_DIR=<writable tmp dir> uv run --offline poe check`. A failed loopback request from a sandbox does not prove that a local server is down.

## Change Workflow

- Inspect `git status` before editing. Preserve existing uncommitted changes and limit edits to the requested task.
- When working from an active staged plan in `docs/plans/`, read it before work, implement only the first incomplete stage, append dated evidence, and stop at the stage boundary. Delete a plan once all its stages are done.
- Run `uv run poe check` after application code changes.
- Use non-rewriting checks (`poe fmt-check`, `poe lint`) for verification; run formatters or `--fix` only when intentionally editing files.
- Report which checks ran, which were skipped, and why. `poe test-fast` skips coverage; only `poe check` is the full gate.
- When changing settings or endpoints, update `.env.example`, the repository README, and the docs.
- Add an Alembic revision for every ORM schema change and verify it as described in the [migrations guide](docs/agents/migrations.md).

## Commit Handoff

- Do not create or amend commits on the user's behalf.
- After completing and verifying a meaningful, self-contained part of the work, pause before starting the next part.
- At each pause, send the user a one-line English Conventional Commit message for the completed work. Resume when the user asks you to continue.

## Layers

```
api       src/app/api/           HTTP routers, wire schemas, error handlers, dependency wiring
infra     src/app/infra/         database and external clients, readiness checks, adapters for service ports
services  src/app/services/      use cases, transport-independent types, errors, ports
core      src/app/core/          logging, middleware, problem details, metrics, tracing
config    src/app/config/        Pydantic Settings and environment loading
```

`src/app/main.py` and `src/app/container.py` compose the layers, and `src/app/openapi.py` exports the schema. Dependencies follow HTTP → services ← infrastructure; infrastructure implements ports defined in services. The rules are in [docs/architecture.md](docs/architecture.md); `uv run poe lint-imports` enforces them.

## Invariants

- Do not lower coverage thresholds, disable checks, relax import-linter contracts, or add lint and type suppressions solely to pass CI. Explain necessary suppressions at the affected line.
- Services never import FastAPI, settings, or database drivers. Infrastructure never imports HTTP code.
- The application must start and pass `/live` and `/ready` without credentials or an external service other than its Postgres database (`UYERADIO_DATABASE__URL`). Any other service's outage affects `/ready`, not `/live` or process startup.
- Keep mutable settings and resource state scoped to the application lifespan or request. Tests must pass in random order without depending on process-wide state.
- Expected failures raise a `ServiceError` subclass from services; `app/api/errors.py` renders them as RFC 9457 problem details.
- Tests never use the network; only loopback connections to the test Postgres and RabbitMQ are allowed.
- Every secret setting is a `SecretStr` and gets step-by-step instructions in the README "Credentials" section in the same change; secrets stay out of logs and reprs.
- Code, docs, comments, and commit messages are in English.

## Read when

| Task | Read |
| --- | --- |
| Any code change | [docs/architecture.md](docs/architecture.md) (layers, request flow, transactions) |
| Any Python change (imports, typing, formatting, docstrings, comments) | [Python style guide](docs/agents/python-style.md) |
| Working in `src/app/api/` or `src/app/main.py` | [API guide](docs/agents/src/app/api.md) |
| Working in `src/app/services/` | [Services guide](docs/agents/src/app/services.md) |
| Working in `src/app/infra/`, adding a database or external client or adapter | [Infrastructure guide](docs/agents/src/app/infra.md) |
| Working in `src/app/config/`, settings, `.env.example` | [Config guide](docs/agents/src/app/config.md) |
| Working in `src/app/core/` | [Core guide](docs/agents/src/app/core.md) |
| ORM models, `src/app/infra/migrations/`, Alembic | [Migrations guide](docs/agents/migrations.md) |
| Working in `tests/` | [Test guide](docs/agents/tests.md) |
| Channels, webhook, covers, playlists, avatars, demo login | [Radio](docs/radio.md) and the [streaming contract](../docs/agents/streaming.md) |
| Broker, schedule intake, air log | [Exchange with uyecast](docs/broker.md) and the [contract](../docs/contracts/README.md) |
| Working in `docs/` or Markdown docs | [Docs guide](docs/agents/docs.md) |
| Dependencies, `pyproject.toml`, `uv.lock` | [Dependency guide](docs/agents/pyproject.md) |
