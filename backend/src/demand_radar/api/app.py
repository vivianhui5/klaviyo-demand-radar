"""HTTP API. Run locally with ``uv run uvicorn demand_radar.api.app:app --reload``."""

from collections import defaultdict
from typing import Annotated

import numpy as np
import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from demand_radar import __version__
from demand_radar.api.schemas import (
    ActionOut,
    ActivityOut,
    BacktestOut,
    ForecastOut,
    History,
    ModelOut,
    Overview,
    ProductDetail,
    ProductRow,
    PurchaseOrder,
    PurchaseOrderLine,
    RunOut,
    RunRequest,
    Score,
    SignalOut,
    Summary,
)
from demand_radar.api.store import LiveRunsUnavailable, StoreService
from demand_radar.config import get_settings
from demand_radar.data.panel import INTENT_SIGNALS, Signal
from demand_radar.decisions import ActionKind

HISTORY_DAYS = 120


def create_app(service: StoreService | None = None) -> FastAPI:
    """Build the app. Pass ``service`` to serve a given store (tests do);
    otherwise one is loaded from settings on the first request that needs it.

    No ``from __future__ import annotations`` in this module: FastAPI has to
    resolve the locally defined ``Service`` dependency at runtime.
    """
    settings = get_settings()
    app = FastAPI(title="Demand Radar", version=__version__)
    app.state.service = service
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["content-type"],
    )

    def get_service(request: Request) -> StoreService:
        if request.app.state.service is None:
            request.app.state.service = StoreService.from_settings(get_settings())
        return request.app.state.service

    Service = Annotated[StoreService, Depends(get_service)]

    def rows(svc: StoreService) -> dict[str, ProductRow]:
        a = svc.analysis
        info = svc.data.catalog.set_index("sku").to_dict("index")
        latest = svc.data.panel.sort_values("date").groupby("sku").tail(1).set_index("sku")
        out = {}
        for sku, d in a.decisions.items():
            on_hand = float(latest.at[sku, "on_hand"])
            out[sku] = ProductRow.of(d, info.get(sku, {}), on_hand, a.actions[sku])
        return out

    def last_status(svc: StoreService) -> dict[str, str]:
        out: dict[str, str] = {}
        for r in reversed(svc.audit.history(limit=1000)):
            out[r.action_key] = "dry_run" if r.dry_run and r.status == "succeeded" else r.status
        return out

    @app.get("/health")
    def health() -> dict[str, object]:
        s = get_settings()
        return {
            "status": "ok",
            "version": __version__,
            "klaviyo_configured": s.klaviyo_api_key is not None,
            "data_source": s.data_source,
        }

    @app.get("/api/overview", response_model=Overview)
    def overview(svc: Service) -> Overview:
        a = svc.analysis
        ranked = sorted(
            rows(svc).values(), key=lambda r: (-(r.revenue_at_risk + r.excess_capital), r.sku)
        )
        return Overview(
            as_of=a.as_of.date(),
            source=svc.data.source,
            live_enabled=svc.live_enabled,
            summary=Summary.of(a.summary),
            products=ranked,
        )

    @app.get("/api/products/{sku}", response_model=ProductDetail)
    def product(sku: str, svc: Service) -> ProductDetail:
        a = svc.analysis
        if sku not in a.decisions:
            raise HTTPException(404, f"unknown product {sku}")
        fc = a.forecasts[sku]
        frame = svc.data.panel[svc.data.panel["sku"] == sku].sort_values("date").tail(HISTORY_DAYS)
        on_hand = frame["on_hand"].astype(float)
        statuses = last_status(svc)
        return ProductDetail(
            product=rows(svc)[sku],
            model=ModelOut(
                intent_weight=round(fc.model.intent_weight, 3),
                signals=[
                    SignalOut(
                        signal=f.signal,
                        lead_days=f.lead_days,
                        conversion=round(f.conversion, 4),
                        strength=round(f.strength, 3),
                    )
                    for f in fc.model.signals
                ],
            )
            if fc.model
            else None,
            history=History(
                dates=list(frame["date"].dt.date),
                orders=frame[Signal.ORDER].astype(float).tolist(),
                in_stock=frame["in_stock"].astype(bool).tolist(),
                on_hand=[None if np.isnan(x) else x for x in on_hand],
                signals={
                    str(s): frame[s].astype(float).tolist() for s in INTENT_SIGNALS if s in frame
                },
            ),
            forecast=ForecastOut(
                dates=list(fc.dates.date),
                radar=np.round(fc.radar, 2).tolist(),
                baseline=np.round(fc.baseline, 2).tolist(),
                contributions={k: np.round(v, 2).tolist() for k, v in fc.contributions.items()},
            ),
            actions=[ActionOut.of(x, statuses.get(x.key)) for x in a.actions[sku]],
        )

    @app.get("/api/actions", response_model=list[ActionOut])
    def actions(svc: Service, mode: str | None = None) -> list[ActionOut]:
        statuses = last_status(svc)
        out = [
            ActionOut.of(x, statuses.get(x.key))
            for acts in svc.analysis.actions.values()
            for x in acts
            if mode is None or x.mode == mode
        ]
        return sorted(out, key=lambda x: (-x.expected_revenue, x.key))

    @app.post("/api/actions/run", response_model=list[RunOut])
    def run_actions(body: RunRequest, svc: Service) -> list[RunOut]:
        try:
            results = svc.run(body.keys, dry_run=body.dry_run)
        except LiveRunsUnavailable as err:
            raise HTTPException(409, str(err)) from err
        except KeyError as err:
            raise HTTPException(404, f"unknown action keys: {err.args[0]}") from err
        return [RunOut(**r.__dict__) for r in results]

    @app.get("/api/activity", response_model=list[ActivityOut])
    def activity(svc: Service, sku: str | None = None, limit: int = 100) -> list[ActivityOut]:
        return [ActivityOut(**r.__dict__) for r in svc.audit.history(sku, min(limit, 500))]

    @app.get("/api/backtest", response_model=BacktestOut)
    def backtest(svc: Service) -> BacktestOut:
        bt = svc.backtest
        if bt.errors.empty:
            raise HTTPException(422, "not enough history to backtest")

        def scores(frame: pd.DataFrame, group: str) -> Score:
            return Score(
                group=group,
                radar=round(float(frame["radar"]), 4),
                baseline=round(float(frame["baseline"]), 4),
                improvement=round(float(frame["improvement"]), 4),
            )

        by_cat = bt.wmape("group")
        return BacktestOut(
            horizon_days=30,
            origins=int(bt.errors["origin"].nunique()),
            scored_against="true demand" if svc.data.true_demand is not None else "in-stock orders",
            overall=scores(bt.wmape().iloc[0], "all"),
            by_category=[scores(row, str(g)) for g, row in by_cat.iterrows()],
            leads={str(r.signal): float(r.lead_days) for r in bt.leads.itertuples()},
        )

    @app.get("/api/purchase-orders", response_model=list[PurchaseOrder])
    def purchase_orders(svc: Service) -> list[PurchaseOrder]:
        """Draft purchase orders, one per category (standing in for a supplier)."""
        a = svc.analysis
        info = svc.data.catalog.set_index("sku").to_dict("index")
        lines: dict[str, list[PurchaseOrderLine]] = defaultdict(list)
        for sku, acts in a.actions.items():
            for x in acts:
                qty = int(x.params.get("quantity") or 0)
                if x.kind is not ActionKind.DRAFT_PURCHASE_ORDER or qty <= 0:
                    continue
                meta = info.get(sku, {})
                cost = float(meta.get("unit_cost", 0.0))
                lines[str(meta.get("category", "Other"))].append(
                    PurchaseOrderLine(
                        sku=sku,
                        name=str(meta.get("name", sku)),
                        quantity=qty,
                        unit_cost=cost,
                        total=round(qty * cost, 2),
                        expedite=bool(x.params.get("expedite")),
                        arrives=a.decisions[sku].earliest_restock.date(),
                    )
                )
        return [
            PurchaseOrder(
                supplier=supplier,
                lines=sorted(ls, key=lambda line: line.sku),
                total=round(sum(line.total for line in ls), 2),
            )
            for supplier, ls in sorted(lines.items())
        ]

    return app


app = create_app()
