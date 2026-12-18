"""Load a store once and serve its analysis, backtest and action runs."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pandas as pd

from demand_radar.config import Settings
from demand_radar.data.event_cache import EventCache
from demand_radar.data.klaviyo_ingest import catalog_from_klaviyo, events_from_klaviyo
from demand_radar.data.panel import build_daily_panel
from demand_radar.data.simulate import N_SKUS, SimulatedStore, panel_to_events, simulate_store
from demand_radar.decisions import PlannedAction, StoreAnalysis, analyze_store
from demand_radar.evaluate.replay import compare
from demand_radar.execution import Audiences, AuditLog, DryRunWriter, Executor, RunResult
from demand_radar.execution.brief import ActionBrief, brief_for, why_for
from demand_radar.execution.executor import KlaviyoWriter
from demand_radar.execution.flows import STORE_NAME, Product
from demand_radar.forecast import BacktestResult, run_backtest
from demand_radar.klaviyo import KlaviyoClient, KlaviyoError


@dataclass(frozen=True)
class StoreData:
    source: str  # "demo" or "klaviyo"
    panel: pd.DataFrame
    catalog: pd.DataFrame
    events: pd.DataFrame
    true_demand: pd.DataFrame | None = None
    name: str = STORE_NAME  # shown in the app; a live account's organization name


def load_demo(seed: int = 7, n_skus: int = N_SKUS, days: int = 240) -> StoreData:
    store = simulate_store(n_skus=n_skus, days=days, seed=seed)
    events = panel_to_events(store.panel, seed=seed)
    return StoreData("demo", store.panel, store.catalog, events, store.true_demand)


def load_klaviyo(
    client: KlaviyoClient, history_days: int = 180, cache: EventCache | None = None
) -> StoreData:
    until = datetime.now(UTC)
    since = until - timedelta(days=history_days)
    if cache is None:
        events, _ = events_from_klaviyo(client, since=since, until=until)
    else:
        events, _ = cache.load(client, since=since, until=until)
    as_of = pd.Timestamp(until.date())
    catalog, inventory = catalog_from_klaviyo(client, as_of)
    start = history_start(events, pd.Timestamp(since.date()))
    panel = build_daily_panel(events, inventory, start=start, end=as_of)
    return StoreData("klaviyo", panel, catalog, events, name=account_name(client))


def account_name(client: KlaviyoClient) -> str:
    """The account's organization name from Klaviyo, or a neutral fallback."""
    try:
        accounts = client.get("accounts").get("data", [])
        contact = accounts[0]["attributes"].get("contact_information") or {}
        return str(contact.get("organization_name") or "Your store")
    except (KlaviyoError, LookupError, TypeError):
        return "Your store"


def history_start(events: pd.DataFrame, earliest: pd.Timestamp) -> pd.Timestamp:
    """First day of the panel: the first day with events, but no earlier than ``earliest``.

    An account whose events begin partway through the requested window would
    otherwise get a run of all-zero days before them. Every signal and orders
    then jump together on the same day, which the lead search reads as a
    zero-day lead and drags learned leads toward zero.
    """
    if events.empty:
        return earliest
    first = pd.to_datetime(events["timestamp"], utc=True).min().tz_localize(None).normalize()
    return max(earliest, first)


class LiveRunsUnavailable(RuntimeError):
    """Raised when a live run is asked for but no Klaviyo account is connected."""


