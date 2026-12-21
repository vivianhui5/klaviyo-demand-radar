import base64
import hashlib
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx
from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient
from pydantic import SecretStr

from demand_radar.api.app import create_app
from demand_radar.api.store import StoreService, load_demo
from demand_radar.api.workspaces import COOKIE, SessionCookie, Workspace, Workspaces
from demand_radar.config import Settings, get_settings
from demand_radar.execution import AuditLog
from demand_radar.oauth import (
    Accounts,
    OAuthApp,
    OAuthClient,
    OAuthError,
    Pkce,
    RefreshingTokenAuth,
    TokenSet,
    TokenStore,
)
from demand_radar.oauth.flow import AUTHORIZE_URL, REVOKE_URL, TOKEN_URL

KEY = SecretStr(TokenStore.generate_key())
APP = OAuthApp("client-1", SecretStr("shh"), "http://127.0.0.1:8000/oauth/callback")


def tokens(expires_in: int = 3600, access: str = "at-1", refresh: str = "rt-1") -> TokenSet:
    return TokenSet(
        SecretStr(access),
        SecretStr(refresh),
        datetime.now(UTC) + timedelta(seconds=expires_in),
        "accounts:read catalogs:read",
    )


def form(request: httpx.Request) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(request.content.decode()).items()}


def test_pkce_challenge_is_s256_of_the_verifier():
    p = Pkce.new()
    assert 43 <= len(p.verifier) <= 128
    expected = base64.urlsafe_b64encode(hashlib.sha256(p.verifier.encode()).digest())
    assert p.challenge == expected.rstrip(b"=").decode()
    assert Pkce.new().verifier != p.verifier


def test_authorize_url_carries_pkce_state_and_space_separated_scopes():
    p = Pkce.new()
    url = APP.authorize_url("st", p)
    assert url.startswith(AUTHORIZE_URL)
    q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
    assert q["code_challenge"] == p.challenge and q["code_challenge_method"] == "S256"
    assert q["state"] == "st" and q["response_type"] == "code"
    assert "accounts:read" in q["scope"].split(" ")
    # Actions draft an email flow per audience, so OAuth needs the same rights a key has.
    assert {"flows:write", "templates:write"} <= set(q["scope"].split(" "))


@respx.mock
def test_code_exchange_uses_basic_auth_and_a_form_body():
    route = respx.post(TOKEN_URL).mock(
        return_value=httpx.Response(
            200,
            json={"access_token": "at", "refresh_token": "rt", "expires_in": 3600, "scope": "x"},
        )
    )
    t = OAuthClient(APP).exchange_code("code-1", "verifier-1")
    req = route.calls.last.request
    assert req.headers["authorization"] == "Basic " + base64.b64encode(b"client-1:shh").decode()
    assert req.headers["content-type"] == "application/x-www-form-urlencoded"
    assert form(req) == {
        "grant_type": "authorization_code",
        "code": "code-1",
        "code_verifier": "verifier-1",
        "redirect_uri": APP.redirect_uri,
    }
    assert t.access_token.get_secret_value() == "at"
    assert not t.expires_within(3000)


@respx.mock
@pytest.mark.parametrize(("sent", "kept"), [(None, "rt-1"), ("rt-2", "rt-2")])
def test_refresh_keeps_the_old_refresh_token_unless_a_new_one_arrives(sent, kept):
    body = {"access_token": "at-2", "expires_in": 3600}
    if sent:
        body["refresh_token"] = sent
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(200, json=body))
    assert OAuthClient(APP).refresh(tokens()).refresh_token.get_secret_value() == kept


@respx.mock
def test_invalid_grant_means_uninstalled():
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(400, json={"error": "invalid_grant"}))
    with pytest.raises(OAuthError) as err:
        OAuthClient(APP).refresh(tokens())
    assert err.value.uninstalled


