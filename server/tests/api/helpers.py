import json
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Final

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import ScheduleSettings, Settings
from app.main import create_app
from tests.media import picture, write_mp3

SECRET: Final[str] = "stream-secret"
CHANNELS: Final[Mapping[str, object]] = {
    "channels": [
        {"id": 1, "slug": "traumprinz", "color": "blue", "crossfade": True, "tags": ["a"]},
        {"id": 2, "slug": "yurets", "color": "red", "crossfade": False, "tags": ["b"]},
    ]
}


def radio_settings(base: Settings, root: Path, **changes: object) -> Settings:
    """Settings with a music directory, a channel list and data under `root`."""
    (root / "music").mkdir(exist_ok=True)
    write_mp3(root / "music" / "a.mp3", (3, picture()))
    channels = root / "channels.json"
    channels.write_text(json.dumps(CHANNELS))
    return base.model_copy(
        update={
            "stream_secret": SecretStr(SECRET),
            "music_dir": root / "music",
            "playlists_dir": root / "playlists",
            "data_dir": root / "data",
            "channels_file": channels,
            "schedule": ScheduleSettings(enabled=False),
            **changes,
        }
    )


@contextmanager
def run(settings: Settings) -> Iterator[TestClient]:
    """Run an application for HTTP tests."""
    with TestClient(create_app(settings), base_url="http://localhost") as client:
        yield client


def report(client: TestClient, root: Path, **changes: Any) -> int:  # noqa: ANN401 - any JSON
    """Send a track report like liquidsoap does and return the status."""
    body = {
        "channel": "traumprinz",
        "path": str(root / "music" / "a.mp3"),
        "started_at": 1767225600.0,
        "title": 'Say "hi"',
        "artist": "Исполнитель",
        **changes,
    }
    headers = {"Authorization": f"Bearer {SECRET}"}
    return client.post("/internal/tracks", json=body, headers=headers).status_code
