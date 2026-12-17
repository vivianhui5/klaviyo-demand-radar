"""Read intent signals out of a Klaviyo account.

Klaviyo's standard e-commerce metrics (from the Shopify and other store
integrations) name the product differently per event, and Started Checkout
carries a list of items. ``SignalMapping`` says, per metric, which signal it
is and where to find the product, so custom integrations can be supported by
configuration instead of code.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import pandas as pd

from demand_radar.data.panel import EVENT_COLUMNS, Signal
from demand_radar.klaviyo import KlaviyoClient


@dataclass(frozen=True)
class SignalMapping:
    metric: str
    signal: Signal
    sku_keys: tuple[str, ...] = ("SKU", "ProductID", "product_id", "sku")
    items_key: str | None = None  # property holding a list of line items
    quantity_key: str | None = None


DEFAULT_MAPPINGS: tuple[SignalMapping, ...] = (
    SignalMapping("Viewed Product", Signal.VIEW),
    SignalMapping("Added to Cart", Signal.CART, sku_keys=("AddedItemSKU", "AddedItemProductID")),
    SignalMapping("Started Checkout", Signal.CHECKOUT, items_key="Items"),
    SignalMapping("Subscribed to Back in Stock", Signal.BACK_IN_STOCK),
    SignalMapping("Clicked Email", Signal.EMAIL_CLICK),
    SignalMapping("Ordered Product", Signal.ORDER, quantity_key="Quantity"),
)


@dataclass
class IngestReport:
    events_read: int = 0
    rows_kept: int = 0
    skipped_no_sku: int = 0
    missing_metrics: list[str] = field(default_factory=list)


def _first(props: dict[str, Any], keys: Iterable[str]) -> str | None:
    for key in keys:
        value = props.get(key)
        if value not in (None, ""):
            return str(value)
    return None


def rows_from_event(event: dict[str, Any], mapping: SignalMapping) -> Iterator[dict[str, Any]]:
    """Turn one Klaviyo event resource into zero or more panel event rows."""
    attrs = event.get("attributes", {})
    props = attrs.get("event_properties") or {}
    profile = ((event.get("relationships") or {}).get("profile") or {}).get("data") or {}
    base = {
        "profile_id": profile.get("id"),
        "timestamp": attrs.get("datetime") or attrs.get("timestamp"),
        "signal": str(mapping.signal),
    }
    items = props.get(mapping.items_key) if mapping.items_key else None
    lines = items if isinstance(items, list) else [props]
    for line in lines:
        if not isinstance(line, dict):
            continue
        sku = _first(line, mapping.sku_keys)
        if sku is None:
            continue
        qty = 1
        if mapping.quantity_key:
            try:
                qty = max(int(float(line.get(mapping.quantity_key, 1))), 0)
            except (TypeError, ValueError):
                qty = 1
        yield {**base, "sku": sku, "quantity": qty}


def events_from_klaviyo(
    client: KlaviyoClient,
    *,
    since: datetime,
    until: datetime | None = None,
    mappings: Iterable[SignalMapping] = DEFAULT_MAPPINGS,
) -> tuple[pd.DataFrame, IngestReport]:
    """Pull mapped metrics from Klaviyo into an events frame for ``build_daily_panel``."""
    report = IngestReport()
    metric_ids = client.metric_ids_by_name()
    rows: list[dict[str, Any]] = []
    for mapping in mappings:
        metric_id = metric_ids.get(mapping.metric)
        if metric_id is None:
            report.missing_metrics.append(mapping.metric)
            continue
        for event in client.iter_events(metric_id, since=since, until=until):
            report.events_read += 1
            produced = list(rows_from_event(event, mapping))
            if not produced:
                report.skipped_no_sku += 1
            rows.extend(produced)
    report.rows_kept = len(rows)
    frame = pd.DataFrame.from_records(rows, columns=list(EVENT_COLUMNS))
    return frame, report
