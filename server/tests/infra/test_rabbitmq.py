import asyncio
import json
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import aio_pika
import httpx2
import psycopg
import pytest
from pydantic import SecretStr
from starlette.types import Receive, Scope, Send

from app.config import BrokerSettings, Settings
from app.container import AppContainer
from app.infra.rabbitmq import declare_topology
from app.main import create_app
from tests import postgres, rabbit
from tests.api.helpers import SECRET, radio_settings

# One worker owns the broker, so its tests never run side by side.
pytestmark = [pytest.mark.xdist_group("rabbitmq"), pytest.mark.timeout(240)]

ROOT = Path(__file__).parents[3]
AIRING_ID = "0d6c5a1e-3b0f-4a57-9d6a-6f0f4a1b2c01"


@pytest.fixture(scope="session")
def rabbit_server() -> Iterator[rabbit.Rabbit]:
    with rabbit.server() as server:
        yield server


@pytest.fixture
async def broker_url(rabbit_server: rabbit.Rabbit) -> str:
    await rabbit.wipe(rabbit_server.url)
    return rabbit_server.url


@pytest.fixture
def config(
    settings: Settings, tmp_path: Path, broker_url: str, monkeypatch: pytest.MonkeyPatch
) -> Settings:
    monkeypatch.setattr("app.infra.rabbitmq.POLL_SECONDS", 0.2)
    return radio_settings(
        settings,
        tmp_path,
        broker=BrokerSettings(url=SecretStr(broker_url)),
        demo_audio_dir=tmp_path / "music",
    )


class Server:
    """A running application with what liquidsoap would send and read."""

    def __init__(self, container: AppContainer, sender: httpx2.AsyncClient, root: Path) -> None:
        self.container = container
        self.sender = sender
        self.root = root

    @property
    def connected(self) -> bool:
        broker = self.container.broker
        return broker is not None and broker.connected

    async def report(self, started_at: float, **changes: object) -> None:
        body = {
            "channel": "traumprinz",
            "path": str(self.root / "music" / "a.mp3"),
            "started_at": started_at,
            "title": f"At {started_at:.0f}",
            **changes,
        }
        response = await self.sender.post("/internal/tracks", json=body)
        assert response.status_code == 204, response.text

    def file(self, name: str) -> dict[str, Any]:
        path = self.root / "playlists" / name
        found: dict[str, Any] = json.loads(path.read_text()) if path.exists() else {}
        return found


@asynccontextmanager
async def running(config: Settings, *, connected: bool = True) -> AsyncIterator[Server]:
    application = create_app(config)
    async with application.router.lifespan_context(application) as state:
        assert state is not None

        async def with_state(request: Scope, receive: Receive, send: Send) -> None:
            await application({**request, "state": dict(state)}, receive, send)

        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=with_state),
            base_url="http://localhost",
            headers={"Authorization": f"Bearer {SECRET}"},
        ) as sender:
            server = Server(state["container"], sender, config.music_dir.parent)
            if connected:
                await rabbit.until(lambda: server.connected)
            yield server


def example(name: str, **changes: object) -> bytes:
    body = json.loads((ROOT / f"docs/contracts/examples/{name}.v1.json").read_text())
    return json.dumps(body | changes).encode()


def today(version: int, hard: bool = False) -> bytes:
    """A day of channel 1 with a single airing."""
    date = time.strftime("%Y-%m-%d", time.gmtime())
    [airing, _] = json.loads(example("day"))["airings"]
    airing |= {
        "starts_at": f"{date}T00:00:00Z",
        "ends_at": f"{date}T23:59:59.999Z",
        "start_mode": "hard" if hard else "soft",
    }
    return example("day", date=date, version=version, airings=[airing])


async def send(url: str, *messages: tuple[str, bytes]) -> None:
    async with await aio_pika.connect(url) as connection:
        exchange = await (await connection.channel()).get_exchange("uyecast")
        for key, body in messages:
            await exchange.publish(aio_pika.Message(body), key)


async def take(url: str, name: str, count: int) -> list[aio_pika.abc.AbstractIncomingMessage]:
    taken: list[aio_pika.abc.AbstractIncomingMessage] = []
    async with await aio_pika.connect(url) as connection:
        queue = await (await connection.channel()).get_queue(name)
        async with asyncio.timeout(30):
            while len(taken) < count:
                if message := await queue.get(fail=False, no_ack=True):
                    taken.append(message)
                else:
                    await asyncio.sleep(0.05)
        assert await queue.get(fail=False) is None
    return taken


def unpublished(url: str) -> int:
    with psycopg.connect(postgres.libpq_url(url)) as connection:
        query = "SELECT count(*) FROM plays WHERE published_at IS NULL"
        [(number,)] = connection.execute(query).fetchall()
    return int(number)


def test_the_tests_use_the_image_of_compose() -> None:
    assert f"image: {rabbit.IMAGE}\n" in (ROOT / "compose.yaml").read_text()


async def test_what_uyecast_sends_reaches_liquidsoap(config: Settings, broker_url: str) -> None:
    three = {"id": 1, "slug": "three", "color": "red", "crossfade": False, "tags": ["x"]}

    async with running(config) as server:
        await send(broker_url, ("day.1", today(2)), ("day.1", today(1, hard=True)))
        await rabbit.until(lambda: server.file("traumprinz.schedule.json"))
        await send(broker_url, ("channels", example("channels", channels=[three])))
        await rabbit.until(lambda: len(server.container.radio.channels) == 1)
        await rabbit.until(lambda: server.file("channels.json")["channels"][0] == three)
        [airing] = server.file("three.schedule.json")["airings"]

    assert (airing["id"], airing["hard"]) == (AIRING_ID, False)
    assert [track["title"] for track in airing["tracks"]] == ["First track", "Second track"]
    await take(broker_url, "uyeradio.schedule", 0)
    await take(broker_url, "uyeradio.schedule.dlq", 0)


