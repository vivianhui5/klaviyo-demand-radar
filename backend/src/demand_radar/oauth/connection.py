"""The connected Klaviyo account: connect, refresh, disconnect."""

from __future__ import annotations

import secrets
import threading
from dataclasses import dataclass

from demand_radar.config import Settings
from demand_radar.klaviyo import KlaviyoClient, KlaviyoError
from demand_radar.oauth.flow import OAuthClient, OAuthError, Pkce, TokenSet
from demand_radar.oauth.store import TokenStore

REFRESH_MARGIN_SECONDS = 120  # refresh a little early so a token never expires mid-request


class NotConnected(RuntimeError):
    pass


class RefreshingTokenAuth:
    """Bearer auth that refreshes the access token shortly before it expires.

    ``KlaviyoClient`` asks for headers on every request, so this is the one
    place refresh happens. If Klaviyo says the grant is gone (the merchant
    uninstalled the app) the stored connection is cleared.
    """

    def __init__(self, oauth: OAuthClient, store: TokenStore) -> None:
        self._oauth = oauth
        self._store = store
        self._lock = threading.Lock()

    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._current().access_token.get_secret_value()}"}

    def _current(self) -> TokenSet:
        with self._lock:
            loaded = self._store.load()
            if loaded is None:
                raise NotConnected("no Klaviyo account is connected")
            tokens, _ = loaded
            if tokens.expires_within(REFRESH_MARGIN_SECONDS):
                try:
                    tokens = self._oauth.refresh(tokens)
                except OAuthError as err:
                    if err.uninstalled:
                        self._store.clear()
                    raise
                self._store.update_tokens(tokens)
            return tokens


@dataclass(frozen=True)
class ConnectionStatus:
    oauth_configured: bool
    connected: bool
    account_id: str | None = None
    account_name: str | None = None
    scopes: tuple[str, ...] = ()
    connected_at: str | None = None


class Connection:
    def __init__(self, settings: Settings, oauth: OAuthClient, store: TokenStore) -> None:
        self._settings = settings
        self.oauth = oauth
        self.store = store

    def start(self) -> str:
        """Begin an authorization and return the Klaviyo consent URL."""
        pkce = Pkce.new()
        state = secrets.token_urlsafe(32)
        self.store.save_state(state, pkce.verifier)
        return self.oauth.app.authorize_url(state, pkce)

    def finish(self, code: str, state: str) -> ConnectionStatus:
        verifier = self.store.pop_state(state)
        if verifier is None:
            raise ValueError("unknown or expired authorization state")
        tokens = self.oauth.exchange_code(code, verifier)
        self.store.save(tokens, None, None)
        account_id, account_name = self._account()
        self.store.save(tokens, account_id, account_name)
        return self.status()

    def status(self) -> ConnectionStatus:
        loaded = self.store.load()
        if loaded is None:
            return ConnectionStatus(oauth_configured=True, connected=False)
        tokens, info = loaded
        return ConnectionStatus(
            oauth_configured=True,
            connected=True,
            account_id=info["account_id"],
            account_name=info["account_name"],
            scopes=tuple(tokens.scope.split()),
            connected_at=info["connected_at"],
        )

    def disconnect(self) -> None:
        """Revoke the grant at Klaviyo, then forget the tokens either way."""
        loaded = self.store.load()
        if loaded is not None:
            try:
                self.oauth.revoke(loaded[0])
            except OAuthError as err:
                if not err.uninstalled:
                    raise
        self.store.clear()

    def client(self) -> KlaviyoClient:
        if self.store.load() is None:
            raise NotConnected("no Klaviyo account is connected")
        s = self._settings
        return KlaviyoClient(
            RefreshingTokenAuth(self.oauth, self.store),
            base_url=s.klaviyo_base_url,
            revision=s.klaviyo_revision,
            max_retries=s.klaviyo_max_retries,
            timeout=s.klaviyo_timeout_seconds,
        )

    def _account(self) -> tuple[str | None, str | None]:
        """The connected account's id and organization name, if Klaviyo returns them."""
        try:
            with self.client() as client:
                accounts = client.get("accounts").get("data", [])
        except KlaviyoError:
            return None, None
        if not accounts:
            return None, None
        account = accounts[0]
        contact = account.get("attributes", {}).get("contact_information") or {}
        return account.get("id"), contact.get("organization_name")
