import json
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import jsonschema
import pytest

from app.infra.wire import InvalidMessageError, encode_aired, parse_snapshot
from app.services.channels import ChannelSnapshot
from app.services.radio import TrackTags
from app.services.schedule import Day
from tests.fakes import play

CONTRACTS = Path(__file__).parents[3] / "docs/contracts"
DAY: dict[str, Any] = json.loads((CONTRACTS / "examples/day.v1.json").read_text())
CHANNELS: dict[str, Any] = json.loads((CONTRACTS / "examples/channels.v1.json").read_text())
AIRING = "airings.0"
TRACK = "airings.0.tracks.0"
MISSING = object()


def follows_schema(name: str, body: object) -> bool:
    schema = json.loads((CONTRACTS / f"{name}.v1.schema.json").read_text())
    validator = jsonschema.Draft202012Validator(
        schema,
        format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER,
    )
    return validator.is_valid(body)


def changed(document: dict[str, Any], path: str, value: object) -> dict[str, Any]:
    """Copy a document with the value at a dotted path replaced or, for MISSING, removed."""
    result = deepcopy(document)
    target: Any = result
    *parents, last = [int(part) if part.isdigit() else part for part in path.split(".")]
    for part in parents:
        target = target[part]
    if value is MISSING:
        del target[last]
    else:
        target[last] = value
    return result


def accepted(body: object) -> bool:
    try:
        parse_snapshot(json.dumps(body).encode())
    except InvalidMessageError:
        return False
    return True


def test_the_example_day_is_read() -> None:
    day = parse_snapshot(json.dumps(DAY).encode())

    assert isinstance(day, Day)
    assert (day.channel_id, day.date, day.version) == (1, date(2027, 1, 1), 2)
    first, second = day.airings
    assert first.id == UUID("0d6c5a1e-3b0f-4a57-9d6a-6f0f4a1b2c01")
    assert (first.hard, second.hard) == (False, True)
    assert first.ends_at == second.starts_at == datetime(2027, 1, 1, 12, tzinfo=UTC)
    assert [track.artist for track in first.tracks] == ["Artist One", "Artist One, Artist Two"]
    assert first.tracks[1].key == "bandcamp:track:1001"
    assert first.tracks[1].duration_ms == 21_700_000


def test_the_example_channels_are_read() -> None:
    snapshot = parse_snapshot(json.dumps(CHANNELS).encode())

    assert isinstance(snapshot, ChannelSnapshot)
    assert snapshot.version == 1
    assert [(c.id, c.slug, c.crossfade) for c in snapshot.channels] == [
        (1, "traumprinz", True),
        (2, "yurets", False),
    ]


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (f"{TRACK}.artists", []),
        (f"{AIRING}.starts_at", "2027-01-01T01:00:00.5Z"),
        (f"{AIRING}.ends_at", "2027-01-01T11:00:00Z"),
        (f"{AIRING}.episode.title", ""),
        (f"{TRACK}.key", "spotify:" + "k" * 247),
    ],
)
def test_the_day_model_accepts_what_the_schema_accepts(path: str, value: object) -> None:
    body = changed(DAY, path, value)

    assert follows_schema("day", body)
    assert accepted(body)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        *((name, MISSING) for name in DAY),
        *((f"{AIRING}.{name}", MISSING) for name in DAY["airings"][0]),
        *((f"{TRACK}.{name}", MISSING) for name in DAY["airings"][0]["tracks"][0]),
        ("schema", 2),
        ("extra", 1),
        ("channel_id", 0),
        ("channel_id", "1"),
        ("slug", "A B"),
        ("version", 0),
        ("airings", []),
        (f"{AIRING}.start_mode", "loud"),
        (f"{AIRING}.extra", 1),
        (f"{AIRING}.tracks", []),
        (f"{AIRING}.episode.number", 0),
        (f"{AIRING}.programme.slug", "s" * 65),
        (f"{TRACK}.key", "file:a"),
        (f"{TRACK}.key", "spotify:" + "k" * 248),
        (f"{TRACK}.title", ""),
        (f"{TRACK}.artists", [""]),
        (f"{TRACK}.duration_ms", 0),
        (f"{TRACK}.duration_ms", 1.5),
    ],
)
def test_the_day_model_refuses_what_the_schema_refuses(path: str, value: object) -> None:
    body = changed(DAY, path, value)

    assert not follows_schema("day", body)
    assert not accepted(body)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("date", "2027-01-02"),
        ("date", "2027-02-30"),
        ("version", 2**63),
        ("channel_id", 2**31),
        (f"{AIRING}.id", "1"),
        (f"{AIRING}.id", DAY["airings"][1]["id"]),
        (f"{AIRING}.starts_at", "2027-01-01T00:00:00+00:00"),
        (f"{AIRING}.starts_at", "2026-12-31T23:00:00Z"),
        (f"{AIRING}.starts_at", "2027-01-01T12:00:00Z"),
        (f"{AIRING}.starts_at", "2027-01-01T25:00:00Z"),
        (f"{AIRING}.ends_at", "2027-01-01T12:00:01Z"),
        ("airings.1.ends_at", "2027-01-02T00:00:01Z"),
        (f"{TRACK}.title", "a\x00b"),
        (f"{TRACK}.key", "spotify:\x00"),
        (f"{TRACK}.title", "\ud800"),
        (f"{TRACK}.duration_ms", 2**31),
    ],
)
def test_a_day_that_cannot_be_played_or_stored_is_refused(path: str, value: object) -> None:
    assert not accepted(changed(DAY, path, value))


