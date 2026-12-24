import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import ClassVar, Final, Literal, Protocol, final
from uuid import UUID

from app.services.errors import (
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    TooLargeError,
)
from app.services.identity import Identity
from app.services.radio import Play, RadioUnitOfWork

USERNAME_PATTERN: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{1,31}")

MAX_BIO_LENGTH: Final[int] = 140
MAX_AVATAR_BYTES: Final[int] = 4 * 1024 * 1024
AVATAR_POSITIONS: Final[tuple[int, int, int]] = (1, 2, 3)

# Version of an avatar that no account has chosen.
PLACEHOLDER_VERSION: Final[str] = "placeholder"


@final
@dataclass(frozen=True, slots=True)
class Account:
    """A person who saved something or looked at their profile."""

    id: UUID
    username: str
    bio: str


@final
@dataclass(frozen=True, slots=True)
class Avatar:
    """An avatar picture and the hash of its content."""

    image: bytes
    version: str


@final
@dataclass(frozen=True, slots=True)
class SavedTrack:
    """A track of somebody's library."""

    id: UUID
    title: str
    artist: str
    album: str
    year: str
    label: str
    channel_id: int
    saved_at: datetime


@final
@dataclass(frozen=True, slots=True)
class Profile:
    """What a profile page shows."""

    username: str
    bio: str

    # Versions of positions 1 (newest) to 3.
    avatar_versions: tuple[str, str, str]

    tracks: Sequence[SavedTrack]


@final
@dataclass(frozen=True, slots=True)
class ProfileChange:
    """The fields of one profile form; None leaves a field unchanged."""

    bio: str | None = None
    avatar_number: int | None = None
    avatar_file: bytes | None = None
    delete_track_ids: Sequence[UUID] = field(default=())


class AccountRepository(Protocol):
    """Stored accounts, their avatars and saved tracks."""

    async def by_subject(self, subject: str) -> Account | None:
        """Return the account of a login, locked until the transaction ends."""
        ...

    async def by_username(self, username: str) -> Account | None:
        """Find an account by name, ignoring case."""
        ...

    async def add(self, subject: str, username: str) -> Account | None:
        """Create an account; None when the login or the name is taken."""
        ...

    async def rename(self, account_id: UUID, username: str) -> bool:
        """Change the name; False when another account has it."""
        ...

    async def set_bio(self, account_id: UUID, bio: str) -> None:
        """Replace the bio."""
        ...

    async def avatar_versions(self, account_id: UUID) -> dict[int, str]:
        """Return the versions of the stored avatars by position."""
        ...

    async def avatar(self, account_id: UUID, position: int) -> Avatar | None:
        """Return one stored avatar."""
        ...

    async def set_avatars(self, account_id: UUID, images: Sequence[bytes]) -> None:
        """Store avatars at positions 1 onwards, replacing the old ones."""
        ...

    async def push_avatar(self, account_id: UUID, image: bytes) -> None:
        """Put a new avatar first: 1 becomes 2, 2 becomes 3, 3 is dropped."""
        ...

    async def tracks(self, account_id: UUID) -> Sequence[SavedTrack]:
        """Return the saved tracks, newest first."""
        ...

    async def save_track(self, account_id: UUID, play: Play) -> bool:
        """Copy the track of a play into the library; False when it is there already."""
        ...

    async def delete_tracks(self, account_id: UUID, track_ids: Sequence[UUID]) -> None:
        """Delete the account's own tracks; other ids are ignored."""
        ...


class AccountUnitOfWork(RadioUnitOfWork, Protocol):
    """A transaction on accounts and plays."""

    @property
    def accounts(self) -> AccountRepository:
        """Stored accounts."""
        ...


class AvatarImages(Protocol):
    """Avatar pictures: uploads and the numbered library."""

    async def from_upload(self, data: bytes) -> bytes:
        """Turn an uploaded JPEG or PNG into an avatar; raise InvalidImageError otherwise."""
        ...

    async def from_library(self, number: int) -> bytes | None:
        """Return a library avatar, or None when the library has no such number."""
        ...

    async def random(self, count: int) -> Sequence[bytes]:
        """Pick library avatars; empty when the library is."""
        ...

    async def placeholder(self) -> bytes:
        """Return the neutral avatar."""
        ...


@final
class UsernameRequiredError(ForbiddenError):
    """The login has no usable name yet."""

    code: ClassVar[str | None] = "username_required"

    def __init__(self) -> None:
        super().__init__("Choose a user name first")


@final
class UsernameTakenError(ConflictError):
    """Another account has the name of this login."""

    code: ClassVar[str | None] = "username_taken"

    def __init__(self) -> None:
        super().__init__("Another account has this user name")


@final
class UnknownUserError(NotFoundError):
    """No account has this name."""

    def __init__(self) -> None:
        super().__init__("No such user")


@final
class UnknownPlayError(NotFoundError):
    """The play does not exist or was forgotten."""

    def __init__(self) -> None:
        super().__init__("This track is no longer available")


@final
class InvalidImageError(InvalidInputError):
    """The uploaded file is not a usable JPEG or PNG."""

    code: ClassVar[str | None] = "invalid_image"

    def __init__(self) -> None:
        super().__init__("Upload a JPEG or PNG picture of up to 25 megapixels")


