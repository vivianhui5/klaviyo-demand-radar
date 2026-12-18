"""The intent forecast.

For each intent signal we learn two numbers: how many days it leads orders,
and how many orders each profile showing it turns into. A view nine days ago
is a vote for an order today. Each signal's votes become a demand estimate,
the estimates are combined by how well each signal tracked demand in the past,
and the result is blended with the sales-only baseline by a weight chosen on
the training data. Weak signals get little weight, so a category without
useful intent falls back to the baseline instead of adding noise.

Why this shape instead of a black-box model:
- Every forecast can be explained in the product's terms ("612 waitlist
  signups, which lead orders by 11 days").
- It needs only a few months of history per product.
- Lead times are pooled across a category, where data is plentiful; the
  conversion rate stays per product, where scale differs.

Censored demand: days a product was sold out show zero orders even when people
wanted it. Those days are left out of every fit, so the model learns demand,
not the shadow of past stockouts, and it can estimate the sales that were lost.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from demand_radar.data.panel import INTENT_SIGNALS, Signal
from demand_radar.forecast.baseline import baseline_forecast

MAX_LEAD = 21
SMOOTH_DAYS = 7
DECAY_HALF_LIFE = 14.0  # days for an intent surge to fade back to baseline past its lead
MIN_TRAIN_DAYS = 56

# Back-in-stock signups only happen while a product is sold out, so as a leading
# indicator they mostly encode past stock levels, not future demand. In
# backtests, using them as a lead signal made long-lead-time categories worse
# than the baseline. They are used instead as a floor on lost demand during
# stockouts and to size pre-orders.
FORECAST_SIGNALS: tuple[str, ...] = tuple(s for s in INTENT_SIGNALS if s != Signal.BACK_IN_STOCK)


@dataclass(frozen=True)
class SignalFit:
    signal: str
    lead_days: int
    conversion: float  # orders per profile showing the signal
    strength: float  # squared correlation with later demand, 0..1


@dataclass(frozen=True)
class SkuModel:
    sku: str
    signals: tuple[SignalFit, ...]
    intent_weight: float  # 0 = pure baseline, 1 = pure intent


@dataclass
class Forecast:
    sku: str
    as_of: pd.Timestamp
    dates: pd.DatetimeIndex
    radar: np.ndarray
    baseline: np.ndarray
    contributions: dict[str, np.ndarray] = field(default_factory=dict)
    model: SkuModel | None = None
    lost_units_30d: float = 0.0


def smooth(x: np.ndarray, days: int = SMOOTH_DAYS) -> np.ndarray:
    """Trailing mean, so a value only uses information up to that day."""
    if days <= 1:
        return x.astype(float)
    c = np.cumsum(np.insert(x.astype(float), 0, 0.0))
    idx = np.arange(len(x))
    lo = np.maximum(0, idx + 1 - days)
    return (c[idx + 1] - c[lo]) / (idx + 1 - lo)


def trailing_level(
    orders: np.ndarray, valid: np.ndarray, window: int = 28, gap: int = 7
) -> np.ndarray:
    """Baseline level known ``gap`` days earlier: mean of in-stock orders over ``window`` days.

    Used to score the blend weight in-sample without letting the baseline peek
    at the days it is being compared on.
    """
    o = np.where(valid, orders, 0.0)
    n = valid.astype(float)
    co, cn = np.cumsum(np.insert(o, 0, 0.0)), np.cumsum(np.insert(n, 0, 0.0))
    idx = np.arange(len(orders))
    hi = np.maximum(idx + 1 - gap, 0)
    lo = np.maximum(hi - window, 0)
    count = cn[hi] - cn[lo]
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(count > 0, (co[hi] - co[lo]) / count, np.nan)


def lag_correlations(
    signal: np.ndarray, demand: np.ndarray, valid: np.ndarray, max_lead: int = MAX_LEAD
) -> np.ndarray:
    """corr(signal[t], demand[t + lag]) for lag = 0..max_lead, on valid target days."""
    s = smooth(signal)
    d = smooth(demand)
    out = np.full(max_lead + 1, np.nan)
    for lag in range(max_lead + 1):
        x, y, ok = s[: len(s) - lag], d[lag:], valid[lag:]
        x, y = x[ok], y[ok]
        if len(x) > 14 and x.std() > 0 and y.std() > 0:
            out[lag] = np.corrcoef(x, y)[0, 1]
    return out


def pooled_leads(
    panel: pd.DataFrame,
    groups: dict[str, str] | None = None,
    signals: Sequence[str] = FORECAST_SIGNALS,
) -> dict[str, dict]:
    """Best lead per signal for each group of products (category, or all).

    Averaging correlation curves across products in a group is much more stable
    than picking a lead per product from a few months of noisy data.
    """
    groups = groups or {}
    curves: dict[tuple[str, str], list[np.ndarray]] = {}
    for sku, g in panel.groupby("sku", sort=False):
        group = groups.get(sku, "all")
        demand = g[Signal.ORDER].to_numpy(float)
        valid = g["in_stock"].to_numpy(bool)
        for signal in signals:
            if signal not in g:
                continue
            curve = lag_correlations(g[signal].to_numpy(float), demand, valid)
            curves.setdefault((group, signal), []).append(curve)

    leads: dict[str, dict] = {}
    for (group, signal), cs in curves.items():
        stacked = np.vstack(cs)
        if np.isnan(stacked).all():
            continue
        mean_curve = np.nanmean(stacked, axis=0)
        if np.isnan(mean_curve).all():
            continue
        lag = int(np.nanargmax(mean_curve))
        leads.setdefault(group, {})[signal] = {"lead": lag, "corr": float(mean_curve[lag])}
    return leads


def fit_sku(sku_frame: pd.DataFrame, leads: dict[str, dict]) -> SkuModel:
    """Learn conversions per signal and the intent/baseline blend for one product."""
    sku = str(sku_frame["sku"].iloc[0])
    demand = sku_frame[Signal.ORDER].to_numpy(float)
    valid = sku_frame["in_stock"].to_numpy(bool)

    fits: list[SignalFit] = []
    for signal, info in leads.items():
        lead = info["lead"]
        corr = info["corr"]
        if corr <= 0.1:
            continue
        s = smooth(sku_frame[signal].to_numpy(float))
        x, y, ok = s[: len(s) - lead], demand[lead:], valid[lead:]
        denom = x[ok].sum()
        if denom <= 0:
            continue
        fits.append(SignalFit(signal, lead, float(y[ok].sum() / denom), float(corr**2)))

    weight = 0.0
    if fits and len(demand) >= MIN_TRAIN_DAYS:
        fitted = _in_sample_intent(sku_frame, fits)
        base = trailing_level(demand, valid)
        target = smooth(demand)
        mask = valid & ~np.isnan(fitted) & ~np.isnan(base)
        mask[: MAX_LEAD + SMOOTH_DAYS] = False
        if mask.sum() > 14:
            errors = {
                w: np.abs(w * fitted[mask] + (1 - w) * base[mask] - target[mask]).sum()
                for w in np.linspace(0, 1, 11)
            }
            weight = float(min(errors, key=errors.get))
    return SkuModel(sku=sku, signals=tuple(fits), intent_weight=weight)


def _signal_estimate(sku_frame: pd.DataFrame, fit: SignalFit) -> np.ndarray:
    """Demand implied by one signal on each day, from that signal ``lead`` days earlier."""
    s = smooth(sku_frame[fit.signal].to_numpy(float))
    est = np.full(len(s), np.nan)
    est[fit.lead_days :] = fit.conversion * s[: len(s) - fit.lead_days]
    return est


def _combine(estimates: Iterable[tuple[np.ndarray, float]]) -> np.ndarray:
    num, den = None, None
    for est, w in estimates:
        e = np.nan_to_num(est)
        m = (~np.isnan(est)).astype(float) * w
        num = e * m if num is None else num + e * m
        den = m if den is None else den + m
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(den > 0, num / den, np.nan)


def _in_sample_intent(sku_frame: pd.DataFrame, fits: Iterable[SignalFit]) -> np.ndarray:
    return _combine((_signal_estimate(sku_frame, f), f.strength) for f in fits)


def predict_sku(sku_frame: pd.DataFrame, model: SkuModel, horizon: int = 30) -> Forecast:
    """Forecast ``horizon`` days after the last row of ``sku_frame``."""
    demand = sku_frame[Signal.ORDER].to_numpy(float)
    valid = sku_frame["in_stock"].to_numpy(bool)
    dates = pd.DatetimeIndex(sku_frame["date"])
    future = pd.date_range(dates[-1] + pd.Timedelta(days=1), periods=horizon, freq="D")
    base = baseline_forecast(demand, valid, dates, horizon)
    base_now = base.mean() if len(base) else 0.0

    contributions: dict[str, np.ndarray] = {}
    per_signal: list[tuple[np.ndarray, float]] = []
    for fit in model.signals:
        s = smooth(sku_frame[fit.signal].to_numpy(float))
        est = np.empty(horizon)
        last_known = fit.conversion * s[-1]
        for k in range(1, horizon + 1):
            source = len(s) - 1 + k - fit.lead_days
            if source <= len(s) - 1:
                est[k - 1] = fit.conversion * s[source]
            else:
                # Past the lead we have no direct vote; let the surge fade to baseline.
                fade = 0.5 ** ((source - (len(s) - 1)) / DECAY_HALF_LIFE)
                est[k - 1] = base_now + (last_known - base_now) * fade
        contributions[fit.signal] = est
        per_signal.append((est, fit.strength))

    intent = _combine(per_signal) if per_signal else np.full(horizon, np.nan)
    intent = np.where(np.isnan(intent), base, intent)
    radar = model.intent_weight * intent + (1 - model.intent_weight) * base

    lost = 0.0
    if model.signals or not valid[-30:].all():
        fitted = (
            _in_sample_intent(sku_frame, model.signals)
            if model.signals
            else np.full(len(demand), np.nan)
        )
        recent = slice(-30, None)
        gap = np.clip(np.nan_to_num(fitted[recent]) - demand[recent], 0, None)
        waitlist = sku_frame[Signal.BACK_IN_STOCK].to_numpy(float)[recent]
        lost = float(np.maximum(gap, waitlist)[~valid[recent]].sum())

    return Forecast(
        sku=model.sku,
        as_of=dates[-1],
        dates=future,
        radar=np.clip(radar, 0, None),
        baseline=np.clip(base, 0, None),
        contributions=contributions,
        model=model,
        lost_units_30d=lost,
    )


def forecast_panel(
    panel: pd.DataFrame,
    *,
    as_of: pd.Timestamp | None = None,
    horizon: int = 30,
    groups: dict[str, str] | None = None,
    signals: Sequence[str] = FORECAST_SIGNALS,
) -> dict[str, Forecast]:
    """Fit on data up to ``as_of`` (inclusive) and forecast every product from ``signals``."""
    data = panel if as_of is None else panel[panel["date"] <= as_of]
    data = data.sort_values(["sku", "date"])
    group_leads = pooled_leads(data, groups, signals)
    out: dict[str, Forecast] = {}
    for sku, g in data.groupby("sku", sort=False):
        leads = group_leads.get((groups or {}).get(sku, "all"), {})
        model = fit_sku(g, leads)
        out[str(sku)] = predict_sku(g, model, horizon)
    return out
