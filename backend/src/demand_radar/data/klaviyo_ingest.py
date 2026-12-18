"""Read intent signals out of a Klaviyo account.

Klaviyo's standard e-commerce metrics (from the Shopify and other store
integrations) name the product differently per event, and Started Checkout
carries a list of items. ``SignalMapping`` says, per metric, which signal it
is and where to find the product, so custom integrations can be supported by
configuration instead of code.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import pairwise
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


EVENT_FIELDS = ("datetime", "event_properties")
INGEST_WORKERS = 8


def time_slices(since: datetime, until: datetime, n: int) -> list[tuple[datetime, datetime]]:
    """Split ``[since, until)`` into ``n`` contiguous, non-overlapping windows."""
    step = (until - since) / n
    edges = [since + step * i for i in range(n)] + [until]
    return list(pairwise(edges))


def events_from_klaviyo(
    client: KlaviyoClient,
    *,
    since: datetime,
    until: datetime | None = None,
    mappings: Iterable[SignalMapping] = DEFAULT_MAPPINGS,
    workers: int = INGEST_WORKERS,
    metric_ids: dict[str, str] | None = None,
) -> tuple[pd.DataFrame, IngestReport]:
    """Pull mapped metrics from Klaviyo into an events frame for ``build_daily_panel``.

    Event pages can only be read one after another, so a single cursor is
    bound by round-trip time (~0.5 s a page of 200). Each metric's window is
    split into ``workers`` slices fetched in parallel, well inside Klaviyo's
    rate limit; the client retries any 429 with backoff. Rows come back in
    metric and time order regardless of which slice finishes first. Pass
    ``metric_ids`` to skip looking them up again.
    """
    until = until or datetime.now(UTC)
    report = IngestReport()
    if metric_ids is None:
        metric_ids = client.metric_ids_by_name()
    jobs: list[tuple[SignalMapping, str, datetime, datetime]] = []
    for mapping in mappings:
        metric_id = metric_ids.get(mapping.metric)
        if metric_id is None:
            report.missing_metrics.append(mapping.metric)
            continue
        jobs.extend((mapping, metric_id, a, b) for a, b in time_slices(since, until, workers))

    def fetch(job: tuple[SignalMapping, str, datetime, datetime]) -> list[dict[str, Any]]:
        _, metric_id, a, b = job
        return list(client.iter_events(metric_id, since=a, until=b, fields=EVENT_FIELDS))

    rows: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max(workers, 1)) as pool:
        for (mapping, *_), events in zip(jobs, pool.map(fetch, jobs), strict=True):
            for event in events:
                report.events_read += 1
                produced = list(rows_from_event(event, mapping))
                if not produced:
                    report.skipped_no_sku += 1
                rows.extend(produced)
    report.rows_kept = len(rows)
    frame = pd.DataFrame.from_records(rows, columns=list(EVENT_COLUMNS))
    return frame, report


UNASSIGNED_SUPPLIER = "No supplier set"
CATALOG_DEFAULTS = {
    "category": "Uncategorized",
    "supplier": UNASSIGNED_SUPPLIER,
    "lead_time_days": 30,
    "unit_cost": 0.0,
}


def catalog_from_klaviyo(
    client: KlaviyoClient, as_of: pd.Timestamp
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Read the catalog and today's stock from Klaviyo.

    Returns a catalog table (``sku``, ``name``, ``price``, ``category``,
    ``supplier``, ``lead_time_days``, ``unit_cost``) and an inventory table with one
    ``on_hand`` row per product at ``as_of``. Supply terms come from item
    ``custom_metadata`` when present. Klaviyo only holds current inventory, so
    past stockouts can't be reconstructed from it.
    """
    rows = []
    for item in client.iter_catalog_items():
        attrs = item.get("attributes", {})
        meta = attrs.get("custom_metadata") or {}
        sku = attrs.get("external_id") or item["id"].rsplit(":::", 1)[-1]
        rows.append(
            {
                "sku": str(sku),
                "name": attrs.get("title") or str(sku),
                "image_url": attrs.get("image_full_url") or None,
                "price": float(attrs.get("price") or 0.0),
                **{k: meta.get(k, v) for k, v in CATALOG_DEFAULTS.items()},
            }
        )
    catalog = pd.DataFrame(rows, columns=["sku", "name", "image_url", "price", *CATALOG_DEFAULTS])

    stock: dict[str, float] = {}
    for variant in client.iter_catalog_variants():
        attrs = variant.get("attributes", {})
        sku = str(attrs.get("sku") or "").removesuffix("-default")
        qty = attrs.get("inventory_quantity")
        if sku and qty is not None:
            stock[sku] = stock.get(sku, 0.0) + float(qty)
    inventory = pd.DataFrame(
        {
            "sku": list(stock),
            "date": pd.Timestamp(as_of).normalize(),
            "on_hand": list(stock.values()),
        }
    )
    return catalog, inventory
