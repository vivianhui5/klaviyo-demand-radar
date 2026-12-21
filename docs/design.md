# Design notes

How k:inventory is built, and the tradeoffs behind each choice.

## Data model: one daily panel

Every source (the simulated store, the public REES46 dataset, a live Klaviyo account) is reduced to one table: a row per product per day with the distinct profiles that showed each intent signal, units ordered, end-of-day stock, and an in-stock flag. The forecasting code only ever sees this table.

- **Distinct profiles, not raw events.** One shopper reloading a product page ten times is one unit of intent, not ten.
- **Every product gets every day, zero-filled.** A day with no activity is information. Leaving it out would bias averages upward.
- **Stock is part of the panel.** Days a product was sold out are flagged, because their zero orders are censored, not real zero demand.

## Forecast: explainable lead and conversion model

For each intent signal the model learns two numbers: how many days it leads orders, and how many orders each profile showing it turns into. A view nine days ago is a vote for an order today. Signal votes are combined, weighted by how well each signal tracked demand in training, then blended with a sales-only baseline using a weight chosen per product on training data.

**Why not gradient boosting or a neural forecaster?**
- Every number on screen has to be explainable in plain terms ("612 waitlist signups, leading orders by about 11 days"). A tree ensemble's feature importances don't give that.
- Products often have only a few months of history. A model with two parameters per signal fits that; a high-capacity model overfits it.
- Fitting is cheap: the whole store refits in well under a second, so a backtest with many rolling origins runs in a couple of seconds.

The cost is flexibility. The model assumes each signal has a single dominant lead and a roughly linear conversion. A direct multi-horizon regression (ridge on lagged signals per horizon) is the natural next step if more history is available. It would keep the explainability while modeling lead shapes more precisely.

**Pooled leads, per-product conversions.** Lead times are estimated by averaging lag-correlation curves across a category, where data is plentiful. Conversion rates stay per product, because scale differs between products. Picking a lead per product from 90 noisy days was unstable.

**Censored demand.** Sold-out days are excluded from every fit, so the model learns demand rather than the shadow of past stockouts. For reporting, lost demand on those days is the larger of the model's implied demand and the back-in-stock signups recorded that day.

**Back-in-stock is not a lead signal.** Signups only happen while a product is sold out, so as a predictor they mostly encode past stock levels. Including them made Blazers (60-day lead times for overseas tailoring, long stockouts) 93% *worse* than the baseline in backtests. Excluding them turned it into a 16% improvement. They now feed the lost-demand estimate and pre-order sizing instead.

**Fading past the lead.** Beyond a signal's lead there is no direct vote for that day. The latest implied level fades back to the baseline with a 14-day half-life. A sweep over half-lives of 7, 14 and 28 days on a held-out simulated store moved error by under a point, so the middle value was kept rather than tuned to one dataset.

**No look-ahead.** Smoothing is trailing-only, and the in-sample baseline used to pick the blend weight is lagged a week, so the weight isn't chosen by a baseline that has seen the answer.

## Evaluation

Rolling-origin backtest: fit on data up to each origin, forecast 30 days, score against what happened. Scoring uses true demand when known (simulation). Otherwise it uses orders on in-stock days only. The metric is weighted MAPE (total absolute error over total demand), so high-volume products count more and near-zero days don't blow up the ratio.

On two simulated stores (40 products including six end-of-season items with fading demand, 240 days, 30-day horizon, origins every 15 days):

| Store | All four signals | Recommended (views) | Sales-only error | Improvement |
|---|---|---|---|---|
| seed 7 | 24.5% | 22.7% | 31.9% | 29% |
| seed 11 | 25.8% | 23.9% | 32.3% | 26% |

Recovered leads match the simulator's hidden values within a day or two: views 8–9 days (true 9), email clicks 6 (true 7), cart adds 3 (true 4), checkouts 1–2 (true 2). On the seeded Klaviyo test account, with 180 days read back through the API, the backtest gives 47.4% error for the recommended signals (views alone) and 48.0% for all four, against 53.2% for sales-only (scored on in-stock orders, which are noisier than true demand), with leads of 8, 3, 1 and 5 days. The simulator is our own, so these numbers show the model does what it claims, not that real stores behave this way. The REES46 loader exists to check the leading-signal effect on real behavior data.

