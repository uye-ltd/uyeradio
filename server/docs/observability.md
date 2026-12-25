# Observability and HTTP settings

Each HTTP request receives a UUID `X-Request-ID`. A valid incoming UUID is preserved; other values are replaced. The ID is bound to structlog context and returned in the response. Responses also include `X-Content-Type-Options`, `X-Frame-Options`, and `Referrer-Policy` security headers; configure HSTS at the TLS reverse proxy. JSON access logs include method, route template (with router prefixes), status, duration, and client address. `/live`, `/ready`, and `/metrics` are measured but not access-logged. When tracing is active, every log record carries `trace_id` and `span_id`. Uvicorn's own access log is disabled, and unexpected exceptions are logged once as `unhandled_error` with the request ID. Set `UYERADIO_LOG_FORMAT=console` for readable local logs; it is the default in development. Paths are reported as route templates to prevent metric label cardinality from growing with path parameters.

`/metrics` publishes these application metrics:

| Metric | Meaning |
| --- | --- |
| `app_http_requests_total` | Completed requests by method, route template, and status |
| `app_http_request_duration_seconds` | Request latency histogram by method and route template |
| `app_http_requests_in_progress` | HTTP requests currently being handled |
| `app_storage_available` | Latest database probe (`backend="postgres"`): 1 up, 0 down |
| `app_icecast_up` | Latest Icecast status request: 1 answered, 0 failed; needs `UYERADIO_ICECAST_STATUS_URL` |
| `app_channel_up` | 1 when the channel's mount is live, by `channel` |
| `app_channel_listeners` | Listeners of the mount, by `channel` |
| `app_channel_track_age_seconds` | Age of the latest track, by `channel`; it keeps growing while the channel is silent |
| `app_channel_playlist_built` | 1 when the server's latest build of the channel's playlist succeeded, 0 when it failed or the rules file is unreadable, by `channel` |
| `app_channel_schedule_end_timestamp_seconds` | Unix time at which the known schedule of the channel ends, 0 without one, by `channel`; airings without audio do not count |
| `app_broker_connected` | 1 while the broker connection is up, else 0, also when no broker is configured |
| `app_broadcast_messages_total` | Messages of uyecast by `kind` (`day`, `channels`, `unknown`) and `result`: `applied`, `stale`, `rejected` (dead-lettered, needs attention), `retried` (the database is down) |
| `app_air_log_pending` | Plays the broker has not confirmed yet; they grow without a broker |
| `app_sse_connections` | Open event streams |

The Prometheus client also exposes its default Python and process metrics. `/metrics` runs the same database probe as `/ready` before exporting. Avoid raw paths, IDs, query text, or user data in labels. `/metrics` shares the application port: the client nginx does not proxy it, and it must stay off the public network. It is the only path that answers under any host name, because it is scraped by container IP. The container runs one worker, avoiding Prometheus multiprocess setup.

Set `UYERADIO_OTLP_ENDPOINT` to a full OTLP/HTTP trace endpoint such as `http://collector:4318/v1/traces` to enable FastAPI request spans. Probe and metrics routes are not traced. Otherwise tracing is inactive. The repository does not run a collector.

`UYERADIO_CORS_ORIGINS` and `UYERADIO_ALLOWED_HOSTS` are JSON lists. By default, CORS allows no browser origins and trusted hosts allow localhost. Localhost and 127.0.0.1 remain allowed for container probes when you set a public hostname. Set explicit values for your domain and frontend; `UYERADIO_CORS_ALLOW_CREDENTIALS` and `UYERADIO_CORS_ALLOW_HEADERS` control credentialed requests and allowed headers, and `X-Request-ID` is exposed to browsers.

Errors use RFC 9457 `application/problem+json` bodies with `type`, `title`, `status`, `detail`, `instance`, and `request_id`; validation errors add an `errors` list with `type`, `loc` and `msg`, never the input. Unexpected errors become a generic 500 problem and are logged server-side. Swagger UI and OpenAPI are disabled in production unless `UYERADIO_DOCS_ENABLED=true`.