def test_tokens_are_encrypted_at_rest(tmp_path):
    path = tmp_path / "t.sqlite"
    store = TokenStore(path, KEY)
    store.save("AB12", tokens(access="secret-access-token"), "Monday's Best")
    assert b"secret-access-token" not in path.read_bytes()
    loaded, info = store.load("AB12")
    assert loaded.access_token.get_secret_value() == "secret-access-token"
    assert info["account_name"] == "Monday's Best"
    assert TokenStore(path, SecretStr(TokenStore.generate_key())).load("AB12") is None


def test_accounts_are_stored_apart(tmp_path):
    store = TokenStore(tmp_path / "t.sqlite", KEY)
    store.save("AB12", tokens(access="a"), "Shop A")
    store.save("CD34", tokens(access="b"), "Shop B")
    store.clear("AB12")
    assert store.load("AB12") is None
    assert store.load("CD34")[0].access_token.get_secret_value() == "b"


def test_states_work_once_and_expire(tmp_path):
    store = TokenStore(tmp_path / "t.sqlite", KEY)
    store.save_state("s1", "v1")
    assert store.pop_state("s1") == "v1"
    assert store.pop_state("s1") is None
    store.save_state("s2", "v2")
    assert store.pop_state("s2", now=datetime.now(UTC) + timedelta(minutes=11)) is None


def test_saving_a_state_prunes_abandoned_ones(tmp_path):
    store = TokenStore(tmp_path / "t.sqlite", KEY)
    store.save_state("abandoned", "v1", now=datetime.now(UTC) - timedelta(minutes=11))
    store.save_state("fresh", "v2")
    assert [r[0] for r in store._db.execute("SELECT state FROM oauth_states")] == ["fresh"]


@respx.mock
def test_auth_refreshes_near_expiry_and_persists(tmp_path):
    store = TokenStore(tmp_path / "t.sqlite", KEY)
    store.save("AB12", tokens(expires_in=30), None)
    respx.post(TOKEN_URL).mock(
        return_value=httpx.Response(200, json={"access_token": "at-2", "expires_in": 3600})
    )
    auth = RefreshingTokenAuth(OAuthClient(APP), store, "AB12")
    assert auth.headers() == {"Authorization": "Bearer at-2"}
    assert store.load("AB12")[0].access_token.get_secret_value() == "at-2"


@respx.mock
def test_auth_forgets_only_the_uninstalled_account(tmp_path):
    store = TokenStore(tmp_path / "t.sqlite", KEY)
    store.save("AB12", tokens(expires_in=30), None)
    store.save("CD34", tokens(), None)
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(400, json={"error": "invalid_grant"}))
    with pytest.raises(OAuthError):
        RefreshingTokenAuth(OAuthClient(APP), store, "AB12").headers()
    assert store.load("AB12") is None
    assert store.load("CD34") is not None


# ---------- workspaces ----------


def demo_service(n_skus: int = 6) -> StoreService:
    return StoreService(load_demo(seed=7, n_skus=n_skus, days=150), AuditLog())


def test_session_cookie_rejects_tampering():
    cookie = SessionCookie(b"k" * 32)
    other = SessionCookie(b"x" * 32)
    app = FastAPI()

    @app.get("/set")
    def set_cookie(request: Request, response: Response) -> dict:
        cookie.write(response, request, "account:AB12")
        return {}

    @app.get("/read")
    def read(request: Request) -> dict:
        return {"value": cookie.read(request), "other": other.read(request)}

    client = TestClient(app)
    client.get("/set")
    assert client.get("/read").json() == {"value": "account:AB12", "other": None}
    signed = client.cookies[COOKIE]
    client.cookies.set(COOKIE, signed.replace("AB12", "CD34"))
    assert client.get("/read").json()["value"] is None


def test_session_cookie_is_secure_when_deployed(tmp_path):
    app = FastAPI()

    @app.get("/set")
    def set_cookie(request: Request, response: Response) -> dict:
        settings = Settings(_env_file=None, static_dir=str(tmp_path))
        SessionCookie.from_settings(settings).write(response, request, "demo")
        return {}

    assert "secure" in TestClient(app).get("/set").headers["set-cookie"].lower()


