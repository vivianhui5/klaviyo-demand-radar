"""Plan demand-shaping actions from inventory decisions.

Planning is pure: it says what to do and why, sized in units. Executing a plan
against Klaviyo happens elsewhere, so plans can be reviewed, tested and
approved before anything reaches a customer.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import StrEnum

import pandas as pd

from demand_radar.data.panel import Signal
from demand_radar.decisions.inventory import (
    SURGE_RATIO,
    InventoryDecision,
    Status,
    StockPosition,
)

# Response assumptions used to size actions. They're deliberately conservative
# placeholders; once actions run, measured conversions from Klaviyo replace them.
SUBSTITUTE_TAKE_RATE = 0.35  # share of redirected shoppers who buy the substitute
PREORDER_TAKE_RATE = 0.30  # share of the waitlist that pre-orders
BOOST_RESPONSE = 0.04  # extra purchases per recent non-buying viewer reached
MAX_SUBSTITUTES = 2
SUBSTITUTE_PRICE_BAND = 0.3  # substitutes must be within +-30% of the original price


class Mode(StrEnum):
    CALM = "calm"
    BOOST = "boost"
    RECOVER = "recover"
    SUPPLY = "supply"


class ActionKind(StrEnum):
    PAUSE_PROMOTIONS = "pause_promotions"
    REDIRECT_TO_SUBSTITUTES = "redirect_to_substitutes"
    VIP_EARLY_ACCESS = "vip_early_access"
    OPEN_PREORDERS = "open_preorders"
    BOOST_VIEWERS = "boost_viewers"
    DRAFT_PURCHASE_ORDER = "draft_purchase_order"


MODE_FOR = {
    ActionKind.PAUSE_PROMOTIONS: Mode.CALM,
    ActionKind.REDIRECT_TO_SUBSTITUTES: Mode.CALM,
    ActionKind.VIP_EARLY_ACCESS: Mode.CALM,
    ActionKind.OPEN_PREORDERS: Mode.RECOVER,
    ActionKind.BOOST_VIEWERS: Mode.BOOST,
    ActionKind.DRAFT_PURCHASE_ORDER: Mode.SUPPLY,
}


# Modes whose actions change something in Klaviyo. Supply actions become
# purchase orders, which go to a supplier, not to Klaviyo.
KLAVIYO_MODES = frozenset({Mode.CALM, Mode.BOOST, Mode.RECOVER})


@dataclass(frozen=True)
class PlannedAction:
    kind: ActionKind
    sku: str
    title: str
    rationale: str
    expected_units: float = 0.0
    expected_revenue: float = 0.0
    params: dict = field(default_factory=dict)

    @property
    def mode(self) -> Mode:
        return MODE_FOR[self.kind]

    @property
    def key(self) -> str:
        """Stable identity, used to make execution idempotent."""
        return f"{self.kind}:{self.sku}:{self.params.get('as_of', '')}"


@dataclass(frozen=True)
class Spare:
    sku: str
    category: str
    price: float
    units: float


def spare_capacity(
    decisions: dict[str, InventoryDecision],
    positions: dict[str, StockPosition],
    catalog: pd.DataFrame,
    forecasts_cover: dict[str, float],
) -> dict[str, Spare]:
    """Units each healthy or overstocked product can give up and still meet its own demand."""
    cat = catalog.set_index("sku")
    out = {}
    for sku, d in decisions.items():
        if d.status not in (Status.HEALTHY, Status.OVERSTOCK):
            continue
        pos = positions[sku]
        units = pos.on_hand - forecasts_cover.get(sku, 0.0) - d.safety_units
        if units > 0 and sku in cat.index:
            row = cat.loc[sku]
            out[sku] = Spare(sku, str(row["category"]), float(row["price"]), units)
    return out


def find_substitutes(
    sku: str, catalog: pd.DataFrame, spare: dict[str, Spare], limit: int = MAX_SUBSTITUTES
) -> list[Spare]:
    """Same-category products in a similar price band with stock to spare."""
    cat = catalog.set_index("sku")
    if sku not in cat.index:
        return []
    category, price = str(cat.loc[sku, "category"]), float(cat.loc[sku, "price"])
    band = price * SUBSTITUTE_PRICE_BAND
    pool = [
        s
        for s in spare.values()
        if s.sku != sku and s.category == category and abs(s.price - price) <= band
    ]
    pool.sort(key=lambda s: (-s.units, abs(s.price - price)))
    return pool[:limit]


def allocate_substitutes(
    order: list[str],
    needs: dict[str, float],
    catalog: pd.DataFrame,
    spare: dict[str, Spare],
) -> dict[str, list[Spare]]:
    """Share out spare stock among products that need substitutes.

    Products are served in ``order`` (most revenue at risk first). Each one
    gets units from its best substitutes up to its need, and those units are
    gone for everyone after it, so no spare stock is promised twice. The
    returned ``Spare.units`` are the units allocated, not the units available.
    """
    remaining = dict(spare)
    out: dict[str, list[Spare]] = {}
    for sku in order:
        need = needs.get(sku, 0.0)
        given: list[Spare] = []
        for s in find_substitutes(sku, catalog, remaining):
            if need <= 0:
                break
            take = min(need, s.units)
            given.append(replace(s, units=take))
            remaining[s.sku] = replace(s, units=s.units - take)
            if remaining[s.sku].units <= 0:
                del remaining[s.sku]
            need -= take
        if given:
            out[sku] = given
    return out


def _recent(sku_frame: pd.DataFrame, column: str, days: int = 30) -> float:
    return float(sku_frame[column].to_numpy(float)[-days:].sum())


def plan_actions(
    decision: InventoryDecision,
    position: StockPosition,
    sku_frame: pd.DataFrame,
    substitutes: list[Spare],
) -> list[PlannedAction]:
    """Actions for one product, most valuable first."""
    sku, price = decision.sku, position.price
    as_of = decision.as_of.date().isoformat()
    actions: list[PlannedAction] = []

    def add(kind: ActionKind, title: str, why: str, units: float = 0.0, **params) -> None:
        actions.append(
            PlannedAction(
                kind=kind,
                sku=sku,
                title=title,
                rationale=why,
                expected_units=round(units, 1),
                expected_revenue=round(units * price, 2),
                params={"as_of": as_of, **params},
            )
        )

    if decision.status in (Status.SHORT, Status.SOLD_OUT):
        add(
            ActionKind.PAUSE_PROMOTIONS,
            "Pause promotional sends",
            "Promoting a product that can't be restocked in time only creates "
            "disappointed shoppers.",
        )
        if substitutes:
            allocated = sum(s.units for s in substitutes)
            add(
                ActionKind.REDIRECT_TO_SUBSTITUTES,
                "Recommend in-stock alternatives",
                f"Point shoppers who view {sku} to {len(substitutes)} similar products, "
                f"with {allocated:.0f} of their spare units set aside for it.",
                allocated * SUBSTITUTE_TAKE_RATE,
                substitutes=[s.sku for s in substitutes],
                allocated_units={s.sku: round(s.units, 1) for s in substitutes},
            )

    if decision.status is Status.SHORT:
        if decision.surge_ratio >= SURGE_RATIO:
            add(
                ActionKind.VIP_EARLY_ACCESS,
                "Give VIPs early access to remaining stock",
                f"Demand is running {decision.surge_ratio - 1:.0%} above the sales trend and "
                f"stock lasts {decision.runway_days:.0f} days, so send the last "
                f"{position.on_hand:.0f} units to your best customers first.",
                min(position.on_hand, decision.units_short),
                reserve_units=int(position.on_hand),
            )
        add(
            ActionKind.DRAFT_PURCHASE_ORDER,
            "Reorder now and ask the supplier to expedite",
            f"Stock runs out in {decision.runway_days:.0f} days but a reorder takes "
            f"{position.lead_time_days}; about {decision.units_short:.0f} units of demand fall "
            "in the gap.",
            quantity=decision.reorder_units,
            expedite=True,
        )

    if decision.status is Status.SOLD_OUT:
        waitlist = _recent(sku_frame, Signal.BACK_IN_STOCK)
        incoming = position.on_order + decision.reorder_units
        cap = int(min(waitlist * PREORDER_TAKE_RATE, incoming)) if incoming else 0
        if waitlist > 0:
            add(
                ActionKind.OPEN_PREORDERS,
                "Open pre-orders for the waitlist",
                f"{waitlist:.0f} shoppers asked to be told when it's back. Turning them into "
                "pre-orders captures demand that would otherwise be lost.",
                cap,
                cap_units=cap,
                waitlist=int(waitlist),
            )
        add(
            ActionKind.DRAFT_PURCHASE_ORDER,
            "Reorder to refill the waitlist",
            f"Sold out with {waitlist:.0f} waitlist signups in the last 30 days.",
            quantity=decision.reorder_units,
            expedite=True,
        )

    if decision.status is Status.REORDER:
        add(
            ActionKind.DRAFT_PURCHASE_ORDER,
            "Place the next purchase order",
            f"Stock runs out in {decision.runway_days:.0f} days; ordering now lands the "
            f"restock in {position.lead_time_days}.",
            quantity=decision.reorder_units,
            expedite=False,
        )

    if decision.status is Status.OVERSTOCK:
        viewers = _recent(sku_frame, Signal.VIEW)
        buyers = _recent(sku_frame, Signal.ORDER)
        reachable = max(viewers - buyers, 0.0)
        units = min(reachable * BOOST_RESPONSE, decision.excess_units)
        add(
            ActionKind.BOOST_VIEWERS,
            "Feature to shoppers who looked but didn't buy",
            f"{decision.excess_units:.0f} units beyond what demand needs; tie up "
            f"${decision.excess_capital:,.0f}. Target only recent viewers instead of a "
            "store-wide discount.",
            units,
            audience_size=int(reachable),
        )

    # Open orders can already cover the target; a zero-unit purchase order is noise.
    actions = [
        a
        for a in actions
        if a.kind is not ActionKind.DRAFT_PURCHASE_ORDER or a.params["quantity"] > 0
    ]
    actions.sort(key=lambda a: -a.expected_revenue)
    return actions
