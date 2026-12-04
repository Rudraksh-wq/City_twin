import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from citycare.agents.runner import AgentRunner
from citycare.api import schemas
from citycare.api.app import app, create_app
from citycare.api.service import SimulationService
from citycare.llm.provider import MockProvider
from citycare.weather.provider import MockWeatherProvider
from citycare.weather.service import WeatherService

MESSAGE = TypeAdapter(schemas.ServerMessage)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    """The app with the real twin; the test advances the clock itself."""
    weather = WeatherService(MockWeatherProvider(), tmp_path_factory.mktemp("w") / "weather.json")
    service = SimulationService(AgentRunner(MockProvider(), background=False), weather=weather)
    with TestClient(create_app(service, tick=False)) as client:
        deadline = time.time() + 60
        while client.get("/api/health").json()["status"] != "ok":
            assert time.time() < deadline
            time.sleep(0.2)
        client.service = service
        yield client


def _until_recommendation(service):
    while service.recommendation is None:
        assert not service.engine.finished
        service.advance()


def test_state_matches_the_contract(client):
    snapshot = schemas.State.model_validate(client.get("/api/state").json())

    assert len(snapshot.hospitals) == 21 and snapshot.status.running is False


def test_controls(client):
    assert client.post("/api/sim/speed", json={"speed": 60}).json()["status"]["speed"] == 60
    assert client.post("/api/sim/speed", json={"speed": 7}).status_code == 422
    assert client.post("/api/sim/start").json()["status"]["running"] is True
    assert client.post("/api/sim/pause").json()["status"]["running"] is False


def test_socket_sends_snapshot_ticks_and_a_recommendation_then_approves(client):
    client.post("/api/sim/run", json={"scenario": "sept_2022"})
    service = client.service
    with client.websocket_connect("/ws") as socket:
        first = MESSAGE.validate_json(socket.receive_text())
        drafts = MESSAGE.validate_json(socket.receive_text())
        service.advance()
        second = MESSAGE.validate_json(socket.receive_text())

        assert (first.type, drafts.type, second.type) == ("snapshot", "drafts", "tick")
        assert second.seq > first.seq

    _until_recommendation(service)
    recommendation = client.get("/api/state").json()["recommendation"]
    with client.websocket_connect("/ws") as socket:
        for _ in ("snapshot", "drafts"):
            MESSAGE.validate_json(socket.receive_text())
        response = client.post(f"/api/recommendations/{recommendation['id']}/approve")
        kinds = [MESSAGE.validate_json(socket.receive_text()).type for _ in range(3)]

    assert response.json()["status"]["plan_approved"] is True
    assert kinds[0] == "ack" and "tick" in kinds
    assert client.post(f"/api/recommendations/{recommendation['id']}/approve").status_code == 404


def test_report_changes_nothing_until_verified(client):
    client.post("/api/sim/reset")
    sample = client.get("/api/reports/samples").json()[1]
    view = client.post("/api/reports", json={"text": sample["text"], "channel": "app"}).json()

    assert view["status"] == "pending" and not client.service.engine.reported
    assert client.post("/api/reports", json={"text": "x", "channel": "sms"}).status_code == 422
    choice = {"candidate_id": view["candidates"][0]["id"], "effect": "close"}
    verified = client.post(f"/api/reports/{view['id']}/verify", json=choice).json()
    assert verified["status"] == "verified" and client.service.engine.reported
    assert client.post(f"/api/reports/{view['id']}/reject").status_code == 409
    assert client.post("/api/reports/NOPE/reject").status_code == 404
    assert client.get("/api/state").json()["reports"][0]["id"] == view["id"]


def test_drafts_appear_after_approval(client):
    client.post("/api/sim/run", json={"scenario": "sept_2022"})
    service = client.service
    assert client.get("/api/drafts").json()["prealerts"] == []
    _until_recommendation(service)
    client.post(f"/api/recommendations/{service.recommendation.id}/approve")
    while not service.drafts.prealerts:
        assert not service.engine.finished
        service.advance()

    body = client.get("/api/drafts").json()
    assert body["prealerts"] and body["police"] and body["banner"].startswith("Draft only")


def test_live_mode_and_what_if(client):
    live = client.post("/api/weather/mode", json={"mode": "live"}).json()
    state = client.get("/api/state").json()
    assert live["mode"] == "live" and live["label"] == "Real (live weather)"
    assert state["status"]["speed"] == 1 and state["scenario"]["key"] == "live"
    assert client.post("/api/sim/speed", json={"speed": 60}).json()["status"]["speed"] == 1

    wet = client.post("/api/weather/what-if", json={"preset": "extreme"}).json()
    assert wet["label"] == "Simulated (what-if)" and wet["what_if"].startswith("Extreme")
    assert client.post("/api/weather/what-if/reset").json()["what_if"] is None
    assert client.post("/api/weather/mode", json={"mode": "replay"}).json()["mode"] == "replay"
    assert client.get("/api/state").json()["status"]["speed"] == 30


def test_static_layers(client):
    assert len(client.get("/api/wards").json()["features"]) == 39
    assert len(client.get("/api/roads").json()["lines"]) > 15_000
    details = client.get("/api/static")
    schemas.StaticData.model_validate(details.json())
    assert len(details.json()["flood_roads"]) == 53
    assert details.headers["content-encoding"] == "gzip"
    for path in ("/api/static", "/api/wards", "/api/roads"):
        etag = client.get(path).headers["etag"]
        assert client.get(path, headers={"If-None-Match": etag}).status_code == 304
    room = client.get("/api/hospitals/H01/er").json()
    assert room["ed_beds"] == 54 and len(room["frames"]) == 49
    assert client.get("/api/hospitals/H99/er").status_code == 404
    assert "OpenStreetMap" in client.get("/api/sources").text


def test_committed_contract_is_current():
    import json

    committed = Path(__file__).parents[1] / "frontend" / "src" / "contract" / "openapi.json"

    assert json.loads(committed.read_text(encoding="utf-8")) == json.loads(
        json.dumps(app.openapi())
    )


def test_drafts_wait_for_a_quiet_tick_but_not_for_ever(client, monkeypatch):
    client.post("/api/sim/run", json={"scenario": "sept_2022"})
    service, built = client.service, []
    monkeypatch.setattr(service, "refresh_drafts", lambda: built.append(True))

    for _ in range(5):
        service.publish(service.engine.diff(), spent_ms=12.0)
    assert not built
    service.publish(service.engine.diff(), spent_ms=12.0)
    assert len(built) == 1
    service.publish(service.engine.diff(), spent_ms=1.0)
    assert len(built) == 2
