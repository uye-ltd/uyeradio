import hashlib
from pathlib import Path

import pytest

from app.infra import track_files
from app.infra.track_files import DemoTracks
from tests.media import MP3_FRAME


def write(path: Path, frames: int = 100) -> None:
    path.write_bytes(MP3_FRAME * frames)


async def test_the_key_chooses_a_file_by_its_hash(tmp_path: Path) -> None:
    for name in ("b.mp3", "a.mp3", "c.mp3", "notes.txt"):
        write(tmp_path / name)
    (tmp_path / "folder.mp3").mkdir()
    keys = [f"spotify:{number}" for number in range(20)]

    found = await DemoTracks(tmp_path).locate(keys)

    names = ["a.mp3", "b.mp3", "c.mp3"]
    for key in keys:
        digest = int.from_bytes(hashlib.sha256(key.encode()).digest(), "big")
        assert found[key].path == str(tmp_path / names[digest % 3])
        assert found[key].duration == pytest.approx(100 * 1152 / 44100, abs=0.05)
        assert found[key].stand_in


async def test_an_unreadable_file_has_no_tracks_but_keeps_its_place(tmp_path: Path) -> None:
    write(tmp_path / "a.mp3")
    (tmp_path / "b.mp3").write_bytes(b"not audio")
    keys = [f"spotify:{number}" for number in range(20)]

    found = await DemoTracks(tmp_path).locate(keys)

    expected = {key for key in keys if hashlib.sha256(key.encode()).digest()[-1] % 2 == 0}
    assert found.keys() == expected


@pytest.mark.parametrize("directory", [None, "empty", "missing"])
async def test_there_is_no_audio_without_files(tmp_path: Path, directory: str | None) -> None:
    (tmp_path / "empty").mkdir()

    tracks = DemoTracks(None if directory is None else tmp_path / directory)

    assert await tracks.locate(["spotify:a"]) == {}


async def test_lengths_are_measured_again_only_after_a_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    measured: list[Path] = []

    def measure(file: Path) -> float:
        measured.append(file)
        return 1.0

    monkeypatch.setattr(track_files, "audio_length", measure)
    write(tmp_path / "a.mp3")
    tracks = DemoTracks(tmp_path)

    await tracks.locate(["k"])
    await tracks.locate(["k"])
    assert len(measured) == 1

    write(tmp_path / "a.mp3", 101)
    await tracks.locate(["k"])
    assert len(measured) == 2