## Inventory decisions

Each product's forecast and stock position become one status, using only arithmetic a merchant can check by hand:

- **Runway**: days until on-hand stock runs out at forecast demand, interpolated within the day. Past the forecast horizon the last day's rate continues.
- **Short vs reorder**: a product is *short* when it runs out before a purchase order placed today could arrive. Some demand is then unavoidably unmet, so the job becomes shaping it. It needs a *reorder* when the restock can still land in time.
- **Reorder quantity**: order-up-to policy. Cover forecast demand over lead time plus a 14-day review period, add safety stock, subtract on-hand and open orders, then round up to the case pack.
- **Safety stock**: z × √(σ² · L + (e · D)²) with z = 1.65 (about a 95% service level). It combines two independent uncertainties over the L-day cover period. Day-to-day noise σ is measured from recent in-stock sales around their weekly mean, not from the model's own error estimate. The forecast's level can also be off by e, about 25% of cover demand D (the backtested error). The first version used only the noise term. The policy replay below showed that it under-protects: over a 74-day cover the forecast's level error doesn't average out the way daily noise does.
- **Overstock**: stock plus open orders beyond twice the cover target. Excess is reported in units and in capital tied up at unit cost.
- **Unknown stock is skipped.** Datasets with no inventory (REES46) get forecasts but no decisions; treating missing stock as zero would flag every product as sold out.

The forecast horizon for decisions is the longest lead time plus the review period (74 days for 60-day blazers), not the 30 days used for scoring.

## Policy replay: what better decisions are worth

The backtest scores forecasts. The replay scores *decisions*. It runs the same simulated store three times, with identical shopper demand (the same random draws), intent signals and supplier lead times. Only the purchasing policy changes:

- **naive**: the sales-based reorder rule the simulated store uses (reorder below 28-day average sales × lead time).
- **baseline**: k:inventory's inventory decisions fed the sales-only forecast.
- **k:inventory**: k:inventory's inventory decisions fed the intent forecast.

Every policy runs the naive rule for the first 90 days, so the models have history. The next 150 days are scored. Back-in-stock signups are drawn by inverting a shared uniform, so equal unmet demand produces equal signups under every policy.

| Store | Policy | Lost revenue | Stockout days | Avg stock value | Fill rate |
|---|---|---|---|---|---|
| seed 7 | naive | $599.8k | 370 | $1,045k | 93.5% |
| | baseline | $309.1k | 193 | $1,003k | 97.0% |
| | k:inventory | **$281.4k** | **178** | **$983k** | **97.2%** |
| seed 11 | naive | $756.8k | 378 | $950k | 91.5% |
| | baseline | $490.2k | 225 | $922k | 94.3% |
| | k:inventory | **$425.8k** | **212** | **$908k** | **95.0%** |

Two separate effects show up:

1. **Decision logic** (naive → baseline): planning around lead time plus a review period, counting open orders and sizing safety stock for forecast error cuts lost revenue by 35–48% *and* carries less stock.
2. **Klaviyo intent signals** (baseline → k:inventory): with identical decision logic, the intent forecast loses less revenue on both stores while carrying slightly less stock (about 2% less). The gain is 9% on seed 7 and 13% on seed 11. The size varies with how spiky a store's demand is: intent leads matter most when demand turns quickly.

Sweeping the service level (z from 0.5 to 2.33) traces each policy's tradeoff between lost revenue and stock. The intent forecast loses less revenue at every level on both stores (3–15% less on seed 7, 10–15% on seed 11) while carrying 1–4% less stock, so the advantage isn't an artifact of carrying more stock. The gap widens at higher service levels, where safety stock is sized from forecast error and a tighter forecast needs less of it.

## Demand-shaping plans

Planning is separated from execution. The planner returns `PlannedAction`s (kind, rationale, expected units and revenue, parameters) without calling Klaviyo, so plans can be shown, tested and approved before anything reaches a customer. Each action has a stable key, so executing a plan twice is a no-op.

