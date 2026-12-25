import hmac
from datetime import UTC, datetime, timedelta
from typing import Annotated, Final
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from fastapi.security.utils import get_authorization_scheme_param
from pydantic import BaseModel, Field

from app.api.dependencies.config import get_config
from app.api.dependencies.radio import get_radio
from app.config import Settings
from app.services.identity import LoginRequiredError
from app.services.radio import Radio, TrackReport, TrackTags

# A report further ahead would stay "now playing" until then.
MAX_CLOCK_AHEAD: Final[timedelta] = timedelta(days=1)

router = APIRouter(prefix="/internal", include_in_schema=False)


class TrackIn(BaseModel):
    """Body of the track webhook."""

    channel: str = Field(max_length=64)
    path: str = Field(min_length=1, max_length=1024, pattern=r"^[^\x00]+$")
    started_at: float = Field(gt=0, lt=1e11, allow_inf_nan=False)
    title: str = ""
    artist: str = ""
    album: str = ""
    year: str = ""
    label: str = ""

    # Set for a track of the schedule.
    airing_id: UUID | None = None
    track_key: str | None = Field(default=None, max_length=255, pattern=r"^[^\x00]+$")


def require_stream_secret(
    request: Request,
    config: Annotated[Settings, Depends(get_config)],
) -> None:
    """Compare the shared secret in constant time."""
    scheme, token = get_authorization_scheme_param(request.headers.get("authorization"))
    secret = config.stream_secret
    if secret is None or scheme.lower() != "bearer":
        raise LoginRequiredError
    if not hmac.compare_digest(token.encode(), secret.get_secret_value().encode()):
        raise LoginRequiredError


@router.post("/tracks", status_code=204, dependencies=[Depends(require_stream_secret)])
async def report_track(body: TrackIn, radio: Annotated[Radio, Depends(get_radio)]) -> Response:
    """Record the track that a channel started; repeats change nothing."""
    started_at = datetime.fromtimestamp(body.started_at, UTC)
    if started_at > datetime.now(UTC) + MAX_CLOCK_AHEAD:
        error = {
            "type": "value_error",
            "loc": ("body", "started_at"),
            "msg": "The start lies in the future",
        }
        raise RequestValidationError([error])

    tags = TrackTags(body.title, body.artist, body.album, body.year, body.label)
    report = TrackReport(
        channel=body.channel,
        path=body.path,
        started_at=started_at,
        tags=tags,
        airing_id=body.airing_id,
        track_key=body.track_key,
    )
    await radio.report(report)
    return Response(status_code=204)
