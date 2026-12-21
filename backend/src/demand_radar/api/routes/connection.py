"""Connecting a Klaviyo account over OAuth, and choosing which store this browser sees."""

from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from demand_radar.api.deps import AccountsDep, SettingsDep, WorkspacesDep
from demand_radar.api.schemas import ConnectionOut, DisconnectRequest, WorkspaceRequest
from demand_radar.api.workspaces import DEMO, DEMO_UNCHOSEN, Workspace, Workspaces
from demand_radar.oauth import OAuthError

router = APIRouter()


def connection_out(workspaces: Workspaces, workspace: Workspace) -> ConnectionOut:
    accounts = workspaces.accounts
    return ConnectionOut.of(
        accounts.status(workspace.account_id) if accounts is not None else None,
        oauth_configured=accounts is not None,
        workspace="account" if workspace.account_id else "demo",
        chosen=workspace.chosen,
    )


@router.get("/oauth/start")
def oauth_start(accounts: AccountsDep) -> RedirectResponse:
    return RedirectResponse(accounts.start(), status_code=302)


@router.get("/oauth/callback")
def oauth_callback(
    request: Request,
    accounts: AccountsDep,
    workspaces: WorkspacesDep,
    settings: SettingsDep,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    target = f"{settings.frontend_url.rstrip('/')}/connect"

    def failed(reason: str) -> RedirectResponse:
        # Encoded: the reason comes from the query string or Klaviyo, not from us.
        return RedirectResponse(f"{target}?{urlencode({'error': reason})}", status_code=302)

    if error or not code or not state:
        return failed(error or "missing_code")
    try:
        status = accounts.finish(code, state)
    except ValueError:
        return failed("invalid_state")
    except OAuthError as err:
        return failed(err.error)
    assert status.account_id is not None
    workspaces.reload(status.account_id)  # a reconnect reads the account afresh
    response = RedirectResponse(f"{target}?connected=1", status_code=302)
    # Only this browser gets the cookie, so only it can open this account's store.
    workspace = Workspace.for_account(status.account_id)
    workspaces.cookie.write(response, request, workspace.key)
    return response


@router.get("/api/connection", response_model=ConnectionOut)
def connection_status(request: Request, workspaces: WorkspacesDep) -> ConnectionOut:
    return connection_out(workspaces, workspaces.resolve(request))


@router.post("/api/workspace", response_model=ConnectionOut)
def choose_workspace(
    body: WorkspaceRequest, request: Request, response: Response, workspaces: WorkspacesDep
) -> ConnectionOut:
    """Open the shared demo store, or go back to the choice (``none``).

    Your own account is opened only by connecting it, never named here.
    """
    if body.workspace == "demo":
        workspaces.cookie.write(response, request, DEMO)
        return connection_out(workspaces, Workspace(DEMO, chosen=True))
    workspaces.cookie.clear(response)
    return connection_out(workspaces, DEMO_UNCHOSEN)


@router.post("/api/connection/disconnect", response_model=ConnectionOut)
def disconnect(
    body: DisconnectRequest,
    request: Request,
    response: Response,
    accounts: AccountsDep,
    workspaces: WorkspacesDep,
) -> ConnectionOut:
    """Revoke this visitor's account and delete what k:inventory kept for it.

    The JSON body is required on purpose: a cross-site form can't send one
    without a CORS preflight, which the origin allowlist blocks.
    """
    account_id = workspaces.resolve(request).account_id
    if account_id is None:
        raise HTTPException(409, "No Klaviyo account is connected in this browser")
    try:
        accounts.disconnect(account_id)
    except OAuthError as err:
        raise HTTPException(502, f"Klaviyo refused the revoke: {err.error}") from err
    workspaces.forget(account_id)
    workspaces.cookie.clear(response)
    return connection_out(workspaces, DEMO_UNCHOSEN)
