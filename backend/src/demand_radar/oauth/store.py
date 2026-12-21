"""Persist OAuth state: pending authorizations and encrypted tokens.

Tokens are encrypted with Fernet (AES-128-CBC plus HMAC-SHA256) before they
touch disk, using a key that lives only in the environment. A copied database
file is useless without it.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr

from demand_radar.oauth.flow import TokenSet

STATE_TTL = timedelta(minutes=10)  # Klaviyo's codes last 5 minutes; allow for a slow consent screen

SCHEMA = """
CREATE TABLE IF NOT EXISTS oauth_states (
    state       TEXT PRIMARY KEY,
    verifier    TEXT NOT NULL,
    created_at  TEXT NOT NULL
);
-- One row per connected Klaviyo account; each visitor's session points at one.
CREATE TABLE IF NOT EXISTS accounts (
    account_id      TEXT PRIMARY KEY,
    account_name    TEXT,
    access_token    BLOB NOT NULL,
    refresh_token   BLOB NOT NULL,
    expires_at      TEXT NOT NULL,
    scope           TEXT NOT NULL,
    connected_at    TEXT NOT NULL
);
-- Replaced by accounts: it held a single connection per install.
DROP TABLE IF EXISTS connections;
"""


class TokenStore:
    def __init__(self, path: str | Path, encryption_key: SecretStr) -> None:
        self._fernet = Fernet(encryption_key.get_secret_value().encode())
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()  # one connection shared by request threads
        with self._lock:
            self._db.executescript(SCHEMA)

    @staticmethod
    def generate_key() -> str:
        return Fernet.generate_key().decode()

    # ---------- pending authorizations ----------

    def save_state(self, state: str, verifier: str, now: datetime | None = None) -> None:
        """Remember a pending authorization, dropping expired ones.

        Pruned here as well as in ``pop_state``: visitors who open the consent
        screen and never come back would otherwise leave rows forever.
        """
        now = now or datetime.now(UTC)
        with self._lock, self._db:
            self._db.execute(
                "DELETE FROM oauth_states WHERE created_at < ?",
                ((now - STATE_TTL).isoformat(),),
            )
            self._db.execute(
                "INSERT INTO oauth_states (state, verifier, created_at) VALUES (?, ?, ?)",
                (state, self._fernet.encrypt(verifier.encode()), now.isoformat(timespec="seconds")),
            )

    def pop_state(self, state: str, now: datetime | None = None) -> str | None:
        """Return the verifier for ``state`` and forget it. Each state works once."""
        now = now or datetime.now(UTC)
        with self._lock, self._db:
            row = self._db.execute(
                "SELECT verifier, created_at FROM oauth_states WHERE state = ?", (state,)
            ).fetchone()
            self._db.execute("DELETE FROM oauth_states WHERE state = ?", (state,))
            self._db.execute(
                "DELETE FROM oauth_states WHERE created_at < ?",
                ((now - STATE_TTL).isoformat(),),
            )
        if row is None or datetime.fromisoformat(row["created_at"]) < now - STATE_TTL:
            return None
        return self._fernet.decrypt(row["verifier"]).decode()

    # ---------- connected accounts ----------

    def save(self, account_id: str, tokens: TokenSet, account_name: str | None) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO accounts "
                "(account_id, account_name, access_token, refresh_token, expires_at, scope, "
                "connected_at) VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (account_id) DO UPDATE SET account_name = excluded.account_name, "
                "access_token = excluded.access_token, refresh_token = excluded.refresh_token, "
                "expires_at = excluded.expires_at, scope = excluded.scope, "
                "connected_at = excluded.connected_at",
                (
                    account_id,
                    account_name,
                    self._encrypt(tokens.access_token),
                    self._encrypt(tokens.refresh_token),
                    tokens.expires_at.isoformat(),
                    tokens.scope,
                    _now(),
                ),
            )

    def update_tokens(self, account_id: str, tokens: TokenSet) -> None:
        with self._lock, self._db:
            self._db.execute(
                "UPDATE accounts SET access_token = ?, refresh_token = ?, expires_at = ?, "
                "scope = ? WHERE account_id = ?",
                (
                    self._encrypt(tokens.access_token),
                    self._encrypt(tokens.refresh_token),
                    tokens.expires_at.isoformat(),
                    tokens.scope,
                    account_id,
                ),
            )

    def load(self, account_id: str) -> tuple[TokenSet, dict[str, str | None]] | None:
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM accounts WHERE account_id = ?", (account_id,)
            ).fetchone()
        if row is None:
            return None
        try:
            tokens = TokenSet(
                access_token=self._decrypt(row["access_token"]),
                refresh_token=self._decrypt(row["refresh_token"]),
                expires_at=datetime.fromisoformat(row["expires_at"]),
                scope=row["scope"],
            )
        except InvalidToken:
            # Encrypted with a different key: treat as not connected rather than crash.
            return None
        info = {
            "account_id": row["account_id"],
            "account_name": row["account_name"],
            "connected_at": row["connected_at"],
        }
        return tokens, info

    def clear(self, account_id: str) -> None:
        with self._lock, self._db:
            self._db.execute("DELETE FROM accounts WHERE account_id = ?", (account_id,))

    def _encrypt(self, value: SecretStr) -> bytes:
        return self._fernet.encrypt(value.get_secret_value().encode())

    def _decrypt(self, blob: bytes) -> SecretStr:
        return SecretStr(self._fernet.decrypt(blob).decode())


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
