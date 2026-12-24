import httpx2
import pytest

from app.infra.icecast import IcecastStatus, mount_listeners, open_icecast

SOURCE = {"listenurl": "http://icecast:8000/traumprinz", "listeners": 3}


@pytest.mark.parametrize(
    ("stats", "expected"),
    [
        ({}, {}),
        ({"source": SOURCE}, {"traumprinz": 3}),
        (
            {"source": [SOURCE, {"listenurl": "http://icecast:8000/yurets"}, {"x": 1}, 5]},
            {"traumprinz": 3, "yurets": 0},
        ),
    ],
)
def test_source_may_be_missing_one_object_or_a_list(
    stats: dict[str, object], expected: dict[str, int]
) -> None:
    assert mount_listeners({"icestats": stats}) == expected


@pytest.mark.parametrize("document", [[], {}, {"icestats": []}])
def test_other_documents_are_refused(document: object) -> None:
    with pytest.raises(ValueError, match="Icecast"):
        mount_listeners(document)


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (httpx2.Response(200, json={"icestats": {"source": SOURCE}}), {"traumprinz": 3}),
        (httpx2.Response(500), None),
        (httpx2.Response(200, text="not json"), None),
    ],
)
async def test_an_outage_gives_no_status(
    response: httpx2.Response, expected: dict[str, int] | None
) -> None:
    client = httpx2.AsyncClient(transport=httpx2.MockTransport(lambda _: response))

    assert await IcecastStatus(client, "http://icecast/status-json.xsl").mounts() == expected


async def test_opening_contacts_nobody() -> None:
    async with open_icecast("http://127.0.0.1:1/status-json.xsl") as status:
        assert await status.mounts() is None
