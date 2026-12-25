from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol, final
from uuid import UUID


@final
@dataclass(frozen=True, slots=True)
class ScheduledTrack:
    """A track of the catalogue in an airing."""

    key: str
    title: str
    artist: str
    duration_ms: int


@final
@dataclass(frozen=True, slots=True)
class Airing:
    """A programme on air; `hard` starts at the exact second, else after the current track."""

    id: UUID
    starts_at: datetime
    ends_at: datetime
    hard: bool
    tracks: tuple[ScheduledTrack, ...]


@final
@dataclass(frozen=True, slots=True)
class Day:
    """A snapshot of what a channel plays on one UTC day."""

    channel_id: int
    date: date
    version: int
    airings: tuple[Airing, ...]


class DayRepository(Protocol):
    """The days received from uyecast."""

    async def replace(self, day: Day) -> bool:
        """Store a day; False when the stored version is as high or higher."""
        ...

    async def airings(self, channel_id: int, since: date) -> Sequence[Airing]:
        """Return the airings of a channel from a day on, in order."""
        ...

    async def delete_before(self, day: date) -> int:
        """Delete the days before one."""
        ...


@final
@dataclass(frozen=True, slots=True)
class TrackFile:
    """The audio of a track: its absolute path and real length in seconds."""

    path: str
    duration: float

    # Other audio in place of the track, to be cut to the track's length.
    stand_in: bool = False


class TrackFiles(Protocol):
    """Find the audio of catalogue tracks."""

    async def locate(self, keys: Collection[str]) -> Mapping[str, TrackFile]:
        """Return the files of the keys that have one."""
        ...


@final
@dataclass(frozen=True, slots=True)
class PlayoutTrack:
    """A track as liquidsoap reads it; the fields are those of `<slug>.schedule.json`."""

    key: str
    path: str
    duration: float
    play: float | None
    title: str
    artist: str


@final
@dataclass(frozen=True, slots=True)
class PlayoutAiring:
    """An airing as liquidsoap reads it, with Unix times."""

    id: str
    start: float
    end: float
    hard: bool
    tracks: tuple[PlayoutTrack, ...]


def to_playout(
    airings: Sequence[Airing],
    files: Mapping[str, TrackFile],
) -> tuple[PlayoutAiring, ...]:
    """Attach the files; tracks without one and airings without tracks are left out."""
    result = []
    for airing in airings:
        tracks = tuple(
            _playout_track(track, files[track.key]) for track in airing.tracks if track.key in files
        )
        if tracks:
            start, end = airing.starts_at.timestamp(), airing.ends_at.timestamp()
            result.append(PlayoutAiring(str(airing.id), start, end, airing.hard, tracks))
    return tuple(result)


def _playout_track(track: ScheduledTrack, file: TrackFile) -> PlayoutTrack:
    wanted = track.duration_ms / 1000
    return PlayoutTrack(
        key=track.key,
        path=file.path,
        duration=file.duration,
        play=wanted if file.stand_in and wanted < file.duration else None,
        title=track.title,
        artist=track.artist,
    )
