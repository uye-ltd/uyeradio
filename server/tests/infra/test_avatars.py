from pathlib import Path

import pytest
from PIL import Image

from app.infra.avatars import AvatarLibrary
from app.infra.images import MAX_PIXELS
from app.services.accounts import InvalidImageError
from tests.media import open_picture, picture


@pytest.fixture
def library(tmp_path: Path) -> AvatarLibrary:
    return AvatarLibrary(tmp_path / "library")


async def test_uploads_are_cropped_square_and_stripped(library: AvatarLibrary) -> None:
    exif = Image.Exif()
    exif[0x010F] = "Camera"
    source = picture((900, 300), kind="JPEG", exif=exif.tobytes(), comment=b"secret")

    avatar = await library.from_upload(source)

    image = open_picture(avatar)
    assert (image.format, image.size) == ("WEBP", (600, 600))
    assert not image.getexif()
    assert b"Camera" not in avatar
    assert b"secret" not in avatar


@pytest.mark.parametrize("data", [b"", b"junk", picture(kind="GIF"), picture()[:40]])
async def test_other_files_are_refused(library: AvatarLibrary, data: bytes) -> None:
    with pytest.raises(InvalidImageError):
        await library.from_upload(data)


async def test_the_library_holds_numbered_pictures(library: AvatarLibrary) -> None:
    assert list(await library.random(3)) == []
    assert await library.from_library(1) is None

    assert library.add(1, picture(color="red")) is True
    assert library.add(1, picture(color="red")) is False
    assert library.add(2, picture(color="blue")) is True

    assert library.numbers() == [1, 2]
    assert await library.from_library(2) != await library.from_library(1)
    assert await library.from_library(10**30) is None
    assert len(set(await library.random(2))) == 2
    assert len(await library.random(3)) == 3


async def test_the_placeholder_is_a_square(library: AvatarLibrary) -> None:
    assert open_picture(await library.placeholder()).size == (600, 600)


def test_the_refusal_names_the_limit() -> None:
    assert f"up to {MAX_PIXELS // 10**6} megapixels" in str(InvalidImageError())
