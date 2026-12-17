"""Turn a demand forecast plus stock position into an inventory status.

Everything here is plain arithmetic on the forecast so every number on screen
can be traced: runway, the gap before a restock can land, how much to reorder,
and whether to calm or boost demand.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
import pandas as pd

from demand_radar.data.panel import Signal
from demand_radar.forecast.model import Forecast

SERVICE_Z = 1.65  # safety stock for roughly a 95% chance of not stocking out during a lead time
# Relative error of the forecast's total over a cover period, from the backtest (~23-26%
# WMAPE). Level errors persist across days, so they don't average out like daily noise.
FORECAST_ERROR = 0.25
REVIEW_DAYS = 14  # how often purchase orders are placed; cover until the next review
OVERSTOCK_COVER = 2.0  # days of cover beyond this multiple of (lead + review) counts as excess
SURGE_RATIO = 1.25  # radar this far above the sales trend counts as a surge


class Status(StrEnum):
    SOLD_OUT = "sold_out"
    SHORT = "short"  # will run out before a reorder placed today could arrive
    REORDER = "reorder"  # will run out after a restock could land; order now
    HEALTHY = "healthy"
    OVERSTOCK = "overstock"


@dataclass(frozen=True)
class StockPosition:
    sku: str
    on_hand: float
    on_order: float = 0.0
    lead_time_days: int = 30
    unit_cost: float = 0.0
    price: float = 0.0
    case_pack: int = 1


@dataclass(frozen=True)
class InventoryDecision:
    sku: str
    status: Status
    as_of: pd.Timestamp
    runway_days: float  # days until on-hand stock runs out at forecast demand; inf if never
    stockout_date: pd.Timestamp | None
    earliest_restock: pd.Timestamp
    gap_days: int  # days sold out before a reorder placed today could arrive
    units_short: float  # forecast demand that falls in the gap
    reorder_units: int
    excess_units: float
    safety_units: float
    surge_ratio: float  # next-14-day radar over baseline
    lost_units_30d: float
    revenue_at_risk: float  # units_short at retail price
    excess_capital: float  # excess_units at unit cost


def runway(on_hand: float, daily: np.ndarray) -> float:
    """Days of demand ``on_hand`` covers, interpolated within the day it runs out.

    Past the end of the forecast the last day's rate is assumed to continue.
    """
    if on_hand <= 0:
        return 0.0
    cum = np.cumsum(daily)
    idx = int(np.searchsorted(cum, on_hand))
    if idx < len(daily):
        before = cum[idx - 1] if idx else 0.0
        return idx + (on_hand - before) / max(daily[idx], 1e-9)
    tail_rate = daily[-1] if len(daily) else 0.0
    if tail_rate <= 0:
        return math.inf
    return len(daily) + (on_hand - cum[-1]) / tail_rate


def demand_volatility(orders: np.ndarray, in_stock: np.ndarray, window: int = 56) -> float:
    """Daily standard deviation of in-stock orders around their weekly mean.

    Measured on recent sales rather than taken from the forecast, so the
    safety stock doesn't depend on how confident the model claims to be.
    """
    o = orders[-window:].astype(float)
    ok = in_stock[-window:].astype(bool)
    if ok.sum() < 14:
        return float(np.sqrt(max(o[ok].mean(), 1.0))) if ok.any() else 1.0
    weekly = pd.Series(o).where(ok).rolling(7, min_periods=3, center=True).mean().to_numpy()
    resid = (o - weekly)[ok & ~np.isnan(weekly)]
    return float(resid.std()) if len(resid) > 1 else 1.0


def _round_up(units: float, pack: int) -> int:
    if units <= 0:
        return 0
    pack = max(int(pack), 1)
    return int(math.ceil(units / pack) * pack)


def decide(
    forecast: Forecast,
    position: StockPosition,
    sku_frame: pd.DataFrame,
    *,
    review_days: int = REVIEW_DAYS,
    service_z: float = SERVICE_Z,
    forecast_error: float = FORECAST_ERROR,
) -> InventoryDecision:
    """Classify one product and size its reorder.

    ``forecast`` should cover at least ``lead_time + review_days`` days; any
    shortfall is extended at the forecast's last rate.
    """
    lead = int(position.lead_time_days)
    cover_days = lead + review_days
    daily = forecast.radar
    if len(daily) < cover_days:
        pad = np.full(cover_days - len(daily), daily[-1] if len(daily) else 0.0)
        daily = np.concatenate([daily, pad])

    as_of = forecast.as_of
    days_left = runway(position.on_hand, daily)
    stockout = None if math.isinf(days_left) else as_of + pd.Timedelta(days=math.ceil(days_left))
    earliest = as_of + pd.Timedelta(days=lead)

    gap = 0 if math.isinf(days_left) else max(0, lead - math.ceil(days_left))
    gap_start = lead - gap
    units_short = float(daily[gap_start:lead].sum()) if gap else 0.0

    sigma = demand_volatility(
        sku_frame[Signal.ORDER].to_numpy(float), sku_frame["in_stock"].to_numpy(bool)
    )
    cover_demand = float(daily[:cover_days].sum())
    # Two independent sources of uncertainty over the cover period: day-to-day noise,
    # which grows with the square root of time, and the forecast's level being off,
    # which grows with total demand.
    noise_var = sigma**2 * cover_days
    level_var = (forecast_error * cover_demand) ** 2
    safety = service_z * math.sqrt(noise_var + level_var)
    target = cover_demand + safety
    reorder = _round_up(target - position.on_hand - position.on_order, position.case_pack)

    overstock_line = OVERSTOCK_COVER * (cover_demand + safety)
    excess = max(0.0, position.on_hand + position.on_order - overstock_line)

    base14 = float(forecast.baseline[:14].sum())
    surge = float(forecast.radar[:14].sum()) / base14 if base14 > 0 else 1.0

    if position.on_hand <= 0:
        status = Status.SOLD_OUT
    elif gap > 0:
        status = Status.SHORT
    elif excess > 0:
        status = Status.OVERSTOCK
    elif reorder > 0 and days_left <= cover_days:
        status = Status.REORDER
    else:
        status = Status.HEALTHY

    return InventoryDecision(
        sku=position.sku,
        status=status,
        as_of=as_of,
        runway_days=days_left,
        stockout_date=stockout,
        earliest_restock=earliest,
        gap_days=gap,
        units_short=units_short,
        reorder_units=reorder,
        excess_units=excess,
        safety_units=safety,
        surge_ratio=surge,
        lost_units_30d=forecast.lost_units_30d,
        revenue_at_risk=units_short * position.price,
        excess_capital=excess * position.unit_cost,
    )


def positions_from(panel: pd.DataFrame, catalog: pd.DataFrame) -> dict[str, StockPosition]:
    """Latest on-hand per product joined with catalog terms.

    Products with no inventory data are left out: unknown stock is not zero stock.
    """
    last = panel.sort_values("date").groupby("sku").tail(1).set_index("sku")
    cat = catalog.set_index("sku")
    out = {}
    for sku, row in last.iterrows():
        info = cat.loc[sku] if sku in cat.index else pd.Series(dtype=object)
        if pd.isna(row["on_hand"]):
            continue
        out[str(sku)] = StockPosition(
            sku=str(sku),
            on_hand=float(row["on_hand"]),
            on_order=float(info.get("on_order", 0.0) or 0.0),
            lead_time_days=int(info.get("lead_time_days", 30)),
            unit_cost=float(info.get("unit_cost", 0.0)),
            price=float(info.get("price", 0.0)),
            case_pack=int(info.get("case_pack", 1) or 1),
        )
    return out
