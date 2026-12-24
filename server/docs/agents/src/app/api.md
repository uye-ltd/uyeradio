# API

- `src/app/main.py` defines the `create_app(settings)` factory (run with `uvicorn app.main:create_app --factory`) and owns lifespan startup and shutdown: it opens the container and yields it as request state; HTTP providers read it from the current `Request`. It also serves `/metrics`.
- `src/app/api/health.py` provides `/live` and `/ready`. `/live` never touches external resources; `/ready` checks the database and answers 503 with `"database": "unavailable"` when it fails.
- Versioned routers and wire schemas go in `src/app/api/v1/`, aggregated in `api/v1/__init__.py` (`/api/v1`). Add an `app.api.v1` import-linter `layers` contract with the first module. Keep routes thin: validate input, call a use case, map the result.
- Operation IDs are `<first tag>-<route name>`. The client is generated from the schema: after changing routes or schemas, run `pnpm api:generate` in `client/`.
- Raise service errors instead of catching them; `src/app/api/errors.py` renders them as RFC 9457 problem details through the `ERROR_STATUS` table (one line per error kind). Document extra statuses with `problem_responses(404)`.
- `src/app/api/dependencies/` wires adapters: `get_container`, `get_config`, `get_database`.
- Routers import services and wire schemas, never infrastructure modules directly (the dependency layer does).
- Test status codes, response schemas, problem details, and behavior when a backend is unavailable. See the [test guide](../../tests.md).
