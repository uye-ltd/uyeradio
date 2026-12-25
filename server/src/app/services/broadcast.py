import asyncio
from collections.abc import Callable, Sequence
from typing import Protocol, final

from app.services.channels import Channel, ChannelListRepository
from app.services.radio import Radio
from app.services.unit_of_work import UnitOfWork


class BroadcastUnitOfWork(UnitOfWork, Protocol):
    """A transaction on what uyecast has sent."""

    @property
    def channel_list(self) -> ChannelListRepository:
        """The stored channel list."""
        ...


class PlayoutFiles(Protocol):
    """The files that tell liquidsoap what to play; one with the same content is left alone."""

    async def write_channels(self, channels: Sequence[Channel]) -> None:
        """Replace the channel list."""
        ...


@final
class Broadcast:
    """Keep what uyecast sends, and hand it to the radio and to liquidsoap."""

    def __init__(
        self,
        radio: Radio,
        unit_of_work: Callable[[], BroadcastUnitOfWork],
        files: PlayoutFiles,
    ) -> None:
        self._radio = radio
        self._unit_of_work = unit_of_work
        self._files = files

        # Held from reading the database to the end of writing, so old content never wins.
        self._writing = asyncio.Lock()

    async def apply_channels(self, version: int, channels: Sequence[Channel]) -> bool:
        """Store a channel list; False when it is not newer. Then bring everything up to date."""
        async with self._unit_of_work() as uow:
            stored = await uow.channel_list.replace(version, channels)
            await uow.commit()

        # Also for a repeat: its first delivery may have failed after the commit.
        await self.refresh()
        return stored

    async def refresh(self) -> None:
        """Bring the radio and the files in line with the database."""
        async with self._writing:
            async with self._unit_of_work() as uow:
                channels = await uow.channel_list.get()
            if channels is not None:
                self._radio.set_channels(channels)
            await self._files.write_channels(self._radio.channels)
