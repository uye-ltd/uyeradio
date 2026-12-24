import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import structlog

from app.config import load_settings
from app.core.logging import configure_logging
from app.infra.avatars import AvatarLibrary
from app.infra.images import UnusablePictureError

EXTENSIONS: Final[frozenset[str]] = frozenset({".jpg", ".jpeg", ".png"})


def main(argv: Sequence[str] | None = None) -> None:
    """Import `<number>.jpg|png` pictures of a directory into the avatar library."""
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or not Path(args[0]).is_dir():
        raise SystemExit("usage: python -m app.tools.import_avatars <directory>")
    settings = load_settings()
    configure_logging(settings.log_level, settings.resolved_log_format)
    library = AvatarLibrary(settings.data_dir / "avatars" / "library")
    logger = structlog.get_logger()

    imported = unchanged = failed = 0
    for file in sorted(Path(args[0]).iterdir()):
        name = file.stem
        numbered = name.isascii() and name.isdigit() and int(name) > 0
        if not (numbered and file.suffix.lower() in EXTENSIONS and file.is_file()):
            continue
        try:
            added = library.add(int(name), file.read_bytes())
        except (OSError, UnusablePictureError) as exc:
            logger.warning("avatar_not_imported", file=file.name, reason=str(exc))
            failed += 1
            continue
        imported += added
        unchanged += not added

    logger.info("avatars_imported", imported=imported, unchanged=unchanged, failed=failed)
    if failed:
        raise SystemExit(f"{failed} pictures were not imported")


if __name__ == "__main__":
    main()
