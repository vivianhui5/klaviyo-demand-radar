"""Append-only log of every action run, backed by SQLite.

It doubles as the idempotency check: an action key that already succeeded
for real is never sent to Klaviyo again.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS action_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    action_key  TEXT    NOT NULL,
    kind        TEXT    NOT NULL,
    sku         TEXT    NOT NULL,
    status      TEXT    NOT NULL CHECK (status IN ('succeeded', 'failed', 'skipped')),
    dry_run     INTEGER NOT NULL,
    steps       TEXT    NOT NULL,
    error       TEXT,
    created_at  TEXT    NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_live_success
    ON action_runs (action_key) WHERE status = 'succeeded' AND dry_run = 0;
CREATE INDEX IF NOT EXISTS runs_by_sku ON action_runs (sku, created_at);
-- Suggestions the merchant set aside. Keyed by kind and product, not the
-- dated action key, so a skip holds until the suggestion itself changes.
CREATE TABLE IF NOT EXISTS skipped_actions (
    kind        TEXT NOT NULL,
    sku         TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    PRIMARY KEY (kind, sku)
);
"""


@dataclass(frozen=True)
class RunRecord:
    id: int
    action_key: str
    kind: str
    sku: str
    status: str
    dry_run: bool
    steps: list[dict[str, Any]]
    error: str | None
    created_at: str


class AuditLog:
    """One connection shared by every request thread.

    sqlite3 connections aren't safe for concurrent use, so every access holds
    ``_lock``, as ``Preferences`` and ``TokenStore`` do.
    """

    def __init__(self, path: str | Path = ":memory:") -> None:
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SCHEMA)

    def clear(self) -> int:
        """Forget every run and skip, so each suggestion is back to review. Returns runs removed.

        Only the local log: anything a run already changed in Klaviyo stays.
        """
        with self._lock, self._db:
            runs = self._db.execute("DELETE FROM action_runs").rowcount
            self._db.execute("DELETE FROM skipped_actions")
        return runs

    def succeeded(self, action_key: str) -> bool:
        with self._lock:
            row = self._db.execute(
                "SELECT 1 FROM action_runs WHERE action_key = ? AND status = 'succeeded' "
                "AND dry_run = 0",
                (action_key,),
            ).fetchone()
        return row is not None

    def record(
        self,
        *,
        action_key: str,
        kind: str,
        sku: str,
        status: str,
        dry_run: bool,
        steps: list[dict[str, Any]],
        error: str | None = None,
    ) -> int:
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT INTO action_runs "
                "(action_key, kind, sku, status, dry_run, steps, error, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    action_key,
                    kind,
                    sku,
                    status,
                    int(dry_run),
                    json.dumps(steps, default=str),
                    error,
                    datetime.now(UTC).isoformat(timespec="seconds"),
                ),
            )
        return int(cur.lastrowid)

    def history(self, sku: str | None = None, limit: int = 100) -> list[RunRecord]:
        query = "SELECT * FROM action_runs"
        args: tuple = ()
        if sku is not None:
            query += " WHERE sku = ?"
            args = (sku,)
        query += " ORDER BY id DESC LIMIT ?"
        with self._lock:
            rows = self._db.execute(query, (*args, limit)).fetchall()
        return [
            RunRecord(
                id=r["id"],
                action_key=r["action_key"],
                kind=r["kind"],
                sku=r["sku"],
                status=r["status"],
                dry_run=bool(r["dry_run"]),
                steps=json.loads(r["steps"]),
                error=r["error"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def last_statuses(self) -> dict[str, tuple[str, bool]]:
        """``(status, dry_run)`` of each action key's latest run, however old.

        Reads three columns of one row per key, so it stays cheap as the log
        grows and never parses step details.
        """
        with self._lock:
            rows = self._db.execute(
                "SELECT action_key, status, dry_run FROM action_runs "
                "WHERE id IN (SELECT MAX(id) FROM action_runs GROUP BY action_key)"
            ).fetchall()
        return {r["action_key"]: (r["status"], bool(r["dry_run"])) for r in rows}

    def skip(self, kind: str, sku: str) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT OR IGNORE INTO skipped_actions (kind, sku, created_at) VALUES (?, ?, ?)",
                (kind, sku, datetime.now(UTC).isoformat(timespec="seconds")),
            )

    def restore(self, kind: str, sku: str) -> None:
        with self._lock, self._db:
            self._db.execute("DELETE FROM skipped_actions WHERE kind = ? AND sku = ?", (kind, sku))

    def skipped(self) -> dict[tuple[str, str], str]:
        """``(kind, sku)`` of every skipped suggestion, with when it was skipped."""
        with self._lock:
            rows = self._db.execute("SELECT kind, sku, created_at FROM skipped_actions").fetchall()
        return {(r["kind"], r["sku"]): r["created_at"] for r in rows}

    def close(self) -> None:
        with self._lock:
            self._db.close()
