"""Planned Klaviyo actions: list, run, set aside, and the log of what ran."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from demand_radar.api import views
from demand_radar.api.deps import Service
from demand_radar.api.schemas import ActionOut, ActivityOut, RunOut, RunRequest, SkipRequest
from demand_radar.api.store import LiveRunsUnavailable

router = APIRouter()


@router.get("/api/actions", response_model=list[ActionOut])
def actions(svc: Service, mode: str | None = None) -> list[ActionOut]:
    return views.ranked_actions(svc, mode)


@router.post("/api/actions/run", response_model=list[RunOut])
def run_actions(body: RunRequest, svc: Service) -> list[RunOut]:
    try:
        results = svc.run(body.keys, dry_run=body.dry_run)
    except LiveRunsUnavailable as err:
        raise HTTPException(409, str(err)) from err
    except KeyError as err:
        raise HTTPException(404, f"unknown action keys: {err.args[0]}") from err
    return [RunOut.of(r) for r in results]


@router.post("/api/actions/skip", response_model=list[ActionOut])
def skip_actions(body: SkipRequest, svc: Service) -> list[ActionOut]:
    """Set suggestions aside (``skip``) or bring them back. Nothing touches Klaviyo."""
    planned = svc.actions_by_key()
    missing = [k for k in body.keys if k not in planned]
    if missing:
        raise HTTPException(404, f"unknown action keys: {', '.join(missing)}")
    for key in body.keys:
        x = planned[key]
        (svc.audit.skip if body.skip else svc.audit.restore)(x.kind, x.sku)
    return views.actions_out(svc, [planned[k] for k in body.keys])


@router.get("/api/activity", response_model=list[ActivityOut])
def activity(svc: Service, sku: str | None = None, limit: int = 100) -> list[ActivityOut]:
    return [ActivityOut.of(r) for r in svc.audit.history(sku, min(limit, 500))]
