# uyeradio

Internet radio of uye.

| Directory | Contents |
| --- | --- |
| [server/](server/) | FastAPI service, package `app` |
| [client/](client/) | React single-page application with its nginx image |
| [stream/](stream/) | Icecast and Liquidsoap images |
| [channels/](channels/) | The default channel list |

## Architecture

Liquidsoap plays the channels, by default those of [channels.json](channels/channels.json), to Icecast and reports each track to the server, which sends it to the browsers as server-sent events. The client's nginx serves the pages and passes the streams and the public API through; signing in goes through uye-gate and Keycloak. See [docs/deployment.md](docs/deployment.md) and the [contract between the parts](docs/agents/streaming.md).

## Local development

Requirements: Docker. One command starts everything with demo music and hot reload of server and client:

```bash
docker compose -f compose.dev.yaml up --build     # http://127.0.0.1:8021
```

`sign_in` signs a demo user in. `docker compose -f compose.dev.yaml down` stops it; add `-v` to also delete its data.

### Without containers

Postgres in Docker, server and Vite on the host; needs [uv](https://docs.astral.sh/uv/) and [mise](https://mise.jdx.dev/). The streams and playing need the containers above.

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

For the local login set `UYERADIO_DEV_USER` in `server/.env`.

### The stack from built images

```bash
docker compose up --build --detach --wait         # http://127.0.0.1:8022
```

It runs hardened and as `production`, so it has no demo login.

### With the broker

The exchange with uyecast (schedule, channel list, air log) is off unless `UYERADIO_BROKER__URL` is set. Both applications locally: start uyecast's broker in its checkout with `docker compose --profile broker up -d rabbitmq`, then

```bash
UYERADIO_BROKER__URL=amqp://uyecast:uyecast@host.docker.internal:5673/ \
  docker compose -f compose.dev.yaml up --build
```

Without containers set `UYERADIO_BROKER__URL=amqp://uyecast:uyecast@127.0.0.1:5673/` in `server/.env`. Alone, with a broker of its own:

```bash
UYERADIO_BROKER__URL=amqp://uyeradio:uyeradio@rabbitmq:5672/ \
  docker compose -f compose.dev.yaml --profile broker up --build
```

### Ports

| Port on 127.0.0.1 | Service | Started by |
| --- | --- | --- |
| 5434 | Postgres | both Compose files |
| 8020 | FastAPI | `compose.dev.yaml` or `poe serve` |
| 8021 | Vite | `compose.dev.yaml` or `pnpm dev` |
| 8022 | client nginx | `compose.yaml` |
| 8023 | Icecast | `compose.dev.yaml` |

### Compose variables

| Variable | Meaning |
| --- | --- |
| `UYERADIO_MUSIC` | Absolute path of your own music, readable by uid 10001; both channels play all of it |
| `UYERADIO_PLAYLIST_RULES` | Your own [rules file](server/docs/radio.md#playlist-rules) |
| `UYERADIO_DEMO_SECONDS` | Length of new demo tracks, 60 by default |
| `UYERADIO_CLIENT_PORT`, `UYERADIO_POSTGRES_PORT` | Other published ports of `compose.yaml` |
| `UYERADIO_BROKER__URL`, `UYERADIO_RABBITMQ_PASSWORD` | The broker, see [above](#with-the-broker), and the password of the local one |
| `UYERADIO_ENVIRONMENT`, `UYERADIO_DEV_USER` | For `compose.yaml`; the demo user needs `test` or `development` |
| `UYERADIO_IMAGE_PREFIX`, `UYERADIO_IMAGE_TAG` | Image names, `uyeradio-*:local` by default |

Named volumes keep the database, the demo music, the playlists, the covers and the messages of the broker.

## Verification

```bash
(cd server && uv run poe check)
(cd client && pnpm check && pnpm test:e2e)
python3 stream/test_stream.py              # the streaming images; needs ffmpeg
python3 scripts/smoke_test.py              # the whole stack, about three minutes
scripts/login-test.sh <infra-keycloak> <uye-gate>   # registration and login, checkouts with the radio's branches
```

Git hooks: `pnpm --dir client exec lefthook install`.

## Configuration

Server settings are `UYERADIO_*` variables, listed in [server/.env.example](server/.env.example). Client settings are `APP_*` variables, listed in [client/.env.example](client/.env.example).

## Running the radio

Playlists, avatars and directories are described in [server/docs/radio.md](server/docs/radio.md), production in [docs/deployment.md](docs/deployment.md), including how to [connect the music](docs/deployment.md#connect-the-music).

## Credentials

In production infra-ansible generates these values on the server, except the Turnstile keys; the steps below are for other installs.

### Postgres

`UYERADIO_DATABASE__URL` (app role) and `UYERADIO_DATABASE__MIGRATION_URL` (owner role) carry passwords.

1. Local development: `docker compose up -d postgres` creates both roles with the passwords in `server/.env.example`. To change them, set `UYERADIO_POSTGRES_PASSWORD`, `UYERADIO_OWNER_PASSWORD`, and `UYERADIO_APP_PASSWORD` before the first start, while the volume is empty.
2. Other installs: generate a password for each role with `openssl rand -hex 32`, create the roles and the `uyeradio` database as [scripts/postgres/init-tenant.sh](scripts/postgres/init-tenant.sh) does, and put both DSNs in the server's secret environment. Never commit them.

### RabbitMQ

`UYERADIO_BROKER__URL` carries the password of uyeradio's broker user. It is optional; without it nothing is received or published, and `/ready` reports the broker as `disabled`.

1. Local development: the broker of `--profile broker` has the user `uyeradio` with the password `uyeradio`; override it with `UYERADIO_RABBITMQ_PASSWORD` before the first start.
2. Other installs: generate a password with `openssl rand -hex 32` and create the user: `rabbitmqctl add_user uyeradio <password>`.
3. Give it the permissions listed in [docs/deployment.md](docs/deployment.md#broker): `rabbitmqctl set_permissions -p / uyeradio <configure> <write> <read>`. These rights do not create missing queues; on a broker without the topology of infra-rabbitmq allow `.*` for all three.
4. Put `UYERADIO_BROKER__URL=amqp://uyeradio:<password>@<host>:5672/` in the server's secret environment. Percent-encode special characters of the password. Never commit it.
5. To rotate it, run `rabbitmqctl change_password uyeradio <new>`, change the variable and recreate the server.

### Stream secret

`UYERADIO_STREAM_SECRET` lets liquidsoap report tracks to the server.

1. Generate it with `openssl rand -hex 32`.
2. Put the same value into the secret environment of the `server` and `liquidsoap` containers; for local work, into `server/.env`.
3. Never commit it. To rotate it, change both and recreate the two containers.

Without it the server refuses every report.

The local Compose files use the fixed value `local-stream-secret`.

### Icecast passwords

`UYERADIO_ICECAST_SOURCE_PASSWORD` lets liquidsoap send the streams; `UYERADIO_ICECAST_ADMIN_PASSWORD` is the Icecast user `admin`.

1. Generate each with `openssl rand -hex 32`.
2. Put the source password into the secret environment of `icecast` and `liquidsoap`, the admin password into that of `icecast`.
3. Never commit them. To rotate, change them and recreate the containers.

The local Compose files use `local-source-password` and `local-admin-password`.

### Keycloak client secret

uye-gate signs listeners in as the Keycloak client `uyeradio`.

1. Generate it with `openssl rand -hex 32`.
2. Give it to the config job of infra-keycloak as `UYERADIO_CLIENT_SECRET` and to uye-gate as `APP_SITES__UYERADIO__CLIENT_SECRET`.
3. To rotate, change both together. The server does not need it.

### Turnstile

Needed only to open registration; the keys belong to infra-keycloak.

1. In the Cloudflare dashboard open Turnstile and add a widget for the host name `auth.uye.rocks`.
2. Copy the site key and the secret key.
3. Give them to the config job as `TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET_KEY`. Never commit the secret key.
