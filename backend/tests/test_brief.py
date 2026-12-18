import pandas as pd

from demand_radar.decisions.actions import ActionKind, PlannedAction
from demand_radar.decisions.inventory import InventoryDecision, Status
from demand_radar.execution.audiences import Audiences
from demand_radar.execution.brief import brief_for, why_for
from demand_radar.execution.flows import Product

AS_OF = pd.Timestamp("2026-12-18")
PRODUCTS = {
    "A": Product("A", "Margaux Blazer"),
    "B": Product("B", "Celeste Blazer"),
    "C": Product("C", "Juliette Jacket"),
}


def events(*rows):
    return pd.DataFrame(
        [
            {
                "profile_id": p,
                "timestamp": f"2026-12-{d:02d}T10:00:00+00:00",
                "signal": s,
                "sku": sku,
                "quantity": 1,
            }
            for p, d, s, sku in rows
        ]
    )


def action(kind, **params):
    return PlannedAction(kind, "A", "title", "why", 3, 300, {"as_of": "2026-12-18", **params})


def decision(status, **kw):
    base = dict(
        sku="A",
        status=status,
        as_of=AS_OF,
        runway_days=6.0,
        stockout_date=pd.Timestamp("2026-12-24"),
        earliest_restock=pd.Timestamp("2027-01-17"),
        gap_days=24,
        units_short=40.0,
        reorder_units=60,
        excess_units=0.0,
        safety_units=5.0,
        surge_ratio=1.0,
        lost_units_30d=0.0,
        revenue_at_risk=0.0,
        excess_capital=0.0,
    )
    return InventoryDecision(**{**base, **kw})


def test_substitute_brief_counts_the_list_a_run_would_build():
    aud = Audiences(
        events(("p1", 10, "views", "A"), ("p2", 11, "views", "A"), ("p2", 12, "orders", "A")),
        AS_OF,
    )
    brief = brief_for(
        action(ActionKind.REDIRECT_TO_SUBSTITUTES, substitutes=["B", "C"]), PRODUCTS, aud, "why"
    )
    assert brief.audience_size == 1  # p2 bought it
    assert brief.headline == (
        "Email 1 shopper who looked at the Margaux Blazer but didn't buy, and show them "
        "Celeste Blazer and Juliette Jacket instead"
    )
    assert brief.creates == ["Catalog item", "List", "Flow (draft)"]
    assert brief.email_subject and "Margaux Blazer" in brief.email_subject


def test_empty_audience_says_no_list_is_made():
    aud = Audiences(events(("p1", 10, "orders", "A")), AS_OF)
    brief = brief_for(action(ActionKind.BOOST_VIEWERS), PRODUCTS, aud, "why")
    assert brief.audience_size == 0 and brief.creates == ["Catalog item"]
    assert brief.email_subject is None
    assert "no list or email" in brief.steps[-1]


def test_purchase_order_brief_changes_nothing_in_klaviyo():
    aud = Audiences(events(("p1", 10, "views", "A")), AS_OF)
    brief = brief_for(
        action(ActionKind.DRAFT_PURCHASE_ORDER, quantity=60, expedite=True), PRODUCTS, aud, "why"
    )
    assert brief.headline == "Reorder 60 Margaux Blazer, and ask the supplier to rush it"
    assert brief.creates == [] and brief.audience_size is None


def test_why_explains_the_stock_situation_in_numbers():
    short = why_for(decision(Status.SHORT), on_hand=12, lead_time_days=30)
    assert short.startswith("12 left at about 2.0 a day, so it runs out around Dec 24.")
    assert "earliest restock is Jan 17" in short and "24 days with nothing to sell" in short
    assert why_for(decision(Status.SOLD_OUT), 0, 30).startswith("Sold out.")
    over = why_for(
        decision(
            Status.OVERSTOCK,
            runway_days=float("inf"),
            stockout_date=None,
            excess_units=80.0,
            excess_capital=4000.0,
        ),
        120,
        30,
    )
    assert over == "120 in stock, about 80 more than demand needs, tying up $4,000."
