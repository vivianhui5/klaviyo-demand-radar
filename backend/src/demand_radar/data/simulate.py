"""A simulated store with known ground truth.

Used for the demo account, for tests, and to check that the model recovers
lead times it was not told about. Intent signals are generated from *future*
demand (views today reflect what people will buy in about a week), stockouts
come from a realistic reorder policy, and back-in-stock signups appear while a
product is sold out. That gives censored sales the model has to see through.

We generate daily counts directly instead of individual events: millions of
event rows would add nothing to the model and slow every test down. When we
need events (seeding a Klaviyo account), ``panel_to_events`` expands a sample.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from demand_radar.data.panel import INTENT_SIGNALS, PANEL_COLUMNS, Signal

# How many days each signal leads orders, and how many distinct profiles show
# that signal per unit of demand. Rough shapes for a mid-priced online boutique.
SIGNAL_LEAD_DAYS = {
    Signal.VIEW: 9,
    Signal.EMAIL_CLICK: 7,
    Signal.CART: 4,
    Signal.CHECKOUT: 2,
}
SIGNAL_RATE = {
    Signal.VIEW: 6.0,
    Signal.EMAIL_CLICK: 0.8,
    Signal.CART: 1.6,
    Signal.CHECKOUT: 1.15,
}
BACK_IN_STOCK_RATE = 0.9  # signups per unit of unmet demand while sold out

# Monday Atelier, a women's workwear boutique. Lead time is the supplier's:
# tailored jackets are cut and sewn overseas, dresses come from a partner
# atelier, separates and accessories restock from domestic suppliers.
CATEGORIES = {
    "Blazers": {"lead": 60, "icon": "hanger"},
    "Dresses": {"lead": 45, "icon": "shirt"},
    "Trousers & skirts": {"lead": 30, "icon": "hanger"},
    "Tops": {"lead": 30, "icon": "shirt"},
    "Accessories": {"lead": 21, "icon": "shopping-bag"},
}
FADING_EVERY = 6  # every sixth product is a seasonal item with falling demand


@dataclass(frozen=True)
class Product:
    name: str
    price: tuple[int, int]  # price range in dollars
    shape: str  # illustration, see demand_radar.data.illustrations
    color: str  # hex fill for the illustration


# A muted workwear palette: neutrals, plus a few deep accents.
ONYX, CAMEL, IVORY, NAVY = "#26262a", "#b08d68", "#ece5d8", "#2b3448"
CHARCOAL, OAT, BONE, MAUVE = "#46474c", "#d6c8b2", "#efe9de", "#b39893"
OLIVE, BORDEAUX, SLATE, COGNAC, CHAMPAGNE = "#5c6150", "#5a2a33", "#6f7d8f", "#8a5434", "#d8c6a5"

# Products per category, assigned in order. Prices sit around contemporary
# workwear (think Aritzia's Babaton line): blazers in the $300s, silk tops
# just over $100.
PRODUCTS = {
    "Blazers": [
        Product("Margaux Blazer in Onyx", (298, 348), "blazer", ONYX),
        Product("Celeste Double-Breasted Blazer in Camel", (348, 398), "double_blazer", CAMEL),
        Product("Juliette Boucle Jacket in Ivory", (328, 378), "tweed_jacket", IVORY),
        Product("Elodie Linen Blazer in Olive", (268, 318), "blazer", OLIVE),
        Product("Vivienne Longline Blazer in Navy", (328, 378), "longline_blazer", NAVY),
    ],
    "Dresses": [
        Product("Seraphine Wrap Dress in Bordeaux", (228, 268), "wrap_dress", BORDEAUX),
        Product("Audrey Sheath Dress in Onyx", (198, 248), "sheath_dress", ONYX),
        Product("Clara Shirt Dress in Slate", (178, 218), "shirt_dress", SLATE),
        Product("Ines Knit Midi Dress in Oat", (208, 248), "knit_dress", OAT),
        Product("Delphine Pleated Midi Dress in Mauve", (218, 258), "pleated_dress", MAUVE),
    ],
    "Trousers & skirts": [
        Product("Sloane Wide-Leg Trouser in Onyx", (168, 198), "wide_leg", ONYX),
        Product("Harper Cigarette Pant in Charcoal", (148, 178), "cigarette", CHARCOAL),
        Product("Camille Pleated Trouser in Camel", (168, 198), "pleated_trousers", CAMEL),
        Product("Beatrice Pencil Skirt in Navy", (138, 168), "pencil_skirt", NAVY),
        Product("Odette Culotte in Bone", (148, 178), "culottes", BONE),
    ],
    "Tops": [
        Product("Colette Silk Shell in Ivory", (118, 148), "shell", IVORY),
        Product("Genevieve Bow Blouse in Mauve", (138, 168), "bow_blouse", MAUVE),
        Product("Lucienne Cashmere Cardigan in Oat", (198, 248), "cardigan", OAT),
        Product("Hollis Poplin Shirt in White", (108, 138), "button_down", "#f6f4ef"),
        Product("Noor Ribbed Mock Neck in Onyx", (78, 98), "mock_neck", ONYX),
    ],
    "Accessories": [
        Product("Florence Leather Tote in Cognac", (348, 398), "tote", COGNAC),
        Product("Rosalind Silk Scarf in Champagne", (108, 128), "scarf", CHAMPAGNE),
        Product("Aurelie Pearl Drop Earrings", (88, 108), "earrings", "#f2ece2"),
        Product("Josephine Pointed Flat in Onyx", (228, 268), "flats", ONYX),
    ],
}


def image_path(sku: str) -> str:
    """Where a product's illustration is served from, relative to the frontend."""
    return f"/products/{sku.lower()}.svg"


