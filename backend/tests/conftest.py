import pytest

from demand_radar.config import get_settings


@pytest.fixture(autouse=True)
def isolated_event_cache(tmp_path, monkeypatch):
    """Point the event cache at a temp folder, so commands under test (``seed``
    clears the cache) never touch the developer's real one."""
    monkeypatch.setenv("DEMAND_RADAR_EVENT_CACHE_DIR", str(tmp_path / "event-cache"))
    get_settings.cache_clear()
    yield tmp_path / "event-cache"
    get_settings.cache_clear()
