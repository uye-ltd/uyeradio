import io
import os
import struct
import tempfile
from pathlib import Path
from typing import Final

from PIL import Image, ImageOps

SIDE: Final[int] = 600
MAX_PIXELS: Final[int] = 40_000_000

# Everything Pillow raises for a broken, truncated or oversized picture.
IMAGE_ERRORS: Final[tuple[type[Exception], ...]] = (
    OSError,
    ValueError,
    TypeError,
    KeyError,
    IndexError,
    EOFError,
    SyntaxError,
    OverflowError,
    struct.error,
    Image.DecompressionBombError,
    Image.DecompressionBombWarning,
)


def decode(data: bytes, formats: tuple[str, ...]) -> Image.Image:
    """Decode a picture of one of the formats; its size is checked before the pixels are read."""
    image = Image.open(io.BytesIO(data), formats=formats)
    if image.width * image.height > MAX_PIXELS:
        raise ValueError("The picture has too many pixels")
    image.load()
    oriented = ImageOps.exif_transpose(image)
    has_alpha = oriented.has_transparency_data
    return oriented.convert("RGBA" if has_alpha else "RGB")


def encode_webp(image: Image.Image) -> bytes:
    """Encode as WebP without any metadata of the source."""
    image.info.clear()
    output = io.BytesIO()
    image.save(output, "WEBP", quality=85)
    return output.getvalue()


def write_atomically(target: Path, data: bytes) -> None:
    """Replace a file so that readers see the old or the new content, never a part."""
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(dir=target.parent, prefix=".", suffix=".tmp")
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as file:
            os.fchmod(file.fileno(), 0o644)
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
