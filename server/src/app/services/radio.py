import asyncio
import math
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Final, Protocol, final
from uuid import UUID, uuid4

from app.services.channels import Channel
from app.services.errors import InvalidInputError, NotFoundError
from app.services.events import Broadcaster, Subscription
from app.services.unit_of_work import UnitOfWork

# The current track and the two before it.
RECENT_PLAYS: Final[int] = 3

# Liquidsoap repeats a report every 30 seconds; three missed ones mean that no music plays.
SILENCE_SECONDS: Final[float] = 90.0
SILENCE_CHECK_SECONDS: Final[float] = 5.0

MAX_TEXT_LENGTH: Final[int] = 500


@final
@dataclass(frozen=True, slots=True)
class TrackTags:
    """Text tags of a track; empty when the file has none."""

    title: str = ""
    artist: str = ""
    album: str = ""
    year: str = ""
    label: str = ""


@final
@dataclass(frozen=True, slots=True)
class Play:
    """One track that a channel started."""

    id: UUID
    channel_id: int
    path: str
    started_at: datetime
    cover: str
    tags: TrackTags

    # None for music outside the schedule.
    airing_id: UUID | None = None
    track_key: str | None = None


@final
@dataclass(frozen=True, slots=True)
class TrackReport:
    """What liquidsoap says when a track starts, and repeats while it plays."""

    channel: str
    path: str
    started_at: datetime
    tags: TrackTags

    # None for music outside the schedule.
    airing_id: UUID | None = None
    track_key: str | None = None


@final
@dataclass(frozen=True, slots=True)
class ChannelState:
    """A channel and its recent plays, newest first."""

    channel: Channel
    plays: Sequence[Play]

    # Whether the newest play is on air; False once the reports have stopped.
    on_air: bool

    @property
    def current(self) -> Play | None:
        """The play on air."""
        return self.plays[0] if self.on_air and self.plays else None


class PlayRepository(Protocol):
    """Stored plays."""

    async def exists(self, channel_id: int, started_at: datetime, path: str) -> bool:
        """Report whether this play was stored before."""
        ...

    async def add(self, play: Play) -> bool:
        """Store a play; False when it was stored meanwhile."""
        ...

    async def recent(self, channel_id: int, limit: int) -> Sequence[Play]:
        """Return the latest plays of a channel, newest first."""
        ...

    async def get(self, play_id: UUID) -> Play | None:
        """Return one play."""
        ...

    async def delete_before(self, moment: datetime) -> int:
        """Delete plays that started before the moment."""
        ...

    async def covers(self) -> set[str]:
        """Return the digests of every cover in use."""
        ...

    async def unpublished(self, limit: int) -> Sequence[Play]:
        """Return the oldest plays that uyecast has not got yet."""
        ...

    async def mark_published(self, play_ids: Sequence[UUID], at: datetime) -> None:
        """Record that uyecast gets the plays."""
        ...

    async def pending(self) -> int:
        """Count the plays that uyecast has not got yet."""
        ...


class RadioUnitOfWork(UnitOfWork, Protocol):
    """A transaction on the plays."""

    @property
    def plays(self) -> PlayRepository:
        """Stored plays."""
        ...


class MusicLibrary(Protocol):
    """The music directory."""

    async def locate(self, path: str) -> Path | None:
        """Resolve a path, links included; None when it leads outside the directory."""
        ...


class CoverStore(Protocol):
    """Cover pictures, named by the hash of their content."""

    async def cover_for(self, file: Path, key: str) -> str:
        """Store the track's cover, or a default chosen by `key`, and return its digest."""
        ...

    async def prune(self, used: set[str]) -> int:
        """Delete covers that no play uses, except those just written."""
        ...


@final
class UnknownChannelError(NotFoundError):
    """The channel list has no such channel."""

    def __init__(self, slug: str) -> None:
        super().__init__(f"Unknown channel {slug!r}")


@final
class OutsideLibraryError(InvalidInputError):
    """The reported file is not inside the music directory."""

    def __init__(self) -> None:
        super().__init__("The path does not lead into the music directory")


def clean_text(value: str) -> str:
    """Drop what the database cannot store, and limit the length."""
    encoded = value.replace("\x00", "").encode("utf-8", errors="replace")
    return encoded.decode("utf-8")[:MAX_TEXT_LENGTH]


def clean_tags(tags: TrackTags) -> TrackTags:
    """Clean every text of a track."""
    return replace(
        tags,
        title=clean_text(tags.title),
        artist=clean_text(tags.artist),
        album=clean_text(tags.album),
        year=clean_text(tags.year),
        label=clean_text(tags.label),
    )


