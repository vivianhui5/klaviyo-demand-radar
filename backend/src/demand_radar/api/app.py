"""HTTP API. Run locally with ``uv run uvicorn demand_radar.api.app:app --reload``."""

from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated
from urllib.parse import urlencode

import numpy as np
import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from demand_radar import __version__
from demand_radar.api.access import install_access_gate
from demand_radar.api.frontend import serve_frontend
from demand_radar.api.schemas import (
    ActionOut,
    ActivityOut,
    BacktestOut,
    ConnectionOut,
    DisconnectRequest,
    EvaluationOut,
    ForecastingOut,
    ForecastOut,
    ForecastSignalOut,
    Health,
    History,
    ImpactOut,
    LastStatus,
    ModelOut,
    Overview,
    PolicyTotals,
    ProductDetail,
    ProductRow,
    PurchaseOrder,
    PurchaseOrderLine,
    RunOut,
    RunRequest,
    Score,
    SignalOut,
    SignalsRequest,
    SkipRequest,
    Summary,
    UnusableMetricOut,
    WorkspaceRequest,
    optional_text,
)
from demand_radar.api.store import LiveRunsUnavailable, StoreService
from demand_radar.api.workspaces import (
    DEMO,
    DEMO_UNCHOSEN,
    SessionCookie,
    StoreFailed,
    StoreLoading,
    Workspace,
    Workspaces,
)
from demand_radar.config import Settings, get_settings
from demand_radar.data.klaviyo_ingest import UNASSIGNED_SUPPLIER
from demand_radar.data.panel import INTENT_SIGNALS, Signal
from demand_radar.decisions import KLAVIYO_MODES, ActionKind, PlannedAction
from demand_radar.forecast import BacktestResult
from demand_radar.forecast.backtest import HORIZON_DAYS, MIN_HISTORY_DAYS, WARMUP_DAYS
from demand_radar.oauth import Accounts, OAuthApp, OAuthClient, OAuthError, TokenStore

HISTORY_DAYS = 120


def accounts_from_settings(settings: Settings) -> Accounts | None:
    if not settings.oauth_configured:
        return None
    assert settings.klaviyo_client_id and settings.klaviyo_client_secret
    assert settings.token_encryption_key
    app = OAuthApp(
        settings.klaviyo_client_id, settings.klaviyo_client_secret, settings.oauth_redirect_uri
    )
    store = TokenStore(settings.token_db_path, settings.token_encryption_key)
    return Accounts(settings, OAuthClient(app), store)


