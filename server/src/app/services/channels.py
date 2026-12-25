import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal, Protocol, final

SLUG_PATTERN: Final[re.Pattern[str]] = re.compile(r"[a-z0-9-]+")

type Color = Literal["blue", "red"]


@final
@dataclass(frozen=True, slots=True)
class Channel:
    """One station of the channel list."""

    id: int
    slug: str
    color: Color

    # Whether its tracks are mixed into each other.
    crossfade: bool

    tags: tuple[str, ...]


@final
@dataclass(frozen=True, slots=True)
class ChannelSnapshot:
    """A version of the whole channel list."""

    version: int
    channels: tuple[Channel, ...]


class ChannelListRepository(Protocol):
    """The channel list received from uyecast."""

    async def get(self) -> Sequence[Channel] | None:
        """Return the stored list; None before the first one."""
        ...

    async def replace(self, version: int, channels: Sequence[Channel]) -> bool:
        """Store a list; False when the stored version is as high or higher."""
        ...


def parse_channels(document: object) -> tuple[Channel, ...]:
    """Read the content of `channels.json`; raise ValueError for anything unexpected."""
    if not isinstance(document, Mapping) or not isinstance(document.get("channels"), list):
        raise ValueError("The channel list must be an object with a `channels` list")
    channels = tuple(parse_channel(entry) for entry in document["channels"])
    for values in ([c.id for c in channels], [c.slug for c in channels]):
        if len(values) != len(set(values)):
            raise ValueError("Channel ids and slugs must be unique")
    return channels


def parse_channel(entry: object) -> Channel:
    """Read one channel of the list."""
    if not isinstance(entry, Mapping):
        raise ValueError("A channel must be an object")
    number, slug, color, tags = (entry.get(key) for key in ("id", "slug", "color", "tags"))
    if not isinstance(number, int) or isinstance(number, bool) or number < 1:
        raise ValueError("A channel id must be a positive integer")
    if not isinstance(slug, str) or not SLUG_PATTERN.fullmatch(slug):
        raise ValueError("A channel slug may hold a-z, 0-9 and dashes")
    if color not in ("blue", "red"):
        raise ValueError(f"Channel {slug}: color must be blue or red")
    crossfade = entry.get("crossfade")
    if not isinstance(crossfade, bool):
        raise ValueError(f"Channel {slug}: crossfade must be true or false")
    if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
        raise ValueError(f"Channel {slug}: tags must be a list of strings")
    return Channel(id=number, slug=slug, color=color, crossfade=crossfade, tags=tuple(tags))
