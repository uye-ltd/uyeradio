import asyncio
import hashlib
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import final

import mutagen
import structlog

from app.infra.covers import TAG_ERRORS
from app.services.schedule import TrackFile

logger = structlog.get_logger()


def audio_length(file: Path) -> float | None:
    """Return the length of an audio file in seconds; None when it cannot be read."""
    try:
        audio = mutagen.File(file)
        length = 0.0 if audio is None else float(audio.info.length)
    except TAG_ERRORS:
        length = 0.0
    if length <= 0:
        logger.warning("track_file_unreadable", file=file.name)
        return None
    return length


@final
class DemoTracks:
    """Stand in demo files for real audio; implements `TrackFiles`.

    The choice is the "Demo audio" rule of docs/contracts/README.md, shared with uyecast.
    """

    def __init__(self, directory: Path | None) -> None:
        self._directory = directory

        # Lengths by path, change time and size.
        self._lengths: dict[tuple[Path, int, int], float | None] = {}

    async def locate(self, keys: Collection[str]) -> Mapping[str, TrackFile]:
        """Pick a demo file for every key; none without a directory of mp3 files."""
        return await asyncio.to_thread(self._locate, keys)

    def _locate(self, keys: Collection[str]) -> Mapping[str, TrackFile]:
        if self._directory is None:
            return {}
        try:
            found = [path for path in self._directory.iterdir() if path.suffix == ".mp3"]
            names = sorted((path for path in found if path.is_file()), key=lambda path: path.name)
            files = [self._measure(path.absolute()) for path in names]
        except OSError:
            logger.warning("demo_audio_unreadable", exc_info=True)
            return {}
        if not files:
            return {}

        located = {}
        for key in keys:
            file = files[int.from_bytes(hashlib.sha256(key.encode()).digest()) % len(files)]
            if file is not None:
                located[key] = file
        return located

    def _measure(self, path: Path) -> TrackFile | None:
        status = path.stat()
        known = (path, status.st_mtime_ns, status.st_size)
        if known not in self._lengths:
            self._lengths[known] = audio_length(path)
        length = self._lengths[known]
        return None if length is None else TrackFile(str(path), length, stand_in=True)
