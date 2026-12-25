import hashlib
from collections.abc import Sequence
from datetime import date, datetime
from types import TracebackType
from typing import Final, Self, final
from uuid import UUID, uuid4

from pydantic import TypeAdapter
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.infra.db import SqlUnitOfWork
from app.infra.models import (
    AccountRow,
    AvatarRow,
    ChannelListRow,
    PlayRow,
    SavedTrackRow,
    ScheduleDayRow,
)
from app.services.accounts import AVATAR_POSITIONS, Account, Avatar, SavedTrack
from app.services.channels import Channel
from app.services.radio import Play, TrackTags
from app.services.schedule import Airing, Day

# The JSON columns hold service types as they are.
CHANNELS: Final[TypeAdapter[tuple[Channel, ...]]] = TypeAdapter(tuple[Channel, ...])
AIRINGS: Final[TypeAdapter[tuple[Airing, ...]]] = TypeAdapter(tuple[Airing, ...])


def to_play(row: PlayRow) -> Play:
    """Convert a stored play."""
    return Play(
        id=row.id,
        channel_id=row.channel_id,
        path=row.path,
        started_at=row.started_at,
        cover=row.cover,
        tags=TrackTags(row.title, row.artist, row.album, row.year, row.label),
        airing_id=row.airing_id,
        track_key=row.track_key,
    )


def to_account(row: AccountRow) -> Account:
    """Convert a stored account."""
    return Account(row.id, row.username, row.bio)


