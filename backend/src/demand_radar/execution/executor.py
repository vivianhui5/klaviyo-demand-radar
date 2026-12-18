"""Carry out planned actions in Klaviyo.

Each action becomes two kinds of write, both on documented, stable endpoints:

* the product's catalog ``custom_metadata`` gets ``radar_*`` fields (promote or
  not, substitutes, pre-order cap), which email templates read through
  Klaviyo's catalog lookup. Klaviyo only accepts strings, numbers and
  booleans there, so lists are written comma-separated;
* the action's audience goes into a Klaviyo list, with a draft flow triggered
  by joining that list and one email written for the product (see ``flows``).

So k:inventory decides who gets which message and when, and the merchant
reviews each email in Klaviyo and turns its flow on. Purchase orders go to
suppliers, not customers, and are only recorded.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from demand_radar.decisions.actions import ActionKind, PlannedAction
from demand_radar.execution.audiences import Audiences
from demand_radar.execution.audit import AuditLog
from demand_radar.execution.flows import FlowEmail, Product, email_for, flow_definition, render_html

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
    def find_flow(self, name: str) -> str | None: ...
    def create_template(self, name: str, html: str) -> str: ...
    def create_flow(self, name: str, definition: dict[str, Any]) -> str: ...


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

    def find_flow(self, name: str) -> str | None:
        return None

    def create_template(self, name: str, html: str) -> str:
        self.calls.append(("create_template", (name,)))
        return f"dry-run:{name}"

    def create_flow(self, name: str, definition: dict[str, Any]) -> str:
        self.calls.append(("create_flow", (name, definition)))
        return f"dry-run:{name}"


@dataclass
class RunResult:
    action_key: str
    status: str  # succeeded, failed or skipped
    dry_run: bool
    steps: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None


def list_name(action: PlannedAction, label: str, product_name: str | None = None) -> str:
    """Readable in Klaviyo's list and flow pages; the SKU keeps names unique."""
    item = (
        f"{product_name} ({action.sku})" if product_name not in (None, action.sku) else action.sku
    )
    return f"k:inventory | {label} | {item} | {action.params.get('as_of', '')}"


class Executor:
    def __init__(
        self,
        writer: KlaviyoWriter,
        audit: AuditLog,
        audiences: Audiences,
        *,
        products: dict[str, Product] | None = None,
        dry_run: bool = False,
    ) -> None:
        self._writer = writer
        self._audit = audit
        self._aud = audiences
        self._products = products or {}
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
        step = {
            "step": "catalog_metadata",
            "sku": action.sku,
            "product": self._product(action.sku).name,
            "fields": updates,
        }
        if subs := action.params.get("substitutes"):
            step["names"] = {sku: self._product(sku).name for sku in subs}
        steps.append(step)

    def _audience(
        self, action: PlannedAction, steps: list, label: str, audience: str, ids: list[str]
    ) -> None:
        """``audience`` says who is on the list, in words, for the run log."""
        product = self._product(action.sku)
        step: dict[str, Any] = {"step": "list", "label": label, "audience": audience}
        if not ids:
            steps.append({**step, "profiles": 0, "note": "empty audience"})
            return
        name = list_name(action, label, product.name)
        list_id = self._writer.ensure_list(name)
        list_step = {**step, "list_id": list_id}
        steps.append(list_step)
        email = email_for(action, product, self._substitutes(action))
        if email is not None:  # flow before profiles join, so it exists for them
            self._flow(name, list_id, email, product, steps)
        list_step["profiles"] = self._writer.add_profiles_to_list(list_id, ids)

    def _flow(
        self, name: str, list_id: str, email: FlowEmail, product: Product, steps: list
    ) -> None:
        """A draft flow on the list. Re-runs find the flow by name and don't duplicate it."""
        flow_id = self._writer.find_flow(name)
        if flow_id is None:
            template_id = self._writer.create_template(name, render_html(email))
            flow_id = self._writer.create_flow(
                name, flow_definition(list_id, template_id, email, name)
            )
        steps.append(
            {
                "step": "flow",
                "product": product.name,
                "flow_id": flow_id,
                "subject": email.subject,
            }
        )

    def _product(self, sku: str) -> Product:
        return self._products.get(sku) or Product(sku=sku, name=sku)

    def _substitutes(self, action: PlannedAction) -> list[Product]:
        return [self._product(s) for s in action.params.get("substitutes", [])]

    def _pause_promotions(self, action: PlannedAction, steps: list) -> None:
        self._metadata(action, steps, radar_status="short", radar_promote=False)

    def _redirect(self, action: PlannedAction, steps: list) -> None:
        subs = ",".join(action.params.get("substitutes", []))
        self._metadata(action, steps, radar_substitutes=subs)
        name = self._product(action.sku).name
        self._audience(
            action,
            steps,
            "Substitutes",
            f"shoppers who viewed {name} but didn't buy",
            self._aud.viewers_without_purchase(action.sku),
        )

    def _vip(self, action: PlannedAction, steps: list) -> None:
        reserve = int(action.params.get("reserve_units", 0))
        self._metadata(action, steps, radar_early_access=True, radar_reserved_units=reserve)
        vips = self._aud.top_customers(limit=reserve * VIP_AUDIENCE_PER_UNIT)
        self._audience(action, steps, "VIP early access", "your top customers", vips)

    def _preorders(self, action: PlannedAction, steps: list) -> None:
        cap = int(action.params.get("cap_units", 0))
        self._metadata(action, steps, radar_status="sold_out", radar_preorder_cap=cap)
        name = self._product(action.sku).name
        self._audience(
            action,
            steps,
            "Pre-order",
            f"shoppers waiting for {name} to come back",
            self._aud.waitlist(action.sku),
        )

    def _boost(self, action: PlannedAction, steps: list) -> None:
        self._metadata(action, steps, radar_status="overstock", radar_promote=True)
        name = self._product(action.sku).name
        self._audience(
            action,
            steps,
            "Boost",
            f"shoppers who viewed {name} but didn't buy",
            self._aud.viewers_without_purchase(action.sku),
        )

    def _purchase_order(self, action: PlannedAction, steps: list) -> None:
        steps.append(
            {
                "step": "purchase_order",
                "sku": action.sku,
                "product": self._product(action.sku).name,
                "quantity": action.params.get("quantity"),
                "expedite": action.params.get("expedite", False),
            }
        )
