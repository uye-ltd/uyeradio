# Local development

## Services

| Service | Address | Started by |
| --- | --- | --- |
| Everything, with hot reload and demo music | ports below | `docker compose -f compose.dev.yaml up --build` |
| Postgres | 127.0.0.1:5434 | either Compose file; alone: `docker compose up -d postgres` |
| FastAPI | 127.0.0.1:8020 | `compose.dev.yaml` or `uv run poe serve` in `server/` |
| Vite | 127.0.0.1:8021 | `compose.dev.yaml` or `pnpm dev` in `client/` |
| Icecast | 127.0.0.1:8023 | `compose.dev.yaml` |
| RabbitMQ | no port; from containers `rabbitmq:5672` | `--profile broker` with either Compose file |
| Client image | 127.0.0.1:8022 | `docker compose up --build -d` (the whole stack from built images) |

- `scripts/postgres/init-tenant.sh` creates the database and roles when the Postgres volume is empty. The two Compose files are separate projects with separate volumes and both publish 5434: run one Postgres at a time.
- `compose.dev.yaml` mounts `server/src` and the client sources read-only and runs the `development` stage of each Dockerfile. Rebuild after a dependency change.
- Vite proxies `/api` and `/auth` to FastAPI and `/stream` to Icecast, removing the prefix (`DEV_API_PROXY_TARGET`, `DEV_STREAM_PROXY_TARGET`).
- The client image proxies `/api` and `/auth` to `API_UPSTREAM` (default `http://server:8020`) and `/stream/<slug>` to `ICECAST_UPSTREAM` (default `http://icecast:8000`). It answers 404 for `/internal`, `/live`, `/ready` and `/metrics`.
- RabbitMQ is optional: the server connects only when `UYERADIO_BROKER__URL` is set; the Compose files pass it on ([broker](../../server/docs/broker.md)).
- `scripts/demo-music.sh` generates demo tracks and playlists, and long stand-ins for the tracks of the schedule in `/music/demo`.
- `scripts/smoke_test.py` checks the stack of `compose.yaml`; `scripts/login-test.sh` adds Keycloak and uye-gate (`compose.auth.yaml`).

## Hooks and CI

- `lefthook.yml` formats and lints staged files, scans for secrets, and checks commit messages. Its tools are pinned in `client/mise.toml`.
- The Claude Code hooks in `.claude/` format and check the edited file and, at Stop, run `poe quick` when server Python files changed; they do not replace `poe check` or `pnpm check`.
- `.github/workflows/server-ci.yml`, `client-ci.yml` and `stream-ci.yml` run the checks, audits, image builds, image scans and the smoke test on pull requests. `deploy.yml` calls them on a push to `main` and then releases the images ([deployment](../deployment.md)).
- Images are built from `server/`, `client/`, `stream/icecast/` and `stream/liquidsoap/`. Lint Dockerfiles with `hadolint`, workflows with `actionlint`.
