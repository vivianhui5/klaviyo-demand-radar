"""Describe a planned action in plain words before it runs.

A brief answers what a merchant asks before pressing Run: who it reaches, why
now, what changes in Klaviyo, and which email goes out. Audience counts and
email subjects come from the same functions the executor uses, so the brief
matches what a run builds.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from demand_radar.decisions.actions import ActionKind, PlannedAction
from demand_radar.decisions.inventory import InventoryDecision, Status
from demand_radar.execution.audiences import Audiences
from demand_radar.execution.executor import audience_for
from demand_radar.execution.flows import Product, email_for

CATALOG, LIST, FLOW = "Catalog item", "List", "Flow (draft)"


@dataclass(frozen=True)
class ActionBrief:
    headline: str
    why: str
    steps: list[str]
    creates: list[str] = field(default_factory=list)
    audience_size: int | None = None
    email_subject: str | None = None


def _people(n: int, noun: str = "shopper") -> str:
    return f"{n:,} {noun}{'' if n == 1 else 's'}"


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _day(ts) -> str:
    return f"{ts:%b} {ts.day}"


def why_for(decision: InventoryDecision, on_hand: float, lead_time_days: int) -> str:
    """The stock situation behind every action on a product, in numbers."""
    left = f"{on_hand:,.0f}"
    restock = _day(decision.earliest_restock)
    if decision.status is Status.SOLD_OUT:
        return f"Sold out. A reorder placed today arrives around {restock}."
    if decision.status in (Status.SHORT, Status.REORDER) and math.isfinite(decision.runway_days):
        rate = on_hand / decision.runway_days if decision.runway_days > 0 else 0.0
        runs_out = _day(decision.stockout_date) if decision.stockout_date is not None else "soon"
        text = f"{left} left at about {rate:.1f} a day, so it runs out around {runs_out}."
        if decision.status is Status.SHORT:
            text += f" A reorder takes {lead_time_days} days, so the earliest restock is {restock}."
            if decision.gap_days > 0:
                text += f" That leaves about {decision.gap_days} days with nothing to sell."
        return text
    if decision.status is Status.OVERSTOCK:
        return (
            f"{left} in stock, about {decision.excess_units:,.0f} more than demand needs, "
            f"tying up ${decision.excess_capital:,.0f}."
        )
    return f"{left} in stock."


def brief_for(
    action: PlannedAction,
    products: dict[str, Product],
    audiences: Audiences,
    why: str,
) -> ActionBrief:
    product = products.get(action.sku) or Product(sku=action.sku, name=action.sku)
    name = product.name
    subs = [products.get(s) or Product(sku=s, name=s) for s in action.params.get("substitutes", [])]
    audience = audience_for(action, audiences, name)
    n = len(audience.ids) if audience else None
    email = email_for(action, product, subs)
    subject = email.subject if email else None
    kind = action.kind

    def reach(headline: str, catalog_step: str, list_desc: str, email_desc: str) -> ActionBrief:
        assert n is not None
        steps = [catalog_step]
        if n:
            steps += [f"Make a list of the {list_desc}", email_desc]
        else:
            steps.append("No one matches yet, so no list or email is made")
        return ActionBrief(
            headline=headline,
            why=why,
            steps=steps,
            creates=[CATALOG, LIST, FLOW] if n else [CATALOG],
            audience_size=n,
            email_subject=subject if n else None,
        )

    if kind is ActionKind.REDIRECT_TO_SUBSTITUTES:
        picks = _and([s.name for s in subs])
        return reach(
            f"Email {_people(n)} who looked at the {name} but didn't buy, and show them "
            f"{picks} instead",
            f"Recommend {picks} on the {name}'s catalog item",
            f"{_people(n)} who viewed it in the last 30 days but didn't buy",
            "Draft an email showing them the alternatives, sent when they join the list",
        )
    if kind is ActionKind.VIP_EARLY_ACCESS:
        reserve = int(action.params.get("reserve_units", 0))
        return reach(
            f"Give {_people(n, 'top customer')} first pick of the last {reserve:,} {name}",
            f"Set aside {reserve:,} units for early access on the catalog item",
            f"{_people(n, 'top customer')} by units bought",
            "Draft an early-access email for them",
        )
    if kind is ActionKind.OPEN_PREORDERS:
        cap = int(action.params.get("cap_units", 0))
        return reach(
            f"Let the {_people(n)} waiting for the {name} pre-order it now",
            f"Open pre-orders for up to {cap:,} units on the catalog item",
            f"{_people(n)} who asked to hear when it's back",
            "Draft a pre-order email for them",
        )
    if kind is ActionKind.BOOST_VIEWERS:
        return reach(
            f"Remind {_people(n)} who looked at the {name}, before reaching for a discount",
            "Mark the catalog item as one to feature in recommendations",
            f"{_people(n)} who viewed it in the last 30 days but didn't buy",
            "Draft a reminder email for them, with no discount",
        )
    if kind is ActionKind.PAUSE_PROMOTIONS:
        return ActionBrief(
            headline=f"Stop promoting the {name} while stock is short",
            why=why,
            steps=[
                "Mark the catalog item as not to promote, so recommendation blocks and "
                "campaigns that read it leave it out"
            ],
            creates=[CATALOG],
        )
    if kind is ActionKind.DRAFT_PURCHASE_ORDER:
        qty = int(action.params.get("quantity", 0))
        rush = bool(action.params.get("expedite"))
        return ActionBrief(
            headline=f"Reorder {qty:,} {name}{', and ask the supplier to rush it' if rush else ''}",
            why=why,
            steps=[
                f"Draft a purchase order for {qty:,} units",
                "Nothing goes to the supplier until you send it from Purchase orders",
            ],
        )
    return ActionBrief(headline=action.title, why=why, steps=[])
