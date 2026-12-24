#!/usr/bin/env python3
"""Integration test of the Icecast and Liquidsoap images. Needs Docker, ffmpeg and ffprobe."""
# A command-line script: it prints results and runs fixed commands and local URLs only;
# the compared numbers are durations of the generated tracks.
# ruff: noqa: S310, S603, S607, T201, PLR2004

import http.server
import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path
from typing import Final, override

STREAM_DIR: Final[Path] = Path(__file__).resolve().parent
CHANNELS_FILE: Final[Path] = STREAM_DIR.parent / "channels" / "channels.json"
RUN_ID: Final[str] = f"uyeradio-stream-test-{os.getpid()}"
SECRET: Final[str] = "test-stream-secret"  # noqa: S105
SOURCE_PASSWORD: Final[str] = "test<&>source"  # noqa: S105
ADMIN_PASSWORD: Final[str] = "test-admin"  # noqa: S105
HARDENING: Final[tuple[str, ...]] = (
    "--read-only",
    "--tmpfs=/tmp",
    "--cap-drop=ALL",
    "--security-opt=no-new-privileges",
)
BYTES_PER_SECOND: Final[int] = 40_000
SILENCE_DB: Final[float] = -50
CROSSFADE_CHANNEL: Final[str] = "traumprinz"
PLAIN_CHANNEL: Final[str] = "yurets"

type Report = dict[str, str | float]


def run(*command: str) -> str:
    """Run a command and return its output."""
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"{' '.join(command)}\n{result.stdout}{result.stderr}")
    return result.stdout + result.stderr