class StoreService:
    """Holds one store's data and caches everything derived from it.

    The analysis is cheap (well under a second) and computed on first use;
    the backtest takes a few seconds and is computed only when asked for.
    Each result has its own lock, so concurrent requests never compute the
    same thing twice, and a slow one never blocks the others.
    """

    def __init__(
        self, data: StoreData, audit: AuditLog, writer: KlaviyoWriter | None = None
    ) -> None:
        self.data = data
        self.audit = audit
        self._writer = writer
        # One lock per cached result: the slow replay must not hold up the analysis or backtest.
        self._analysis_lock = threading.Lock()
        self._backtest_lock = threading.Lock()
        self._impact_lock = threading.Lock()
        self._briefs_lock = threading.Lock()
        self._briefs: dict[str, ActionBrief] | None = None
        self._analysis: StoreAnalysis | None = None
        self._backtest: BacktestResult | None = None
        self._impact: pd.DataFrame | None = None

    @classmethod
    def from_settings(
        cls, settings: Settings, connected: KlaviyoClient | None = None
    ) -> StoreService:
        """Serve the OAuth-connected account if there is one, else the API-key
        account when ``data_source`` is ``klaviyo``, else the demo store."""
        audit = AuditLog(settings.audit_db_path)
        client = connected
        if client is None and settings.data_source == "klaviyo":
            client = KlaviyoClient.from_settings(settings)
        if client is not None:
            cache = EventCache(settings.event_cache_dir) if settings.event_cache_dir else None
            data = load_klaviyo(client, settings.history_days, cache)
            return cls(data, audit, writer=client)
        return cls(load_demo(settings.demo_seed), audit)

    @property
    def products(self) -> dict[str, Product]:
        """Catalog entries in the shape flow emails need."""
        return {
            row.sku: Product(
                sku=row.sku,
                name=row.name,
                price=float(row.price),
                image_url=row.image_url if isinstance(row.image_url, str) else None,
            )
            for row in self.data.catalog.itertuples()
        }

    @property
    def live_enabled(self) -> bool:
        return self._writer is not None

    @property
    def analysis(self) -> StoreAnalysis:
        with self._analysis_lock:
            if self._analysis is None:
                self._analysis = analyze_store(self.data.panel, self.data.catalog)
            return self._analysis

    @property
    def backtest(self) -> BacktestResult:
        with self._backtest_lock:
            if self._backtest is None:
                groups = dict(
                    zip(self.data.catalog["sku"], self.data.catalog["category"], strict=True)
                )
                self._backtest = run_backtest(
                    self.data.panel, true_demand=self.data.true_demand, groups=groups
                )
            return self._backtest

    @property
    def impact(self) -> pd.DataFrame:
        """Policy replay totals. Needs a simulated store, where true demand is known."""
        if self.data.true_demand is None:
            raise LookupError(
                "Policy replay runs on the demo store, where true demand is known. "
                "A live account only records what sold, not what shoppers wanted."
            )
        with self._impact_lock:
            if self._impact is None:
                store = SimulatedStore(self.data.panel, self.data.catalog, self.data.true_demand)
                self._impact = compare(store)
            return self._impact

    @property
    def briefs(self) -> dict[str, ActionBrief]:
        """A plain-language brief per planned action, keyed by action key."""
        with self._briefs_lock:
            if self._briefs is None:
                a = self.analysis
                audiences = Audiences(self.data.events, a.as_of)
                products = self.products
                info = self.data.catalog.set_index("sku")
                latest = self.data.panel.sort_values("date").groupby("sku")["on_hand"].last()
                out: dict[str, ActionBrief] = {}
                for sku, acts in a.actions.items():
                    lead = int(info.at[sku, "lead_time_days"]) if sku in info.index else 30
                    why = why_for(a.decisions[sku], float(latest.get(sku, 0.0)), lead)
                    for x in acts:
                        out[x.key] = brief_for(x, products, audiences, why)
                self._briefs = out
            return self._briefs

    def actions_by_key(self) -> dict[str, PlannedAction]:
        return {a.key: a for acts in self.analysis.actions.values() for a in acts}

    def run(self, keys: list[str], *, dry_run: bool = True) -> list[RunResult]:
        """Run the named planned actions. Unknown keys raise ``KeyError``."""
        if not dry_run and not self.live_enabled:
            raise LiveRunsUnavailable("live runs need a connected Klaviyo account")
        planned = self.actions_by_key()
        missing = [k for k in keys if k not in planned]
        if missing:
            raise KeyError(", ".join(missing))
        writer = DryRunWriter() if dry_run else self._writer
        assert writer is not None
        executor = Executor(
            writer,
            self.audit,
            Audiences(self.data.events, self.analysis.as_of),
            products=self.products,
            dry_run=dry_run,
        )
        return executor.execute_all([planned[k] for k in keys])
