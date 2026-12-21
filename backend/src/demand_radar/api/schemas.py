"""Response models. They define the API contract the frontend is built against."""

from __future__ import annotations

import math
from dataclasses import asdict
from datetime import date
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from demand_radar.data.panel import INTENT_SIGNALS, Signal
from demand_radar.decisions import ActionKind, InventoryDecision, Mode, PlannedAction, Status
from demand_radar.decisions.service import StoreSummary
from demand_radar.execution.audit import RunRecord
from demand_radar.execution.brief import ActionBrief
from demand_radar.execution.executor import RunResult
from demand_radar.forecast import BacktestResult
from demand_radar.forecast.backtest import HORIZON_DAYS
from demand_radar.forecast.model import Forecast, SignalFit, SkuModel
from demand_radar.forecast.signals import SignalScore
from demand_radar.oauth.connection import ConnectionStatus


def optional_text(x: Any) -> str | None:
    """A catalog value as text, or None when missing (pandas gives NaN)."""
    return x if isinstance(x, str) and x else None


def _finite(x: float) -> float | None:
    """JSON has no infinity; a runway that never ends is sent as null."""
    return None if math.isinf(x) or math.isnan(x) else round(float(x), 2)


RunStatus = Literal["succeeded", "failed", "skipped"]
# The latest run of an action as the UI shows it: a successful dry run reads as "dry_run".
LastStatus = Literal["dry_run", "succeeded", "failed", "skipped"]


class Health(BaseModel):
    status: Literal["ok"]
    version: str
    klaviyo_configured: bool
    data_source: Literal["demo", "klaviyo"]


class Summary(BaseModel):
    products: int
    short: int
    sold_out: int
    overstock: int
    revenue_at_risk: float
    excess_capital: float
    lost_units_30d: float
    recoverable_revenue: float

    @classmethod
    def of(cls, s: StoreSummary) -> Summary:
        return cls(**asdict(s))


class BriefOut(BaseModel):
    headline: str
    why: str
    steps: list[str]
    creates: list[str]
    audience_size: int | None = None
    email_subject: str | None = None

    @classmethod
    def of(cls, b: ActionBrief) -> BriefOut:
        return cls(**asdict(b))


class ActionOut(BaseModel):
    key: str
    kind: ActionKind
    mode: Mode
    sku: str
    title: str
    rationale: str
    expected_units: float
    expected_revenue: float
    params: dict[str, Any]
    last_status: LastStatus | None = None
    brief: BriefOut | None = None
    skipped_at: str | None = None

    @classmethod
    def of(
        cls,
        a: PlannedAction,
        last_status: LastStatus | None = None,
        brief: ActionBrief | None = None,
        skipped_at: str | None = None,
    ) -> ActionOut:
        return cls(
            key=a.key,
            kind=a.kind,
            mode=a.mode,
            sku=a.sku,
            title=a.title,
            rationale=a.rationale,
            expected_units=a.expected_units,
            expected_revenue=a.expected_revenue,
            params=a.params,
            last_status=last_status,
            brief=BriefOut.of(brief) if brief else None,
            skipped_at=skipped_at,
        )


class ProductRow(BaseModel):
    sku: str
    name: str
    category: str
    image_url: str | None = None
    price: float
    status: Status
    on_hand: float
    runway_days: float | None
    stockout_date: date | None
    earliest_restock: date
    gap_days: int
    units_short: float
    reorder_units: int
    excess_units: float
    surge_ratio: float
    revenue_at_risk: float
    excess_capital: float
    lost_units_30d: float
    next_action: str | None

    @classmethod
    def of(
        cls,
        d: InventoryDecision,
        info: dict[str, Any],
        on_hand: float,
        actions: list[PlannedAction],
    ) -> ProductRow:
        return cls(
            sku=d.sku,
            name=str(info.get("name", d.sku)),
            category=str(info.get("category", "")),
            image_url=optional_text(info.get("image_url")),
            price=float(info.get("price", 0.0)),
            status=d.status,
            on_hand=on_hand,
            runway_days=_finite(d.runway_days),
            stockout_date=d.stockout_date.date() if d.stockout_date is not None else None,
            earliest_restock=d.earliest_restock.date(),
            gap_days=d.gap_days,
            units_short=round(d.units_short, 1),
            reorder_units=d.reorder_units,
            excess_units=round(d.excess_units, 1),
            surge_ratio=round(d.surge_ratio, 3),
            revenue_at_risk=round(d.revenue_at_risk, 2),
            excess_capital=round(d.excess_capital, 2),
            lost_units_30d=round(d.lost_units_30d, 1),
            next_action=actions[0].title if actions else None,
        )


