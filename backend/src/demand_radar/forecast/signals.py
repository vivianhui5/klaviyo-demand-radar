"""Which Klaviyo events are worth forecasting from.

Any product-level metric can be a forecast signal. Recommending a set takes
two steps:

1. Screen: score each signal the way the model would use it, by its lead (how
   many days it moves ahead of orders) and how closely it tracks orders at that
   lead, pooled across products. Weak or non-leading signals drop out here.
2. Select: add the screened signals one at a time, best first, keeping each
   only if it lowers out-of-sample backtest error by a clear margin. Signals
   that lead orders but repeat what the others already say are left out.

The merchant can still test any mix against sales alone before using it.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

import pandas as pd

from demand_radar.data.panel import Signal
from demand_radar.forecast.model import pooled_leads

# Correlation with orders, at the best lead, needed to be recommended. The model
# itself ignores anything at or below 0.1, so this leaves a margin over noise.
RECOMMEND_CORRELATION = 0.3

# Backtest error (weighted MAPE) a signal must remove to join the recommendation.
# A small margin keeps signals that only fit noise in the backtest windows out.
MIN_GAIN = 0.002

# Back-in-stock signups only happen while a product is sold out, so they encode
# past stock levels rather than future demand. The model uses them for lost
# demand and pre-orders instead.
NOT_LEADING = {Signal.BACK_IN_STOCK: "Only happens while sold out, so it sizes lost demand instead"}


@dataclass(frozen=True)
class SignalScore:
    key: str
    shoppers: int  # distinct shopper-days in the panel
    products: int  # products with at least one
    lead_days: int | None
    correlation: float | None
    recommended: bool  # after screening; see ``recommend`` for the final set
    note: str


def score_signals(panel: pd.DataFrame, keys: list[str]) -> list[SignalScore]:
    """Score each signal in ``keys`` on the whole panel, pooled across products."""
    present = [k for k in keys if k in panel]
    leads = pooled_leads(panel, None, present).get("all", {})
    out = []
    for key in keys:
        if key not in panel:
            out.append(SignalScore(key, 0, 0, None, None, False, "No events in this window"))
            continue
        counts = panel.groupby("sku")[key].sum()
        info = leads.get(key)
        lead = info["lead"] if info else None
        corr = round(info["corr"], 3) if info else None
        if key in NOT_LEADING:
            recommended, note = False, NOT_LEADING[key]
        elif counts.sum() == 0:
            recommended, note = False, "No events in this window"
        elif corr is None or corr < RECOMMEND_CORRELATION:
            recommended, note = False, "Doesn't move ahead of orders closely enough"
        else:
            recommended, note = (
                True,
                f"Moves {lead} {'day' if lead == 1 else 'days'} ahead of orders",
            )
        out.append(
            SignalScore(
                key=key,
                shoppers=int(counts.sum()),
                products=int((counts > 0).sum()),
                lead_days=lead,
                correlation=corr,
                recommended=recommended,
                note=note,
            )
        )
    return out


def _days(n: int | None) -> str:
    return "day" if n == 1 else "days"


def recommend(
    scores: Sequence[SignalScore],
    error_of: Callable[[tuple[str, ...]], float],
    min_gain: float = MIN_GAIN,
) -> tuple[list[SignalScore], tuple[str, ...]]:
    """Pick signals by forward selection on backtest error, among those that passed screening.

    ``error_of`` returns the backtest error for a set of signals. Each round tries
    every remaining candidate on top of the chosen set and keeps the one with the
    lowest error; the first round takes the best single signal, and later rounds
    stop once the best addition cuts the error by less than ``min_gain``.
    Returns the scores with ``recommended`` and ``note`` updated, and the chosen keys.
    """
    candidates = [s.key for s in scores if s.recommended]
    chosen: tuple[str, ...] = ()
    best = float("inf")
    while remaining := [k for k in candidates if k not in chosen]:
        trials = {k: error_of(tuple(sorted((*chosen, k)))) for k in remaining}
        if any(math.isnan(e) for e in trials.values()):
            # Too little history to backtest: keep the screened set.
            return list(scores), tuple(sorted(candidates))
        key, error = min(trials.items(), key=lambda kv: kv[1])
        if chosen and error > best - min_gain:
            break
        chosen, best = (*chosen, key), error
    picked = set(chosen)
    out = []
    for s in scores:
        if s.recommended and s.key not in picked:
            note = (
                f"Moves {s.lead_days} {_days(s.lead_days)} ahead, but adds no accuracy "
                "on top of the recommended ones"
            )
            s = replace(s, recommended=False, note=note)
        out.append(s)
    return out, tuple(sorted(picked))
