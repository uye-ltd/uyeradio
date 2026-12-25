from datetime import UTC, datetime

import pytest

from app.services.schedule import TrackFile, to_playout
from tests.fakes import airing

NOON = datetime(2027, 1, 1, 12, tzinfo=UTC)


@pytest.mark.parametrize(
    ("duration_ms", "stand_in", "play"),
    [(60_500, True, 60.5), (90_000, True, None), (100_000, True, None), (60_500, False, None)],
)
def test_only_a_longer_stand_in_is_cut(
    duration_ms: int, stand_in: bool, play: float | None
) -> None:
    file = TrackFile("/music/a.mp3", 90.0, stand_in=stand_in)

    [playout] = to_playout([airing(NOON, 1, "k", duration_ms=duration_ms)], {"k": file})

    assert playout.tracks[0].duration == 90
    assert playout.tracks[0].play == play
