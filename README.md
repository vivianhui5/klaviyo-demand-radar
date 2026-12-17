# Demand Radar

Klaviyo knows what customers want before they buy it. Demand Radar turns that signal into inventory decisions, then acts on them through Klaviyo.

- **Forecast**: per-product demand from Klaviyo intent events (product views, cart adds, checkouts, back-in-stock signups, email clicks), not just past sales.
- **Decide**: compare the forecast with stock on hand and supplier lead time, and flag products that will sell out or sit on the shelf.
- **Act**: shape demand to match supply through Klaviyo. When supply is short, stop promoting the item, redirect shoppers to alternatives and take pre-orders. When it's overstocked, target only the shoppers who showed interest.

Built for the Klaviyo Winter Hackathon 2027.

## Repository layout

```
backend/    Python service: Klaviyo client, data pipeline, forecasting, API
frontend/   React app (Vite + TypeScript) for the Klaviyo app UI
mockups/    Static UI mockups and a Figma-style board (see mockups/README.md)
```

## Local setup

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
cd backend
uv sync
cp ../.env.example .env   # then add your Klaviyo private API key
uv run pytest
uv run uvicorn demand_radar.api.app:app --reload
```

By default the API serves a simulated demo store, so no Klaviyo account is needed to try it. Open http://127.0.0.1:8000/docs for the interactive API reference, or start with http://127.0.0.1:8000/api/overview.

To use a real account, set `DEMAND_RADAR_DATA_SOURCE=klaviyo` and the private API key in `backend/.env`. Actions run as dry runs unless a request explicitly asks for a live run.

The API key is read from the environment and never committed. `.env` is git-ignored.

## Frontend

Requires Node 20.19+. With the API running on port 8000:

```bash
cd frontend
npm install
npm run dev        # http://localhost:3000
```

Set `VITE_API_URL` (see `frontend/.env.example`) to point at another API. `npm run gen:api` regenerates `src/api/schema.d.ts` from the running API's OpenAPI document. Checks: `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`.