@final
class ImageTooLargeError(TooLargeError):
    """The uploaded file exceeds the size limit."""

    code: ClassVar[str | None] = "image_too_large"

    def __init__(self) -> None:
        limit = MAX_AVATAR_BYTES // (1024 * 1024)
        super().__init__(f"The picture must not be larger than {limit} MiB")


@final
class ProfileFieldError(InvalidInputError):
    """A field of the profile form has an unusable value."""

    code: ClassVar[str | None] = "invalid_field"

    def __init__(self, name: Literal["bio", "avatar_number"]) -> None:
        match name:
            case "bio":
                message = f"The bio must not be longer than {MAX_BIO_LENGTH} characters"
            case "avatar_number":
                message = "The library has no avatar with this number"
        super().__init__(message)


def clean_bio(bio: str) -> str:
    """Normalize line breaks and enforce the length limit."""
    cleaned = bio.replace("\r\n", "\n").replace("\x00", "")
    if len(cleaned) > MAX_BIO_LENGTH:
        raise ProfileFieldError("bio")
    return cleaned.encode("utf-8", errors="replace").decode("utf-8")


@final
class Accounts:
    """Profiles, avatars and saved tracks."""

    def __init__(
        self,
        unit_of_work: Callable[[], AccountUnitOfWork],
        images: AvatarImages,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._images = images

    async def own_profile(self, identity: Identity) -> Profile:
        """Return the caller's profile, creating the account on first use."""
        async with self._unit_of_work() as uow:
            account = await self._ensure(uow, identity)
            profile = await self._profile(uow, account)
            await uow.commit()
        return profile

    async def change(self, identity: Identity, change: ProfileChange) -> Profile:
        """Apply the profile form as one transaction."""
        bio = None if change.bio is None else clean_bio(change.bio)
        avatar = await self._new_avatar(change)

        async with self._unit_of_work() as uow:
            account = await self._ensure(uow, identity)
            if bio is not None:
                await uow.accounts.set_bio(account.id, bio)
                account = Account(account.id, account.username, bio)
            if avatar is not None:
                await uow.accounts.push_avatar(account.id, avatar)
            if change.delete_track_ids:
                await uow.accounts.delete_tracks(account.id, change.delete_track_ids)
            profile = await self._profile(uow, account)
            await uow.commit()
        return profile

    async def save_track(self, identity: Identity, play_id: UUID) -> bool:
        """Save the track of a play; False when the library holds it already."""
        async with self._unit_of_work() as uow:
            account = await self._ensure(uow, identity)
            play = await uow.plays.get(play_id)
            if play is None:
                raise UnknownPlayError
            saved = await uow.accounts.save_track(account.id, play)
            await uow.commit()
        return saved

    async def profile_of(self, username: str) -> Profile:
        """Return somebody's profile."""
        async with self._unit_of_work() as uow:
            return await self._profile(uow, await self._find(uow, username))

    async def avatar_of(self, username: str, position: int) -> Avatar:
        """Return somebody's avatar, or the placeholder when the position is empty."""
        async with self._unit_of_work() as uow:
            account = await self._find(uow, username)
            avatar = await uow.accounts.avatar(account.id, position)
        if avatar is not None:
            return avatar
        return Avatar(await self._images.placeholder(), PLACEHOLDER_VERSION)

    async def _new_avatar(self, change: ProfileChange) -> bytes | None:
        # An uploaded file wins over a library number.
        if change.avatar_file is not None:
            if len(change.avatar_file) > MAX_AVATAR_BYTES:
                raise ImageTooLargeError
            return await self._images.from_upload(change.avatar_file)
        if change.avatar_number is None:
            return None
        image = await self._images.from_library(change.avatar_number)
        if image is None:
            raise ProfileFieldError("avatar_number")
        return image

    async def _find(self, uow: AccountUnitOfWork, username: str) -> Account:
        # The database refuses some of the names that nobody can have.
        if USERNAME_PATTERN.fullmatch(username):
            account = await uow.accounts.by_username(username)
            if account is not None:
                return account
        raise UnknownUserError

    async def _ensure(self, uow: AccountUnitOfWork, identity: Identity) -> Account:
        """Return the caller's account, with the name that the login has now."""
        username = identity.username
        if username is None or not USERNAME_PATTERN.fullmatch(username):
            raise UsernameRequiredError

        account = await uow.accounts.by_subject(identity.subject)
        if account is None:
            account = await uow.accounts.add(identity.subject, username)
            if account is not None:
                await uow.accounts.set_avatars(account.id, await self._images.random(3))
                return account
            # Either another request just created it, or the name belongs to somebody else.
            account = await uow.accounts.by_subject(identity.subject)
            if account is None:
                raise UsernameTakenError
        if account.username != username:
            if not await uow.accounts.rename(account.id, username):
                raise UsernameTakenError
            account = Account(account.id, username, account.bio)
        return account

    async def _profile(self, uow: AccountUnitOfWork, account: Account) -> Profile:
        versions = await uow.accounts.avatar_versions(account.id)
        first, second, third = (versions.get(n, PLACEHOLDER_VERSION) for n in AVATAR_POSITIONS)
        return Profile(
            username=account.username,
            bio=account.bio,
            avatar_versions=(first, second, third),
            tracks=await uow.accounts.tracks(account.id),
        )
