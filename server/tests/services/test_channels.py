import json
from pathlib import Path
from typing import Final

import pytest

from app.infra.channels import load_channels
from app.services.channels import parse_channels

SHIPPED: Final[Path] = Path(__file__).parents[3] / "channels" / "channels.json"
VALID: Final[dict[str, object]] = {
    "id": 1,
    "slug": "one",
    "color": "blue",
    "crossfade": False,
    "tags": ["a"],
}


def test_the_shipped_list_is_valid() -> None:
    channels = load_channels(SHIPPED, required=True)

    assert [(c.id, c.slug, c.color, c.crossfade) for c in channels] == [
        (1, "traumprinz", "blue", True),
        (2, "yurets", "red", False),
    ]


@pytest.mark.parametrize(
    "document",
    [
        [],
        {"channels": {}},
        {"channels": ["one"]},
        {"channels": [VALID | {"id": 0}]},
        {"channels": [VALID | {"id": True}]},
        {"channels": [VALID | {"slug": "One Two"}]},
        {"channels": [VALID | {"color": "green"}]},
        {"channels": [VALID | {"tags": "a"}]},
        {"channels": [VALID | {"crossfade": "no"}]},
        {"channels": [VALID, VALID]},
    ],
)
def test_broken_lists_are_refused(document: object) -> None:
    with pytest.raises(ValueError, match="hannel"):
        parse_channels(document)


def test_a_missing_list_is_fatal_only_when_required(tmp_path: Path) -> None:
    assert load_channels(tmp_path / "none.json", required=False) == ()
    with pytest.raises(FileNotFoundError):
        load_channels(tmp_path / "none.json", required=True)


def test_a_list_is_read_from_a_file(tmp_path: Path) -> None:
    file = tmp_path / "channels.json"
    file.write_text(json.dumps({"channels": [VALID]}))

    assert load_channels(file, required=True)[0].tags == ("a",)
