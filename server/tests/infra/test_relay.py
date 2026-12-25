import asyncio
from collections.abc import Sequence

import pytest

from app.infra.relay import Relay
from app.services.air_log import PublishError


async def run(outcomes: Sequence[int | Exception]) -> tuple[list[float], int]:
    """Run a relay over the outcomes and return its waits and the number of repairs."""
    left = list(outcomes)
    waits: list[float] = []
    repairs = 0

    async def publish() -> int:
        outcome = left.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def repair() -> None:
        nonlocal repairs
        repairs += 1

    async def sleep(seconds: float) -> None:
        waits.append(seconds)
        if not left:
            raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        await Relay(publish, repair=repair, poll=5, sleep=sleep).run()
    return waits, repairs


async def test_plays_are_sought_now_and_then() -> None:
    assert await run([0, 3, 0]) == ([5, 5, 5], 0)


async def test_failures_are_retried_after_growing_waits() -> None:
    refused, lost = PublishError("returned"), ConnectionError()

    assert await run([refused, lost, refused, 1, refused]) == ([0.5, 1, 2, 5, 0.5], 3)
