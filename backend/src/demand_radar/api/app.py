"""HTTP API. Run locally with ``uv run uvicorn demand_radar.api.app:app --reload``."""

from fastapi import FastAPI

from demand_radar import __version__
from demand_radar.config import get_settings

app = FastAPI(title="Demand Radar", version=__version__)


@app.get("/health")
def health() -> dict[str, object]:
    settings = get_settings()
    return {
        "status": "ok",
        "version": __version__,
        "klaviyo_configured": settings.klaviyo_api_key is not None,
    }
