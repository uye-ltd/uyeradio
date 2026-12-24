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

The radio does not depend on the server: it keeps playing while the server is down. Public pages do not depend on uye-gate or Keycloak.

## Images and releases

A push to `main` runs the checks, then builds and signs four images: `ghcr.io/uye-ltd/uyeradio-{server,client,icecast,liquidsoap}`, tagged with the commit SHA and then `latest` (`.github/workflows/deploy.yml`). The executor on the server installs them.

**What a release interrupts.** Every release changes all four digests, so all four containers are recreated and the radio is silent for a few seconds. The web player and the live updates reconnect by themselves; external players may not. Logins survive.

## Containers

| Service | Image user | Port | Volumes | Networks |
| --- | --- | --- | --- | --- |
| `uyeradio-server` | 10001 | 8020 | music (ro), playlists (rw), data at `/data`, channel list and rules (ro) | radio, `postgres-net`, `auth-net`, `gate-net`, metrics |
| `uyeradio-client` | root, drops to `nginx` | 80, published on loopback | none | radio, a non-internal network for the port |
| `uyeradio-icecast` | 10001 | 8000 | none | radio |
| `uyeradio-liquidsoap` | 10001 | none | music (ro), playlists (ro), channel list (ro) | radio |

"radio" is an internal network of the four containers. None of them needs a way out.

All run with a read-only root filesystem, a tmpfs on `/tmp`, `cap_drop: [ALL]` and `no-new-privileges`. The client also needs a tmpfs on `/var/cache/nginx` and `/var/run` and the capabilities `NET_BIND_SERVICE`, `CHOWN`, `SETUID`, `SETGID`. Healthchecks are part of the images. `GET /ready` of the server also checks Postgres.

