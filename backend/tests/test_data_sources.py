import numpy as np
import pandas as pd
import pytest

from demand_radar.data import build_daily_panel, validate_panel
from demand_radar.data.klaviyo_ingest import DEFAULT_MAPPINGS, rows_from_event
from demand_radar.data.klaviyo_seed import chunk_events
from demand_radar.data.rees46 import load_rees46
from demand_radar.data.simulate import panel_to_events, simulate_store

MAPPING = {m.metric: m for m in DEFAULT_MAPPINGS}


@pytest.fixture(scope="module")
def store():
    return simulate_store(n_skus=6, days=150, seed=3)


def test_simulated_panel_is_valid_and_deterministic(store):
    validate_panel(store.panel)
    again = simulate_store(n_skus=6, days=150, seed=3)
    pd.testing.assert_frame_equal(store.panel, again.panel)


def test_simulation_produces_stockouts_with_back_in_stock_signups(store):
    out = store.panel[~store.panel["in_stock"]]
    assert len(out) > 0, "the naive reorder policy should run out during spikes"
    assert (
        out["back_in_stock"].mean()
        > store.panel.loc[store.panel["in_stock"], "back_in_stock"].mean()
    )


def test_views_lead_orders_in_simulation(store):
    # Cross-correlation between views and true demand should peak at a positive lag.
    truth = store.true_demand
    sku = truth["sku"].iloc[0]
    views = store.panel.loc[store.panel.sku == sku, "views"].to_numpy(float)
    demand = truth.loc[truth.sku == sku, "demand"].to_numpy(float)
    corr = [np.corrcoef(views[: len(views) - lag], demand[lag:])[0, 1] for lag in range(0, 15)]
    assert int(np.argmax(corr)) > 3


def test_panel_to_events_round_trips_through_build(store):
    one = store.panel[store.panel.sku == store.panel.sku.iloc[0]].head(10)
    events = panel_to_events(one, max_profiles=500)
    rebuilt = build_daily_panel(events)
    merged = one.merge(rebuilt, on=["sku", "date"], suffixes=("", "_rebuilt"))
    assert (merged["orders"] == merged["orders_rebuilt"]).all()
    assert (merged["views"] == merged["views_rebuilt"]).all()


def test_simulated_profiles_are_ids_not_email_addresses(store):
    events = panel_to_events(store.panel.head(40), max_profiles=50)
    assert not events["profile_id"].str.contains("@").any()


def test_checkout_items_are_exploded_into_one_row_per_sku():
    event = {
        "attributes": {
            "datetime": "2027-01-01T10:00:00+00:00",
            "event_properties": {"Items": [{"SKU": "A"}, {"SKU": "B"}, {"name": "no sku"}]},
        },
        "relationships": {"profile": {"data": {"id": "P1"}}},
    }
    rows = list(rows_from_event(event, MAPPING["Started Checkout"]))
    assert [r["sku"] for r in rows] == ["A", "B"]
    assert all(r["profile_id"] == "P1" and r["signal"] == "checkouts" for r in rows)


def test_ordered_product_reads_quantity_and_falls_back_on_bad_values():
    def ev(qty):
        return {"attributes": {"datetime": "x", "event_properties": {"SKU": "A", "Quantity": qty}}}

    assert next(rows_from_event(ev("3"), MAPPING["Ordered Product"]))["quantity"] == 3
    assert next(rows_from_event(ev("bad"), MAPPING["Ordered Product"]))["quantity"] == 1


def test_events_without_a_sku_are_skipped():
    event = {"attributes": {"datetime": "x", "event_properties": {"URL": "https://x"}}}
    assert list(rows_from_event(event, MAPPING["Clicked Email"])) == []


def test_seed_jobs_respect_size_limit_and_group_by_profile(store):
    events = panel_to_events(store.panel.head(40), max_profiles=50)
    prices = dict(zip(store.catalog.sku, store.catalog.price, strict=True))
    jobs = list(chunk_events(events, prices, max_events=100))
    assert sum(sum(len(v) for v in job.values()) for job in jobs) == len(events)
    assert all(sum(len(v) for v in job.values()) <= 100 for job in jobs)
    first = next(iter(jobs[0].values()))[0]
    assert first["unique_id"].startswith("seed-")


