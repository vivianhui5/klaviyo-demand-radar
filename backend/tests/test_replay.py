import numpy as np
import pytest

from demand_radar.data.simulate import naive_reorder, simulate_store
from demand_radar.evaluate.replay import _poisson_inv, compare, replay


@pytest.fixture(scope="module")
def store():
    return simulate_store(n_skus=10, days=200, seed=11)


@pytest.fixture(scope="module")
def results(store):
    return compare(store)


def test_every_policy_faces_the_same_demand(store):
    wanted = {p: replay(store, policy=p).per_sku["wanted"].sum() for p in ("naive", "radar")}
    assert wanted["naive"] == wanted["radar"]


def test_radar_loses_less_than_the_naive_rule(results):
    assert results.loc["radar", "lost_revenue"] < results.loc["naive", "lost_revenue"]
    assert results.loc["radar", "stockout_days"] < results.loc["naive", "stockout_days"]


def test_intent_signals_beat_sales_only_with_the_same_decision_logic(results):
    assert results.loc["radar", "lost_revenue"] < results.loc["baseline", "lost_revenue"]


def test_unknown_policy_is_rejected(store):
    with pytest.raises(ValueError, match="unknown policy"):
        replay(store, policy="magic")


def test_naive_rule_orders_only_below_the_reorder_point():
    sales = np.full(28, 10.0)
    assert naive_reorder(sales, position=500, lead_time=30, fallback=0) == 0
    assert naive_reorder(sales, position=200, lead_time=30, fallback=0) == 600


def test_poisson_inversion_is_monotonic_with_the_right_mean():
    u = np.random.default_rng(0).random(20_000)
    draws = np.array([_poisson_inv(4.0, x) for x in u])
    assert abs(draws.mean() - 4.0) < 0.1
    assert _poisson_inv(4.0, 0.2) <= _poisson_inv(4.0, 0.8)
