#!/usr/bin/env python3
"""Integration test of the Icecast and Liquidsoap images. Needs Docker, ffmpeg and ffprobe."""
# A command-line script: it prints results and runs fixed commands and local URLs only;
# the compared numbers are durations of the generated tracks.
# ruff: noqa: S310, S603, S607, T201, PLR2004

import http.server
import json
import math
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
from array import array
from bisect import bisect_left
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import groupby, pairwise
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

# The schedule tests play tones and tell the tracks apart by frequency. Times are seconds after
# the start of the timeline of a channel.
SCHEDULE_CHANNELS: Final[Mapping[str, bool]] = {
    "schedule-plain": False,
    "schedule-crossfade": True,
    "schedule-edit": False,
    "schedule-broken": False,
    "schedule-join": False,
}
ROTATION_TONE: Final[int] = 300
START_TOLERANCE: Final[float] = 0.5
FADE_IN: Final[float] = 7
JOIN_TRACK_SECONDS: Final[int] = 15
ANALYSIS_STEP: Final[float] = 0.05
ANALYSIS_RATE: Final[int] = 8_000
# Peak of the ffmpeg sine source in 16-bit samples, after its conversion to stereo.
TONE_PEAK: Final[float] = 4_096 * math.sqrt(0.5)

# In 16-bit samples above 5 kHz; the noise has 530, tones have less than 1.
NOISE_LEVEL: Final[int] = 150

type Report = dict[str, str | float | None]


@dataclass(frozen=True)
class Item:
    """A scheduled track: a tone, or a file that does not play."""

    frequency: int
    seconds: float
    play: float | None = None
    path: str = ""

    def as_json(self, key: str) -> dict[str, object]:
        """Return the track as the server writes it."""
        return {
            "key": key,
            "path": self.path or f"/music/schedule/{self.frequency}-{self.seconds:g}.flac",
            "duration": self.seconds,
            "play": self.play,
            "title": f'Tone "{self.frequency}" \\ №1',
            "artist": f"Channel, {key}: #{{1}}",
        }


@dataclass(frozen=True)
class Airing:
    """An airing with its start and end on the timeline."""

    name: str
    start: float
    end: float
    hard: bool
    items: tuple[Item, ...]

    def as_json(self, origin: float) -> dict[str, object]:
        """Return the airing as the server writes it."""
        tracks = [item.as_json(f"{self.name}:{n}") for n, item in enumerate(self.items)]
        start, end = origin + self.start, origin + self.end
        return {"id": self.name, "start": start, "end": end, "hard": self.hard, "tracks": tracks}


BROKEN: Final[Item] = Item(0, 30, path="/music/broken.mp3")
MISSING: Final[Item] = Item(0, 30, path="/music/missing.flac")

PLAIN_DAY: Final[tuple[Airing, ...]] = (
    Airing("p1", 0, 11, hard=False, items=(Item(500, 7), Item(600, 7), Item(700, 7))),
    Airing("p2", 11, 22, hard=False, items=(Item(800, 12, play=5),)),
    Airing("p3", 22, 32, hard=True, items=(Item(900, 30),)),
    Airing("p4", 32, 43, hard=True, items=(Item(1000, 8),)),
)
CROSSFADE_DAY: Final[tuple[Airing, ...]] = (
    Airing("x1", 0, 8, hard=False, items=(Item(500, 20),)),
    Airing("x2", 8, 22, hard=False, items=(Item(600, 16), Item(700, 7))),
    Airing("x3", 22, 33, hard=True, items=(Item(800, 30),)),
    Airing("x4", 33, 47, hard=True, items=(Item(900, 11),)),
    Airing("x5", 47, 90, hard=True, items=(Item(1000, 30),)),
)
EDIT_DAY: Final[tuple[Airing, ...]] = (
    Airing("e1", 0, 10, hard=False, items=(Item(500, 14),)),
    Airing("e2", 10, 60, hard=False, items=(Item(600, 7), Item(700, 7))),
)
EDITED_DAY: Final[tuple[Airing, ...]] = (
    EDIT_DAY[0],
    Airing("e2", 10, 60, hard=False, items=(Item(900, 7), Item(700, 7))),
)
BROKEN_DAY: Final[tuple[Airing, ...]] = (
    Airing("b1", 0, 15, hard=True, items=(BROKEN, MISSING, Item(500, 7))),
    Airing("b2", 15, 60, hard=True, items=(BROKEN, MISSING)),
)
# The airings of the recorded channels and how long to record them.
TIMELINES: Final[Mapping[str, tuple[tuple[Airing, ...], float]]] = {
    "schedule-crossfade": (CROSSFADE_DAY, 50),
    "schedule-plain": (PLAIN_DAY, 47),
    "schedule-edit": (EDIT_DAY, 24),
    "schedule-broken": (BROKEN_DAY, 18),
}
JOIN_ITEMS: Final[tuple[Item, ...]] = (Item(500, JOIN_TRACK_SECONDS),) * 60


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

    def plays(self, channel: str, since: float = 0) -> list[Report]:
        """Return one report per track started on a channel after the given time."""
        reports = [report for report in self.of(channel) if started_at(report) > since]
        return [next(group) for _, group in groupby(reports, key=started_at)]


