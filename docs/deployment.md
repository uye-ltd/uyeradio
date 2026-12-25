# Deployment

uyeradio runs at `radio.uye.rocks` behind infra-edge. `compose.yaml` is the local model of it; the production manifests belong to infra-ansible.

**Status:** nothing is deployed. See [Merge order](#merge-order) for what is missing.

## Architecture

```
Liquidsoap ──MP3──▶ Icecast ──/stream/<slug>──▶ client nginx ──▶ browser
     └─ track reports ─▶ server ──SSE──▶ browser
browser ─ /api/v1/public/, /stream/, pages ─▶ edge ─▶ client nginx ─▶ server, Icecast
        └ /auth/, rest of /api/            ─▶ edge ─▶ uye-gate ─────▶ server
```

The server also exchanges messages with uyecast through RabbitMQ, when it is configured ([Broker](#broker)).

The radio does not depend on the server: it keeps playing while the server is down. Public pages do not depend on uye-gate or Keycloak.

## Images and releases

A push to `main` runs the checks, then builds and signs four images: `ghcr.io/uye-ltd/uyeradio-{server,client,icecast,liquidsoap}`, tagged with the commit SHA and then `latest` (`.github/workflows/deploy.yml`). The executor on the server installs them.

**What a release interrupts.** Every release changes all four digests, so all four containers are recreated and the radio is silent for a few seconds. The web player and the live updates reconnect by themselves; external players may not. Logins survive.

## Containers

| Service | Image user | Port | Volumes | Networks |
| --- | --- | --- | --- | --- |
| `uyeradio-server` | 10001 | 8020 | music (ro), playlists (rw), data at `/data`, default channel list and rules (ro) | radio, `postgres-net`, `auth-net`, `gate-net`, `telemetry-net`, `rabbitmq-net` |
| `uyeradio-client` | root, drops to `nginx` | 80, published on loopback | none | radio, a non-internal network for the port |
| `uyeradio-icecast` | 10001 | 8000 | none | radio |
| `uyeradio-liquidsoap` | 10001 | none | music (ro), playlists (ro), default channel list (ro) | radio |

"radio" is an internal network of the four containers. None of them needs a way out.

All run with a read-only root filesystem, a tmpfs on `/tmp`, `cap_drop: [ALL]` and `no-new-privileges`. The client also needs a tmpfs on `/var/cache/nginx` and `/var/run` and the capabilities `NET_BIND_SERVICE`, `CHOWN`, `SETUID`, `SETGID`. Healthchecks are part of the images. `GET /ready` of the server also checks Postgres; it reports the broker and does not fail because of it.

| Volume | Path in the containers | Contents |
| --- | --- | --- |
| playlists | `/playlists` | Generated `<slug>.m3u8`, `<slug>.schedule.json` and `channels.json`; the server recreates them |
| data | `/data` | `covers/` and the avatar library |
| music | `/music` | The music, at the same path in both containers, readable by uid 10001 |
| channel list | `/etc/uyeradio/channels.json` | A copy of [channels/channels.json](../channels/channels.json), which the images do not contain. The default list: once uyecast has sent one, changes of this file have no effect |
| rules | the directory `/etc/uyeradio/rules` | `playlist-rules.json`, written by infra-ansible, see [Connect the music](#connect-the-music) |

Named volumes get the right owner from the images when they are empty.

## Broker

The shared RabbitMQ of infra-rabbitmq, on `rabbitmq-net`, vhost `/`, user `uyeradio`. That repository creates the topology of [docs/contracts](contracts/README.md) and the user; the server redeclares the same topology when it connects. The user needs:

| Permission | Regex |
| --- | --- |
| configure | `^(uyecast\|uyeradio\|uyeradio\.schedule(\.dlq)?\|uyecast\.aired(\.dlq)?)$` |
| write | `^(uyeradio\|uyecast\.aired\|uyeradio\.schedule)$` |
| read | `^(uyecast\|uyeradio\|uyeradio\.schedule)$` |

(`\|` is a plain `|` in the regex.) Without write on `amq.default` the user can redeclare the queues but cannot create a missing one with dead-lettering: RabbitMQ must have the topology first. Until then the server retries and the radio plays as without a broker. uyecast has its own user.

Once uyecast sends channel lists, the channels of the API are uyecast's and may differ from [channels.json](../channels/channels.json): a check after deployment must not compare the two.

## Settings

Secrets are marked; [README "Credentials"](../README.md#credentials) explains them. In production infra-ansible generates them on the server; no value is supplied by hand. All server settings are listed in [server/.env.example](../server/.env.example).

| Container | Variable | Value |
| --- | --- | --- |
| server | `UYERADIO_ENVIRONMENT` | `production` |
| | `UYERADIO_DATABASE__URL` | secret, role `uyeradio_app` at `pgbouncer:6432/uyeradio`, `postgresql+asyncpg://` |
| | `UYERADIO_DATABASE__MIGRATION_URL` | secret, role `uyeradio_owner` at `postgres:5432/uyeradio`, `postgresql+psycopg://`; migrations run at start, past PgBouncer |
| | `UYERADIO_STREAM_SECRET` | secret, the same as liquidsoap's |
| | `UYERADIO_ALLOWED_HOSTS` | `["radio.uye.rocks","uyeradio-server"]`: uye-gate sends the public name, liquidsoap the service name |
| | `UYERADIO_KEYCLOAK__ISSUER` | `https://auth.uye.rocks/realms/uye` |
| | `UYERADIO_KEYCLOAK__INTERNAL_URL` | `http://keycloak:8080/realms/uye` |
| | `UYERADIO_ICECAST_STATUS_URL` | `http://uyeradio-icecast:8000/status-json.xsl` |
| | `UYERADIO_PLAYLIST_RULES_FILE` | `/etc/uyeradio/rules/playlist-rules.json` |
| | `UYERADIO_DEMO_AUDIO_DIR` | a directory of mp3 files below `/music`, played for the tracks of the schedule until these have files of their own; unset, the schedule is stored but not played |
| | `UYERADIO_BROKER__URL` | secret, `amqp://uyeradio:<password>@rabbitmq:5672/`; optional, unset nothing is received or published |
| | `UYERADIO_OTLP_ENDPOINT` | `http://alloy-gateway:4318/v1/traces`, the full path |
| client | `API_UPSTREAM` | `http://uyeradio-server:8020` |
| | `ICECAST_UPSTREAM` | `http://uyeradio-icecast:8000` |
| icecast | `UYERADIO_ICECAST_SOURCE_PASSWORD` | secret |
| | `UYERADIO_ICECAST_ADMIN_PASSWORD` | secret |
| liquidsoap | `UYERADIO_ICECAST_SOURCE_PASSWORD` | secret, the same as Icecast's |
| | `UYERADIO_STREAM_SECRET` | secret |
| | `UYERADIO_ICECAST_HOST` | `uyeradio-icecast` |
| | `UYERADIO_TRACK_WEBHOOK_URL` | `http://uyeradio-server:8020/internal/tracks` |
| uye-gate | `APP_SITES__UYERADIO__HOST` | `radio.uye.rocks` |
| | `APP_SITES__UYERADIO__UPSTREAM` | `http://uyeradio-server:8020` |
| | `APP_SITES__UYERADIO__CLIENT_ID` | `uyeradio` |
| | `APP_SITES__UYERADIO__CLIENT_SECRET` | secret, equals `UYERADIO_CLIENT_SECRET` of infra-keycloak |
| | `APP_SITES__UYERADIO__MAX_BODY_BYTES` | `8388608` |

PgBouncer pools by transaction. The driver's prepared statements work there because it runs with `max_prepared_statements` above 0; the server keeps no other session state.

Set the uye-gate variables of the site together: an incomplete site stops uye-gate for every site.

## Edge

| Path of `radio.uye.rocks` | Upstream | Notes |
| --- | --- | --- |
| `/auth/` | uye-gate | `client_max_body_size 128k`; never log the query string, it carries a one-time code |
| `/api/` | uye-gate | `client_max_body_size 8m` |
| `/api/v1/public/` | client | no buffering, `proxy_read_timeout 1h` (server-sent events) |
| `/stream/` | client | no buffering, `proxy_read_timeout 1h`, `send_timeout 1h`, no access log |
| everything else | client | |

Keep the original `Host` and overwrite the `X-Forwarded-*` headers. Do not route `/internal/`, `/metrics`, `/live` or `/ready` to uye-gate or to the server; the client answers 404 for them.

The client image sends the Content Security Policy and the other security headers ([client/nginx](../client/nginx/security-headers.conf.template)). The edge adds HSTS and `X-Request-ID` and no CSP of its own: two policies would both apply.

`/metrics` is scraped over `telemetry-net`: Alloy finds the server by its labels `uye.telemetry.scrape`, `uye.telemetry.port` (`8020`) and `uye.telemetry.job` (`uyeradio`) and calls it by container IP, so this path alone answers under any host name.

## Merge order

The site opens only after registration is open: its `sign_up` button is always visible. Nothing links to `radio.uye.rocks` before the last step.

| Step | Repository and branch | What to do | Status |
| --- | --- | --- | --- |
| 1 | infra-postgres `feat/uyeradio-tenant` | Merge, then run `postgres.yml` of infra-ansible: database `uyeradio`, roles `uyeradio_owner` and `uyeradio_app` | not merged |
| 2 | infra-keycloak `feat/uyeradio-client` | Merge: the client `uyeradio`, its theme and the name. The client stays disabled until step 5 | not merged |
| 3 | uye-gate `feat/register` | Merge: `GET /auth/register` | not merged |
| 4 | uyeradio `main` | Push, wait for CI, make the four packages public | not pushed |
| 5 | infra-ansible `feat/uyeradio` | Merge, then run `edge-prepare.yml` and `uyeradio.yml`. Never earlier: its role playbooks stop while `origin/main` of uyeradio has no channel list | not merged |
| 6 | none | [Import the avatars](#avatar-library) | |
| 7 | infra-edge and DNS of `auth` and `lexikon` | Make the login public, see [Public login](#public-login) | not public |
| 8 | infra-keycloak `feat/open-registration` | Merge once its conditions are met, see [Open registration](#open-registration) | not merged |
| 9 | infra-edge `feat/uyeradio-site` | Create the DNS record of `radio.uye.rocks`, then merge. This opens the site | not merged |

After step 5, `http://127.0.0.1:8022/api/v1/public/channels` on the server lists two channels. After step 9, check from a mobile network: both channels play (the fallback chord until the music is connected), registration and sign in work, `/internal/tracks`, `/ready` and `/stream/status-json.xsl` answer 404.

Outside infra-ansible, generate the secrets by hand ([README "Credentials"](../README.md#credentials)).

### Public login

Visitors log in and register at `auth.uye.rocks`, and the registration form links to `https://lexikon.uye.rocks/privacy`. Both hosts are private today: infra-edge allows only LAN and WireGuard (`auth-public-access.conf`, `lexikon-public-access.conf`), and neither has a public DNS record. Steps 6 to 10 of [infra-keycloak, "Stage 4E"](https://github.com/uye-ltd/infra-keycloak/blob/main/docs/rollout.md#stage-4e-opening-auth-and-lexikon-to-the-internet) open them, in the order given there; its steps 9 to 11 need the owner's explicit consent.

Opening `radio.uye.rocks` earlier gives public listening, but `sign_in` and `sign_up` do not work outside LAN and WireGuard.

## Connect the music

Not connected yet. Until then both channels play the fallback chord, `current` is null and nothing else is affected.

1. **Mount the music.** The host directories (`/data/russian_ark`, `/data/terra_incognita`) go read-only under `/music/`, the same way into `uyeradio-server` and `uyeradio-liquidsoap`, for example `/data/russian_ark` as `/music/russian_ark`. List them in `uye_deploy_uyeradio_music_paths` in the `host_vars` of infra-ansible. uid 10001 must be able to read them. Changing mounts recreates both containers.
2. **Write the rules** in `uye_deploy_uyeradio_playlist_rules`, in the same `host_vars`. infra-ansible writes the rules file from it and overwrites an edit made on the server. Which folders feed which channel is still to be decided. The keys are channel slugs; [server/docs/radio.md](../server/docs/radio.md#playlist-rules) describes them and [server/playlist-rules.example.json](../server/playlist-rules.example.json) is an example. `include` is relative to `/music`.

   ```yaml
   uye_deploy_uyeradio_playlist_rules:
     traumprinz:
       include: ["<folder>/<subfolder>"]
       exclude: ["*/samples/*"]
   ```

3. **Run `uyeradio.yml`.** It installs the mounts and the rules and builds the playlists; the server also builds them at start and daily. By hand, in the server container: `python -m app.tools.build_playlists`.
4. **Check.** The command logs `playlist_built` with `result` (`written`, `unchanged` or `empty`) and the number of tracks for each channel. `empty` means no file matched. `playlist_failed` gives the reason, such as a wrong `include`; the channel then keeps its playlist and the command fails. Within seconds `/api/v1/public/channels` shows `current` for the channel.

No release and no restart of Liquidsoap is needed when a playlist appears or changes: it checks the files every 5 seconds. The rules file is read at every build, so new rules need no restart either; its directory is mounted, not the single file, so that a replaced file is seen.

### Playlist rules

A channel with a rule has its playlist rewritten entirely; a channel without one is never touched, so a playlist written by hand stays. A playlist is replaced only when its set of tracks changes, and never by an empty one.

## Avatar library

The 999 pictures stay outside Git. Run `playbooks/uyeradio-avatars.yml` of infra-ansible once with `-e uyeradio_avatars=<their directory on the control machine>`. Outside infra-ansible, run `python -m app.tools.import_avatars /import` in the server image, with a directory that uid 10001 can read at `/import` and the data volume at `/data`. Running it again changes nothing.

New accounts get three random pictures; with an empty library they show a grey square.

## Open registration

`sign_up` ends at an error page of Keycloak until registration is open, so it opens before the site does ([Merge order](#merge-order)). Before merging infra-keycloak `feat/open-registration`, which opens the whole realm `uye` and not only the radio:

1. Create the Turnstile keys ([README "Credentials"](../README.md#turnstile)) and give the config job both `TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET_KEY`. The job refuses to open registration without them.
2. Make the login and the privacy page public ([Public login](#public-login)).

Accounts of uyepress and Lexikon work and are asked for a name at their first login.

## Backup

Back up the Postgres database `uyeradio`: accounts, their pictures and saved tracks. Covers come back with new plays, playlists with the generator and the avatar library with the import. The rules file and the secrets belong to infra-ansible.

## Rollback

Set the earlier image digests or SHA tags and recreate the containers. A release with a database migration cannot be rolled back by the image alone.
