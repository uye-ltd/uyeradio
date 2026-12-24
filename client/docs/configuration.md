# Configuration

The application reads runtime configuration from `/config.js`, which exposes the `APP_*` variables
listed below to the browser without the prefix; other `APP_*` variables are not published. The dev
and preview servers build it from `.env` and the process environment; in production the nginx image
entrypoint (`nginx/40-runtime-config.sh`) renders it at start from the container's `APP_*` environment, using the
keys that `pnpm config:keys` extracts from the schema. Never put secrets in these variables.

| Variable           | Values                                     | Default   | Description                                                                                                 |
| ------------------ | ------------------------------------------ | --------- | ----------------------------------------------------------------------------------------------------------- |
| `APP_API_BASE_URL` | string                                     | _empty_   | Origin of the backend API without a path, for example `https://api.example.com`; empty uses the page origin |
| `APP_LOG_LEVEL`    | `debug`, `info`, `warn`, `error`, `silent` | `info`    | Minimum level written by the browser logger                                                                 |
| `APP_LOG_FORMAT`   | `console`, `json`                          | `console` | Readable console output or one JSON object per entry                                                        |
| `APP_ENABLE_MOCKS` | `true`, `false`                            | `false`   | Serve the API from MSW mocks in the browser instead of the backend; E2E tests enable it                     |
