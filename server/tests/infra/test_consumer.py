from pathlib import Path

from prometheus_client import REGISTRY

from app.infra.consumer import Intake
from app.infra.wire import Snapshot
from app.services.schedule import Day

EXAMPLES = Path(__file__).parents[3] / "docs/contracts/examples"
DAY = (EXAMPLES / "day.v1.json").read_bytes()
CHANNELS = (EXAMPLES / "channels.v1.json").read_bytes()


class FakeDelivery:
    """A delivery that records how it was settled."""

    def __init__(self, body: bytes = DAY) -> None:
        self.body = body
        self.settled: list[str] = []

    async def ack(self) -> None:
        self.settled.append("ack")

    async def reject(self, requeue: bool = False) -> None:
        self.settled.append(f"reject requeue={requeue}")

    async def nack(self, *, requeue: bool = True) -> None:
        self.settled.append(f"nack requeue={requeue}")


def count(kind: str, result: str) -> float:
    labels = {"kind": kind, "result": result}
    return REGISTRY.get_sample_value("app_broadcast_messages_total", labels) or 0


async def test_a_message_is_acknowledged_after_it_is_applied() -> None:
    delivery = FakeDelivery()
    seen: list[Snapshot] = []
    before = [count("day", "applied"), count("day", "stale")]

    async def apply(snapshot: Snapshot) -> bool:
        assert len(delivery.settled) == len(seen)
        seen.append(snapshot)
        return len(seen) == 1

    intake = Intake(apply)
    await intake.handle(delivery)
    await intake.handle(delivery)
    await intake.handle(FakeDelivery(CHANNELS))

    assert delivery.settled == ["ack", "ack"]
    assert [isinstance(snapshot, Day) for snapshot in seen] == [True, True, False]
    assert [count("day", "applied"), count("day", "stale")] == [before[0] + 1, before[1] + 1]


async def test_an_invalid_message_is_rejected_without_requeue() -> None:
    async def apply(snapshot: Snapshot) -> bool:
        raise AssertionError

    before = count("unknown", "rejected")
    delivery = FakeDelivery(b"secret")
    await Intake(apply).handle(delivery)

    assert delivery.settled == ["reject requeue=False"]
    assert count("unknown", "rejected") == before + 1


async def test_a_lost_database_requeues_after_growing_waits() -> None:
    waits: list[float] = []
    down = [True, True, False, True]

    async def apply(snapshot: Snapshot) -> bool:
        if down.pop(0):
            raise ConnectionError
        return True

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    intake, delivery = Intake(apply, sleep=sleep), FakeDelivery()
    for _ in range(4):
        await intake.handle(delivery)

    assert waits == [0.5, 1.0, 0.5]
    assert delivery.settled == ["nack requeue=True"] * 2 + ["ack", "nack requeue=True"]
