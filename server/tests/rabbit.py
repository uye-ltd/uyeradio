"""Test RabbitMQ: an external one from the environment, or a throwaway container."""

import asyncio
import os
import subprocess
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Final

import aio_pika

URL_VARIABLE: Final[str] = "UYERADIO_TEST_RABBITMQ_URL"
CONTAINER_VARIABLE: Final[str] = "UYERADIO_TEST_RABBITMQ_CONTAINER"

# The image of compose.yaml; a test keeps them equal.
IMAGE: Final[str] = (
    "rabbitmq:4-management-alpine"
    "@sha256:6d46b6db6905068152b2930d3301ec7a8ab5ed4b287e2c8f57f23c86a338cd5a"
)
EXCHANGES: Final[tuple[str, ...]] = ("uyecast", "uyeradio")
QUEUES: Final[tuple[str, ...]] = (
    "uyeradio.schedule",
    "uyeradio.schedule.dlq",
    "uyecast.aired",
    "uyecast.aired.dlq",
)


@dataclass(frozen=True)
class Rabbit:
    """A broker that tests may wipe and restart."""

    url: str
    container_id: str

    def control(self, *command: str) -> None:
        subprocess.run(  # noqa: S603
            ["docker", "exec", self.container_id, "rabbitmqctl", *command],  # noqa: S607
            check=True,
            capture_output=True,
            timeout=90,
        )


async def until(condition: Callable[[], object], seconds: float = 40) -> None:
    """Wait until the condition holds."""
    async with asyncio.timeout(seconds):
        while not condition():  # noqa: ASYNC110  # outside state sets no event
            await asyncio.sleep(0.05)


async def _answering(url: str) -> None:
    async with asyncio.timeout(90):
        while True:
            try:
                connection = await aio_pika.connect(url, timeout=5)
            except Exception:  # noqa: BLE001  # any failure means not up yet
                await asyncio.sleep(0.2)
            else:
                await connection.close()
                return


async def wipe(url: str) -> None:
    """Delete the contract's topology."""
    async with await aio_pika.connect(url) as connection:
        channel = await connection.channel()
        for queue in QUEUES:
            await channel.queue_delete(queue)
        for exchange in EXCHANGES:
            await channel.exchange_delete(exchange)


@contextmanager
def server() -> Iterator[Rabbit]:
    """Yield the broker from the environment, or run a throwaway container."""
    url = os.environ.get(URL_VARIABLE)
    if url:
        yield Rabbit(url, os.environ[CONTAINER_VARIABLE])
        return

    from testcontainers.core.config import testcontainers_config  # noqa: PLC0415
    from testcontainers.core.container import DockerContainer  # noqa: PLC0415

    # A worker starts the container after sockets are restricted to loopback addresses.
    testcontainers_config.tc_host_override = "127.0.0.1"
    container = (
        DockerContainer(IMAGE)
        .with_env("RABBITMQ_DEFAULT_USER", "uyeradio")
        .with_env("RABBITMQ_DEFAULT_PASS", "uyeradio")
        .with_exposed_ports(5672)
    )
    with container:
        url = f"amqp://uyeradio:uyeradio@127.0.0.1:{container.get_exposed_port(5672)}/"
        asyncio.run(_answering(url))
        yield Rabbit(url, container.get_wrapped_container().id or "")
