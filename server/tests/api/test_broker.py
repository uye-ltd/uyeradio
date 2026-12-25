from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from app.config import BrokerSettings, Settings
from tests.api.helpers import radio_settings, report, run


def test_without_a_broker_the_radio_works_as_before(settings: Settings, tmp_path: Path) -> None:
    with run(radio_settings(settings, tmp_path)) as client:
        assert report(client, tmp_path) == 204

        assert client.get("/ready").json()["dependencies"]["broker"] == "disabled"
        metrics = client.get("/metrics").text

    assert "app_broker_connected 0.0" in metrics
    assert "app_air_log_pending 1.0" in metrics


def test_an_unreachable_broker_fails_nothing(
    settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    url = SecretStr("amqp://uyeradio:hunter2@127.0.0.1:1/")
    config = radio_settings(settings, tmp_path, broker=BrokerSettings(url=url))

    with run(config) as client:
        ready = client.get("/ready")
        assert report(client, tmp_path) == 204

    assert ready.status_code == 200
    assert ready.json()["dependencies"]["broker"] == "unavailable"
    assert "hunter2" not in capsys.readouterr().out


def test_an_empty_url_is_a_mistake() -> None:
    with pytest.raises(ValidationError):
        BrokerSettings(url=SecretStr(""))


@pytest.mark.parametrize(
    "changes",
    [{"airing_id": "x"}, {"track_key": ""}, {"track_key": "k" * 256}, {"track_key": "a\x00"}],
)
def test_bad_schedule_ids_are_refused(
    settings: Settings, tmp_path: Path, changes: dict[str, object]
) -> None:
    with run(radio_settings(settings, tmp_path)) as client:
        assert report(client, tmp_path, **changes) == 422
        assert report(client, tmp_path, airing_id=None, track_key=None) == 204
