"""Stores load in the background, so a slow live account never holds a request open."""

import sqlite3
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


# ---------- closing stores ----------


@pytest.fixture(scope="module")
def small_data():
    return load_demo(seed=7, n_skus=4, days=150)


def closed(svc: StoreService) -> bool:
    try:
        svc.audit.history()
    except sqlite3.ProgrammingError:
        return True
    return False


def account_workspaces(tmp_path, load) -> Workspaces:
    settings = Settings(_env_file=None, audit_db_path=str(tmp_path / "a.sqlite"))
    settings.max_loaded_accounts = 1
    ws = Workspaces(settings, None, SessionCookie(b"k" * 32), demo=None)
    ws._load = load  # type: ignore[method-assign]
    return ws


def test_evicted_reloaded_and_forgotten_stores_are_closed(tmp_path, small_data):
    made: dict[str, StoreService] = {}

    def load(workspace):
        made[workspace.key] = StoreService(small_data, AuditLog())
        return made[workspace.key]

    ws = account_workspaces(tmp_path, load)
    a, b = Workspace.for_account("AB12"), Workspace.for_account("CD34")
    first = ws.store(a, wait_seconds=5)
    ws.store(b, wait_seconds=5)  # evicts AB12
    assert closed(first)
    second = made[b.key]
    ws.reload("CD34")
    assert closed(second)
    third = ws.store(b, wait_seconds=5)
    ws.forget("CD34")
    assert closed(third)


def test_disconnecting_during_a_load_discards_what_it_loaded(tmp_path, small_data):
    release = threading.Event()
    loaded: list[StoreService] = []
    ws = account_workspaces(tmp_path, None)
    folder = ws.folder("AB12")

    def slow(workspace):
        release.wait(5)
        folder.mkdir(parents=True, exist_ok=True)  # as StoreService.for_account does
        loaded.append(StoreService(small_data, AuditLog()))
        return loaded[0]

    ws._load = slow  # type: ignore[method-assign]
    account = Workspace.for_account("AB12")
    with pytest.raises(StoreLoading):
        ws.store(account, wait_seconds=0.05)
    loader = ws._loading[account.key]
    ws.forget("AB12")
    release.set()
    loader.join(5)
    assert ws._stores == {} and ws._loading == {}
    assert closed(loaded[0])
    assert not folder.exists()


def test_closing_workspaces_closes_every_loaded_store(small_data):
    svc = StoreService(small_data, AuditLog())
    ws = Workspaces(Settings(_env_file=None), None, SessionCookie(b"k" * 32), demo=svc)
    ws.close()
    assert closed(svc)


def test_the_api_answers_502_when_the_store_fails_to_load(monkeypatch):
    def broken(settings):
        raise RuntimeError("Klaviyo was down")

    monkeypatch.setattr(StoreService, "demo", staticmethod(broken))
    response = TestClient(create_app()).get("/api/overview")
    assert response.status_code == 502
    assert response.json()["detail"] == "Couldn't read this Klaviyo account. Try again."
