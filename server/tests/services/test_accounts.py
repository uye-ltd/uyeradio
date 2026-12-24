from typing import override
from uuid import uuid4

import pytest

from app.services.accounts import (
    MAX_AVATAR_BYTES,
    Account,
    Accounts,
    ImageTooLargeError,
    InvalidImageError,
    ProfileChange,
    ProfileFieldError,
    UnknownPlayError,
    UnknownUserError,
    UsernameRequiredError,
    UsernameTakenError,
)
from app.services.identity import Identity
from tests.fakes import FakeAccounts, FakeImages, FakeStore, FakeUnitOfWork, play

ALICE = Identity("sub-a", "Alice")


@pytest.fixture
def store() -> FakeStore:
    return FakeStore()


@pytest.fixture
def accounts(store: FakeStore) -> Accounts:
    return Accounts(store.unit_of_work, FakeImages())


def images(store: FakeStore, subject: str = "sub-a") -> list[bytes]:
    stored = store.avatars[store.accounts[subject].id]
    return [stored[position] for position in sorted(stored)]


async def test_first_use_creates_the_account_with_library_avatars(
    accounts: Accounts, store: FakeStore
) -> None:
    profile = await accounts.own_profile(ALICE)
    again = await accounts.own_profile(ALICE)

    assert profile.username == "Alice"
    assert profile == again
    assert images(store) == [b"one", b"two", b"three"]


@pytest.mark.parametrize("username", [None, "a", "-abc", "with space", "x" * 33, "имя"])
async def test_an_unusable_name_is_required_again(accounts: Accounts, username: str | None) -> None:
    with pytest.raises(UsernameRequiredError):
        await accounts.own_profile(Identity("sub-a", username))


async def test_the_name_follows_the_login(accounts: Accounts) -> None:
    await accounts.own_profile(ALICE)

    renamed = await accounts.own_profile(Identity("sub-a", "Alicia"))

    assert renamed.username == "Alicia"


async def test_names_are_unique_ignoring_case(accounts: Accounts) -> None:
    await accounts.own_profile(ALICE)
    await accounts.own_profile(Identity("sub-b", "Bob"))

    with pytest.raises(UsernameTakenError):
        await accounts.own_profile(Identity("sub-c", "alice"))
    with pytest.raises(UsernameTakenError):
        await accounts.own_profile(Identity("sub-b", "ALICE"))


async def test_a_concurrent_first_use_reuses_the_account(store: FakeStore) -> None:
    class CreatedMeanwhile(FakeAccounts):
        looked = False

        @override
        async def by_subject(self, subject: str) -> Account | None:
            if not self.looked:
                self.looked = True
                await self.add(subject, "Alice")
                return None
            return await super().by_subject(subject)

    def unit_of_work() -> FakeUnitOfWork:
        unit = FakeUnitOfWork(store)
        unit.accounts = CreatedMeanwhile(store)
        return unit

    profile = await Accounts(unit_of_work, FakeImages()).own_profile(ALICE)

    assert profile.username == "Alice"
    assert len(store.accounts) == 1


async def test_the_form_changes_bio_and_avatar(accounts: Accounts, store: FakeStore) -> None:
    profile = await accounts.change(ALICE, ProfileChange(bio="a\r\nb", avatar_number=3))

    assert profile.bio == "a\nb"
    assert images(store) == [b"three", b"one", b"two"]


async def test_an_uploaded_file_wins_over_a_number(accounts: Accounts, store: FakeStore) -> None:
    await accounts.change(ALICE, ProfileChange(avatar_number=3, avatar_file=b"file"))

    assert images(store) == [b"upload:file", b"one", b"two"]


@pytest.mark.parametrize(
    ("change", "error"),
    [
        (ProfileChange(bio="x" * 141), ProfileFieldError),
        (ProfileChange(avatar_number=9), ProfileFieldError),
        (ProfileChange(avatar_file=b"bad"), InvalidImageError),
        (ProfileChange(avatar_file=bytes(MAX_AVATAR_BYTES + 1)), ImageTooLargeError),
    ],
)
async def test_a_bad_form_changes_nothing(
    accounts: Accounts,
    store: FakeStore,
    change: ProfileChange,
    error: type[Exception],
) -> None:
    with pytest.raises(error):
        await accounts.change(ALICE, change)

    assert store.commits == 0


async def test_saved_tracks_are_not_duplicated_and_can_be_deleted(
    accounts: Accounts, store: FakeStore
) -> None:
    first, again = play(path="/music/a.mp3"), play(path="/music/a.mp3", minute=5, channel_id=2)
    store.plays = [first, again]

    assert await accounts.save_track(ALICE, first.id) is True
    assert await accounts.save_track(ALICE, again.id) is False
    saved = (await accounts.own_profile(ALICE)).tracks

    left = await accounts.change(ALICE, ProfileChange(delete_track_ids=[saved[0].id, uuid4()]))

    assert len(saved) == 1
    assert left.tracks == []


async def test_saving_a_forgotten_play_fails(accounts: Accounts) -> None:
    with pytest.raises(UnknownPlayError):
        await accounts.save_track(ALICE, uuid4())


async def test_others_see_a_profile_and_its_avatars(accounts: Accounts) -> None:
    await accounts.own_profile(ALICE)

    profile = await accounts.profile_of("ALICE")
    avatar = await accounts.avatar_of("alice", 2)

    assert profile.username == "Alice"
    assert avatar.image == b"two"
    assert avatar.version == profile.avatar_versions[1]


async def test_an_empty_position_shows_the_placeholder(store: FakeStore) -> None:
    accounts = Accounts(store.unit_of_work, FakeImages(library={}))

    profile = await accounts.own_profile(ALICE)
    avatar = await accounts.avatar_of("alice", 1)

    assert profile.avatar_versions == ("placeholder",) * 3
    assert avatar.image == b"grey"


async def test_unknown_users_are_not_found(accounts: Accounts) -> None:
    with pytest.raises(UnknownUserError):
        await accounts.profile_of("nobody")
    with pytest.raises(UnknownUserError):
        await accounts.avatar_of("nobody", 1)
