"""Rolling-origin backtest: k:inventory vs the sales-only baseline.

At each origin we fit only on data up to that day, forecast the next
``horizon`` days, and score against what happened. Scoring uses true demand
when it is known (simulation). Otherwise it uses orders on in-stock days only,
because a sold-out day's zero is not real demand.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from demand_radar.data.panel import Signal
from demand_radar.forecast.model import FORECAST_SIGNALS, forecast_panel


@dataclass
class BacktestResult:
    errors: pd.DataFrame  # one row per (origin, sku): abs errors and actual totals
    leads: pd.DataFrame  # signal, median lead days across products

    def wmape(self, by: str | None = None) -> pd.DataFrame:
        """Weighted MAPE: total absolute error / total actual, so big sellers count more."""
        cols = ["radar_abs_err", "baseline_abs_err", "actual"]
        g = self.errors.groupby(by)[cols].sum() if by else self.errors[cols].sum().to_frame().T
        out = pd.DataFrame(
            {
                "radar": g["radar_abs_err"] / g["actual"],
                "baseline": g["baseline_abs_err"] / g["actual"],
            }
        )
        out["improvement"] = 1 - out["radar"] / out["baseline"]
        return out


HORIZON_DAYS = 30
WARMUP_DAYS = 90
MIN_HISTORY_DAYS = WARMUP_DAYS + HORIZON_DAYS  # one origin: train, then score a horizon


def run_backtest(
    panel: pd.DataFrame,
    *,
    horizon: int = HORIZON_DAYS,
    warmup_days: int = WARMUP_DAYS,
    step_days: int = 15,
    true_demand: pd.DataFrame | None = None,
    groups: dict[str, str] | None = None,
    signals: Sequence[str] = FORECAST_SIGNALS,
) -> BacktestResult:
    panel = panel.sort_values(["sku", "date"])
    dates = pd.DatetimeIndex(sorted(panel["date"].unique()))
    origins = dates[warmup_days - 1 : len(dates) - horizon : step_days]

    truth = None
    if true_demand is not None:
        truth = true_demand.set_index(["sku", "date"])["demand"]
    actual_all = panel.set_index(["sku", "date"])

    rows, lead_rows = [], []
    for origin in origins:
        forecasts = forecast_panel(
            panel, as_of=origin, horizon=horizon, groups=groups, signals=signals
        )
        for sku, fc in forecasts.items():
            idx = pd.MultiIndex.from_product([[sku], fc.dates])
            if truth is not None:
                actual = truth.reindex(idx).to_numpy(float)
                mask = ~np.isnan(actual)
            else:
                window = actual_all.reindex(idx)
                actual = window[Signal.ORDER].to_numpy(float)
                mask = window["in_stock"].fillna(False).to_numpy(bool)
            if not mask.any():
                continue
            rows.append(
                {
                    "origin": origin,
                    "sku": sku,
                    "group": (groups or {}).get(sku, "all"),
                    "radar_abs_err": float(np.abs(fc.radar[mask] - actual[mask]).sum()),
                    "baseline_abs_err": float(np.abs(fc.baseline[mask] - actual[mask]).sum()),
                    "actual": float(actual[mask].sum()),
                }
            )
            if fc.model:
                lead_rows.extend(
                    {"signal": f.signal, "lead_days": f.lead_days, "sku": sku}
                    for f in fc.model.signals
                )

    leads = (
        pd.DataFrame(lead_rows).groupby("signal")["lead_days"].median().rename("lead_days")
        if lead_rows
        else pd.Series(dtype=float, name="lead_days")
    )
    return BacktestResult(errors=pd.DataFrame(rows), leads=leads.reset_index())
