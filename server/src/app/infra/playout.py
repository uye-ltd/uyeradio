import asyncio
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import final

from app.infra.channels import GENERATED_NAME
from app.infra.images import write_atomically
from app.services.channels import Channel


def replace_json(target: Path, document: Mapping[str, object]) -> None:
    """Replace a JSON file unless it has this content already."""
    data = json.dumps(document, ensure_ascii=False).encode("utf-8")
    try:
        unchanged = target.read_bytes() == data
    except FileNotFoundError:
        unchanged = False
    if not unchanged:
        write_atomically(target, data)


@final
class PlaylistsDirectory:
    """The directory that liquidsoap reads; implements `PlayoutFiles`."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    async def write_channels(self, channels: Sequence[Channel]) -> None:
        """Replace the channel list; liquidsoap keeps to its default while there is none."""
        if channels:
            document = {"channels": [asdict(channel) for channel in channels]}
            await asyncio.to_thread(replace_json, self._directory / GENERATED_NAME, document)
