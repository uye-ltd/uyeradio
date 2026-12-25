import json
from pathlib import Path

import pytest

from app.tools import build_playlists, import_avatars
from tests.media import picture


@pytest.fixture
def environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    for name, value in {
        "DATA_DIR": "data",
        "MUSIC_DIR": "music",
        "PLAYLISTS_DIR": "playlists",
        "CHANNELS_FILE": "channels.json",
    }.items():
        monkeypatch.setenv(f"UYERADIO_{name}", str(tmp_path / value))
    channel = {"id": 1, "slug": "one", "color": "red", "crossfade": True, "tags": []}
    (tmp_path / "channels.json").write_text(json.dumps({"channels": [channel]}))
    return tmp_path


def test_playlists_are_built_from_the_rules(
    environment: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (environment / "music" / "a").mkdir(parents=True)
    (environment / "music" / "a" / "1.mp3").write_bytes(b"x")
    rules = environment / "rules.json"
    rules.write_text(json.dumps({"one": {"include": ["a"]}}))
    monkeypatch.setenv("UYERADIO_PLAYLIST_RULES_FILE", str(rules))

    build_playlists.main([])

    assert (environment / "playlists" / "one.m3u8").is_file()

    # The list from uyecast replaces the default one.
    (environment / "playlists" / "channels.json").write_text(
        (environment / "channels.json").read_text().replace("one", "two")
    )
    with pytest.raises(SystemExit, match="not built: one"):
        build_playlists.main([])


def test_a_failed_channel_fails_the_build(
    environment: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rules = environment / "rules.json"
    rules.write_text(json.dumps({"one": {"include": ["gone"]}}))
    monkeypatch.setenv("UYERADIO_PLAYLIST_RULES_FILE", str(rules))

    with pytest.raises(SystemExit, match="not built: one"):
        build_playlists.main([])


@pytest.mark.parametrize(
    ("argv", "rules", "message"),
    [
        (["x"], None, "usage"),
        ([], None, "RULES_FILE"),
        ([], "missing.json", "not built"),
    ],
)
def test_playlist_mistakes_are_explained(
    environment: Path,
    monkeypatch: pytest.MonkeyPatch,
    argv: list[str],
    rules: str | None,
    message: str,
) -> None:
    if rules is not None:
        monkeypatch.setenv("UYERADIO_PLAYLIST_RULES_FILE", str(environment / rules))

    with pytest.raises(SystemExit, match=message):
        build_playlists.main(argv)


def test_avatars_are_imported_and_importing_again_changes_nothing(environment: Path) -> None:
    source = environment / "source"
    source.mkdir()
    for name in ("1.jpg", "2.png", "0.png", "cover.png", "3.gif"):
        (source / name).write_bytes(picture())
    library = environment / "data" / "avatars" / "library"

    import_avatars.main([str(source)])
    first = {f.name: f.stat().st_mtime_ns for f in library.iterdir()}
    import_avatars.main([str(source)])

    assert sorted(first) == ["1.webp", "2.webp"]
    assert {f.name: f.stat().st_mtime_ns for f in library.iterdir()} == first


def test_broken_pictures_fail_the_import(environment: Path) -> None:
    (environment / "7.jpg").write_bytes(b"junk")

    with pytest.raises(SystemExit, match="1 pictures"):
        import_avatars.main([str(environment)])


@pytest.mark.parametrize("argv", [[], ["missing"]])
def test_the_import_needs_a_directory(environment: Path, argv: list[str]) -> None:
    with pytest.raises(SystemExit, match="usage"):
        import_avatars.main(argv)
