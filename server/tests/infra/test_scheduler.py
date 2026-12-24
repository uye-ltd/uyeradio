import asyncio
from datetime import UTC, datetime, time

import pytest

from app.infra.scheduler import Job, Scheduler, seconds_until, utc_now

NOON = datetime(2026, 1, 1, 12, tzinfo=UTC)


@pytest.mark.parametrize(("daily_at", "hours"), [(time(13), 1), (time(12), 24), (time(4), 16)])
def test_the_next_run_is_the_next_time_of_day(daily_at: time, hours: int) -> None:
    assert seconds_until(daily_at, NOON) == hours * 3600
    assert utc_now().tzinfo is UTC


async def test_jobs_run_at_startup_and_after_each_wait() -> None:
    runs: list[str] = []
    waits: list[float] = []
    twice = asyncio.Event()

    async def fail() -> None:
        raise RuntimeError("boom")

    async def work() -> None:
        runs.append("work")
        if len(runs) == 2:
            twice.set()

    async def sleep(seconds: float) -> None:
        waits.append(seconds)
        if twice.is_set():
            await asyncio.Event().wait()

    scheduler = Scheduler(
        [Job("fail", fail), Job("work", work)],
        daily_at=time(13),
        clock=lambda: NOON,
        sleep=sleep,
    )
    scheduler.start()
    with pytest.raises(RuntimeError, match="already"):
        scheduler.start()

    await twice.wait()
    await scheduler.aclose()
    await scheduler.aclose()

    assert runs == ["work", "work"]
    assert waits[0] == 3600
