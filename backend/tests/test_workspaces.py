"""Stores load in the background, so a slow live account never holds a request open."""

import threading

import pytest
from fastapi.testclient import TestClient

from demand_radar.api.app import create_app
from demand_radar.api.store import StoreService, load_demo
from demand_radar.api.workspaces import (
    SessionCookie,
    StoreFailed,
    StoreLoading,
    Workspace,
    Workspaces,
)
from demand_radar.config import Settings
from demand_radar.execution import AuditLog

DEMO = Workspace("demo", chosen=True)


@pytest.fixture(scope="module")
def service():
    return StoreService(load_demo(seed=7, n_skus=4, days=150), AuditLog())


def workspaces(load) -> Workspaces:
    return Workspaces(Settings(_env_file=None), None, SessionCookie(b"k" * 32), load_demo=load)


def test_a_slow_load_answers_loading_then_serves_the_store(service):
    release = threading.Event()
    calls = []

    def slow():
        calls.append(1)
        release.wait(5)
        return service

    ws = workspaces(slow)
    with pytest.raises(StoreLoading):
        ws.store(DEMO, wait_seconds=0.05)
    with pytest.raises(StoreLoading):
        ws.store(DEMO, wait_seconds=0.05)  # still one load, not two
    release.set()
    assert ws.store(DEMO, wait_seconds=5) is service
    assert calls == [1]


def test_a_failed_load_is_reported_once_then_retried(service):
    attempts = []

    def flaky():
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("Klaviyo was down")
        return service

    ws = workspaces(flaky)
    with pytest.raises(StoreFailed):
        ws.store(DEMO, wait_seconds=5)
    assert ws.store(DEMO, wait_seconds=5) is service


def test_warm_starts_the_demo_load_without_waiting(service):
    started = threading.Event()

    def load():
        started.set()
        return service

    ws = workspaces(load)
    ws.warm()
    assert started.wait(5)


def test_the_api_answers_503_with_retry_after_while_loading(monkeypatch, service):
    release = threading.Event()

    def slow(settings):
        release.wait(5)
        return service

    monkeypatch.setattr(StoreService, "demo", staticmethod(slow))
    app = create_app()
    settings = app.state.workspaces._settings
    monkeypatch.setattr(settings, "store_wait_seconds", 0.05)
    api = TestClient(app)
    response = api.get("/api/overview")
    assert response.status_code == 503
    assert response.json()["detail"] == "store_loading"
    assert response.headers["retry-after"] == "3"
    release.set()
    monkeypatch.setattr(settings, "store_wait_seconds", 5)
    assert api.get("/api/overview").status_code == 200