| Volume | Path in the containers | Contents |
| --- | --- | --- |
| playlists | `/playlists` | Generated `<slug>.m3u8`; recreated by the generator |
| data | `/data` | `covers/` and the avatar library |
| music | `/music` | The music, at the same path in both containers, readable by uid 10001 |
| channel list | `/etc/uyeradio/channels.json` | A copy of [channels/channels.json](../channels/channels.json); the images do not contain it, so a change of the list has to reach infra-ansible too |
| rules | a directory, for example `/etc/uyeradio/rules` | `playlist-rules.json`, see [Connect the music](#connect-the-music) |

Named volumes get the right owner from the images when they are empty.

## Settings

Secrets are marked; [README "Credentials"](../README.md#credentials) explains how to get them. All server settings are listed in [server/.env.example](../server/.env.example).

| Container | Variable | Value |
| --- | --- | --- |
| server | `UYERADIO_ENVIRONMENT` | `production` |
| | `UYERADIO_DATABASE__URL` | secret, role `uyeradio_app` at `postgres:5432/uyeradio`, `postgresql+asyncpg://` |
| | `UYERADIO_DATABASE__MIGRATION_URL` | secret, role `uyeradio_owner`, `postgresql+psycopg://`; migrations run at start |
| | `UYERADIO_STREAM_SECRET` | secret, the same as liquidsoap's |
| | `UYERADIO_ALLOWED_HOSTS` | `["radio.uye.rocks","uyeradio-server"]`: uye-gate sends the public name, liquidsoap the service name |
| | `UYERADIO_KEYCLOAK__ISSUER` | `https://auth.uye.rocks/realms/uye` |
| | `UYERADIO_KEYCLOAK__INTERNAL_URL` | `http://keycloak:8080/realms/uye` |
| | `UYERADIO_ICECAST_STATUS_URL` | `http://uyeradio-icecast:8000/status-json.xsl` |
| | `UYERADIO_PLAYLIST_RULES_FILE` | `/etc/uyeradio/rules/playlist-rules.json` |
| | `UYERADIO_OTLP_ENDPOINT` | optional trace endpoint |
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

Serve HTTP/2: each tab holds two long connections, the stream and the events, and over HTTP/1.1 a browser opens only six per host.

The client image sends the Content Security Policy and the other security headers ([client/nginx](../client/nginx/security-headers.conf.template)). The edge adds HSTS and `X-Request-ID` and no CSP of its own: two policies would both apply.

Prometheus scrapes `http://uyeradio-server:8020/metrics` on the internal network.

## Merge order

The site opens only after registration is open: its `sign_up` button is always visible and leads to an error page of Keycloak until then. Step 7 therefore comes last, and nothing links to `radio.uye.rocks` before it.

| Step | Repository and branch | Status |
| --- | --- | --- |
| 1 | infra-postgres `feat/uyeradio-tenant`: database `uyeradio`, roles `uyeradio_owner` and `uyeradio_app` | not written yet |
| 2 | infra-keycloak `feat/uyeradio-client`: client `uyeradio`, its theme and the name | not merged |
| 3 | uye-gate `feat/register`: `GET /auth/register` | not merged |
| 4 | uyeradio `main`: the first push builds the images | not pushed |
| 5 | infra-ansible `feat/uyeradio`: manifests, networks, volumes, secrets, the site in uye-gate | not written yet |
| 6 | infra-keycloak `feat/open-registration` | not merged, see [Open registration](#open-registration) |
| 7 | infra-edge `feat/uyeradio-site`: `radio.uye.rocks` | not written yet |

## First deploy

1. Merge and release infra-postgres; run its playbook so the database and roles exist.
2. Generate the secrets ([README "Credentials"](../README.md#credentials)).
3. Merge infra-keycloak and give its config job `UYERADIO_CLIENT_SECRET`; without it the client stays disabled.
4. Merge uye-gate and release it.
5. Push uyeradio `main` and wait for the four images.
6. Merge infra-ansible and run its playbook. It puts the channel list and a rules file containing `{}` on the host.
7. [Import the avatars](#avatar-library).
8. [Open registration](#open-registration).
9. Point the DNS of `radio.uye.rocks` at the server, then merge infra-edge. This opens the site.
10. Check: both channels play (the fallback chord until the music is connected), `https://radio.uye.rocks/api/v1/public/channels` lists two channels, registration and sign in work, `/internal/tracks`, `/ready` and `/stream/status-json.xsl` answer 404.

## Connect the music

Not connected yet. Until then both channels play the fallback chord, `current` is null and nothing else is affected.

1. **Mount the music.** The host directories (`/data/russian_ark`, `/data/terra_incognita`) go read-only under `/music/`, the same way into `uyeradio-server` and `uyeradio-liquidsoap`, for example `/data/russian_ark:/music/russian_ark:ro`. uid 10001 must be able to read them. Changing mounts recreates both containers.
2. **Fill the rules file.** Which folders feed which channel is still to be decided. The keys are channel slugs; [server/docs/radio.md](../server/docs/radio.md#playlist-rules) describes them and [server/playlist-rules.example.json](../server/playlist-rules.example.json) is an example. `include` is relative to `/music`.

   ```json
   {"traumprinz": {"include": ["<folder>/<subfolder>"], "exclude": ["*/samples/*"]}}
   ```

3. **Build the playlists** (the server also does it at start and daily):

   ```bash
   docker compose exec uyeradio-server python -m app.tools.build_playlists
   ```

4. **Check.** The command logs `playlist_built` with `result` (`written`, `unchanged` or `empty`) and the number of tracks for each channel. `empty` means no file matched. `playlist_failed` gives the reason, such as a wrong `include`; the channel then keeps its playlist and the command fails. Within seconds `/api/v1/public/channels` shows `current` for the channel.

No release and no restart of Liquidsoap is needed when a playlist appears or changes: it checks the files every 5 seconds. A rules file is read at every build, so editing it needs no restart either; mount its directory, not the single file, so that an editor's replacement is seen.

### Playlist rules

A channel with a rule has its playlist rewritten entirely; a channel without one is never touched, so a playlist written by hand stays. A playlist is replaced only when its set of tracks changes, and never by an empty one.

## Avatar library

The 999 pictures stay outside Git. Copy them to the host and import them into the data volume; running it again changes nothing.

```bash
docker compose run --rm --volume /path/to/avatars:/import:ro uyeradio-server \
  python -m app.tools.import_avatars /import
```

New accounts get three random pictures; with an empty library they show a grey square.

## Open registration

Registration opens before the site does ([Merge order](#merge-order)). Before merging infra-keycloak `feat/open-registration`, which opens the whole realm `uye` and not only the radio:

1. Create the Turnstile keys ([README "Credentials"](../README.md#turnstile)) and give the config job both `TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET_KEY`. The job refuses to open registration without them.
2. Publish the privacy page `https://lexikon.uye.rocks/privacy`, which the registration form links to.

Accounts of uyepress and Lexikon work and are asked for a name at their first login.

## Backup

Back up the Postgres database `uyeradio`: accounts, their pictures and saved tracks. Covers come back with new plays, playlists with the generator and the avatar library with the import. The rules file and the secrets belong to infra-ansible.

## Rollback

Set the earlier image digests or SHA tags and recreate the containers. A release with a database migration cannot be rolled back by the image alone.
