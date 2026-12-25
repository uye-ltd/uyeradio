from collections.abc import Callable
from datetime import datetime
from typing import Final, Protocol, final

from app.services.radio import Play, RadioUnitOfWork

BATCH: Final[int] = 100


@final
class PublishError(Exception):
    """A play was not confirmed by the broker and stays pending."""


class Publisher(Protocol):
    """Send plays to uyecast."""

    async def publish(self, play: Play) -> None:
        """Return once the broker has confirmed and routed the message, or raise `PublishError`."""
        ...


async def publish_plays(
    unit_of_work: Callable[[], RadioUnitOfWork],
    publisher: Publisher,
    clock: Callable[[], datetime],
) -> int:
    """Publish the plays that are still pending, the oldest first, and return their number.

    Raises `PublishError` at the first one that fails, so that nothing overtakes it. A play may be
    sent twice when its mark is lost; its id tells.
    """
    published = 0
    while True:
        async with unit_of_work() as uow:
            batch = await uow.plays.unpublished(BATCH)
        if not batch:
            return published

        sent = []
        try:
            for play in batch:
                await publisher.publish(play)
                sent.append(play.id)
        finally:
            if sent:
                async with unit_of_work() as uow:
                    await uow.plays.mark_published(sent, clock())
                    await uow.commit()
        published += len(sent)
