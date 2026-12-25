#!/usr/bin/env python3
"""Smoke test of the whole stack of compose.yaml. Needs Docker and Python 3.14+.

Starts its own Compose project on random ports with a demo user and short demo tracks, and removes
it with its volumes afterwards. The stack starts without playlists, as before the music of the
channels is connected; then the playlists are generated while it runs, and the test plays uyecast
on a broker of its own: it sends a day and reads the plays. Images are built when
missing; UYERADIO_IMAGE_PREFIX and UYERADIO_IMAGE_TAG choose them.
"""
# A command-line script: it prints results, passes its environment to Compose and runs fixed
# commands and local URLs only.
# ruff: noqa: S101, S310, S603, T201, TID251, PLR2004

import http.client
import http.cookiejar
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final

ROOT: Final[Path] = Path(__file__).resolve().parent.parent
PROJECT: Final[str] = f"uyeradio-smoke-{os.getpid()}"
SLUG: Final[str] = "traumprinz"
# The generator takes the folder of each channel in the demo music.
RULES: Final[str] = json.dumps({slug: {"include": [slug]} for slug in ("traumprinz", "yurets")})
QUIET_SECONDS: Final[int] = 15
BYTES_PER_SECOND: Final[int] = 40_000
FRAME_BYTES: Final[int] = 1044
TRACK_SECONDS: Final[int] = 25

# The developer's own settings stay out: the test needs the demo music and a demo user.
ENVIRONMENT: Final[dict[str, str]] = {
    **{
        name: value
        for name, value in os.environ.items()
        if not name.startswith("UYERADIO_") or name.startswith("UYERADIO_IMAGE_")
    },
    "UYERADIO_ENVIRONMENT": "test",
    "UYERADIO_DEV_USER": "demo",
    "UYERADIO_CLIENT_PORT": "0",
    "UYERADIO_POSTGRES_PORT": "0",
    "UYERADIO_DEMO_SECONDS": str(TRACK_SECONDS),
    "COMPOSE_PROFILES": "broker",
    "UYERADIO_BROKER__URL": "amqp://uyeradio:uyeradio@rabbitmq:5672/",
}

# Run in the server container, which has the client library and reaches the broker.
PUBLISH: Final[str] = """
import asyncio, os, sys
import aio_pika

async def main():
    async with await aio_pika.connect(os.environ["UYERADIO_BROKER__URL"]) as connection:
        exchange = await (await connection.channel()).get_exchange("uyecast")
        await exchange.publish(aio_pika.Message(sys.argv[2].encode()), sys.argv[1])

asyncio.run(main())
"""
TAKE_AIRED: Final[str] = """
import asyncio, os
import aio_pika

async def main():
    async with await aio_pika.connect(os.environ["UYERADIO_BROKER__URL"]) as connection:
        queue = await (await connection.channel()).get_queue("uyecast.aired")
        while message := await queue.get(no_ack=True, fail=False):
            print(message.body.decode())

asyncio.run(main())
"""
READY: Final[str] = """
import urllib.request
print(urllib.request.urlopen("http://127.0.0.1:8020/ready", timeout=5).read().decode())
"""
AIRING_SECONDS: Final[int] = 45

type Channel = dict[str, object]


def compose(*arguments: str) -> str:
    """Run Docker Compose on the project of this run and return its output."""
    command = ("docker", "compose", "--env-file", os.devnull, "--project-name", PROJECT)
    files = (
        "--file",
        str(ROOT / "compose.yaml"),
        "--file",
        str(ROOT / "scripts/smoke/no-music.yaml"),
    )
    result = subprocess.run(
        (*command, *files, *arguments),
        capture_output=True,
        text=True,
        check=False,
        env=ENVIRONMENT,
    )
    if result.returncode != 0:
        raise RuntimeError(f"compose {' '.join(arguments)}\n{result.stdout}{result.stderr}")
    return result.stdout


def check(what: str, condition: bool, detail: object = "") -> None:
    """Print a passed check or fail the test."""
    if not condition:
        raise AssertionError(f"{what}: {detail}")
    passed(what, detail)


def passed(what: str, detail: object = "") -> None:
    """Print a passed check."""
    print(f"ok  {what}" + (f" ({detail})" if detail != "" else ""), flush=True)


