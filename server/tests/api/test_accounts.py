from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.config import KeycloakSettings, Settings
from app.infra.avatars import AvatarLibrary
from app.infra.keycloak import KeycloakVerifier
from tests.api.helpers import radio_settings, report, run
from tests.media import open_picture, picture
from tests.realm import SETTINGS, FakeRealm

EMPTY_BIO: dict[str, str] = {"bio": ""}


@pytest.fixture
def config(settings: Settings, tmp_path: Path) -> Settings:
    config = radio_settings(settings, tmp_path, dev_user="demo")
    library = AvatarLibrary(tmp_path / "data" / "avatars" / "library")
    for number, color in enumerate(("red", "green", "blue", "white"), start=1):
        library.add(number, picture(color=color))
    return config


@pytest.fixture
def anonymous(config: Settings) -> Iterator[TestClient]:
    with run(config) as client:
        yield client


@pytest.fixture
def api(anonymous: TestClient) -> TestClient:
    anonymous.get("/auth/login", follow_redirects=False)
    return anonymous


def me(client: TestClient) -> dict[str, Any]:
    profile: dict[str, Any] = client.get("/api/v1/me").json()
    return profile


def saved(client: TestClient, root: Path) -> str:
    report(client, root)
    channel = client.get("/api/v1/public/channels").json()["channels"][0]
    play_id: str = channel["current"]["play_id"]
    return play_id


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/me"),
        ("PATCH", "/api/v1/me"),
        ("POST", "/api/v1/me/tracks"),
        ("GET", "/api/v1/users/demo"),
        ("GET", "/api/v1/users/demo/avatars/1"),
    ],
)
def test_private_routes_need_a_login(anonymous: TestClient, method: str, path: str) -> None:
    response = anonymous.request(method, path, json={"play_id": "x"})

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.headers["content-type"] == "application/problem+json"


def test_the_profile_is_created_on_first_use(api: TestClient) -> None:
    profile = me(api)

    assert (profile["username"], profile["bio"], profile["tracks"]) == ("demo", "", [])
    assert len(set(profile["avatars"])) == 3
    assert me(api) == profile
    assert api.get("/api/v1/users/DEMO").json() == profile


def test_avatars_are_served_to_logged_in_people(api: TestClient) -> None:
    url = me(api)["avatars"][0]

    current = api.get(url)
    stale = api.get(url.split("?")[0] + "?v=old")

    assert current.headers["content-type"] == "image/webp"
    assert current.headers["cache-control"] == "private, max-age=31536000, immutable"
    assert stale.headers["cache-control"] == "private, no-cache"
    assert open_picture(current.content).size == (600, 600)
    assert api.get("/api/v1/users/demo/avatars/4").status_code == 422
    assert api.get("/api/v1/users/nobody/avatars/1").status_code == 404
    assert api.get("/api/v1/users/nobody").status_code == 404


@pytest.mark.parametrize("name", ["%00", "demo%00", "a", "%ED%A0%80", "%F0%9F%8E%B5", "x" * 300])
def test_impossible_names_are_unknown_people(api: TestClient, name: str) -> None:
    assert api.get(f"/api/v1/users/{name}").status_code == 404
    assert api.get(f"/api/v1/users/{name}/avatars/1").status_code == 404