def create_app(service: StoreService | None = None, accounts: Accounts | None = None) -> FastAPI:
    """Build the app. Pass ``service`` to serve it as the demo store (tests do);
    otherwise the demo store is loaded from settings on the first request.

    No ``from __future__ import annotations`` in this module: FastAPI has to
    resolve the locally defined ``Service`` dependency at runtime.
    """
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        workspaces.warm()  # start loading the demo store before the first visitor
        yield
        workspaces.close()

    app = FastAPI(title="k:inventory", version=__version__, lifespan=lifespan)
    workspaces = Workspaces(
        settings,
        accounts if accounts is not None else accounts_from_settings(settings),
        SessionCookie.from_settings(settings),
        demo=service,
    )
    app.state.workspaces = workspaces
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["content-type"],
    )
    # Deployed (serving the built frontend) means https behind the host's proxy.
    install_access_gate(app, settings.access_code, secure_cookies=bool(settings.static_dir))

    def get_service(request: Request) -> StoreService:
        """The store of the visitor's workspace: the demo store or their own account."""
        try:
            return workspaces.store(workspaces.resolve(request))
        except StoreLoading as err:
            raise HTTPException(503, "store_loading", headers={"Retry-After": "3"}) from err
        except StoreFailed as err:
            raise HTTPException(502, "Couldn't read this Klaviyo account. Try again.") from err

    def get_accounts() -> Accounts:
        if workspaces.accounts is None:
            raise HTTPException(503, "OAuth is not configured on this server")
        return workspaces.accounts

    def connection_out(workspace: Workspace) -> ConnectionOut:
        status = (
            workspaces.accounts.status(workspace.account_id)
            if workspaces.accounts is not None
            else None
        )
        return ConnectionOut(
            oauth_configured=workspaces.accounts is not None,
            workspace="account" if workspace.account_id else "demo",
            chosen=workspace.chosen,
            **(status.__dict__ if status is not None else {"connected": False}),
        )

    AccountsDep = Annotated[Accounts, Depends(get_accounts)]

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

    def last_status(svc: StoreService) -> dict[str, LastStatus]:
        return {
            key: "dry_run" if dry_run and status == "succeeded" else status
            for key, (status, dry_run) in svc.audit.last_statuses().items()
        }

    def actions_out(svc: StoreService, actions: list[PlannedAction]) -> list[ActionOut]:
        """Klaviyo actions with their last run, plain-language brief and skip state.

        Purchase orders are left out: they are served by ``/api/purchase-orders``.
        """
        statuses, skipped, briefs = last_status(svc), svc.audit.skipped(), svc.briefs
        return [
            ActionOut.of(x, statuses.get(x.key), briefs.get(x.key), skipped.get((x.kind, x.sku)))
            for x in actions
            if x.mode in KLAVIYO_MODES
        ]

    @app.get("/health", response_model=Health)
    async def health() -> Health:
        """Async, so it answers on the event loop even while requests waiting on a
        loading store hold every threadpool worker."""
        return Health(
            status="ok",
            version=__version__,
            klaviyo_configured=settings.klaviyo_api_key is not None,
            data_source=settings.data_source,
        )

    @app.get("/oauth/start")
    def oauth_start(accounts: AccountsDep) -> RedirectResponse:
        return RedirectResponse(accounts.start(), status_code=302)

    @app.get("/oauth/callback")
    def oauth_callback(
        request: Request,
        accounts: AccountsDep,
        code: str | None = None,
        state: str | None = None,
        error: str | None = None,
    ) -> RedirectResponse:
        target = f"{settings.frontend_url.rstrip('/')}/connect"

        def failed(reason: str) -> RedirectResponse:
            # Encoded: the reason comes from the query string or Klaviyo, not from us.
            return RedirectResponse(f"{target}?{urlencode({'error': reason})}", status_code=302)

        if error or not code or not state:
            return failed(error or "missing_code")
        try:
            status = accounts.finish(code, state)
        except ValueError:
            return failed("invalid_state")
        except OAuthError as err:
            return failed(err.error)
        assert status.account_id is not None
        workspaces.reload(status.account_id)  # a reconnect reads the account afresh
        response = RedirectResponse(f"{target}?connected=1", status_code=302)
        # Only this browser gets the cookie, so only it can open this account's store.
        workspace = Workspace.for_account(status.account_id)
        workspaces.cookie.write(response, request, workspace.key)
        return response

    @app.get("/api/connection", response_model=ConnectionOut)
    def connection_status(request: Request) -> ConnectionOut:
        return connection_out(workspaces.resolve(request))

    @app.post("/api/workspace", response_model=ConnectionOut)
    def choose_workspace(
        body: WorkspaceRequest, request: Request, response: Response
    ) -> ConnectionOut:
        """Open the shared demo store, or go back to the choice (``none``).

        Your own account is opened only by connecting it, never named here.
        """
        if body.workspace == "demo":
            workspaces.cookie.write(response, request, DEMO)
            return connection_out(Workspace(DEMO, chosen=True))
        workspaces.cookie.clear(response)
        return connection_out(DEMO_UNCHOSEN)

    @app.post("/api/connection/disconnect", response_model=ConnectionOut)
    def disconnect(
        body: DisconnectRequest, request: Request, response: Response, accounts: AccountsDep
    ) -> ConnectionOut:
        """Revoke this visitor's account and delete what k:inventory kept for it.

        The JSON body is required on purpose: a cross-site form can't send one
        without a CORS preflight, which the origin allowlist blocks.
        """
        account_id = workspaces.resolve(request).account_id
        if account_id is None:
            raise HTTPException(409, "No Klaviyo account is connected in this browser")
        try:
            accounts.disconnect(account_id)
        except OAuthError as err:
            raise HTTPException(502, f"Klaviyo refused the revoke: {err.error}") from err
        workspaces.forget(account_id)
        workspaces.cookie.clear(response)
        return connection_out(DEMO_UNCHOSEN)

    @app.get("/api/overview", response_model=Overview)
    def overview(svc: Service) -> Overview:
        a = svc.analysis
        ranked = sorted(
            rows(svc).values(), key=lambda r: (-(r.revenue_at_risk + r.excess_capital), r.sku)
        )
        return Overview(
            as_of=a.as_of.date(),
            source=svc.data.source,
            store_name=svc.data.name,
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
            actions=actions_out(svc, a.actions[sku]),
        )

    @app.get("/api/actions", response_model=list[ActionOut])
    def actions(svc: Service, mode: str | None = None) -> list[ActionOut]:
        out = actions_out(
            svc,
            [
                x
                for acts in svc.analysis.actions.values()
                for x in acts
                if mode is None or x.mode == mode
            ],
        )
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

    @app.post("/api/actions/skip", response_model=list[ActionOut])
    def skip_actions(body: SkipRequest, svc: Service) -> list[ActionOut]:
        """Set suggestions aside (``skip``) or bring them back. Nothing touches Klaviyo."""
        planned = svc.actions_by_key()
        missing = [k for k in body.keys if k not in planned]
        if missing:
            raise HTTPException(404, f"unknown action keys: {', '.join(missing)}")
        for key in body.keys:
            x = planned[key]
            (svc.audit.skip if body.skip else svc.audit.restore)(x.kind, x.sku)
        return actions_out(svc, [planned[k] for k in body.keys])

    @app.get("/api/activity", response_model=list[ActivityOut])
    def activity(svc: Service, sku: str | None = None, limit: int = 100) -> list[ActivityOut]:
        return [ActivityOut(**r.__dict__) for r in svc.audit.history(sku, min(limit, 500))]

    def backtest_out(svc: StoreService, bt: BacktestResult) -> BacktestOut:
        if bt.errors.empty:
            have = svc.data.panel["date"].nunique()
            raise HTTPException(
                422,
                f"The backtest needs {MIN_HISTORY_DAYS} days of history "
                f"({WARMUP_DAYS} to learn from, {HORIZON_DAYS} to score); this store has {have}.",
            )

        def scores(frame: pd.DataFrame, group: str) -> Score:
            return Score(
                group=group,
                radar=round(float(frame["radar"]), 4),
                baseline=round(float(frame["baseline"]), 4),
                improvement=round(float(frame["improvement"]), 4),
            )

        by_cat = bt.wmape("group")
        return BacktestOut(
            horizon_days=HORIZON_DAYS,
            origins=int(bt.errors["origin"].nunique()),
            scored_against="true demand" if svc.data.true_demand is not None else "in-stock orders",
            overall=scores(bt.wmape().iloc[0], "all"),
            by_category=[scores(row, str(g)) for g, row in by_cat.iterrows()],
            leads={str(r.signal): float(r.lead_days) for r in bt.leads.itertuples()},
        )

    @app.get("/api/backtest", response_model=BacktestOut)
    def backtest(svc: Service) -> BacktestOut:
        return backtest_out(svc, svc.backtest)

    def forecasting_out(svc: StoreService) -> ForecastingOut:
        active = svc.active_signals
        scores = svc.signal_scores
        return ForecastingOut(
            active=list(active),
            recommended=list(svc.recommended_signals),
            signals=[
                ForecastSignalOut(
                    **s.__dict__, label=svc.data.signals[s.key], active=s.key in active
                )
                for s in scores
            ],
            unusable=[
                UnusableMetricOut(metric=u.metric, reason=u.reason) for u in svc.data.unusable
            ],
        )

    @app.get("/api/forecasting", response_model=ForecastingOut)
    def forecasting(svc: Service) -> ForecastingOut:
        """Every Klaviyo metric the forecast could use, scored, with a recommendation."""
        return forecasting_out(svc)

    @app.post("/api/forecasting/evaluate", response_model=EvaluationOut)
    def evaluate_signals(body: SignalsRequest, svc: Service) -> EvaluationOut:
        """Backtest a selection of signals without saving it."""
        try:
            bt = svc.check_and_evaluate(body.signals)
        except ValueError as err:
            raise HTTPException(400, str(err)) from err
        return EvaluationOut(signals=sorted(set(body.signals)), backtest=backtest_out(svc, bt))

    @app.put("/api/forecasting", response_model=ForecastingOut)
    def save_signals(body: SignalsRequest, svc: Service) -> ForecastingOut:
        """Use these signals for forecasts, decisions and actions from now on."""
        try:
            svc.set_signals(body.signals)
        except ValueError as err:
            raise HTTPException(400, str(err)) from err
        return forecasting_out(svc)

    @app.get("/api/impact", response_model=ImpactOut)
    def impact(svc: Service) -> ImpactOut:
        try:
            df = svc.impact
        except LookupError as err:
            raise HTTPException(422, str(err)) from err
        naive, base, radar = (df.loc[p] for p in ("naive", "baseline", "radar"))
        return ImpactOut(
            policies=[
                PolicyTotals(
                    policy=str(p),
                    fill_rate=round(float(r["fill_rate"]), 4),
                    lost_units=float(r["lost_units"]),
                    lost_revenue=round(float(r["lost_revenue"]), 2),
                    stockout_days=int(r["stockout_days"]),
                    avg_stock_value=round(float(r["avg_stock_value"]), 2),
                )
                for p, r in df.iterrows()
            ],
            lost_revenue_saved=round(float(naive["lost_revenue"] - radar["lost_revenue"]), 2),
            stockout_days_avoided=int(naive["stockout_days"] - radar["stockout_days"]),
            stock_value_freed=round(float(naive["avg_stock_value"] - radar["avg_stock_value"]), 2),
            intent_revenue_saved=round(float(base["lost_revenue"] - radar["lost_revenue"]), 2),
        )

    def supplier_of(meta: dict) -> str:
        supplier = meta.get("supplier")
        return supplier if isinstance(supplier, str) and supplier else UNASSIGNED_SUPPLIER

    @app.get("/api/purchase-orders", response_model=list[PurchaseOrder])
    def purchase_orders(svc: Service) -> list[PurchaseOrder]:
        """Draft purchase orders, one per supplier (the catalog item's ``supplier``)."""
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
                lines[supplier_of(meta)].append(
                    PurchaseOrderLine(
                        sku=sku,
                        name=str(meta.get("name", sku)),
                        category=str(meta.get("category", "")),
                        image_url=optional_text(meta.get("image_url")),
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

    if settings.static_dir:
        serve_frontend(app, settings.static_dir)
    return app


app = create_app()