| Status | Actions |
|---|---|
| Short | Pause promotional sends; redirect viewers to substitutes; VIP early access if demand is surging; expedited purchase order |
| Sold out | Pause promotions; substitutes; pre-orders for the back-in-stock waitlist, capped by incoming stock; purchase order |
| Reorder | Purchase order |
| Overstock | Target recent viewers who didn't buy, instead of a store-wide discount |

**Substitutes are allocated, not just suggested.** A healthy product's spare stock (on-hand minus its own cover and safety stock) is shared out among short products, most revenue at risk first. Once units are promised they're gone, so two short products never count the same spare units. Candidates must share a category and sit within ±30% on price.

**Response rates are placeholders.** Substitute take rate (35%), pre-order take rate (30%) and boost response (4%) size the expected impact. They're conservative guesses in one place, meant to be replaced by conversions measured from the Klaviyo flows once actions run.

## Executing plans in Klaviyo

Every action becomes writes to two documented, stable Klaviyo resources:

- **Catalog `custom_metadata`** carries the product's k:inventory state: `radar_promote`, `radar_substitutes` (comma-separated SKUs, since Klaviyo only accepts strings, numbers and booleans here), `radar_preorder_cap`, `radar_early_access`. Dry runs apply the same rule, so they fail where a live run would. Email templates and product feeds read these through Klaviyo's catalog lookup. A paused product drops out of promotional blocks, and a short product's email shows its substitutes.
- **A list per action** (for example `k:inventory | SKU-1001 | Substitutes | 2026-12-01`) holds its audience: recent viewers who didn't buy, the back-in-stock waitlist, or top customers. A flow triggered by joining the list sends the message.

The merchant designs the messages in Klaviyo's editor and k:inventory decides who gets which one and when. That split is deliberate. Brand voice and creative stay with the merchant, and the integration relies only on endpoints whose request shapes are documented. Creating campaigns directly via the Campaigns API was considered. Its message schema has changed across API revisions, and a list plus a flow covers the same need, so campaign drafts are deferred until they can be verified against a live account.

**Idempotency at two levels.** Each planned action has a stable key (kind, product, date). A SQLite audit log records every run, and a partial unique index allows only one successful live run per key, so re-running a plan is a no-op. Within an action, lists are looked up by name before being created, so a retry after a partial failure doesn't make a duplicate list. Adding a profile that's already on a list is harmless.

**Metadata is merged, not overwritten.** Klaviyo doesn't document whether a catalog PATCH merges or replaces `custom_metadata`. k:inventory reads the item, merges in only its `radar_*` keys and writes the result back, so fields set by the merchant or other apps survive. This is a read-modify-write, not atomic. That's acceptable because k:inventory is the only writer of its own keys and runs as one process.

**Dry runs use the same code path.** A recording writer stands in for the Klaviyo client, so a preview shows exactly the writes a live run would make. Dry runs are logged but never block a later live run.

**Purchase orders don't touch Klaviyo.** They go to suppliers, so they're recorded in the audit log for the purchase-order screen only.

## Choosing forecast signals

The forecast isn't tied to five fixed events. Any Klaviyo metric whose events name a product can be a signal, and the Forecasting page lets the merchant pick them, test a pick on past data, and save it. Until they do, the forecast uses our recommendation.

**Discovery.** On load, every metric that isn't already mapped (or an order metric) has its first 20 events sampled. If they carry a SKU, on the event or in an `Items` list, the metric becomes a signal with its own panel column (`metric_<name>`). The rest are listed with the reason they can't be used ("No events yet", "Its events don't name a product"). Sampling costs one request per metric; reading the whole metric just to decide would cost minutes.

**Recommendation, in two steps.**
1. *Screen* on the lag-correlation curve the model already computes: a signal needs a correlation of at least 0.3 with orders at its best lead. Back-in-stock is always screened out (it only happens while sold out; see above).
2. *Select* by forward selection on backtest error: start from the single screened signal with the lowest weighted MAPE, then each round add whichever remaining signal lowers it most, stopping once the best addition saves less than 0.2 points.

