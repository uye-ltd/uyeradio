"""In-memory stand-ins for the ports of the services."""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import TracebackType
from typing import Self
from uuid import UUID, uuid4

from app.services.accounts import Account, Avatar, InvalidImageError, SavedTrack
from app.services.channels import Channel
from app.services.radio import Play, TrackTags
from app.services.schedule import Airing, Day, ScheduledTrack


def play(
    *,
    channel_id: int = 1,
    path: str = "/music/a.mp3",
    minute: int = 0,
    cover: str = "c" * 64,
    title: str = "Title",
) -> Play:
    started = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=minute)
    return Play(uuid4(), channel_id, path, started, cover, TrackTags(title=title))


def airing(
    start: datetime,
    hours: float = 1,
    *keys: str,
    hard: bool = False,
    duration_ms: int = 60_000,
) -> Airing:
    tracks = tuple(ScheduledTrack(key, f"Title {key}", "Artist", duration_ms) for key in keys)
    return Airing(uuid4(), start, start + timedelta(hours=hours), hard, tracks)


@dataclass
class FakeStore:
    """The committed and uncommitted state of a fake database."""

    plays: list[Play] = field(default_factory=list)
    published: dict[UUID, datetime] = field(default_factory=dict)
    accounts: dict[str, Account] = field(default_factory=dict)
    avatars: dict[UUID, dict[int, bytes]] = field(default_factory=dict)
    tracks: dict[UUID, list[tuple[str, SavedTrack]]] = field(default_factory=dict)
    channels: tuple[int, Sequence[Channel]] | None = None
    days: dict[tuple[int, date], Day] = field(default_factory=dict)
    commits: int = 0

    def unit_of_work(self) -> FakeUnitOfWork:
        return FakeUnitOfWork(self)


class FakePlays:
    def __init__(self, store: FakeStore) -> None:
        self.store = store

    async def exists(self, channel_id: int, started_at: datetime, path: str) -> bool:
        key = (channel_id, started_at, path)
        return any((p.channel_id, p.started_at, p.path) == key for p in self.store.plays)

    async def add(self, play: Play) -> bool:
        if await self.exists(play.channel_id, play.started_at, play.path):
            return False
        self.store.plays.append(play)
        return True

    async def recent(self, channel_id: int, limit: int) -> Sequence[Play]:
        found = [p for p in self.store.plays if p.channel_id == channel_id]
        return sorted(found, key=lambda p: p.started_at, reverse=True)[:limit]

    async def get(self, play_id: UUID) -> Play | None:
        return next((p for p in self.store.plays if p.id == play_id), None)

    async def delete_before(self, moment: datetime) -> int:
        old = [p for p in self.store.plays if p.started_at < moment]
        self.store.plays = [p for p in self.store.plays if p not in old]
        return len(old)

    async def unpublished(self, limit: int) -> Sequence[Play]:
        waiting = [p for p in self.store.plays if p.id not in self.store.published]
        return sorted(waiting, key=lambda p: p.started_at)[:limit]

    async def mark_published(self, play_ids: Sequence[UUID], at: datetime) -> None:
        self.store.published |= dict.fromkeys(play_ids, at)

    async def pending(self) -> int:
        return len(await self.unpublished(len(self.store.plays)))

    async def covers(self) -> set[str]:
        return {p.cover for p in self.store.plays}


class FakeChannelList:
    def __init__(self, store: FakeStore) -> None:
        self.store = store

    async def get(self) -> Sequence[Channel] | None:
        return None if self.store.channels is None else self.store.channels[1]

    async def replace(self, version: int, channels: Sequence[Channel]) -> bool:
        if self.store.channels is not None and self.store.channels[0] >= version:
            return False
        self.store.channels = (version, channels)
        return True


class FakeDays:
    def __init__(self, store: FakeStore) -> None:
        self.store = store

    async def replace(self, day: Day) -> bool:
        stored = self.store.days.get((day.channel_id, day.date))
        if stored is not None and stored.version >= day.version:
            return False
        self.store.days[day.channel_id, day.date] = day
        return True

    async def airings(self, channel_id: int, since: date) -> Sequence[Airing]:
        days = sorted(self.store.days.values(), key=lambda day: day.date)
        found = [day for day in days if day.channel_id == channel_id and day.date >= since]
        return [airing for day in found for airing in day.airings]

    async def delete_before(self, day: date) -> int:
        old = [key for key in self.store.days if key[1] < day]
        for key in old:
            del self.store.days[key]
        return len(old)


