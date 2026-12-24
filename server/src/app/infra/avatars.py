import asyncio
import random
from collections.abc import Sequence
from pathlib import Path
from typing import Final, final

from PIL import Image

from app.infra.images import (
    SIDE,
    UnusablePictureError,
    encode_webp,
    thumbnail,
    write_atomically,
)
from app.services.accounts import InvalidImageError

UPLOAD_FORMATS: Final[tuple[str, ...]] = ("JPEG", "PNG")
PLACEHOLDER_COLOR: Final[tuple[int, int, int]] = (128, 128, 128)


def square_avatar(data: bytes) -> bytes:
    """Crop the centre square of a JPEG or PNG and scale it to the avatar size."""
    return thumbnail(data, UPLOAD_FORMATS, square=True)


@final
class AvatarLibrary:
    """Numbered avatars in a directory; implements `AvatarImages`."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    async def from_upload(self, data: bytes) -> bytes:
        """Turn an uploaded JPEG or PNG into an avatar."""
        try:
            return await asyncio.to_thread(square_avatar, data)
        except UnusablePictureError as exc:
            raise InvalidImageError from exc

    async def from_library(self, number: int) -> bytes | None:
        """Return a library avatar, or None when the library has no such number."""
        return await asyncio.to_thread(self._read, number)

    async def random(self, count: int) -> Sequence[bytes]:
        """Pick different library avatars, repeating only when there are too few."""
        return await asyncio.to_thread(self._random, count)

    async def placeholder(self) -> bytes:
        """Return a plain grey square."""
        return encode_webp(Image.new("RGB", (SIDE, SIDE), PLACEHOLDER_COLOR))

    def numbers(self) -> list[int]:
        """Numbers that the library holds."""
        if not self._directory.is_dir():
            return []
        names = (file.stem for file in self._directory.glob("*.webp"))
        return sorted(int(name) for name in names if name.isascii() and name.isdigit())

    def add(self, number: int, source: bytes) -> bool:
        """Store a picture under a number; False when it is stored already."""
        avatar = square_avatar(source)
        if self._read(number) == avatar:
            return False
        write_atomically(self._file(number), avatar)
        return True

    def _file(self, number: int) -> Path:
        return self._directory / f"{number}.webp"

    def _read(self, number: int) -> bytes | None:
        try:
            return self._file(number).read_bytes()
        except FileNotFoundError, OverflowError, OSError:
            return None

    def _random(self, count: int) -> list[bytes]:
        numbers = self.numbers()
        if not numbers:
            return []
        picked = random.sample(numbers, min(count, len(numbers)))
        picked += random.choices(numbers, k=count - len(picked))  # noqa: S311 - not a secret
        return [image for number in picked if (image := self._read(number)) is not None]
