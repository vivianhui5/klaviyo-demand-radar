from __future__ import annotations

from fastapi import APIRouter

from demand_radar import __version__
from demand_radar.api.deps import SettingsDep
from demand_radar.api.schemas import Health

router = APIRouter()


@router.get("/health", response_model=Health)
async def health(settings: SettingsDep) -> Health:
    """Async, so it answers on the event loop even while requests waiting on a
    loading store hold every threadpool worker."""
    return Health(
        status="ok",
        version=__version__,
        klaviyo_configured=settings.klaviyo_api_key is not None,
        data_source=settings.data_source,
    )
