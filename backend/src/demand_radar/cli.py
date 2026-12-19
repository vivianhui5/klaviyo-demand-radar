"""Command line entry points.

uv run demand-radar simulate --out data/sim
uv run demand-radar seed --sim data/sim --max-profiles 200
uv run demand-radar seed --days 180 --before 2026-10-28   # backfill older history
uv run demand-radar seed --days 180 --from-sku SKU-1024   # history for new products
uv run demand-radar ingest --days 120 --out data/klaviyo_panel.csv
uv run demand-radar rees46 path/to/2019-Oct.csv --out data/rees46_panel.csv
uv run demand-radar reset-history                         # fresh action log for a demo
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

from demand_radar.config import get_settings
from demand_radar.data import build_daily_panel, validate_panel
from demand_radar.data.event_cache import EventCache
from demand_radar.data.illustrations import draw
from demand_radar.data.klaviyo_ingest import events_from_klaviyo
from demand_radar.data.klaviyo_seed import seed_account
from demand_radar.data.panel import EVENT_COLUMNS
from demand_radar.data.rees46 import load_rees46
from demand_radar.data.simulate import (
    N_SKUS,
    image_path,
    panel_to_events,
    product_for,
    simulate_store,
)
from demand_radar.execution import AuditLog
from demand_radar.klaviyo import KlaviyoClient


def _simulate(args: argparse.Namespace) -> None:
    store = simulate_store(n_skus=args.skus, days=args.days, seed=args.seed)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    store.panel.to_csv(out / "panel.csv", index=False)
    store.catalog.to_csv(out / "catalog.csv", index=False)
    store.true_demand.to_csv(out / "true_demand.csv", index=False)
    print(f"Wrote {len(store.panel):,} panel rows for {args.skus} products to {out}/")


def _seed(args: argparse.Namespace) -> None:
    sim = Path(args.sim)
    panel = pd.read_csv(sim / "panel.csv", parse_dates=["date"])
    catalog = pd.read_csv(sim / "catalog.csv")
    recent = panel[panel["date"] >= panel["date"].max() - pd.Timedelta(days=args.days - 1)]
    if args.before:
        # Backfill: days already in the account would get new random event ids
        # if sent again, and Klaviyo would store them twice.
        recent = recent[recent["date"] < pd.Timestamp(args.before)]
    if args.from_sku:
        # New products: their events can be sent on their own without touching
        # the history already in the account.
        recent = recent[recent["sku"] >= args.from_sku]
    events = (
        pd.DataFrame(columns=list(EVENT_COLUMNS))
        if args.catalog_only
        else panel_to_events(recent, max_profiles=args.max_profiles)
    )
    last = panel.sort_values("date").groupby("sku")["on_hand"].last()
    settings = get_settings()
    with KlaviyoClient.from_settings(settings) as client:
        report = seed_account(
            client,
            catalog,
            events,
            last.fillna(0).astype(int).to_dict(),
            image_base=settings.frontend_url,
        )
    print(
        f"Seeded {report.catalog_items} catalog items and {report.events:,} events "
        f"in {report.jobs} bulk jobs"
    )
    if report.events and settings.event_cache_dir:
        # Seeded events carry past timestamps, inside the window the cache
        # already holds, so the next load has to read the account afresh.
        EventCache(settings.event_cache_dir).clear()
        print("Cleared the local event cache")


def _draw(args: argparse.Namespace) -> None:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for i in range(args.skus):
        _, product = product_for(i)
        sku = f"SKU-{1000 + i}"
        path = out / Path(image_path(sku)).name
        path.write_text(draw(product.shape, product.color, title=product.name))
    print(f"Drew {args.skus} product illustrations in {out}/")


def _ingest(args: argparse.Namespace) -> None:
    since = datetime.now(UTC) - timedelta(days=args.days)
    with KlaviyoClient.from_settings(get_settings()) as client:
        events, report = events_from_klaviyo(client, since=since)
    panel = build_daily_panel(events)
    validate_panel(panel)
    panel.to_csv(args.out, index=False)
    print(
        f"Read {report.events_read:,} events ({report.skipped_no_sku:,} without a SKU). "
        f"Missing metrics: {', '.join(report.missing_metrics) or 'none'}. "
        f"Wrote {len(panel):,} rows to {args.out}"
    )


def _rees46(args: argparse.Namespace) -> None:
    panel = load_rees46(args.csv, top_n_products=args.top)
    validate_panel(panel)
    panel.to_csv(args.out, index=False)
    print(f"Wrote {len(panel):,} rows for {panel['sku'].nunique()} products to {args.out}")


def _reset_history(args: argparse.Namespace) -> None:
    path = get_settings().audit_db_path
    removed = AuditLog(path).clear()
    print(f"Cleared {removed} action runs and all skips from {path}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="demand-radar")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("simulate", help="generate a simulated store")
    p.add_argument("--out", default="data/sim")
    p.add_argument("--skus", type=int, default=N_SKUS)
    p.add_argument("--days", type=int, default=240)
    p.add_argument("--seed", type=int, default=7)
    p.set_defaults(func=_simulate)

    p = sub.add_parser("seed", help="load a simulated store into a Klaviyo test account")
    p.add_argument("--sim", default="data/sim")
    p.add_argument("--days", type=int, default=60, help="how many recent days of events to send")
    p.add_argument(
        "--before",
        help="only send days before this date (YYYY-MM-DD), to backfill older history",
    )
    p.add_argument(
        "--from-sku",
        help="only send events for this SKU and later ones (e.g. SKU-1024), to add new products",
    )
    p.add_argument("--max-profiles", type=int, default=200)
    p.add_argument(
        "--catalog-only", action="store_true", help="update catalog items and stock, send no events"
    )
    p.set_defaults(func=_seed)

    p = sub.add_parser("draw-products", help="write an SVG illustration per simulated product")
    p.add_argument("--out", default="../frontend/public/products")
    p.add_argument("--skus", type=int, default=N_SKUS)
    p.set_defaults(func=_draw)

    p = sub.add_parser("ingest", help="build a panel from the connected Klaviyo account")
    p.add_argument("--days", type=int, default=120)
    p.add_argument("--out", default="data/klaviyo_panel.csv")
    p.set_defaults(func=_ingest)

    p = sub.add_parser(
        "reset-history", help="clear the action log and skips (Klaviyo is left as it is)"
    )
    p.set_defaults(func=_reset_history)

    p = sub.add_parser("rees46", help="build a panel from the public REES46 dataset")
    p.add_argument("csv")
    p.add_argument("--top", type=int, default=200)
    p.add_argument("--out", default="data/rees46_panel.csv")
    p.set_defaults(func=_rees46)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