class Overview(BaseModel):
    as_of: date
    source: str
    store_name: str
    live_enabled: bool
    summary: Summary
    products: list[ProductRow]


class SignalOut(BaseModel):
    signal: str
    lead_days: int
    conversion: float
    strength: float

    @classmethod
    def of(cls, f: SignalFit) -> SignalOut:
        return cls(
            signal=f.signal,
            lead_days=f.lead_days,
            conversion=round(f.conversion, 4),
            strength=round(f.strength, 3),
        )


class ModelOut(BaseModel):
    intent_weight: float
    signals: list[SignalOut]

    @classmethod
    def of(cls, m: SkuModel) -> ModelOut:
        return cls(
            intent_weight=round(m.intent_weight, 3), signals=[SignalOut.of(f) for f in m.signals]
        )


class History(BaseModel):
    dates: list[date]
    orders: list[float]
    in_stock: list[bool]
    on_hand: list[float | None]
    signals: dict[str, list[float]]

    @classmethod
    def of(cls, frame: pd.DataFrame) -> History:
        """``frame``: one product's panel rows, oldest first."""
        return cls(
            dates=list(frame["date"].dt.date),
            orders=frame[Signal.ORDER].astype(float).tolist(),
            in_stock=frame["in_stock"].astype(bool).tolist(),
            on_hand=[None if np.isnan(x) else x for x in frame["on_hand"].astype(float)],
            signals={str(s): frame[s].astype(float).tolist() for s in INTENT_SIGNALS if s in frame},
        )


class ForecastOut(BaseModel):
    dates: list[date]
    radar: list[float]
    baseline: list[float]
    contributions: dict[str, list[float]] = Field(
        description="Each signal's own forecast, converted to orders through its lead and "
        "conversion. These are separate estimates, not shares, so they don't sum to radar."
    )

    @classmethod
    def of(cls, fc: Forecast) -> ForecastOut:
        return cls(
            dates=list(fc.dates.date),
            radar=np.round(fc.radar, 2).tolist(),
            baseline=np.round(fc.baseline, 2).tolist(),
            contributions={k: np.round(v, 2).tolist() for k, v in fc.contributions.items()},
        )


class ProductDetail(BaseModel):
    product: ProductRow
    model: ModelOut | None
    history: History
    forecast: ForecastOut
    actions: list[ActionOut]


class RunRequest(BaseModel):
    keys: list[str]
    dry_run: bool = True


class SkipRequest(BaseModel):
    keys: list[str]
    skip: bool = True  # False restores


class RunOut(BaseModel):
    action_key: str
    status: RunStatus
    dry_run: bool
    steps: list[dict[str, Any]]
    error: str | None

    @classmethod
    def of(cls, r: RunResult) -> RunOut:
        return cls(**asdict(r))


class ActivityOut(BaseModel):
    id: int
    action_key: str
    kind: ActionKind
    sku: str
    status: RunStatus
    dry_run: bool
    steps: list[dict[str, Any]]
    error: str | None
    created_at: str

    @classmethod
    def of(cls, r: RunRecord) -> ActivityOut:
        return cls(**asdict(r))


class Score(BaseModel):
    group: str
    radar: float
    baseline: float
    improvement: float

    @classmethod
    def of(cls, row: pd.Series, group: str) -> Score:
        """``row``: one row of ``BacktestResult.wmape``."""
        return cls(
            group=group,
            radar=round(float(row["radar"]), 4),
            baseline=round(float(row["baseline"]), 4),
            improvement=round(float(row["improvement"]), 4),
        )


class BacktestOut(BaseModel):
    horizon_days: int
    origins: int
    scored_against: str  # "true demand" or "in-stock orders"
    overall: Score
    by_category: list[Score]
    leads: dict[str, float]

    @classmethod
    def of(cls, bt: BacktestResult, scored_against: str) -> BacktestOut:
        """Needs at least one scored origin (``bt.errors`` not empty)."""
        return cls(
            horizon_days=HORIZON_DAYS,
            origins=int(bt.errors["origin"].nunique()),
            scored_against=scored_against,
            overall=Score.of(bt.wmape().iloc[0], "all"),
            by_category=[Score.of(row, str(g)) for g, row in bt.wmape("group").iterrows()],
            leads={str(r.signal): float(r.lead_days) for r in bt.leads.itertuples()},
        )