@final
class SqlPlayRepository:
    """Plays in Postgres; implements `PlayRepository`."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def exists(self, channel_id: int, started_at: datetime, path: str) -> bool:
        """Report whether this play was stored before."""
        query = select(PlayRow.id).where(
            PlayRow.channel_id == channel_id,
            PlayRow.started_at == started_at,
            PlayRow.path == path,
        )
        return await self._session.scalar(query) is not None

    async def add(self, play: Play) -> bool:
        """Store a play; a concurrent repeat of the same report adds nothing."""
        statement = (
            insert(PlayRow)
            .values(
                id=play.id,
                channel_id=play.channel_id,
                started_at=play.started_at,
                path=play.path,
                cover=play.cover,
                title=play.tags.title,
                artist=play.tags.artist,
                album=play.tags.album,
                year=play.tags.year,
                label=play.tags.label,
                airing_id=play.airing_id,
                track_key=play.track_key,
            )
            .on_conflict_do_nothing()
            .returning(PlayRow.id)
        )
        return await self._session.scalar(statement) is not None

    async def recent(self, channel_id: int, limit: int) -> Sequence[Play]:
        """Return the latest plays of a channel, newest first."""
        query = (
            select(PlayRow)
            .where(PlayRow.channel_id == channel_id)
            .order_by(PlayRow.started_at.desc(), PlayRow.path)
            .limit(limit)
        )
        return [to_play(row) for row in await self._session.scalars(query)]

    async def get(self, play_id: UUID) -> Play | None:
        """Return one play."""
        row = await self._session.get(PlayRow, play_id)
        return None if row is None else to_play(row)

    async def delete_before(self, moment: datetime) -> int:
        """Delete plays that started before the moment."""
        statement = delete(PlayRow).where(PlayRow.started_at < moment).returning(PlayRow.id)
        return len((await self._session.scalars(statement)).all())

    async def covers(self) -> set[str]:
        """Return the digests of every cover in use."""
        return set(await self._session.scalars(select(PlayRow.cover).distinct()))

    async def unpublished(self, limit: int) -> Sequence[Play]:
        """Return the oldest plays that uyecast has not got yet."""
        query = (
            select(PlayRow)
            .where(PlayRow.published_at.is_(None))
            .order_by(PlayRow.started_at, PlayRow.id)
            .limit(limit)
        )
        return [to_play(row) for row in await self._session.scalars(query)]

    async def mark_published(self, play_ids: Sequence[UUID], at: datetime) -> None:
        """Record that uyecast gets the plays."""
        statement = update(PlayRow).where(PlayRow.id.in_(play_ids)).values(published_at=at)
        await self._session.execute(statement)

    async def pending(self) -> int:
        """Count the plays that uyecast has not got yet."""
        query = select(func.count()).where(PlayRow.published_at.is_(None))
        return await self._session.scalar(query) or 0


@final
class SqlAccountRepository:
    """Accounts in Postgres; implements `AccountRepository`."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def by_subject(self, subject: str) -> Account | None:
        """Return the account of a login, locked so that its changes queue up."""
        query = select(AccountRow).where(AccountRow.sub == subject).with_for_update()
        row = await self._session.scalar(query)
        return None if row is None else to_account(row)

    async def by_username(self, username: str) -> Account | None:
        """Find an account by name, ignoring case."""
        query = select(AccountRow).where(AccountRow.username_key == username.lower())
        row = await self._session.scalar(query)
        return None if row is None else to_account(row)

    async def add(self, subject: str, username: str) -> Account | None:
        """Create an account; None when the login or the name is taken."""
        statement = (
            insert(AccountRow)
            .values(
                id=uuid4(),
                sub=subject,
                username=username,
                username_key=username.lower(),
                bio="",
            )
            .on_conflict_do_nothing()
            .returning(AccountRow.id)
        )
        account_id = await self._session.scalar(statement)
        return None if account_id is None else Account(account_id, username, "")

    async def rename(self, account_id: UUID, username: str) -> bool:
        """Change the name; False when another account has it."""
        statement = (
            update(AccountRow)
            .where(AccountRow.id == account_id)
            .values(username=username, username_key=username.lower())
        )
        try:
            async with self._session.begin_nested():
                await self._session.execute(statement)
        except IntegrityError:
            return False
        return True

    async def set_bio(self, account_id: UUID, bio: str) -> None:
        """Replace the bio."""
        statement = update(AccountRow).where(AccountRow.id == account_id).values(bio=bio)
        await self._session.execute(statement)

    async def avatar_versions(self, account_id: UUID) -> dict[int, str]:
        """Return the versions of the stored avatars by position."""
        query = select(AvatarRow.position, AvatarRow.version).where(
            AvatarRow.account_id == account_id
        )
        return {row.position: row.version for row in await self._session.execute(query)}

    async def avatar(self, account_id: UUID, position: int) -> Avatar | None:
        """Return one stored avatar."""
        row = await self._session.get(AvatarRow, (account_id, position))
        return None if row is None else Avatar(row.image, row.version)

    async def set_avatars(self, account_id: UUID, images: Sequence[bytes]) -> None:
        """Store avatars at positions 1 onwards, replacing the old ones."""
        await self._session.execute(delete(AvatarRow).where(AvatarRow.account_id == account_id))
        for position, image in enumerate(images, start=1):
            version = hashlib.sha256(image).hexdigest()
            await self._session.execute(
                insert(AvatarRow).values(
                    account_id=account_id,
                    position=position,
                    image=image,
                    version=version,
                )
            )

    async def push_avatar(self, account_id: UUID, image: bytes) -> None:
        """Put a new avatar first: 1 becomes 2, 2 becomes 3, 3 is dropped."""
        query = select(AvatarRow.position, AvatarRow.image).where(
            AvatarRow.account_id == account_id, AvatarRow.position < len(AVATAR_POSITIONS)
        )
        old = {row.position: row.image for row in await self._session.execute(query)}
        await self._session.execute(delete(AvatarRow).where(AvatarRow.account_id == account_id))

        # An empty position stays empty (the placeholder) as it shifts.
        for position, data in ((1, image), (2, old.get(1)), (3, old.get(2))):
            if data is not None:
                await self._session.execute(
                    insert(AvatarRow).values(
                        account_id=account_id,
                        position=position,
                        image=data,
                        version=hashlib.sha256(data).hexdigest(),
                    )
                )

    async def tracks(self, account_id: UUID) -> Sequence[SavedTrack]:
        """Return the saved tracks, newest first."""
        query = (
            select(SavedTrackRow)
            .where(SavedTrackRow.account_id == account_id)
            .order_by(SavedTrackRow.saved_at.desc(), SavedTrackRow.id)
        )
        return [
            SavedTrack(
                id=row.id,
                title=row.title,
                artist=row.artist,
                album=row.album,
                year=row.year,
                label=row.label,
                channel_id=row.channel_id,
                saved_at=row.saved_at,
            )
            for row in await self._session.scalars(query)
        ]

    async def save_track(self, account_id: UUID, play: Play) -> bool:
        """Copy the track of a play into the library; False when it is there already."""
        statement = (
            insert(SavedTrackRow)
            .values(
                id=uuid4(),
                account_id=account_id,
                channel_id=play.channel_id,
                path=play.path,
                title=play.tags.title,
                artist=play.tags.artist,
                album=play.tags.album,
                year=play.tags.year,
                label=play.tags.label,
            )
            .on_conflict_do_nothing()
            .returning(SavedTrackRow.id)
        )
        return await self._session.scalar(statement) is not None

    async def delete_tracks(self, account_id: UUID, track_ids: Sequence[UUID]) -> None:
        """Delete the account's own tracks; other ids are ignored."""
        statement = delete(SavedTrackRow).where(
            SavedTrackRow.account_id == account_id, SavedTrackRow.id.in_(track_ids)
        )
        await self._session.execute(statement)


