"""Read intent signals out of a Klaviyo account.

Klaviyo's standard e-commerce metrics (from the Shopify and other store
integrations) name the product differently per event, and Started Checkout
carries a list of items. ``SignalMapping`` says, per metric, which signal it
is and where to find the product, so custom integrations can be supported by
configuration instead of code.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import islice, pairwise
from typing import Any

import pandas as pd

from demand_radar.data.panel import EVENT_COLUMNS, Signal
from demand_radar.klaviyo import KlaviyoClient


@dataclass(frozen=True)
class SignalMapping:
    metric: str
    signal: str  # a Signal for the standard metrics, or a key made from the metric's name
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


ORDER_METRICS = ("Ordered Product", "Placed Order")
SAMPLE_EVENTS = 20


def signal_key(metric: str) -> str:
    """Panel column for a discovered metric: "Added to Wishlist" -> "metric_added_to_wishlist"."""
    return "metric_" + re.sub(r"[^a-z0-9]+", "_", metric.lower()).strip("_")


@dataclass(frozen=True)
class UnusableMetric:
    metric: str
    reason: str


def discover_mappings(
    client: KlaviyoClient,
    metric_ids: dict[str, str],
    known: Iterable[SignalMapping] = DEFAULT_MAPPINGS,
) -> tuple[list[SignalMapping], list[UnusableMetric]]:
    """Find the account's other metrics whose events name a product.

    Each unmapped metric's first few events are checked for a SKU, either on
    the event or on its line items. Those that have one can become forecast
    signals; the rest are reported with the reason they can't.
    """
    mapped = {m.metric for m in known}
    found: list[SignalMapping] = []
    unusable: list[UnusableMetric] = []
    for name, metric_id in sorted(metric_ids.items()):
        if name in mapped or name in ORDER_METRICS:
            continue
        events = list(islice(client.iter_events(metric_id, fields=EVENT_FIELDS), SAMPLE_EVENTS))
        if not events:
            unusable.append(UnusableMetric(name, "No events yet"))
            continue
        for candidate in (
            SignalMapping(name, signal_key(name)),
            SignalMapping(name, signal_key(name), items_key="Items"),
        ):
            if any(next(rows_from_event(e, candidate), None) for e in events):
                found.append(candidate)
                break
        else:
            unusable.append(
                UnusableMetric(name, "Its events don't name a product, so it can't predict one")
            )
    return found, unusable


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


Window = tuple[SignalMapping, datetime, datetime]


def fetch_windows(
    client: KlaviyoClient,
    windows: Sequence[Window],
    *,
    metric_ids: dict[str, str],
    workers: int = INGEST_WORKERS,
) -> tuple[list[pd.DataFrame], IngestReport]:
    """Fetch each ``(mapping, since, until)`` window; returns one frame per window.

    Event pages can only be read one after another, so a single cursor is
    bound by round-trip time (~0.5 s a page of 200). Every window is split into
    ``workers`` slices and all slices share one pool, well inside Klaviyo's
    rate limit, so a long metric's tail overlaps the others; the client retries
    any 429 with backoff. Rows come back in window and time order regardless of
    which slice finishes first. Every mapping's metric must be in ``metric_ids``.
    """
    report = IngestReport()
    jobs: list[tuple[int, SignalMapping, str, datetime, datetime]] = []
    for i, (mapping, since, until) in enumerate(windows):
        metric_id = metric_ids[mapping.metric]
        jobs.extend((i, mapping, metric_id, a, b) for a, b in time_slices(since, until, workers))

    def fetch(job: tuple[int, SignalMapping, str, datetime, datetime]) -> list[dict[str, Any]]:
        _, _, metric_id, a, b = job
        return list(client.iter_events(metric_id, since=a, until=b, fields=EVENT_FIELDS))

    rows: list[list[dict[str, Any]]] = [[] for _ in windows]
    with ThreadPoolExecutor(max_workers=max(workers, 1)) as pool:
        for (i, mapping, *_), events in zip(jobs, pool.map(fetch, jobs), strict=True):
            for event in events:
                report.events_read += 1
                produced = list(rows_from_event(event, mapping))
                if not produced:
                    report.skipped_no_sku += 1
                rows[i].extend(produced)
    report.rows_kept = sum(len(r) for r in rows)
    frames = [pd.DataFrame.from_records(r, columns=list(EVENT_COLUMNS)) for r in rows]
    return frames, report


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

    Pass ``metric_ids`` to skip looking them up again.
    """
    until = until or datetime.now(UTC)
    if metric_ids is None:
        metric_ids = client.metric_ids_by_name()
    mappings = list(mappings)
    present = [m for m in mappings if m.metric in metric_ids]
    frames, report = fetch_windows(
        client, [(m, since, until) for m in present], metric_ids=metric_ids, workers=workers
    )
    report.missing_metrics = [m.metric for m in mappings if m.metric not in metric_ids]
    return concat_events(frames), report


def concat_events(frames: Iterable[pd.DataFrame]) -> pd.DataFrame:
    kept = [f for f in frames if not f.empty]
    if not kept:
        return pd.DataFrame(columns=list(EVENT_COLUMNS))
    return pd.concat(kept, ignore_index=True)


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
