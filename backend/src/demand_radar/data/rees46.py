"""Loader for the public REES46 e-commerce behavior dataset.

The dataset ("eCommerce behavior data from multi category store", on Kaggle)
logs real product views, cart adds and purchases with user ids and timestamps,
which lets us check that intent leads orders on data we did not generate.
Download it yourself (Kaggle login required) and pass the CSV path; nothing
from it is committed.

Files are several GB, so we stream in chunks and keep only per-day counts.
Deduplication of (profile, product, day, signal) happens within a chunk. The
files are sorted by time, so a repeat can only slip through at a chunk
boundary; the overcount is negligible and the memory saving is large.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from demand_radar.data.panel import INTENT_SIGNALS, PANEL_COLUMNS, Signal

EVENT_TYPE_TO_SIGNAL = {
    "view": Signal.VIEW,
    "cart": Signal.CART,
    "purchase": Signal.ORDER,
}
USECOLS = ["event_time", "event_type", "product_id", "user_id"]


def load_rees46(
    csv_path: str | Path,
    *,
    top_n_products: int = 200,
    chunksize: int = 2_000_000,
) -> pd.DataFrame:
    """Return a daily panel for the ``top_n_products`` with the most purchases."""
    partials = []
    reader = pd.read_csv(
        csv_path,
        usecols=USECOLS,
        dtype={"event_type": "category", "product_id": "int64", "user_id": "int64"},
        chunksize=chunksize,
    )
    for chunk in reader:
        chunk = chunk[chunk["event_type"].isin(EVENT_TYPE_TO_SIGNAL)]
        chunk = chunk.assign(
            signal=chunk["event_type"].map(EVENT_TYPE_TO_SIGNAL).astype(str),
            date=pd.to_datetime(chunk["event_time"], utc=True).dt.tz_localize(None).dt.normalize(),
        )
        deduped = chunk.drop_duplicates(["user_id", "product_id", "date", "signal"])
        partials.append(deduped.groupby(["product_id", "date", "signal"]).size())

    counts = pd.concat(partials).groupby(level=[0, 1, 2]).sum().unstack("signal", fill_value=0)
    totals = counts.get(Signal.ORDER, pd.Series(0, index=counts.index)).groupby(level=0).sum()
    keep = totals.nlargest(top_n_products).index
    counts = counts[counts.index.get_level_values(0).isin(keep)]

    dates = pd.date_range(
        counts.index.get_level_values(1).min(), counts.index.get_level_values(1).max()
    )
    full = pd.MultiIndex.from_product([sorted(keep), dates], names=["product_id", "date"])
    counts = counts.reindex(full, fill_value=0)

    panel = pd.DataFrame(index=full).reset_index()
    panel["sku"] = "P" + panel.pop("product_id").astype(str)
    for signal in (*INTENT_SIGNALS, Signal.ORDER):
        panel[signal] = counts[signal].to_numpy() if signal in counts else 0
    panel["on_hand"] = float("nan")  # the dataset has no inventory
    panel["in_stock"] = True
    return panel.loc[:, list(PANEL_COLUMNS)]
