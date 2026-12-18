"""Analyze a whole store: forecast, decide and plan in one pass."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import pandas as pd

from demand_radar.decisions.actions import (
    PlannedAction,
    allocate_substitutes,
    plan_actions,
    spare_capacity,
)
from demand_radar.decisions.inventory import (
    REVIEW_DAYS,
    InventoryDecision,
    Status,
    decide,
    positions_from,
)
from demand_radar.forecast.model import FORECAST_SIGNALS, Forecast, forecast_panel


@dataclass(frozen=True)
class StoreSummary:
    products: int
    short: int
    sold_out: int
    overstock: int
    revenue_at_risk: float
    excess_capital: float
    lost_units_30d: float
    recoverable_revenue: float  # expected revenue from planned actions


@dataclass
class StoreAnalysis:
    as_of: pd.Timestamp
    forecasts: dict[str, Forecast]
    decisions: dict[str, InventoryDecision]
    actions: dict[str, list[PlannedAction]]

    @property
    def summary(self) -> StoreSummary:
        ds = list(self.decisions.values())
        return StoreSummary(
            products=len(ds),
            short=sum(d.status is Status.SHORT for d in ds),
            sold_out=sum(d.status is Status.SOLD_OUT for d in ds),
            overstock=sum(d.status is Status.OVERSTOCK for d in ds),
            revenue_at_risk=round(sum(d.revenue_at_risk for d in ds), 2),
            excess_capital=round(sum(d.excess_capital for d in ds), 2),
            lost_units_30d=round(sum(d.lost_units_30d for d in ds), 1),
            recoverable_revenue=round(
                sum(a.expected_revenue for acts in self.actions.values() for a in acts), 2
            ),
        )


def analyze_store(
    panel: pd.DataFrame,
    catalog: pd.DataFrame,
    *,
    as_of: pd.Timestamp | None = None,
    review_days: int = REVIEW_DAYS,
    signals: Sequence[str] = FORECAST_SIGNALS,
) -> StoreAnalysis:
    data = panel if as_of is None else panel[panel["date"] <= as_of]
    as_of = pd.Timestamp(data["date"].max())
    positions = positions_from(data, catalog)
    groups = dict(zip(catalog["sku"], catalog["category"], strict=True))
    lead_max = int(catalog["lead_time_days"].max()) if len(catalog) else 30
    forecasts = forecast_panel(data, horizon=lead_max + review_days, groups=groups, signals=signals)
    frames = {str(sku): g for sku, g in data.sort_values("date").groupby("sku")}

    decisions = {
        sku: decide(forecasts[sku], pos, frames[sku], review_days=review_days)
        for sku, pos in positions.items()
        if sku in forecasts
    }
    cover = {
        sku: float(forecasts[sku].radar[: positions[sku].lead_time_days + review_days].sum())
        for sku in decisions
    }
    spare = spare_capacity(decisions, positions, catalog, cover)

    needs = {
        sku: d.units_short
        for sku, d in decisions.items()
        if d.status in (Status.SHORT, Status.SOLD_OUT)
    }
    order = sorted(needs, key=lambda s: -decisions[s].revenue_at_risk)
    subs = allocate_substitutes(order, needs, catalog, spare)
    actions: dict[str, list[PlannedAction]] = {
        sku: plan_actions(d, positions[sku], frames[sku], subs.get(sku, []))
        for sku, d in decisions.items()
    }

    return StoreAnalysis(as_of=as_of, forecasts=forecasts, decisions=decisions, actions=actions)


__all__ = ["StoreAnalysis", "StoreSummary", "analyze_store"]
