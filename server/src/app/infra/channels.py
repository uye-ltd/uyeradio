import json
from pathlib import Path
from typing import Final

import structlog

from app.services.channels import Channel, parse_channels

# The name of the generated list in the playlists directory, where liquidsoap looks for it.
GENERATED_NAME: Final[str] = "channels.json"


def load_channels(path: Path, *, required: bool) -> tuple[Channel, ...]:
    """Read a channel list; a missing optional file means no channels."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        if required:
            raise
        structlog.get_logger().warning("channels_file_missing", path=str(path))
        return ()
    return parse_channels(json.loads(text))


def current_channels(playlists: Path, default: Path) -> tuple[Channel, ...]:
    """Read the generated channel list, or the default one before the first start of the server."""
    generated = playlists / GENERATED_NAME
    return load_channels(generated if generated.is_file() else default, required=True)
