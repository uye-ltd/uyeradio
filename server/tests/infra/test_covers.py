import base64
import hashlib
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import pytest
from mutagen.apev2 import APEBinaryValue, APEv2
from mutagen.flac import Picture
from mutagen.mp4 import MP4Cover, MP4Tags
from PIL import Image

from app.infra import covers
from app.infra.covers import (
    DEFAULT_COVERS,
    PRUNE_GRACE_SECONDS,
    FileCoverStore,
    MusicDirectory,
    default_cover,
    read_picture,
    tag_pictures,
    to_cover,
)
from app.infra.images import MAX_SIDE
from app.services.channels import Channel
from app.services.radio import Radio, TrackReport, TrackTags
from tests.fakes import FakeStore
from tests.media import open_picture, picture, write_flac, write_mp3

VORBIS: Final[str] = "metadata_block_picture"


@pytest.fixture
def store(tmp_path: Path) -> FileCoverStore:
    return FileCoverStore(tmp_path / "covers")


@pytest.mark.parametrize("writer", [write_mp3, write_flac])
async def test_the_front_cover_is_stored_as_webp(
    store: FileCoverStore,
    tmp_path: Path,
    writer: object,
) -> None:
    back, front = picture(color="blue"), picture((1200, 300), "red")
    track = writer(tmp_path / "track", (4, back), (3, front))  # type: ignore[operator]

    digest = await store.cover_for(track, "key")

    data = store.path(digest).read_bytes()
    image = open_picture(data)
    assert digest == hashlib.sha256(data).hexdigest()
    assert (image.format, image.size) == ("WEBP", (600, 150))


async def test_the_same_cover_is_written_once(store: FileCoverStore, tmp_path: Path) -> None:
    track = write_mp3(tmp_path / "a.mp3", (3, picture()))

    first = await store.cover_for(track, "one")
    os.utime(store.path(first), (0, 0))
    second = await store.cover_for(track, "two")

    assert first == second
    assert store.path(first).stat().st_mtime > 0
    assert [f.name for f in store.path(first).parent.iterdir()] == [f"{first}.webp"]


@pytest.mark.parametrize(
    "content",
    [b"", b"not audio", None],
    ids=["empty", "junk", "missing"],
)
async def test_a_track_without_a_usable_cover_gets_a_default(
    store: FileCoverStore, tmp_path: Path, content: bytes | None
) -> None:
    track = tmp_path / "a.mp3"
    if content is not None:
        track.write_bytes(content)

    digest = await store.cover_for(track, "key")

    assert store.path(digest).read_bytes() == default_cover("key")


async def test_a_broken_picture_gets_a_default(store: FileCoverStore, tmp_path: Path) -> None:
    track = write_mp3(tmp_path / "a.mp3", (3, picture()[:40]))

    digest = await store.cover_for(track, "key")

    assert store.path(digest).read_bytes() == default_cover("key")


async def test_a_refused_cover_is_decoded_once(
    store: FileCoverStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    decoded: list[Path] = []

    def spy(file: Path) -> bytes | None:
        decoded.append(file)
        return read_picture(file)

    monkeypatch.setattr(covers, "read_picture", spy)
    track = write_mp3(tmp_path / "a.mp3", (3, picture((MAX_SIDE + 1, 1))))
    plays = FakeStore()
    channel = Channel(1, "one", "red", crossfade=False, tags=())
    radio = Radio([channel], plays.unit_of_work, MusicDirectory(tmp_path), store)
    report = TrackReport("one", str(track), datetime.now(UTC), TrackTags(title="kept"))

    await radio.report(report)
    await radio.report(report)

    assert len(decoded) == 1
    assert [play.tags.title for play in plays.plays] == ["kept"]
    assert store.path(plays.plays[0].cover).is_file()


def test_unreadable_tags_are_no_picture(tmp_path: Path) -> None:
    track = tmp_path / "a.flac"
    track.write_bytes(b"fLaC\x00\x00")

    assert read_picture(track) is None
    assert read_picture(tmp_path) is None


def test_every_default_cover_is_reachable_and_stable() -> None:
    found = {default_cover(f"key {number}") for number in range(60)}

    assert len(found) == DEFAULT_COVERS
    assert default_cover("key") == default_cover("key")


def test_oversized_pictures_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.infra.images.MAX_PIXELS", 16)

    assert to_cover(picture((8, 4))) is None

    monkeypatch.setattr(covers, "MAX_EMBEDDED_BYTES", 4)
    assert to_cover(picture((2, 2))) is None


def test_a_picture_that_exhausts_memory_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    def exhausted(*_: object, **__: object) -> None:
        raise MemoryError

    monkeypatch.setattr("app.infra.images.shrink", exhausted)

    assert to_cover(picture()) is None


def test_a_bomb_header_is_not_decoded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 4)

    assert to_cover(picture((8, 4))) is None


def test_a_broken_bundled_cover_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(covers, "to_cover", lambda _: None)

    with pytest.raises(RuntimeError, match="bundled"):
        default_cover("key")


def test_pictures_of_other_tag_formats() -> None:
    mp4 = MP4Tags()
    mp4["covr"] = [MP4Cover(b"mp4")]
    ape = APEv2()
    ape["Cover Art (Front)"] = APEBinaryValue(b"cover.png\x00ape")

    assert list(tag_pictures(mp4)) == [(3, b"mp4")]
    assert list(tag_pictures(ape)) == [(3, b"ape")]
    assert list(tag_pictures(APEv2())) == []
    assert list(tag_pictures(None)) == []


def test_pictures_of_vorbis_comments() -> None:
    from mutagen._vorbis import VCommentDict  # noqa: PLC0415

    block = Picture()
    block.type, block.data = 3, b"ogg"
    tags = VCommentDict()
    tags[VORBIS] = [base64.b64encode(block.write()).decode()]

    assert list(tag_pictures(tags)) == [(3, b"ogg")]


async def test_prune_keeps_used_and_young_covers(store: FileCoverStore) -> None:
    directory = store.path("x").parent
    assert await store.prune(set()) == 0

    directory.mkdir(parents=True)
    old = time.time() - PRUNE_GRACE_SECONDS - 1
    for name in ("used.webp", "orphan.webp", ".half.tmp", "young.webp", "notes.txt"):
        (directory / name).write_bytes(b"x")
        if name != "young.webp":
            os.utime(directory / name, (old, old))

    assert await store.prune({"used"}) == 2
    assert sorted(f.name for f in directory.iterdir()) == ["notes.txt", "used.webp", "young.webp"]


@pytest.mark.parametrize(
    "path",
    ["relative.mp3", "{root}/../outside.mp3", "/etc/passwd", "{root}", "{root}/link/x.mp3"],
)
async def test_paths_leading_outside_are_refused(tmp_path: Path, path: str) -> None:
    root = tmp_path / "music"
    root.mkdir()
    (root / "link").symlink_to(tmp_path)

    assert await MusicDirectory(root).locate(path.format(root=root)) is None


async def test_paths_inside_are_resolved(tmp_path: Path) -> None:
    root = tmp_path / "music"
    root.mkdir()

    found = await MusicDirectory(root).locate(f"{root}/sub/../a.mp3")

    assert found == root.resolve() / "a.mp3"
    assert await MusicDirectory(root).locate(f"{root}/a\x00.mp3") is None
