import asyncio
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta
from typing import Final, Protocol, final

from app.services.channels import Channel, ChannelListRepository, ChannelSnapshot
from app.services.radio import Radio
from app.services.schedule import (
    Day,
    DayRepository,
    PlayoutAiring,
    TrackFiles,
    to_playout,
)
from app.services.unit_of_work import UnitOfWork

# How long an airing stays in the files after its end, and a day in the database.
AIRING_KEPT: Final[timedelta] = timedelta(hours=1)
DAY_KEPT: Final[timedelta] = timedelta(days=7)


class BroadcastUnitOfWork(UnitOfWork, Protocol):
    """A transaction on what uyecast has sent."""

    @property
    def channel_list(self) -> ChannelListRepository:
        """The stored channel list."""
        ...

    @property
    def days(self) -> DayRepository:
        """The stored days."""
        ...


class PlayoutFiles(Protocol):
    """The files that tell liquidsoap what to play; one with the same content is left alone."""

    async def write_channels(self, channels: Sequence[Channel]) -> None:
        """Replace the channel list."""
        ...

    async def write_schedule(self, slug: str, airings: Sequence[PlayoutAiring]) -> None:
        """Replace the schedule of a channel."""
        ...


@final
class Broadcast:
    """Keep what uyecast sends, and hand it to the radio and to liquidsoap."""

    def __init__(
        self,
        radio: Radio,
        unit_of_work: Callable[[], BroadcastUnitOfWork],
        files: PlayoutFiles,
        tracks: TrackFiles,
        clock: Callable[[], datetime],
    ) -> None:
        self._radio = radio
        self._unit_of_work = unit_of_work
        self._files = files
        self._tracks = tracks
        self._clock = clock
        self._schedule_ends: dict[str, float] = {}

        # Held from reading the database to the end of writing, so old content never wins.
        self._writing = asyncio.Lock()

    @property
    def schedule_ends(self) -> Mapping[str, float]:
        """When the schedule of each channel ends, as Unix time; 0 without a schedule."""
        return self._schedule_ends

    async def apply(self, snapshot: Day | ChannelSnapshot) -> bool:
        """Apply what uyecast sent; False when it is not newer than what is known."""
        if isinstance(snapshot, Day):
            return await self.apply_day(snapshot)
        return await self.apply_channels(snapshot.version, snapshot.channels)

    async def apply_channels(self, version: int, channels: Sequence[Channel]) -> bool:
        """Store a channel list; False when it is not newer. Then bring everything up to date."""
        async with self._unit_of_work() as uow:
            stored = await uow.channel_list.replace(version, channels)
            await uow.commit()

        # Also for a repeat: its first delivery may have failed after the commit.
        await self.refresh()
        return stored

    async def apply_day(self, day: Day) -> bool:
        """Store a day; False when it is not newer. Then write the schedule of its channel."""
        async with self._unit_of_work() as uow:
            stored = await uow.days.replace(day)
            await uow.commit()

        async with self._writing:
            for channel in self._radio.channels:
                if channel.id == day.channel_id:
                    await self._write_schedule(channel)
        return stored

    async def refresh(self) -> None:
        """Bring the radio and the files in line with the database and the audio files."""
        async with self._writing:
            async with self._unit_of_work() as uow:
                channels = await uow.channel_list.get()
            if channels is not None:
                self._radio.set_channels(channels)

            # Schedules first: liquidsoap may restart as soon as it sees the new list.
            self._schedule_ends = {}
            for channel in self._radio.channels:
                await self._write_schedule(channel)
            await self._files.write_channels(self._radio.channels)

    async def cleanup(self) -> int:
        """Forget old days."""
        async with self._unit_of_work() as uow:
            deleted = await uow.days.delete_before((self._clock() - DAY_KEPT).date())
            await uow.commit()
        return deleted

    async def _write_schedule(self, channel: Channel) -> None:
        # Every day that is known: the change of date needs no work at midnight.
        ended = self._clock() - AIRING_KEPT
        async with self._unit_of_work() as uow:
            stored = await uow.days.airings(channel.id, ended.date())
        airings = [airing for airing in stored if airing.ends_at > ended]

        keys = {track.key for airing in airings for track in airing.tracks}
        files = await self._tracks.locate(keys) if keys else {}
        playout = to_playout(airings, files)
        await self._files.write_schedule(channel.slug, playout)
        self._schedule_ends[channel.slug] = playout[-1].end if playout else 0.0
