import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Final

import pytest
from PIL import ExifTags, Image

from app.infra import images
from app.infra.images import MAX_PIXELS, MAX_SIDE, UnusablePictureError, thumbnail
from tests.media import encode, open_picture, picture

# Prints how far the peak memory of the process rises with four uploads at once.
PEAK: Final[str] = """
import resource, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from app.infra.avatars import square_avatar

large, small = (Path(name).read_bytes() for name in sys.argv[1:])
square_avatar(small)
before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
with ThreadPoolExecutor(4) as pool:
    list(pool.map(square_avatar, [large] * 4))
print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before)
"""

MIB: Final[int] = 1024 * 1024
RSS_UNIT: Final[int] = 1 if sys.platform == "darwin" else 1024


def halves(size: tuple[int, int], mode: str = "RGB") -> Image.Image:
    image = Image.new("RGB", size, "red")
    image.paste("blue", (size[0] // 2, 0, *size))
    return image.convert(mode)


def color_at(image: Image.Image, x: int, y: int) -> str:
    red, _, blue = image.convert("RGB").crop((x, y, x + 1, y + 1)).tobytes()
    return "red" if red > blue else "blue"


def test_the_largest_picture_needs_little_memory(tmp_path: Path) -> None:
    side = int(MAX_PIXELS**0.5)
    large, small = tmp_path / "large.png", tmp_path / "small.png"
    large.write_bytes(encode(Image.new("RGBA", (side, side), (9, 9, 9, 9)), "PNG"))
    small.write_bytes(picture())

    result = subprocess.run(  # noqa: S603 - this interpreter and files of the test
        [sys.executable, "-c", PEAK, str(large), str(small)],
        capture_output=True,
        text=True,
        check=True,
    )

    assert int(result.stdout) * RSS_UNIT < 200 * MIB


@pytest.mark.parametrize(
    "size",
    [(MAX_PIXELS // 1000 + 1, 1000), (MAX_SIDE + 1, 1)],
    ids=["pixels", "side"],
)
def test_pictures_over_the_limit_are_not_decoded(
    monkeypatch: pytest.MonkeyPatch, size: tuple[int, int]
) -> None:
    data = encode(Image.new("1", size), "PNG")
    monkeypatch.setattr("PIL.PngImagePlugin.PngImageFile.load", None)

    with pytest.raises(UnusablePictureError, match="too many pixels"):
        thumbnail(data, ("PNG",), square=False)


def test_formats_with_costly_decoders_have_a_lower_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(images, "MAX_PIXELS_OTHER", 16)

    assert thumbnail(picture((8, 4)), ("PNG",), square=False)
    with pytest.raises(UnusablePictureError):
        thumbnail(picture((8, 4), kind="WEBP"), ("WEBP",), square=False)


def test_one_picture_is_decoded_at_a_time(monkeypatch: pytest.MonkeyPatch) -> None:
    shrink = images.shrink
    decoding = threading.Lock()

    def alone(data: bytes, formats: tuple[str, ...], *, square: bool) -> Image.Image:
        if not decoding.acquire(blocking=False):
            raise ValueError("Two pictures at once")
        try:
            return shrink(data, formats, square=square)
        finally:
            decoding.release()

    monkeypatch.setattr(images, "shrink", alone)
    data = picture((2000, 2000))

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: thumbnail(data, ("PNG",), square=True), range(8)))

    assert len(set(results)) == 1


@pytest.mark.parametrize("kind", ["JPEG", "PNG", "WEBP"])
@pytest.mark.parametrize("size", [(40, 20), (4000, 2000)], ids=["small", "large"])
def test_the_orientation_of_a_photo_is_applied(kind: str, size: tuple[int, int]) -> None:
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6

    result = open_picture(thumbnail(encode(halves(size), kind, exif=exif), (kind,), square=False))

    assert result.size == (300, 600)
    assert (color_at(result, 150, 50), color_at(result, 150, 550)) == ("red", "blue")


@pytest.mark.parametrize(
    ("mode", "kind"),
    [
        ("RGB", "JPEG"),
        ("CMYK", "JPEG"),
        ("RGB", "PNG"),
        ("P", "PNG"),
        ("RGBA", "PNG"),
        ("P", "GIF"),
    ],
)
def test_large_pictures_are_shrunk_whole(mode: str, kind: str) -> None:
    data = encode(halves((3001, 1501), mode), kind)

    result = open_picture(thumbnail(data, (kind,), square=False))

    assert result.size == (600, 300)
    corners = [color_at(result, x, y) for x in (2, 597) for y in (2, 297)]
    assert corners == ["red", "red", "blue", "blue"]


def test_the_centre_square_is_kept() -> None:
    image = Image.new("RGB", (4000, 1300), "blue")
    image.paste("red", (1350, 0, 2650, 1300))

    result = open_picture(thumbnail(encode(image, "PNG"), ("PNG",), square=True))

    assert result.size == (600, 600)
    assert {color_at(result, x, 300) for x in (1, 300, 598)} == {"red"}


def test_transparency_is_kept() -> None:
    data = encode(Image.new("RGBA", (3000, 3000), (255, 0, 0, 0)), "PNG")

    result = open_picture(thumbnail(data, ("PNG",), square=False))

    assert result.mode == "RGBA"
    assert result.getchannel("A").getextrema() == (0, 0)
