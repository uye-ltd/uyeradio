from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from app.config import Settings
from tests.api.helpers import radio_settings, report, run


@pytest.mark.parametrize(
    ("mounts", "expected"),
    [
        (
            {"traumprinz": 4},
            [
                "app_icecast_up 1.0",
                'app_channel_up{channel="traumprinz"} 1.0',
                'app_channel_up{channel="yurets"} 0.0',
                'app_channel_listeners{channel="traumprinz"} 4.0',
            ],
        ),
        (None, ["app_icecast_up 0.0", 'app_channel_up{channel="traumprinz"} 0.0']),
    ],
)
def test_channel_metrics_and_probes_during_an_outage(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mounts: Mapping[str, int] | None,
    expected: list[str],
) -> None:
    class Status:
        async def mounts(self) -> Mapping[str, int] | None:
            return mounts

    @asynccontextmanager
    async def fake_icecast(_: str) -> AsyncIterator[Status]:
        yield Status()

    monkeypatch.setattr("app.container.open_icecast", fake_icecast)
    config = radio_settings(settings, tmp_path, icecast_status_url="http://icecast/status")

    with run(config) as client:
        report(client, tmp_path)
        metrics = client.get("/metrics").text

        assert client.get("/live").status_code == 200
        assert client.get("/ready").status_code == 200

    for line in [*expected, "app_sse_connections 0.0"]:
        assert line in metrics
    assert 'app_channel_track_age_seconds{channel="traumprinz"}' in metrics