def started_at(report: Report) -> float:
    """Return the start of the reported track."""
    return float(report["started_at"] or 0)


class Recording:
    """A recording of a mount in the background that knows when each byte arrived."""

    def __init__(self, base_url: str, channel: str, until: float) -> None:
        self.data = b""
        self.arrivals: list[tuple[int, float]] = []
        self._thread = threading.Thread(target=self._record, args=(base_url, channel, until))
        self._thread.start()

    def _record(self, base_url: str, channel: str, until: float) -> None:
        with urllib.request.urlopen(f"{base_url}/{channel}", timeout=5) as response:
            while time.time() < until and (chunk := response.read1(4_096)):
                self.data += chunk
                self.arrivals.append((len(self.data), time.time()))

    def analyze(self, target: Path, origin: float) -> Sound:
        """Wait for the end and measure the sound against the timeline."""
        self._thread.join()
        target.write_bytes(self.data)

        # The bit rate is constant, so a position in the sound is a position in the data.
        moments = []
        arrivals = iter(self.arrivals)
        size, moment = next(arrivals)
        for position in range(0, len(self.data), int(ANALYSIS_STEP * BYTES_PER_SECOND)):
            while size < position:
                size, moment = next(arrivals)
            moments.append(moment - origin)
        return Sound(target, moments)


class Sound:
    """Levels of the tones and the noise of a recording, relative to the originals.

    `moments` holds the time when every analysis step arrived.
    """

    def __init__(self, target: Path, moments: Sequence[float]) -> None:
        self._moments = moments
        self._samples = decode(target, ANALYSIS_RATE, "anull")
        high = decode(target, 44_100, "highpass=f=5000,highpass=f=5000")
        step = int(44_100 * ANALYSIS_STEP)
        self._noise = [
            math.sqrt(math.sumprod(part, part) / step)
            for part in (high[i : i + step] for i in range(0, len(high) - step, step))
        ]

    def tone(self, frequency: int) -> list[float]:
        """Return the level of a tone at every step; 1 is its full level."""
        step, size = int(ANALYSIS_RATE * ANALYSIS_STEP), int(ANALYSIS_RATE * ANALYSIS_STEP * 2)
        window = [1 - math.cos(2 * math.pi * i / size) for i in range(size)]
        angles = [2 * math.pi * frequency * i / ANALYSIS_RATE for i in range(size)]
        real = [w * math.cos(a) for w, a in zip(window, angles, strict=True)]
        imaginary = [w * math.sin(a) for w, a in zip(window, angles, strict=True)]
        levels = []
        for i in range(0, len(self._samples) - size, step):
            part = self._samples[i : i + size]
            level = math.hypot(math.sumprod(part, real), math.sumprod(part, imaginary))
            levels.append(level * 2 / size / TONE_PEAK)
        return levels

    def tone_start(self, frequency: int, after: float = -10, level: float = 0.02) -> float:
        """Return when a tone reaches a level and stays there."""
        levels = self.tone(frequency)
        for i in range(self._index(after), len(levels) - 4):
            if min(levels[i : i + 4]) > level:
                return self._moments[i + 1]
        return math.inf

    def lag(self, moment: float) -> float:
        """Return how far the stream ran behind the clock, which happens on a busy host."""
        ideal = min(late - i * ANALYSIS_STEP for i, late in enumerate(self._moments))
        i = min(self._index(moment), len(self._moments) - 1)
        return self._moments[i] - i * ANALYSIS_STEP - ideal

    def tone_level(self, frequency: int, start: float, end: float) -> float:
        """Return the mean level of a tone in a part of the timeline."""
        part = self.tone(frequency)[self._index(start) : self._index(end)]
        return sum(part) / len(part)

    def noise_level(self, start: float, end: float) -> float:
        """Return the mean level above 5 kHz in a part of the timeline, in 16-bit samples."""
        part = self._noise[self._index(start) : self._index(end)]
        return sum(part) / len(part)

    def _index(self, moment: float) -> int:
        return bisect_left(self._moments, moment)


