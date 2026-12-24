import json
import sys
from collections.abc import Sequence
from pathlib import Path

from app.config import Settings
from app.main import create_app


def render_openapi() -> str:
    """Render the OpenAPI document the client is generated from, with stable formatting."""
    settings = Settings(name="uyeradio", environment="test", docs_enabled=True)
    application = create_app(settings)
    return json.dumps(application.openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: Sequence[str] | None = None) -> None:
    """Write the OpenAPI document to the path given as the only argument."""
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        raise SystemExit("usage: python -m app.openapi <output.json>")
    output = Path(args[0])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_openapi(), encoding="utf-8")


if __name__ == "__main__":
    main()
