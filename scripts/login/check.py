"""Register and log in to uyeradio through uye-gate and a real Keycloak; run by login-test.sh.

`keycloak_client` and `checks` come from the tests of infra-keycloak: they act as the browser on
Keycloak's own pages and as its administrator. Standard library only.
"""
# A command-line script against local URLs; the password belongs to a throwaway realm, and the
# helpers of infra-keycloak have no types.
# ruff: noqa: ANN401, PLR2004, TID251

import http.client
import json
import os
import time
from typing import Any, Final
from urllib.parse import urlsplit

from checks import (  # type: ignore[import-not-found]
    PASSWORD,
    TAKEN,
    asks_for_name,
    change_password,
    choose_name,
    config,
    create_user,
    expect,
    link,
    turnstile,
)
from keycloak_client import PUBLIC, Browser  # type: ignore[import-not-found]

HOST: Final[str] = "radio.uye.rocks"
ORIGIN: Final[str] = f"https://{HOST}"
SESSION: Final[str] = "__Host-uye-session"
NAME_FIELD: Final[str] = "uyeradio_username"

type Answer = tuple[int, http.client.HTTPMessage, bytes]


class Visitor:
    """One browser: its cookies on the radio and on Keycloak."""

    def __init__(self) -> None:
        self.cookies: dict[str, str] = {}
        self.keycloak: Any = Browser()
        self.keycloak.redirect_uri = f"{ORIGIN}/auth/callback"

    def request(self, method: str, path: str, body: object = None) -> Answer:
        """Send a request to the edge as a page of the site would."""
        connection = http.client.HTTPConnection(
            "127.0.0.1", int(os.environ["EDGE_PORT"]), timeout=30
        )
        headers = {"Host": HOST, "Origin": ORIGIN, "Content-Type": "application/json"}
        if self.cookies:
            headers["Cookie"] = "; ".join(f"{name}={value}" for name, value in self.cookies.items())
        connection.request(method, path, None if body is None else json.dumps(body), headers)
        response = connection.getresponse()
        answer = response.status, response.headers, response.read()
        connection.close()
        for line in response.headers.get_all("Set-Cookie") or []:
            name, _, rest = line.partition("=")
            if "Max-Age=0" in line:
                self.cookies.pop(name, None)
            else:
                self.cookies[name] = rest.split(";")[0]
        return answer

    def open(self, path: str) -> Any:
        """Follow /auth/login or /auth/register to the page of Keycloak."""
        status, headers, _ = self.request("GET", path)
        location = headers["Location"]
        expect(
            status in (302, 303) and location.startswith(f"{PUBLIC}/realms/uye/"),
            f"{path} leads to Keycloak",
        )
        return self.keycloak.open(location)

    def finish(self, target: str) -> None:
        """Return from Keycloak to the callback of the gate."""
        expect(self.keycloak.code, "Keycloak returns a code")
        url = urlsplit(self.keycloak.url)
        status, headers, _ = self.request("GET", f"{url.path}?{url.query}")
        expect(
            status in (302, 303)
            and headers["Location"].endswith(target)
            and SESSION in self.cookies,
            f"the gate opens a session and returns to {target}",
        )

    def profile(self) -> tuple[int, Any]:
        """Return the answer of /api/v1/me."""
        status, _, body = self.request("GET", "/api/v1/me")
        return status, json.loads(body)


def current_play(visitor: Visitor) -> str:
    """Return the play that a channel is on."""
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        status, _, body = visitor.request("GET", "/api/v1/public/channels")
        if status == 200 and (current := json.loads(body)["channels"][0]["current"]):
            return str(current["play_id"])
        time.sleep(1)
    raise AssertionError("no track is playing")


def register(visitor: Visitor, email: str, name: str) -> Any:
    """Send the registration form with a name."""
    page = visitor.open("/auth/register?next=/profile_edit")
    expect(f'name="{NAME_FIELD}"' in page.text, "the registration page asks for a name")
    fields = {"email": email, "termsAccepted": "on", NAME_FIELD: name, **turnstile("register")}
    return page.submit("kc-register-form", **fields)


def main() -> None:
    """Run every login."""
    anonymous = Visitor()
    expect(anonymous.profile()[0] == 401, "without a session the profile answers 401")
    status, _, _ = anonymous.request("GET", "/internal/tracks")
    expect(status == 404, "/internal is unreachable through the edge")

    # A free name.
    newcomer = Visitor()
    register(newcomer, "newcomer@example.com", "Newcomer")
    change_password(newcomer.keycloak.open(link("newcomer@example.com", 1)), PASSWORD)
    newcomer.finish("/profile_edit")
    status, profile = newcomer.profile()
    expect(
        (status, profile["username"]) == (200, "Newcomer"),
        "register: the free name is the profile's",
    )

    play = current_play(newcomer)
    status, _, _ = newcomer.request("POST", "/api/v1/me/tracks", {"play_id": play})
    expect(status == 201, "the current track is saved")
    expect(len(newcomer.profile()[1]["tracks"]) == 1, "the profile lists the track")

    status, _, _ = newcomer.request("POST", "/auth/logout")
    expect(status == 204 and SESSION not in newcomer.cookies, "logout ends the session")
    expect(newcomer.profile()[0] == 401, "after logout the profile answers 401")
    newcomer.keycloak.code = None
    page = newcomer.open("/auth/login?next=/home")
    expect("kc-form-login" in page.forms, "after logout Keycloak asks for the password")

    # A name taken in another case.
    page = register(Visitor(), "copycat@example.com", "NEWCOMER")
    expect(
        TAKEN in page.text and not config.user_id("uye", "copycat@example.com"),
        "register: NEWCOMER is taken",
    )

    # An account without a name, as one of uyepress or Lexikon.
    create_user("uye", "old-hand@example.com")
    old = Visitor()
    old.open("/auth/login?next=/home").password("old-hand@example.com", PASSWORD)
    expect(
        old.keycloak.code is None and asks_for_name(old.keycloak),
        "login: an account without a name is asked for it",
    )
    choose_name(old.keycloak, "newcomer")
    expect(
        old.keycloak.code is None and TAKEN in old.keycloak.text, "login: a taken name is refused"
    )
    choose_name(old.keycloak, "OldHand")
    old.finish("/home")
    status, profile = old.profile()
    expect(
        (status, profile["username"]) == (200, "OldHand"), "login: the chosen name is the profile's"
    )

    status, _, body = old.request("GET", "/api/v1/users/newcomer")
    expect(
        status == 200 and json.loads(body)["username"] == "Newcomer",
        "a signed-in user sees other profiles",
    )


if __name__ == "__main__":
    main()
