# Notes

## Build Backend

`uv_build` loads the `app` package from `src/`:

```toml
[tool.uv.build-backend]
module-name = "app"
module-root = "src"
```

The wheel includes `py.typed`, so type checkers use the package's inline annotations.

## structlog Integration

`app.core.logging.configure_logging()` connects [structlog](https://www.structlog.org/) to stdlib logging through `ProcessorFormatter`:

- Application and library modules use stdlib loggers or structlog; their records share one stdout handler.
- Logs are JSON lines, or colourised `ConsoleRenderer` output with `APP_LOG_FORMAT=console` (the default in development).
- Timestamps are ISO 8601 in UTC; the level and logger name are added to every event.
- When tracing is active, `trace_id` and `span_id` of the current OpenTelemetry span are added.
- `structlog.contextvars` fields are merged into every event; the request middleware binds the request ID this way.
- Uvicorn's loggers propagate to the root handler, and its access log is silenced because `RequestMiddleware` writes the access log.

Lifespan calls `configure_logging()`, which replaces the root handlers.

## Image

The production image runs one Uvicorn worker as a non-root user, logs to stdout, uses `/live` as its healthcheck, applies pending Debian security updates at build time, and removes `pip`. It trusts proxy headers from any address, so publish it only on the internal network. Dependabot updates the pinned base image digests.
