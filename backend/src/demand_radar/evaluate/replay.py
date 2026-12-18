"""Replay a simulated store under different reorder policies.

The backtest shows the forecast is more accurate; this shows what that is
worth. Every policy faces the same shopper demand (the same random draws), the
same intent signals and the same supplier lead times. Only the purchasing
decisions differ, so differences in stockouts, lost revenue and stock carried
come from the policy alone.

Policies:

* ``naive``: the sales-based reorder rule the simulator's store uses.
* ``baseline``: k:inventory's inventory decisions fed the sales-only forecast.
* ``radar``: k:inventory's inventory decisions fed the intent forecast.

``baseline`` against ``radar`` isolates the value of Klaviyo intent signals,
because everything else about the decision logic is identical.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from demand_radar.data.panel import INTENT_SIGNALS, Signal
from demand_radar.data.simulate import (
    BACK_IN_STOCK_RATE,
    SimulatedStore,
    initial_stock,
    naive_reorder,
)
from demand_radar.decisions.inventory import REVIEW_DAYS, SERVICE_Z, StockPosition, decide
from demand_radar.forecast.model import forecast_panel

POLICIES = ("naive", "baseline", "radar")
WARMUP_DAYS = 90  # every policy runs the naive rule until there's history to fit on


@dataclass(frozen=True)
class PolicyResult:
    policy: str
    per_sku: pd.DataFrame  # sku, wanted, sold, lost, stockout_days, avg_stock_value

    def totals(self, catalog: pd.DataFrame) -> dict[str, float]:
        df = self.per_sku.merge(catalog[["sku", "price"]], on="sku")
        return {
            "fill_rate": float(df["sold"].sum() / df["wanted"].sum()),
            "lost_units": float(df["lost"].sum()),
            "lost_revenue": float((df["lost"] * df["price"]).sum()),
            "stockout_days": int(df["stockout_days"].sum()),
            "avg_stock_value": float(df["avg_stock_value"].sum()),
        }


@dataclass
class _Sku:
    sku: str
    lead: int
    unit_cost: float
    wanted: np.ndarray
    stock: float
    arrivals: dict[int, float]
    orders: np.ndarray
    on_hand: np.ndarray
    in_stock: np.ndarray
    bis: np.ndarray

    @property
    def on_order(self) -> float:
        return sum(self.arrivals.values())

    def place(self, day: int, qty: float) -> None:
        if qty > 0:
            self.arrivals[day + self.lead] = self.arrivals.get(day + self.lead, 0.0) + qty


def replay(
    store: SimulatedStore,
    *,
    policy: str,
    eval_start: int = WARMUP_DAYS,
    review_days: int = REVIEW_DAYS,
    seed: int = 0,
    service_z: float = SERVICE_Z,
) -> PolicyResult:
    if policy not in POLICIES:
        raise ValueError(f"unknown policy {policy!r}; expected one of {POLICIES}")
    panel = store.panel.sort_values(["sku", "date"])
    dates = pd.DatetimeIndex(sorted(panel["date"].unique()))
    n = len(dates)
    catalog = store.catalog.set_index("sku")
    truth = store.true_demand.pivot(index="date", columns="sku", values="demand")
    groups = store.catalog.set_index("sku")["category"].to_dict()

    # Same draws for every policy: shopper demand and waitlist signups.
    rng = np.random.default_rng(seed)
    skus: dict[str, _Sku] = {}
    for sku in catalog.index:
        demand = truth[sku].to_numpy(float)
        lead = int(catalog.at[sku, "lead_time_days"])
        skus[sku] = _Sku(
            sku=sku,
            lead=lead,
            unit_cost=float(catalog.at[sku, "unit_cost"]),
            wanted=rng.poisson(demand),
            stock=initial_stock(demand, lead),
            arrivals={},
            orders=np.zeros(n),
            on_hand=np.zeros(n),
            in_stock=np.ones(n, dtype=bool),
            bis=np.zeros(n),
        )
    bis_draws = rng.random((len(skus), n))
    signals = {sku: g.set_index("date")[list(INTENT_SIGNALS)] for sku, g in panel.groupby("sku")}

    for d in range(n):
        smart = policy != "naive" and d >= eval_start
        review = smart and (d - eval_start) % review_days == 0
        if review:
            _review(skus, signals, d, groups, policy, review_days, service_z)
        for i, s in enumerate(skus.values()):
            s.stock += s.arrivals.pop(d, 0.0)
            sold = min(s.wanted[d], int(s.stock))
            s.stock -= sold
            unmet = s.wanted[d] - sold
            s.orders[d] = sold
            s.on_hand[d] = s.stock
            s.in_stock[d] = s.stock > 0 or unmet == 0
            # Poisson signups via inversion on a shared uniform, so equal unmet demand
            # gives equal signups under every policy.
            s.bis[d] = _poisson_inv(BACK_IN_STOCK_RATE * unmet, bis_draws[i, d]) if unmet else 0
            if not smart:
                fallback = float(truth[s.sku].iloc[0])
                s.place(
                    d,
                    naive_reorder(
                        s.orders[: d + 1], s.stock + s.on_order, s.lead, fallback=fallback
                    ),
                )

    window = slice(eval_start, n)
    rows = []
    for s in skus.values():
        wanted = s.wanted[window].sum()
        sold = s.orders[window].sum()
        rows.append(
            {
                "sku": s.sku,
                "wanted": float(wanted),
                "sold": float(sold),
                "lost": float(wanted - sold),
                "stockout_days": int((~s.in_stock[window]).sum()),
                "avg_stock_value": float(s.on_hand[window].mean() * s.unit_cost),
            }
        )
    return PolicyResult(policy, pd.DataFrame(rows))


def _review(
    skus: dict[str, _Sku],
    signals: dict[str, pd.DataFrame],
    day: int,
    groups: dict[str, str],
    policy: str,
    review_days: int,
    service_z: float,
) -> None:
    """Fit on what this policy's store has seen through yesterday, then reorder."""
    frames = []
    for s in skus.values():
        f = signals[s.sku].iloc[:day].copy()
        f[Signal.BACK_IN_STOCK] = s.bis[:day]
        f[Signal.ORDER] = s.orders[:day]
        f["on_hand"] = s.on_hand[:day]
        f["in_stock"] = s.in_stock[:day]
        frames.append(f.reset_index().assign(sku=s.sku))
    history = pd.concat(frames, ignore_index=True)
    horizon = max(s.lead for s in skus.values()) + review_days
    forecasts = forecast_panel(history, horizon=horizon, groups=groups)
    by_sku = dict(tuple(history.groupby("sku")))
    for s in skus.values():
        fc = forecasts[s.sku]
        if policy == "baseline":
            fc = replace(fc, radar=fc.baseline)
        pos = StockPosition(s.sku, on_hand=s.stock, on_order=s.on_order, lead_time_days=s.lead)
        decision = decide(fc, pos, by_sku[s.sku], review_days=review_days, service_z=service_z)
        s.place(day, decision.reorder_units)


def _poisson_inv(lam: float, u: float) -> int:
    """Smallest k with Poisson CDF(k) >= u."""
    k, p = 0, np.exp(-lam)
    cdf = p
    while cdf < u and k < 10_000:
        k += 1
        p *= lam / k
        cdf += p
    return k


def compare(store: SimulatedStore, **kwargs) -> pd.DataFrame:
    """Totals for every policy, one row each."""
    rows = []
    for policy in POLICIES:
        result = replay(store, policy=policy, **kwargs)
        rows.append({"policy": policy, **result.totals(store.catalog)})
    return pd.DataFrame(rows).set_index("policy")
