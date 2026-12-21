"""Responses built from a store. Pure functions of the ``StoreService``, so they
can be tested without HTTP; the routes only map errors to status codes."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from demand_radar.api.schemas import (
    ActionOut,
    BacktestOut,
    ForecastingOut,
    ForecastOut,
    ForecastSignalOut,
    History,
    LastStatus,
    ModelOut,
    Overview,
    ProductDetail,
    ProductRow,
    PurchaseOrder,
    PurchaseOrderLine,
    Summary,
    UnusableMetricOut,
)
from demand_radar.api.store import StoreService
from demand_radar.data.klaviyo_ingest import UNASSIGNED_SUPPLIER
from demand_radar.decisions import KLAVIYO_MODES, ActionKind, PlannedAction
from demand_radar.forecast import BacktestResult
from demand_radar.forecast.backtest import HORIZON_DAYS, MIN_HISTORY_DAYS, WARMUP_DAYS

HISTORY_DAYS = 120


class NotEnoughHistory(LookupError):
    """The store's history is too short to score a backtest."""


def product_row(svc: StoreService, sku: str) -> ProductRow:
    a = svc.analysis
    info = svc.catalog_by_sku.get(sku, {})
    return ProductRow.of(a.decisions[sku], info, svc.on_hand[sku], a.actions[sku])


def overview(svc: StoreService) -> Overview:
    """Every product, ranked by money at stake (revenue at risk plus capital tied up)."""
    a = svc.analysis
    ranked = sorted(
        (product_row(svc, sku) for sku in a.decisions),
        key=lambda r: (-(r.revenue_at_risk + r.excess_capital), r.sku),
    )
    return Overview(
        as_of=a.as_of.date(),
        source=svc.data.source,
        store_name=svc.data.name,
        live_enabled=svc.live_enabled,
        summary=Summary.of(a.summary),
        products=ranked,
    )


def product_detail(svc: StoreService, sku: str) -> ProductDetail:
    """One product's history, forecast, fitted model and actions. ``sku`` must be analyzed."""
    a = svc.analysis
    fc = a.forecasts[sku]
    panel = svc.data.panel
    frame = panel[panel["sku"] == sku].sort_values("date").tail(HISTORY_DAYS)
    return ProductDetail(
        product=product_row(svc, sku),
        model=ModelOut.of(fc.model) if fc.model else None,
        history=History.of(frame),
        forecast=ForecastOut.of(fc),
        actions=actions_out(svc, a.actions[sku]),
    )


def last_statuses(svc: StoreService) -> dict[str, LastStatus]:
    """Each action's latest run as the UI shows it: a successful dry run reads as ``dry_run``."""
    return {
        key: "dry_run" if dry_run and status == "succeeded" else status
        for key, (status, dry_run) in svc.audit.last_statuses().items()
    }


def actions_out(svc: StoreService, actions: list[PlannedAction]) -> list[ActionOut]:
    """Klaviyo actions with their last run, plain-language brief and skip state.

    Purchase orders are left out: they are served by ``/api/purchase-orders``.
    """
    statuses, skipped, briefs = last_statuses(svc), svc.audit.skipped(), svc.briefs
    return [
        ActionOut.of(x, statuses.get(x.key), briefs.get(x.key), skipped.get((x.kind, x.sku)))
        for x in actions
        if x.mode in KLAVIYO_MODES
    ]


def ranked_actions(svc: StoreService, mode: str | None = None) -> list[ActionOut]:
    """Every Klaviyo action (optionally of one ``mode``), most expected revenue first."""
    planned = [
        x for acts in svc.analysis.actions.values() for x in acts if mode is None or x.mode == mode
    ]
    return sorted(actions_out(svc, planned), key=lambda x: (-x.expected_revenue, x.key))


def backtest(svc: StoreService, bt: BacktestResult) -> BacktestOut:
    """Raises ``NotEnoughHistory`` when not one forecast origin could be scored."""
    if bt.errors.empty:
        have = svc.data.panel["date"].nunique()
        raise NotEnoughHistory(
            f"The backtest needs {MIN_HISTORY_DAYS} days of history "
            f"({WARMUP_DAYS} to learn from, {HORIZON_DAYS} to score); this store has {have}."
        )
    scored = "true demand" if svc.data.true_demand is not None else "in-stock orders"
    return BacktestOut.of(bt, scored_against=scored)


def forecasting(svc: StoreService) -> ForecastingOut:
    active = svc.active_signals
    return ForecastingOut(
        active=list(active),
        recommended=list(svc.recommended_signals),
        signals=[
            ForecastSignalOut.of(s, label=svc.data.signals[s.key], active=s.key in active)
            for s in svc.signal_scores
        ],
        unusable=[UnusableMetricOut(metric=u.metric, reason=u.reason) for u in svc.data.unusable],
    )


def _supplier(info: dict[str, Any]) -> str:
    supplier = info.get("supplier")
    return supplier if isinstance(supplier, str) and supplier else UNASSIGNED_SUPPLIER


def purchase_orders(svc: StoreService) -> list[PurchaseOrder]:
    """Draft purchase orders, one per supplier (the catalog item's ``supplier``)."""
    a = svc.analysis
    lines: dict[str, list[PurchaseOrderLine]] = defaultdict(list)
    for sku, acts in a.actions.items():
        info = svc.catalog_by_sku.get(sku, {})
        for x in acts:
            qty = int(x.params.get("quantity") or 0)
            if x.kind is not ActionKind.DRAFT_PURCHASE_ORDER or qty <= 0:
                continue
            line = PurchaseOrderLine.of(
                sku,
                info,
                quantity=qty,
                expedite=bool(x.params.get("expedite")),
                arrives=a.decisions[sku].earliest_restock.date(),
            )
            lines[_supplier(info)].append(line)
    return [PurchaseOrder.of(supplier, ls) for supplier, ls in sorted(lines.items())]
