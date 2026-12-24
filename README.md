# uyeradio

Internet radio of uye.

| Directory | Contents |
| --- | --- |
| [server/](server/) | FastAPI service, package `app` |
| [client/](client/) | React single-page application with its nginx image |
| [stream/](stream/) | Icecast and Liquidsoap images |
| [channels/](channels/) | The channel list |

## Local development

Requirements: [uv](https://docs.astral.sh/uv/), [mise](https://mise.jdx.dev/), and Docker.

```bash
docker compose up -d postgres

cd server
cp .env.example .env
uv sync --all-groups
uv run poe serve               # http://127.0.0.1:8020

cd ../client
mise install
pnpm install
pnpm dev                       # http://127.0.0.1:8021
```

Verification: `uv run poe check` in `server/`, `pnpm check` and `pnpm test:e2e` in `client/`.

Git hooks: `pnpm --dir client exec lefthook install`.

## Configuration

Server settings are `UYERADIO_*` variables, listed in [server/.env.example](server/.env.example). Client settings are `APP_*` variables, listed in [client/.env.example](client/.env.example).

## Credentials

### Postgres

`UYERADIO_DATABASE__URL` (app role) and `UYERADIO_DATABASE__MIGRATION_URL` (owner role) carry passwords.

1. Local development: `docker compose up -d postgres` creates both roles with the passwords in `server/.env.example`. To change them, set `UYERADIO_POSTGRES_PASSWORD`, `UYERADIO_OWNER_PASSWORD`, and `UYERADIO_APP_PASSWORD` before the first start, while the volume is empty.
2. Production: generate a password for each role with `openssl rand -hex 32`, create the roles and the `uyeradio` database as [scripts/postgres/init-tenant.sh](scripts/postgres/init-tenant.sh) does, and put both DSNs in the server's secret environment. Never commit them.
