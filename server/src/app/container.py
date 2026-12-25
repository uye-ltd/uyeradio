import asyncio
import contextvars
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final, final

import structlog

from app.config import Settings
from app.core.metrics import (
    AIR_LOG_PENDING,
    BROKER_CONNECTED,
    CHANNEL_LISTENERS,
    CHANNEL_TRACK_AGE,
    CHANNEL_UP,
    ICECAST_UP,
    PLAYLIST_BUILT,
    SCHEDULE_END,
    SSE_CONNECTIONS,
)
from app.infra.avatars import AvatarLibrary
from app.infra.channels import load_channels
from app.infra.covers import FileCoverStore, MusicDirectory
from app.infra.db import Database
from app.infra.icecast import IcecastStatus, open_icecast
from app.infra.keycloak import open_keycloak
from app.infra.playlists import Outcome, build_playlists
from app.infra.playout import PlaylistsDirectory
from app.infra.rabbitmq import RabbitBroker
from app.infra.repositories import SqlRepositories
from app.infra.scheduler import Job, Scheduler, utc_now
from app.infra.signals import on_shutdown_signal
from app.infra.track_files import DemoTracks
from app.services.accounts import Accounts
from app.services.air_log import Publisher, publish_plays
from app.services.broadcast import Broadcast
from app.services.identity import IdentityVerifier
from app.services.radio import Radio

PLAYOUT_REFRESH_SECONDS: Final[float] = 300.0

logger = structlog.get_logger()


@final
@dataclass(frozen=True)
class AppContainer:
    """Hold the resources owned by one application."""

    settings: Settings
    database: Database
    radio: Radio
    broadcast: Broadcast
    accounts: Accounts
    covers: FileCoverStore

    # None without Keycloak: no access token is accepted.
    identities: IdentityVerifier | None

    # None without a broker URL: nothing is exchanged with uyecast.
    broker: RabbitBroker | None

    # None when the status URL is unset.
    icecast: IcecastStatus | None


async def refresh_metrics(container: AppContainer) -> None:
    """Bring the gauges up to date before a scrape."""
    radio = container.radio
    SSE_CONNECTIONS.set(radio.listeners)
    SCHEDULE_END.clear()
    for slug, end in container.broadcast.schedule_ends.items():
        SCHEDULE_END.labels(channel=slug).set(end)

    if container.icecast is not None:
        mounts = await container.icecast.mounts()
        ICECAST_UP.set(mounts is not None)

        # Channels that are gone lose their values.
        CHANNEL_UP.clear()
        CHANNEL_LISTENERS.clear()
        for channel in radio.channels:
            CHANNEL_UP.labels(channel=channel.slug).set(channel.slug in (mounts or {}))
            CHANNEL_LISTENERS.labels(channel=channel.slug).set((mounts or {}).get(channel.slug, 0))

    if await container.database.check():
        now = datetime.now(UTC)
        AIR_LOG_PENDING.set(await radio.unpublished())
        states = await radio.states()
        CHANNEL_TRACK_AGE.clear()
        for state in states:
            if state.plays:
                age = (now - state.plays[0].started_at).total_seconds()
                CHANNEL_TRACK_AGE.labels(channel=state.channel.slug).set(age)


def jobs(settings: Settings, radio: Radio, broadcast: Broadcast) -> list[Job]:
    """Return the jobs of the daily run."""
    retention = timedelta(days=settings.play_retention_days)

    async def cleanup() -> None:
        await radio.cleanup(utc_now(), retention)

    scheduled = [Job("cleanup", cleanup), Job("schedule_cleanup", broadcast.cleanup)]
    rules = settings.playlist_rules_file
    if rules is not None:

        async def playlists() -> None:
            slugs = [channel.slug for channel in radio.channels]
            outcomes: Mapping[str, Outcome] = dict.fromkeys(slugs, "failed")
            try:
                outcomes = await asyncio.to_thread(
                    build_playlists,
                    rules,
                    slugs,
                    settings.music_dir,
                    settings.playlists_dir,
                )
            finally:
                PLAYLIST_BUILT.clear()
                for slug in outcomes.keys() & set(slugs):
                    PLAYLIST_BUILT.labels(channel=slug).set(outcomes[slug] != "failed")

        scheduled.append(Job("playlists", playlists))
    return scheduled