@pytest.mark.parametrize("value", ['"\\ud800"', '"secret-value"', "NaN", '{"\\udfff": 1}'])
def test_refused_input_is_not_echoed(api: TestClient, value: str) -> None:
    response = api.post(
        "/api/v1/me/tracks",
        content=f'{{"play_id": {value}}}'.encode(),
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    errors = response.json()["errors"]
    assert [set(error) for error in errors] == [{"type", "loc", "msg"}]
    assert "secret-value" not in response.text


def test_saving_a_track(api: TestClient, tmp_path: Path) -> None:
    play_id = saved(api, tmp_path)

    first = api.post("/api/v1/me/tracks", json={"play_id": play_id})
    again = api.post("/api/v1/me/tracks", json={"play_id": play_id})

    assert (first.status_code, first.json()) == (201, {"status": "saved"})
    assert (again.status_code, again.json()) == (200, {"status": "already_saved"})
    (track,) = me(api)["tracks"]
    assert (track["title"], track["channel_id"]) == ('Say "hi"', 1)
    assert "path" not in track


def test_saving_an_unknown_play(api: TestClient) -> None:
    body = {"play_id": "00000000-0000-0000-0000-000000000000"}

    assert api.post("/api/v1/me/tracks", json=body).status_code == 404


def test_the_form_applies_everything_at_once(api: TestClient, tmp_path: Path) -> None:
    api.post("/api/v1/me/tracks", json={"play_id": saved(api, tmp_path)})
    before = me(api)

    response = api.patch(
        "/api/v1/me",
        data={"bio": "Hello", "delete_track_ids": [before["tracks"][0]["id"]]},
        files={"avatar_file": ("a.png", picture((30, 20), "black"), "image/png")},
    )

    after = response.json()
    assert response.status_code == 200
    assert (after["bio"], after["tracks"]) == ("Hello", [])
    assert [url.split("=")[1] for url in after["avatars"][1:]] == [
        url.split("=")[1] for url in before["avatars"][:2]
    ]
    assert me(api) == after


def test_a_library_avatar_an_empty_file_input_and_clearing_the_bio(api: TestClient) -> None:
    # A new account starts with random avatars, so the first one is set here.
    first = {"bio": "text", "avatar_number": "3"}
    api.patch("/api/v1/me", data=first, files={"avatar_file": ("", b"")})
    before = me(api)

    after = api.patch(
        "/api/v1/me",
        data=EMPTY_BIO | {"avatar_number": "4"},
        files={"avatar_file": ("", b"", "application/octet-stream")},
    ).json()

    assert before["bio"] == "text"
    assert after["bio"] == ""
    assert after["avatars"][0] != before["avatars"][0]
    assert api.patch("/api/v1/me", data={}).json() == after


@pytest.mark.parametrize(
    ("data", "files", "status", "code"),
    [
        ({"bio": "x" * 141}, {}, 422, "invalid_field"),
        ({"avatar_number": "99"}, {}, 422, "invalid_field"),
        ({"avatar_number": "0"}, {}, 422, None),
        ({"delete_track_ids": "one"}, {}, 422, None),
        ({}, {"avatar_file": ("a.png", b"junk")}, 422, "invalid_image"),
        ({}, {"avatar_file": ("a.png", bytes(4 * 1024 * 1024 + 1))}, 413, "image_too_large"),
        ({}, {"avatar_file": ("a.png", bytes(6 * 1024 * 1024))}, 413, None),
    ],
    ids=["bio", "number", "zero", "track", "junk", "large", "huge"],
)
def test_a_refused_form_changes_nothing(
    api: TestClient,
    data: dict[str, str],
    files: dict[str, tuple[str, bytes]],
    status: int,
    code: str | None,
) -> None:
    before = me(api)

    response = api.patch("/api/v1/me", data={"bio": "changed", **data}, files=files or None)

    assert response.status_code == status
    assert response.json().get("code") == code
    assert me(api) == before


def test_cross_site_changes_are_refused(api: TestClient) -> None:
    headers = {"Sec-Fetch-Site": "cross-site"}

    assert api.patch("/api/v1/me", data={"bio": "x"}, headers=headers).status_code == 403
    assert api.post("/auth/logout", headers=headers).status_code == 403
    assert api.get("/api/v1/me", headers=headers).status_code == 200


@pytest.mark.parametrize("path", ["/auth/login", "/auth/register"])
def test_the_demo_login(anonymous: TestClient, path: str) -> None:
    response = anonymous.get(f"{path}?next=/channel/1%3Fa", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/channel/1?a"
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert anonymous.get("/api/v1/me").status_code == 200

    assert anonymous.post("/auth/logout").status_code == 204
    assert anonymous.get("/api/v1/me").status_code == 401


@pytest.mark.parametrize(
    "target",
    [
        "",
        "https://evil.test",
        "//evil.test",
        "/%2F%2Fevil.test",
        "/a\\b",
        "/a b",
        "/auth/login",
        "/%2525252525252541",
    ],
)
def test_the_demo_login_stays_on_the_site(anonymous: TestClient, target: str) -> None:
    response = anonymous.get("/auth/login", params={"next": target}, follow_redirects=False)

    assert response.headers["location"] == "/"


def test_the_demo_routes_do_not_exist_by_default(settings: Settings, tmp_path: Path) -> None:
    with run(radio_settings(settings, tmp_path)) as client:
        client.cookies.set("uyeradio_dev_session", "demo")

        assert client.get("/auth/login").status_code == 404
        assert client.get("/api/v1/me").status_code == 401


def test_keycloak_tokens_open_the_private_api(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    realm = FakeRealm()

    @asynccontextmanager
    async def fake_keycloak(_: KeycloakSettings) -> AsyncIterator[KeycloakVerifier]:
        yield realm.verifier()

    monkeypatch.setattr("app.container.open_keycloak", fake_keycloak)
    with run(radio_settings(settings, tmp_path, keycloak=SETTINGS)) as client:

        def get(**claims: object) -> httpx2.Response:
            token = realm.token(**claims)  # type: ignore[arg-type]
            return client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})

        ok = get()
        nameless = get(sub="two", uyeradio_username=None)
        clash = get(sub="two", uyeradio_username="Listener")
        refused = get(aud="other")

    assert ok.json()["username"] == "listener"
    assert refused.status_code == 401
    assert (nameless.status_code, nameless.json()["code"]) == (403, "username_required")
    assert (clash.status_code, clash.json()["code"]) == (409, "username_taken")
