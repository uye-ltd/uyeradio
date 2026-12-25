import asyncio
import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from starlette.types import Message, Receive, Scope, Send

from app.api.v1 import public
from app.config import Settings
from app.main import create_app
from tests.api.helpers import SECRET, radio_settings, report, run


@pytest.fixture
def config(settings: Settings, tmp_path: Path) -> Settings:
    return radio_settings(settings, tmp_path)


@pytest.fixture
def api(config: Settings) -> Iterator[TestClient]:
    with run(config) as client:
        yield client


def channels(client: TestClient) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = client.get("/api/v1/public/channels").json()["channels"]
    return found


def test_channels_without_reports(api: TestClient) -> None:
    first, second = channels(api)

    assert first == {
        "id": 1,
        "slug": "traumprinz",
        "color": "blue",
        "tags": ["a"],
        "stream_url": "/stream/traumprinz",
        "current": None,
        "covers": [],
    }
    assert second["slug"] == "yurets"


def test_a_report_becomes_now_playing(api: TestClient, tmp_path: Path) -> None:
    assert report(api, tmp_path) == 204
    assert report(api, tmp_path) == 204

    first = channels(api)[0]
    current = first["current"]
    assert current["title"] == 'Say "hi"'
    assert current["artist"] == "Исполнитель"
    assert current["started_at"] == "2026-01-01T00:00:00Z"
    assert "path" not in current
    assert str(tmp_path) not in api.get("/api/v1/public/channels").text
    assert len(first["covers"]) == 1

    cover = api.get(first["covers"][0])
    assert cover.status_code == 200
    assert cover.headers["content-type"] == "image/webp"
    assert cover.headers["cache-control"] == "public, max-age=31536000, immutable"


def test_a_silent_channel_keeps_its_covers(
    api: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report(api, tmp_path)
    playing = channels(api)[0]

    monkeypatch.setattr("app.services.radio.SILENCE_SECONDS", 0)

    assert channels(api)[0] == {**playing, "current": None}


def test_now_playing_survives_a_restart(config: Settings, tmp_path: Path) -> None:
    with run(config) as client:
        report(client, tmp_path)
        before = channels(client)

    with run(config) as client:
        assert channels(client) == before
        assert report(client, tmp_path) == 204
        assert channels(client) == before


@pytest.mark.parametrize(
    "authorization", [None, "Bearer wrong", "Basic x", "Bearer ", "Bearer секрет"]
)
def test_reports_need_the_secret(api: TestClient, authorization: str | None) -> None:
    headers = [] if authorization is None else [(b"Authorization", authorization.encode())]

    response = api.post("/internal/tracks", json={}, headers=headers)

    assert response.status_code == 401
    assert response.headers["content-type"] == "application/problem+json"


def test_without_a_secret_every_report_is_refused(config: Settings, tmp_path: Path) -> None:
    with run(config.model_copy(update={"stream_secret": None})) as client:
        assert report(client, tmp_path) == 401


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        ({"channel": "nope"}, 404),
        ({"path": "/etc/passwd"}, 422),
        ({"path": "a.mp3"}, 422),
        ({"path": "a\x00.mp3"}, 422),
        ({"started_at": -1}, 422),
        ({"started_at": 4e10}, 422),
        ({"started_at": "soon"}, 422),
    ],
)
def test_bad_reports_are_refused(
    api: TestClient, tmp_path: Path, changes: dict[str, object], status: int
) -> None:
    assert report(api, tmp_path, **changes) == status


def test_a_symlink_out_of_the_music_is_refused(api: TestClient, tmp_path: Path) -> None:
    (tmp_path / "music" / "escape").symlink_to(tmp_path)

    assert report(api, tmp_path, path=str(tmp_path / "music" / "escape" / "channels.json")) == 422


