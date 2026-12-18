import numpy as np
import pandas as pd
import pytest

from demand_radar.data.panel import PANEL_COLUMNS
from demand_radar.data.simulate import SIGNAL_LEAD_DAYS, simulate_store
from demand_radar.forecast import forecast_panel, run_backtest
from demand_radar.forecast.baseline import weekly_profile
from demand_radar.forecast.model import pooled_leads, smooth, trailing_level


@pytest.fixture(scope="module")
def store():
    return simulate_store(n_skus=10, days=200, seed=5)


@pytest.fixture(scope="module")
def groups(store):
    return dict(zip(store.catalog.sku, store.catalog.category, strict=True))


def test_smoothing_never_uses_future_values():
    x = np.array([1.0, 2, 3, 100])
    assert smooth(x, 3)[:3].tolist() == [1.0, 1.5, 2.0]


def test_trailing_level_skips_stockouts_and_respects_gap():
    orders = np.array([10.0, 10, 0, 0, 10, 10])
    valid = np.array([True, True, False, False, True, True])
    level = trailing_level(orders, valid, window=10, gap=1)
    assert np.isnan(level[0])
    assert level[3] == 10.0  # the zeros were stockouts, not demand


def test_weekly_profile_averages_to_one():
    dates = pd.date_range("2027-01-04", periods=28)
    orders = np.tile([10, 10, 10, 10, 10, 20, 20], 4).astype(float)
    profile = weekly_profile(orders, np.ones(28, bool), dates)
    assert profile.mean() == pytest.approx(1.0)
    assert profile[5] > profile[0]


def test_recovers_simulated_lead_times(store):
    leads = pooled_leads(store.panel)["all"]
    assert abs(leads["views"]["lead"] - SIGNAL_LEAD_DAYS["views"]) <= 2
    assert abs(leads["email_clicks"]["lead"] - SIGNAL_LEAD_DAYS["email_clicks"]) <= 2
    assert leads["views"]["lead"] > leads["checkouts"]["lead"]
    assert "back_in_stock" not in leads  # deliberately not a lead signal


def test_beats_sales_only_baseline_on_simulated_store(store, groups):
    result = run_backtest(store.panel, true_demand=store.true_demand, groups=groups)
    overall = result.wmape().iloc[0]
    assert overall["radar"] < overall["baseline"]


def test_backtest_scores_only_in_stock_days_without_truth(store, groups):
    result = run_backtest(store.panel, groups=groups, step_days=30)
    assert not result.errors.empty
    assert (result.errors["actual"] > 0).all()


def test_no_signal_means_pure_baseline():
    dates = pd.date_range("2027-01-01", periods=120)
    rng = np.random.default_rng(0)
    panel = pd.DataFrame(
        {
            "sku": "A",
            "date": dates,
            "views": 0,
            "carts": 0,
            "checkouts": 0,
            "back_in_stock": 0,
            "email_clicks": 0,
            "orders": rng.poisson(5, 120),
            "on_hand": 100.0,
            "in_stock": True,
        }
    ).loc[:, list(PANEL_COLUMNS)]
    fc = forecast_panel(panel)["A"]
    assert fc.model.intent_weight == 0.0
    np.testing.assert_allclose(fc.radar, fc.baseline)


def test_forecast_shapes_and_explanations(store, groups):
    fc = forecast_panel(store.panel, horizon=30, groups=groups)
    one = next(iter(fc.values()))
    assert len(one.dates) == len(one.radar) == len(one.baseline) == 30
    assert (one.radar >= 0).all()
    assert one.dates[0] == store.panel["date"].max() + pd.Timedelta(days=1)
    assert set(one.contributions) == {f.signal for f in one.model.signals}


def test_estimates_lost_demand_during_recent_stockout(store, groups):
    panel = store.panel.copy()
    sku = panel["sku"].iloc[0]
    recent = (panel["sku"] == sku) & (panel["date"] > panel["date"].max() - pd.Timedelta(days=10))
    panel.loc[recent, ["orders", "on_hand"]] = 0
    panel.loc[recent, "in_stock"] = False
    panel.loc[recent, "back_in_stock"] = 12
    fc = forecast_panel(panel, groups=groups)[sku]
    assert fc.lost_units_30d >= 120


def test_score_signals_recommends_leading_events_and_explains_the_rest(store):
    from demand_radar.forecast.signals import score_signals

    panel = store.panel.copy()
    panel["metric_added_to_wishlist"] = panel["views"]  # leads orders like views do
    rng = np.random.default_rng(0)
    panel["metric_quiz_started"] = rng.poisson(2, len(panel))  # unrelated to orders
    keys = ["views", "back_in_stock", "metric_added_to_wishlist", "metric_quiz_started", "gone"]
    scores = {s.key: s for s in score_signals(panel, keys)}

    assert scores["views"].recommended and scores["views"].lead_days > 0
    assert scores["metric_added_to_wishlist"].recommended
    assert scores["views"].note == f"Moves {scores['views'].lead_days} days ahead of orders"
    assert not scores["back_in_stock"].recommended
    assert "sold out" in scores["back_in_stock"].note
    assert not scores["metric_quiz_started"].recommended
    assert scores["gone"].shoppers == 0 and scores["gone"].note == "No events in this window"
    assert scores["views"].products == panel["sku"].nunique()


def _score(key, corr):
    from demand_radar.forecast.signals import SignalScore

    return SignalScore(key, 100, 5, 4, corr, corr >= 0.3, "Moves 4 days ahead of orders")


def test_recommend_keeps_only_signals_that_cut_backtest_error():
    from demand_radar.forecast.signals import recommend

    scores = [_score("views", 0.6), _score("carts", 0.5), _score("clicks", 0.4), _score("bis", 0.1)]
    errors = {
        ("views",): 0.30,
        ("carts",): 0.31,
        ("clicks",): 0.33,
        ("carts", "views"): 0.27,  # helps
        ("clicks", "views"): 0.29,
        ("carts", "clicks", "views"): 0.269,  # below the margin
    }
    tried = []

    def error_of(keys):
        tried.append(keys)
        return errors[keys]

    out, chosen = recommend(scores, error_of)
    assert chosen == ("carts", "views")
    assert set(tried) == set(errors)  # the screened-out signal is never tried
    by_key = {s.key: s for s in out}
    assert by_key["views"].recommended and by_key["carts"].recommended
    assert not by_key["clicks"].recommended
    assert "adds no accuracy" in by_key["clicks"].note
    assert by_key["bis"].note == "Moves 4 days ahead of orders"  # untouched


def test_recommend_starts_from_the_most_accurate_signal_not_the_most_correlated():
    from demand_radar.forecast.signals import recommend

    # Views track orders more closely, but wishlist adds forecast better on
    # their own, and adding views back makes the forecast worse.
    scores = [_score("views", 0.54), _score("wishlist", 0.48)]
    errors = {("views",): 0.474, ("wishlist",): 0.451, ("views", "wishlist"): 0.457}
    _, chosen = recommend(scores, errors.__getitem__)
    assert chosen == ("wishlist",)


def test_recommend_falls_back_to_the_screen_without_enough_history():
    from demand_radar.forecast.signals import recommend

    scores = [_score("views", 0.6), _score("carts", 0.5)]
    out, chosen = recommend(scores, lambda keys: float("nan"))
    assert chosen == ("carts", "views") and out == scores