@final
class SqlChannelListRepository:
    """The channel list in Postgres; implements `ChannelListRepository`."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self) -> Sequence[Channel] | None:
        """Return the stored list; None before the first one."""
        stored = await self._session.scalar(select(ChannelListRow.channels))
        return None if stored is None else CHANNELS.validate_python(stored)

    async def replace(self, version: int, channels: Sequence[Channel]) -> bool:
        """Store a list; False when the stored version is as high or higher."""
        values = {
            "version": version,
            "channels": CHANNELS.dump_python(tuple(channels), mode="json"),
            "received_at": func.now(),
        }
        statement = (
            insert(ChannelListRow)
            .values(id=1, **values)
            .on_conflict_do_update(
                index_elements=[ChannelListRow.id],
                set_=values,
                where=ChannelListRow.version < version,
            )
            .returning(ChannelListRow.id)
        )
        return await self._session.scalar(statement) is not None


@final
class SqlDayRepository:
    """The days of the schedule in Postgres; implements `DayRepository`."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def replace(self, day: Day) -> bool:
        """Store a day; False when the stored version is as high or higher."""
        values = {
            "version": day.version,
            "airings": AIRINGS.dump_python(day.airings, mode="json"),
            "received_at": func.now(),
        }
        statement = (
            insert(ScheduleDayRow)
            .values(channel_id=day.channel_id, date=day.date, **values)
            .on_conflict_do_update(
                index_elements=[ScheduleDayRow.channel_id, ScheduleDayRow.date],
                set_=values,
                where=ScheduleDayRow.version < day.version,
            )
            .returning(ScheduleDayRow.channel_id)
        )
        return await self._session.scalar(statement) is not None

    async def airings(self, channel_id: int, since: date) -> Sequence[Airing]:
        """Return the airings of a channel from a day on, in order."""
        query = (
            select(ScheduleDayRow.airings)
            .where(ScheduleDayRow.channel_id == channel_id, ScheduleDayRow.date >= since)
            .order_by(ScheduleDayRow.date)
        )
        days = await self._session.scalars(query)
        return [airing for day in days for airing in AIRINGS.validate_python(day)]

    async def delete_before(self, day: date) -> int:
        """Delete the days before one."""
        statement = (
            delete(ScheduleDayRow)
            .where(ScheduleDayRow.date < day)
            .returning(ScheduleDayRow.channel_id)
        )
        return len((await self._session.scalars(statement)).all())


@final
class SqlRepositories:
    """One transaction with the repositories on its session; implements the service units."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._unit = SqlUnitOfWork(sessions)

    @property
    def plays(self) -> SqlPlayRepository:
        """Plays of this transaction."""
        return SqlPlayRepository(self._unit.session)

    @property
    def accounts(self) -> SqlAccountRepository:
        """Accounts of this transaction."""
        return SqlAccountRepository(self._unit.session)

    @property
    def channel_list(self) -> SqlChannelListRepository:
        """The channel list of this transaction."""
        return SqlChannelListRepository(self._unit.session)

    @property
    def days(self) -> SqlDayRepository:
        """The schedule of this transaction."""
        return SqlDayRepository(self._unit.session)

    async def __aenter__(self) -> Self:
        await self._unit.__aenter__()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self._unit.__aexit__(exc_type, exc, traceback)

    async def commit(self) -> None:
        """Commit the current transaction."""
        await self._unit.commit()

    async def rollback(self) -> None:
        """Discard the current transaction."""
        await self._unit.rollback()
