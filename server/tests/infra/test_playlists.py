import json
import os
from pathlib import Path

import pytest

from app.infra.playlists import PlaylistRule, build_playlists, load_rules, matching_files

SLUGS = ("one", "two")


@pytest.fixture
def music(tmp_path: Path) -> Path:
    root = tmp_path / "music"
    for name in ("a/1.mp3", "a/sub/2.FLAC", "a/3.txt", "a/._4.mp3", "a/.hidden/5.mp3", "b/6.mp3"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(b"x")
    return root


def rules_file(tmp_path: Path, document: object) -> Path:
    file = tmp_path / "rules.json"
    file.write_text(json.dumps(document))
    return file


def test_a_rule_picks_tracks(music: Path, tmp_path: Path) -> None:
    (tmp_path / "outside.mp3").write_bytes(b"x")
    (music / "a" / "escape.mp3").symlink_to(tmp_path / "outside.mp3")
    (music / "a" / "bad\nname.mp3").write_bytes(b"x")

    found = matching_files(music, PlaylistRule(include=("a", "missing")))

    assert [f.relative_to(music).as_posix() for f in found] == ["a/1.mp3", "a/sub/2.FLAC"]


def test_exclude_extensions_and_limit(music: Path) -> None:
    for seconds, name in enumerate(("a/1.mp3", "a/sub/2.FLAC", "b/6.mp3")):
        os.utime(music / name, (seconds, seconds))

    excluded = matching_files(music, PlaylistRule(include=("a", "b"), exclude=("*/SUB/*",)))
    limited = matching_files(music, PlaylistRule(include=("a", "b"), limit=2))
    typed = matching_files(music, PlaylistRule(include=("a",), extensions=("flac",)))

    assert [f.name for f in excluded] == ["1.mp3", "6.mp3"]
    assert [f.name for f in limited] == ["2.FLAC", "6.mp3"]
    assert [f.name for f in typed] == ["2.FLAC"]


def test_names_that_are_not_utf8_are_skipped(music: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("os.walk", lambda top: [(str(top), [], ["\udcff.mp3"])])
    monkeypatch.setattr(Path, "is_file", lambda _: True)

    assert matching_files(music, PlaylistRule(include=("a",))) == []


def test_playlists_are_rewritten_only_when_the_set_changes(music: Path, tmp_path: Path) -> None:
    playlists = tmp_path / "playlists"
    rules = rules_file(tmp_path, {"one": {"include": ["a"]}})
    playlists.mkdir()
    (playlists / "two.m3u8").write_text("/kept.mp3\n")

    def build() -> str:
        return build_playlists(rules, SLUGS, music, playlists)["one"]

    assert build() == "written"
    target = playlists / "one.m3u8"
    lines = target.read_text().splitlines()
    assert lines == [f"{music}/a/1.mp3", f"{music}/a/sub/2.FLAC"]
    assert target.stat().st_mode & 0o777 == 0o644

    target.write_text("".join(f"{line}\n" for line in reversed(lines)))
    assert build() == "unchanged"

    (music / "a" / "7.mp3").write_bytes(b"x")
    assert build() == "written"
    assert (playlists / "two.m3u8").read_text() == "/kept.mp3\n"


def test_an_empty_result_keeps_the_playlist(music: Path, tmp_path: Path) -> None:
    rules = rules_file(tmp_path, {"one": {"include": ["gone"]}})
    (tmp_path / "one.m3u8").write_text("/music/a.mp3\n")

    assert build_playlists(rules, SLUGS, music, tmp_path) == {"one": "empty"}
    assert (tmp_path / "one.m3u8").read_text() == "/music/a.mp3\n"


@pytest.mark.parametrize(
    "document",
    [
        [],
        {"three": {"include": ["a"]}},
        {"one": []},
        {"one": {"include": ["a"], "other": 1}},
        {"one": {}},
        {"one": {"include": "a"}},
        {"one": {"include": ["/a"]}},
        {"one": {"include": ["a/../.."]}},
        {"one": {"include": ["a"], "limit": 0}},
    ],
)
def test_broken_rules_are_refused(tmp_path: Path, document: object) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 - many messages, one kind of refusal
        load_rules(rules_file(tmp_path, document), SLUGS)


def test_the_example_rules_are_valid() -> None:
    example = Path(__file__).parents[2] / "playlist-rules.example.json"

    assert set(load_rules(example, ("traumprinz", "yurets"))) == {"traumprinz", "yurets"}