class FakeAccounts:
    def __init__(self, store: FakeStore) -> None:
        self.store = store

    async def by_subject(self, subject: str) -> Account | None:
        return self.store.accounts.get(subject)

    async def by_username(self, username: str) -> Account | None:
        wanted = username.lower()
        return next((a for a in self.store.accounts.values() if a.username.lower() == wanted), None)

    async def add(self, subject: str, username: str) -> Account | None:
        if subject in self.store.accounts or await self.by_username(username):
            return None
        self.store.accounts[subject] = Account(uuid4(), username, "")
        return self.store.accounts[subject]

    async def rename(self, account_id: UUID, username: str) -> bool:
        other = await self.by_username(username)
        if other is not None and other.id != account_id:
            return False
        self._change(account_id, username=username)
        return True

    async def set_bio(self, account_id: UUID, bio: str) -> None:
        self._change(account_id, bio=bio)

    async def avatar_versions(self, account_id: UUID) -> dict[int, str]:
        images = self.store.avatars.get(account_id, {})
        return {position: hashlib.sha256(data).hexdigest() for position, data in images.items()}

    async def avatar(self, account_id: UUID, position: int) -> Avatar | None:
        data = self.store.avatars.get(account_id, {}).get(position)
        return None if data is None else Avatar(data, hashlib.sha256(data).hexdigest())

    async def set_avatars(self, account_id: UUID, images: Sequence[bytes]) -> None:
        self.store.avatars[account_id] = dict(enumerate(images, start=1))

    async def push_avatar(self, account_id: UUID, image: bytes) -> None:
        old = self.store.avatars.get(account_id, {})
        new = {1: image, 2: old.get(1), 3: old.get(2)}
        self.store.avatars[account_id] = {k: v for k, v in new.items() if v is not None}

    async def tracks(self, account_id: UUID) -> Sequence[SavedTrack]:
        return [track for _, track in reversed(self.store.tracks.get(account_id, []))]

    async def save_track(self, account_id: UUID, play: Play) -> bool:
        saved = self.store.tracks.setdefault(account_id, [])
        if any(path == play.path for path, _ in saved):
            return False
        tags = play.tags
        track = SavedTrack(
            uuid4(),
            tags.title,
            tags.artist,
            tags.album,
            tags.year,
            tags.label,
            play.channel_id,
            play.started_at,
        )
        saved.append((play.path, track))
        return True

    async def delete_tracks(self, account_id: UUID, track_ids: Sequence[UUID]) -> None:
        saved = self.store.tracks.get(account_id, [])
        self.store.tracks[account_id] = [(p, t) for p, t in saved if t.id not in track_ids]

    def _change(
        self, account_id: UUID, *, username: str | None = None, bio: str | None = None
    ) -> None:
        for subject, a in self.store.accounts.items():
            if a.id == account_id:
                self.store.accounts[subject] = Account(
                    a.id,
                    a.username if username is None else username,
                    a.bio if bio is None else bio,
                )


class FakeUnitOfWork:
    def __init__(self, store: FakeStore) -> None:
        self.plays = FakePlays(store)
        self.accounts = FakeAccounts(store)
        self.channel_list = FakeChannelList(store)
        self.days = FakeDays(store)
        self.store = store

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        pass

    async def commit(self) -> None:
        self.store.commits += 1

    async def rollback(self) -> None:
        pass


class FakeLibrary:
    async def locate(self, path: str) -> Path | None:
        return Path(path) if path.startswith("/music/") else None


@dataclass
class FakeCovers:
    requested: list[str] = field(default_factory=list)
    pruned: list[set[str]] = field(default_factory=list)

    async def cover_for(self, file: Path, key: str) -> str:
        self.requested.append(key)
        return hashlib.sha256(str(file).encode()).hexdigest()

    async def prune(self, used: set[str]) -> int:
        self.pruned.append(used)
        return 1


@dataclass
class FakeImages:
    library: dict[int, bytes] = field(default_factory=lambda: {1: b"one", 2: b"two", 3: b"three"})

    async def from_upload(self, data: bytes) -> bytes:
        if data.startswith(b"bad"):
            raise InvalidImageError
        return b"upload:" + data

    async def from_library(self, number: int) -> bytes | None:
        return self.library.get(number)

    async def random(self, count: int) -> Sequence[bytes]:
        return list(self.library.values())[:count]

    async def placeholder(self) -> bytes:
        return b"grey"
