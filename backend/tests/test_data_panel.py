import pandas as pd
import pytest

from demand_radar.data import PANEL_COLUMNS, build_daily_panel, validate_panel


def _events(rows):
    return pd.DataFrame(rows, columns=["sku", "profile_id", "timestamp", "signal", "quantity"])


def test_counts_distinct_profiles_per_day_and_sums_order_units():
    events = _events(
        [
            ("A", "p1", "2027-01-01T10:00:00Z", "views", 1),
            ("A", "p1", "2027-01-01T11:00:00Z", "views", 1),  # same shopper, same day
            ("A", "p2", "2027-01-01T12:00:00Z", "views", 1),
            ("A", "p1", "2027-01-01T13:00:00Z", "orders", 3),
            ("A", "p2", "2027-01-01T14:00:00Z", "orders", 2),
        ]
    )
    panel = build_daily_panel(events)
    row = panel.iloc[0]
    assert row["views"] == 2
    assert row["orders"] == 5
    assert list(panel.columns) == list(PANEL_COLUMNS)


def test_fills_every_product_day_with_zeros():
    events = _events(
        [
            ("A", "p1", "2027-01-01T10:00:00Z", "views", 1),
            ("B", "p1", "2027-01-03T10:00:00Z", "carts", 1),
        ]
    )
    panel = build_daily_panel(events)
    assert len(panel) == 6  # 2 products x 3 days
    assert panel.loc[(panel.sku == "B") & (panel.date == "2027-01-01"), "carts"].item() == 0


def test_inventory_is_forward_filled_and_sets_in_stock():
    events = _events([("A", "p1", "2027-01-01T10:00:00Z", "views", 1)])
    inventory = pd.DataFrame(
        {"sku": ["A", "A"], "date": ["2027-01-01", "2027-01-03"], "on_hand": [5, 0]}
    )
    panel = build_daily_panel(events, inventory, end=pd.Timestamp("2027-01-03"))
    assert panel["on_hand"].tolist() == [5, 5, 0]
    assert panel["in_stock"].tolist() == [True, True, False]


def test_missing_inventory_means_assumed_in_stock():
    events = _events([("A", "p1", "2027-01-01T10:00:00Z", "views", 1)])
    assert build_daily_panel(events)["in_stock"].all()


def test_rejects_events_missing_columns():
    with pytest.raises(ValueError, match="missing columns"):
        build_daily_panel(pd.DataFrame({"sku": ["A"]}))


def test_validate_panel_catches_duplicates():
    events = _events([("A", "p1", "2027-01-01T10:00:00Z", "views", 1)])
    panel = build_daily_panel(events)
    with pytest.raises(ValueError, match="duplicate"):
        validate_panel(pd.concat([panel, panel]))


def test_extra_metric_signals_get_their_own_column():
    events = _events(
        [
            ("A", "p1", "2027-01-01T10:00:00Z", "metric_added_to_wishlist", 1),
            ("A", "p2", "2027-01-01T11:00:00Z", "metric_added_to_wishlist", 1),
            ("A", "p1", "2027-01-02T13:00:00Z", "orders", 1),
        ]
    )
    panel = build_daily_panel(events)
    assert panel["metric_added_to_wishlist"].tolist() == [2, 0]
    # Standard columns keep their place; extras sit just before orders.
    assert (
        list(panel.columns).index("metric_added_to_wishlist")
        == list(panel.columns).index("orders") - 1
    )