async def update_playout(broadcast: Broadcast) -> None:
    """Refresh what liquidsoap plays; after a failure it goes on with the files it has."""
    try:
        await broadcast.refresh()
    except Exception:
        logger.exception("playout_not_updated")


async def keep_playout_fresh(broadcast: Broadcast) -> None:
    """Refresh now and then: for failed writes, changed audio files, and airings that ended."""
    while True:
        await asyncio.sleep(PLAYOUT_REFRESH_SECONDS)
        await update_playout(broadcast)


def open_broker(
    settings: Settings,
    broadcast: Broadcast,
    unit_of_work: Callable[[], SqlRepositories],
) -> RabbitBroker | None:
    """Create the broker client, or report that there is none to talk to."""
    BROKER_CONNECTED.set(0)
    if settings.broker.url is None:
        logger.info("broker_disabled")
        return None

    async def publish(publisher: Publisher) -> int:
        return await publish_plays(unit_of_work, publisher, utc_now)

    return RabbitBroker(settings.broker.url.get_secret_value(), broadcast.apply, publish)


async def cancel(task: asyncio.Task[None]) -> None:
    """Stop a background task and wait for it."""
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


@asynccontextmanager
async def open_container(settings: Settings) -> AsyncIterator[AppContainer]:
    """Open the application's resources; close them in reverse order."""
    channels = load_channels(
        settings.channels_file,
        required=settings.environment == "production",
    )

    async with AsyncExitStack() as stack:
        database = Database(settings.database)
        stack.push_async_callback(database.close)
        await database.open()

        def unit_of_work() -> SqlRepositories:
            return SqlRepositories(database.sessions)

        covers = FileCoverStore(settings.data_dir / "covers")
        radio = Radio(channels, unit_of_work, MusicDirectory(settings.music_dir), covers)
        broadcast = Broadcast(
            radio,
            unit_of_work,
            PlaylistsDirectory(settings.playlists_dir),
            DemoTracks(settings.demo_audio_dir),
            utc_now,
        )
        await update_playout(broadcast)
        accounts = Accounts(unit_of_work, AvatarLibrary(settings.data_dir / "avatars" / "library"))

        identities: IdentityVerifier | None = None
        if settings.keycloak is not None:
            identities = await stack.enter_async_context(open_keycloak(settings.keycloak))
        icecast: IcecastStatus | None = None
        if settings.icecast_status_url is not None:
            icecast = await stack.enter_async_context(open_icecast(settings.icecast_status_url))

        if settings.schedule.enabled:
            scheduler = Scheduler(
                jobs(settings, radio, broadcast), daily_at=settings.schedule.daily_at
            )
            stack.push_async_callback(scheduler.aclose)
            scheduler.start()

        # A fresh context, as for the scheduler.
        for name, work in (("silence", radio.watch()), ("playout", keep_playout_fresh(broadcast))):
            task = asyncio.create_task(work, name=name, context=contextvars.Context())
            stack.push_async_callback(cancel, task)

        broker = open_broker(settings, broadcast, unit_of_work)
        if broker is not None:
            stack.push_async_callback(broker.aclose)
            broker.start()

        with on_shutdown_signal(radio.close):
            try:
                yield AppContainer(
                    settings=settings,
                    database=database,
                    radio=radio,
                    broadcast=broadcast,
                    accounts=accounts,
                    covers=covers,
                    identities=identities,
                    broker=broker,
                    icecast=icecast,
                )
            finally:
                radio.close()