The second step changed the answer. Every standard signal passes the screen, but on both simulated stores and the live test account, views alone beats all four together (22.7% vs 24.5% on seed 7; 47.4% vs 48.0% live). The signals are driven by the same underlying demand, so the shorter-lead ones add little new information. Within a 30-day horizon they also fade back to the baseline sooner, which dilutes the 8-day view vote. Screening alone would have recommended all four. The first version tried signals once each in correlation order, which always started from views; after an Added to Wishlist event with an 18-day lead was seeded into the test account, it recommended wishlist plus views (45.7%) although wishlist alone scores 45.1%. Trying every remaining signal each round fixes that. Forward selection costs at most n(n+1)/2 backtests (about 10s on the demo store, about 3s live), runs once, and every result is cached by its signal set, so testing the same pick again is instant. The 0.2-point margin and the correlation screen guard against picking signals that only fit noise in the backtest windows. With only four windows this is a real risk, so the merchant sees the numbers and decides.

**Saving.** The choice is stored per data source in a small SQLite key-value table beside the audit log. Saving clears the cached analysis, briefs and backtest, so forecasts, decisions, actions and purchase orders all follow the new signals. A saved signal that later disappears from the account is dropped; if none are left, the recommendation is used.

**Per-metric event cache.** The event cache keeps one file per metric, so choosing a newly discovered metric fetches only that metric. All metrics' missing windows are still fetched through one shared worker pool. A first version looped over metrics, and the busiest metric's tail stopped overlapping the others: a cold load went from about 2m15s to 3m10s. Planning every metric's windows first and fetching them together restored it.

## API

FastAPI with typed response models, which double as the contract the frontend is built against (`/docs` serves it as OpenAPI).

| Endpoint | Returns |
|---|---|
| `GET /api/overview` | Store summary and every product's status, ranked by money at stake (revenue at risk plus capital tied up) |
| `GET /api/products/{sku}` | 120 days of history, forecast with per-signal contributions, the fitted model (leads, conversions, strengths) and planned actions |
| `GET /api/actions?mode=calm` | Planned Klaviyo actions with the last run status of each (purchase orders are under `/api/purchase-orders`) |
| `POST /api/actions/run` | Runs actions by key; `dry_run` defaults to true |
| `GET /api/activity` | The audit log |
| `GET /api/backtest` | WMAPE overall and per category, and recovered leads, for the signals in use |
| `GET /api/forecasting` | Every signal the account offers, scored, with the recommended and active sets and the metrics that can't be used |
| `POST /api/forecasting/evaluate` | Backtests a set of signals without saving it |
| `PUT /api/forecasting` | Saves the signals the forecast uses |
| `GET /api/purchase-orders` | Draft orders grouped by supplier |
| `GET /api/impact` | Policy replay totals: lost revenue saved, stockout days avoided, stock value freed (simulated stores only; about 12s cold, then cached) |

- **Load once, cache derived results.** The store is loaded on the first request. The analysis is computed once (about 0.2s cold, then about 5ms per request), and the backtest only when the backtest page asks for it (about 1.5s cold, then cached). A lock keeps concurrent first requests from doing the same work twice.
- **Live writes are opt-in twice.** A run is a dry run unless the request says otherwise, and live runs are refused (409) unless the store has a Klaviyo account to write to. The simulated demo store can preview every action but never writes.
- **CORS is restricted to the local frontend's origins**, with only GET, POST and PUT allowed.
- **Live accounts have no stock history.** Klaviyo stores current inventory only, so a live account's history can't mark past stockouts. Back-in-stock signups still show where demand went unmet. Keeping daily inventory snapshots from first connection onward fixes this going forward.

## Connecting an account (OAuth)

Merchants connect through Klaviyo's OAuth flow. A private key remains available for local development.

