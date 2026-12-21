"""The forecast's signals and how well it backtests with them."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from demand_radar.api import views
from demand_radar.api.deps import Service
from demand_radar.api.schemas import BacktestOut, EvaluationOut, ForecastingOut, SignalsRequest
from demand_radar.api.store import StoreService
from demand_radar.forecast import BacktestResult

router = APIRouter()


def backtest_out(svc: StoreService, bt: BacktestResult) -> BacktestOut:
    try:
        return views.backtest(svc, bt)
    except views.NotEnoughHistory as err:
        raise HTTPException(422, str(err)) from err


@router.get("/api/backtest", response_model=BacktestOut)
def backtest(svc: Service) -> BacktestOut:
    return backtest_out(svc, svc.backtest)


@router.get("/api/forecasting", response_model=ForecastingOut)
def forecasting(svc: Service) -> ForecastingOut:
    """Every Klaviyo metric the forecast could use, scored, with a recommendation."""
    return views.forecasting(svc)


@router.post("/api/forecasting/evaluate", response_model=EvaluationOut)
def evaluate_signals(body: SignalsRequest, svc: Service) -> EvaluationOut:
    """Backtest a selection of signals without saving it."""
    try:
        bt = svc.check_and_evaluate(body.signals)
    except ValueError as err:
        raise HTTPException(400, str(err)) from err
    return EvaluationOut(signals=sorted(set(body.signals)), backtest=backtest_out(svc, bt))


@router.put("/api/forecasting", response_model=ForecastingOut)
def save_signals(body: SignalsRequest, svc: Service) -> ForecastingOut:
    """Use these signals for forecasts, decisions and actions from now on."""
    try:
        svc.set_signals(body.signals)
    except ValueError as err:
        raise HTTPException(400, str(err)) from err
    return views.forecasting(svc)