def test_loaded_accounts_are_evicted_least_recently_used_first(tmp_path, monkeypatch):
    settings = Settings(_env_file=None, audit_db_path=str(tmp_path / "a.sqlite"))
    settings.max_loaded_accounts = 1
    accounts = Accounts(settings, OAuthClient(APP), TokenStore(tmp_path / "t.sqlite", KEY))
    for account_id in ("AB12", "CD34"):
        accounts.store.save(account_id, tokens(), None)
    loads = []

    def fake_for_account(cls, settings, client, folder):
        loads.append(folder.name)
        return demo_service(3)

    monkeypatch.setattr(StoreService, "for_account", classmethod(fake_for_account))
    ws = Workspaces(settings, accounts, SessionCookie(b"k" * 32), demo=demo_service())
    a, b = Workspace.for_account("AB12"), Workspace.for_account("CD34")
    first = ws.store(a)
    assert ws.store(a) is first  # loaded once
    ws.store(b)  # evicts AB12
    ws.store(a)
    assert loads == ["AB12", "CD34", "AB12"]


def test_account_folders_refuse_unsafe_ids(tmp_path):
    settings = Settings(_env_file=None, audit_db_path=str(tmp_path / "a.sqlite"))
    ws = Workspaces(settings, None, SessionCookie(b"k" * 32), demo=demo_service())
    assert ws.folder("AB12") == tmp_path.resolve() / "accounts" / "AB12"
    with pytest.raises(ValueError):
        ws.folder("../etc")


# ---------- HTTP flow ----------


ACCOUNT_JSON = {
    "data": [{"id": "AB12", "attributes": {"contact_information": {"organization_name": "Shop A"}}}]
}
TOKEN_JSON = {
    "access_token": "at",
    "refresh_token": "rt",
    "expires_in": 3600,
    "scope": "accounts:read catalogs:read",
}


@pytest.fixture
def connected_app(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMAND_RADAR_AUDIT_DB_PATH", str(tmp_path / "audit.sqlite"))
    monkeypatch.setenv("DEMAND_RADAR_FRONTEND_URL", "http://localhost:3000")
    get_settings.cache_clear()
    settings = get_settings()
    accounts = Accounts(settings, OAuthClient(APP), TokenStore(tmp_path / "t.sqlite", KEY))

    def fake_for_account(cls, settings, client, folder):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "audit.sqlite").write_text("")
        return demo_service(3)  # the visitor's own store: 3 products, not the demo's 6

    monkeypatch.setattr(StoreService, "for_account", classmethod(fake_for_account))
    app = create_app(demo_service(), accounts)
    yield app, accounts, tmp_path
    get_settings.cache_clear()


def browser(app) -> TestClient:
    return TestClient(app, follow_redirects=False)


def connect(api: TestClient) -> httpx.Response:
    state = parse_qs(urlparse(api.get("/oauth/start").headers["location"]).query)["state"][0]
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(200, json=TOKEN_JSON))
    respx.get("https://a.klaviyo.com/api/accounts").mock(
        return_value=httpx.Response(200, json=ACCOUNT_JSON)
    )
    return api.get("/oauth/callback", params={"code": "c", "state": state})


def test_start_redirects_to_klaviyo_and_remembers_state(connected_app):
    app, accounts, _ = connected_app
    response = browser(app).get("/oauth/start")
    assert response.status_code == 302
    state = parse_qs(urlparse(response.headers["location"]).query)["state"][0]
    assert accounts.store.pop_state(state) is not None


def test_callback_rejects_unknown_state(connected_app):
    app, _, _ = connected_app
    response = browser(app).get("/oauth/callback", params={"code": "c", "state": "forged"})
    assert response.headers["location"] == "http://localhost:3000/connect?error=invalid_state"


def test_callback_reports_denied_consent(connected_app):
    app, _, _ = connected_app
    response = browser(app).get("/oauth/callback", params={"error": "access_denied", "state": "s"})
    assert response.headers["location"].endswith("?error=access_denied")


