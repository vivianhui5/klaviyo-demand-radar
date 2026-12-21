"""Load a store once and serve its analysis, backtest and action runs."""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from demand_radar.api.preferences import Preferences
from demand_radar.config import Settings
from demand_radar.data.event_cache import EventCache
from demand_radar.data.klaviyo_ingest import (
    DEFAULT_MAPPINGS,
    UnusableMetric,
    catalog_from_klaviyo,
    discover_mappings,
    events_from_klaviyo,
)
from demand_radar.data.panel import INTENT_SIGNALS, Signal, build_daily_panel
from demand_radar.data.simulate import N_SKUS, SimulatedStore, panel_to_events, simulate_store
from demand_radar.decisions import PlannedAction, StoreAnalysis, analyze_store
from demand_radar.evaluate.replay import compare
from demand_radar.execution import Audiences, AuditLog, DryRunWriter, Executor, RunResult
from demand_radar.execution.brief import ActionBrief, brief_for, why_for
from demand_radar.execution.executor import KlaviyoWriter
from demand_radar.execution.flows import STORE_NAME, Product
from demand_radar.forecast import BacktestResult, run_backtest
from demand_radar.forecast.model import FORECAST_SIGNALS
from demand_radar.forecast.signals import SignalScore, recommend, score_signals
from demand_radar.klaviyo import KlaviyoClient, KlaviyoError


@dataclass(frozen=True)
class StoreData:
    source: str  # "demo" or "klaviyo"
    panel: pd.DataFrame
    catalog: pd.DataFrame
    events: pd.DataFrame
    true_demand: pd.DataFrame | None = None
    name: str = STORE_NAME  # shown in the app; a live account's organization name
    # Every signal the forecast could use, as panel column -> Klaviyo metric name.
    signals: dict[str, str] = field(default_factory=lambda: dict(STANDARD_SIGNALS))
    # The account's metrics that can't be signals, and why.
    unusable: list[UnusableMetric] = field(default_factory=list)


STANDARD_SIGNALS = {m.signal: m.metric for m in DEFAULT_MAPPINGS if m.signal in INTENT_SIGNALS}


def load_demo(seed: int = 7, n_skus: int = N_SKUS, days: int = 240) -> StoreData:
    store = simulate_store(n_skus=n_skus, days=days, seed=seed)
    events = panel_to_events(store.panel, seed=seed)
    return StoreData("demo", store.panel, store.catalog, events, store.true_demand)


def load_klaviyo(
    client: KlaviyoClient, history_days: int = 180, cache: EventCache | None = None
) -> StoreData:
    until = datetime.now(UTC)
    since = until - timedelta(days=history_days)
    metric_ids = client.metric_ids_by_name()
    extra, unusable = discover_mappings(client, metric_ids)
    mappings = [*DEFAULT_MAPPINGS, *extra]
    if cache is None:
        events, _ = events_from_klaviyo(
            client, since=since, until=until, mappings=mappings, metric_ids=metric_ids
        )
    else:
        events, _ = cache.load(
            client, since=since, until=until, mappings=mappings, metric_ids=metric_ids
        )
    signals = {
        m.signal: m.metric for m in mappings if m.signal != Signal.ORDER and m.metric in metric_ids
    }
    as_of = pd.Timestamp(until.date())
    catalog, inventory = catalog_from_klaviyo(client, as_of)
    start = history_start(events, pd.Timestamp(since.date()))
    panel = build_daily_panel(events, inventory, start=start, end=as_of)
    return StoreData(
        "klaviyo",
        panel,
        catalog,
        events,
        name=account_name(client),
        signals=signals,
        unusable=unusable,
    )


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


def _local_state(path: str | Path) -> tuple[AuditLog, Preferences]:
    """The store's action log and settings, opened only once its data has loaded,
    so a failed load leaves no connection behind."""
    return AuditLog(path), Preferences(path)


class LiveRunsUnavailable(RuntimeError):
    """Raised when a live run is asked for but no Klaviyo account is connected."""


# Backtests kept per store, one per signal selection, most recently used first.
# Picking the recommendation tries ~15; a merchant comparing sets adds a few more.
MAX_EVALUATIONS = 32


class Cached[T]:
    """A value computed on first use, behind its own lock.

    Concurrent first uses compute it once (``functools.cached_property`` would
    compute it in each), and one slow value never blocks another.
    """

    def __init__(self, compute: Callable[[], T]) -> None:
        self._compute = compute
        self._lock = threading.Lock()
        self._value: tuple[T] | None = None  # boxed, so a computed None still counts

    def get(self) -> T:
        with self._lock:
            if self._value is None:
                self._value = (self._compute(),)
            return self._value[0]

    def clear(self) -> None:
        """Drop the value; the next ``get`` computes it afresh."""
        with self._lock:
            self._value = None


