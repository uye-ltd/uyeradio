import asyncio
import contextlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from prometheus_client import REGISTRY

from app.config import ScheduleSettings, Settings
from app.container import jobs, open_container, refresh_metrics
from app.services.channels import Channel
from app.services.schedule import Day
from tests.api.helpers import radio_settings
from tests.fakes import airing


async def test_the_daily_jobs_build_playlists_and_clean_up(
    settings: Settings, tmp_path: Path
) -> None:
    rules = tmp_path / "rules.json"
    rules.write_text(json.dumps({"yurets": {"include": ["."]}}))
    config = radio_settings(settings, tmp_path, playlist_rules_file=rules)
    orphan = tmp_path / "data" / "covers" / "orphan.webp"

    async with open_container(config) as container:
        scheduled = jobs(config, container.radio, container.broadcast)
        for job in scheduled:
            await job.run()

    assert [job.name for job in scheduled] == ["cleanup", "schedule_cleanup", "playlists"]
    assert (tmp_path / "playlists" / "yurets.m3u8").read_text().endswith("/music/a.mp3\n")
    assert not orphan.exists()


@pytest.mark.parametrize(
    ("rules", "built"),
    [
        ({"yurets": {"include": ["."]}, "traumprinz": {"include": ["gone"]}}, (0, 1)),
        ([], (0, 0)),
    ],
)
async def test_failed_playlists_are_a_metric(
    settings: Settings, tmp_path: Path, rules: object, built: tuple[int, int]
) -> None:
    file = tmp_path / "rules.json"
    file.write_text(json.dumps(rules))
    config = radio_settings(settings, tmp_path, playlist_rules_file=file)

    async with open_container(config) as container:
        with contextlib.suppress(ValueError):
            await jobs(config, container.radio, container.broadcast)[-1].run()

    values = [
        REGISTRY.get_sample_value("app_channel_playlist_built", {"channel": slug})
        for slug in ("traumprinz", "yurets")
    ]
    assert tuple(values) == built


async def test_the_scheduler_runs_with_the_application(settings: Settings, tmp_path: Path) -> None:
    config = radio_settings(settings, tmp_path, schedule=ScheduleSettings())

    async with open_container(config) as container:
        names = [task.get_name() for task in asyncio.all_tasks()]

        assert container.radio.channels

    assert {"scheduler", "silence", "playout"} <= set(names)
    assert "silence" not in [task.get_name() for task in asyncio.all_tasks()]


async def test_production_needs_the_channel_list(settings: Settings, tmp_path: Path) -> None:
    config = settings.model_copy(
        update={"environment": "production", "channels_file": tmp_path / "none.json"}
    )

    with pytest.raises(FileNotFoundError):
        async with open_container(config):
            pass


async def test_the_stored_channel_list_wins_over_the_default(
    settings: Settings, tmp_path: Path
) -> None:
    config = radio_settings(settings, tmp_path)
    generated = tmp_path / "playlists" / "channels.json"
    channel = Channel(3, "three", "red", crossfade=True, tags=("x",))

    async with open_container(config) as container:
        assert [c["slug"] for c in json.loads(generated.read_text())["channels"]] == [
            "traumprinz",
            "yurets",
        ]
        await container.broadcast.apply_channels(1, [channel])
    generated.unlink()

    async with open_container(config) as container:
        assert container.radio.channels == (channel,)
    assert [c["slug"] for c in json.loads(generated.read_text())["channels"]] == ["three"]


async def test_the_server_starts_when_the_files_cannot_be_written(
    settings: Settings, tmp_path: Path
) -> None:
    config = radio_settings(settings, tmp_path)
    (tmp_path / "playlists").write_text("a file, not a directory")

    async with open_container(config) as container:
        assert len(container.radio.channels) == 2


async def test_the_schedule_is_written_at_start_and_measured(
    settings: Settings, tmp_path: Path
) -> None:
    config = radio_settings(settings, tmp_path, demo_audio_dir=tmp_path / "music")
    start = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    target = tmp_path / "playlists" / "yurets.schedule.json"
    item = airing(start, 2, "spotify:a", duration_ms=1)

    async with open_container(config) as container:
        assert not target.exists()
        await container.broadcast.apply_day(Day(2, start.date(), 1, (item,)))
    target.unlink()

    async with open_container(config) as container:
        await refresh_metrics(container)

    [written] = json.loads(target.read_text())["airings"]
    assert written["tracks"][0]["path"] == str(tmp_path / "music" / "a.mp3")
    assert written["tracks"][0]["play"] == 0.001
    ends = [
        REGISTRY.get_sample_value("app_channel_schedule_end_timestamp_seconds", {"channel": slug})
        for slug in ("traumprinz", "yurets")
    ]
    assert ends == [0, item.ends_at.timestamp()]


async def test_the_playout_is_refreshed_now_and_then(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.container.PLAYOUT_REFRESH_SECONDS", 0.01)
    generated = tmp_path / "playlists" / "channels.json"

    async with open_container(radio_settings(settings, tmp_path)):
        generated.unlink()
        async with asyncio.timeout(10):
            while not generated.exists():  # noqa: ASYNC110  # outside state sets no event
                await asyncio.sleep(0.01)