def test_callback_encodes_the_error_it_passes_on(connected_app):
    app, _, _ = connected_app
    response = browser(app).get("/oauth/callback", params={"error": "denied&connected=1"})
    query = parse_qs(urlparse(response.headers["location"]).query)
    assert query == {"error": ["denied&connected=1"]}


def test_a_new_visitor_sees_the_demo_store_and_has_not_chosen(connected_app):
    app, _, _ = connected_app
    api = browser(app)
    status = api.get("/api/connection").json()
    assert status["workspace"] == "demo" and status["chosen"] is False
    assert len(api.get("/api/overview").json()["products"]) == 6
    chosen = api.post("/api/workspace", json={"workspace": "demo"}).json()
    assert chosen["chosen"] is True and api.get("/api/connection").json()["chosen"] is True
    api.post("/api/workspace", json={"workspace": "none"})
    assert api.get("/api/connection").json()["chosen"] is False


@respx.mock
def test_a_connected_account_is_private_to_the_browser_that_connected_it(connected_app):
    app, accounts, _ = connected_app
    owner, stranger = browser(app), browser(app)
    response = connect(owner)
    assert response.headers["location"] == "http://localhost:3000/connect?connected=1"

    status = owner.get("/api/connection").json()
    assert status["workspace"] == "account" and status["connected"]
    assert status["account_name"] == "Shop A"
    assert status["scopes"] == ["accounts:read", "catalogs:read"]
    assert len(owner.get("/api/overview").json()["products"]) == 3

    # Someone else, even one who copies the cookie name with a forged value, gets the demo.
    stranger.cookies.set(COOKIE, "account:AB12.forged")
    assert stranger.get("/api/connection").json()["workspace"] == "demo"
    assert len(stranger.get("/api/overview").json()["products"]) == 6
    assert stranger.post("/api/connection/disconnect", json={}).status_code == 409
    assert accounts.store.load("AB12") is not None


@respx.mock
def test_disconnect_revokes_and_deletes_what_was_kept(connected_app):
    app, accounts, tmp_path = connected_app
    api = browser(app)
    connect(api)
    api.get("/api/overview")
    folder = tmp_path / "accounts" / "AB12"
    assert folder.exists()

    # A cross-site form post (no JSON body) can't disconnect.
    assert api.post("/api/connection/disconnect", data={"confirm": "1"}).status_code == 422

    revoke = respx.post(REVOKE_URL).mock(return_value=httpx.Response(200))
    status = api.post("/api/connection/disconnect", json={}).json()
    assert status["connected"] is False and status["chosen"] is False
    assert form(revoke.calls.last.request) == {"token": "rt", "token_type_hint": "refresh_token"}
    assert accounts.store.load("AB12") is None
    assert not folder.exists()


@respx.mock
def test_callback_refuses_an_account_without_a_usable_id(connected_app):
    app, _, _ = connected_app
    api = browser(app)
    state = parse_qs(urlparse(api.get("/oauth/start").headers["location"]).query)["state"][0]
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(200, json=TOKEN_JSON))
    respx.get("https://a.klaviyo.com/api/accounts").mock(
        return_value=httpx.Response(200, json={"data": [{"id": "../x", "attributes": {}}]})
    )
    response = api.get("/oauth/callback", params={"code": "c", "state": state})
    assert response.headers["location"].endswith("?error=account_unknown")
    assert COOKIE not in response.cookies


def test_oauth_routes_503_when_not_configured(monkeypatch):
    # Ignore any local backend/.env, which may configure an OAuth app.
    monkeypatch.setattr("demand_radar.api.app.get_settings", lambda: Settings(_env_file=None))
    api = TestClient(create_app(demo_service()), follow_redirects=False)
    assert api.get("/oauth/start").status_code == 503
    assert api.get("/api/connection").json() == {
        "oauth_configured": False,
        "workspace": "demo",
        "chosen": False,
        "connected": False,
        "account_id": None,
        "account_name": None,
        "scopes": [],
        "connected_at": None,
    }
