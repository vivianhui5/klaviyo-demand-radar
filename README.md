# k:inventory

Klaviyo sees what shoppers want before they buy it. k:inventory turns that intent into per-product inventory decisions, then acts on them through Klaviyo.

Built for the Klaviyo Winter Hackathon 2027.

## Demo

The live demo URL and its access code are in the submission form.

Video: (link to be added by the owner)

## The problem

Retailers stock out of what customers want and overstock what they don't. Most inventory tools forecast from past orders, so they react only after demand has already moved. Klaviyo sees that movement first: product views, wishlist adds, cart adds, started checkouts, back-in-stock signups and email clicks all happen before an order.

For a merchant, a stockout is lost revenue and a disappointed customer, and overstock is cash tied up on the shelf that often ends in a store-wide discount. Both come from the same gap: buying and marketing decisions made without the demand signals the store already collects.

## How it works

- **Forecast** each product's demand from Klaviyo intent events. The model learns how many days each signal leads orders and how many orders it turns into, blends that with a sales-only baseline, and is checked by a rolling backtest against what actually sold.
- **Decide** per product by comparing the forecast with stock on hand and the supplier's lead time: short, sold out, reorder, overstocked or healthy, with the revenue at risk or capital tied up.
- **Act** through Klaviyo. For a short product: stop promoting it, point viewers to in-stock substitutes and take pre-orders from the waitlist. For an overstocked one: target only the shoppers who viewed it and didn't buy. Each action builds a Klaviyo list, writes the product's state to catalog metadata, and drafts a list-triggered flow with its email for the merchant to review and turn on.
- **Order** from suppliers: reorder quantities are grouped into draft purchase orders per supplier.

Every action can be previewed as a dry run first. On two simulated stores, the intent forecast's 30-day error was 26–29% lower than the sales-only baseline in backtests; the numbers and their limits are in [docs/design.md](docs/design.md#evaluation).

## Klaviyo APIs used

| API | What k:inventory uses it for |
|---|---|
| OAuth (authorization code with PKCE, refresh, revoke) | Merchants connect their own account; tokens are encrypted at rest |
| Accounts | Identify the connected account, which keys its private workspace |
| Metrics | Find the intent metrics an account has, including custom ones whose events name a product |
| Events | Read intent and order events per metric to build the daily demand history |
| Events (bulk import jobs) | `k-inventory seed` loads a simulated store into a Klaviyo test account |
| Catalogs | Read products, prices, images and inventory; write each product's state to `custom_metadata` (promote or pause, substitutes, pre-order cap) |
| Lists and Profiles | One list per action holding its audience (recent viewers who didn't buy, the back-in-stock waitlist, top customers) |
| Templates and Flows | One email template and one list-triggered flow per action, created as a draft |

The requested OAuth scopes are listed in [docs/deploy.md](docs/deploy.md#setting-up-the-klaviyo-oauth-app).

## How AI was used

There is no AI or LLM in the product. Forecasting is a statistical model: per-signal lead times and conversion rates, weighted by how well each signal tracked past demand and blended with a sales-only baseline. Signal selection is forward selection on backtest error. Emails are templates filled with the product's details.

Development: built with the help of an AI coding assistant (Claude Code) for implementation, testing and review.

## Run it locally

Requires Python 3.12+, [uv](https://docs.astral.sh/uv/) and Node 20.19+.

```bash
# Terminal 1: API on port 8000
cd backend && uv sync && uv run uvicorn demand_radar.api.app:app --reload

# Terminal 2: app on port 3000
cd frontend && npm install && npm run dev
```

Open http://localhost:3000.

By default it runs on a simulated demo store, so no Klaviyo account is needed. Connecting a real account, with a private API key and/or OAuth, is optional: copy [.env.example](.env.example) to `backend/.env` and see [docs/deploy.md](docs/deploy.md).

Tests and lint, from the repo root:

```bash
(cd backend && uv run pytest && uv run ruff check . && uv run ruff format --check .)
(cd frontend && npm run lint && npm run typecheck && npm test && npm run build)
```

## Architecture

```
backend/    Python (FastAPI): Klaviyo client, ingestion, forecasting, decisions, execution, API
frontend/   React (Vite + TypeScript)
docs/       design.md (how it works and why), deploy.md (Klaviyo setup and deploying)
```

- **One origin.** The API serves the built frontend, and the dev server proxies to the API, so there's no CORS and cookies just work.
- **Background store loading.** A live account can take minutes to read, so stores load in a background thread and the app shows progress instead of timing out.
- **Per-account workspaces.** Each connected account gets its own action log, settings and event cache, opened only by the browser that connected it.
- **Audit log and idempotent live runs.** Every run is recorded, each action has a stable key, and only one successful live run per key is allowed, so re-running a plan is a no-op.

Details and tradeoffs: [docs/design.md](docs/design.md) and [docs/deploy.md](docs/deploy.md).

## Guided tour

*Take the tour* in the sidebar walks through the app page by page on live data. Hide it (the eye button, or Esc) to use the page freely, then *Resume tour* to continue. `?tour=N` opens it at step N, for example http://localhost:3000/?tour=9.

## License

[MIT](LICENSE)