def decode(target: Path, rate: int, audio_filter: str) -> array[int]:
    """Decode a file to 16-bit mono samples."""
    output = ("-af", audio_filter, "-ac", "1", "-ar", str(rate), "-f", "s16le", "-")
    command = ("ffmpeg", "-v", "error", "-i", str(target), *output)
    return array("h", subprocess.run(command, capture_output=True, check=True).stdout)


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


def make_schedule_music(music: Path) -> None:
    """Create the tones of the schedule tests."""
    (music / "schedule").mkdir()
    days = (PLAIN_DAY, CROSSFADE_DAY, EDIT_DAY, EDITED_DAY, BROKEN_DAY)
    items = {item for day in days for airing in day for item in airing.items if not item.path}
    names = {(item.frequency, item.seconds) for item in (*items, *JOIN_ITEMS)}
    names.add((ROTATION_TONE, 120))
    with ThreadPoolExecutor() as pool:
        for frequency, seconds in names:
            path = music / "schedule" / f"{frequency}-{seconds:g}.flac"
            tags = {"title": "Wrong", "artist": "Wrong", "album": "Tones"}
            pool.submit(tone, path, frequency, seconds, **tags)


def replace_file(path: Path, text: str) -> None:
    """Replace a file atomically, as the server does."""
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.chmod(0o644)
    temporary.replace(path)


def write_schedule(playlists: Path, channel: str, airings: Iterable[Airing], origin: float) -> None:
    """Replace a schedule file."""
    schedule = {"airings": [airing.as_json(origin) for airing in airings]}
    replace_file(playlists / f"{channel}.schedule.json", json.dumps(schedule, ensure_ascii=False))


def write_playlist(playlists: Path, channel: str, *paths: str) -> None:
    """Replace a playlist atomically, as the server does."""
    replace_file(playlists / f"{channel}.m3u8", "".join(f"{path}\n" for path in paths))


def write_channels(target: Path) -> int:
    """Add the channels of the schedule tests to the real list and return the total."""
    channels = json.loads(CHANNELS_FILE.read_text(encoding="utf-8"))["channels"]
    channels += [{"slug": slug, "crossfade": mixed} for slug, mixed in SCHEDULE_CHANNELS.items()]
    replace_file(target, json.dumps({"channels": channels}))
    return len(channels)


def check_channel_list(work: Path, base_url: str) -> None:
    """Check that Liquidsoap follows the generated channel list and restarts itself only for it."""
    generated = work / "playlists" / "channels.json"
    channels = json.loads((work / "channels.json").read_text(encoding="utf-8"))["channels"]
    before = set(mounts(base_url))

    def restarts() -> int:
        return run("docker", "logs", f"{RUN_ID}-liquidsoap").count("The channel list changed")

    # Two checks of the file fit in between.
    replace_file(generated, '{"channels": [')
    time.sleep(12)
    same = [channel | {"tags": ["new"]} for channel in reversed(channels)]
    replace_file(generated, json.dumps({"channels": same}))
    time.sleep(12)
    check("channel list: an unusable list and new tags change nothing", restarts() == 0)

    inspect = ("docker", "inspect", "--format={{.State.StartedAt}}", f"{RUN_ID}-liquidsoap")
    started = run(*inspect)
    kept = [channel for channel in channels if channel["slug"] != PLAIN_CHANNEL]
    replace_file(
        generated, json.dumps({"channels": [*kept, {"slug": "added", "crossfade": False}]})
    )
    expected = before - {PLAIN_CHANNEL} | {"added"}
    wait_for("mounts of the new channel list", 45, lambda: set(mounts(base_url)) == expected)
    passed("channel list: a channel is added and another removed")
    check("channel list: the restart keeps the container", run(*inspect) == started)
    capture(base_url, "added", 2, work / "added.mp3")
    check_audio("added channel", work / "added.mp3")
    time.sleep(6)
    check("channel list: one restart is enough", restarts() == 1, restarts())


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


