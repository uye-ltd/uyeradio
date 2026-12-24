import errno
import json
import os
import stat
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import Final, Literal, Never, final

import structlog

from app.infra.covers import MusicDirectory
from app.infra.images import write_atomically

DEFAULT_EXTENSIONS: Final[tuple[str, ...]] = ("flac", "m4a", "mp3", "ogg", "opus")
RULE_KEYS: Final[frozenset[str]] = frozenset({"include", "exclude", "extensions", "limit"})

logger = structlog.get_logger()

type Outcome = Literal["written", "unchanged", "empty", "failed"]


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
    if limit is not None and (not isinstance(limit, int) or isinstance(limit, bool) or limit < 1):
        raise ValueError("`limit` must be a positive integer")
    extensions = strings(rule, "extensions", DEFAULT_EXTENSIONS)
    return PlaylistRule(
        include=include,
        exclude=strings(rule, "exclude", ()),
        extensions=tuple(extension.lower().lstrip(".") for extension in extensions),
        limit=limit,
    )


def load_rules(path: Path) -> Mapping[str, object]:
    """Read the rules file: one rule for each channel slug, not checked yet."""
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, Mapping):
        raise ValueError("The rules file must be an object keyed by channel slug")
    return document


def is_writable_name(path: str) -> bool:
    """Report whether a path fits on one line of a UTF-8 playlist."""
    if "\n" in path or "\r" in path:
        return False
    try:
        path.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def matches(path: str, patterns: Sequence[str]) -> bool:
    """Report whether a path matches one of the lower-case shell patterns."""
    return any(fnmatchcase(path.lower(), pattern) for pattern in patterns)


def is_track(file: Path) -> bool:
    """Report whether a path is a regular file; a broken link is not, other errors are raised."""
    try:
        return stat.S_ISREG(file.stat().st_mode)
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ELOOP):
            return False
        raise


def refuse(error: OSError) -> Never:
    """Stop `os.walk`, which skips unreadable folders by default."""
    raise error


def matching_files(music: Path, rule: PlaylistRule) -> list[Path]:
    """Find the tracks of a rule; hidden files and links leading outside are left out.

    A folder that is missing or unreadable is an error, so that a lost disk never looks like
    deleted music.
    """
    library = MusicDirectory(music)
    excluded = [pattern.lower() for pattern in rule.exclude]

    # A pattern that ends with `*` and matches a folder matches everything below it.
    closed = [pattern for pattern in excluded if pattern.endswith("*")]

    found: set[Path] = set()
    for folder in rule.include:
        for directory, subdirectories, names in os.walk(music / folder, onerror=refuse):
            parent = Path(directory).relative_to(music)
            subdirectories[:] = [
                name
                for name in subdirectories
                if not name.startswith(".")
                and not matches(f"{(parent / name).as_posix()}/", closed)
            ]
            for name in names:
                file = Path(directory) / name
                if (
                    name.startswith(".")
                    or file.suffix.lower().lstrip(".") not in rule.extensions
                    or matches((parent / name).as_posix(), excluded)
                    or library.resolve(str(file.absolute())) is None
                    or not is_track(file)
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
    """Rewrite the playlist of every channel that has a rule; a failure keeps the old one."""
    outcomes: dict[str, Outcome] = {}
    for slug, document in load_rules(rules_file).items():
        try:
            if slug not in slugs:
                raise ValueError("The channel list has no such channel")
            tracks = matching_files(music.absolute(), parse_rule(document))
            outcomes[slug] = write_playlist(playlists / f"{slug}.m3u8", tracks)
        except (OSError, ValueError) as exc:
            outcomes[slug] = "failed"
            logger.error("playlist_failed", channel=slug, reason=str(exc))
            continue
        log = logger.warning if outcomes[slug] == "empty" else logger.info
        log("playlist_built", channel=slug, result=outcomes[slug], tracks=len(tracks))
    return outcomes
