"""Resolve who an action should reach from the ingested event log."""

from __future__ import annotations

import pandas as pd

from demand_radar.data.panel import Signal


class Audiences:
    """Profile lookups over the event table (``EVENT_COLUMNS``) as of a date."""

    def __init__(self, events: pd.DataFrame, as_of: pd.Timestamp) -> None:
        ts = pd.to_datetime(events["timestamp"], utc=True)
        cutoff = pd.Timestamp(as_of).tz_localize("UTC") if pd.Timestamp(as_of).tz is None else as_of
        end = cutoff + pd.Timedelta(days=1)
        self._events = events.assign(timestamp=ts)[ts < end]
        self._end = end

    def _window(self, days: int) -> pd.DataFrame:
        return self._events[self._events["timestamp"] >= self._end - pd.Timedelta(days=days)]

    def _profiles(self, frame: pd.DataFrame) -> list[str]:
        return sorted(frame["profile_id"].dropna().astype(str).unique())

    def viewers_without_purchase(self, sku: str, days: int = 30) -> list[str]:
        """Recent viewers of ``sku`` who haven't bought it in the same window."""
        w = self._window(days)
        w = w[w["sku"] == sku]
        viewers = set(self._profiles(w[w["signal"] == Signal.VIEW]))
        buyers = set(self._profiles(w[w["signal"] == Signal.ORDER]))
        return sorted(viewers - buyers)

    def waitlist(self, sku: str, days: int = 60) -> list[str]:
        """Profiles who asked to hear when ``sku`` is back in stock."""
        w = self._window(days)
        return self._profiles(w[(w["sku"] == sku) & (w["signal"] == Signal.BACK_IN_STOCK)])

    def top_customers(self, limit: int, days: int = 180) -> list[str]:
        """Most units bought across the store, ties broken by profile id for stability."""
        w = self._window(days)
        orders = w[w["signal"] == Signal.ORDER]
        totals = orders.groupby(orders["profile_id"].astype(str))["quantity"].sum()
        ranked = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
        return [pid for pid, _ in ranked[:limit]]
