"""Klaviyo accounts connected through OAuth: connect, refresh, disconnect.

Any number of accounts can be connected. Each is stored under its Klaviyo
account id, and a visitor reaches only the account their own browser
connected (see ``demand_radar.api.workspaces``).
"""

from __future__ import annotations

import re
import secrets
import threading
from dataclasses import dataclass

from demand_radar.config import Settings
from demand_radar.klaviyo import KlaviyoClient, KlaviyoError
from demand_radar.klaviyo.client import KlaviyoAuth, OAuthTokenAuth
from demand_radar.oauth.flow import OAuthClient, OAuthError, Pkce, TokenSet
from demand_radar.oauth.store import TokenStore

REFRESH_MARGIN_SECONDS = 120  # refresh a little early so a token never expires mid-request
# Klaviyo account ids are short and alphanumeric. Anything else is refused,
# since the id also names the account's folder on disk.
ACCOUNT_ID = re.compile(r"^[A-Za-z0-9]{1,64}$")


class NotConnected(RuntimeError):
    pass


class RefreshingTokenAuth:
    """Bearer auth for one account that refreshes shortly before the token expires.

    ``KlaviyoClient`` asks for headers on every request, so this is the one
    place refresh happens. If Klaviyo says the grant is gone (the merchant
    uninstalled the app) the stored account is forgotten.
    """

    def __init__(self, oauth: OAuthClient, store: TokenStore, account_id: str) -> None:
        self._oauth = oauth
        self._store = store
        self._account_id = account_id
        self._lock = threading.Lock()

    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._current().access_token.get_secret_value()}"}

    def _current(self) -> TokenSet:
        with self._lock:
            loaded = self._store.load(self._account_id)
            if loaded is None:
                raise NotConnected("this Klaviyo account is no longer connected")
            tokens, _ = loaded
            if tokens.expires_within(REFRESH_MARGIN_SECONDS):
                try:
                    tokens = self._oauth.refresh(tokens)
                except OAuthError as err:
                    if err.uninstalled:
                        self._store.clear(self._account_id)
                    raise
                self._store.update_tokens(self._account_id, tokens)
            return tokens


@dataclass(frozen=True)
class ConnectionStatus:
    connected: bool
    account_id: str | None = None
    account_name: str | None = None
    scopes: tuple[str, ...] = ()
    connected_at: str | None = None


class Accounts:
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
        """Exchange the code, find out which account it is, and store it under that id.

        Raises ``ValueError`` for an unknown state and ``OAuthError`` if Klaviyo
        refuses the code or won't say which account it belongs to.
        """
        verifier = self.store.pop_state(state)
        if verifier is None:
            raise ValueError("unknown or expired authorization state")
        tokens = self.oauth.exchange_code(code, verifier)
        account_id, account_name = self._account(tokens)
        if account_id is None or not ACCOUNT_ID.match(account_id):
            raise OAuthError(502, "account_unknown", "Klaviyo didn't return the account id")
        self.store.save(account_id, tokens, account_name)
        return self.status(account_id)

    def status(self, account_id: str | None) -> ConnectionStatus:
        loaded = self.store.load(account_id) if account_id else None
        if loaded is None:
            return ConnectionStatus(connected=False)
        tokens, info = loaded
        return ConnectionStatus(
            connected=True,
            account_id=info["account_id"],
            account_name=info["account_name"],
            scopes=tuple(tokens.scope.split()),
            connected_at=info["connected_at"],
        )

    def disconnect(self, account_id: str) -> None:
        """Revoke the grant at Klaviyo, then forget the tokens either way."""
        loaded = self.store.load(account_id)
        if loaded is not None:
            try:
                self.oauth.revoke(loaded[0])
            except OAuthError as err:
                if not err.uninstalled:
                    raise
        self.store.clear(account_id)

    def client(self, account_id: str) -> KlaviyoClient:
        if self.store.load(account_id) is None:
            raise NotConnected("this Klaviyo account is not connected")
        return self._client(RefreshingTokenAuth(self.oauth, self.store, account_id))

    def _client(self, auth: KlaviyoAuth) -> KlaviyoClient:
        s = self._settings
        return KlaviyoClient(
            auth,
            base_url=s.klaviyo_base_url,
            revision=s.klaviyo_revision,
            max_retries=s.klaviyo_max_retries,
            timeout=s.klaviyo_timeout_seconds,
        )

    def _account(self, tokens: TokenSet) -> tuple[str | None, str | None]:
        """The account's id and organization name, read with the fresh token."""
        try:
            with self._client(OAuthTokenAuth(tokens.access_token)) as client:
                accounts = client.get("accounts").get("data", [])
        except KlaviyoError:
            return None, None
        if not accounts:
            return None, None
        account = accounts[0]
        contact = account.get("attributes", {}).get("contact_information") or {}
        return account.get("id"), contact.get("organization_name")
