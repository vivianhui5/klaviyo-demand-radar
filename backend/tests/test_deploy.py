"""The hosted-demo pieces: the access code gate and serving the built frontend."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from demand_radar.api import access
from demand_radar.api.access import COOKIE, FailureLimiter, install_access_gate
from demand_radar.api.frontend import serve_frontend
from demand_radar.execution import AuditLog


def gated_app(code: str | None, secure_cookies: bool = False) -> FastAPI:
    app = FastAPI()
    install_access_gate(app, SecretStr(code) if code else None, secure_cookies=secure_cookies)

    @app.get("/api/overview")
    def overview() -> dict:
        return {"ok": True}

    @app.get("/oauth/start")
    def oauth_start() -> dict:
        return {"ok": True}

    @app.get("/health")
    def health() -> dict:
        return {"ok": True}

    return app


@pytest.fixture(autouse=True)
def no_delay(monkeypatch):
    monkeypatch.setattr(access, "FAILED_ATTEMPT_DELAY_SECONDS", 0)


def test_without_a_code_everything_is_open():
    client = TestClient(gated_app(None))
    assert client.get("/api/overview").status_code == 200
    assert client.get("/api/access").json() == {"required": False, "granted": True}


def test_api_and_oauth_need_the_code_but_health_does_not():
    client = TestClient(gated_app("tulip"))
    assert client.get("/api/overview").status_code == 401
    assert client.get("/oauth/start").status_code == 401
    assert client.get("/health").status_code == 200
    assert client.get("/api/access").json() == {"required": True, "granted": False}


def test_wrong_code_is_refused_and_sets_no_cookie():
    client = TestClient(gated_app("tulip"))
    response = client.post("/api/access", json={"code": "rose"})
    assert response.status_code == 401
    assert COOKIE not in response.cookies
    assert client.get("/api/overview").status_code == 401


def test_right_code_unlocks_with_an_httponly_cookie_that_is_not_the_code():
    client = TestClient(gated_app("tulip"))
    response = client.post("/api/access", json={"code": " tulip "})
    assert response.status_code == 204
    header = response.headers["set-cookie"]
    assert "HttpOnly" in header and "samesite=lax" in header.lower()
    assert "tulip" not in header
    assert client.get("/api/overview").status_code == 200
    assert client.get("/api/access").json() == {"required": True, "granted": True}


def test_changing_the_code_signs_everyone_out():
    old = TestClient(gated_app("tulip"))
    old.post("/api/access", json={"code": "tulip"})
    new = TestClient(gated_app("daisy"), cookies={COOKIE: old.cookies[COOKIE]})
    assert new.get("/api/overview").status_code == 401


def test_api_docs_need_the_code_when_one_is_set():
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert TestClient(gated_app(None)).get(path).status_code == 200
        assert TestClient(gated_app("tulip")).get(path).status_code == 401
    client = TestClient(gated_app("tulip"))
    client.post("/api/access", json={"code": "tulip"})
    assert client.get("/openapi.json").status_code == 200


def test_repeated_wrong_codes_are_refused_per_client():
    app = gated_app("tulip")
    guesser = TestClient(app, headers={"x-forwarded-for": "203.0.113.7, 10.0.0.1"})
    for _ in range(access.MAX_FAILURES):
        assert guesser.post("/api/access", json={"code": "rose"}).status_code == 401
    blocked = guesser.post("/api/access", json={"code": "tulip"})  # even the right code
    assert blocked.status_code == 429 and "retry-after" in blocked.headers
    neighbour = TestClient(app, headers={"x-forwarded-for": "198.51.100.2"})
    assert neighbour.post("/api/access", json={"code": "tulip"}).status_code == 204


def test_failures_expire_and_are_pruned():
    now = [0.0]
    limiter = FailureLimiter(max_failures=2, window_seconds=60, clock=lambda: now[0])
    limiter.fail("a")
    limiter.fail("a")
    assert limiter.blocked("a") and not limiter.blocked("b")
    now[0] = 61
    assert not limiter.blocked("a")
    assert limiter._failures == {}


def test_access_cookie_is_secure_when_deployed_even_over_http():
    local = TestClient(gated_app("tulip")).post("/api/access", json={"code": "tulip"})
    assert "secure" not in local.headers["set-cookie"].lower()
    deployed = TestClient(gated_app("tulip", secure_cookies=True))
    response = deployed.post("/api/access", json={"code": "tulip"})
    assert "secure" in response.headers["set-cookie"].lower()


@pytest.fixture
def build(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><div id=root></div>")
    (tmp_path / "assets" / "app-1a2b.js").write_text("console.log(1)")
    (tmp_path / "favicon.svg").write_text("<svg/>")
    return tmp_path


def test_frontend_serves_files_and_falls_back_to_index_for_app_routes(build):
    app = FastAPI()

    @app.get("/api/overview")
    def overview() -> dict:
        return {"ok": True}

    serve_frontend(app, build)
    client = TestClient(app)
    assert client.get("/api/overview").json() == {"ok": True}
    assert client.get("/favicon.svg").text == "<svg/>"
    asset = client.get("/assets/app-1a2b.js")
    assert "immutable" in asset.headers["cache-control"]
    for route in ("/", "/products/SKU-1001", "/purchase-orders/Acme"):
        page = client.get(route)
        assert "id=root" in page.text
        assert page.headers["cache-control"] == "no-cache"


def test_frontend_does_not_mask_unknown_api_paths_or_leave_its_folder(build):
    app = FastAPI()
    serve_frontend(app, build / "assets" / "..")
    client = TestClient(app)
    assert client.get("/api/nope").status_code == 404
    assert "id=root" in client.get("/..%2f..%2f..%2fetc%2fpasswd").text


def test_missing_build_fails_loudly(tmp_path):
    with pytest.raises(RuntimeError, match="npm run build"):
        serve_frontend(FastAPI(), tmp_path)


def test_clearing_the_audit_log_puts_every_action_back_to_review():
    log = AuditLog()
    log.record(
        action_key="a",
        kind="boost_viewers",
        sku="SKU-1",
        status="succeeded",
        dry_run=False,
        steps=[],
    )
    log.skip("boost_viewers", "SKU-2")
    assert log.clear() == 1
    assert log.history() == [] and log.skipped() == {}
    assert not log.succeeded("a")
