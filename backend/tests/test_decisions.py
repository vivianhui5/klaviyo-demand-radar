import math
from collections import defaultdict

import numpy as np
import pandas as pd
import pytest

from demand_radar.data.panel import Signal
from demand_radar.data.simulate import simulate_store
from demand_radar.decisions import (
    ActionKind,
    Status,
    StockPosition,
    analyze_store,
    decide,
    plan_actions,
    runway,
)
from demand_radar.decisions.actions import (
    Spare,
    allocate_substitutes,
    find_substitutes,
    spare_capacity,
)
from demand_radar.decisions.inventory import positions_from
from demand_radar.forecast.model import Forecast

AS_OF = pd.Timestamp("2026-12-01")


def flat_forecast(rate: float, days: int = 120, baseline: float | None = None) -> Forecast:
    dates = pd.date_range(AS_OF + pd.Timedelta(days=1), periods=days, freq="D")
    return Forecast(
        sku="SKU-1",
        as_of=AS_OF,
        dates=dates,
        radar=np.full(days, rate),
        baseline=np.full(days, rate if baseline is None else baseline),
    )


def history(rate: float = 10.0, days: int = 90, **signals: float) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    frame = pd.DataFrame(
        {
            "date": pd.date_range(end=AS_OF, periods=days, freq="D"),
            Signal.ORDER: rng.poisson(rate, days),
            "in_stock": True,
        }
    )
    for s in Signal:
        frame[s] = signals.get(str(s), 0.0) if s is not Signal.ORDER else frame[s]
    return frame


def test_runway_interpolates_within_the_day_stock_runs_out():
    assert runway(25, np.full(10, 10.0)) == pytest.approx(2.5)
    assert runway(0, np.full(10, 10.0)) == 0.0


def test_runway_extends_past_the_forecast_at_the_last_rate():
    assert runway(150, np.full(10, 10.0)) == pytest.approx(15.0)
    assert math.isinf(runway(50, np.array([10.0, 0.0])))


def test_short_when_stock_runs_out_before_a_restock_could_land():
    d = decide(flat_forecast(10), StockPosition("SKU-1", on_hand=100, lead_time_days=30), history())
    assert d.status is Status.SHORT
    assert d.runway_days == pytest.approx(10)
    assert d.stockout_date == AS_OF + pd.Timedelta(days=10)
    assert d.gap_days == 20
    assert d.units_short == pytest.approx(200)


def test_reorder_when_restock_lands_in_time_but_cover_runs_low():
    pos = StockPosition("SKU-1", on_hand=350, lead_time_days=30)
    d = decide(flat_forecast(10), pos, history(), review_days=14)
    assert d.status is Status.REORDER
    assert d.gap_days == 0
    # Covers 44 days of demand plus safety, minus what's on hand.
    assert d.reorder_units == pytest.approx(440 + d.safety_units - 350, abs=1)


def test_reorder_rounds_up_to_case_pack_and_counts_open_orders():
    pos = StockPosition("SKU-1", on_hand=100, on_order=200, lead_time_days=30, case_pack=24)
    d = decide(flat_forecast(10), pos, history())
    assert d.reorder_units % 24 == 0
    assert d.reorder_units >= 440 + d.safety_units - 300


def test_overstock_measures_excess_against_double_cover():
    pos = StockPosition("SKU-1", on_hand=2000, lead_time_days=30, unit_cost=12.0)
    d = decide(flat_forecast(10), pos, history())
    assert d.status is Status.OVERSTOCK
    assert d.reorder_units == 0
    assert d.excess_units == pytest.approx(2000 - 2 * (440 + d.safety_units))
    assert d.excess_capital == pytest.approx(d.excess_units * 12.0)


def test_sold_out_counts_the_whole_lead_time_as_short():
    pos = StockPosition("SKU-1", on_hand=0, lead_time_days=30, price=50.0)
    d = decide(flat_forecast(10), pos, history())
    assert d.status is Status.SOLD_OUT
    assert d.units_short == pytest.approx(300)
    assert d.revenue_at_risk == pytest.approx(15_000)


def test_surge_ratio_compares_radar_to_the_sales_trend():
    d = decide(flat_forecast(15, baseline=10), StockPosition("SKU-1", on_hand=5000), history())
    assert d.surge_ratio == pytest.approx(1.5)


def test_positions_skip_products_with_unknown_stock():
    panel = pd.DataFrame({"sku": ["A", "B"], "date": [AS_OF, AS_OF], "on_hand": [5.0, np.nan]})
    catalog = pd.DataFrame({"sku": ["A", "B"], "lead_time_days": [21, 30]})
    positions = positions_from(panel, catalog)
    assert list(positions) == ["A"]
    assert positions["A"].lead_time_days == 21


