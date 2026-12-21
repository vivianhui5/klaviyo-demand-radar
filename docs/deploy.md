# Running against Klaviyo and deploying

Operational detail behind the [README](../README.md): connecting a real Klaviyo account, how the demo and connected stores work, and how to deploy. For how the forecasting and decisions work, see [design.md](design.md).

The package and CLI are named `k-inventory`. The Python module (`demand_radar`) and the `DEMAND_RADAR_` environment variable prefix keep the project's original codename, so imports and existing deployments didn't have to change.

## Using a real Klaviyo account locally

Copy `.env.example` to `backend/.env`. The file is git-ignored; the API key is read from the environment and never committed.

- **Private API key.** Set `DEMAND_RADAR_KLAVIYO_API_KEY` and `DEMAND_RADAR_DATA_SOURCE=klaviyo`. The demo store then reads that account instead of the simulated store.
- **OAuth.** Set the OAuth app variables (see [Setting up the Klaviyo OAuth app](#setting-up-the-klaviyo-oauth-app)) and the first screen offers *Connect your Klaviyo store*.

Actions run as dry runs unless a request explicitly asks for a live run. Live runs are refused unless the store has a Klaviyo account to write to, so the simulated store can preview every action but never writes.

With the API running, http://127.0.0.1:8000/docs serves the interactive API reference. `npm run gen:api` in `frontend/` regenerates `src/api/schema.d.ts` from it. The dev server proxies `/api`, `/oauth` and `/health` to the API, so the app and API share one origin as they do in production. Set `VITE_API_URL` (see `frontend/.env.example`) only to point at another API.

### Loading a Klaviyo test account

The `k-inventory` CLI fills a Klaviyo test account with the simulated store, so the app can read it back through the same path as a real store:

```bash
cd backend
uv run k-inventory simulate --out data/sim
uv run k-inventory seed --sim data/sim --max-profiles 200
uv run k-inventory --help    # also: draw-products, ingest, rees46, reset-history
```

`seed` uploads the catalog and sends events through Klaviyo's bulk event import. Seeded shoppers use external ids rather than email addresses, so no simulated profile can receive mail.

## Demo store and connected stores

When OAuth is configured, the first screen offers two choices:

- **Explore the demo store.** One store shared by everyone. It reads the server's private API key account, or a simulated store when `DEMAND_RADAR_DATA_SOURCE=demo`. Anyone can preview and run actions on it, so treat that account as public.
- **Connect your Klaviyo store.** Klaviyo's OAuth consent screen, then your own account's data. Only the browser that connected it can open it.

Without OAuth configured (the local default), there is no choice: the demo store opens directly.

**Privacy.** A signed HttpOnly cookie, `kinv_workspace`, names the visitor's workspace: `demo`, or the connected account. Only the OAuth callback sets an account cookie, and only in the browser that went through consent, so a visitor can't name someone else's account. The cookie is HMAC-signed with `DEMAND_RADAR_SESSION_SECRET`, or with a key derived from `DEMAND_RADAR_TOKEN_ENCRYPTION_KEY` when that is unset. Tokens are stored encrypted in `tokens.sqlite`, keyed by Klaviyo account id. Each account gets its own action log, settings and event cache in `accounts/<account_id>/`, next to the audit database. Disconnecting revokes the grant at Klaviyo and deletes that folder. If the merchant uninstalls the app, the tokens are forgotten the next time a refresh fails, and that browser goes back to the first screen.

**Loading.** A live account can take minutes to read, longer than a hosting proxy holds a request open. So stores load in a background thread, one load per store however many requests arrive. A request waits up to `DEMAND_RADAR_STORE_WAIT_SECONDS` (default 20), then gets `503 store_loading` with `Retry-After`. The frontend retries every 3 seconds and shows "Reading the store from Klaviyo…". The demo store starts loading when the server starts.

**Memory.** Loaded stores stay in memory. The demo store is always kept. Up to `DEMAND_RADAR_MAX_LOADED_ACCOUNTS` (default 3) connected accounts are kept too, and the least recently used one is dropped when another loads. A dropped account loads again on its next visit, fetching only new days thanks to its event cache.

**Tradeoffs.**

- Stores live in an in-memory LRU inside the single worker, not a shared cache like Redis. Simpler and fast, but capacity is bounded by one machine's memory and a restart reloads everything.
- Each account gets its own SQLite folder instead of one multi-tenant database. Isolation is a directory boundary and deleting an account is `rm -rf`, but there is no cross-account querying and it only works on one machine with a volume.
- The workspace is a signed cookie, not a server-side session. No session table to store or expire, but a cookie can't be revoked on its own before it expires (30 days); disconnecting removes the tokens, which is what makes an old cookie useless.

## Deploying

The `Dockerfile` builds one image: the API serves the built frontend from the same origin, so there's no CORS and the browser always sends the access cookie. `railway.json` deploys it to [Railway](https://railway.com) with a health check on `/health`.

1. Create a service from this repo and attach a volume at `/data`. The action log, connected tokens and the cached Klaviyo events live there, so they survive redeploys.
2. Set the variables from `.env.example`, plus:
   - `DEMAND_RADAR_ACCESS_CODE`: visitors type this once before the app loads. Anyone who has the URL could otherwise run live actions on the demo store's account. The API answers `401` without the cookie, except `/health` and the OAuth callback (which has its own one-time state check).
   - For *Connect your Klaviyo store*: `DEMAND_RADAR_KLAVIYO_CLIENT_ID`, `DEMAND_RADAR_KLAVIYO_CLIENT_SECRET` and `DEMAND_RADAR_TOKEN_ENCRYPTION_KEY` (see below), plus `DEMAND_RADAR_FRONTEND_URL` and `DEMAND_RADAR_OAUTH_REDIRECT_URI`: the public URL, and that URL plus `/oauth/callback`. Without them only the demo store is offered.
   - `DEMAND_RADAR_SESSION_SECRET` is optional. When unset, the workspace cookie is signed with a key derived from the token encryption key. Set it to rotate cookies without touching stored tokens. Keep the token encryption key stable: changing it makes stored tokens unreadable.
3. Deploy with `railway up`.

It runs a single worker on purpose. Each store is loaded into memory once (a live account means hundreds of thousands of events), so a second worker would load it again and split the action log's view of state.

To run the image anywhere else:

```bash
docker build -t k-inventory .
docker run -p 8000:8000 --env-file backend/.env k-inventory
```

### Setting up the Klaviyo OAuth app

1. In Klaviyo, go to https://www.klaviyo.com/manage-apps and create an app.
2. Copy its client ID and client secret.
3. Set the redirect URL allowlist to `<public URL>/oauth/callback`, for example `https://your-app.up.railway.app/oauth/callback`. Klaviyo matches it exactly. Several URLs are allowed, separated by spaces or newlines; add `http://localhost:3000/oauth/callback` for local development (the dev server proxies it to the API).
4. Choose the scopes the app requests (`SCOPES` in `backend/src/demand_radar/oauth/flow.py`): `accounts:read`, `catalogs:read`, `catalogs:write`, `events:read`, `flows:read`, `flows:write`, `lists:read`, `lists:write`, `metrics:read`, `profiles:read`, `profiles:write`, `templates:read`, `templates:write`.
5. Set the variables on the server:
   - `DEMAND_RADAR_KLAVIYO_CLIENT_ID` and `DEMAND_RADAR_KLAVIYO_CLIENT_SECRET`: from step 2.
   - `DEMAND_RADAR_TOKEN_ENCRYPTION_KEY`: generate with `uv run python -m demand_radar.oauth.keygen`.
   - `DEMAND_RADAR_OAUTH_REDIRECT_URI`: the callback from step 3, for example `https://your-app.up.railway.app/oauth/callback`.

The app doesn't need to be listed in Klaviyo's marketplace. Klaviyo's docs say an app "does not have to be listed" to share its install URL with other accounts.

## Resetting the action log before a demo

`uv run k-inventory reset-history` clears the action log and skips, so every suggestion is back to *To review*. Anything a live run already changed in Klaviyo stays as it is. On Railway, run it with `railway ssh` inside the container.
