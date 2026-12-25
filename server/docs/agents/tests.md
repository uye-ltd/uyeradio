# Tests

- `tests/` mirrors the layers: `tests/api/`, `tests/core/`, `tests/config/`, `tests/infra/`, `tests/services/`, and `tests/tools/`; `tests/fakes.py`, `tests/media.py` and `tests/realm.py` hold the fakes, tiny media files and a fake Keycloak.
- Tests run in parallel (pytest-xdist) and in random order (pytest-randomly); warnings are errors and each test has a 30-second timeout. `poe test` enforces 95% branch coverage. Reproduce an order-dependent failure serially with `uv run pytest -n 0 -p randomly --randomly-seed=<seed>`, using the seed pytest prints; under xdist the seed alone does not reproduce the order.
- Shared fixtures live in `tests/conftest.py`. Autouse fixtures remove `UYERADIO_*` variables, point `HOME` at a temporary directory, run each test in a temporary working directory (so a local `.env` is not read), and restore logging and structlog configuration. Use `app`, `client`, and `settings` for HTTP tests.
- `tests/test_package.py` imports `app` and `app.main` in fresh interpreters and checks that import reads no `.env` and configures no logging; a further test imports every module found by `pkgutil.walk_packages` and runs the same checks.
- Tests never use the network: pytest-socket disables sockets except Unix sockets (xdist) and loopback (`--allow-hosts=127.0.0.1,::1`, for Postgres and RabbitMQ).
- Tests run against real Postgres (`tests/postgres.py`). `pytest_configure` takes `UYERADIO_TEST_DATABASE_URL` (a superuser DSN; CI sets it) or starts a `postgres:18` container through testcontainers, and passes the URL to xdist workers. Each worker creates one database migrated to head (`worker_database`); `database_url` truncates every table before a test, `database_settings` and `database` build on it, and `settings` points at it. `create_database()` gives an empty database for migration tests; all test databases are dropped afterwards.
- The broker tests run against real RabbitMQ (`tests/rabbit.py`), in one xdist worker (`xdist_group("rabbitmq")`). They wipe the topology and stop the application, so never point `UYERADIO_TEST_RABBITMQ_URL` at a shared broker.
- When tests need an external program, check for it once in `pytest_configure` and raise `pytest.UsageError` with one clear message.
- For endpoint changes, test status codes, response schemas, and problem details.
- Test use-case behavior without FastAPI or a database; test the HTTP mapping separately.
- Test functions and fixtures need type annotations (mypy strict covers `tests/`) but no docstrings.
- Wait on events, conditions, or fake clocks instead of fixed `sleep` calls.
- Run a focused file or `-k` selection before the full suite.
