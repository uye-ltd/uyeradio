from collections.abc import Sequence

import pytest

from app.services.broadcast import Broadcast
from app.services.channels import Channel
from app.services.radio import Radio
from tests.fakes import FakeCovers, FakeLibrary, FakeStore

BLUE = Channel(1, "blue", "blue", crossfade=True, tags=("a",))
RED = Channel(2, "red", "red", crossfade=False, tags=())


class FakeFiles:
    """What liquidsoap would read."""

    def __init__(self) -> None:
        self.slugs: list[str] = []
        self.full = False

    async def write_channels(self, channels: Sequence[Channel]) -> None:
        if self.full:
            raise OSError("the disk is full")
        self.slugs = [channel.slug for channel in channels]


@pytest.fixture
def store() -> FakeStore:
    return FakeStore()


@pytest.fixture
def radio(store: FakeStore) -> Radio:
    return Radio([BLUE], store.unit_of_work, FakeLibrary(), FakeCovers())


@pytest.fixture
def files() -> FakeFiles:
    return FakeFiles()


@pytest.fixture
def broadcast(radio: Radio, store: FakeStore, files: FakeFiles) -> Broadcast:
    return Broadcast(radio, store.unit_of_work, files)


async def test_the_default_channels_play_until_a_list_arrives(
    broadcast: Broadcast, radio: Radio, files: FakeFiles
) -> None:
    await broadcast.refresh()
    assert files.slugs == ["blue"]

    assert await broadcast.apply_channels(1, [BLUE, RED])

    assert radio.channels == (BLUE, RED)
    assert files.slugs == ["blue", "red"]


async def test_an_older_list_changes_nothing(
    broadcast: Broadcast, radio: Radio, files: FakeFiles
) -> None:
    await broadcast.apply_channels(5, [RED])

    assert not await broadcast.apply_channels(4, [BLUE])
    assert not await broadcast.apply_channels(5, [BLUE])

    assert radio.channels == (RED,)
    assert files.slugs == ["red"]


async def test_a_repeat_writes_what_a_failure_left_out(
    broadcast: Broadcast, radio: Radio, files: FakeFiles
) -> None:
    files.full = True
    with pytest.raises(OSError, match="full"):
        await broadcast.apply_channels(1, [RED])
    assert files.slugs == []

    files.full = False
    assert not await broadcast.apply_channels(1, [RED])

    assert radio.channels == (RED,)
    assert files.slugs == ["red"]
