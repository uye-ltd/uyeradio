import asyncio
from typing import Final, final

# Events a client may lag behind before it is dropped; it reconnects and gets the full state.
QUEUE_SIZE: Final[int] = 32


@final
class Subscription[T]:
    """Bounded queue of one listener."""

    def __init__(self, size: int) -> None:
        self._queue: asyncio.Queue[T | None] = asyncio.Queue(size)
        self.closed = False

    def offer(self, item: T) -> bool:
        """Queue an item without waiting; False when the queue is full."""
        if self._queue.full():
            return False
        self._queue.put_nowait(item)
        return True

    def close(self) -> None:
        """Discard what is queued and end the stream."""
        self.closed = True
        while not self._queue.empty():
            self._queue.get_nowait()
        self._queue.put_nowait(None)

    async def get(self) -> T | None:
        """Wait for the next item; None once the subscription is closed."""
        if self.closed and self._queue.empty():
            return None
        return await self._queue.get()


@final
class Broadcaster[T]:
    """Fan items out to listeners; a slow or gone listener never delays the others."""

    def __init__(self, *, queue_size: int = QUEUE_SIZE) -> None:
        self._queue_size = queue_size
        self._subscriptions: set[Subscription[T]] = set()
        self._closed = False

    @property
    def size(self) -> int:
        """Number of connected listeners."""
        return len(self._subscriptions)

    def subscribe(self) -> Subscription[T]:
        """Add a listener; after `close` it is born closed."""
        subscription = Subscription[T](self._queue_size)
        if self._closed:
            subscription.close()
        else:
            self._subscriptions.add(subscription)
        return subscription

    def unsubscribe(self, subscription: Subscription[T]) -> None:
        """Remove a listener; repeating it is harmless."""
        self._subscriptions.discard(subscription)

    def publish(self, item: T) -> None:
        """Queue an item for every listener, dropping those that lag too far behind."""
        for subscription in tuple(self._subscriptions):
            if not subscription.offer(item):
                self._subscriptions.discard(subscription)
                subscription.close()

    def close(self) -> None:
        """End every stream, also those still to come."""
        self._closed = True
        self.disconnect()

    def disconnect(self) -> None:
        """End the open streams; listeners may subscribe again."""
        for subscription in self._subscriptions:
            subscription.close()
        self._subscriptions.clear()
