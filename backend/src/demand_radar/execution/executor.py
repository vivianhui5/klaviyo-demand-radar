"""Carry out planned actions in Klaviyo.

Each action becomes two kinds of write, both on documented, stable endpoints:

* the product's catalog ``custom_metadata`` gets ``radar_*`` fields (promote or
  not, substitutes, pre-order cap), which email templates read through
  Klaviyo's catalog lookup. Klaviyo only accepts strings, numbers and
  booleans there, so lists are written comma-separated;
* the action's audience goes into a Klaviyo list, and a flow triggered by
  joining that list sends the message.

So the merchant designs the messages in Klaviyo and k:inventory decides who gets
which one and when. Purchase orders go to suppliers, not customers, and are
only recorded.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from demand_radar.decisions.actions import ActionKind, PlannedAction
from demand_radar.execution.audiences import Audiences
from demand_radar.execution.audit import AuditLog

VIP_AUDIENCE_PER_UNIT = 3  # invite about three VIPs per reserved unit; not all will buy
METADATA_TYPES = (str, int, float, bool)


def check_metadata(updates: dict[str, Any]) -> None:
    """Reject values Klaviyo's catalog ``custom_metadata`` would refuse."""
    bad = sorted(k for k, v in updates.items() if not isinstance(v, METADATA_TYPES))
    if bad:
        raise ValueError(f"custom_metadata values must be primitives: {', '.join(bad)}")


class KlaviyoWriter(Protocol):
    def merge_catalog_metadata(self, external_id: str, updates: dict[str, Any]) -> Any: ...
    def ensure_list(self, name: str) -> str: ...
    def add_profiles_to_list(self, list_id: str, profile_ids: list[str]) -> int: ...


class DryRunWriter:
    """Records the writes that would happen, without touching Klaviyo."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    def merge_catalog_metadata(self, external_id: str, updates: dict[str, Any]) -> dict:
        check_metadata(updates)  # fail a dry run the way Klaviyo would fail a live one
        self.calls.append(("merge_catalog_metadata", (external_id, updates)))
        return updates

    def ensure_list(self, name: str) -> str:
        self.calls.append(("ensure_list", (name,)))
        return f"dry-run:{name}"

    def add_profiles_to_list(self, list_id: str, profile_ids: list[str]) -> int:
        self.calls.append(("add_profiles_to_list", (list_id, len(profile_ids))))
        return len(profile_ids)


@dataclass
class RunResult:
    action_key: str
    status: str  # succeeded, failed or skipped
    dry_run: bool
    steps: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None


def list_name(action: PlannedAction, label: str) -> str:
    return f"k:inventory | {action.sku} | {label} | {action.params.get('as_of', '')}"


class Executor:
    def __init__(
        self,
        writer: KlaviyoWriter,
        audit: AuditLog,
        audiences: Audiences,
        *,
        dry_run: bool = False,
    ) -> None:
        self._writer = writer
        self._audit = audit
        self._aud = audiences
        self.dry_run = dry_run
        self._handlers: dict[ActionKind, Callable[[PlannedAction, list], None]] = {
            ActionKind.PAUSE_PROMOTIONS: self._pause_promotions,
            ActionKind.REDIRECT_TO_SUBSTITUTES: self._redirect,
            ActionKind.VIP_EARLY_ACCESS: self._vip,
            ActionKind.OPEN_PREORDERS: self._preorders,
            ActionKind.BOOST_VIEWERS: self._boost,
            ActionKind.DRAFT_PURCHASE_ORDER: self._purchase_order,
        }

    def execute(self, action: PlannedAction) -> RunResult:
        if not self.dry_run and self._audit.succeeded(action.key):
            result = RunResult(action.key, "skipped", False, error="already done")
        else:
            steps: list[dict[str, Any]] = []
            try:
                self._handlers[action.kind](action, steps)
                result = RunResult(action.key, "succeeded", self.dry_run, steps)
            except Exception as err:  # recorded, then the caller decides what to do
                result = RunResult(action.key, "failed", self.dry_run, steps, error=str(err))
        self._audit.record(
            action_key=action.key,
            kind=action.kind,
            sku=action.sku,
            status=result.status,
            dry_run=result.dry_run,
            steps=result.steps,
            error=result.error,
        )
        return result

    def execute_all(self, actions: list[PlannedAction]) -> list[RunResult]:
        return [self.execute(a) for a in actions]

    # ---------- steps ----------

    def _metadata(self, action: PlannedAction, steps: list, **fields: Any) -> None:
        updates = {"radar_updated": action.params.get("as_of"), **fields}
        self._writer.merge_catalog_metadata(action.sku, updates)
        steps.append({"step": "catalog_metadata", "sku": action.sku, "fields": updates})

    def _audience(self, action: PlannedAction, steps: list, label: str, ids: list[str]) -> None:
        if not ids:
            steps.append({"step": "list", "label": label, "profiles": 0, "note": "empty audience"})
            return
        name = list_name(action, label)
        list_id = self._writer.ensure_list(name)
        added = self._writer.add_profiles_to_list(list_id, ids)
        steps.append({"step": "list", "label": label, "list_id": list_id, "profiles": added})

    def _pause_promotions(self, action: PlannedAction, steps: list) -> None:
        self._metadata(action, steps, radar_status="short", radar_promote=False)

    def _redirect(self, action: PlannedAction, steps: list) -> None:
        subs = ",".join(action.params.get("substitutes", []))
        self._metadata(action, steps, radar_substitutes=subs)
        self._audience(action, steps, "Substitutes", self._aud.viewers_without_purchase(action.sku))

    def _vip(self, action: PlannedAction, steps: list) -> None:
        reserve = int(action.params.get("reserve_units", 0))
        self._metadata(action, steps, radar_early_access=True, radar_reserved_units=reserve)
        vips = self._aud.top_customers(limit=reserve * VIP_AUDIENCE_PER_UNIT)
        self._audience(action, steps, "VIP early access", vips)

    def _preorders(self, action: PlannedAction, steps: list) -> None:
        cap = int(action.params.get("cap_units", 0))
        self._metadata(action, steps, radar_status="sold_out", radar_preorder_cap=cap)
        self._audience(action, steps, "Pre-order", self._aud.waitlist(action.sku))

    def _boost(self, action: PlannedAction, steps: list) -> None:
        self._metadata(action, steps, radar_status="overstock", radar_promote=True)
        self._audience(action, steps, "Boost", self._aud.viewers_without_purchase(action.sku))

    def _purchase_order(self, action: PlannedAction, steps: list) -> None:
        steps.append(
            {
                "step": "purchase_order",
                "sku": action.sku,
                "quantity": action.params.get("quantity"),
                "expedite": action.params.get("expedite", False),
            }
        )
