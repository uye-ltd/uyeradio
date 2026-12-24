import asyncio
import signal
import threading
from types import FrameType

from app.infra.signals import on_shutdown_signal


async def test_the_callback_runs_before_the_previous_handler_is_honoured() -> None:
    received: list[int] = []
    called = asyncio.Event()

    def previous(number: int, _: FrameType | None) -> None:
        received.append(number)

    original = signal.signal(signal.SIGTERM, previous)
    try:
        with on_shutdown_signal(called.set):
            signal.raise_signal(signal.SIGTERM)
            await asyncio.wait_for(called.wait(), 5)

        assert signal.getsignal(signal.SIGTERM) is previous
    finally:
        signal.signal(signal.SIGTERM, original)
    assert received == [signal.SIGTERM]


async def test_an_ignored_signal_stays_harmless() -> None:
    called = asyncio.Event()
    original = signal.signal(signal.SIGTERM, signal.SIG_IGN)
    try:
        with on_shutdown_signal(called.set):
            signal.raise_signal(signal.SIGTERM)
            await asyncio.wait_for(called.wait(), 5)
    finally:
        signal.signal(signal.SIGTERM, original)


def test_other_threads_install_nothing() -> None:
    before = signal.getsignal(signal.SIGTERM)
    seen: list[object] = []

    async def run() -> None:
        with on_shutdown_signal(lambda: None):
            seen.append(signal.getsignal(signal.SIGTERM))

    thread = threading.Thread(target=lambda: asyncio.run(run()))
    thread.start()
    thread.join()

    assert seen == [before]
