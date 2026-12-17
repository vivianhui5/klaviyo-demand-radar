"""Sales-only baseline: what a typical inventory tool forecasts.

A recent average level times a day-of-week profile, both estimated from
in-stock days only. It is the comparison point in every backtest and the
fallback when intent signals are too weak to trust.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def weekly_profile(orders: np.ndarray, in_stock: np.ndarray, dates: pd.DatetimeIndex) -> np.ndarray:
    """Seven multipliers (Monday first) that average to 1."""
    dow = dates.day_of_week.to_numpy()
    profile = np.ones(7)
    usable = in_stock & (orders >= 0)
    overall = orders[usable].mean() if usable.any() else 0.0
    if overall <= 0:
        return profile
    for d in range(7):
        mask = usable & (dow == d)
        if mask.sum() >= 2:
            profile[d] = orders[mask].mean() / overall
    return profile / profile.mean()


def baseline_level(orders: np.ndarray, in_stock: np.ndarray, window: int = 28) -> float:
    """Mean daily orders over the last ``window`` in-stock days."""
    recent = orders[in_stock][-window:]
    return float(recent.mean()) if len(recent) else 0.0


def baseline_forecast(
    orders: np.ndarray,
    in_stock: np.ndarray,
    dates: pd.DatetimeIndex,
    horizon: int,
    *,
    window: int = 28,
    profile_weeks: int = 8,
) -> np.ndarray:
    """Forecast the next ``horizon`` days after ``dates[-1]``."""
    level = baseline_level(orders, in_stock, window)
    tail = slice(-profile_weeks * 7, None)
    profile = weekly_profile(orders[tail], in_stock[tail], dates[tail])
    future = pd.date_range(dates[-1] + pd.Timedelta(days=1), periods=horizon, freq="D")
    return level * profile[future.day_of_week.to_numpy()]
