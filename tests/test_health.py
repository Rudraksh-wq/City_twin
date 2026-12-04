from fastapi.testclient import TestClient

from citycare.api.app import app
from citycare.config import Settings


def test_health_reports_ok():
    response = TestClient(app).get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_health_never_returns_keys():
    body = TestClient(app).get("/api/health").text.lower()

    assert "key" not in body


def test_settings_default_to_mock_without_env(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)

    assert Settings(_env_file=None).llm_provider == "mock"


def test_empty_env_values_fall_back_to_defaults(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "")

    assert Settings(_env_file=None).llm_provider == "mock"