def test_rees46_loader_builds_panel_from_csv(tmp_path):
    csv = tmp_path / "events.csv"
    pd.DataFrame(
        {
            "event_time": [
                "2019-10-01 10:00:00 UTC",
                "2019-10-01 10:05:00 UTC",
                "2019-10-01 11:00:00 UTC",
                "2019-10-02 09:00:00 UTC",
                "2019-10-02 09:30:00 UTC",
            ],
            "event_type": ["view", "view", "cart", "purchase", "remove_from_cart"],
            "product_id": [11, 11, 11, 11, 11],
            "category_id": [1] * 5,
            "user_id": [5, 5, 6, 6, 6],
        }
    ).to_csv(csv, index=False)
    panel = load_rees46(csv, top_n_products=5, chunksize=2)
    validate_panel(panel)
    assert panel["views"].tolist() == [1, 0]
    assert panel["orders"].tolist() == [0, 1]
    assert panel["sku"].unique().tolist() == ["P11"]


def test_catalog_from_klaviyo_reads_supply_terms_and_stock():
    from demand_radar.data.klaviyo_ingest import catalog_from_klaviyo

    class FakeClient:
        def iter_catalog_items(self):
            yield {
                "id": "$custom:::$default:::SKU-1",
                "attributes": {
                    "external_id": "SKU-1",
                    "title": "Margaux Blazer in Onyx",
                    "image_full_url": "https://shop.example/blazer.png",
                    "price": 180,
                    "custom_metadata": {
                        "category": "Blazers",
                        "supplier": "Atelier Ruiz Tailoring",
                        "lead_time_days": 60,
                    },
                },
            }
            yield {"id": "$custom:::$default:::SKU-2", "attributes": {"title": "Mug"}}

        def iter_catalog_variants(self):
            yield {"attributes": {"sku": "SKU-1-default", "inventory_quantity": 12}}
            yield {"attributes": {"sku": "SKU-2", "inventory_quantity": None}}

    catalog, inventory = catalog_from_klaviyo(FakeClient(), pd.Timestamp("2026-12-01 15:00"))
    rows = catalog.set_index("sku")
    assert rows.loc["SKU-1", "lead_time_days"] == 60
    assert rows.loc["SKU-1", "unit_cost"] == 0.0  # default when the merchant hasn't set it
    assert rows.loc["SKU-2", "category"] == "Uncategorized"
    assert rows.loc["SKU-1", "supplier"] == "Atelier Ruiz Tailoring"
    assert rows.loc["SKU-2", "supplier"] == "No supplier set"
    assert rows.loc["SKU-1", "image_url"] == "https://shop.example/blazer.png"
    assert pd.isna(rows.loc["SKU-2", "image_url"])
    assert inventory.to_dict("records") == [
        {"sku": "SKU-1", "date": pd.Timestamp("2026-12-01"), "on_hand": 12.0}
    ]


def test_load_klaviyo_builds_store_from_account_data():
    from datetime import UTC, datetime, timedelta

    from demand_radar.api.store import load_klaviyo

    viewed = datetime.now(UTC) - timedelta(days=3)

    class FakeClient:
        def metric_ids_by_name(self):
            return {"Viewed Product": "M1"}

        def iter_events(self, metric_id, *, since, until, fields=None):
            assert metric_id == "M1"
            if since <= viewed < until:
                yield {
                    "attributes": {
                        "datetime": viewed.isoformat(),
                        "event_properties": {"SKU": "SKU-1"},
                    },
                    "relationships": {"profile": {"data": {"id": "P1"}}},
                }

        def iter_catalog_items(self):
            yield {"id": "$custom:::$default:::SKU-1", "attributes": {"title": "Blazer"}}

        def iter_catalog_variants(self):
            yield {"attributes": {"sku": "SKU-1", "inventory_quantity": 4}}

        def get(self, path):
            assert path == "accounts"
            org = {"organization_name": "Monday's Best"}
            return {"data": [{"attributes": {"contact_information": org}}]}

    data = load_klaviyo(FakeClient(), history_days=30)
    assert data.source == "klaviyo"
    assert data.name == "Monday's Best"
    assert data.panel["views"].sum() == 1
    assert set(data.panel["sku"]) == {"SKU-1"}
    assert data.panel["date"].min() == pd.Timestamp(viewed.date())  # no empty lead-in


def test_time_slices_cover_the_window_without_gaps():
    from datetime import UTC, datetime
    from itertools import pairwise

    from demand_radar.data.klaviyo_ingest import time_slices

    since, until = datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 31, tzinfo=UTC)
    slices = time_slices(since, until, 7)
    assert len(slices) == 7
    assert slices[0][0] == since and slices[-1][1] == until
    assert all(a[1] == b[0] for a, b in pairwise(slices))