def product_for(index: int) -> tuple[str, Product]:
    """The category and product the ``index``-th simulated SKU gets."""
    cats = list(CATEGORIES)
    cat = cats[index % len(cats)]
    options = PRODUCTS[cat]
    return cat, options[(index // len(cats)) % len(options)]


@dataclass(frozen=True)
class SimulatedStore:
    panel: pd.DataFrame
    catalog: pd.DataFrame
    true_demand: pd.DataFrame  # sku, date, demand (expected units, before stockouts)


def simulate_store(
    *,
    n_skus: int = 24,
    days: int = 240,
    start: str = "2026-05-01",
    seed: int = 7,
) -> SimulatedStore:
    rng = np.random.default_rng(seed)
    max_lead = max(SIGNAL_LEAD_DAYS.values())
    dates = pd.date_range(start, periods=days, freq="D")
    t = np.arange(days + max_lead)

    rows, truth_rows, catalog_rows = [], [], []
    for i in range(n_skus):
        cat, product = product_for(i)
        spec = CATEGORIES[cat]
        sku = f"SKU-{1000 + i}"
        price = float(rng.integers(*product.price))
        catalog_rows.append(
            {
                "sku": sku,
                "name": product.name,
                "category": cat,
                "price": price,
                "unit_cost": round(price * rng.uniform(0.25, 0.4), 2),
                "lead_time_days": spec["lead"],
                "icon": spec["icon"],
                "image_url": image_path(sku),
            }
        )

        demand = _latent_demand(rng, t, fading=i % FADING_EVERY == FADING_EVERY - 1)
        on_hand, orders, bis, in_stock, on_order = _run_inventory(rng, demand[:days], spec["lead"])
        catalog_rows[-1]["on_order"] = on_order

        signals = {}
        for signal, lead in SIGNAL_LEAD_DAYS.items():
            expected = SIGNAL_RATE[signal] * demand[lead : lead + days]
            signals[signal] = rng.poisson(expected)
        signals[Signal.BACK_IN_STOCK] = bis

        for d in range(days):
            row = {"sku": sku, "date": dates[d]}
            for signal in INTENT_SIGNALS:
                row[signal] = int(signals[signal][d])
            row[Signal.ORDER] = int(orders[d])
            row["on_hand"] = float(on_hand[d])
            row["in_stock"] = bool(in_stock[d])
            rows.append(row)
            truth_rows.append({"sku": sku, "date": dates[d], "demand": float(demand[d])})

    panel = pd.DataFrame(rows).loc[:, list(PANEL_COLUMNS)]
    return SimulatedStore(
        panel=panel,
        catalog=pd.DataFrame(catalog_rows),
        true_demand=pd.DataFrame(truth_rows),
    )


def _latent_demand(rng: np.random.Generator, t: np.ndarray, fading: bool = False) -> np.ndarray:
    """Expected units per day: base level, weekly rhythm, slow drift, a few spikes.

    A fading product (an end-of-season item) loses most of its demand over the
    period, which leaves a sales-based reorder policy holding too much stock.
    """
    base = rng.lognormal(mean=np.log(6), sigma=0.5)
    weekly = 1 + 0.15 * np.sin(2 * np.pi * t / 7 + rng.uniform(0, 2 * np.pi))
    drift = 1 + rng.normal(0, 0.15) * (t / t.max())
    if fading:
        drift *= np.clip(1.6 - 1.4 * t / t.max(), 0.2, None)
    spikes = np.zeros_like(t, dtype=float)
    for _ in range(rng.integers(1, 4)):
        center = rng.uniform(20, t.max() - 10)
        width = rng.uniform(4, 10)
        height = rng.uniform(0.8, 2.5)
        spikes += height * np.exp(-(((t - center) / width) ** 2))
    return np.clip(base * weekly * drift * (1 + spikes), 0.2, None)


def initial_stock(demand: np.ndarray, lead_time: int) -> float:
    """Opening stock: the first lead time of demand plus 30%."""
    return float(np.ceil(demand[:lead_time].sum() * 1.3))


def naive_reorder(orders: np.ndarray, position: float, lead_time: int, *, fallback: float) -> float:
    """The sales-based rule many stores use, and what k:inventory replaces.

    Reorder when stock plus open orders drops below the last 28 days' average
    sales times the lead time, ordering lead time plus 30 days of that average.
    It only sees sales, so it reacts late to rising demand and keeps buying
    for demand that is fading.
    """
    trailing = orders[-28:].mean() if len(orders) > 1 else fallback
    if position < trailing * lead_time:
        return float(np.ceil(trailing * (lead_time + 30)))
    return 0.0


def _run_inventory(
    rng: np.random.Generator, demand: np.ndarray, lead_time: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, float]:
    """A store using a naive sales-based reorder policy, which is what k:inventory replaces.

    It reorders when stock drops below trailing sales over the lead time, so it
    reacts late to spikes and runs out: exactly the censored-demand situation.
    """
    days = len(demand)
    on_hand = np.zeros(days)
    orders = np.zeros(days, dtype=int)
    bis = np.zeros(days, dtype=int)
    in_stock = np.ones(days, dtype=bool)
    stock = initial_stock(demand, lead_time)
    arrivals: dict[int, float] = {}
    on_order = 0.0

    for d in range(days):
        if d in arrivals:
            stock += arrivals.pop(d)
            on_order = sum(arrivals.values())
        wanted = rng.poisson(demand[d])
        sold = min(wanted, int(stock))
        stock -= sold
        orders[d] = sold
        in_stock[d] = stock > 0 or sold == wanted
        unmet = wanted - sold
        bis[d] = rng.poisson(BACK_IN_STOCK_RATE * unmet) if unmet else rng.poisson(0.05)
        on_hand[d] = stock

        qty = naive_reorder(orders[: d + 1], stock + on_order, lead_time, fallback=demand[0])
        if qty:
            arrivals[d + lead_time] = arrivals.get(d + lead_time, 0.0) + qty
            on_order += qty
    return on_hand, orders, bis, in_stock, float(sum(arrivals.values()))


def panel_to_events(
    panel: pd.DataFrame,
    *,
    max_profiles: int = 200,
    seed: int = 7,
) -> pd.DataFrame:
    """Expand a panel into individual events over a fixed pool of fake profiles.

    Klaviyo's free tier caps active profiles, so events reuse a small pool.
    Profiles are external ids, not emails: no address can receive mail, and
    Klaviyo silently drops events for reserved domains such as example.com.
    """
    rng = np.random.default_rng(seed)
    pool = np.array([f"shopper{n:04d}" for n in range(max_profiles)])
    records = []
    for row in panel.itertuples(index=False):
        for signal in (*INTENT_SIGNALS, Signal.ORDER):
            count = int(getattr(row, signal))
            if count == 0:
                continue
            n = count if signal != Signal.ORDER else max(1, count // 2)
            who = rng.choice(pool, size=min(n, max_profiles), replace=False)
            for k, profile in enumerate(who):
                qty = 1 if signal != Signal.ORDER else count // len(who) + (k < count % len(who))
                seconds = int(rng.integers(8 * 3600, 22 * 3600))
                records.append(
                    {
                        "sku": row.sku,
                        "profile_id": profile,
                        "timestamp": row.date + pd.Timedelta(seconds=seconds),
                        "signal": str(signal),
                        "quantity": int(qty),
                    }
                )
    return pd.DataFrame.from_records(records)
