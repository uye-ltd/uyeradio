import io
import os
import struct
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Final, final

from PIL import ExifTags, Image, ImageOps

SIDE: Final[int] = 600

# Room for the 24 megapixel photos of phones and for scans of a cover at 1000 dpi.
MAX_PIXELS: Final[int] = 25_000_000
MAX_SIDE: Final[int] = 20_000

# Pillow decodes the other formats through several full-size copies.
LEAN_FORMATS: Final[frozenset[str]] = frozenset({"JPEG", "MPO", "PNG"})
MAX_PIXELS_OTHER: Final[int] = 10_000_000

# Rows of the shrunk picture that are converted at once.
STRIP_ROWS: Final[int] = 64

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
    MemoryError,
    struct.error,
    Image.DecompressionBombError,
    Image.DecompressionBombWarning,
)

# Uploads and covers share this thread, so the process decodes one picture at a time. A lock would
# not do: the allocator keeps freed pixels for the thread that decoded them.
decoder = ThreadPoolExecutor(max_workers=1, thread_name_prefix="images")


@final
class UnusablePictureError(Exception):
    """The picture is broken, too large or of another format."""


def thumbnail(data: bytes, formats: tuple[str, ...], *, square: bool) -> bytes:
    """Turn a picture into a WebP that fits `SIDE`, cropped to its centre square if asked."""
    result = decoder.submit(convert, data, formats, square=square).result()
    if isinstance(result, str):
        raise UnusablePictureError(result)
    return result


def convert(data: bytes, formats: tuple[str, ...], *, square: bool) -> bytes | str:
    """Return the WebP or a failure as text; a traceback would keep the decoded pixels alive."""
    resize = ImageOps.fit if square else ImageOps.contain
    try:
        return encode_webp(resize(shrink(data, formats, square=square), (SIDE, SIDE)))
    except IMAGE_ERRORS as exc:
        return f"{type(exc).__name__}: {exc}"


def shrink(data: bytes, formats: tuple[str, ...], *, square: bool) -> Image.Image:
    """Decode a picture upright in RGB or RGBA, reduced to no less than twice `SIDE`.

    The decoded pixels are the only full-size copy: the rest works on strips.
    """
    image = Image.open(io.BytesIO(data), formats=formats)
    limit = MAX_PIXELS if image.format in LEAN_FORMATS else MAX_PIXELS_OTHER
    if image.width * image.height > limit or max(image.size) > MAX_SIDE:
        raise ValueError("The picture has too many pixels")

    # The JPEG decoder itself can halve a picture, up to three times.
    scale = reduction(image.size, square=square)
    image.draft(None, (max(1, image.width // scale), max(1, image.height // scale)))
    image.load()

    left, top, right, bottom = centre_square(image.size) if square else (0, 0, *image.size)
    factor = reduction(image.size, square=square)
    size = (-((left - right) // factor), -((top - bottom) // factor))
    mode = "RGBA" if image.has_transparency_data else "RGB"
    result = Image.new(mode, size)
    for row in range(0, size[1], STRIP_ROWS):
        upper = top + row * factor
        lower = min(bottom, upper + STRIP_ROWS * factor)
        strip = image.crop((left, upper, right, lower)).convert(mode)
        result.paste(strip.reduce(factor), (0, row))

    orientation = image.getexif().get(ExifTags.Base.Orientation, 1)
    result.getexif()[ExifTags.Base.Orientation] = orientation
    return ImageOps.exif_transpose(result)


def centre_square(size: tuple[int, int]) -> tuple[int, int, int, int]:
    """Return the box of the largest square in the middle."""
    side = min(size)
    left, top = (size[0] - side) // 2, (size[1] - side) // 2
    return left, top, left + side, top + side


def reduction(size: tuple[int, int], *, square: bool) -> int:
    """Return by which whole number a picture can shrink before the exact resize."""
    return max(1, (min(size) if square else max(size)) // (2 * SIDE))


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