def test_parallel_ingest_keeps_metric_and_time_order():
    from datetime import UTC, datetime, timedelta

    from demand_radar.data.klaviyo_ingest import events_from_klaviyo

    start = datetime(2026, 1, 1, tzinfo=UTC)
    stamps = [start + timedelta(hours=7 * i) for i in range(100)]

    class FakeClient:
        def metric_ids_by_name(self):
            return {"Viewed Product": "V", "Ordered Product": "O"}

        def iter_events(self, metric_id, *, since, until, fields=None):
            assert fields == ("datetime", "event_properties")
            for t in stamps:
                if since <= t < until:
                    yield {
                        "attributes": {"datetime": t.isoformat(), "event_properties": {"SKU": "A"}},
                        "relationships": {"profile": {"data": {"id": metric_id}}},
                    }

    frame, report = events_from_klaviyo(
        FakeClient(), since=start, until=start + timedelta(days=30), workers=4
    )
    assert report.events_read == 200
    assert "Added to Cart" in report.missing_metrics
    assert list(frame["profile_id"]) == ["V"] * 100 + ["O"] * 100
    assert list(frame["timestamp"][:100]) == [t.isoformat() for t in stamps]


def test_every_simulated_product_has_a_drawable_illustration():
    import xml.etree.ElementTree as ET

    from demand_radar.data.illustrations import _mix, draw
    from demand_radar.data.simulate import PRODUCTS

    for products in PRODUCTS.values():
        for product in products:
            svg = ET.fromstring(draw(product.shape, product.color, title=product.name))
            assert svg.tag.endswith("svg")
            text = ET.tostring(svg, encoding="unicode")
            assert _mix(product.color, "#ffffff", 0.1) in text  # fabric built from its color


def test_seed_sends_absolute_image_urls():
    from demand_radar.data.klaviyo_seed import seed_account

    calls = []

    class FakeClient:
        def upsert_catalog_item(self, sku, **kwargs):
            calls.append((sku, kwargs["image_url"]))

    catalog = simulate_store(n_skus=2, days=30).catalog
    events = pd.DataFrame(columns=["sku", "profile_id", "timestamp", "signal", "quantity"])
    seed_account(FakeClient(), catalog, events, {}, image_base="https://boutique.example/")
    assert calls == [
        ("SKU-1000", "https://boutique.example/products/sku-1000.svg"),
        ("SKU-1001", "https://boutique.example/products/sku-1001.svg"),
    ]


def test_history_starts_at_the_first_event_within_the_window():
    from demand_radar.api.store import history_start

    earliest = pd.Timestamp("2026-10-01")
    events = pd.DataFrame({"timestamp": ["2026-11-15T09:30:00Z", "2026-12-01T10:00:00Z"]})
    assert history_start(events, earliest) == pd.Timestamp("2026-11-15")
    older = pd.DataFrame({"timestamp": ["2026-09-01T00:00:00Z"]})
    assert history_start(older, earliest) == earliest
    assert history_start(events.iloc[0:0], earliest) == earliest


def test_short_history_without_empty_lead_in_recovers_signal_leads():
    from demand_radar.api.store import history_start
    from demand_radar.data.panel import Signal
    from demand_radar.data.simulate import SIGNAL_LEAD_DAYS
    from demand_radar.forecast.model import pooled_leads

    store = simulate_store(seed=7)
    recent = store.panel[store.panel["date"] > store.panel["date"].max() - pd.Timedelta(days=60)]
    events = panel_to_events(recent, max_profiles=200)
    end = recent["date"].max()
    window_start = end - pd.Timedelta(days=119)  # asks for 120 days, has 60

    padded = build_daily_panel(events, start=window_start, end=end)
    trimmed = build_daily_panel(events, start=history_start(events, window_start), end=end)

    def view_lead(panel):
        return pooled_leads(panel)["all"][Signal.VIEW]["lead"]

    true_lead = SIGNAL_LEAD_DAYS[Signal.VIEW]
    assert abs(view_lead(trimmed) - true_lead) <= 2
    assert view_lead(padded) < view_lead(trimmed)


def test_seed_before_sends_only_older_days(tmp_path, monkeypatch):
    from demand_radar import cli

    store = simulate_store(n_skus=3, days=40, seed=1)
    store.panel.to_csv(tmp_path / "panel.csv", index=False)
    store.catalog.to_csv(tmp_path / "catalog.csv", index=False)
    sent = {}

    def fake_seed(client, catalog, events, stock, image_base=None):
        sent["events"] = events
        return type("Report", (), {"catalog_items": 3, "events": len(events), "jobs": 1})()

    monkeypatch.setattr(cli, "seed_account", fake_seed)
    monkeypatch.setattr(cli.KlaviyoClient, "from_settings", lambda s: _NullClient())
    cutoff = store.panel["date"].max() - pd.Timedelta(days=9)
    cli.main(["seed", "--sim", str(tmp_path), "--days", "30", "--before", str(cutoff.date())])

    days = pd.to_datetime(sent["events"]["timestamp"]).dt.tz_localize(None).dt.normalize()
    assert days.max() < cutoff
    assert days.min() >= store.panel["date"].max() - pd.Timedelta(days=29)


