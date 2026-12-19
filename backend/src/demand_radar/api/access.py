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

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, SecretStr

COOKIE = "kinv_access"
COOKIE_MAX_AGE = 30 * 24 * 3600
# Reachable without the code: liveness checks, the gate itself, and Klaviyo's
# redirect back (protected by its own one-time state value).
OPEN_PATHS = frozenset({"/health", "/api/access", "/oauth/callback"})
# Slows guessing without needing a rate-limit store.
FAILED_ATTEMPT_DELAY_SECONDS = 1.0


class AccessOut(BaseModel):
    required: bool
    granted: bool


class AccessIn(BaseModel):
    code: str


def _token(code: str) -> str:
    return hmac.new(code.encode(), b"k:inventory access", hashlib.sha256).hexdigest()


def _guarded(path: str) -> bool:
    return (path.startswith("/api/") or path.startswith("/oauth/")) and path not in OPEN_PATHS


def install_access_gate(app: FastAPI, code: SecretStr | None) -> None:
    """Add the gate's middleware and routes. A no-op gate when ``code`` is unset."""
    expected = _token(code.get_secret_value()) if code else None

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
        if not hmac.compare_digest(_token(body.code.strip()), expected):
            await asyncio.sleep(FAILED_ATTEMPT_DELAY_SECONDS)
            return JSONResponse({"detail": "That code isn't right"}, status_code=401)
        response = Response(status_code=204)
        response.set_cookie(
            COOKIE,
            expected,
            max_age=COOKIE_MAX_AGE,
            httponly=True,
            samesite="lax",
            secure=request.url.scheme == "https",
        )
        return response