def start_containers(work: Path, receiver: Receiver) -> str:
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
        f"--volume={work / 'music'}:/music:ro",
        f"--volume={work / 'playlists'}:/playlists:ro",
        f"--volume={work / 'channels.json'}:/etc/uyeradio/channels.json:ro",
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

    starts = [started_at(report) for report in reports]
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
    gap = started_at(reports[-1]) - started_at(reports[0])
    # On a busy host the first report comes up to a few seconds late, while the mix is buffered.
    check("crossfade: next track starts 10 s before the end", 31 < gap < 37, f"{gap:.1f} s of 45 s")


def check_container(image: str) -> None:
    """Check the healthcheck result and that the logs contain no secrets."""
    name = f"{RUN_ID}-{image}"
    inspect = ("docker", "inspect", "--format={{.State.Health.Status}}", name)
    wait_for(f"{image} health", 35, lambda: run(*inspect).strip() == "healthy")
    passed(f"{image}: healthy")

    logs = run("docker", "logs", name)
    leaked = [value for value in (SECRET, SOURCE_PASSWORD, ADMIN_PASSWORD) if value in logs]
    check(f"{image}: no secrets in logs", not leaked)


class ScheduleTest:
    """Timelines of airings that play at the same time, each on its own channel."""

    def __init__(self, work: Path, receiver: Receiver) -> None:
        self._work = work
        self._playlists = work / "playlists"
        self._receiver = receiver
        self._origins: dict[str, float] = {}
        self._recordings: dict[str, Recording] = {}

        # This airing is already on when Liquidsoap starts.
        self._join_start = time.time() - 2.5 * JOIN_TRACK_SECONDS
        join = Airing("j1", 0, len(JOIN_ITEMS) * JOIN_TRACK_SECONDS, hard=False, items=JOIN_ITEMS)
        write_schedule(self._playlists, "schedule-join", (join,), self._join_start)

        for channel in SCHEDULE_CHANNELS:
            write_playlist(self._playlists, channel, f"/music/schedule/{ROTATION_TONE}-120.flac")
        replace_file(self._playlists / "schedule-broken.schedule.json", '{"airings": [')

    def start(self, base_url: str) -> None:
        """Write the schedules shortly before their start and begin the recordings."""
        report = wait_for(
            "rotation beside an invalid schedule",
            10,
            lambda: next(iter(self._receiver.of("schedule-broken")), None),
        )
        unscheduled = report["airing_id"] is None and report["track_key"] is None
        check("schedule: an invalid file leaves the rotation on", unscheduled)

        # Channels share one CPU core, so their airings start at different times.
        first = time.time() + 10
        for n, (channel, (day, seconds)) in enumerate(TIMELINES.items()):
            origin = self._origins[channel] = first + 3 * n
            write_schedule(self._playlists, channel, day, origin)
            self._recordings[channel] = Recording(base_url, channel, origin + seconds)

        # The next track is prepared by then.
        origin = self._origins["schedule-edit"]
        timer = threading.Timer(
            origin + 1 - time.time(),
            write_schedule,
            (self._playlists, "schedule-edit", EDITED_DAY, origin),
        )
        timer.daemon = True
        timer.start()

    def check_all(self) -> None:
        """Wait for the end of the timelines and check them."""
        sounds = {
            channel: recording.analyze(self._work / f"{channel}.mp3", self._origins[channel])
            for channel, recording in self._recordings.items()
        }
        self._check_plain(sounds["schedule-plain"])
        self._check_crossfade(sounds["schedule-crossfade"])
        self._check_edit(sounds["schedule-edit"])
        self._check_broken(sounds["schedule-broken"])
        self._check_join("starting in the middle of an airing", self._join_start)

    def check_restart(self) -> None:
        """Restart Liquidsoap during an airing."""
        restarted = time.time()
        run("docker", "restart", "--timeout=5", f"{RUN_ID}-liquidsoap")
        self._check_join("restart in the middle of an airing", restarted)

    def _check_plain(self, sound: Sound) -> None:
        name = "schedule"
        tracks = {500: 0, 600: 7, 800: 14, 900: 22, 1000: 32}
        self._check_starts(name, sound, tracks)
        keys = ("p1:0", "p1:1", "p2:0", "p3:0", "p4:0", None)
        self._check_reports(name, "schedule-plain", keys, (*tracks.values(), 43))
        self._check_silent(name, sound, 700)
        noise = [sound.noise_level(a, b) for a, b in ((20, 20.8), (41, 42.5))]
        music = sound.noise_level(1, 13)
        check(
            "schedule: noise after a short list",
            min(noise) > NOISE_LEVEL and music < 30,
            rounded(*noise, music),
        )
        levels = [sound.tone_level(900, a, b) for a, b in ((27, 28.5), (30.2, 30.8), (31.7, 31.9))]
        faded = levels[0] > 0.9 and 0.2 < levels[1] < 0.8 and levels[2] < 0.15
        check("schedule: fade before an exact start", faded, rounded(*levels))
        returned = sound.tone_start(ROTATION_TONE, after=42)
        check(
            "schedule: rotation after the last airing", abs(returned - 43) < 0.7, rounded(returned)
        )

    def _check_crossfade(self, sound: Sound) -> None:
        name = "schedule with crossfade"
        tracks = {500: 0, 600: 10, 800: 22, 900: 33, 1000: 47}
        self._check_starts(name, sound, tracks, mixed=(600, 900))
        keys = ("x1:0", "x2:0", "x3:0", "x4:0", "x5:0")
        self._check_reports(name, "schedule-crossfade", keys, tuple(tracks.values()))
        self._check_silent(name, sound, 700)
        mix = [sound.tone_level(800, 34, 36), sound.tone_level(900, 35.5, 37.5)]
        check(f"{name}: a hard start mixes with the track on air", min(mix) > 0.3, rounded(*mix))
        tail = [sound.tone_level(600, 18, 18.8), sound.tone_level(600, 21.7, 21.9)]
        check(f"{name}: the end of a list fades", tail[0] > 0.9 and tail[1] < 0.15, rounded(*tail))
        noise = sound.noise_level(44.5, 45.5)
        check(f"{name}: noise after a short list", noise > NOISE_LEVEL, rounded(noise))
        edge = sound.tone_level(1000, 47.3, 48)
        check(f"{name}: full level after the noise", edge > 0.9, rounded(edge))

    def _check_edit(self, sound: Sound) -> None:
        name = "schedule edit after the prefetch"
        self._check_starts(name, sound, {500: 0, 900: 14, 700: 21})
        self._check_silent(name, sound, 600)

    def _check_broken(self, sound: Sound) -> None:
        name = "schedule with broken files"
        self._check_starts(name, sound, {500: 0})
        noise = sound.noise_level(8, 11)
        check(f"{name}: noise after the last playable track", noise > NOISE_LEVEL, rounded(noise))
        returned = sound.tone_start(ROTATION_TONE, after=14)
        check(f"{name}: rotation when no track plays", 14.5 < returned < 16, rounded(returned))

    def _check_starts(
        self,
        name: str,
        sound: Sound,
        tracks: Mapping[int, float],
        mixed: Sequence[int] = (),
    ) -> None:
        errors, lags = [], []
        for frequency, start in tracks.items():
            # The fade-in of a mixed track is silent at first, but passes half the level in its
            # middle.
            heard = sound.tone_start(frequency, level=0.5 if frequency in mixed else 0.02)
            errors.append(heard - start - (FADE_IN / 2 if frequency in mixed else 0))
            lags.append(sound.lag(heard))

        # A start made in time still arrives late when the whole stream lags.
        late = [error - lag for error, lag in zip(errors, lags, strict=True)]
        exact = min(errors) > -START_TOLERANCE and max(late) < START_TOLERANCE
        detail = f"errors {rounded(*errors)} s, stream lag up to {rounded(max(lags))} s"
        check(f"{name}: starts heard in the audio", exact, detail)

    def _check_silent(self, name: str, sound: Sound, frequency: int) -> None:
        start = sound.tone_start(frequency)
        check(f"{name}: a dropped track is not heard", start == math.inf, rounded(start))

    def _check_reports(
        self,
        name: str,
        channel: str,
        keys: Sequence[str | None],
        starts: Sequence[float],
    ) -> None:
        origin = self._origins[channel]
        plays = self._receiver.plays(channel, origin - 1)
        found = tuple(play["track_key"] for play in plays)
        check(f"{name}: tracks reported once, in order", found == tuple(keys), found)
        found_starts = [started_at(play) - origin for play in plays]
        errors = [found - start for found, start in zip(found_starts, starts, strict=True)]
        check(
            f"{name}: reported starts",
            max(map(abs, errors)) < START_TOLERANCE,
            f"errors {rounded(*errors)} s",
        )

        for play, key in zip(plays, keys, strict=True):
            airing = key.split(":")[0] if key else None
            right = play["airing_id"] == airing and play["album"] == "Tones"
            if key:
                frequency = Path(str(play["path"])).name.split("-")[0]
                right = right and play["title"] == f'Tone "{frequency}" \\ №1'
                right = right and play["artist"] == f"Channel, {key}: #{{1}}"
            if not right:
                raise AssertionError(f"{name}: wrong report {play}")

    def _check_join(self, what: str, since: float) -> None:
        def two_plays() -> list[Report] | None:
            plays = self._receiver.plays("schedule-join", since)
            return plays if len(plays) > 1 else None

        first, second = wait_for(what, 2 * JOIN_TRACK_SECONDS + 15, two_plays)[:2]
        # The first track is joined in the middle, so the next one starts on the grid, except for
        # the delay that the stream catches up with after its start.
        index = int((started_at(first) - self._join_start) // JOIN_TRACK_SECONDS)
        found = (first["track_key"], second["track_key"])
        check(f"schedule, {what}: tracks", found == (f"j1:{index}", f"j1:{index + 1}"), found)
        error = started_at(second) - self._join_start - (index + 1) * JOIN_TRACK_SECONDS
        check(f"schedule, {what}: next start", abs(error) < 2.5, f"error {error:.2f} s")


def rounded(*values: float) -> str:
    """Format measured values."""
    return ", ".join(f"{value:.2f}" for value in values)


def scenario(work: Path, receiver: Receiver) -> None:
    """Run all checks in order."""
    music, playlists = work / "music", work / "playlists"
    music.mkdir()
    playlists.mkdir()
    expected = make_music(music)
    make_schedule_music(music)
    count = write_channels(work / "channels.json")
    check_missing_settings()

    write_playlist(playlists, CROSSFADE_CHANNEL, "/music/long a.flac", "/music/long b.flac")
    receiver.start()
    schedule = ScheduleTest(work, receiver)
    base_url = start_containers(work, receiver)
    wait_for("all mounts", 30, lambda: len(mounts(base_url)) == count)
    check("missing playlist: mount is up", not receiver.of(PLAIN_CHANNEL), "nothing reported")

    write_playlist(playlists, PLAIN_CHANNEL, "/music/broken.mp3", "/music/missing.mp3", *expected)
    schedule.start(base_url)
    capture(base_url, CROSSFADE_CHANNEL, 2, work / "stream.mp3")
    check_audio("stream", work / "stream.mp3")
    status = mounts(base_url)[CROSSFADE_CHANNEL]
    title = status.get("title")
    check("icecast: plain artist and title", title in ("Mix - Long A", "Mix - Long B"), title)
    check("icecast: listener statistics", isinstance(status.get("listeners"), int))
    check_tags(receiver, expected)
    check_crossfade(receiver)
    schedule.check_all()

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
    schedule.check_restart()
    check_channel_list(work, base_url)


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