def test_seed_from_sku_sends_only_new_products(tmp_path, monkeypatch, isolated_event_cache):
    from demand_radar import cli

    isolated_event_cache.mkdir()
    (isolated_event_cache / "events-old.json").write_text("{}")

    store = simulate_store(n_skus=6, days=40, seed=1)
    store.panel.to_csv(tmp_path / "panel.csv", index=False)
    store.catalog.to_csv(tmp_path / "catalog.csv", index=False)
    sent = {}

    def fake_seed(client, catalog, events, stock, image_base=None):
        sent["events"], sent["catalog"] = events, catalog
        return type(
            "Report", (), {"catalog_items": len(catalog), "events": len(events), "jobs": 1}
        )()

    monkeypatch.setattr(cli, "seed_account", fake_seed)
    monkeypatch.setattr(cli.KlaviyoClient, "from_settings", lambda s: _NullClient())
    cli.main(["seed", "--sim", str(tmp_path), "--days", "20", "--from-sku", "SKU-1004"])

    assert set(sent["events"]["sku"]) == {"SKU-1004", "SKU-1005"}
    assert len(sent["catalog"]) == 6  # the whole catalog is still upserted
    assert not list(isolated_event_cache.iterdir())  # seeding clears the configured cache


class _NullClient:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_discover_mappings_finds_product_metrics_and_explains_the_rest():
    from demand_radar.data.klaviyo_ingest import discover_mappings, signal_key

    def event(props):
        return {
            "attributes": {"datetime": "2027-01-01T00:00:00Z", "event_properties": props},
            "relationships": {"profile": {"data": {"id": "P1"}}},
        }

    samples = {
        "W": [event({"SKU": "SKU-1"})],
        "G": [event({"Items": [{"SKU": "SKU-2"}]})],
        "E": [event({"Subject": "Hello"})],
        "N": [],
    }

    class FakeClient:
        def __init__(self):
            self.read = []

        def iter_events(self, metric_id, *, fields=None):
            self.read.append(metric_id)
            yield from samples[metric_id]

    client = FakeClient()
    found, unusable = discover_mappings(
        client,
        {
            "Viewed Product": "V",  # already a standard signal
            "Placed Order": "O",  # an order metric, never a signal
            "Added to Wishlist": "W",
            "Gift Box Built": "G",
            "Opened Email": "E",
            "Quiz Started": "N",
        },
    )
    assert sorted(client.read) == ["E", "G", "N", "W"]
    by_metric = {m.metric: m for m in found}
    assert by_metric["Added to Wishlist"].signal == signal_key("Added to Wishlist")
    assert by_metric["Added to Wishlist"].signal == "metric_added_to_wishlist"
    assert by_metric["Gift Box Built"].items_key == "Items"
    reasons = {u.metric: u.reason for u in unusable}
    assert reasons["Quiz Started"] == "No events yet"
    assert "don't name a product" in reasons["Opened Email"]


def test_load_klaviyo_offers_discovered_metrics_as_signals():
    from datetime import UTC, datetime, timedelta

    from demand_radar.api.store import load_klaviyo

    when = datetime.now(UTC) - timedelta(days=2)

    def event(sku):
        return {
            "attributes": {"datetime": when.isoformat(), "event_properties": {"SKU": sku}},
            "relationships": {"profile": {"data": {"id": "P1"}}},
        }

    class FakeClient:
        def metric_ids_by_name(self):
            return {"Viewed Product": "V", "Added to Wishlist": "W", "Opened Email": "E"}

        def iter_events(self, metric_id, *, since=None, until=None, fields=None):
            if metric_id == "E":
                yield {"attributes": {"datetime": when.isoformat(), "event_properties": {}}}
            elif since is None or since <= when < until:
                yield event("SKU-1")

        def iter_catalog_items(self):
            yield {"id": "$custom:::$default:::SKU-1", "attributes": {"title": "Blazer"}}

        def iter_catalog_variants(self):
            return iter(())

        def get(self, path):
            return {"data": []}

    data = load_klaviyo(FakeClient(), history_days=30)
    assert data.signals == {
        "views": "Viewed Product",
        "metric_added_to_wishlist": "Added to Wishlist",
    }
    assert data.panel["metric_added_to_wishlist"].sum() == 1
    assert [u.metric for u in data.unusable] == ["Opened Email"]