def wait_for[T](what: str, timeout: float, condition: Callable[[], T | None]) -> T:
    """Poll until the condition returns a true value."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if value := condition():
            return value
        time.sleep(0.5)
    raise AssertionError(f"timed out after {timeout:.0f} s: {what}")


class Site:
    """The stack as a browser sees it: everything goes through the client's nginx."""

    def __init__(self, origin: str) -> None:
        self.origin = origin
        cookies = urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), cookies)

    def request(self, method: str, path: str, body: object = None) -> tuple[int, bytes]:
        """Send one request, with a JSON body when given."""
        request = urllib.request.Request(
            self.origin + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json"} if body is not None else {},
            method=method,
        )
        try:
            with self.opener.open(request, timeout=20) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()

    def channels(self) -> list[Channel]:
        """Return the channels when the API answers."""
        status, body = self.request("GET", "/api/v1/public/channels")
        return json.loads(body)["channels"] if status == 200 else []

    def channel(self) -> Channel | None:
        """Return the tested channel when the API answers."""
        return next((c for c in self.channels() if c["slug"] == SLUG), None)

    def stream(self, seconds: float, slug: str = SLUG) -> bytes:
        """Listen to a channel for the given amount of audio."""
        with self.opener.open(f"{self.origin}/stream/{slug}", timeout=20) as response:
            check(
                "the stream is MP3",
                response.headers["Content-Type"] == "audio/mpeg",
                response.status,
            )
            return response.read(int(seconds * BYTES_PER_SECOND))

    def next_track(self, timeout: float) -> Channel:
        """Read server-sent events until the channel changes its track."""
        seen: str | None = None
        deadline = time.monotonic() + timeout
        with self.opener.open(f"{self.origin}/api/v1/public/events", timeout=20) as response:
            content_type = response.headers["Content-Type"]
            check("the events are server-sent", content_type.startswith("text/event-stream"))
            while time.monotonic() < deadline:
                line = response.readline().decode()
                if not line.startswith("data:"):
                    continue
                channel: Channel | list[int] = json.loads(line.removeprefix("data:"))
                if isinstance(channel, list):  # the ids of all channels come first
                    continue
                current = channel["current"]
                if channel["slug"] != SLUG or not isinstance(current, dict):
                    continue
                if seen is None:
                    seen = str(current["play_id"])
                    passed("the first event arrives at once", current["title"])
                elif current["play_id"] != seen:
                    return channel
        raise AssertionError(f"no track change in {timeout:.0f} s")


def mp3_format(data: bytes) -> tuple[int, int, int]:
    """Return bitrate, sample rate and channels of two consecutive MPEG-1 layer III frames."""
    bitrates = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0)
    rates = (44100, 48000, 32000, 0)
    for start in range(len(data) - 2 * FRAME_BYTES - 4):
        header = data[start : start + 4]
        if header[0] != 0xFF or header[1] & 0xFE != 0xFA:
            continue
        bitrate, rate = bitrates[header[2] >> 4], rates[header[2] >> 2 & 3]
        if not bitrate or not rate:
            continue
        following = start + 144_000 * bitrate // rate + (header[2] >> 1 & 1)
        if data[following : following + 2] == header[:2]:
            return bitrate, rate, 1 if header[3] >> 6 == 3 else 2
    raise AssertionError("no MP3 frames in the stream")


def started_at(channel: Channel) -> float:
    """Return when the current track of a channel began, as Unix time."""
    current = channel["current"]
    assert isinstance(current, dict)
    return datetime.fromisoformat(str(current["started_at"])).timestamp()


def errors_in_logs() -> list[str]:
    """Return the error lines of the services."""
    logs = compose("logs", "--no-color", "server", "liquidsoap", "icecast", "client")
    # Liquidsoap marks its levels 1 and 2 as `[label:2]`; the server logs JSON.
    pattern = re.compile(
        r'"level": ?"(error|critical)"|Traceback|\[[\w.]+:[12]\]|\[(error|emerg|crit)\]'
    )
    # A busy machine makes Liquidsoap fall behind for a moment, mostly while it starts.
    return [
        line
        for line in logs.splitlines()
        if pattern.search(line) and "Latency is too high" not in line
    ]


def check_without_music(site: Site) -> None:
    """Check the stack before any music is connected."""
    channels = wait_for("the channels", 30, site.channels)
    slugs = [str(channel["slug"]) for channel in channels]
    check("both channels are configured", slugs == ["traumprinz", "yurets"], slugs)
    for slug in slugs:
        form = mp3_format(site.stream(3, slug))
        check(f"{slug} plays the fallback", form == (320, 44100, 2), form)
    status, body = site.request("GET", "/")
    check("the site is served", status == 200 and b"<html" in body, status)

    lines = len(compose("logs", "--no-color", "server", "liquidsoap").splitlines())
    time.sleep(QUIET_SECONDS)
    check("nothing is on air", [c["current"] for c in site.channels()] == [None, None])
    # The health checks of the server alone write a few lines.
    grown = len(compose("logs", "--no-color", "server", "liquidsoap").splitlines()) - lines
    check("the logs stay quiet", grown < QUIET_SECONDS, f"{grown} lines in {QUIET_SECONDS} s")
    check("nothing logs an error", not errors_in_logs(), errors_in_logs()[:5])


