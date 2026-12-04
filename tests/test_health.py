from fastapi.testclient import TestClient

from citycare.api.app import create_app
from citycare.config import Settings


def test_health_reports_loading_before_the_twin_exists():
    response = TestClient(create_app()).get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "loading"
    assert TestClient(create_app()).get("/api/state").status_code == 503


def test_health_never_returns_keys():
    body = TestClient(create_app()).get("/api/health").text.lower()

    assert "key" not in body


def test_settings_default_to_auto_without_env(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)

    assert Settings(_env_file=None).llm_provider == "auto"


def test_empty_env_values_fall_back_to_defaults(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "")

    assert Settings(_env_file=None).llm_provider == "auto"
