import json
from pathlib import Path

import pytest

from app.openapi import main, render_openapi


def test_main_writes_a_stable_document(tmp_path: Path) -> None:
    output = tmp_path / "nested" / "openapi.json"

    main([str(output)])

    text = output.read_text(encoding="utf-8")
    document = json.loads(text)
    assert text == render_openapi()
    assert text.endswith("}\n")
    assert list(document) == sorted(document)
    assert "Problem" in document["components"]["schemas"]


def test_operation_ids_are_unique_and_prefixed_by_tag() -> None:
    document = json.loads(render_openapi())
    operations = [operation for path in document["paths"].values() for operation in path.values()]
    ids = [operation["operationId"] for operation in operations]

    assert len(ids) == len(set(ids))
    assert all(op["operationId"].startswith(f"{op['tags'][0]}-") for op in operations)
    assert "health-live" in ids


def test_main_requires_one_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.argv", ["app.openapi"])

    with pytest.raises(SystemExit, match="usage"):
        main()