def wait_for[T](what: str, timeout: float, condition: Callable[[], T | None]) -> T:
    """Poll until the condition returns a true value."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if value := condition():
            return value
        time.sleep(0.2)
    raise AssertionError(f"timed out after {timeout:.0f} s: {what}")


def passed(what: str, detail: object = "") -> None:
    """Print a passed check."""
    print(f"ok  {what}" + (f" ({detail})" if detail != "" else ""), flush=True)


def check(what: str, condition: bool, detail: object = "") -> None:
    """Print a passed check or fail the test."""
    if not condition:
        raise AssertionError(f"{what}: {detail}")
    passed(what, detail)


class Receiver:
    """Stub of the server webhook that can go down and come back on the same port."""

    def __init__(self) -> None:
        self.reports: list[Report] = []
        self.errors: list[str] = []
        self.port = 0
        self._server: http.server.ThreadingHTTPServer | None = None

    def start(self) -> None:
        """Listen for reports."""
        receiver = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers["Content-Length"]))
                if self.path != "/internal/tracks":
                    receiver.errors.append(f"path {self.path}")
                if self.headers["Authorization"] != f"Bearer {SECRET}":
                    receiver.errors.append("wrong Authorization header")
                receiver.reports.append(json.loads(body))
                self.send_response(204)
                self.end_headers()

            @override
            def log_message(self, format: str, *args: object) -> None:
                pass

        # Docker Desktop forwards to the loopback interface, Linux to the bridge address.
        host = "127.0.0.1" if sys.platform == "darwin" else "0.0.0.0"  # noqa: S104
        self._server = http.server.ThreadingHTTPServer((host, self.port), Handler)
        self.port = self._server.server_port
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def stop(self) -> None:
        """Close the port."""
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    def of(self, channel: str, since: int = 0) -> list[Report]:
        """Return the reports of a channel after the given position."""
        return [report for report in self.reports[since:] if report["channel"] == channel]


def tone(path: Path, frequency: int, seconds: float, **tags: str) -> None:
    """Write a stereo tone."""
    metadata = [part for name, value in tags.items() for part in ("-metadata", f"{name}={value}")]
    source = f"sine=frequency={frequency}:duration={seconds}"
    run(
        "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", source, "-ac", "2", *metadata, str(path)
    )


def id3_tone(path: Path, frequency: int, seconds: float, encoding: str, **frames: str) -> None:
    """Write an MP3 tone with ID3v2.3 frames in an encoding that ffmpeg cannot write."""
    raw = path.with_suffix(".raw.mp3")
    source = f"sine=frequency={frequency}:duration={seconds}"
    flags = ("-ac", "2", "-id3v2_version", "0", "-write_xing", "0")
    run("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", source, *flags, str(raw))

    marker, comment_prefix = (
        (b"\1", b"eng\xff\xfe\0\0") if encoding == "utf-16" else (b"\0", b"eng\0")
    )
    body = b""
    for name, value in frames.items():
        text = marker + (comment_prefix if name == "COMM" else b"") + value.encode(encoding)
        body += name.encode() + struct.pack(">IH", len(text), 0) + text
    size = bytes((len(body) >> shift) & 0x7F for shift in (21, 14, 7, 0))
    path.write_bytes(b"ID3\3\0\0" + size + body + raw.read_bytes())
    raw.unlink()


def make_music(music: Path) -> dict[str, Report]:
    """Create the tracks of the plain channel and return the expected text fields by path."""
    cyrillic = {
        "title": 'Тест "кавычки"',
        "artist": "Исполнитель \\ O'x",
        "album": "Альбом №1",
        "year": "1999",
        "label": "Лейбл",
    }
    frames = dict(zip(("TIT2", "TPE1", "TALB", "TYER", "COMM"), cyrillic.values(), strict=True))
    western = {"title": "Jóga", "artist": "Björk", "album": "", "year": "", "label": ""}
    tags = {name: value for name, value in cyrillic.items() if name not in ("year", "label")}

    id3_tone(music / "cp1251.mp3", 440, 6, "cp1251", **frames)
    id3_tone(music / "utf16.mp3", 495, 6, "utf-16", **frames)
    id3_tone(music / "latin1.mp3", 550, 6, "latin-1", TIT2="Jóga", TPE1="Björk")
    tone(music / "utf8: 'x' $(id) #{1}.flac", 660, 6, **tags, date="1999-02-03", comment="Лейбл")
    (music / "broken.mp3").write_bytes(b"not audio" * 1000)
    tone(music / "after.mp3", 880, 6, title="After", artist="Reload")
    tone(music / "long a.flac", 330, 45, title="Long A", artist="Mix")
    tone(music / "long b.flac", 392, 45, title="Long B", artist="Mix")

    return {
        "/music/cp1251.mp3": {**cyrillic},
        "/music/utf16.mp3": {**cyrillic},
        "/music/latin1.mp3": {**western},
        "/music/utf8: 'x' $(id) #{1}.flac": {**cyrillic},
    }


def write_playlist(playlists: Path, channel: str, *paths: str) -> None:
    """Replace a playlist atomically, as the server does."""
    temporary = playlists / f".{channel}.tmp"
    temporary.write_text("".join(f"{path}\n" for path in paths), encoding="utf-8")
    temporary.chmod(0o644)
    temporary.replace(playlists / f"{channel}.m3u8")


def capture(base_url: str, channel: str, seconds: float, target: Path) -> float:
    """Record a mount and return how long the data after the initial burst took."""
    with urllib.request.urlopen(f"{base_url}/{channel}", timeout=5) as response:
        data = response.read(65_536)
        started = time.monotonic()
        data += response.read(int(seconds * BYTES_PER_SECOND))
    target.write_bytes(data)
    return time.monotonic() - started


def check_audio(name: str, target: Path) -> None:
    """Check the stream format and that it is not silent."""
    entries = "stream=codec_name,sample_rate,channels,bit_rate"
    probe = run("ffprobe", "-v", "error", "-show_entries", entries, "-of", "json", str(target))
    stream = json.loads(probe)["streams"][0]
    found = tuple(str(stream[key]) for key in ("codec_name", "sample_rate", "channels", "bit_rate"))
    check(f"{name}: format", found == ("mp3", "44100", "2", "320000"), " ".join(found))

    volume = run("ffmpeg", "-i", str(target), "-af", "volumedetect", "-f", "null", "-")
    match = re.search(r"mean_volume: (-?[\d.]+) dB", volume)
    level = float(match[1]) if match else -100.0
    check(f"{name}: audible", level > SILENCE_DB, f"{level} dB")


def mounts(base_url: str) -> dict[str, dict[str, object]]:
    """Return the Icecast mounts from the public status endpoint."""
    with urllib.request.urlopen(f"{base_url}/status-json.xsl", timeout=5) as response:
        source = json.load(response)["icestats"].get("source", [])
    # Icecast returns an object instead of a list for a single mount.
    sources = source if isinstance(source, list) else [source]
    return {str(item["listenurl"]).rsplit("/", 1)[1]: item for item in sources}


def start_containers(music: Path, playlists: Path, receiver: Receiver) -> str:
    """Start both images on a private network and return the Icecast URL."""
    run("docker", "network", "create", RUN_ID)
    run(
        *(
            "docker",
            "run",
            "--detach",
            f"--name={RUN_ID}-icecast",
            f"--network={RUN_ID}",
            *HARDENING,
        ),
        *("--network-alias=icecast", "--publish=127.0.0.1::8000"),
        f"--env=UYERADIO_ICECAST_SOURCE_PASSWORD={SOURCE_PASSWORD}",
        f"--env=UYERADIO_ICECAST_ADMIN_PASSWORD={ADMIN_PASSWORD}",
        "uyeradio-icecast:test",
    )
    run(
        *(
            "docker",
            "run",
            "--detach",
            f"--name={RUN_ID}-liquidsoap",
            f"--network={RUN_ID}",
            *HARDENING,
        ),
        "--add-host=host.docker.internal:host-gateway",
        f"--volume={music}:/music:ro",
        f"--volume={playlists}:/playlists:ro",
        f"--volume={CHANNELS_FILE}:/etc/uyeradio/channels.json:ro",
        f"--env=UYERADIO_ICECAST_SOURCE_PASSWORD={SOURCE_PASSWORD}",
        f"--env=UYERADIO_STREAM_SECRET={SECRET}",
        "--env=UYERADIO_TRACK_WEBHOOK_URL="
        f"http://host.docker.internal:{receiver.port}/internal/tracks",
        "uyeradio-liquidsoap:test",
    )
    address = run("docker", "port", f"{RUN_ID}-icecast", "8000").strip()
    return f"http://{address}"


def check_missing_settings() -> None:
    """Check that neither image starts without its secrets."""
    for image in ("icecast", "liquidsoap"):
        command = ("docker", "run", "--rm", f"uyeradio-{image}:test")
        result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=30)
        output = result.stdout + result.stderr
        check(
            f"{image}: refuses to start without secrets",
            result.returncode != 0 and "required" in output,
        )


def check_tags(receiver: Receiver, expected: dict[str, Report]) -> None:
    """Check that every track is reported once per play with intact text."""
    reports = wait_for(
        "all tracks of the plain channel",
        45,
        lambda: found if len(found := receiver.of(PLAIN_CHANNEL)) > len(expected) else None,
    )[: len(expected)]
    check(
        "tracks: one round plays each file once", {str(r["path"]) for r in reports} == set(expected)
    )
    for report in reports:
        fields = {name: report[name] for name in ("title", "artist", "album", "year", "label")}
        path = str(report["path"])
        check(f"tags: {path}", fields == expected[path], json.dumps(fields, ensure_ascii=False))

    starts = [float(report["started_at"]) for report in reports]
    gaps = [round(after - before, 1) for before, after in pairwise(starts)]
    check("tracks: starts follow the track length", all(5.5 < gap < 6.5 for gap in gaps), gaps)
    check("tracks: started_at is the current time", abs(time.time() - starts[-1]) < 30)


def check_crossfade(receiver: Receiver) -> None:
    """Check the repeat of a report and the start of the next track in the crossfade."""

    def next_track() -> list[Report] | None:
        reports = receiver.of(CROSSFADE_CHANNEL)
        return reports if len({report["path"] for report in reports}) > 1 else None

    reports = wait_for("next track of the crossfade channel", 50, next_track)
    first = [report for report in reports if report["path"] == reports[0]["path"]]
    check(
        "repeat: sent once with the same body", len(first) == 2 and first[0] == first[1], len(first)
    )
    gap = float(reports[-1]["started_at"]) - float(reports[0]["started_at"])
    check("crossfade: next track starts 10 s before the end", 34 < gap < 36, f"{gap:.1f} s of 45 s")


def check_container(image: str) -> None:
    """Check the healthcheck result and that the logs contain no secrets."""
    name = f"{RUN_ID}-{image}"
    inspect = ("docker", "inspect", "--format={{.State.Health.Status}}", name)
    wait_for(f"{image} health", 35, lambda: run(*inspect).strip() == "healthy")
    passed(f"{image}: healthy")

    logs = run("docker", "logs", name)
    leaked = [value for value in (SECRET, SOURCE_PASSWORD, ADMIN_PASSWORD) if value in logs]
    check(f"{image}: no secrets in logs", not leaked)


def scenario(work: Path, receiver: Receiver) -> None:
    """Run all checks in order."""
    music, playlists = work / "music", work / "playlists"
    music.mkdir()
    playlists.mkdir()
    expected = make_music(music)
    check_missing_settings()

    write_playlist(playlists, CROSSFADE_CHANNEL, "/music/long a.flac", "/music/long b.flac")
    receiver.start()
    base_url = start_containers(music, playlists, receiver)
    wait_for("both mounts", 30, lambda: len(mounts(base_url)) == 2)
    check("missing playlist: mount is up", not receiver.of(PLAIN_CHANNEL), "nothing reported")

    write_playlist(playlists, PLAIN_CHANNEL, "/music/broken.mp3", "/music/missing.mp3", *expected)
    capture(base_url, CROSSFADE_CHANNEL, 2, work / "stream.mp3")
    check_audio("stream", work / "stream.mp3")
    status = mounts(base_url)[CROSSFADE_CHANNEL]
    title = status.get("title")
    check("icecast: plain artist and title", title in ("Mix - Long A", "Mix - Long B"), title)
    check("icecast: listener statistics", isinstance(status.get("listeners"), int))
    check_tags(receiver, expected)
    check_crossfade(receiver)

    receiver.stop()
    position = len(receiver.reports)
    elapsed = capture(base_url, PLAIN_CHANNEL, 8, work / "down.mp3")
    check("receiver down: stream keeps its pace", elapsed < 9, f"8 s of audio in {elapsed:.1f} s")
    receiver.start()
    wait_for("report after the receiver is back", 10, lambda: receiver.of(PLAIN_CHANNEL, position))
    passed("receiver up: reports again")

    write_playlist(playlists, PLAIN_CHANNEL, "/music/after.mp3")
    wait_for("reloaded playlist", 15, lambda: receiver.of(PLAIN_CHANNEL)[-1]["title"] == "After")
    passed("playlist: reloaded after a change")

    write_playlist(playlists, PLAIN_CHANNEL)
    wait_for("fallback", 15, lambda: mounts(base_url)[PLAIN_CHANNEL].get("title") == "uyeradio")
    position = len(receiver.reports)
    capture(base_url, PLAIN_CHANNEL, 3, work / "fallback.mp3")
    check_audio("fallback", work / "fallback.mp3")
    check("fallback: nothing reported", not receiver.of(PLAIN_CHANNEL, position))
    write_playlist(playlists, PLAIN_CHANNEL, "/music/after.mp3")
    wait_for("music after the fallback", 10, lambda: receiver.of(PLAIN_CHANNEL, position))
    passed("fallback: music is back")

    check("webhook: path and secret", not receiver.errors, receiver.errors or "")
    for image in ("icecast", "liquidsoap"):
        check_container(image)


def clean_up(work: Path, receiver: Receiver) -> None:
    """Remove everything the test created except the images."""
    receiver.stop()
    names = (f"{RUN_ID}-liquidsoap", f"{RUN_ID}-icecast")
    subprocess.run(("docker", "rm", "--force", *names), capture_output=True, check=False)
    subprocess.run(("docker", "network", "rm", RUN_ID), capture_output=True, check=False)
    shutil.rmtree(work, ignore_errors=True)


def main() -> int:
    """Build the images, run the scenario and clean up."""
    for image in ("icecast", "liquidsoap"):
        run("docker", "build", f"--tag=uyeradio-{image}:test", str(STREAM_DIR / image))
    run("docker", "run", "--rm", "uyeradio-liquidsoap:test", "--check", "/app/radio.liq")
    print("ok  images build, liquidsoap --check passes", flush=True)

    signal.signal(signal.SIGTERM, signal.default_int_handler)
    work = Path(tempfile.mkdtemp(prefix="uyeradio-stream-")).resolve()
    work.chmod(0o755)
    receiver = Receiver()
    started = time.monotonic()
    try:
        scenario(work, receiver)
    except (AssertionError, RuntimeError, OSError) as error:
        print(f"FAIL {error}", file=sys.stderr)
        for image in ("icecast", "liquidsoap"):
            logs = ("docker", "logs", "--tail=60", f"{RUN_ID}-{image}")
            subprocess.run(logs, stdout=sys.stderr, check=False)
        print(json.dumps(receiver.reports, ensure_ascii=False, indent=1), file=sys.stderr)
        return 1
    finally:
        clean_up(work, receiver)
    print(f"All checks passed in {time.monotonic() - started:.0f} s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
