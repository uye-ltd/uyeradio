import asyncio
import contextvars
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from typing import final

import structlog

type Clock = Callable[[], datetime]
type Sleep = Callable[[float], Awaitable[None]]

logger = structlog.get_logger()


def utc_now() -> datetime:
    """Return the current time."""
    return datetime.now(UTC)


def seconds_until(daily_at: time, now: datetime) -> float:
    """Seconds from now to the next time of day, in UTC."""
    target = datetime.combine(now.date(), daily_at.replace(tzinfo=None), UTC)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


@final
@dataclass(frozen=True, slots=True)
class Job:
    """A named task of the daily run."""

    name: str
    run: Callable[[], Awaitable[object]]


@final
class Scheduler:
    """Run the jobs at startup and then daily, on a lifespan-scoped loop."""

    def __init__(
        self,
        jobs: Sequence[Job],
        *,
        daily_at: time,
        clock: Clock = utc_now,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._jobs = jobs
        self._daily_at = daily_at
        self._clock = clock
        self._sleep = sleep
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        """Start the loop."""
        if self._task is not None:
            raise RuntimeError("The scheduler is already running")

        # A fresh context keeps request IDs out of the scheduler's logs.
        self._task = asyncio.create_task(
            self._loop(),
            name="scheduler",
            context=contextvars.Context(),
        )

    async def run_once(self) -> None:
        """Run every job; a failure is logged and does not stop the others."""
        for job in self._jobs:
            try:
                await job.run()
            except Exception:
                logger.exception("job_failed", job=job.name)

    async def _loop(self) -> None:
        while True:
            await self.run_once()
            await self._sleep(seconds_until(self._daily_at, self._clock()))

    async def aclose(self) -> None:
        """Stop the loop and wait for it."""
        task, self._task = self._task, None
        if task is None:
            return
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
