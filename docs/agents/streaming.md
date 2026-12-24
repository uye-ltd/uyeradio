# Streaming contract

The boundary between `stream/`, `server/` and `client/`. Change all sides in one commit.

## Channels

`channels/channels.json` is the only channel list. `server` and `liquidsoap` mount it read-only; the client gets channels from the API. `id` is a positive integer used in page URLs, `slug` (`^[a-z0-9-]+$`) names the Icecast mount and the playlist, `color` is `blue` or `red`.

| What | Where |
| --- | --- |
| Icecast mount | `/<slug>` on port 8000 of the container |
| Public stream URL | `/stream/<slug>` (nginx removes `/stream`) |
| Playlist | `<playlists dir>/<slug>.m3u8`, UTF-8, one absolute path per line |
| Music | the same path (`/music`, read-only) in the `server` and `liquidsoap` containers |
| Playlists | `/playlists`; writable for `server`, read-only for `liquidsoap` |
| Format | MP3, 320 kbit/s, 44.1 kHz, stereo |

Liquidsoap checks each playlist every 5 seconds and reloads it when the file changes; the current track plays to its end. Lines that do not start with `/` are ignored. Each round is shuffled anew. With no playable track (missing or empty playlist, broken files) the channel plays the bundled fallback, a synthesized chord, and reports nothing. Music returns as soon as a playable track appears.

Channels with `crossfade` mix the last 10 seconds of a track with the start of the next one (fade-out 5 s, fade-in 7 s).

## Track webhook

`POST /internal/tracks` on the `server` container, reachable only from the internal network, never through the edge or the client nginx.

- Header `Authorization: Bearer <secret>`. The secret is `UYERADIO_STREAM_SECRET` in both containers.
- Sent when a track starts, then every 30 seconds with the same body. Timeout 5 seconds, in the background, no retry besides the next repeat.
- `server` must accept the host name of the URL: its `UYERADIO_ALLOWED_HOSTS` holds `server` besides the public name.
- `204` on success, also for a repeat. `401` wrong secret, `404` unknown channel, `422` invalid body or a path outside the music directory.

```json
{
  "channel": "traumprinz",
  "path": "/music/a/b.flac",
  "started_at": 1767225600.0,
  "title": "", "artist": "", "album": "", "year": "", "label": ""
}
```

`started_at` is Unix time in seconds and does not change between repeats: `(channel, started_at, path)` identifies a play. With crossfade, a track starts when its fade-in begins, 10 seconds before the previous track ends. Text fields are UTF-8 strings, empty when the tag is missing. `year` is the four-digit year of the `year` or `date` tag. `label` comes from the `comment` tag, as in the original.

CP1251 text in ID3 frames that declare ISO-8859-1 is restored: a text field with three or more accented letters in a row counts as CP1251.

## Containers

Both images run as uid 10001 with a read-only root filesystem and a tmpfs on `/tmp`, log to the container output, and exit at start when a required variable is missing. Music and playlists must be readable by that uid.

| Variable | Image | Value |
| --- | --- | --- |
| `UYERADIO_ICECAST_SOURCE_PASSWORD` | icecast, liquidsoap | Required, the same in both |
| `UYERADIO_ICECAST_ADMIN_PASSWORD` | icecast | Required, user `admin` |
| `UYERADIO_STREAM_SECRET` | liquidsoap, server | Required |
| `UYERADIO_TRACK_WEBHOOK_URL` | liquidsoap | Default `http://server:8020/internal/tracks` |
| `UYERADIO_ICECAST_HOST`, `UYERADIO_ICECAST_PORT` | liquidsoap | Default `icecast`, `8000` |

Liquidsoap reads `/etc/uyeradio/channels.json`, `/music` and `/playlists`. Restart it after a change of the channel list. It is healthy while every channel is connected to Icecast.

`GET http://icecast:8000/status-json.xsl` needs no password and returns `icestats.source`: one object per live mount with `listenurl` and `listeners`. The key is missing without mounts and holds an object instead of a list for a single mount. The client nginx must proxy only `/stream/<slug>`: the status page and `/admin/` stay internal.

`stream/test_stream.py` tests both images together (Docker, ffmpeg, Python 3.14+; about 75 seconds). `scripts/demo-music.sh` generates demo tracks and playlists.

## Public API

No login. nginx sends these paths straight to `server`, bypassing uye-gate.

`GET /api/v1/public/channels`

```json
{"channels": [{
  "id": 1, "slug": "traumprinz", "color": "blue", "tags": ["..."],
  "stream_url": "/stream/traumprinz",
  "current": {"play_id": "uuid", "title": "", "artist": "", "album": "", "year": "", "label": "",
              "started_at": "2026-01-01T00:00:00Z"},
  "covers": ["/api/v1/public/covers/<hash>.webp"]
}]}
```

`current` is null until the first report, and again once no report has come for 90 seconds (three missed repeats): the channel is silent. A silent channel keeps its covers, and the next repeat brings `current` back without a new play. After a restart the server shows the last stored track for the same 90 seconds. `covers` has up to three URLs, newest first: the latest track, then the two before it. The file path is never sent to clients.

`GET /api/v1/public/events` is `text/event-stream`. On connect it sends one `channel` event per channel, then one on every track change and when a channel falls silent (within 5 seconds) or comes back. `data` is one channel object as above; `id` is not used, a reconnect gets the full state again. A comment line is sent every 15 seconds.

`GET /api/v1/public/covers/{hash}.webp`: `Cache-Control: public, max-age=31536000, immutable`.

The client watches the events with `EventSource`, replaces a permanently closed one with backoff, and connects to `stream_url` only while playing. While `current` is null it shows no track text and disables saving; playback goes on.

## Private API

Access token from uye-gate: audience `uyeradio-api`, identity `sub`, name in the claim `uyeradio_username` (2-32 characters, `^[A-Za-z0-9][A-Za-z0-9_-]*$`, unique ignoring case). Errors are problem+json, as in the rest of the server, with a `code` member where one is named below. Every `me` request can answer `403 username_required` and `409 username_taken`.

| Request | Result |
| --- | --- |
| `GET /api/v1/me` | Profile; creates the account on first use. `401` without a login, `403` code `username_required` without the claim, `409` code `username_taken` when another account has the name |
| `PATCH /api/v1/me` | multipart, one transaction: `bio` (up to 140), `avatar_number` (library number), `avatar_file` (JPEG or PNG), `delete_track_ids` (repeated). Returns the profile |
| `POST /api/v1/me/tracks` | `{"play_id": "uuid"}`: `201` saved, `200` already saved, `404` unknown play |
| `GET /api/v1/users/{username}` | Profile, login required |
| `GET /api/v1/users/{username}/avatars/{1..3}` | Image, login required; 1 is the newest |

Profile: `{"username", "bio", "avatars": ["url", "url", "url"], "tracks": [{"id", "title", "artist", "album", "year", "label", "channel_id", "saved_at"}]}`, tracks newest first. Avatar URLs carry a version parameter, so a change is visible at once.

`PATCH` answers `422` for a long bio or an unknown library number (`invalid_field`) and a file that is unreadable or over 25 megapixels (`invalid_image`), and `413` for a file over 4 MiB (`image_too_large`); nothing changes then. An empty `bio` clears it; omit `avatar_number` to keep the picture.

If both `avatar_number` and `avatar_file` are sent, the file wins; an avatar change shifts 1 to 2 and 2 to 3 once.