async def test_an_invalid_message_is_dead_lettered_and_the_next_one_applied(
    config: Settings, broker_url: str
) -> None:
    async with running(config) as server:
        bad = example("day", version=0)
        await send(broker_url, ("day.1", b"not json"), ("day.1", bad), ("day.1", today(1)))
        await rabbit.until(lambda: server.file("traumprinz.schedule.json"))
        dead = await take(broker_url, "uyeradio.schedule.dlq", 2)

    assert [message.body for message in dead] == [b"not json", bad]


async def test_plays_are_published_once_with_the_ids_of_the_schedule(
    config: Settings, broker_url: str, database_url: str
) -> None:
    async with running(config) as server:
        for _ in range(3):
            await server.report(1767225600.0, airing_id=AIRING_ID, track_key="spotify:a")
        await server.report(1767225660.0)
        await rabbit.until(lambda: unpublished(database_url) == 0)
        received = await take(broker_url, "uyecast.aired", 2)

    first, second = (json.loads(message.body) for message in received)
    assert (first["airing_id"], first["track_key"]) == (AIRING_ID, "spotify:a")
    assert (second["airing_id"], second["track_key"]) == (None, None)
    assert first["started_at"] == "2026-01-01T00:00:00Z"
    assert {m.routing_key for m in received} == {"aired.1"}
    assert {m.content_type for m in received} == {"application/json"}
    assert {m.delivery_mode for m in received} == {aio_pika.DeliveryMode.PERSISTENT}


async def test_plays_wait_for_a_broker_that_is_down(
    config: Settings, broker_url: str, rabbit_server: rabbit.Rabbit, database_url: str
) -> None:
    await asyncio.to_thread(rabbit_server.control, "stop_app")
    try:
        async with running(config, connected=False) as server:
            await server.report(1767225600.0)
            await server.report(1767225660.0)
            ready = await server.sender.get("/ready")
            metrics = (await server.sender.get("/metrics")).text
            assert ready.status_code == 200
            assert ready.json()["dependencies"]["broker"] == "unavailable"
            assert "app_broker_connected 0.0" in metrics
            assert "app_air_log_pending 2.0" in metrics

            await asyncio.to_thread(rabbit_server.control, "start_app")
            await rabbit.until(lambda: unpublished(database_url) == 0, 90)
            assert "app_broker_connected 1.0" in (await server.sender.get("/metrics")).text

            # Receiving works too.
            await send(broker_url, ("day.1", today(1)))
            await rabbit.until(lambda: server.file("traumprinz.schedule.json"))
    finally:
        await asyncio.to_thread(rabbit_server.control, "start_app")

    received = await take(broker_url, "uyecast.aired", 2)
    assert [json.loads(m.body)["title"] for m in received] == ["At 1767225600", "At 1767225660"]


async def test_deleted_queues_are_declared_again(
    config: Settings, broker_url: str, database_url: str
) -> None:
    async with running(config) as server:
        async with await aio_pika.connect(broker_url) as connection:
            channel = await connection.channel()
            await channel.queue_delete("uyecast.aired")
        await server.report(1767225600.0)
        await rabbit.until(lambda: unpublished(database_url) == 0)
        await take(broker_url, "uyecast.aired", 1)

        async with await aio_pika.connect(broker_url) as connection:
            channel = await connection.channel()
            await channel.queue_delete("uyeradio.schedule")
        await rabbit.until(lambda: not server.connected)
        await rabbit.until(lambda: server.connected)
        await send(broker_url, ("day.1", today(1)))
        await rabbit.until(lambda: server.file("traumprinz.schedule.json"))


async def test_declaring_the_topology_twice_changes_nothing(broker_url: str) -> None:
    async with await aio_pika.connect(broker_url) as connection:
        channel = await connection.channel()
        await declare_topology(channel)
        await declare_topology(channel)


async def test_the_rights_of_production_are_enough(
    config: Settings, broker_url: str, rabbit_server: rabbit.Rabbit, database_url: str
) -> None:
    async with await aio_pika.connect(broker_url) as connection:
        await declare_topology(await connection.channel())
    control = rabbit_server.control
    await asyncio.to_thread(control, "add_user", "radio", "local")
    try:
        # docs/deployment.md lists them; `amq.default` is not among them.
        await asyncio.to_thread(
            control,
            "set_permissions",
            "radio",
            r"^(uyecast|uyeradio|uyecast\.aired|uyeradio\.schedule)(\.dlq)?$",
            r"^(uyeradio|uyecast\.aired|uyeradio\.schedule)$",
            r"^(uyecast|uyeradio|uyeradio\.schedule)$",
        )
        url = SecretStr(broker_url.replace("uyeradio:uyeradio@", "radio:local@"))
        limited = config.model_copy(update={"broker": BrokerSettings(url=url)})
        async with running(limited) as server:
            await send(broker_url, ("day.1", b"{}"), ("day.1", today(1)))
            await rabbit.until(lambda: server.file("traumprinz.schedule.json"))
            await server.report(1767225600.0)
            await rabbit.until(lambda: unpublished(database_url) == 0)
    finally:
        await asyncio.to_thread(control, "delete_user", "radio")

    await take(broker_url, "uyeradio.schedule.dlq", 1)
    await take(broker_url, "uyecast.aired", 1)