@pytest.mark.parametrize(
    ("digest", "status"),
    [("0" * 64, 404), ("A" * 64, 422), ("abc", 422), ("..%2F" * 3, 404)],
)
def test_cover_names_are_checked(api: TestClient, digest: str, status: int) -> None:
    assert api.get(f"/api/v1/public/covers/{digest}.webp").status_code == status


def test_oversized_bodies_are_refused(api: TestClient) -> None:
    headers = {"Authorization": f"Bearer {SECRET}", "Content-Type": "application/json"}
    large = b" " * (6 * 1024 * 1024)

    declared = api.post("/internal/tracks", content=large, headers=headers)
    chunked = api.post("/internal/tracks", content=iter([large]), headers=headers)

    assert declared.status_code == 413
    assert chunked.status_code == 413


class Stream:
    """Drive the event stream over raw ASGI: the test client would wait for its end."""

    def __init__(self) -> None:
        self.messages: asyncio.Queue[Message] = asyncio.Queue()
        self.gone = asyncio.Event()

    async def receive(self) -> Message:
        await self.gone.wait()
        return {"type": "http.disconnect"}

    async def send(self, message: Message) -> None:
        await self.messages.put(message)

    async def chunk(self) -> str:
        while True:
            message = await asyncio.wait_for(self.messages.get(), 10)
            if message["type"] == "http.response.body":
                return bytes(message.get("body", b"")).decode()


def scope(state: dict[str, Any]) -> Scope:
    return {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/api/v1/public/events",
        "raw_path": b"/api/v1/public/events",
        "query_string": b"",
        "root_path": "",
        "headers": [(b"host", b"localhost"), (b"accept-encoding", b"gzip")],
        "client": ("127.0.0.1", 1),
        "server": ("127.0.0.1", 80),
        "state": state,
    }


async def test_events_send_the_state_then_changes_until_shutdown(
    config: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(public, "KEEP_ALIVE_SECONDS", 0.05)
    application = create_app(config)
    stream = Stream()

    async with application.router.lifespan_context(application) as state:
        assert state is not None
        radio = state["container"].radio
        task = asyncio.create_task(application(scope(dict(state)), stream.receive, stream.send))
        assert await stream.chunk() == "event: channels\ndata: [1, 2]\n\n"
        initial = [await stream.chunk(), await stream.chunk()]
        assert await stream.chunk() == ": keep-alive\n\n"
        assert radio.listeners == 1

        radio.close()
        await asyncio.wait_for(task, 10)

    names = [json.loads(chunk.split("data: ")[1])["slug"] for chunk in initial]
    assert all(chunk.startswith("event: channel\ndata: ") for chunk in initial)
    assert names == ["traumprinz", "yurets"]


async def test_events_announce_a_new_track_and_free_a_gone_client(
    config: Settings, tmp_path: Path
) -> None:
    application = create_app(config)
    stream = Stream()

    async with application.router.lifespan_context(application) as state:
        assert state is not None
        radio = state["container"].radio
        task = asyncio.create_task(application(scope(dict(state)), stream.receive, stream.send))
        for _ in range(3):
            await stream.chunk()

        headers = {"Authorization": f"Bearer {SECRET}"}
        body = {
            "channel": "yurets",
            "path": str(tmp_path / "music" / "a.mp3"),
            "started_at": time.time(),
            "title": "new",
        }

        async def with_state(request: Scope, receive: Receive, send: Send) -> None:
            await application({**request, "state": dict(state)}, receive, send)

        transport = httpx2.ASGITransport(app=with_state)
        async with httpx2.AsyncClient(transport=transport, base_url="http://localhost") as sender:
            response = await sender.post("/internal/tracks", json=body, headers=headers)
        assert response.status_code == 204, response.text

        change = json.loads((await stream.chunk()).split("data: ")[1])
        stream.gone.set()
        await asyncio.wait_for(task, 10)

        assert radio.listeners == 0
    assert change["current"]["title"] == "new"
    assert len(change["covers"]) == 1
