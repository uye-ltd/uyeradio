from datetime import datetime
from typing import Literal, Self
from urllib.parse import quote
from uuid import UUID

from pydantic import BaseModel, Field

from app.services.accounts import Profile
from app.services.radio import ChannelState, Play


class CurrentTrack(BaseModel):
    """The track a channel plays now."""

    play_id: UUID
    title: str
    artist: str
    album: str
    year: str
    label: str
    started_at: datetime

    @classmethod
    def of(cls, play: Play) -> Self:
        """Describe a play without its file path."""
        return cls(
            play_id=play.id,
            title=play.tags.title,
            artist=play.tags.artist,
            album=play.tags.album,
            year=play.tags.year,
            label=play.tags.label,
            started_at=play.started_at,
        )


class ChannelOut(BaseModel):
    """A channel and what it plays."""

    id: int
    slug: str
    color: Literal["blue", "red"]
    tags: list[str]
    stream_url: str

    # None while the channel reports nothing.
    current: CurrentTrack | None

    # Up to three cover URLs, the latest track first.
    covers: list[str] = Field(max_length=3)

    @classmethod
    def of(cls, state: ChannelState) -> Self:
        """Describe a channel state."""
        channel, current = state.channel, state.current
        return cls(
            id=channel.id,
            slug=channel.slug,
            color=channel.color,
            tags=list(channel.tags),
            stream_url=f"/stream/{channel.slug}",
            current=None if current is None else CurrentTrack.of(current),
            covers=[f"/api/v1/public/covers/{play.cover}.webp" for play in state.plays],
        )


class ChannelList(BaseModel):
    """Every channel."""

    channels: list[ChannelOut]


class SavedTrackOut(BaseModel):
    """A track of a library."""

    id: UUID
    title: str
    artist: str
    album: str
    year: str
    label: str
    channel_id: int
    saved_at: datetime


class ProfileOut(BaseModel):
    """A profile page."""

    username: str
    bio: str

    # Three image URLs, the newest first.
    avatars: list[str] = Field(min_length=3, max_length=3)

    tracks: list[SavedTrackOut]

    @classmethod
    def of(cls, profile: Profile) -> Self:
        """Describe a profile; avatar URLs change with their pictures."""
        base = f"/api/v1/users/{quote(profile.username)}/avatars"
        return cls(
            username=profile.username,
            bio=profile.bio,
            avatars=[
                f"{base}/{position}?v={version[:12]}"
                for position, version in enumerate(profile.avatar_versions, start=1)
            ],
            tracks=[
                SavedTrackOut.model_validate(track, from_attributes=True)
                for track in profile.tracks
            ],
        )


class SaveTrackIn(BaseModel):
    """The play whose track to save."""

    play_id: UUID


class SaveTrackOut(BaseModel):
    """Whether the save added the track."""

    status: Literal["saved", "already_saved"]
