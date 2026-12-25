import json
from pathlib import Path

from app.infra.channels import current_channels
from app.infra.playout import PlaylistsDirectory
from app.services.channels import Channel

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
