from typing import Annotated, Final

from fastapi import Depends, HTTPException, Request
from fastapi.security.utils import get_authorization_scheme_param

from app.api.dependencies.container import get_container
from app.container import AppContainer
from app.services.accounts import Accounts
from app.services.identity import Identity, LoginRequiredError

DEV_COOKIE: Final[str] = "uyeradio_dev_session"
DEV_COOKIE_VALUE: Final[str] = "demo"

SAFE_METHODS: Final[frozenset[str]] = frozenset({"GET", "HEAD", "OPTIONS"})


def get_accounts(container: Annotated[AppContainer, Depends(get_container)]) -> Accounts:
    """Return the accounts of the current application."""
    return container.accounts


def refuse_cross_site(request: Request) -> None:
    """Refuse a change that a browser sends for another site, as uye-gate does."""
    fetch_site = request.headers.get("sec-fetch-site", "same-origin")
    if request.method not in SAFE_METHODS and fetch_site not in ("same-origin", "none"):
        raise HTTPException(403, "Cross-site requests are not allowed")


async def get_identity(
    request: Request,
    container: Annotated[AppContainer, Depends(get_container)],
) -> Identity:
    """Return who the request is from: a token of uye-gate, or the local demo cookie."""
    dev_user = container.settings.dev_user
    if dev_user is not None and request.cookies.get(DEV_COOKIE) == DEV_COOKIE_VALUE:
        refuse_cross_site(request)
        return Identity(subject=f"dev:{dev_user.lower()}", username=dev_user)

    scheme, token = get_authorization_scheme_param(request.headers.get("authorization"))
    if scheme.lower() == "bearer" and token and container.identities is not None:
        identity = await container.identities.verify(token)
        if identity is not None:
            return identity
    raise LoginRequiredError
