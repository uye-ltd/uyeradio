import json
from pathlib import Path

import structlog

from app.services.channels import Channel, parse_channels


def load_channels(path: Path, *, required: bool) -> tuple[Channel, ...]:
    """Read the channel list; a missing optional file means no channels."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        if required:
            raise
        structlog.get_logger().warning("channels_file_missing", path=str(path))
        return ()
    return parse_channels(json.loads(text))
