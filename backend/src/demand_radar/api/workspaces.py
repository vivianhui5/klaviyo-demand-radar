"""Which store each visitor sees: the shared demo store, or their own account.

A signed cookie names the visitor's workspace. ``demo`` is shared by everyone;
``account:<id>`` is set only by the OAuth callback, in the browser that
connected that account, so nobody else can reach it. Without a cookie the
visitor gets the demo store and the frontend offers the choice.

Loaded stores stay in memory. The demo store is kept for good; connected
accounts are evicted least recently used first, so a burst of visitors can't
exhaust memory.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import logging
import secrets
import shutil
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from fastapi import Request, Response

from demand_radar.api.store import StoreService
from demand_radar.config import Settings
from demand_radar.oauth import Accounts
from demand_radar.oauth.connection import ACCOUNT_ID

log = logging.getLogger(__name__)

COOKIE = "kinv_workspace"
COOKIE_MAX_AGE = 30 * 24 * 3600
DEMO = "demo"
ACCOUNT_PREFIX = "account:"


@dataclass(frozen=True)
class Workspace:
    key: str
    chosen: bool  # False when the visitor hasn't picked yet (no valid cookie)

    @property
    def account_id(self) -> str | None:
        return self.key.removeprefix(ACCOUNT_PREFIX) if self.key != DEMO else None

    @staticmethod
    def for_account(account_id: str) -> Workspace:
        return Workspace(f"{ACCOUNT_PREFIX}{account_id}", chosen=True)


DEMO_UNCHOSEN = Workspace(DEMO, chosen=False)


class SessionCookie:
    """Signs the workspace key so a visitor can't name someone else's account."""

    def __init__(self, secret: bytes) -> None:
        self._secret = secret

    @classmethod
    def from_settings(cls, settings: Settings) -> SessionCookie:
        if settings.session_secret:
            return cls(settings.session_secret.get_secret_value().encode())
        if settings.token_encryption_key:
            # Derived, so one secret configures both; the label keeps the uses apart.
            key = settings.token_encryption_key.get_secret_value().encode()
            return cls(hmac.new(key, b"k:inventory session", hashlib.sha256).digest())
        # Nothing configured (local development): sessions last until a restart.
        return cls(secrets.token_bytes(32))

    def _sign(self, value: str) -> str:
        return hmac.new(self._secret, value.encode(), hashlib.sha256).hexdigest()

    def read(self, request: Request) -> str | None:
        raw = request.cookies.get(COOKIE, "")
        value, _, signature = raw.rpartition(".")
        if value and hmac.compare_digest(signature, self._sign(value)):
            return value
        return None

    def write(self, response: Response, request: Request, value: str) -> None:
        response.set_cookie(
            COOKIE,
            f"{value}.{self._sign(value)}",
            max_age=COOKIE_MAX_AGE,
            httponly=True,
            samesite="lax",
            secure=request.url.scheme == "https",
        )

    def clear(self, response: Response) -> None:
        response.delete_cookie(COOKIE)


class StoreLoading(Exception):
    """The workspace's store is still loading; ask again shortly."""


class StoreFailed(Exception):
    """Loading the workspace's store failed. The next request tries again."""


class Workspaces:
    """Resolves a visitor's workspace and keeps each workspace's store loaded once."""

    def __init__(
        self,
        settings: Settings,
        accounts: Accounts | None,
        cookie: SessionCookie,
        demo: StoreService | None = None,
        load_demo: Callable[[], StoreService] | None = None,
    ) -> None:
        self._settings = settings
        self.accounts = accounts
        self.cookie = cookie
        self._load_demo = load_demo or (lambda: StoreService.demo(settings))
        self._stores: OrderedDict[str, StoreService] = OrderedDict()
        if demo is not None:
            self._stores[DEMO] = demo
        self._lock = threading.Lock()  # guards the dicts below, never held while loading
        self._loading: dict[str, threading.Thread] = {}
        self._failures: dict[str, Exception] = {}

    def resolve(self, request: Request) -> Workspace:
        value = self.cookie.read(request)
        if value == DEMO:
            return Workspace(DEMO, chosen=True)
        if value and value.startswith(ACCOUNT_PREFIX) and self.accounts is not None:
            account_id = value.removeprefix(ACCOUNT_PREFIX)
            # A disconnected or uninstalled account falls back to the choice.
            if self.accounts.status(account_id).connected:
                return Workspace.for_account(account_id)
        return DEMO_UNCHOSEN

    def store(self, workspace: Workspace, wait_seconds: float | None = None) -> StoreService:
        """The workspace's store. The first call starts loading it in the background.

        Loading a live account reads hundreds of thousands of events and can take
        minutes, longer than a hosting proxy will hold a request open. So a request
        waits up to ``wait_seconds`` and then gets ``StoreLoading``, which the API
        answers as 503 and the frontend retries. Exactly one load runs per
        workspace however many requests arrive, which also keeps parallel readers
        from tripping Klaviyo's rate limit.
        """
        key = workspace.key
        with self._lock:
            if key in self._stores:
                self._stores.move_to_end(key)
                return self._stores[key]
            failure = self._failures.pop(key, None)
            if failure is not None:
                raise StoreFailed(str(failure)) from failure  # reported once; the next call retries
            thread = self._loading.get(key)
            if thread is None:
                thread = threading.Thread(
                    target=self._load_in_background, args=(workspace,), daemon=True
                )
                self._loading[key] = thread
                thread.start()
        thread.join(self._settings.store_wait_seconds if wait_seconds is None else wait_seconds)
        if thread.is_alive():
            raise StoreLoading(key)
        return self.store(workspace, wait_seconds=0)

    def warm(self) -> None:
        """Start loading the demo store, so the first visitor doesn't wait for it."""
        with contextlib.suppress(StoreLoading, StoreFailed):
            self.store(Workspace(DEMO, chosen=True), wait_seconds=0)

    def _load_in_background(self, workspace: Workspace) -> None:
        try:
            service = self._load(workspace)
        except Exception as err:  # surfaced to the next request, then retried
            log.exception("Loading %s failed", workspace.key)
            with self._lock:
                self._failures[workspace.key] = err
                self._loading.pop(workspace.key, None)
            return
        with self._lock:
            self._stores[workspace.key] = service
            self._loading.pop(workspace.key, None)
            self._evict()

    def _load(self, workspace: Workspace) -> StoreService:
        account_id = workspace.account_id
        if account_id is None:
            return self._load_demo()
        assert self.accounts is not None
        client = self.accounts.client(account_id)
        return StoreService.for_account(self._settings, client, self.folder(account_id))

    def _evict(self) -> None:
        accounts = [k for k in self._stores if k != DEMO]
        for key in accounts[: max(0, len(accounts) - self._settings.max_loaded_accounts)]:
            del self._stores[key]

    def forget(self, account_id: str) -> None:
        """Drop the account's loaded store and delete everything kept for it."""
        with self._lock:
            self._stores.pop(f"{ACCOUNT_PREFIX}{account_id}", None)
        shutil.rmtree(self.folder(account_id), ignore_errors=True)

    def reload(self, account_id: str) -> None:
        """Drop the loaded store so the next request reads the account again."""
        with self._lock:
            self._stores.pop(f"{ACCOUNT_PREFIX}{account_id}", None)

    def folder(self, account_id: str) -> Path:
        if not ACCOUNT_ID.match(account_id):
            raise ValueError(f"not a Klaviyo account id: {account_id!r}")
        return Path(self._settings.audit_db_path).resolve().parent / "accounts" / account_id
