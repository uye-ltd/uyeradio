import asyncio
from collections.abc import Awaitable, Callable
from typing import Final, final

import structlog

from app.infra.backoff import Backoff
from app.services.air_log import PublishError

# How often to look for new plays.
POLL_SECONDS: Final[float] = 5.0

logger = structlog.get_logger()


@final
class Relay:
    """Publish the pending plays now and then."""

    def __init__(
        self,
        publish: Callable[[], Awaitable[int]],
        *,
        repair: Callable[[], Awaitable[None]],
        poll: float = POLL_SECONDS,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._publish = publish
        self._repair = repair
        self._poll = poll
        self._sleep = sleep
        self._backoff = Backoff()

    async def run(self) -> None:
        """Publish until cancelled; back off while plays cannot be sent."""
        while True:
            if await self._round():
                self._backoff.reset()
                await self._sleep(self._poll)
            else:
                await self._sleep(self._backoff.next())

    async def _round(self) -> bool:
        try:
            published = await self._publish()
        except PublishError as error:
            logger.warning("air_log_publish_failed", error=str(error))
            await self._repair()
            return False
        except Exception as error:  # noqa: BLE001  # a traceback could quote the tags
            logger.warning("air_log_run_failed", error=type(error).__name__)
            return False
        if published:
            logger.debug("air_log_published", plays=published)
        return True
