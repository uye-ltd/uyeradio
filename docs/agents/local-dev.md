# Local development

## Services

| Service | Address | Started by |
| --- | --- | --- |
| Postgres | 127.0.0.1:5434 | `docker compose up -d postgres` |
| FastAPI | 127.0.0.1:8020 | `uv run poe serve` in `server/` |
| Vite | 127.0.0.1:8021 | `pnpm dev` in `client/` |
| Client image | 127.0.0.1:8022 | `docker run -p 127.0.0.1:8022:80 <image>` |

- `compose.yaml` holds only Postgres. `scripts/postgres/init-tenant.sh` creates the database and roles when the volume is empty.
- Vite proxies `/api` and `/auth` to FastAPI and `/stream` to Icecast on 127.0.0.1:8023, removing the prefix. The client image proxies `/api`, `/live`, and `/ready` to `API_UPSTREAM` (default `http://server:8020`).
- `scripts/demo-music.sh` generates music for the streaming images.

## Hooks and CI

- `lefthook.yml` formats and lints staged files, scans for secrets, and checks commit messages. Its tools are pinned in `client/mise.toml`.
- The Claude Code hooks in `.claude/` format and check the edited file and, at Stop, run `poe quick` when server Python files changed; they do not replace `poe check` or `pnpm check`.
- `.github/workflows/server-ci.yml` and `client-ci.yml` run the checks, audits, image builds, and image scans.
- Images are built from `server/` and `client/`. Lint Dockerfiles with `hadolint`, workflows with `actionlint`.