def connect_music(site: Site) -> None:
    """Generate the playlists by hand in the running stack, as docs/deployment.md describes."""
    liquidsoap = compose("ps", "--quiet", "liquidsoap")
    started = compose("ps", "--format", "{{.CreatedAt}}", "liquidsoap")
    compose("exec", "server", "python", "-c", f"open('/tmp/rules.json', 'w').write('{RULES}')")
    rules = "UYERADIO_PLAYLIST_RULES_FILE=/tmp/rules.json"
    compose("exec", "--env", rules, "server", "python", "-m", "app.tools.build_playlists")
    wait_for(
        "music on both channels",
        30,
        lambda: (c := site.channels()) and all(channel["current"] for channel in c),
    )
    same = compose("ps", "--quiet", "liquidsoap") == liquidsoap
    same = same and compose("ps", "--format", "{{.CreatedAt}}", "liquidsoap") == started
    check("the new playlists play without a restart of Liquidsoap", same)


def on_air(site: Site) -> dict[str, object]:
    """Return the current track of the tested channel, empty while it is silent."""
    channel = site.channel()
    current = channel["current"] if channel else None
    return current if isinstance(current, dict) else {}


def check_exchange(site: Site) -> None:
    """Send a channel list and a day as uyecast does, and read the plays, also after an outage."""
    channels = json.loads((ROOT / "channels/channels.json").read_text())["channels"]
    [channel] = [item for item in channels if item["slug"] == SLUG]
    channel["tags"] = ["from the broker"]
    body = {"schema": 1, "version": 1, "channels": channels}
    compose("exec", "server", "python", "-c", PUBLISH, "channels", json.dumps(body))
    wait_for(
        "the new channel list",
        20,
        lambda: (c := site.channel()) and c["tags"] == ["from the broker"],
    )
    passed("a channel list from the broker reaches the listeners")

    # An airing belongs to one UTC date.
    start = datetime.now(UTC).replace(microsecond=0) + timedelta(seconds=25)
    end = start + timedelta(seconds=AIRING_SECONDS)
    if end.date() != start.date():
        start = end.replace(hour=0, minute=0, second=0)
        end = start + timedelta(seconds=AIRING_SECONDS)
    title, key, airing_id = "Scheduled track", "spotify:smoke", str(uuid.uuid4())
    track = {"key": key, "title": title, "artists": ["Smoke"], "duration_ms": 30_000}
    airing = {
        "id": airing_id,
        "starts_at": f"{start:%Y-%m-%dT%H:%M:%SZ}",
        "ends_at": f"{end:%Y-%m-%dT%H:%M:%SZ}",
        "start_mode": "hard",
        "programme": {"slug": "smoke", "title": "Smoke"},
        "episode": {"number": 1, "title": "Smoke"},
        "tracks": [track],
    }
    day = {
        "schema": 1,
        "channel_id": channel["id"],
        "slug": SLUG,
        "date": f"{start:%Y-%m-%d}",
        "version": 1,
        "airings": [airing],
    }
    compose("exec", "server", "python", "-c", PUBLISH, f"day.{channel['id']}", json.dumps(day))
    wait_for(
        "the scheduled track on air",
        (start - datetime.now(UTC)).total_seconds() + 20,
        lambda: on_air(site).get("title") == title,
    )
    began = datetime.fromisoformat(str(on_air(site)["started_at"]))
    late = (began - start).total_seconds()
    check("the scheduled track starts on time", abs(late) < 2, f"{late:+.2f} s")

    aired: list[dict[str, object]] = []

    def received(field: str, value: object) -> bool:
        lines = compose("exec", "server", "python", "-c", TAKE_AIRED).splitlines()
        aired.extend(json.loads(line) for line in lines)
        return any(message[field] == value for message in aired)

    wait_for("the play in the air log", 20, lambda: received("airing_id", airing_id))
    [message] = [message for message in aired if message["airing_id"] == airing_id]
    check("the air log names the scheduled track", message["track_key"] == key, message)

    # Later an unconfirmed play may be sent twice.
    ids = [message["id"] for message in aired]
    check("every play arrives once", len(ids) == len(set(ids)), f"{len(ids)} plays")

    compose("stop", "rabbitmq")
    wait_for(
        "music after the airing without the broker",
        AIRING_SECONDS + 60,
        lambda: (c := on_air(site)) and datetime.fromisoformat(str(c["started_at"])) >= end,
    )
    unheard = on_air(site)["play_id"]
    ready = json.loads(compose("exec", "server", "python", "-c", READY))
    check("the server is ready without the broker", ready["status"] == "ok", ready)
    check("it reports the outage", ready["dependencies"]["broker"] == "unavailable")
    check("the stream goes on without the broker", len(site.stream(6)) == 6 * BYTES_PER_SECOND)

    compose("up", "--detach", "--no-recreate", "--wait", "rabbitmq")
    wait_for("the plays of the outage", 60, lambda: received("id", unheard))
    passed("the plays of the outage arrive after it")


