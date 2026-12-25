import asyncio
import contextvars
from collections.abc import Awaitable, Callable, Mapping
from functools import partial
from typing import Final, final

import aio_pika
import structlog
from aio_pika.abc import (
    AbstractChannel,
    AbstractConnection,
    AbstractIncomingMessage,
)
from aio_pika.connection import make_url
from aio_pika.exceptions import PublishError as ReturnedError

from app.core.metrics import BROKER_CONNECTED
from app.infra.backoff import Backoff
from app.infra.consumer import Intake
from app.infra.relay import POLL_SECONDS, Relay
from app.infra.wire import Snapshot, encode_aired
from app.services.air_log import Publisher, PublishError
from app.services.radio import Play

# The topology of docs/contracts; uyecast declares the same.
EXCHANGE: Final[str] = "uyeradio"
PEER_EXCHANGE: Final[str] = "uyecast"
SCHEDULE_QUEUE: Final[str] = "uyeradio.schedule"
AIRED_QUEUE: Final[str] = "uyecast.aired"
BINDINGS: Final[Mapping[str, tuple[str, tuple[str, ...]]]] = {
    SCHEDULE_QUEUE: (PEER_EXCHANGE, ("day.*", "channels")),
    AIRED_QUEUE: (EXCHANGE, ("aired.*",)),
}

# One at a time keeps the order when a message goes back to the queue.
PREFETCH: Final[int] = 1
CONNECT_TIMEOUT: Final[float] = 10.0
PUBLISH_TIMEOUT: Final[float] = 10.0
CLOSE_TIMEOUT: Final[float] = 5.0

logger = structlog.get_logger()


async def declare_topology(channel: AbstractChannel) -> None:
    """Declare the exchanges, the queues of both sides with their dead-letter queues, bindings."""
    for name in (PEER_EXCHANGE, EXCHANGE):
        await channel.declare_exchange(name, aio_pika.ExchangeType.TOPIC, durable=True)
    for name, (exchange, keys) in BINDINGS.items():
        await channel.declare_queue(f"{name}.dlq", durable=True)
        queue = await channel.declare_queue(
            name,
            durable=True,
            arguments={
                "x-dead-letter-exchange": "",
                "x-dead-letter-routing-key": f"{name}.dlq",
            },
        )
        for key in keys:
            await queue.bind(exchange, key)


@final
class ChannelPublisher:
    """Publish on a channel with confirms and returns; implements `Publisher`."""

    def __init__(self, channel: AbstractChannel) -> None:
        self._channel = channel

    async def publish(self, play: Play) -> None:
        """Publish one persistent, mandatory message and wait for its confirm."""
        try:
            exchange = await self._channel.get_exchange(EXCHANGE, ensure=False)
            await exchange.publish(
                aio_pika.Message(
                    encode_aired(play),
                    content_type="application/json",
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                ),
                f"aired.{play.channel_id}",
                mandatory=True,
                timeout=PUBLISH_TIMEOUT,
            )
        except ReturnedError as error:
            raise PublishError("returned: no queue takes the routing key") from error
        except Exception as error:
            raise PublishError(f"not sent: {type(error).__name__}") from error


@final
class RabbitBroker:
    """Keep a connection to the broker, apply what uyecast sends, and publish the air log."""

    def __init__(
        self,
        url: str,
        apply: Callable[[Snapshot], Awaitable[bool]],
        publish: Callable[[Publisher], Awaitable[int]],
        *,
        poll: float = POLL_SECONDS,
    ) -> None:
        self._url = url
        self._apply = apply
        self._publish = publish
        self._poll = poll
        self._backoff = Backoff()
        self._task: asyncio.Task[None] | None = None
        self._connected = False

    @property
    def connected(self) -> bool:
        """Report whether messages can flow now."""
        return self._connected

    def start(self) -> None:
        """Connect in the background."""
        if self._task is not None:
            raise RuntimeError("The broker is already running")
        self._set_connected(connected=False)

        # A fresh context keeps request IDs out of the broker's logs.
        self._task = asyncio.create_task(self._run(), name="broker", context=contextvars.Context())

    async def aclose(self) -> None:
        """Stop publishing and consuming, and close the connection."""
        task, self._task = self._task, None
        if task is None:
            return
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    def _set_connected(self, *, connected: bool) -> None:
        self._connected = connected
        BROKER_CONNECTED.set(connected)

    async def _run(self) -> None:
        while True:
            try:
                await self._session()
                logger.warning("broker_connection_lost")
            except Exception as error:  # noqa: BLE001  # its traceback may carry the URL
                # The text of a connection error may carry the URL.
                logger.warning("broker_unavailable", error=type(error).__name__)
            finally:
                self._set_connected(connected=False)
            await asyncio.sleep(self._backoff.next())

    async def _session(self) -> None:
        # `aio_pika.connect` leaves a connection that failed for the garbage collector to close.
        connection = aio_pika.Connection(make_url(self._url))
        try:
            await connection.connect(CONNECT_TIMEOUT)
            await self._serve(connection)
        finally:
            try:
                async with asyncio.timeout(CLOSE_TIMEOUT):
                    await connection.close()
            except Exception as error:  # noqa: BLE001  # its traceback may carry the URL
                logger.warning("broker_close_failed", error=type(error).__name__)

    async def _serve(self, connection: AbstractConnection) -> None:
        publishing = await connection.channel(publisher_confirms=True, on_return_raises=True)
        await declare_topology(publishing)

        consuming = await connection.channel()
        await consuming.set_qos(prefetch_count=PREFETCH)
        deliveries: asyncio.Queue[AbstractIncomingMessage] = asyncio.Queue()
        # The broker ends a consumer, but not its channel, when the queue is deleted.
        dismissed = asyncio.Event()
        underlay = await consuming.get_underlay_channel()
        underlay.on_consumer_cancel_callbacks.add(lambda _: dismissed.set())

        queue = await consuming.get_queue(SCHEDULE_QUEUE)
        await queue.consume(deliveries.put)

        relay = Relay(
            partial(self._publish, ChannelPublisher(publishing)),
            repair=lambda: declare_topology(publishing),
            poll=self._poll,
        )
        self._set_connected(connected=True)
        self._backoff.reset()
        logger.info("broker_connected")

        # Whatever ends first ends the session; unacknowledged messages come back.
        tasks = [
            asyncio.create_task(relay.run()),
            asyncio.create_task(self._consume(deliveries)),
            asyncio.create_task(dismissed.wait()),
        ]
        closed = [
            asyncio.ensure_future(part.closed()) for part in (connection, publishing, consuming)
        ]
        try:
            await asyncio.wait([*tasks, *closed], return_when=asyncio.FIRST_COMPLETED)
        finally:
            for part in (*tasks, *closed):
                part.cancel()
            await asyncio.gather(*tasks, *closed, return_exceptions=True)

    async def _consume(self, deliveries: asyncio.Queue[AbstractIncomingMessage]) -> None:
        intake = Intake(self._apply)
        while True:
            await intake.handle(await deliveries.get())
