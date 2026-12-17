"""Data layer: a daily per-product panel of intent signals, orders and stock.

Every source (simulated store, public dataset, live Klaviyo account) is reduced
to the same panel so the forecasting code never cares where data came from.
"""

from demand_radar.data.panel import (
    INTENT_SIGNALS,
    PANEL_COLUMNS,
    Signal,
    build_daily_panel,
    validate_panel,
)

__all__ = ["INTENT_SIGNALS", "PANEL_COLUMNS", "Signal", "build_daily_panel", "validate_panel"]
