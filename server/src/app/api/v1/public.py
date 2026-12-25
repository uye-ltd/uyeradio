import asyncio
import json
from collections.abc import AsyncIterator, Sequence
from typing import Annotated, Final

from fastapi import APIRouter, Depends, Path
from fastapi.responses import FileResponse, StreamingResponse

from app.api.dependencies.radio import get_covers, get_radio
from app.api.errors import problem_responses
from app.api.v1.schemas import ChannelList, ChannelOut
from app.infra.covers import FileCoverStore
from app.services.errors import NotFoundError
from app.services.radio import ChannelState, Radio

KEEP_ALIVE_SECONDS: Final[float] = 15.0
IMMUTABLE: Final[str] = "public, max-age=31536000, immutable"

router = APIRouter(prefix="/public", tags=["public"])

type RadioDep = Annotated[Radio, Depends(get_radio)]


def list_event(states: Sequence[ChannelState]) -> str:
    """Encode the ids of every channel, in order, as a server-sent event."""
    ids = json.dumps([state.channel.id for state in states])
    return f"event: channels\ndata: {ids}\n\n"


def channel_event(state: ChannelState) -> str:
    """Encode a channel as a server-sent event."""
    return f"event: channel\ndata: {ChannelOut.of(state).model_dump_json()}\n\n"


async def event_stream(radio: Radio) -> AsyncIterator[str]:
    """Yield the channel list, every channel, then each change; a comment while nothing happens."""
    async with radio.listen() as (states, subscription):
        yield list_event(states)
        for state in states:
            yield channel_event(state)
        while True:
            try:
                change = await asyncio.wait_for(subscription.get(), KEEP_ALIVE_SECONDS)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue
            if change is None:
                return
            yield channel_event(change)


@router.get("/channels")
async def channels(radio: RadioDep) -> ChannelList:
    """List the channels with what they play."""
    return ChannelList(channels=[ChannelOut.of(state) for state in await radio.states()])


@router.get(
    "/events",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": (
                "A `channels` event with the ids of all channels in order, then `channel` events"
                " whose data is a ChannelOut object"
            ),
            "content": {"text/event-stream": {"schema": {"type": "string"}}},
        }
    },
)
async def events(radio: RadioDep) -> StreamingResponse:
    """Stream the state of every channel and then its changes."""
    return StreamingResponse(
        event_stream(radio),
        media_type="text/event-stream",
        # nginx must pass events on as they come.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get(
    "/covers/{digest}.webp",
    response_class=FileResponse,
    responses={
        200: {"content": {"image/webp": {"schema": {"type": "string", "format": "binary"}}}},
        **problem_responses(404),
    },
)
async def cover(
    digest: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")],
    covers: Annotated[FileCoverStore, Depends(get_covers)],
) -> FileResponse:
    """Serve a cover; its name is the hash of its content, so it never changes."""
    file = covers.path(digest)
    if not await asyncio.to_thread(file.is_file):
        raise NotFoundError("No such cover")
    return FileResponse(file, media_type="image/webp", headers={"Cache-Control": IMMUTABLE})