- **Authorization code with PKCE (S256)**, which Klaviyo requires for every client. Each authorization gets a fresh verifier and a random `state`. The verifier is stored encrypted under that state, can be used once, and expires after 10 minutes. A forged or replayed callback finds no state and is rejected.
- **Least-privilege scopes**: accounts, catalogs, events (read), flows, lists, metrics (read), profiles and templates. Flows and templates are there because each action drafts its email as a list-triggered flow; flows are only ever created as drafts. Nothing for campaigns or coupons, because k:inventory doesn't write them.
- **Tokens are encrypted at rest** with Fernet (authenticated encryption). The key lives only in the environment, so a copied database file is useless on its own, and a key change reads as "not connected" rather than a crash.
- **Refresh lives in the auth object.** The Klaviyo client asks its auth for headers on every request, so a `RefreshingTokenAuth` renews the access token two minutes before expiry and persists it. No caller has to think about expiry. Klaviyo doesn't document whether refresh tokens rotate, so a new one is kept if sent, otherwise the current one is reused. An `invalid_grant` on refresh means the merchant uninstalled the app, and the stored connection is cleared.
- **Disconnect revokes at Klaviyo** (which uninstalls the app) before forgetting the tokens locally.
- **No open redirects.** After the callback the browser goes to a frontend URL fixed in settings, never one taken from the request.
- **Disconnect requires a JSON body.** A cross-site form can't send `application/json` without a CORS preflight, which the origin allowlist refuses, so another site can't disconnect the account behind the merchant's back.
- **A workspace per connected account.** Connections are keyed by Klaviyo account id, and each account gets its own action log, settings and event cache. A signed cookie set only by the OAuth callback says which workspace a browser may open. Details in [deploy.md](deploy.md#demo-store-and-connected-stores).

## Klaviyo integration

- **Thin httpx client instead of the official SDK.** One place handles retries (429 and 5xx, honoring `Retry-After`), cursor pagination and auth. The same code path serves private API keys and OAuth tokens, and every call is mockable in tests.
- **Pinned API revision.** Klaviyo versions its API by date. Pinning it means responses can't change shape underneath us.
- **Bulk event jobs for seeding.** One request carries up to 1,000 events instead of one request per event, which matters under rate limits.
- **Idempotent writes.** Events carry stable `unique_id`s, so a retried or re-run job doesn't double-count.
- **Standard metric names.** Seeded events use Klaviyo's standard e-commerce metrics and property keys, so the demo account is read through exactly the same ingestion path as a real Shopify-connected account. Metric-to-signal mappings are configuration, so other integrations need no code changes.
- **A draft flow per action, not shared flows.** Each list an action builds gets its own list-triggered flow with one email written for that product, created through Klaviyo's flows API as a draft. The alternative is one standing flow per action type that reads the product from profile properties. That makes fewer flows, but a shopper in two actions at once would have one property overwrite the other, and the merchant couldn't review one product's email apart from the rest. Drafts keep a person in the loop: nothing reaches a shopper until someone presses "Review and turn on". The flow is created before profiles join the list, and re-runs find it by name.
- **History starts at the first event.** Asking Klaviyo for 180 days when the account holds 50 used to pad the panel with empty days, which looked like signal and orders moving together and pulled every learned lead toward zero. The panel now starts at the first day with events.
- **Parallel, sparse event reads.** A cursor can only be followed one page (200 events) at a time, so reading is bound by round trips, not bandwidth. Ingest splits each metric's window into 8 time slices read concurrently and asks only for the attributes it uses. On a seeded test account, 88k events went from 5 min 10 s to 1 min 24 s, still far below Klaviyo's read limit; the client's 429 backoff covers any burst.
- **Incremental event cache.** Six months of a busy account is ~500k events and about ten minutes of paging, so restarts were slow. Mapped event rows are kept on disk with the window they cover, and a load fetches only the days outside it, plus a one-day overlap at the recent end for late-arriving events. The tradeoff: an event written later with an old timestamp (a backfill) lands inside the cached window and is missed, so `seed` clears the cache, and so can deleting `.cache/`. Files are gzipped CSV rather than pickle so loading one can't run code, and are keyed by a hash of the account's metric ids and the mappings, so accounts never share a cache and no credential is involved.
- **Seeded shoppers are external ids, not emails.** Klaviyo accepts events for `example.com` addresses with a 202 and then silently discards them. External ids are kept, and no simulated profile can ever receive mail.
- **Drawn product images.** Each simulated product names a garment shape and a color, and `k-inventory draw-products` renders a matching SVG into the frontend's public folder. No stock photos or licenses are involved. Seeding sends each item's image as an absolute URL built from `FRONTEND_URL`, so images resolve wherever the frontend is hosted, and ingest reads `image_full_url` back for any catalog, seeded or real.