@pytest.mark.parametrize(
    ("path", "value"),
    [
        *((name, MISSING) for name in ("schema", "version")),
        *((f"channels.0.{name}", MISSING) for name in CHANNELS["channels"][0]),
        ("channels", []),
        ("channels.0.color", "green"),
        ("channels.0.crossfade", 1),
        ("channels.0.tags", [""]),
        ("channels.0.extra", 1),
    ],
)
def test_the_channels_model_refuses_what_the_schema_refuses(path: str, value: object) -> None:
    body = changed(CHANNELS, path, value)

    assert not follows_schema("channels", body)
    assert not accepted(body)


@pytest.mark.parametrize(
    ("path", "value"), [("channels.1.id", 1), ("channels.1.slug", "traumprinz")]
)
def test_channels_are_unique(path: str, value: object) -> None:
    assert not accepted(changed(CHANNELS, path, value))


@pytest.mark.parametrize(
    "body", [b"", b"\xff", b"null", b"1", b"[]", b'"channels"', b"[" * 100_000]
)
def test_anything_else_is_refused_without_quoting_it(body: bytes) -> None:
    with pytest.raises(InvalidMessageError):
        parse_snapshot(body)

    with pytest.raises(InvalidMessageError) as raised:
        parse_snapshot(json.dumps({"password": "hunter2"}).encode())
    assert "hunter2" not in str(raised.value)
    assert raised.value.kind == "day"


@pytest.mark.parametrize("scheduled", [True, False])
def test_a_play_becomes_an_aired_message(scheduled: bool) -> None:
    airing_id = UUID("0d6c5a1e-3b0f-4a57-9d6a-6f0f4a1b2c01") if scheduled else None
    item = replace(
        play(channel_id=2),
        started_at=datetime(2027, 1, 1, 0, 0, 0, 250_000, tzinfo=UTC),
        tags=TrackTags(title="Тест", artist="", album="not sent"),
        airing_id=airing_id,
        track_key="spotify:a" if scheduled else None,
    )

    body = json.loads(encode_aired(item))

    assert follows_schema("aired", body)
    assert body == {
        "schema": 1,
        "id": str(item.id),
        "channel_id": 2,
        "started_at": "2027-01-01T00:00:00.250000Z",
        "airing_id": str(airing_id) if airing_id else None,
        "track_key": "spotify:a" if scheduled else None,
        "title": "Тест",
        "artist": "",
    }


def test_the_examples_follow_their_schemas() -> None:
    aired = json.loads((CONTRACTS / "examples/aired.v1.json").read_text())

    assert follows_schema("day", DAY)
    assert follows_schema("channels", CHANNELS)
    assert follows_schema("aired", aired)
