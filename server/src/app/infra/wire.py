import json
from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta
from itertools import pairwise
from typing import Annotated, Final, Literal, final
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError

from app.services.channels import Channel, ChannelSnapshot, Color
from app.services.radio import Play
from app.services.schedule import Airing, Day, ScheduledTrack

# The largest values of Postgres integer and bigint columns.
MAX_INTEGER: Final[int] = 2**31 - 1
MAX_BIGINT: Final[int] = 2**63 - 1

# RFC 3339 in UTC with a Z suffix, and the canonical form of a UUID.
INSTANT: Final[str] = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$"
UUID_TEXT: Final[str] = r"^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$"


def _storable(text: str) -> str:
    if "\x00" in text:
        raise ValueError("Postgres stores no zero characters")
    return text


type Text = Annotated[str, AfterValidator(_storable)]
type NonEmpty = Annotated[str, Field(min_length=1), AfterValidator(_storable)]
type Slug = Annotated[str, Field(pattern=r"^[a-z0-9-]+$", max_length=64)]
type Instant = Annotated[str, Field(pattern=INSTANT)]
type UuidText = Annotated[str, Field(pattern=UUID_TEXT)]
type Number = Annotated[int, Field(ge=1, le=MAX_INTEGER)]
type Version = Annotated[int, Field(ge=1, le=MAX_BIGINT)]
type TrackKey = Annotated[
    str,
    Field(pattern=r"^(spotify|bandcamp):.+$", max_length=255),
    AfterValidator(_storable),
]

# What a message of the queue `uyeradio.schedule` says.
type Snapshot = Day | ChannelSnapshot


class InvalidMessageError(Exception):
    """A message that does not follow the contract or cannot be stored."""

    def __init__(self, kind: str, reason: str) -> None:
        super().__init__(reason)
        self.kind = kind


class WireModel(BaseModel):
    """A part of a message, read as strictly as its schema says."""

    model_config = ConfigDict(strict=True, extra="forbid")


class TrackMessage(WireModel):
    """A track of `day.v1.schema.json`."""

    key: TrackKey
    title: NonEmpty
    artists: list[NonEmpty]
    duration_ms: Number


class ProgrammeMessage(WireModel):
    """The programme of an airing."""

    title: NonEmpty
    slug: Slug


class EpisodeMessage(WireModel):
    """The episode of an airing."""

    number: Number
    title: Text | None


class AiringMessage(WireModel):
    """An airing of `day.v1.schema.json`."""

    id: UuidText
    starts_at: Instant
    ends_at: Instant
    start_mode: Literal["soft", "hard"]
    programme: ProgrammeMessage
    episode: EpisodeMessage
    tracks: list[TrackMessage] = Field(min_length=1)


class DayMessage(WireModel):
    """The body of `day.v1.schema.json`."""

    schema_version: Literal[1] = Field(alias="schema")
    channel_id: Number
    slug: Slug
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    version: Version
    airings: list[AiringMessage] = Field(min_length=1)


class ChannelMessage(WireModel):
    """A channel of `channels.v1.schema.json`."""

    id: Number
    slug: Slug
    color: Color
    crossfade: bool
    tags: list[NonEmpty]


class ChannelsMessage(WireModel):
    """The body of `channels.v1.schema.json`."""

    schema_version: Literal[1] = Field(alias="schema")
    version: Version
    channels: list[ChannelMessage] = Field(min_length=1)


@final
class AiredMessage(WireModel):
    """The body of `aired.v1.schema.json`."""

    schema_version: Literal[1] = Field(alias="schema", default=1)
    id: UuidText
    channel_id: Number
    started_at: Instant
    airing_id: UuidText | None
    track_key: Annotated[str, Field(max_length=255)] | None
    title: str
    artist: str


def parse_snapshot(body: bytes) -> Snapshot:
    """Read a message of uyecast; raises `InvalidMessageError` without quoting the body."""
    kind = "unknown"
    try:
        document = json.loads(body)
        kind = "channels" if "channels" in document else "day"
        if kind == "channels":
            return _channels(ChannelsMessage.model_validate_json(body))
        return _day(DayMessage.model_validate_json(body))
    except ValidationError as error:
        fields = (".".join(map(str, item["loc"])) or "body" for item in error.errors())
        reason = f"does not match the contract: {', '.join(sorted(set(fields)))}"
        raise InvalidMessageError(kind, reason) from None
    except _DisorderError as error:
        raise InvalidMessageError(kind, str(error)) from None
    except ValueError, TypeError, RecursionError:
        raise InvalidMessageError(kind, "is not JSON with real dates and times") from None


def encode_aired(play: Play) -> bytes:
    """Render a play as an `aired` message."""
    message = AiredMessage(
        id=str(play.id),
        channel_id=play.channel_id,
        started_at=play.started_at.astimezone(UTC).replace(tzinfo=None).isoformat() + "Z",
        airing_id=None if play.airing_id is None else str(play.airing_id),
        track_key=play.track_key,
        title=play.tags.title,
        artist=play.tags.artist,
    )
    return message.model_dump_json(by_alias=True).encode()


class _DisorderError(Exception):
    """A message whose parts do not fit together."""


def _channels(message: ChannelsMessage) -> ChannelSnapshot:
    for values in ([c.id for c in message.channels], [c.slug for c in message.channels]):
        if len(values) != len(set(values)):
            raise _DisorderError("channel ids and slugs are not unique")
    channels = tuple(
        Channel(c.id, c.slug, c.color, c.crossfade, tuple(c.tags)) for c in message.channels
    )
    return ChannelSnapshot(message.version, channels)


def _day(message: DayMessage) -> Day:
    airings = tuple(_airing(airing) for airing in message.airings)
    day = Day(message.channel_id, date.fromisoformat(message.date), message.version, airings)
    _check_order(day.date, airings)
    return day


def _airing(message: AiringMessage) -> Airing:
    tracks = (
        ScheduledTrack(track.key, track.title, ", ".join(track.artists), track.duration_ms)
        for track in message.tracks
    )
    return Airing(
        id=UUID(message.id),
        starts_at=datetime.fromisoformat(message.starts_at),
        ends_at=datetime.fromisoformat(message.ends_at),
        hard=message.start_mode == "hard",
        tracks=tuple(tracks),
    )


def _check_order(day: date, airings: Sequence[Airing]) -> None:
    midnight = datetime.combine(day, time(), UTC)
    if airings[0].starts_at < midnight or airings[-1].ends_at > midnight + timedelta(days=1):
        raise _DisorderError("airings lie outside the day")
    if any(airing.ends_at <= airing.starts_at for airing in airings):
        raise _DisorderError("an airing ends before it starts")
    if any(after.starts_at < before.ends_at for before, after in pairwise(airings)):
        raise _DisorderError("airings overlap or are out of order")
    if len({airing.id for airing in airings}) != len(airings):
        raise _DisorderError("airing ids are not unique")
