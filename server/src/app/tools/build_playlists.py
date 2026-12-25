import json
from collections.abc import Sequence

from app.config import load_settings
from app.core.logging import configure_logging
from app.infra.channels import current_channels
from app.infra.playlists import build_playlists


def main(argv: Sequence[str] | None = None) -> None:
    """Rebuild the playlists once, as the nightly job does."""
    if argv:
        raise SystemExit("usage: python -m app.tools.build_playlists")
    settings = load_settings()
    configure_logging(settings.log_level, settings.resolved_log_format)
    rules = settings.playlist_rules_file
    if rules is None:
        raise SystemExit("Set UYERADIO_PLAYLIST_RULES_FILE")
    try:
        channels = current_channels(settings.playlists_dir, settings.channels_file)
        outcomes = build_playlists(
            rules,
            [channel.slug for channel in channels],
            settings.music_dir,
            settings.playlists_dir,
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Playlists not built: {exc}") from exc

    failed = [slug for slug, outcome in outcomes.items() if outcome == "failed"]
    if failed:
        raise SystemExit(f"Playlists not built: {', '.join(failed)}")


if __name__ == "__main__":
    import sys

    main(sys.argv[1:])
