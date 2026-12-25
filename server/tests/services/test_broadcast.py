from collections.abc import Collection, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta

import pytest

from app.services.broadcast import Broadcast
from app.services.channels import Channel
from app.services.radio import Radio
from app.services.schedule import Airing, Day, PlayoutAiring, TrackFile
from tests.fakes import FakeCovers, FakeLibrary, FakeStore, airing

BLUE = Channel(1, "blue", "blue", crossfade=True, tags=("a",))
RED = Channel(2, "red", "red", crossfade=False, tags=())


MIDNIGHT = datetime(2027, 1, 2, tzinfo=UTC)


def day(start: datetime, *airings: Airing, version: int = 1, channel_id: int = 1) -> Day:
    return Day(channel_id, start.date(), version, airings)


class FakeClock:
    now = MIDNIGHT

    def __call__(self) -> datetime:
        return self.now


class FakeTracks:
    """Files for every key but `spotify:none`."""

    def __init__(self) -> None:
        self.asked: list[set[str]] = []

    async def locate(self, keys: Collection[str]) -> Mapping[str, TrackFile]:
        self.asked.append(set(keys))
        return {key: TrackFile(f"/music/{key}", 90.0) for key in keys if key != "spotify:none"}


class FakeFiles:
    """What liquidsoap would read."""

    def __init__(self) -> None:
        self.slugs: list[str] = []
        self.schedules: dict[str, Sequence[PlayoutAiring]] = {}
        self.full = False

    async def write_channels(self, channels: Sequence[Channel]) -> None:
        if self.full:
            raise OSError("the disk is full")
        self.slugs = [channel.slug for channel in channels]

    async def write_schedule(self, slug: str, airings: Sequence[PlayoutAiring]) -> None:
        if self.full:
            raise OSError("the disk is full")
        self.schedules[slug] = airings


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
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def broadcast(radio: Radio, store: FakeStore, files: FakeFiles, clock: FakeClock) -> Broadcast:
    return Broadcast(radio, store.unit_of_work, files, FakeTracks(), clock)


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


async def test_a_day_becomes_the_schedule_of_its_channel(
    broadcast: Broadcast, files: FakeFiles
) -> None:
    first = airing(MIDNIGHT, 12, "spotify:a", "spotify:none", "spotify:b")
    lost = airing(MIDNIGHT + timedelta(hours=12), 6, "spotify:none")
    last = airing(MIDNIGHT + timedelta(hours=18), 6, "spotify:a", hard=True)

    assert await broadcast.apply_day(day(MIDNIGHT, first, lost, last))

    written = files.schedules["blue"]
    assert [(a.id, a.start, a.end, a.hard) for a in written] == [
        (str(first.id), MIDNIGHT.timestamp(), MIDNIGHT.timestamp() + 12 * 3600, False),
        (str(last.id), MIDNIGHT.timestamp() + 18 * 3600, MIDNIGHT.timestamp() + 86400, True),
    ]
    assert [(t.key, t.path, t.duration, t.play, t.title) for t in written[0].tracks] == [
        ("spotify:a", "/music/spotify:a", 90.0, None, "Title spotify:a"),
        ("spotify:b", "/music/spotify:b", 90.0, None, "Title spotify:b"),
    ]
    assert broadcast.schedule_ends == {"blue": MIDNIGHT.timestamp() + 86400}


async def test_only_a_newer_day_changes_the_schedule(
    broadcast: Broadcast, files: FakeFiles
) -> None:
    old, new = airing(MIDNIGHT, 24, "spotify:a"), airing(MIDNIGHT, 24, "spotify:b")
    await broadcast.apply_day(day(MIDNIGHT, new, version=2))

    assert not await broadcast.apply_day(day(MIDNIGHT, old, version=1))
    assert not await broadcast.apply_day(day(MIDNIGHT, old, version=2))
    assert [a.id for a in files.schedules["blue"]] == [str(new.id)]

    assert await broadcast.apply_day(day(MIDNIGHT, old, version=3))
    assert [a.id for a in files.schedules["blue"]] == [str(old.id)]


async def test_the_change_of_date_leaves_no_gap(
    broadcast: Broadcast, files: FakeFiles, clock: FakeClock
) -> None:
    days = [MIDNIGHT + timedelta(days=n) for n in (-1, 0, 1)]
    early = airing(days[0], 22, "spotify:a")
    late = airing(days[0] + timedelta(hours=22), 2, "spotify:a")
    today, tomorrow = (airing(start, 24, "spotify:a") for start in days[1:])
    clock.now = MIDNIGHT - timedelta(seconds=1)
    for start, airings in zip(days, ((early, late), (today,), (tomorrow,)), strict=True):
        await broadcast.apply_day(day(start, *airings))

    before = [a.id for a in files.schedules["blue"]]
    clock.now = MIDNIGHT + timedelta(seconds=1)
    await broadcast.refresh()

    assert before == [str(a.id) for a in (late, today, tomorrow)]
    assert [a.id for a in files.schedules["blue"]] == before

    clock.now = MIDNIGHT + timedelta(hours=1)
    await broadcast.refresh()

    assert [a.id for a in files.schedules["blue"]] == [str(a.id) for a in (today, tomorrow)]


async def test_a_day_waits_for_its_channel(broadcast: Broadcast, files: FakeFiles) -> None:
    await broadcast.apply_day(day(MIDNIGHT, airing(MIDNIGHT, 24, "spotify:a"), channel_id=2))
    assert files.schedules == {}

    await broadcast.apply_channels(1, [BLUE, RED])

    assert [len(files.schedules[slug]) for slug in ("blue", "red")] == [0, 1]
    assert broadcast.schedule_ends["blue"] == 0


async def test_a_repeated_day_writes_what_a_failure_left_out(
    broadcast: Broadcast, files: FakeFiles
) -> None:
    today = day(MIDNIGHT, airing(MIDNIGHT, 24, "spotify:a"))
    files.full = True
    with pytest.raises(OSError, match="full"):
        await broadcast.apply_day(today)

    files.full = False
    assert not await broadcast.apply_day(today)

    assert len(files.schedules["blue"]) == 1


async def test_old_days_are_forgotten(
    broadcast: Broadcast, store: FakeStore, clock: FakeClock
) -> None:
    for n in range(9):
        await broadcast.apply_day(day(MIDNIGHT - timedelta(days=n), version=1))

    assert await broadcast.cleanup() == 1
    assert min(on for _, on in store.days) == date(2026, 12, 26)
