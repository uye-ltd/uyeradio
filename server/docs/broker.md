# Exchange with uyecast

The messages and the topology are the [contract](../../docs/contracts/README.md). The exchange runs only with `UYERADIO_BROKER__URL`; `/ready` reports `broker` as `ok`, `unavailable` or `disabled` and never fails because of it. The radio plays without it: the stored schedule while it lasts, then the playlists.

## Connection

A background task connects, declares the exchanges, the queues of both sides with their dead-letter queues and the bindings, then consumes and publishes. When the connection, a channel or the consumer ends, it starts over after 0.5 s, doubling up to 30 s. Requests never wait for the broker.

## Receiving

`uyeradio.schedule` is read one message at a time, in order. Days and the channel list are full snapshots:

- A version higher than the stored one is stored; another one changes nothing. The message is acknowledged after the commit.
- Then the files for liquidsoap are written. When that fails it is logged and the refresh writes them later ([radio.md](radio.md)).
- A message that does not match its schema, has times that are not UTC with `Z`, airings that overlap or leave their date, or anything the database cannot hold is rejected to `uyeradio.schedule.dlq`. The log names the field and the reason, not the content.
- While the database is down the message goes back to the queue after a growing wait.

A version counts from the start of uyecast's database. If that ever starts over, delete the rows of `schedule_days` and `channel_list` by hand, or the lower versions are ignored.

## Publishing

- Each play is a row of `plays`; `published_at` is null until the broker has it. The track webhook stores one row for all repeats, so a play is one message, with the `airing_id` and `track_key` of the schedule or null.
- The publisher looks every 5 s and sends the oldest first to `aired.<channel_id>`: persistent and mandatory, published once the broker confirms. A crash between the confirm and the commit sends a play again with the same `id`.
- A returned or unsent play stays, holds back the later ones, and is retried with the same backoff. The topology is declared again.

Noise and the fallback are not plays. Without a broker, plays wait in the table until the cleanup deletes them after `UYERADIO_PLAY_RETENTION_DAYS`; the first connection sends what is left. Plays from before the air log are never sent.
