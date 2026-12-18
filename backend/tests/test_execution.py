import sqlite3

import pandas as pd
import pytest

from demand_radar.data.panel import Signal
from demand_radar.decisions import ActionKind, PlannedAction
from demand_radar.execution import Audiences, AuditLog, DryRunWriter, Executor

AS_OF = pd.Timestamp("2026-12-01")


def event(sku, profile, days_ago, signal, qty=1):
    return {
        "sku": sku,
        "profile_id": profile,
        "timestamp": AS_OF - pd.Timedelta(days=days_ago),
        "signal": str(signal),
        "quantity": qty,
    }


@pytest.fixture
def audiences():
    rows = [
        event("A", "p1", 3, Signal.VIEW),
        event("A", "p2", 3, Signal.VIEW),
        event("A", "p2", 1, Signal.ORDER),  # bought, so not a boost target
        event("A", "p3", 45, Signal.VIEW),  # outside the 30-day window
        event("B", "p4", 2, Signal.VIEW),  # different product
        event("A", "p5", 10, Signal.BACK_IN_STOCK),
        event("B", "p6", 5, Signal.ORDER, qty=3),
        event("A", "p7", 5, Signal.ORDER, qty=3),
        event("A", "p8", -2, Signal.VIEW),  # after as_of: not visible yet
    ]
    return Audiences(pd.DataFrame(rows), AS_OF)


def action(kind, sku="A", **params):
    return PlannedAction(
        kind=kind, sku=sku, title="t", rationale="r", params={"as_of": "2026-12-01", **params}
    )


def test_viewers_without_purchase_respects_window_product_and_buyers(audiences):
    assert audiences.viewers_without_purchase("A") == ["p1"]


def test_waitlist_and_top_customers(audiences):
    assert audiences.waitlist("A") == ["p5"]
    assert audiences.top_customers(limit=2) == ["p6", "p7"]


def test_audit_blocks_only_live_successes():
    log = AuditLog()
    log.record(action_key="k", kind="x", sku="A", status="succeeded", dry_run=True, steps=[])
    assert not log.succeeded("k")
    log.record(action_key="k", kind="x", sku="A", status="failed", dry_run=False, steps=[])
    assert not log.succeeded("k")
    log.record(action_key="k", kind="x", sku="A", status="succeeded", dry_run=False, steps=[])
    assert log.succeeded("k")
    with pytest.raises(sqlite3.IntegrityError):
        log.record(action_key="k", kind="x", sku="A", status="succeeded", dry_run=False, steps=[])
    assert [r.status for r in log.history("A")] == ["succeeded", "failed", "succeeded"]


def test_dry_run_records_writes_without_blocking_a_real_run(audiences):
    writer, log = DryRunWriter(), AuditLog()
    ex = Executor(writer, log, audiences, dry_run=True)
    result = ex.execute(action(ActionKind.REDIRECT_TO_SUBSTITUTES, substitutes=["B"]))
    assert result.status == "succeeded" and result.dry_run
    assert [c[0] for c in writer.calls] == [
        "merge_catalog_metadata",
        "ensure_list",
        "add_profiles_to_list",
    ]
    assert writer.calls[0][1][1]["radar_substitutes"] == "B"
    assert writer.calls[1][1][0] == "k:inventory | A | Substitutes | 2026-12-01"
    assert not log.succeeded(result.action_key)


def test_live_run_is_idempotent(audiences):
    writer, log = DryRunWriter(), AuditLog()
    ex = Executor(writer, log, audiences)
    a = action(ActionKind.BOOST_VIEWERS)
    assert ex.execute(a).status == "succeeded"
    calls = len(writer.calls)
    assert ex.execute(a).status == "skipped"
    assert len(writer.calls) == calls


def test_empty_audience_skips_the_list(audiences):
    writer = DryRunWriter()
    result = Executor(writer, AuditLog(), audiences).execute(
        action(ActionKind.OPEN_PREORDERS, sku="B", cap_units=10)
    )
    assert [c[0] for c in writer.calls] == ["merge_catalog_metadata"]
    assert result.steps[-1]["note"] == "empty audience"


def test_vip_audience_scales_with_reserved_units(audiences):
    writer = DryRunWriter()
    Executor(writer, AuditLog(), audiences).execute(
        action(ActionKind.VIP_EARLY_ACCESS, reserve_units=1)
    )
    assert writer.calls[-1] == (
        "add_profiles_to_list",
        ("dry-run:k:inventory | A | VIP early access | 2026-12-01", 3),  # 3 per reserved unit
    )


def test_failure_is_recorded_and_can_be_retried(audiences):
    class Flaky(DryRunWriter):
        fail = True

        def merge_catalog_metadata(self, external_id, updates):
            if self.fail:
                raise RuntimeError("catalog item not found")
            return super().merge_catalog_metadata(external_id, updates)

    writer, log = Flaky(), AuditLog()
    ex = Executor(writer, log, audiences)
    a = action(ActionKind.PAUSE_PROMOTIONS)
    failed = ex.execute(a)
    assert failed.status == "failed" and "not found" in failed.error
    writer.fail = False
    assert ex.execute(a).status == "succeeded"


def test_purchase_orders_never_touch_klaviyo(audiences):
    writer = DryRunWriter()
    result = Executor(writer, AuditLog(), audiences).execute(
        action(ActionKind.DRAFT_PURCHASE_ORDER, quantity=120, expedite=True)
    )
    assert writer.calls == []
    assert result.steps == [
        {"step": "purchase_order", "sku": "A", "quantity": 120, "expedite": True}
    ]


def test_dry_run_rejects_metadata_klaviyo_would_refuse():
    with pytest.raises(ValueError, match="radar_list"):
        DryRunWriter().merge_catalog_metadata("A", {"radar_list": ["B"], "radar_ok": True})


def test_substitutes_are_written_comma_separated(audiences):
    writer = DryRunWriter()
    ex = Executor(writer, AuditLog(), audiences, dry_run=True)
    ex.execute(action(ActionKind.REDIRECT_TO_SUBSTITUTES, substitutes=["B", "C"]))
    assert writer.calls[0][1][1]["radar_substitutes"] == "B,C"
