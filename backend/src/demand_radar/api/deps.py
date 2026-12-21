"""Request dependencies. Everything they hand out lives on ``app.state``, set by ``create_app``."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request

from demand_radar.api.store import StoreService
from demand_radar.api.workspaces import StoreFailed, StoreLoading, Workspaces
from demand_radar.config import Settings
from demand_radar.oauth import Accounts


# The cheap ones are async so they run on the event loop, not the threadpool:
# /health must answer even while requests waiting on a loading store hold every worker.
async def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


async def get_workspaces(request: Request) -> Workspaces:
    return request.app.state.workspaces


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
WorkspacesDep = Annotated[Workspaces, Depends(get_workspaces)]


async def get_accounts(workspaces: WorkspacesDep) -> Accounts:
    if workspaces.accounts is None:
        raise HTTPException(503, "OAuth is not configured on this server")
    return workspaces.accounts


def get_service(request: Request, workspaces: WorkspacesDep) -> StoreService:
    """The store of the visitor's workspace: the demo store or their own account.

    Sync on purpose: it may wait for the store to load, which blocks.
    """
    try:
        return workspaces.store(workspaces.resolve(request))
    except StoreLoading as err:
        raise HTTPException(503, "store_loading", headers={"Retry-After": "3"}) from err
    except StoreFailed as err:
        raise HTTPException(502, "Couldn't read this Klaviyo account. Try again.") from err


AccountsDep = Annotated[Accounts, Depends(get_accounts)]
Service = Annotated[StoreService, Depends(get_service)]