def run_checks() -> None:
    """Check the running stack."""
    port = compose("port", "client", "80").strip().rsplit(":", 1)[1]
    site = Site(f"http://127.0.0.1:{port}")

    check_without_music(site)
    connect_music(site)
    form = mp3_format(site.stream(3))
    check("MP3 320 kbit/s, 44.1 kHz, stereo through nginx", form == (320, 44100, 2), form)

    channel = site.next_track(TRACK_SECONDS + 20)
    current = channel["current"]
    assert isinstance(current, dict)
    passed("a track change arrives through the events", current["title"])

    status, _ = site.request("GET", "/api/v1/me")
    check("the profile needs a login", status == 401, status)
    status, _ = site.request("GET", "/auth/login?next=/api/v1/me")
    check("the demo user signs in", status == 200, status)
    status, _ = site.request("POST", "/api/v1/me/tracks", {"play_id": current["play_id"]})
    check("the demo user saves the track", status == 201, status)
    status, body = site.request("GET", "/api/v1/me")
    profile = json.loads(body)
    check(
        "the profile lists it",
        status == 200 and [t["title"] for t in profile["tracks"]] == [current["title"]],
        profile.get("username"),
    )

    for method, path in (("GET", "/internal/tracks"), ("POST", "/internal/tracks")):
        status, _ = site.request(method, path, {} if method == "POST" else None)
        check(f"{method} {path} is unreachable", status == 404, status)
    for path in ("/live", "/ready", "/metrics"):
        status, _ = site.request("GET", path)
        check(f"{path} of the server is unreachable", status == 404, status)
    for path in ("/stream/admin", "/stream/status-json.xsl", "/stream/admin/stats.xsl"):
        status, _ = site.request("GET", path)
        check(f"{path} of Icecast is unreachable", status == 404, status)
    for path in ("/admin/stats.xsl", "/status-json.xsl"):
        _, body = site.request("GET", path)
        check(f"{path} is a page of the client", b"icestats" not in body and b"<html" in body)
    status, _ = site.request("POST", f"/stream/{SLUG}", {})
    check("the stream takes no uploads", status == 405, status)
    published = [
        line for line in compose("ps", "--format", "{{.Service}} {{.Ports}}").splitlines()
        if "->" in line and line.split()[0] not in ("client", "postgres")
    ]  # fmt: skip
    check("server, Icecast and Liquidsoap publish no ports", not published, published)

    check_exchange(site)

    compose("stop", "server")
    status, _ = site.request("GET", "/api/v1/public/channels")
    check("the API is down with the server stopped", status in (502, 504), status)
    check("the stream goes on", len(site.stream(6)) == 6 * BYTES_PER_SECOND)
    restarted = time.time()
    compose("start", "server")
    wait_for(
        "now playing after the start",
        TRACK_SECONDS + 30,
        lambda: (c := site.channel()) and c["current"] and started_at(c) > restarted,
    )
    passed("now playing returns after the server starts")


def main() -> None:
    """Start the stack, check it and remove it."""
    # An interrupted run cleans up too.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    began = time.monotonic()
    try:
        compose("up", "--detach", "--wait", "--wait-timeout", "180")
        run_checks()
    except BaseException:
        print(compose("logs", "--no-color", "--tail", "40"), file=sys.stderr)
        raise
    finally:
        compose("down", "--volumes", "--remove-orphans")
    print(f"\nsmoke test passed in {time.monotonic() - began:.0f} s")


if __name__ == "__main__":
    try:
        main()
    except (AssertionError, RuntimeError, http.client.HTTPException, OSError) as error:
        sys.exit(f"FAILED: {error}")
