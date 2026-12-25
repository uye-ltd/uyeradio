# Radio

The contract with `stream/` and `client/` is [docs/agents/streaming.md](../../docs/agents/streaming.md).

## Directories

| Setting | Image default | Access | Contents |
| --- | --- | --- | --- |
| `UYERADIO_MUSIC_DIR` | `/music` | read | The music, at the same path as in liquidsoap |
| `UYERADIO_PLAYLISTS_DIR` | `/playlists` | write | What liquidsoap reads: generated `<slug>.m3u8`, `<slug>.schedule.json` and `channels.json` |
| `UYERADIO_DATA_DIR` | `/data` | write | `covers/` and `avatars/library/` |
| `UYERADIO_CHANNELS_FILE` | `/etc/uyeradio/channels.json` | read | The default channel list |

The container runs as uid 10001. Accounts, their avatars, saved tracks and plays are in Postgres. Covers are recreated by new plays and the library by the import below, so only Postgres needs a backup.

## Channel list

`Broadcast` (`app/services/broadcast.py`) takes the list from the table `channel_list`, else the default file, gives it to `Radio` and writes it for liquidsoap. A list is stored only when its version is higher than the stored one. Lists and days arrive over the [broker](broker.md).

## Schedule

`Broadcast` stores a day of a channel in `schedule_days` when its version is higher than the stored one, and writes `<slug>.schedule.json` from all days it knows, without the airings that ended over an hour ago. The daily run deletes days older than a week. A day of a channel that is not in the list waits for it.

`TrackFiles` (`app/services/schedule.py`) finds the audio of a track. Its only implementation, `DemoTracks`, plays the mp3 files of `UYERADIO_DEMO_AUDIO_DIR` by the "Demo audio" rule of the [message contract](../../docs/contracts/README.md), cut to the length of the track; a longer track ends with the file. uyecast previews the same audio when its own directory holds the same files. Tracks without a file are left out, and so are airings without tracks: the playlist plays there.

The files are written at start, after every change and every 5 minutes, and only when their content differs. A failure is logged as `playout_not_updated`; liquidsoap goes on with the files it has.

## Playlist rules

`UYERADIO_PLAYLIST_RULES_FILE` points at a JSON object keyed by channel slug; [playlist-rules.example.json](../playlist-rules.example.json) is an example.

| Key | Meaning | Default |
| --- | --- | --- |
| `include` | Folders relative to the music directory, searched recursively | required |
| `exclude` | Shell patterns (`*` also matches `/`) for paths relative to the music directory, ignoring case; a folder is not read when a pattern ending in `*` matches it | none |
| `extensions` | File extensions to take | `flac`, `m4a`, `mp3`, `ogg`, `opus` |
| `limit` | Keep only this many of the most recently modified tracks | no limit |

A channel with a rule has its playlist rewritten entirely; a channel without one is never touched. A playlist is replaced only when its set of tracks changes, and never by an empty one. Hidden files, links that lead outside the music directory, broken links, and names that do not fit on a UTF-8 line are skipped.

A channel fails, and keeps the playlist it has, when its rule is invalid, when an include folder or a folder below it is missing or unreadable, or when the playlist cannot be written; the other channels are still built. A rule for an unknown channel fails too. The log then has `playlist_failed` with the reason, `app_channel_playlist_built` is 0, and the command below ends with a non-zero status. An include folder that exists but is empty, like the mount point of a missing disk, only has no tracks: name a folder below the mount point.

The jobs run at startup and every day at `UYERADIO_SCHEDULE__DAILY_AT` (UTC). To rebuild at once:

```bash
python -m app.tools.build_playlists
```

## Avatar library

```bash
python -m app.tools.import_avatars <directory>
```

Takes files named `<number>.jpg`, `.jpeg` or `.png`, crops them to 600x600 WebP and stores them under `<data dir>/avatars/library/`. Running it again changes nothing. New accounts get three random library avatars; with an empty library they show a grey square.

## Pictures

Uploaded avatars, imported avatars and the covers in music files go through `app/infra/images.py`. It decodes one picture at a time in the whole process and takes up to 25 megapixels as JPEG or PNG and 10 as WebP, GIF, BMP or TIFF, at most 20,000 pixels on a side. The largest allowed picture raises the memory of the server by about 200 MiB. A track whose cover is refused gets a standard cover.

## Cleanup

The daily run deletes plays older than `UYERADIO_PLAY_RETENTION_DAYS` and covers that no play uses. Saved tracks keep their own copy of the metadata.

## Local login

With `UYERADIO_DEV_USER` set, `GET /auth/login` and `/auth/register` (`?next=` a site path) sign that demo user in and answer 303, and `POST /auth/logout` answers 204. They stand in for uye-gate; the server refuses to start with the setting when `UYERADIO_ENVIRONMENT=production`.

## Host names

`UYERADIO_ALLOWED_HOSTS` must hold every host name that callers use: the public one, and `server` for the track webhook and uye-gate on the internal network.
