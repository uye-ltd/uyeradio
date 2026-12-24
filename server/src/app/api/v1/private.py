from typing import Annotated, Final
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Path, Query, Request, Response, UploadFile

from app.api.dependencies.accounts import get_accounts, get_identity
from app.api.errors import problem_responses
from app.api.v1.schemas import ProfileOut, SaveTrackIn, SaveTrackOut
from app.services.accounts import MAX_AVATAR_BYTES, MAX_BIO_LENGTH, Accounts, ProfileChange
from app.services.identity import Identity

IMMUTABLE: Final[str] = "private, max-age=31536000, immutable"

router = APIRouter(responses=problem_responses(401))

type AccountsDep = Annotated[Accounts, Depends(get_accounts)]
type IdentityDep = Annotated[Identity, Depends(get_identity)]


@router.get("/me", tags=["me"], responses=problem_responses(403, 409))
async def profile(identity: IdentityDep, accounts: AccountsDep) -> ProfileOut:
    """Show your profile; the account is created on first use."""
    return ProfileOut.of(await accounts.own_profile(identity))


async def profile_form(
    request: Request,
    bio: Annotated[str | None, Form(json_schema_extra={"maxLength": MAX_BIO_LENGTH})] = None,
    avatar_number: Annotated[int | None, Form(ge=1)] = None,
    avatar_file: Annotated[UploadFile | None, File()] = None,
    delete_track_ids: Annotated[list[UUID] | None, Form()] = None,
) -> ProfileChange:
    """Read the multipart profile form."""
    # FastAPI reads an empty field as absent, but an empty bio clears it.
    if bio is None and "bio" in await request.form():
        bio = ""

    # A file input left empty sends a part without a name or content.
    data: bytes | None = None
    if avatar_file is not None and (avatar_file.filename or avatar_file.size):
        data = await avatar_file.read(MAX_AVATAR_BYTES + 1)

    return ProfileChange(
        bio=bio,
        avatar_number=avatar_number,
        avatar_file=data,
        delete_track_ids=delete_track_ids or (),
    )


@router.patch("/me", tags=["me"], responses=problem_responses(403, 409, 413))
async def change_profile(
    identity: IdentityDep,
    accounts: AccountsDep,
    change: Annotated[ProfileChange, Depends(profile_form)],
) -> ProfileOut:
    """Apply the profile form: bio, a new avatar and tracks to delete, all or nothing."""
    return ProfileOut.of(await accounts.change(identity, change))


@router.post(
    "/me/tracks",
    tags=["me"],
    status_code=201,
    responses={
        200: {"model": SaveTrackOut, "description": "Already saved"},
        **problem_responses(403, 404, 409),
    },
)
async def save_track(
    body: SaveTrackIn,
    response: Response,
    identity: IdentityDep,
    accounts: AccountsDep,
) -> SaveTrackOut:
    """Save the track of a play into your library."""
    if await accounts.save_track(identity, body.play_id):
        return SaveTrackOut(status="saved")
    response.status_code = 200
    return SaveTrackOut(status="already_saved")


@router.get("/users/{username}", tags=["users"], responses=problem_responses(404))
async def user(username: str, _: IdentityDep, accounts: AccountsDep) -> ProfileOut:
    """Show somebody's profile."""
    return ProfileOut.of(await accounts.profile_of(username))


@router.get(
    "/users/{username}/avatars/{position}",
    tags=["users"],
    response_class=Response,
    responses={
        200: {"content": {"image/webp": {"schema": {"type": "string", "format": "binary"}}}},
        **problem_responses(404),
    },
)
async def avatar(
    username: str,
    position: Annotated[int, Path(ge=1, le=3)],
    _: IdentityDep,
    accounts: AccountsDep,
    version: Annotated[str | None, Query(alias="v")] = None,
) -> Response:
    """Serve one of somebody's avatars; 1 is the newest."""
    picture = await accounts.avatar_of(username, position)

    # Only the address of this very picture may be kept.
    current = version == picture.version[:12]
    cache = IMMUTABLE if current else "private, no-cache"
    return Response(picture.image, media_type="image/webp", headers={"Cache-Control": cache})
