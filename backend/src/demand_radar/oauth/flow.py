"""Klaviyo OAuth: authorization code flow with PKCE.

Klaviyo requires PKCE for every client type. Token calls go to a.klaviyo.com
with the client credentials in a Basic auth header and a form-encoded body.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
from pydantic import SecretStr

AUTHORIZE_URL = "https://www.klaviyo.com/oauth/authorize"
TOKEN_URL = "https://a.klaviyo.com/oauth/token"
REVOKE_URL = "https://a.klaviyo.com/oauth/revoke"

# Least privilege: only what k:inventory reads and writes. accounts:read is required by Klaviyo.
SCOPES = (
    "accounts:read",
    "catalogs:read",
    "catalogs:write",
    "events:read",
    "flows:read",
    "flows:write",
    "lists:read",
    "lists:write",
    "metrics:read",
    "profiles:read",
    "profiles:write",
    "templates:read",
    "templates:write",
)


class OAuthError(Exception):
    """The token endpoint refused a request."""

    def __init__(self, status_code: int, error: str, description: str = "") -> None:
        self.status_code = status_code
        self.error = error
        super().__init__(f"OAuth {status_code} {error}: {description}".rstrip(": "))

    @property
    def uninstalled(self) -> bool:
        """``invalid_grant`` on refresh means the merchant removed the app."""
        return self.error == "invalid_grant"


@dataclass(frozen=True)
class Pkce:
    verifier: str
    challenge: str

    @classmethod
    def new(cls) -> Pkce:
        verifier = secrets.token_urlsafe(48)  # 64 chars, within the 43-128 allowed
        digest = hashlib.sha256(verifier.encode("ascii")).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        return cls(verifier, challenge)


@dataclass(frozen=True)
class TokenSet:
    access_token: SecretStr
    refresh_token: SecretStr
    expires_at: datetime
    scope: str

    def expires_within(self, seconds: float, now: datetime | None = None) -> bool:
        return (now or datetime.now(UTC)) + timedelta(seconds=seconds) >= self.expires_at


@dataclass(frozen=True)
class OAuthApp:
    client_id: str
    client_secret: SecretStr
    redirect_uri: str
    scopes: tuple[str, ...] = SCOPES

    def authorize_url(self, state: str, pkce: Pkce) -> str:
        query = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "scope": " ".join(self.scopes),
            "state": state,
            "code_challenge_method": "S256",
            "code_challenge": pkce.challenge,
        }
        return f"{AUTHORIZE_URL}?{urlencode(query)}"


class OAuthClient:
    def __init__(self, app: OAuthApp, transport: httpx.BaseTransport | None = None) -> None:
        self.app = app
        self._http = httpx.Client(
            auth=(app.client_id, app.client_secret.get_secret_value()),
            timeout=15.0,
            transport=transport,
        )

    def exchange_code(self, code: str, verifier: str) -> TokenSet:
        return self._token(
            {
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": self.app.redirect_uri,
            }
        )

    def refresh(self, tokens: TokenSet) -> TokenSet:
        fresh = self._token(
            {
                "grant_type": "refresh_token",
                "refresh_token": tokens.refresh_token.get_secret_value(),
            },
            fallback_refresh=tokens.refresh_token,
        )
        return fresh

    def revoke(self, tokens: TokenSet) -> None:
        """Revoke the refresh token, which uninstalls the app from the account."""
        response = self._http.post(
            REVOKE_URL,
            data={
                "token": tokens.refresh_token.get_secret_value(),
                "token_type_hint": "refresh_token",
            },
        )
        if response.is_error:
            raise self._error(response)

    def _token(self, form: dict[str, str], fallback_refresh: SecretStr | None = None) -> TokenSet:
        response = self._http.post(TOKEN_URL, data=form)
        if response.is_error:
            raise self._error(response)
        body = response.json()
        # Klaviyo doesn't document whether refresh tokens rotate: keep a new one
        # if it's sent, otherwise keep using the one we have.
        refresh = body.get("refresh_token")
        return TokenSet(
            access_token=SecretStr(body["access_token"]),
            refresh_token=SecretStr(refresh) if refresh else fallback_refresh or SecretStr(""),
            expires_at=datetime.now(UTC) + timedelta(seconds=int(body.get("expires_in", 3600))),
            scope=body.get("scope", ""),
        )

    @staticmethod
    def _error(response: httpx.Response) -> OAuthError:
        try:
            body = response.json()
        except ValueError:
            body = {}
        return OAuthError(
            response.status_code,
            str(body.get("error", "unknown_error")),
            str(body.get("error_description", "")),
        )

    def close(self) -> None:
        self._http.close()
