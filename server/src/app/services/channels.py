import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Literal, final

SLUG_PATTERN: Final[re.Pattern[str]] = re.compile(r"[a-z0-9-]+")

type Color = Literal["blue", "red"]


@final
@dataclass(frozen=True, slots=True)
class Channel:
    """One station of the channel list."""

    id: int
    slug: str
    color: Color
    tags: tuple[str, ...]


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
    if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
        raise ValueError(f"Channel {slug}: tags must be a list of strings")
    return Channel(id=number, slug=slug, color=color, tags=tuple(tags))
