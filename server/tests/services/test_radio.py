import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import override

import pytest

from app.services.channels import Channel
from app.services.radio import (
    MAX_TEXT_LENGTH,
    SILENCE_CHECK_SECONDS,
    SILENCE_SECONDS,
    OutsideLibraryError,
    Radio,
    TrackReport,
    TrackTags,
    UnknownChannelError,
)
from tests.fakes import FakeCovers, FakeLibrary, FakeStore

BLUE = Channel(1, "blue", "blue", crossfade=True, tags=("a",))
RED = Channel(2, "red", "red", crossfade=False, tags=())
START = datetime(2026, 1, 1, tzinfo=UTC)


def report(
    path: str = "/music/a.mp3",
    *,
    channel: str = "blue",
    minute: int = 0,
    tags: TrackTags | None = None,
) -> TrackReport:
    started = START + timedelta(minutes=minute)
    return TrackReport(channel, path, started, tags or TrackTags(title=path))


@pytest.fixture
def store() -> FakeStore:
    return FakeStore()


@pytest.fixture
def covers() -> FakeCovers:
    return FakeCovers()


@pytest.fixture
def radio(store: FakeStore, covers: FakeCovers) -> Radio:
    return Radio([BLUE, RED], store.unit_of_work, FakeLibrary(), covers)


async def test_a_report_is_stored_once(radio: Radio, store: FakeStore, covers: FakeCovers) -> None:
    async with radio.listen() as (_, subscription):
        await radio.report(report())
        await radio.report(report())
        radio.close()

        first = await subscription.get()

        assert first is None
    assert len(store.plays) == 1
    assert len(covers.requested) == 1


async def test_listeners_get_the_states_and_then_the_changes(radio: Radio) -> None:
    await radio.report(report("/music/a.mp3"))

    async with radio.listen() as (states, subscription):
        await radio.report(report("/music/b.mp3", minute=1))
        await radio.report(report("/music/b.mp3", minute=1))
        change = await subscription.get()

        assert radio.listeners == 1

    assert [len(state.plays) for state in states] == [1, 0]
    assert change is not None
    assert [p.path for p in change.plays] == ["/music/b.mp3", "/music/a.mp3"]
    assert radio.listeners == 0


async def test_states_keep_three_plays(radio: Radio) -> None:
    for minute in range(5):
        await radio.report(report(f"/music/{minute}.mp3", minute=minute))

    blue, red = await radio.states()

    assert [p.path for p in blue.plays] == ["/music/4.mp3", "/music/3.mp3", "/music/2.mp3"]
    assert red.plays == ()


async def test_simultaneous_repeats_are_announced_once(store: FakeStore) -> None:
    class SlowCovers(FakeCovers):
        @override
        async def cover_for(self, file: Path, key: str) -> str:
            await both.wait()
            return "d" * 64

    both = asyncio.Barrier(2)
    radio = Radio([BLUE], store.unit_of_work, FakeLibrary(), SlowCovers())

    async with radio.listen() as (_, subscription):
        await asyncio.gather(radio.report(report()), radio.report(report()))
        first = await subscription.get()
        radio.close()

        assert first is not None
        assert [p.path for p in first.plays] == ["/music/a.mp3"]
        assert await subscription.get() is None
    assert len(store.plays) == 1