class StoreService:
    """Holds one store's data and caches everything derived from it.

    Lookups fixed for the store's lifetime (catalog by SKU, stock on hand,
    audiences) are built once. The analysis is cheap (well under a second) and
    computed on first use; the backtest takes a few seconds and is computed
    only when asked for. Results derived from the forecast signals are dropped
    when the signals change. Each result has its own lock, so concurrent
    requests never compute the same thing twice, and a slow one never blocks
    the others.
    """

    def __init__(
        self,
        data: StoreData,
        audit: AuditLog,
        writer: KlaviyoWriter | None = None,
        preferences: Preferences | None = None,
    ) -> None:
        self.data = data
        self.audit = audit
        self._writer = writer
        self._prefs = preferences or Preferences()
        # Backtests by signal selection. One lock per selection being computed, so
        # different selections run in parallel; the short lock guards both dicts.
        self._evaluations: OrderedDict[tuple[str, ...], BacktestResult] = OrderedDict()
        self._evaluating: dict[tuple[str, ...], threading.Lock] = {}
        self._evaluations_lock = threading.Lock()
        # Fixed for the store's lifetime.
        self._catalog_by_sku = Cached(self._build_catalog_by_sku)
        self._on_hand = Cached(self._build_on_hand)
        self._products = Cached(self._build_products)
        self._audiences = Cached(self._build_audiences)
        self._recommendation = Cached(self._build_recommendation)
        self._impact = Cached(self._build_impact)
        # Derived from the active signals: cleared by ``set_signals``.
        self._analysis = Cached(self._build_analysis)
        self._backtest = Cached(lambda: self.evaluate(self.active_signals))
        self._briefs = Cached(self._build_briefs)
        # Held for a whole run: the executor checks the audit log, writes to Klaviyo,
        # then records, so two overlapping runs of one action would both write.
        self._run_lock = threading.Lock()

    @classmethod
    def demo(cls, settings: Settings) -> StoreService:
        """The shared demo store: the API-key account when ``data_source`` is
        ``klaviyo``, otherwise the simulated store."""
        if settings.data_source == "klaviyo":
            client = KlaviyoClient.from_settings(settings)
            cache = EventCache(settings.event_cache_dir) if settings.event_cache_dir else None
            try:
                data = load_klaviyo(client, settings.history_days, cache)
            except BaseException:
                client.close()
                raise
            audit, prefs = _local_state(settings.audit_db_path)
            return cls(data, audit, writer=client, preferences=prefs)
        data = load_demo(settings.demo_seed)
        audit, prefs = _local_state(settings.audit_db_path)
        return cls(data, audit, preferences=prefs)

    @classmethod
    def for_account(cls, settings: Settings, client: KlaviyoClient, folder: Path) -> StoreService:
        """A connected account's own store. Its action log, settings and event
        cache live in ``folder``, apart from every other account's."""
        folder.mkdir(parents=True, exist_ok=True)
        cache = EventCache(folder / "events") if settings.event_cache_dir else None
        data = load_klaviyo(client, settings.history_days, cache)
        audit, prefs = _local_state(folder / "audit.sqlite")
        return cls(data, audit, writer=client, preferences=prefs)

    def close(self) -> None:
        """Release the store's database connections and its Klaviyo client.

        Waits for a run in progress first, so dropping a store never cuts a
        live run off between its Klaviyo writes and its audit record.
        """
        with self._run_lock:
            self.audit.close()
            self._prefs.close()
            close = getattr(self._writer, "close", None)
            if callable(close):
                close()

    # Store lookups ----------------------------------------------------------

    @property
    def catalog_by_sku(self) -> dict[str, dict[str, Any]]:
        """Each catalog row as a dict, keyed by SKU. Treat it as read-only: it's shared."""
        return self._catalog_by_sku.get()

    def _build_catalog_by_sku(self) -> dict[str, dict[str, Any]]:
        return self.data.catalog.set_index("sku").to_dict("index")

    @property
    def on_hand(self) -> dict[str, float]:
        """Units on hand per SKU on the panel's last day (NaN when unknown)."""
        return self._on_hand.get()

    def _build_on_hand(self) -> dict[str, float]:
        latest = self.data.panel.sort_values("date").groupby("sku").tail(1)
        return dict(zip(latest["sku"], latest["on_hand"].astype(float), strict=True))

    @property
    def products(self) -> dict[str, Product]:
        """Catalog entries in the shape flow emails need."""
        return self._products.get()

    def _build_products(self) -> dict[str, Product]:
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
    def audiences(self) -> Audiences:
        """Who each action would reach, as of the panel's last day."""
        return self._audiences.get()

    def _build_audiences(self) -> Audiences:
        # The analysis is as of the panel's last day too, whatever the signals.
        return Audiences(self.data.events, pd.Timestamp(self.data.panel["date"].max()))

    @property
    def live_enabled(self) -> bool:
        return self._writer is not None

    @property
    def analysis(self) -> StoreAnalysis:
        return self._analysis.get()

    def _build_analysis(self) -> StoreAnalysis:
        return analyze_store(self.data.panel, self.data.catalog, signals=self.active_signals)

    @property
    def backtest(self) -> BacktestResult:
        return self._backtest.get()

    # Forecast signals -------------------------------------------------------

    @property
    def _signals_key(self) -> str:
        return f"forecast_signals:{self.data.source}"

    def _build_recommendation(self) -> tuple[list[SignalScore], tuple[str, ...]]:
        """Screen every signal, then pick the set by backtest. Runs once (up to ~15 backtests)."""
        scores = score_signals(self.data.panel, list(self.data.signals))
        return recommend(scores, self._error)

    def _error(self, keys: tuple[str, ...]) -> float:
        """Backtest error for ``keys``; NaN when there's too little history to score."""
        bt = self.evaluate(keys)
        return float("nan") if bt.errors.empty else float(bt.wmape().iloc[0]["radar"])

    @property
    def signal_scores(self) -> list[SignalScore]:
        return self._recommendation.get()[0]

    @property
    def recommended_signals(self) -> tuple[str, ...]:
        return self._recommendation.get()[1]

    @property
    def active_signals(self) -> tuple[str, ...]:
        """The merchant's saved choice, else our recommendation."""
        saved = self._prefs.get(self._signals_key)
        if saved is not None:
            chosen = tuple(k for k in saved if k in self.data.signals)
            if chosen:
                return chosen
        return self.recommended_signals or tuple(
            k for k in FORECAST_SIGNALS if k in self.data.signals
        )

    def _check_signals(self, keys: Sequence[str]) -> tuple[str, ...]:
        unknown = sorted(set(keys) - set(self.data.signals))
        if unknown:
            raise ValueError(f"Unknown signals: {', '.join(unknown)}")
        if not keys:
            raise ValueError("Choose at least one signal. Sales alone is already the baseline.")
        return tuple(sorted(set(keys)))

    def evaluate(self, keys: Sequence[str]) -> BacktestResult:
        """Backtest the forecast on ``keys``.

        Cached per selection, keeping the ``MAX_EVALUATIONS`` most recently used.
        Concurrent calls for one selection compute it once; calls for different
        selections don't wait for each other.
        """
        chosen = tuple(sorted(set(keys)))
        with self._evaluations_lock:
            if (hit := self._cached_evaluation(chosen)) is not None:
                return hit
            lock = self._evaluating.setdefault(chosen, threading.Lock())
        with lock:
            with self._evaluations_lock:
                if (hit := self._cached_evaluation(chosen)) is not None:
                    return hit  # computed while this call waited
            try:
                result = self._run_backtest(chosen)
                with self._evaluations_lock:
                    self._evaluations[chosen] = result
                    while len(self._evaluations) > MAX_EVALUATIONS:
                        self._evaluations.popitem(last=False)
            finally:
                # After storing, so a later call finds the result rather than a missing lock.
                with self._evaluations_lock:
                    self._evaluating.pop(chosen, None)
            return result

    def _cached_evaluation(self, chosen: tuple[str, ...]) -> BacktestResult | None:
        """The cached backtest for ``chosen``, marked as just used. Hold ``_evaluations_lock``."""
        hit = self._evaluations.get(chosen)
        if hit is not None:
            self._evaluations.move_to_end(chosen)
        return hit

    def _run_backtest(self, chosen: tuple[str, ...]) -> BacktestResult:
        groups = dict(zip(self.data.catalog["sku"], self.data.catalog["category"], strict=True))
        return run_backtest(
            self.data.panel, true_demand=self.data.true_demand, groups=groups, signals=chosen
        )

    def check_and_evaluate(self, keys: Sequence[str]) -> BacktestResult:
        return self.evaluate(self._check_signals(keys))

    def set_signals(self, keys: Sequence[str]) -> tuple[str, ...]:
        """Save the forecast signals and drop every result computed from the old ones."""
        chosen = self._check_signals(keys)
        self._prefs.set(self._signals_key, list(chosen))
        for cached in (self._analysis, self._briefs, self._backtest):
            cached.clear()
        return chosen

    @property
    def impact(self) -> pd.DataFrame:
        """Policy replay totals. Needs a simulated store, where true demand is known."""
        if self.data.true_demand is None:
            raise LookupError(
                "Policy replay runs on the demo store, where true demand is known. "
                "A live account only records what sold, not what shoppers wanted."
            )
        return self._impact.get()

    def _build_impact(self) -> pd.DataFrame:
        assert self.data.true_demand is not None
        return compare(SimulatedStore(self.data.panel, self.data.catalog, self.data.true_demand))

    @property
    def briefs(self) -> dict[str, ActionBrief]:
        """A plain-language brief per planned action, keyed by action key."""
        return self._briefs.get()

    def _build_briefs(self) -> dict[str, ActionBrief]:
        a = self.analysis
        audiences, products, info = self.audiences, self.products, self.catalog_by_sku
        on_hand = self.on_hand
        out: dict[str, ActionBrief] = {}
        for sku, acts in a.actions.items():
            lead = int(info[sku]["lead_time_days"]) if sku in info else 30
            why = why_for(a.decisions[sku], on_hand.get(sku, 0.0), lead)
            for x in acts:
                out[x.key] = brief_for(x, products, audiences, why)
        return out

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
            self.audiences,
            products=self.products,
            dry_run=dry_run,
        )
        with self._run_lock:
            return executor.execute_all([planned[k] for k in keys])
