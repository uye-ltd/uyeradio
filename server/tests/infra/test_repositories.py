import asyncio
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.infra.db import Database
from app.infra.repositories import SqlRepositories
from app.services.channels import Channel
from app.services.schedule import Airing, Day
from tests.fakes import airing, play

type Units = Callable[[], SqlRepositories]


@pytest.fixture
def units(database: Database) -> Units:
    return lambda: SqlRepositories(database.sessions)


async def test_concurrent_repeats_store_one_play(units: Units) -> None:
    async def add(number: int) -> bool:
        async with units() as uow:
            added = await uow.plays.add(replace(play(), cover=str(number) * 64))
            await uow.commit()
        return added

    results = await asyncio.gather(*(add(number) for number in range(5)))

    async with units() as uow:
        stored = await uow.plays.recent(1, 3)
        assert await uow.plays.exists(1, stored[0].started_at, "/music/a.mp3")
    assert sorted(results) == [False, False, False, False, True]
    assert len(stored) == 1


async def test_plays_are_listed_found_and_forgotten(units: Units) -> None:
    plays = [play(path=f"/music/{n}.mp3", minute=n, cover=str(n) * 64) for n in range(4)]
    async with units() as uow:
        for item in [*plays, play(channel_id=2)]:
            await uow.plays.add(item)
        await uow.commit()

    async with units() as uow:
        recent = await uow.plays.recent(1, 3)
        found = await uow.plays.get(plays[0].id)
        deleted = await uow.plays.delete_before(datetime(2026, 1, 1, 0, 2, tzinfo=UTC))
        used = await uow.plays.covers()
        missing = await uow.plays.get(plays[0].id)
        await uow.rollback()

    assert recent == plays[:0:-1]
    assert found == plays[0]
    assert deleted == 3
    assert used == {"2" * 64, "3" * 64}
    assert missing is None


async def test_accounts_are_unique_by_login_and_name(units: Units) -> None:
    async with units() as uow:
        alice = await uow.accounts.add("sub-a", "Alice")
        await uow.accounts.add("sub-b", "bob")
        assert alice is not None
        assert await uow.accounts.add("sub-a", "other") is None
        assert await uow.accounts.add("sub-c", "ALICE") is None
        assert await uow.accounts.rename(alice.id, "BOB") is False
        assert await uow.accounts.rename(alice.id, "alicia") is True
        await uow.accounts.set_bio(alice.id, "hello")
        await uow.commit()

    async with units() as uow:
        by_name = await uow.accounts.by_username("ALICIA")
        by_subject = await uow.accounts.by_subject("sub-a")
        assert await uow.accounts.by_username("alice") is None
        assert await uow.accounts.by_subject("sub-x") is None
    assert by_name == by_subject
    assert by_name is not None
    assert (by_name.username, by_name.bio) == ("alicia", "hello")


async def test_avatars_shift_and_keep_empty_positions(units: Units) -> None:
    async with units() as uow:
        account = await uow.accounts.add("sub-a", "alice")
        assert account is not None
        await uow.accounts.set_avatars(account.id, [])
        await uow.accounts.push_avatar(account.id, b"first")
        assert list(await uow.accounts.avatar_versions(account.id)) == [1]
        await uow.accounts.set_avatars(account.id, [b"a", b"b", b"c"])
        await uow.accounts.push_avatar(account.id, b"new")
        images = [await uow.accounts.avatar(account.id, position) for position in (1, 2, 3)]
        versions = await uow.accounts.avatar_versions(account.id)
        await uow.commit()

    assert [image.image for image in images if image] == [b"new", b"a", b"b"]
    assert [versions[n] for n in (1, 2, 3)] == [image.version for image in images if image]


async def test_a_library_holds_each_track_once(units: Units) -> None:
    first = play(title="first")
    second = play(path="/music/b.mp3", title="second")
    async with units() as uow:
        alice = await uow.accounts.add("sub-a", "alice")
        bob = await uow.accounts.add("sub-b", "bob")
        assert alice is not None
        assert bob is not None
        assert await uow.accounts.save_track(alice.id, first) is True
        await uow.commit()
    async with units() as uow:
        later = replace(first, started_at=first.started_at + timedelta(days=1), channel_id=2)
        assert await uow.accounts.save_track(alice.id, later) is False
        assert await uow.accounts.save_track(alice.id, second) is True
        assert await uow.accounts.save_track(bob.id, first) is True
        await uow.commit()

    async with units() as uow:
        tracks = await uow.accounts.tracks(alice.id)
        theirs = await uow.accounts.tracks(bob.id)
        await uow.accounts.delete_tracks(alice.id, [tracks[0].id, theirs[0].id])
        await uow.commit()

    async with units() as uow:
        assert [t.title for t in await uow.accounts.tracks(alice.id)] == ["first"]
        assert len(await uow.accounts.tracks(bob.id)) == 1
    assert [t.title for t in tracks] == ["second", "first"]


async def test_only_a_newer_channel_list_replaces_the_stored_one(units: Units) -> None:
    first = Channel(1, "one", "blue", crossfade=True, tags=("a", "тег"))
    second = Channel(2, "two", "red", crossfade=False, tags=())

    async def replace_list(version: int, *channels: Channel) -> bool:
        async with units() as uow:
            stored = await uow.channel_list.replace(version, channels)
            await uow.commit()
        return stored

    async with units() as uow:
        assert await uow.channel_list.get() is None
    results = [
        await replace_list(2, first),
        await replace_list(1, second),
        await replace_list(2, second),
    ]
    async with units() as uow:
        assert await uow.channel_list.get() == (first,)
    results.append(await replace_list(3, second, first))

    async with units() as uow:
        assert await uow.channel_list.get() == (second, first)
    assert results == [True, False, False, True]


async def test_only_a_newer_day_replaces_the_stored_one(units: Units) -> None:
    midnight = datetime(2027, 1, 1, tzinfo=UTC)
    first, second, later = (
        airing(midnight + timedelta(days=days), 24, "spotify:a", hard=days == 1)
        for days in (0, 0, 1)
    )

    async def replace_day(version: int, item: Airing, channel_id: int = 1) -> bool:
        async with units() as uow:
            day = Day(channel_id, item.starts_at.date(), version, (item,))
            stored = await uow.days.replace(day)
            await uow.commit()
        return stored

    results = [
        await replace_day(1, later),
        await replace_day(2, first),
        await replace_day(2, second),
        await replace_day(1, second),
        await replace_day(1, second, channel_id=2),
    ]
    async with units() as uow:
        both = await uow.days.airings(1, midnight.date())
        after = await uow.days.airings(1, later.starts_at.date())
        deleted = await uow.days.delete_before(later.starts_at.date())
        left = await uow.days.airings(1, midnight.date())

    assert results == [True, True, False, False, True]
    assert both == [first, later]
    assert after == left == [later]
    assert deleted == 2


async def test_plays_wait_until_they_are_published(units: Units) -> None:
    plays = [
        replace(play(minute=n, path=f"/{n}"), airing_id=uuid4(), track_key="spotify:a")
        for n in (2, 0, 1)
    ]
    async with units() as uow:
        for item in plays:
            await uow.plays.add(item)
        await uow.commit()

    async with units() as uow:
        first = await uow.plays.unpublished(2)
        await uow.plays.mark_published([item.id for item in first], datetime.now(UTC))
        rest = await uow.plays.unpublished(2)
        waiting = await uow.plays.pending()

    assert first == [plays[1], plays[2]]
    assert rest == [plays[0]]
    assert waiting == 1
