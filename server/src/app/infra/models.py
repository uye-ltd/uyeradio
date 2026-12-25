from datetime import date, datetime
from typing import Any, Final
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    MetaData,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION: Final[dict[str, str]] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Declarative base whose metadata Alembic migrates."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class AccountRow(Base):
    """A person, known by the subject of their login."""

    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("sub"),
        UniqueConstraint("username_key"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    sub: Mapped[str] = mapped_column(String(255))
    username: Mapped[str] = mapped_column(String(32))

    # Lower-case name: names are unique ignoring case.
    username_key: Mapped[str] = mapped_column(String(32))

    bio: Mapped[str] = mapped_column(String(140), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AvatarRow(Base):
    """One of the three latest avatars of an account."""

    __tablename__ = "account_avatars"
    __table_args__ = (CheckConstraint("position BETWEEN 1 AND 3", name="position"),)

    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    image: Mapped[bytes] = mapped_column(LargeBinary)
    version: Mapped[str] = mapped_column(String(64))


class PlayRow(Base):
    """A track that a channel started."""

    __tablename__ = "plays"
    __table_args__ = (
        UniqueConstraint("channel_id", "started_at", "path"),
        Index(
            "ix_plays_unpublished",
            "started_at",
            "id",
            postgresql_where=text("published_at IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    channel_id: Mapped[int]
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    path: Mapped[str] = mapped_column(Text)
    cover: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(Text)
    artist: Mapped[str] = mapped_column(Text)
    album: Mapped[str] = mapped_column(Text)
    year: Mapped[str] = mapped_column(Text)
    label: Mapped[str] = mapped_column(Text)

    # Null for music outside the schedule.
    airing_id: Mapped[UUID | None]
    track_key: Mapped[str | None] = mapped_column(String(255))

    # When the broker confirmed the play; the pending ones are the outbox of the air log.
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SavedTrackRow(Base):
    """A track in somebody's library, with its own copy of the metadata."""

    __tablename__ = "saved_tracks"
    __table_args__ = (UniqueConstraint("account_id", "path"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    channel_id: Mapped[int]
    path: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    artist: Mapped[str] = mapped_column(Text)
    album: Mapped[str] = mapped_column(Text)
    year: Mapped[str] = mapped_column(Text)
    label: Mapped[str] = mapped_column(Text)
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ChannelListRow(Base):
    """The channel list received from uyecast, in a single row."""

    __tablename__ = "channel_list"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    version: Mapped[int] = mapped_column(BigInteger)
    channels: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ScheduleDayRow(Base):
    """What a channel plays on one UTC day, as received from uyecast."""

    __tablename__ = "schedule_days"

    channel_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    version: Mapped[int] = mapped_column(BigInteger)
    airings: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
