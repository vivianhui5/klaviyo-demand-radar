"""Keep ingested Klaviyo events on disk so a restart only fetches what's new.

Reading six months of events takes minutes because Klaviyo serves them a page
at a time. The cache stores the mapped event rows with the window they cover;
the next load fetches only the days before or after that window, plus a short
overlap at the recent end for events that arrive late.

Klaviyo's events are append-mostly, but anything written with an older
timestamp (a backfill) lands inside the cached window and isn't seen until the
cache is cleared, which ``seed`` does after writing.

Files are gzipped CSV rather than pickle, so loading one never runs code. There
is one per metric, named from its account-unique metric id and its mapping, so
two accounts never share a cache and adding a metric fetches only that one.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

from demand_radar.data.klaviyo_ingest import (
    DEFAULT_MAPPINGS,
    IngestReport,
    SignalMapping,
    Window,
    concat_events,
    fetch_windows,
)
from demand_radar.data.panel import EVENT_COLUMNS
from demand_radar.klaviyo import KlaviyoClient

CACHE_VERSION = 1
LATE_EVENT_OVERLAP = timedelta(days=1)


@dataclass
class CacheReport:
    cached_rows: int = 0
    fetched: IngestReport | None = None

    @property
    def hit(self) -> bool:
        return self.cached_rows > 0


def cache_key(metric_ids: dict[str, str], mappings: Iterable[SignalMapping]) -> str:
    """Identify an account and mapping set without touching credentials.

    Metric ids are unique per account, and a change to the mappings changes
    which rows were kept, so either one starts a fresh cache.
    """
    mappings = tuple(mappings)
    ids = sorted((m.metric, metric_ids.get(m.metric, "")) for m in mappings)
    raw = json.dumps([CACHE_VERSION, ids, [repr(m) for m in mappings]])
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(UTC)


def _timestamps(frame: pd.DataFrame) -> pd.Series:
    return pd.to_datetime(frame["timestamp"], utc=True, format="ISO8601")


class EventCache:
    def __init__(self, directory: str | Path, overlap: timedelta = LATE_EVENT_OVERLAP) -> None:
        self.directory = Path(directory)
        self.overlap = overlap

    def _paths(self, key: str) -> tuple[Path, Path]:
        return self.directory / f"events-{key}.csv.gz", self.directory / f"events-{key}.json"

    def _read(self, key: str) -> tuple[pd.DataFrame, datetime, datetime] | None:
        data_path, meta_path = self._paths(key)
        try:
            meta = json.loads(meta_path.read_text())
            frame = pd.read_csv(data_path, dtype={"profile_id": str, "sku": str})
        except (OSError, ValueError):
            return None
        if meta.get("version") != CACHE_VERSION or list(frame.columns) != list(EVENT_COLUMNS):
            return None
        return frame, _parse(meta["since"]), _parse(meta["until"])

    def _write(self, key: str, frame: pd.DataFrame, since: datetime, until: datetime) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        data_path, meta_path = self._paths(key)
        # Write beside the target and rename, so a crash never leaves half a file.
        tmp_data = data_path.with_suffix(".tmp")
        frame.to_csv(tmp_data, index=False, compression="gzip")
        os.replace(tmp_data, data_path)
        meta = {"version": CACHE_VERSION, "since": since.isoformat(), "until": until.isoformat()}
        tmp_meta = meta_path.with_suffix(".tmp")
        tmp_meta.write_text(json.dumps(meta))
        os.replace(tmp_meta, meta_path)

    def clear(self) -> int:
        """Delete every cached account. Returns the number of files removed."""
        removed = 0
        for path in self.directory.glob("events-*"):
            path.unlink(missing_ok=True)
            removed += 1
        return removed

    def load(
        self,
        client: KlaviyoClient,
        *,
        since: datetime,
        until: datetime,
        mappings: Iterable[SignalMapping] = DEFAULT_MAPPINGS,
        metric_ids: dict[str, str] | None = None,
    ) -> tuple[pd.DataFrame, CacheReport]:
        """Events in ``[since, until)``, fetching only what the cache lacks.

        Each metric is cached on its own, so adding a metric to the forecast
        reads just that metric, not the whole account again.
        """
        metric_ids = metric_ids if metric_ids is not None else client.metric_ids_by_name()
        report = CacheReport()
        missing = [m.metric for m in mappings if m.metric not in metric_ids]
        plans = [
            self._plan(m, metric_ids, since, until) for m in mappings if m.metric in metric_ids
        ]
        # Fetch every metric's missing windows together, so they share one worker pool.
        windows = [w for plan in plans for w in plan.windows]
        fetched, report.fetched = fetch_windows(client, windows, metric_ids=metric_ids)
        report.fetched.missing_metrics = missing
        frames, pos = [], 0
        for plan in plans:
            new = fetched[pos : pos + len(plan.windows)]
            pos += len(plan.windows)
            report.cached_rows += len(plan.kept)
            # Earlier window, cached rows, then the recent window: time order.
            parts = [*new[: plan.kept_at], plan.kept, *new[plan.kept_at :]]
            frame = concat_events(parts)
            self._write(plan.key, frame, since, until)
            frames.append(frame)
        return concat_events(frames), report

    def _plan(
        self, mapping: SignalMapping, metric_ids: dict[str, str], since: datetime, until: datetime
    ) -> _Plan:
        """What one metric's cache already covers in ``[since, until)`` and what to fetch."""
        key = cache_key(metric_ids, [mapping])
        cached = self._read(key)
        if cached is None or cached[2] <= since or cached[1] >= until:
            return _Plan(key, [(mapping, since, until)], _empty(), 0)
        old, old_since, old_until = cached
        refetch_from = max(old_until - self.overlap, old_since, since)
        stamps = _timestamps(old)
        kept = old[(stamps >= since) & (stamps < refetch_from)]
        before = [(mapping, since, old_since)] if since < old_since else []
        return _Plan(key, [*before, (mapping, refetch_from, until)], kept, len(before))


@dataclass
class _Plan:
    key: str
    windows: list[Window]  # to fetch, oldest first
    kept: pd.DataFrame  # cached rows still inside the window
    kept_at: int  # how many windows come before the cached rows


def _empty() -> pd.DataFrame:
    return pd.DataFrame(columns=list(EVENT_COLUMNS))
