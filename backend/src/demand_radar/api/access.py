"""Shared access code for a hosted demo.

When ``DEMAND_RADAR_ACCESS_CODE`` is set, API calls need a cookie proving the
visitor typed the code. The cookie holds an HMAC of the code rather than the
code itself, so changing the code signs everyone out. Unset, nothing changes:
local development stays open.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import time
from collections import deque
from collections.abc import Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, SecretStr

COOKIE = "kinv_access"
COOKIE_MAX_AGE = 30 * 24 * 3600
# Reachable without the code: liveness checks, the gate itself, and Klaviyo's
# redirect back (protected by its own one-time state value).
OPEN_PATHS = frozenset({"/health", "/api/access", "/oauth/callback"})
# FastAPI's generated docs describe every endpoint, so they sit behind the code too.
DOC_PATHS = frozenset({"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"})
# Slows a single guesser; the limit below stops parallel ones.
FAILED_ATTEMPT_DELAY_SECONDS = 1.0
MAX_FAILURES = 10
FAILURE_WINDOW_SECONDS = 600
MAX_TRACKED_CLIENTS = 10_000  # bounds memory however many addresses guess


class AccessOut(BaseModel):
    required: bool
    granted: bool


class AccessIn(BaseModel):
    code: str


def _token(code: str) -> str:
    return hmac.new(code.encode(), b"k:inventory access", hashlib.sha256).hexdigest()


def _guarded(path: str) -> bool:
    if path in DOC_PATHS:
        return True
    return (path.startswith("/api/") or path.startswith("/oauth/")) and path not in OPEN_PATHS


def client_ip(request: Request) -> str:
    """The visitor's address: the first X-Forwarded-For hop behind the hosting proxy."""
    forwarded = request.headers.get("x-forwarded-for", "")
    first = forwarded.split(",")[0].strip()
    return first or (request.client.host if request.client else "unknown")


class FailureLimiter:
    """Counts wrong codes per client in a sliding window, in memory.

    One process serves the demo, so no shared store is needed. Clients whose
    failures have all expired are pruned, and the table is capped.
    """

    def __init__(
        self,
        max_failures: int = MAX_FAILURES,
        window_seconds: float = FAILURE_WINDOW_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max = max_failures
        self._window = window_seconds
        self._clock = clock
        self._failures: dict[str, deque[float]] = {}

    def _prune(self, now: float) -> None:
        for client in list(self._failures):
            times = self._failures[client]
            while times and times[0] <= now - self._window:
                times.popleft()
            if not times:
                del self._failures[client]

    def blocked(self, client: str) -> bool:
        self._prune(self._clock())
        return len(self._failures.get(client, ())) >= self._max

    def fail(self, client: str) -> None:
        if client not in self._failures and len(self._failures) >= MAX_TRACKED_CLIENTS:
            self._failures.pop(next(iter(self._failures)))  # the longest-tracked client
        self._failures.setdefault(client, deque()).append(self._clock())

    def succeed(self, client: str) -> None:
        self._failures.pop(client, None)


def install_access_gate(
    app: FastAPI, code: SecretStr | None, *, secure_cookies: bool = False
) -> None:
    """Add the gate's middleware and routes. A no-op gate when ``code`` is unset.

    ``secure_cookies`` forces the cookie's Secure flag (set when deployed), so it
    doesn't hang on a forwarded scheme header a client could spoof.
    """
    expected = _token(code.get_secret_value()) if code else None
    limiter = FailureLimiter()

    def granted(request: Request) -> bool:
        if expected is None:
            return True
        return hmac.compare_digest(request.cookies.get(COOKIE, ""), expected)

    @app.middleware("http")
    async def require_code(request: Request, call_next):  # type: ignore[no-untyped-def]
        if request.method != "OPTIONS" and _guarded(request.url.path) and not granted(request):
            return JSONResponse({"detail": "access_required"}, status_code=401)
        return await call_next(request)

    @app.get("/api/access", response_model=AccessOut)
    def access_status(request: Request) -> AccessOut:
        return AccessOut(required=expected is not None, granted=granted(request))

    @app.post("/api/access", status_code=204)
    async def unlock(body: AccessIn, request: Request) -> Response:
        if expected is None:
            return Response(status_code=204)
        client = client_ip(request)
        if limiter.blocked(client):
            return JSONResponse(
                {"detail": "Too many wrong codes. Try again in a few minutes."},
                status_code=429,
                headers={"Retry-After": str(FAILURE_WINDOW_SECONDS)},
            )
        if not hmac.compare_digest(_token(body.code.strip()), expected):
            limiter.fail(client)
            await asyncio.sleep(FAILED_ATTEMPT_DELAY_SECONDS)
            return JSONResponse({"detail": "That code isn't right"}, status_code=401)
        limiter.succeed(client)
        response = Response(status_code=204)
        response.set_cookie(
            COOKIE,
            expected,
            max_age=COOKIE_MAX_AGE,
            httponly=True,
            samesite="lax",
            secure=secure_cookies or request.url.scheme == "https",
        )
        return response