async def test_a_repeat_announces_what_a_failure_kept_back(
    radio: Radio, store: FakeStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fail(*_: object) -> None:
        raise OSError("the database is gone")

    async with radio.listen() as (_, subscription):
        with monkeypatch.context() as broken:
            broken.setattr("tests.fakes.FakePlays.recent", fail)
            with pytest.raises(OSError, match="gone"):
                await radio.report(report())
        assert len(store.plays) == 1

        await radio.report(report())
        change = await asyncio.wait_for(subscription.get(), 1)

    assert change is not None
    assert [p.path for p in change.plays] == ["/music/a.mp3"]


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


async def test_a_channel_without_reports_falls_silent_and_comes_back(
    store: FakeStore, covers: FakeCovers
) -> None:
    clock = Clock()
    radio = Radio([BLUE, RED], store.unit_of_work, FakeLibrary(), covers, clock)

    async with radio.listen() as (_, subscription):
        await radio.report(report())
        playing = await subscription.get()
        clock.now += SILENCE_SECONDS - 1
        await radio.announce_silence()
        clock.now += 1
        await radio.announce_silence()
        await radio.announce_silence()
        silent = await subscription.get()
        assert [state.current for state in await radio.states()] == [None, None]

        await radio.report(report())
        back = await subscription.get()
        radio.close()

        assert await subscription.get() is None

    assert playing is not None
    assert playing.current is not None
    assert silent is not None
    assert silent.current is None
    assert silent.plays == playing.plays
    assert back == playing
    assert len(store.plays) == 1


async def test_a_repeat_keeps_the_channel_on_air(store: FakeStore, covers: FakeCovers) -> None:
    clock = Clock()
    radio = Radio([BLUE], store.unit_of_work, FakeLibrary(), covers, clock)

    for _ in range(10):
        await radio.report(report())
        clock.now += 30

    assert (await radio.states())[0].current is not None


async def test_a_stored_play_stays_for_a_while_after_a_start(store: FakeStore) -> None:
    clock = Clock()
    await Radio([BLUE], store.unit_of_work, FakeLibrary(), FakeCovers(), clock).report(report())
    clock.now += 10 * SILENCE_SECONDS

    restarted = Radio([BLUE], store.unit_of_work, FakeLibrary(), FakeCovers(), clock)

    async with restarted.listen() as (states, subscription):
        assert states[0].current is not None
        clock.now += SILENCE_SECONDS
        await restarted.announce_silence()
        change = await subscription.get()

    assert change is not None
    assert change.current is None


async def test_silence_is_watched(store: FakeStore, covers: FakeCovers) -> None:
    clock = Clock()
    radio = Radio([BLUE], store.unit_of_work, FakeLibrary(), covers, clock)

    async def sleep(seconds: float) -> None:
        clock.now += seconds
        await asyncio.sleep(0)

    await radio.report(report())
    async with radio.listen() as (_, subscription):
        watching = asyncio.create_task(radio.watch(sleep))
        change = await asyncio.wait_for(subscription.get(), 5)
        watching.cancel()

    assert change is not None
    assert change.current is None
    assert clock.now <= 1000 + SILENCE_SECONDS + SILENCE_CHECK_SECONDS


async def test_text_is_cleaned(radio: Radio, store: FakeStore) -> None:
    tags = TrackTags(title="a\x00b\ud800", artist="x" * 1000)

    await radio.report(report(tags=tags))

    assert store.plays[0].tags.title == "ab?"
    assert len(store.plays[0].tags.artist) == MAX_TEXT_LENGTH


async def test_unknown_channels_and_outside_paths_are_refused(radio: Radio) -> None:
    with pytest.raises(UnknownChannelError):
        await radio.report(report(channel="green"))
    with pytest.raises(OutsideLibraryError):
        await radio.report(report("/etc/passwd"))


async def test_cleanup_forgets_old_plays_and_prunes_covers(
    radio: Radio, store: FakeStore, covers: FakeCovers
) -> None:
    await radio.report(report("/music/old.mp3"))
    await radio.report(report("/music/new.mp3", minute=60 * 24 * 40))
    now = START + timedelta(days=45)

    result = await radio.cleanup(now, timedelta(days=30))

    assert result == (1, 1)
    assert covers.pruned == [{store.plays[0].cover}]


async def test_a_new_channel_list_ends_the_streams_and_is_served(
    radio: Radio, store: FakeStore
) -> None:
    green = Channel(3, "green", "blue", crossfade=False, tags=())
    await radio.report(report())
    await radio.report(report(channel="red"))

    async with radio.listen() as (_, subscription):
        radio.set_channels([BLUE, RED])
        assert radio.listeners == 1

        radio.set_channels([green, BLUE])
        assert await asyncio.wait_for(subscription.get(), 1) is None

    async with radio.listen() as (states, subscription):
        await radio.report(report("/music/b.mp3", channel="green"))
        change = await asyncio.wait_for(subscription.get(), 1)

    assert [(s.channel.slug, s.current is not None) for s in states] == [
        ("green", False),
        ("blue", True),
    ]
    assert change is not None
    assert change.channel == green
    with pytest.raises(UnknownChannelError):
        await radio.report(report(channel="red"))


async def test_a_channel_that_returns_is_silent_until_it_reports(radio: Radio) -> None:
    await radio.report(report(channel="red"))
    radio.set_channels([BLUE])
    radio.set_channels([BLUE, RED])

    _, red = await radio.states()

    assert red.current is None
    assert len(red.plays) == 1
