import json
import os
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import Final, Literal, final

import structlog

from app.infra.covers import MusicDirectory
from app.infra.images import write_atomically

DEFAULT_EXTENSIONS: Final[tuple[str, ...]] = ("flac", "m4a", "mp3", "ogg", "opus")
RULE_KEYS: Final[frozenset[str]] = frozenset({"include", "exclude", "extensions", "limit"})

logger = structlog.get_logger()

type Outcome = Literal["written", "unchanged", "empty"]


@final
@dataclass(frozen=True, slots=True)
class PlaylistRule:
    """Which tracks of the music directory belong to a channel."""

    include: tuple[str, ...]
    exclude: tuple[str, ...] = ()
    extensions: tuple[str, ...] = DEFAULT_EXTENSIONS
    limit: int | None = None


def strings(rule: Mapping[str, object], key: str, default: Sequence[str]) -> tuple[str, ...]:
    """Read an optional list of strings of a rule."""
    value = rule.get(key, list(default))
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"`{key}` must be a list of strings")
    return tuple(value)


def parse_rule(rule: object) -> PlaylistRule:
    """Read the rule of one channel."""
    if not isinstance(rule, Mapping) or not set(rule) <= RULE_KEYS:
        raise ValueError(f"A rule is an object with the keys {', '.join(sorted(RULE_KEYS))}")
    include = strings(rule, "include", ())
    for folder in include:
        if PurePosixPath(folder).is_absolute() or ".." in PurePosixPath(folder).parts:
            raise ValueError(f"Include folders are relative to the music directory: {folder}")
    if not include:
        raise ValueError("A rule must include at least one folder")
    limit = rule.get("limit")
    if limit is not None and (not isinstance(limit, int) or limit < 1):
        raise ValueError("`limit` must be a positive integer")
    extensions = strings(rule, "extensions", DEFAULT_EXTENSIONS)
    return PlaylistRule(
        include=include,
        exclude=strings(rule, "exclude", ()),
        extensions=tuple(extension.lower().lstrip(".") for extension in extensions),
        limit=limit,
    )


def load_rules(path: Path, slugs: Collection[str]) -> Mapping[str, PlaylistRule]:
    """Read the rules file; every rule must name a known channel."""
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, Mapping):
        raise ValueError("The rules file must be an object keyed by channel slug")
    unknown = set(document) - set(slugs)
    if unknown:
        raise ValueError(f"Rules for unknown channels: {', '.join(sorted(unknown))}")
    return {slug: parse_rule(rule) for slug, rule in document.items()}


def is_writable_name(path: str) -> bool:
    """Report whether a path fits on one line of a UTF-8 playlist."""
    if "\n" in path or "\r" in path:
        return False
    try:
        path.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def matching_files(music: Path, rule: PlaylistRule) -> list[Path]:
    """Find the tracks of a rule; hidden files and links leading outside are left out."""
    library = MusicDirectory(music)
    excluded = [pattern.lower() for pattern in rule.exclude]
    found: set[Path] = set()
    for folder in rule.include:
        top = music / folder
        if not top.is_dir():
            logger.warning("playlist_folder_missing", folder=folder)
        for directory, subdirectories, names in os.walk(top):
            subdirectories[:] = [name for name in subdirectories if not name.startswith(".")]
            for name in names:
                file = Path(directory) / name
                relative = file.relative_to(music).as_posix().lower()
                if (
                    name.startswith(".")
                    or file.suffix.lower().lstrip(".") not in rule.extensions
                    or any(fnmatchcase(relative, pattern) for pattern in excluded)
                    or not file.is_file()
                    or library.resolve(str(file.absolute())) is None
                ):
                    continue
                if is_writable_name(str(file)):
                    found.add(file)
                else:
                    logger.warning("playlist_name_skipped", path=repr(str(file)))

    ordered = sorted(found)
    if rule.limit is not None and len(ordered) > rule.limit:
        # The newest additions win.
        ordered = sorted(
            sorted(ordered, key=lambda f: f.stat().st_mtime, reverse=True)[: rule.limit]
        )
    return ordered


def write_playlist(playlist: Path, tracks: Sequence[Path]) -> Outcome:
    """Replace a playlist when its set of tracks changes; never with an empty one."""
    if not tracks:
        return "empty"
    lines = [str(track.absolute()) for track in tracks]
    try:
        current = playlist.read_text(encoding="utf-8").split("\n")
    except FileNotFoundError, UnicodeDecodeError:
        current = []
    if {line for line in current if line} == set(lines):
        return "unchanged"
    write_atomically(playlist, "".join(f"{line}\n" for line in lines).encode("utf-8"))
    return "written"


def build_playlists(
    rules_file: Path,
    slugs: Collection[str],
    music: Path,
    playlists: Path,
) -> Mapping[str, Outcome]:
    """Rewrite the playlist of every channel that has a rule."""
    outcomes: dict[str, Outcome] = {}
    for slug, rule in load_rules(rules_file, slugs).items():
        tracks = matching_files(music.absolute(), rule)
        outcomes[slug] = write_playlist(playlists / f"{slug}.m3u8", tracks)
        log = logger.warning if outcomes[slug] == "empty" else logger.info
        log("playlist_built", channel=slug, result=outcomes[slug], tracks=len(tracks))
    return outcomes