def test_short_surge_plans_calm_actions_and_an_expedited_order():
    pos = StockPosition("SKU-1", on_hand=100, lead_time_days=30, price=80.0)
    d = decide(flat_forecast(15, baseline=10), pos, history())
    subs = [Spare("SKU-2", "Blends", 85.0, 300.0)]
    kinds = {a.kind: a for a in plan_actions(d, pos, history(), subs)}
    assert set(kinds) == {
        ActionKind.PAUSE_PROMOTIONS,
        ActionKind.REDIRECT_TO_SUBSTITUTES,
        ActionKind.VIP_EARLY_ACCESS,
        ActionKind.DRAFT_PURCHASE_ORDER,
    }
    assert kinds[ActionKind.REDIRECT_TO_SUBSTITUTES].params["substitutes"] == ["SKU-2"]
    assert kinds[ActionKind.DRAFT_PURCHASE_ORDER].params["expedite"] is True
    assert kinds[ActionKind.VIP_EARLY_ACCESS].params["reserve_units"] == 100


def test_preorders_are_capped_by_incoming_stock():
    pos = StockPosition("SKU-1", on_hand=0, on_order=0, lead_time_days=30)
    frame = history(**{Signal.BACK_IN_STOCK: 20.0})  # 600 signups over 30 days
    d = decide(flat_forecast(1), pos, frame)
    preorder = next(
        a for a in plan_actions(d, pos, frame, []) if a.kind is ActionKind.OPEN_PREORDERS
    )
    assert preorder.params["waitlist"] == 600
    assert preorder.params["cap_units"] == min(int(600 * 0.3), d.reorder_units)


def test_overstock_boosts_only_recent_non_buyers():
    pos = StockPosition("SKU-1", on_hand=5000, lead_time_days=30, price=40.0)
    frame = history(rate=10, **{Signal.VIEW: 100.0})
    d = decide(flat_forecast(10), pos, frame)
    (boost,) = plan_actions(d, pos, frame, [])
    assert boost.kind is ActionKind.BOOST_VIEWERS
    buyers = frame[Signal.ORDER].tail(30).sum()
    assert boost.params["audience_size"] == int(3000 - buyers)
    assert boost.expected_units <= d.excess_units


def test_substitutes_share_category_and_price_band():
    catalog = pd.DataFrame(
        {
            "sku": ["A", "B", "C", "D"],
            "category": ["Blends", "Blends", "Blends", "Drinkware"],
            "price": [100.0, 110.0, 200.0, 100.0],
        }
    )
    spare = {
        "B": Spare("B", "Blends", 110.0, 50.0),
        "C": Spare("C", "Blends", 200.0, 500.0),  # outside the price band
        "D": Spare("D", "Drinkware", 100.0, 500.0),  # wrong category
    }
    assert [s.sku for s in find_substitutes("A", catalog, spare)] == ["B"]


@pytest.fixture(scope="module")
def analysis():
    store = simulate_store(n_skus=24, days=240, seed=7)
    return store, analyze_store(store.panel, store.catalog)


def test_store_analysis_covers_both_calm_and_boost(analysis):
    _, a = analysis
    statuses = {d.status for d in a.decisions.values()}
    assert {Status.SHORT, Status.OVERSTOCK, Status.HEALTHY} <= statuses
    for sku, d in a.decisions.items():
        kinds = {x.kind for x in a.actions[sku]}
        if d.status in (Status.SHORT, Status.SOLD_OUT):
            assert ActionKind.PAUSE_PROMOTIONS in kinds
        if d.status is Status.OVERSTOCK:
            assert kinds == {ActionKind.BOOST_VIEWERS}
        if d.status is Status.HEALTHY:
            assert not kinds
    s = a.summary
    assert s.products == 24
    assert s.revenue_at_risk > 0 and s.excess_capital > 0


def test_substitute_stock_is_never_promised_twice():
    catalog = pd.DataFrame(
        {"sku": ["A", "B", "S"], "category": ["Blends"] * 3, "price": [100.0] * 3}
    )
    spare = {"S": Spare("S", "Blends", 100.0, 50.0)}
    got = allocate_substitutes(["A", "B"], {"A": 40.0, "B": 40.0}, catalog, spare)
    assert got["A"][0].units == 40
    assert got["B"][0].units == 10
    assert spare["S"].units == 50  # caller's pool isn't mutated


def test_store_allocations_fit_within_spare_stock(analysis):
    store, a = analysis
    positions = positions_from(store.panel, store.catalog)
    cover = {
        sku: float(a.forecasts[sku].radar[: positions[sku].lead_time_days + 14].sum())
        for sku in a.decisions
    }
    spare = spare_capacity(a.decisions, positions, store.catalog, cover)
    promised: dict[str, float] = defaultdict(float)
    for acts in a.actions.values():
        for act in acts:
            if act.kind is ActionKind.REDIRECT_TO_SUBSTITUTES:
                for sub, units in act.params["allocated_units"].items():
                    promised[sub] += units
    assert promised, "expected at least one redirect in the demo store"
    for sub, units in promised.items():
        assert units <= spare[sub].units + 0.5  # allocations are rounded to 0.1


def test_open_orders_that_cover_demand_mean_no_purchase_order():
    pos = StockPosition("SKU-1", on_hand=0, on_order=5000, lead_time_days=30)
    d = decide(flat_forecast(10), pos, history())
    assert d.reorder_units == 0
    kinds = {a.kind for a in plan_actions(d, pos, history(), [])}
    assert ActionKind.DRAFT_PURCHASE_ORDER not in kinds
