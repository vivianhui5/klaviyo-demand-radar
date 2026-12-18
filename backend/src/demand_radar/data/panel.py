"""The daily panel: one row per (sku, date).

Columns
-------
sku, date
    Product and calendar day (UTC).
views, carts, checkouts, back_in_stock, email_clicks
    Distinct profiles that showed each kind of intent that day. Counting
    profiles rather than raw events stops one shopper refreshing a page ten
    times from looking like ten shoppers. Any other product-level metric the
    account has (``metric_*``) gets a column of its own after these.
orders
    Units ordered that day.
on_hand
    Units in stock at the end of the day. Optional in raw sources; when it is
    missing we assume the product was in stock.
in_stock
    Whether the product could be bought that day. Days out of stock have
    censored sales: demand existed but could not show up as orders.
"""

from __future__ import annotations

from enum import StrEnum

import numpy as np
import pandas as pd


class Signal(StrEnum):
    VIEW = "views"
    CART = "carts"
    CHECKOUT = "checkouts"
    BACK_IN_STOCK = "back_in_stock"
    EMAIL_CLICK = "email_clicks"
    ORDER = "orders"


INTENT_SIGNALS: tuple[str, ...] = (
    Signal.VIEW,
    Signal.CART,
    Signal.CHECKOUT,
    Signal.BACK_IN_STOCK,
    Signal.EMAIL_CLICK,
)
PANEL_COLUMNS: tuple[str, ...] = (
    "sku",
    "date",
    *INTENT_SIGNALS,
    Signal.ORDER,
    "on_hand",
    "in_stock",
)

EVENT_COLUMNS = ("sku", "profile_id", "timestamp", "signal", "quantity")


def build_daily_panel(
    events: pd.DataFrame,
    inventory: pd.DataFrame | None = None,
    *,
    start: pd.Timestamp | None = None,
    end: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Aggregate raw events into the daily panel.

    ``events`` needs the columns in ``EVENT_COLUMNS``. ``quantity`` is used for
    orders only. ``inventory`` is optional, with columns ``sku``, ``date`` and
    ``on_hand`` (end-of-day units); missing days are forward-filled per product.
    Every product gets a row for every day in the window, zero-filled, because
    a day with no activity is information too.
    """
    missing = set(EVENT_COLUMNS) - set(events.columns)
    if missing:
        raise ValueError(f"events is missing columns: {sorted(missing)}")

    ev = events.loc[:, list(EVENT_COLUMNS)].copy()
    ev["date"] = pd.to_datetime(ev["timestamp"], utc=True).dt.tz_localize(None).dt.normalize()

    intent = ev[ev["signal"] != Signal.ORDER]
    intent_counts = (
        intent.drop_duplicates(["sku", "date", "signal", "profile_id"])
        .groupby(["sku", "date", "signal"])
        .size()
        .unstack("signal")
    )
    orders = ev[ev["signal"] == Signal.ORDER].groupby(["sku", "date"])["quantity"].sum()

    lo = start if start is not None else ev["date"].min()
    hi = end if end is not None else ev["date"].max()
    skus = sorted(ev["sku"].unique())
    if inventory is not None:
        skus = sorted(set(skus) | set(inventory["sku"].unique()))
    index = pd.MultiIndex.from_product(
        [skus, pd.date_range(lo, hi, freq="D")], names=["sku", "date"]
    )

    panel = pd.DataFrame(index=index)
    # Standard signals always get a column; any other metric's signal is added after them.
    extra = sorted(set(intent_counts.columns) - set(INTENT_SIGNALS))
    for signal in (*INTENT_SIGNALS, *extra):
        if signal in intent_counts:
            panel[signal] = intent_counts[signal].reindex(index, fill_value=0)
        else:
            panel[signal] = 0
    panel[Signal.ORDER] = orders.reindex(index, fill_value=0)
    panel = panel.fillna(0).astype("int64")

    if inventory is not None:
        inv = inventory.assign(date=pd.to_datetime(inventory["date"]).dt.normalize())
        inv = inv.set_index(["sku", "date"])["on_hand"].reindex(index)
        panel["on_hand"] = inv.groupby(level="sku").ffill().astype("float64")
    else:
        panel["on_hand"] = np.nan
    panel["in_stock"] = panel["on_hand"].isna() | (panel["on_hand"] > 0)

    columns = ["sku", "date", *INTENT_SIGNALS, *extra, Signal.ORDER, "on_hand", "in_stock"]
    return panel.reset_index().loc[:, columns]


def validate_panel(panel: pd.DataFrame) -> None:
    """Raise if a panel breaks the contract the model relies on."""
    missing = set(PANEL_COLUMNS) - set(panel.columns)
    if missing:
        raise ValueError(f"panel is missing columns: {sorted(missing)}")
    if panel.duplicated(["sku", "date"]).any():
        raise ValueError("panel has duplicate (sku, date) rows")
    counts = panel.loc[:, [*INTENT_SIGNALS, Signal.ORDER]]
    if (counts < 0).to_numpy().any():
        raise ValueError("panel has negative counts")
