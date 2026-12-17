# Design notes

How Demand Radar is built, and the tradeoffs behind each choice.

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

**Back-in-stock is not a lead signal.** Signups only happen while a product is sold out, so as a predictor they mostly encode past stock levels. Including them made Outerwear (60-day lead times, long stockouts) 93% *worse* than the baseline in backtests. Excluding them turned it into a 16% improvement. They now feed the lost-demand estimate and pre-order sizing instead.

**Fading past the lead.** Beyond a signal's lead there is no direct vote for that day. The latest implied level fades back to the baseline with a 14-day half-life. A sweep over half-lives of 7, 14 and 28 days on a held-out simulated store moved error by under a point, so the middle value was kept rather than tuned to one dataset.

**No look-ahead.** Smoothing is trailing-only, and the in-sample baseline used to pick the blend weight is lagged a week, so the weight isn't chosen by a baseline that has seen the answer.

## Evaluation

Rolling-origin backtest: fit on data up to each origin, forecast 30 days, score against what happened. Scoring uses true demand when known (simulation). Otherwise it uses orders on in-stock days only. The metric is weighted MAPE (total absolute error over total demand), so high-volume products count more and near-zero days don't blow up the ratio.

On two simulated stores (24 products, 240 days, 30-day horizon, origins every 15 days):

| Store | Radar error | Sales-only error | Improvement |
|---|---|---|---|
| seed 7 | 22.8% | 26.9% | 15% |
| seed 11 | 23.7% | 29.5% | 20% |

Recovered leads match the simulator's hidden values within a day or two: views 9 days (true 9), email clicks 6–7 (true 7), cart adds 3–4 (true 4), checkouts 1 (true 2). The simulator is our own, so these numbers show the model does what it claims, not that real stores behave this way. The REES46 loader exists to check the leading-signal effect on real behavior data.

## Klaviyo integration

- **Thin httpx client instead of the official SDK.** One place handles retries (429 and 5xx, honoring `Retry-After`), cursor pagination and auth. The same code path serves private API keys and OAuth tokens, and every call is mockable in tests.
- **Pinned API revision.** Klaviyo versions its API by date. Pinning it means responses can't change shape underneath us.
- **Bulk event jobs for seeding.** One request carries up to 1,000 events instead of one request per event, which matters under rate limits.
- **Idempotent writes.** Events carry stable `unique_id`s, so a retried or re-run job doesn't double-count.
- **Standard metric names.** Seeded events use Klaviyo's standard e-commerce metrics and property keys, so the demo account is read through exactly the same ingestion path as a real Shopify-connected account. Metric-to-signal mappings are configuration, so other integrations need no code changes.
