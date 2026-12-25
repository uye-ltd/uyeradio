import json
from datetime import UTC, datetime
from pathlib import Path

from app.infra.channels import current_channels
from app.infra.playout import PlaylistsDirectory
from app.services.channels import Channel
from app.services.schedule import TrackFile, to_playout
from tests.fakes import airing

ONE = Channel(1, "one", "blue", crossfade=True, tags=("тег",))


async def test_the_written_channel_list_can_be_read_again(tmp_path: Path) -> None:
    default = tmp_path / "default.json"
    default.write_text('{"channels": []}')
    playlists = tmp_path / "playlists"
    assert current_channels(playlists, default) == ()

    await PlaylistsDirectory(playlists).write_channels([ONE])

    assert current_channels(playlists, default) == (ONE,)
    # Liquidsoap needs these two and ignores the others.
    [written] = json.loads((playlists / "channels.json").read_text())["channels"]
    assert (written["slug"], written["crossfade"]) == ("one", True)


async def test_an_equal_list_keeps_the_file_and_an_empty_one_is_not_written(tmp_path: Path) -> None:
    files = PlaylistsDirectory(tmp_path)
    await files.write_channels([ONE])
    before = (tmp_path / "channels.json").stat()

    await files.write_channels([ONE])
    await files.write_channels([])

    after = (tmp_path / "channels.json").stat()
    assert (after.st_ino, after.st_mtime_ns) == (before.st_ino, before.st_mtime_ns)


async def test_the_schedule_has_the_format_of_the_streaming_contract(tmp_path: Path) -> None:
    files = PlaylistsDirectory(tmp_path)
    target = tmp_path / "one.schedule.json"
    await files.write_schedule("one", [])
    assert not target.exists()

    noon = airing(datetime(2026, 1, 1, tzinfo=UTC), 2, "spotify:abc", hard=True)
    located = {"spotify:abc": TrackFile("/music/a/b.flac", 372.0)}
    await files.write_schedule("one", to_playout([noon], located))

    assert json.loads(target.read_text()) == {
        "airings": [
            {
                "id": str(noon.id),
                "start": 1767225600.0,
                "end": 1767232800.0,
                "hard": True,
                "tracks": [
                    {
                        "key": "spotify:abc",
                        "path": "/music/a/b.flac",
                        "duration": 372.0,
                        "play": None,
                        "title": "Title spotify:abc",
                        "artist": "Artist",
                    }
                ],
            }
        ]
    }

    await files.write_schedule("one", [])
    assert json.loads(target.read_text()) == {"airings": []}
