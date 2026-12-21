"""HTTP API. Run locally with ``uv run uvicorn demand_radar.api.app:app --reload``."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from demand_radar import __version__
from demand_radar.api.access import install_access_gate
from demand_radar.api.frontend import serve_frontend
from demand_radar.api.routes import actions, connection, forecasting, health, store
from demand_radar.api.store import StoreService
from demand_radar.api.workspaces import SessionCookie, Workspaces
from demand_radar.config import Settings, get_settings
from demand_radar.oauth import Accounts, OAuthApp, OAuthClient, TokenStore

ROUTERS = (health.router, connection.router, store.router, actions.router, forecasting.router)


def accounts_from_settings(settings: Settings) -> Accounts | None:
    if not settings.oauth_configured:
        return None
    assert settings.klaviyo_client_id and settings.klaviyo_client_secret
    assert settings.token_encryption_key
    app = OAuthApp(
        settings.klaviyo_client_id, settings.klaviyo_client_secret, settings.oauth_redirect_uri
    )
    store = TokenStore(settings.token_db_path, settings.token_encryption_key)
    return Accounts(settings, OAuthClient(app), store)


def create_app(service: StoreService | None = None, accounts: Accounts | None = None) -> FastAPI:
    """Build the app. Pass ``service`` to serve it as the demo store (tests do);
    otherwise the demo store is loaded from settings on the first request.

    Routes read the settings and workspaces from ``app.state`` (see ``deps``).
    """
    settings = get_settings()
    workspaces = Workspaces(
        settings,
        accounts if accounts is not None else accounts_from_settings(settings),
        SessionCookie.from_settings(settings),
        demo=service,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        workspaces.warm()  # start loading the demo store before the first visitor
        yield
        workspaces.close()

    app = FastAPI(title="k:inventory", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.workspaces = workspaces
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["content-type"],
    )
    # Deployed (serving the built frontend) means https behind the host's proxy.
    install_access_gate(app, settings.access_code, secure_cookies=bool(settings.static_dir))
    for router in ROUTERS:
        app.include_router(router)
    if settings.static_dir:
        # Last: its catch-all route must not shadow the API.
        serve_frontend(app, settings.static_dir)
    return app


app = create_app()