class ForecastSignalOut(BaseModel):
    key: str = Field(description="Panel column, e.g. carts or metric_added_to_wishlist")
    label: str = Field(description="The Klaviyo metric name")
    shoppers: int
    products: int
    lead_days: int | None
    correlation: float | None = Field(
        description="How closely it tracks orders at its lead, pooled across products"
    )
    recommended: bool
    active: bool
    note: str

    @classmethod
    def of(cls, s: SignalScore, *, label: str, active: bool) -> ForecastSignalOut:
        return cls(**asdict(s), label=label, active=active)


class UnusableMetricOut(BaseModel):
    metric: str
    reason: str


class ForecastingOut(BaseModel):
    active: list[str]
    recommended: list[str]
    signals: list[ForecastSignalOut]
    unusable: list[UnusableMetricOut]


class SignalsRequest(BaseModel):
    signals: list[str]


class EvaluationOut(BaseModel):
    signals: list[str]
    backtest: BacktestOut


class PurchaseOrderLine(BaseModel):
    sku: str
    name: str
    category: str = ""
    image_url: str | None = None
    quantity: int
    unit_cost: float
    total: float
    expedite: bool
    arrives: date

    @classmethod
    def of(
        cls, sku: str, info: dict[str, Any], *, quantity: int, expedite: bool, arrives: date
    ) -> PurchaseOrderLine:
        cost = float(info.get("unit_cost", 0.0))
        return cls(
            sku=sku,
            name=str(info.get("name", sku)),
            category=str(info.get("category", "")),
            image_url=optional_text(info.get("image_url")),
            quantity=quantity,
            unit_cost=cost,
            total=round(quantity * cost, 2),
            expedite=expedite,
            arrives=arrives,
        )


class PurchaseOrder(BaseModel):
    supplier: str
    lines: list[PurchaseOrderLine]
    total: float

    @classmethod
    def of(cls, supplier: str, lines: list[PurchaseOrderLine]) -> PurchaseOrder:
        return cls(
            supplier=supplier,
            lines=sorted(lines, key=lambda line: line.sku),
            total=round(sum(line.total for line in lines), 2),
        )


class ConnectionOut(BaseModel):
    oauth_configured: bool
    # Which store this browser sees: the shared demo store or its own connected account.
    workspace: Literal["demo", "account"] = "demo"
    # False until the visitor picks one; the frontend then offers the choice.
    chosen: bool = False
    connected: bool
    account_id: str | None = None
    account_name: str | None = None
    scopes: tuple[str, ...] = ()
    connected_at: str | None = None

    @classmethod
    def of(
        cls,
        status: ConnectionStatus | None,
        *,
        oauth_configured: bool,
        workspace: Literal["demo", "account"],
        chosen: bool,
    ) -> ConnectionOut:
        """``status`` is None when OAuth isn't configured, so nothing can be connected."""
        return cls(
            oauth_configured=oauth_configured,
            workspace=workspace,
            chosen=chosen,
            **(asdict(status) if status is not None else {"connected": False}),
        )


class DisconnectRequest(BaseModel):
    confirm: bool = True


class WorkspaceRequest(BaseModel):
    workspace: Literal["demo", "none"]


class PolicyTotals(BaseModel):
    policy: str
    fill_rate: float
    lost_units: float
    lost_revenue: float
    stockout_days: int
    avg_stock_value: float

    @classmethod
    def of(cls, policy: str, row: pd.Series) -> PolicyTotals:
        return cls(
            policy=policy,
            fill_rate=round(float(row["fill_rate"]), 4),
            lost_units=float(row["lost_units"]),
            lost_revenue=round(float(row["lost_revenue"]), 2),
            stockout_days=int(row["stockout_days"]),
            avg_stock_value=round(float(row["avg_stock_value"]), 2),
        )


class ImpactOut(BaseModel):
    """Same demand replayed under each purchasing policy."""

    policies: list[PolicyTotals]
    lost_revenue_saved: float  # naive minus radar
    stockout_days_avoided: int
    stock_value_freed: float
    intent_revenue_saved: float  # baseline minus radar: the value of intent signals alone

    @classmethod
    def of(cls, df: pd.DataFrame) -> ImpactOut:
        """``df``: the policy replay totals, one row per policy."""
        naive, base, radar = (df.loc[p] for p in ("naive", "baseline", "radar"))
        return cls(
            policies=[PolicyTotals.of(str(p), r) for p, r in df.iterrows()],
            lost_revenue_saved=round(float(naive["lost_revenue"] - radar["lost_revenue"]), 2),
            stockout_days_avoided=int(naive["stockout_days"] - radar["stockout_days"]),
            stock_value_freed=round(float(naive["avg_stock_value"] - radar["avg_stock_value"]), 2),
            intent_revenue_saved=round(float(base["lost_revenue"] - radar["lost_revenue"]), 2),
        )