@final
class Radio:
    """Record what the channels play and tell the listeners."""

    def __init__(
        self,
        channels: Sequence[Channel],
        unit_of_work: Callable[[], RadioUnitOfWork],
        library: MusicLibrary,
        covers: CoverStore,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._channels = {channel.slug: channel for channel in channels}
        self._unit_of_work = unit_of_work
        self._library = library
        self._covers = covers
        self._clock = clock
        self._events: Broadcaster[ChannelState] = Broadcaster()

        # When each channel reported last; after a start the stored plays get the same time.
        self._heard = dict.fromkeys(self._channels, clock())

        # Held while a state is read and published, so listeners never go back in time.
        self._publishing = asyncio.Lock()

        # What every listener knows about a channel at least; a different state is still to be sent.
        self._announced: dict[str, ChannelState] = {}

    @property
    def listeners(self) -> int:
        """Number of open event streams."""
        return self._events.size

    @property
    def channels(self) -> Sequence[Channel]:
        """The channel list."""
        return tuple(self._channels.values())

    def set_channels(self, channels: Sequence[Channel]) -> None:
        """Replace the channel list and end the event streams, so that listeners get the new one."""
        if tuple(channels) == self.channels:
            return
        self._channels = {channel.slug: channel for channel in channels}
        self._heard = {
            slug: moment for slug, moment in self._heard.items() if slug in self._channels
        }
        self._announced.clear()
        self._events.disconnect()

    async def report(self, report: TrackReport) -> None:
        """Store a track that started, and tell the listeners unless they know it already."""
        channel = self._channels.get(report.channel)
        if channel is None:
            raise UnknownChannelError(report.channel)
        file = await self._library.locate(report.path)
        if file is None:
            raise OutsideLibraryError

        async with self._unit_of_work() as uow:
            known = await uow.plays.exists(channel.id, report.started_at, report.path)
        if not known:
            await self._store(channel, report, file)
        self._heard[channel.slug] = self._clock()

        # A repeat makes up for an announcement that failed after the play was stored.
        await self._announce(channel)

    async def states(self) -> Sequence[ChannelState]:
        """Return every channel with its recent plays."""
        return [await self._state(channel) for channel in self._channels.values()]

    @asynccontextmanager
    async def listen(
        self,
    ) -> AsyncIterator[tuple[Sequence[ChannelState], Subscription[ChannelState]]]:
        """Give the current states and a subscription to the changes that follow them."""
        subscription: Subscription[ChannelState] | None = None
        try:
            async with self._publishing:
                subscription = self._events.subscribe()
                states = await self.states()
                for state in states:
                    self._announced.setdefault(state.channel.slug, state)
            yield states, subscription
        finally:
            if subscription is not None:
                self._events.unsubscribe(subscription)

    async def announce_silence(self) -> None:
        """Tell the listeners which channels stopped reporting."""
        async with self._publishing:
            for slug, state in self._announced.items():
                if state.current is not None and not self._on_air(slug):
                    self._publish(replace(state, on_air=False))

    async def watch(self, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> None:
        """Announce silent channels until cancelled."""
        while True:
            await sleep(SILENCE_CHECK_SECONDS)
            await self.announce_silence()

    def close(self) -> None:
        """End the event streams."""
        self._events.close()

    async def unpublished(self) -> int:
        """Count the plays that wait for the broker."""
        async with self._unit_of_work() as uow:
            return await uow.plays.pending()

    async def cleanup(self, now: datetime, retention: timedelta) -> tuple[int, int]:
        """Forget old plays, then delete the covers that nothing uses."""
        async with self._unit_of_work() as uow:
            plays = await uow.plays.delete_before(now - retention)
            used = await uow.plays.covers()
            await uow.commit()
        return plays, await self._covers.prune(used)

    async def _store(self, channel: Channel, report: TrackReport, file: Path) -> None:
        # No transaction is open while the file is read.
        key = f"{channel.slug}\n{report.started_at.isoformat()}\n{report.path}"
        play = Play(
            id=uuid4(),
            channel_id=channel.id,
            path=report.path,
            started_at=report.started_at,
            cover=await self._covers.cover_for(file, key),
            tags=clean_tags(report.tags),
            airing_id=report.airing_id,
            track_key=report.track_key,
        )
        async with self._unit_of_work() as uow:
            await uow.plays.add(play)
            await uow.commit()

    async def _announce(self, channel: Channel) -> None:
        async with self._publishing:
            state = await self._state(channel)
            if state != self._announced.get(channel.slug):
                self._publish(state)

    def _publish(self, state: ChannelState) -> None:
        self._events.publish(state)
        self._announced[state.channel.slug] = state

    def _on_air(self, slug: str) -> bool:
        return self._clock() - self._heard.get(slug, -math.inf) < SILENCE_SECONDS

    async def _state(self, channel: Channel) -> ChannelState:
        async with self._unit_of_work() as uow:
            plays = await uow.plays.recent(channel.id, RECENT_PLAYS)
        return ChannelState(channel, tuple(plays), self._on_air(channel.slug))
