import base64
import hashlib
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from pydantic import SecretStr

from demand_radar.api.app import create_app
from demand_radar.api.store import StoreService, load_demo
from demand_radar.config import Settings
from demand_radar.execution import AuditLog
from demand_radar.oauth import (
    Connection,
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
    store.save(tokens(access="secret-access-token"), "acct", "Monday's Best")
    assert b"secret-access-token" not in path.read_bytes()
    loaded, info = store.load()
    assert loaded.access_token.get_secret_value() == "secret-access-token"
    assert info["account_name"] == "Monday's Best"
    assert TokenStore(path, SecretStr(TokenStore.generate_key())).load() is None


def test_states_work_once_and_expire(tmp_path):
    store = TokenStore(tmp_path / "t.sqlite", KEY)
    store.save_state("s1", "v1")
    assert store.pop_state("s1") == "v1"
    assert store.pop_state("s1") is None
    store.save_state("s2", "v2")
    assert store.pop_state("s2", now=datetime.now(UTC) + timedelta(minutes=11)) is None


@respx.mock
def test_auth_refreshes_near_expiry_and_persists(tmp_path):
    store = TokenStore(tmp_path / "t.sqlite", KEY)
    store.save(tokens(expires_in=30), None, None)
    respx.post(TOKEN_URL).mock(
        return_value=httpx.Response(200, json={"access_token": "at-2", "expires_in": 3600})
    )
    auth = RefreshingTokenAuth(OAuthClient(APP), store)
    assert auth.headers() == {"Authorization": "Bearer at-2"}
    assert store.load()[0].access_token.get_secret_value() == "at-2"


@respx.mock
def test_auth_forgets_the_connection_when_uninstalled(tmp_path):
    store = TokenStore(tmp_path / "t.sqlite", KEY)
    store.save(tokens(expires_in=30), None, None)
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(400, json={"error": "invalid_grant"}))
    with pytest.raises(OAuthError):
        RefreshingTokenAuth(OAuthClient(APP), store).headers()
    assert store.load() is None


# ---------- HTTP flow ----------


@pytest.fixture
def connected_app(tmp_path):
    settings = Settings(_env_file=None, frontend_url="http://localhost:3000")
    conn = Connection(settings, OAuthClient(APP), TokenStore(tmp_path / "t.sqlite", KEY))
    service = StoreService(load_demo(seed=7, n_skus=6, days=150), AuditLog())
    return TestClient(create_app(service, conn), follow_redirects=False), conn


def test_start_redirects_to_klaviyo_and_remembers_state(connected_app):
    api, conn = connected_app
    response = api.get("/oauth/start")
    assert response.status_code == 302
    state = parse_qs(urlparse(response.headers["location"]).query)["state"][0]
    assert conn.store.pop_state(state) is not None


def test_callback_rejects_unknown_state(connected_app):
    api, _ = connected_app
    response = api.get("/oauth/callback", params={"code": "c", "state": "forged"})
    assert response.headers["location"] == "http://localhost:3000/connect?error=invalid_state"


def test_callback_reports_denied_consent(connected_app):
    api, _ = connected_app
    response = api.get("/oauth/callback", params={"error": "access_denied", "state": "s"})
    assert response.headers["location"].endswith("?error=access_denied")


@respx.mock
def test_full_connect_and_disconnect(connected_app):
    api, conn = connected_app
    state = parse_qs(urlparse(api.get("/oauth/start").headers["location"]).query)["state"][0]
    respx.post(TOKEN_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "access_token": "at",
                "refresh_token": "rt",
                "expires_in": 3600,
                "scope": "accounts:read catalogs:read",
            },
        )
    )
    respx.get("https://a.klaviyo.com/api/accounts").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "AB12",
                        "attributes": {
                            "contact_information": {"organization_name": "Monday's Best"}
                        },
                    }
                ]
            },
        )
    )
    response = api.get("/oauth/callback", params={"code": "c", "state": state})
    assert response.headers["location"] == "http://localhost:3000/connect?connected=1"
    status = api.get("/api/connection").json()
    assert status["connected"] and status["account_name"] == "Monday's Best"
    assert status["scopes"] == ["accounts:read", "catalogs:read"]

    # A cross-site form post (no JSON body) can't disconnect.
    assert api.post("/api/connection/disconnect", data={"confirm": "1"}).status_code == 422

    revoke = respx.post(REVOKE_URL).mock(return_value=httpx.Response(200))
    assert api.post("/api/connection/disconnect", json={}).json()["connected"] is False
    assert form(revoke.calls.last.request) == {
        "token": "rt",
        "token_type_hint": "refresh_token",
    }
    assert conn.store.load() is None


def test_oauth_routes_503_when_not_configured():
    service = StoreService(load_demo(seed=7, n_skus=6, days=150), AuditLog())
    api = TestClient(create_app(service), follow_redirects=False)
    assert api.get("/oauth/start").status_code == 503
    assert api.get("/api/connection").json() == {
        "oauth_configured": False,
        "connected": False,
        "account_id": None,
        "account_name": None,
        "scopes": [],
        "connected_at": None,
    }
