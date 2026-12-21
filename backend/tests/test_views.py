"""Responses built straight from a store, without HTTP."""

from dataclasses import replace

import pandas as pd
import pytest

from demand_radar.api import views
from demand_radar.api.schemas import ConnectionOut, ImpactOut
from demand_radar.api.store import StoreService, load_demo
from demand_radar.decisions import KLAVIYO_MODES, ActionKind
from demand_radar.execution import AuditLog
from demand_radar.oauth.connection import ConnectionStatus


@pytest.fixture(scope="module")
def svc():
    return StoreService(load_demo(seed=7, n_skus=12, days=200), AuditLog())


def test_overview_rows_match_the_single_product_row(svc):
    body = views.overview(svc)
    assert {r.sku for r in body.products} == set(svc.analysis.decisions)
    stakes = [r.revenue_at_risk + r.excess_capital for r in body.products]
    assert stakes == sorted(stakes, reverse=True)
    for row in body.products:
        assert views.product_row(svc, row.sku) == row
        assert row.on_hand == svc.on_hand[row.sku]


def test_product_detail_shows_recent_history_and_only_klaviyo_actions(svc):
    sku = next(iter(svc.analysis.decisions))
    detail = views.product_detail(svc, sku)
    assert detail.product == views.product_row(svc, sku)
    assert len(detail.history.dates) == views.HISTORY_DAYS
    assert detail.history.dates == sorted(detail.history.dates)
    assert all(a.mode in KLAVIYO_MODES for a in detail.actions)


def test_ranked_actions_filter_by_mode_and_sort_by_revenue(svc):
    every = views.ranked_actions(svc)
    revenue = [a.expected_revenue for a in every]
    assert revenue == sorted(revenue, reverse=True)
    calm = views.ranked_actions(svc, "calm")
    assert calm and calm == [a for a in every if a.mode == "calm"]


def test_purchase_orders_group_draft_orders_by_supplier(svc):
    orders = views.purchase_orders(svc)
    drafted = {
        x.sku
        for acts in svc.analysis.actions.values()
        for x in acts
        if x.kind is ActionKind.DRAFT_PURCHASE_ORDER and int(x.params.get("quantity") or 0) > 0
    }
    assert {line.sku for po in orders for line in po.lines} == drafted
    assert [po.supplier for po in orders] == sorted(po.supplier for po in orders)
    for po in orders:
        assert po.total == round(sum(line.total for line in po.lines), 2)
        for line in po.lines:
            assert svc.catalog_by_sku[line.sku]["supplier"] == po.supplier
            assert line.total == round(line.quantity * line.unit_cost, 2)


def test_a_successful_dry_run_reads_as_dry_run():
    svc = StoreService(load_demo(seed=7, n_skus=4, days=150), AuditLog())
    planned = next(x for x in svc.actions_by_key().values() if x.mode in KLAVIYO_MODES)
    svc.run([planned.key], dry_run=True)
    assert views.last_statuses(svc)[planned.key] == "dry_run"
    (out,) = views.actions_out(svc, [planned])
    assert out.last_status == "dry_run" and out.brief is not None


def test_backtest_too_short_raises_not_enough_history(svc):
    panel = svc.data.panel
    short = replace(
        svc.data, panel=panel[panel["date"] >= panel["date"].max() - pd.Timedelta(days=9)]
    )
    small = StoreService(short, AuditLog())
    with pytest.raises(views.NotEnoughHistory, match="has 10"):
        views.backtest(small, small.evaluate(["views"]))


def test_backtest_and_impact_summaries(svc):
    out = views.backtest(svc, svc.backtest)
    assert out.scored_against == "true demand"
    assert {s.group for s in out.by_category} == set(svc.data.catalog["category"])
    impact = ImpactOut.of(svc.impact)
    assert [p.policy for p in impact.policies] == list(svc.impact.index)
    naive, radar = svc.impact.loc["naive"], svc.impact.loc["radar"]
    assert impact.stockout_days_avoided == int(naive["stockout_days"] - radar["stockout_days"])


def test_forecasting_marks_the_active_signals(svc):
    out = views.forecasting(svc)
    assert out.active == list(svc.active_signals)
    assert {s.key for s in out.signals if s.active} == set(svc.active_signals)


def test_connection_without_oauth_is_never_connected():
    out = ConnectionOut.of(None, oauth_configured=False, workspace="demo", chosen=False)
    assert out.connected is False and out.account_id is None
    status = ConnectionStatus(True, "acct", "Shop", ("lists:write",), "2026-01-01")
    out = ConnectionOut.of(status, oauth_configured=True, workspace="account", chosen=True)
    assert (out.account_id, out.scopes, out.workspace) == ("acct", ("lists:write",), "account")
