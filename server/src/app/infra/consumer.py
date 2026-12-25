import asyncio
from collections.abc import Awaitable, Callable
from typing import Protocol, final

import structlog

from app.core.metrics import BROADCAST_MESSAGES
from app.infra.backoff import Backoff
from app.infra.wire import InvalidMessageError, Snapshot, parse_snapshot
from app.services.schedule import Day

logger = structlog.get_logger()


class Delivery(Protocol):
    """A message taken from a queue and not yet acknowledged."""

    @property
    def body(self) -> bytes:
        """Return the raw message."""
        ...

    async def ack(self) -> None:
        """Remove the message from the queue."""
        ...

    async def reject(self, requeue: bool = False) -> None:
        """Refuse the message; without requeue it goes to the dead-letter queue."""
        ...

    async def nack(self, *, requeue: bool = True) -> None:
        """Return the message to the queue."""
        ...


@final
class Intake:
    """Apply the messages of uyecast; acknowledge one only after its commit."""

    def __init__(
        self,
        apply: Callable[[Snapshot], Awaitable[bool]],
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._apply = apply
        self._sleep = sleep
        self._backoff = Backoff()

    async def handle(self, delivery: Delivery) -> None:
        """Apply, reject, or give back one message."""
        try:
            snapshot = parse_snapshot(delivery.body)
        except InvalidMessageError as error:
            logger.warning("broadcast_message_rejected", kind=error.kind, error=str(error))
            BROADCAST_MESSAGES.labels(kind=error.kind, result="rejected").inc()
            await delivery.reject(requeue=False)
            return

        kind = "day" if isinstance(snapshot, Day) else "channels"
        log = logger.bind(kind=kind, version=snapshot.version)
        if isinstance(snapshot, Day):
            log = log.bind(channel_id=snapshot.channel_id, date=snapshot.date.isoformat())
        try:
            applied = await self._apply(snapshot)
        except Exception as error:  # noqa: BLE001  # a traceback could quote the message
            # Waiting before the message goes back keeps an outage from spinning.
            delay = self._backoff.next()
            log.warning("broadcast_not_applied", error=type(error).__name__, retry_in=delay)
            BROADCAST_MESSAGES.labels(kind=kind, result="retried").inc()
            await self._sleep(delay)
            await delivery.nack(requeue=True)
            return

        self._backoff.reset()
        result = "applied" if applied else "stale"
        log.info("broadcast_received", result=result)
        BROADCAST_MESSAGES.labels(kind=kind, result=result).inc()
        await delivery.ack()
