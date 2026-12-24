import base64
import json
from collections.abc import Callable

import pytest

from app.infra.keycloak import KEYS_MAX_AGE, KEYS_RETRY_INTERVAL, open_keycloak
from app.services.identity import Identity, IdentityUnavailableError
from tests.realm import ISSUER, SETTINGS, FakeRealm


@pytest.fixture
def realm() -> FakeRealm:
    return FakeRealm()


@pytest.fixture
def advance(monkeypatch: pytest.MonkeyPatch) -> Callable[[float], None]:
    now = 1000.0

    def move(seconds: float) -> None:
        nonlocal now
        now += seconds
        monkeypatch.setattr("app.infra.keycloak.monotonic", lambda: now)

    move(0)
    return move


async def test_token_names_the_subject_and_the_user(realm: FakeRealm) -> None:
    verifier = realm.verifier()

    identity = await verifier.verify(realm.token())

    assert identity == Identity("subject-1", "listener")
    assert await verifier.verify(realm.token(aud=["account", "uyeradio-api"])) == identity
    assert realm.requests == ["http://keycloak:8080/realms/uye/protocol/openid-connect/certs"]


@pytest.mark.parametrize("claim", [None, 7])
async def test_a_token_without_a_name_has_none(realm: FakeRealm, claim: object) -> None:
    token = realm.token(uyeradio_username=claim)

    assert await realm.verifier().verify(token) == Identity("subject-1", None)


@pytest.mark.parametrize(
    "changes",
    [
        {"iss": f"{ISSUER}/"},
        {"aud": "uyepress-api"},
        {"azp": "uyepress"},
        {"typ": "ID"},
        {"exp": 1},
        {"sub": None},
        {"exp": None},
        {"key": "foreign"},
    ],
    ids=str,
)
async def test_other_tokens_are_refused(realm: FakeRealm, changes: dict[str, object]) -> None:
    assert await realm.verifier().verify(realm.token(**changes)) is None  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "header",
    [{"alg": "none", "kid": "key-1"}, {"alg": "HS256", "kid": "key-1"}, {"alg": "RS256"}],
)
async def test_unsupported_headers_are_refused(realm: FakeRealm, header: dict[str, str]) -> None:
    encoded = base64.urlsafe_b64encode(json.dumps(header).encode()).decode().rstrip("=")

    assert await realm.verifier().verify(f"{encoded}.e30.c2ln") is None


async def test_unknown_keys_are_fetched_at_a_limited_rate(
    realm: FakeRealm, advance: Callable[[float], None]
) -> None:
    verifier = realm.verifier()
    await verifier.verify(realm.token())
    realm.key_ids.append("key-2")

    assert await verifier.verify(realm.token()) is None
    advance(KEYS_RETRY_INTERVAL)
    assert await verifier.verify(realm.token()) is not None
    assert len(realm.requests) == 2


async def test_known_keys_survive_an_outage(
    realm: FakeRealm, advance: Callable[[float], None]
) -> None:
    verifier = realm.verifier()
    await verifier.verify(realm.token())
    realm.down = True
    advance(KEYS_MAX_AGE + 1)

    assert await verifier.verify(realm.token()) is not None


async def test_an_unreachable_realm_is_reported(realm: FakeRealm) -> None:
    realm.down = True

    with pytest.raises(IdentityUnavailableError):
        await realm.verifier().verify(realm.token())


async def test_opening_the_verifier_contacts_nobody() -> None:
    async with open_keycloak(SETTINGS) as verifier:
        assert await verifier.verify("not a token") is None
