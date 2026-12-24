import asyncio
import base64
import hashlib
import struct
import threading
import time
from collections.abc import Iterator
from importlib.resources import files
from pathlib import Path
from typing import Final, final

import mutagen
import structlog
from mutagen._vorbis import VCommentDict
from mutagen.apev2 import APEv2
from mutagen.flac import FLAC, Picture
from mutagen.id3 import ID3
from mutagen.mp4 import MP4Tags
from PIL import ImageOps

from app.infra.images import IMAGE_ERRORS, SIDE, decode, encode_webp, write_atomically

COVER_FORMATS: Final[tuple[str, ...]] = ("JPEG", "PNG", "WEBP", "GIF", "BMP", "TIFF")
DEFAULT_COVERS: Final[int] = 5
MAX_EMBEDDED_BYTES: Final[int] = 30 * 1024 * 1024

# A cover this young may belong to a play that is not committed yet.
PRUNE_GRACE_SECONDS: Final[float] = 3600.0

FRONT_COVER: Final[int] = 3

TAG_ERRORS: Final[tuple[type[Exception], ...]] = (
    mutagen.MutagenError,
    OSError,
    ValueError,
    TypeError,
    KeyError,
    IndexError,
    EOFError,
    struct.error,
)

logger = structlog.get_logger()


@final
class MusicDirectory:
    """The music directory; implements `MusicLibrary`."""

    def __init__(self, root: Path) -> None:
        self._root = root

    async def locate(self, path: str) -> Path | None:
        """Resolve a path, links included; None when it leads outside the directory."""
        return await asyncio.to_thread(self.resolve, path)

    def resolve(self, path: str) -> Path | None:
        """Resolve a path on the calling thread."""
        if not Path(path).is_absolute():
            return None
        try:
            resolved = Path(path).resolve()
            root = self._root.resolve()
        except OSError, ValueError, RuntimeError:
            return None
        return resolved if resolved != root and resolved.is_relative_to(root) else None


def tag_pictures(tags: object) -> Iterator[tuple[int, bytes]]:
    """Yield the pictures of one kind of tags."""
    if isinstance(tags, ID3):
        yield from ((frame.type, frame.data) for frame in tags.getall("APIC"))
    elif isinstance(tags, MP4Tags):
        yield from ((FRONT_COVER, bytes(cover)) for cover in tags.get("covr", []))
    elif isinstance(tags, APEv2):
        value = tags.get("Cover Art (Front)")
        if value is not None:
            # The file name of the picture comes first, ended by a zero byte.
            yield FRONT_COVER, bytes(value.value).split(b"\x00", 1)[-1]
    elif isinstance(tags, VCommentDict):
        for block in tags.get("metadata_block_picture", []):
            picture = Picture(base64.b64decode(block))
            yield picture.type, picture.data


def embedded_pictures(file: Path) -> Iterator[tuple[int, bytes]]:
    """Yield the type and content of every picture in the tags of an audio file."""
    audio = mutagen.File(file)
    if audio is None:
        return
    if isinstance(audio, FLAC):
        # FLAC keeps pictures beside its Vorbis comments.
        yield from ((picture.type, picture.data) for picture in audio.pictures)
    yield from tag_pictures(audio.tags)


def read_picture(file: Path) -> bytes | None:
    """Return the front cover of an audio file, or else its first picture."""
    # Opening a pipe or a device would block.
    if not file.is_file():
        return None
    try:
        pictures = list(embedded_pictures(file))
    except TAG_ERRORS:
        logger.warning("cover_tags_unreadable", exc_info=True)
        return None
    pictures.sort(key=lambda picture: picture[0] != FRONT_COVER)
    return pictures[0][1] if pictures else None


def to_cover(data: bytes) -> bytes | None:
    """Turn a picture into a cover; None when it cannot be decoded."""
    if len(data) > MAX_EMBEDDED_BYTES:
        return None
    try:
        return encode_webp(ImageOps.contain(decode(data, COVER_FORMATS), (SIDE, SIDE)))
    except IMAGE_ERRORS:
        logger.warning("cover_unusable", exc_info=True)
        return None


def default_cover(key: str) -> bytes:
    """Return the bundled cover that `key` picks."""
    number = int.from_bytes(hashlib.sha256(key.encode("utf-8", "replace")).digest()) % (
        DEFAULT_COVERS
    )
    data = files("app.infra").joinpath("st_covers", f"{number + 1}.jpg").read_bytes()
    cover = to_cover(data)
    if cover is None:
        raise RuntimeError("A bundled cover is broken")
    return cover


@final
class FileCoverStore:
    """Covers in a directory, named by content hash; implements `CoverStore`."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

        # Keeps a prune from deleting a file that is being written again.
        self._lock = threading.Lock()

    def path(self, digest: str) -> Path:
        """File of a cover; the digest must be a validated hex hash."""
        return self._directory / f"{digest}.webp"

    async def cover_for(self, file: Path, key: str) -> str:
        """Store the track's cover, or a default chosen by `key`, and return its digest."""
        return await asyncio.to_thread(self._store, file, key)

    async def prune(self, used: set[str]) -> int:
        """Delete covers that no play uses, except those just written."""
        return await asyncio.to_thread(self._prune, used)

    def _store(self, file: Path, key: str) -> str:
        picture = read_picture(file)
        cover = (to_cover(picture) if picture is not None else None) or default_cover(key)
        digest = hashlib.sha256(cover).hexdigest()
        with self._lock:
            target = self.path(digest)
            if target.is_file():
                target.touch()
            else:
                write_atomically(target, cover)
        return digest

    def _prune(self, used: set[str]) -> int:
        if not self._directory.is_dir():
            return 0
        removed = 0
        for file in self._directory.iterdir():
            with self._lock:
                if file.suffix == ".webp" and file.stem in used:
                    continue
                if file.suffix not in (".webp", ".tmp"):
                    continue
                if time.time() - file.stat().st_mtime < PRUNE_GRACE_SECONDS:
                    continue
                file.unlink()
                removed += 1
        return removed
