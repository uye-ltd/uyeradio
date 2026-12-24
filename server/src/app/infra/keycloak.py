import asyncio
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from time import monotonic
from typing import Any, Final, final

import httpx2
import jwt
import structlog

from app.config.settings import KeycloakSettings
from app.services.identity import Identity, IdentityUnavailableError

# Fixed here, never taken from the token header.
ALGORITHMS: Final[tuple[str, ...]] = ("RS256",)
REQUIRED_CLAIMS: Final[tuple[str, ...]] = ("iss", "aud", "exp", "iat", "sub", "azp", "typ")

# Keycloak's `typ` claim of access tokens; ID and refresh tokens have other values.
ACCESS_TOKEN_TYPE: Final[str] = "Bearer"  # noqa: S105 - a claim value, not a secret

USERNAME_CLAIM: Final[str] = "uyeradio_username"

CLOCK_SKEW: Final[float] = 30.0
KEYS_MAX_AGE: Final[float] = 600.0

# Limits requests to Keycloak for tokens with invented key IDs, and while Keycloak is down.
KEYS_RETRY_INTERVAL: Final[float] = 10.0


@final
class SigningKeys:
    """Cache the realm's public keys, and fetch them again for an unknown key ID."""

    def __init__(self, client: httpx2.AsyncClient, url: str) -> None:
        self._client = client
        self._url = url
        self._keys: Mapping[str, jwt.PyJWK] = {}
        self._fetched_at = float("-inf")
        self._attempted_at = float("-inf")
        self._lock = asyncio.Lock()

    async def get(self, key_id: str) -> jwt.PyJWK:
        """Return a signing key; known keys keep working while Keycloak is unreachable."""
        if self._needs_fetch(key_id):
            async with self._lock:
                # Another request may have fetched the keys while this one waited.
                if self._needs_fetch(key_id):
                    await self._fetch()

        key = self._keys.get(key_id)
        if key is not None:
            return key
        if self._fetched_at < self._attempted_at:
            raise IdentityUnavailableError
        raise jwt.InvalidKeyError

    def _needs_fetch(self, key_id: str) -> bool:
        now = monotonic()
        if now - self._attempted_at < KEYS_RETRY_INTERVAL:
            return False
        return key_id not in self._keys or now - self._fetched_at > KEYS_MAX_AGE

    async def _fetch(self) -> None:
        self._attempted_at = monotonic()
        try:
            response = await self._client.get(self._url)
            response.raise_for_status()
            keys = jwt.PyJWKSet.from_dict(response.json()).keys
        except (httpx2.HTTPError, ValueError, AttributeError, jwt.PyJWTError) as exc:
            structlog.get_logger().warning("signing_keys_unavailable", reason=type(exc).__name__)
            return
        self._keys = {
            key.key_id: key for key in keys if key.key_id and key.public_key_use in (None, "sig")
        }
        self._fetched_at = self._attempted_at


@final
class KeycloakVerifier:
    """Verify access tokens that Keycloak issued for this site."""

    def __init__(self, settings: KeycloakSettings, client: httpx2.AsyncClient) -> None:
        self._settings = settings
        self._keys = SigningKeys(client, f"{settings.internal_url}/protocol/openid-connect/certs")

    async def verify(self, token: str) -> Identity | None:
        """Check signature, issuer, audience, client, type and lifetime of an access token."""
        try:
            claims = await self._decode(token)
        except (jwt.PyJWTError, ValueError) as exc:
            structlog.get_logger().info("access_token_rejected", reason=type(exc).__name__)
            return None
        username = claims.get(USERNAME_CLAIM)
        return Identity(
            subject=str(claims["sub"]),
            username=username if isinstance(username, str) else None,
        )

    async def _decode(self, token: str) -> dict[str, Any]:
        header = jwt.get_unverified_header(token)
        if header.get("alg") not in ALGORITHMS:
            raise jwt.InvalidAlgorithmError
        key_id = header.get("kid")
        if not isinstance(key_id, str):
            raise jwt.InvalidKeyError
        claims: dict[str, Any] = jwt.decode(
            token,
            await self._keys.get(key_id),
            algorithms=ALGORITHMS,
            audience=self._settings.audience,
            issuer=self._settings.issuer,
            leeway=CLOCK_SKEW,
            options={"require": list(REQUIRED_CLAIMS)},
        )
        if claims["azp"] != self._settings.client_id or claims["typ"] != ACCESS_TOKEN_TYPE:
            raise jwt.InvalidTokenError
        return claims


@asynccontextmanager
async def open_keycloak(settings: KeycloakSettings) -> AsyncIterator[KeycloakVerifier]:
    """Open the HTTP client of the verifier; Keycloak is not contacted before the first token."""
    # Keycloak is on the container network, so proxy variables do not apply.
    async with httpx2.AsyncClient(timeout=settings.timeout, trust_env=False) as client:
        yield KeycloakVerifier(settings, client)
