"""Load a simulated store into a Klaviyo test account.

The seeded events use Klaviyo's standard metric names and property keys, so
ingestion reads them through exactly the same path a real Shopify-connected
account would use.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import pandas as pd

from demand_radar.data.klaviyo_ingest import DEFAULT_MAPPINGS, UNASSIGNED_SUPPLIER
from demand_radar.data.panel import Signal
from demand_radar.klaviyo import KlaviyoClient

METRIC_FOR_SIGNAL = {m.signal: m.metric for m in DEFAULT_MAPPINGS}
STORE_URL = "https://demo.mondaysbest.example"


@dataclass
class SeedReport:
    catalog_items: int = 0
    events: int = 0
    jobs: int = 0


def event_payload(row: Any, prices: dict[str, float]) -> dict[str, Any]:
    signal = Signal(row.signal)
    sku = row.sku
    price = prices.get(sku, 0.0)
    if signal == Signal.CHECKOUT:
        props: dict[str, Any] = {"Items": [{"SKU": sku, "ProductID": sku, "Quantity": 1}]}
    elif signal == Signal.CART:
        props = {"AddedItemSKU": sku, "AddedItemProductID": sku}
    elif signal == Signal.ORDER:
        props = {"SKU": sku, "ProductID": sku, "Quantity": int(row.quantity)}
    else:
        props = {"SKU": sku, "ProductID": sku}
    # A stable id per synthetic event makes re-running the seeder idempotent.
    unique_id = f"seed-{signal}-{sku}-{row.profile_id}-{pd.Timestamp(row.timestamp).value}"
    return {
        "metric": METRIC_FOR_SIGNAL[signal],
        "properties": props,
        "time": pd.Timestamp(row.timestamp).to_pydatetime(),
        "value": price * int(row.quantity) if signal == Signal.ORDER else None,
        "unique_id": unique_id,
    }


def chunk_events(
    events: pd.DataFrame, prices: dict[str, float], *, max_events: int = 1000
) -> Iterator[dict[str, list[dict[str, Any]]]]:
    """Group events by profile into jobs of at most ``max_events`` events."""
    batch: dict[str, list[dict[str, Any]]] = defaultdict(list)
    size = 0
    for row in events.sort_values("timestamp").itertuples(index=False):
        batch[row.profile_id].append(event_payload(row, prices))
        size += 1
        if size >= max_events:
            yield dict(batch)
            batch, size = defaultdict(list), 0
    if size:
        yield dict(batch)


def seed_account(
    client: KlaviyoClient,
    catalog: pd.DataFrame,
    events: pd.DataFrame,
    on_hand: dict[str, int],
    image_base: str | None = None,
) -> SeedReport:
    """Load a simulated store into a Klaviyo account.

    Item images are ``image_base`` plus each item's ``image_url`` path, so
    they resolve wherever the frontend serving them is hosted.
    """
    report = SeedReport()
    for item in catalog.itertuples(index=False):
        path = getattr(item, "image_url", None)
        image = f"{image_base.rstrip('/')}{path}" if image_base and isinstance(path, str) else None
        client.upsert_catalog_item(
            item.sku,
            title=item.name,
            description=f"{item.name} ({item.category})",
            url=f"{STORE_URL}/products/{item.sku.lower()}",
            price=float(item.price),
            inventory_quantity=int(on_hand.get(item.sku, 0)),
            custom_metadata={
                "category": item.category,
                "supplier": getattr(item, "supplier", None) or UNASSIGNED_SUPPLIER,
                "lead_time_days": int(item.lead_time_days),
                "unit_cost": float(item.unit_cost),
            },
            image_url=image,
        )
        report.catalog_items += 1

    prices = dict(zip(catalog["sku"], catalog["price"], strict=True))
    for job in chunk_events(events, prices):
        client.bulk_create_events(job)
        report.jobs += 1
        report.events += sum(len(v) for v in job.values())
    return report
