from fastapi.testclient import TestClient

from demand_radar.api.app import app
from demand_radar.config import Settings, get_settings


def test_health_reports_whether_klaviyo_is_configured():
    get_settings.cache_clear()
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert isinstance(response.json()["klaviyo_configured"], bool)


def test_settings_read_prefixed_env_and_hide_secret(monkeypatch):
    monkeypatch.setenv("DEMAND_RADAR_KLAVIYO_API_KEY", "pk_live_secret")
    settings = Settings(_env_file=None)
    assert settings.klaviyo_api_key is not None
    assert settings.klaviyo_api_key.get_secret_value() == "pk_live_secret"
    assert "pk_live_secret" not in repr(settings)
