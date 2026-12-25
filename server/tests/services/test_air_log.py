from datetime import UTC, datetime
from uuid import UUID

import pytest

from app.services import air_log
from app.services.air_log import PublishError, publish_plays
from app.services.radio import Play
from tests.fakes import FakeStore, play

NOW = datetime(2027, 1, 1, tzinfo=UTC)


class FakePublisher:
    def __init__(self, broken_at: int | None = None) -> None:
        self.sent: list[UUID] = []
        self.broken_at = broken_at

    async def publish(self, play: Play) -> None:
        if len(self.sent) == self.broken_at:
            raise PublishError("no broker")
        self.sent.append(play.id)


@pytest.fixture
def store() -> FakeStore:
    return FakeStore(plays=[play(minute=minute, path=f"/{minute}") for minute in (3, 1, 2, 0, 4)])


async def test_plays_are_published_once_and_in_order(
    store: FakeStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(air_log, "BATCH", 2)
    publisher = FakePublisher()

    assert await publish_plays(store.unit_of_work, publisher, lambda: NOW) == 5
    assert await publish_plays(store.unit_of_work, publisher, lambda: NOW) == 0

    ordered = sorted(store.plays, key=lambda p: p.started_at)
    assert publisher.sent == [p.id for p in ordered]
    assert set(store.published.values()) == {NOW}


async def test_a_failure_keeps_the_rest_pending(store: FakeStore) -> None:
    publisher = FakePublisher(broken_at=2)

    with pytest.raises(PublishError):
        await publish_plays(store.unit_of_work, publisher, lambda: NOW)
    assert store.published.keys() == set(publisher.sent)
    assert len(publisher.sent) == 2

    publisher.broken_at = None
    assert await publish_plays(store.unit_of_work, publisher, lambda: NOW) == 3
    assert len(set(publisher.sent)) == 5
