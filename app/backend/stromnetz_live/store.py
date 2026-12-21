"""SQLite-Speicher für den letzten guten Stand je Quelle."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS source_state (
    source TEXT PRIMARY KEY,
    payload_json TEXT NOT NULL DEFAULT '{}',
    updated_unix REAL,
    last_attempt_unix REAL,
    ok INTEGER NOT NULL DEFAULT 0,
    error TEXT
);
"""


class Store:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.path), timeout=20.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=20000")
            yield conn
        finally:
            conn.close()

    def init_schema(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA)
            conn.commit()
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    def save_success(self, source: str, payload: Any, now: float) -> None:
        blob = json.dumps(payload if payload is not None else {}, ensure_ascii=False)
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO source_state (source, payload_json, updated_unix, last_attempt_unix, ok, error)
                VALUES (?, ?, ?, ?, 1, NULL)
                ON CONFLICT(source) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_unix = excluded.updated_unix,
                    last_attempt_unix = excluded.last_attempt_unix,
                    ok = 1,
                    error = NULL
                """,
                (source, blob, float(now), float(now)),
            )
            conn.commit()

    def save_failure(self, source: str, error: str, now: float) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO source_state (source, payload_json, updated_unix, last_attempt_unix, ok, error)
                VALUES (?, '{}', NULL, ?, 0, ?)
                ON CONFLICT(source) DO UPDATE SET
                    last_attempt_unix = excluded.last_attempt_unix,
                    ok = 0,
                    error = excluded.error
                """,
                (source, float(now), error[:1000]),
            )
            conn.commit()

    def _row_to_record(self, row: sqlite3.Row) -> dict[str, Any]:
        try:
            payload = json.loads(row["payload_json"] or "{}")
        except (TypeError, ValueError):
            payload = {}
        return {
            "source": row["source"],
            "payload": payload,
            "updated_unix": row["updated_unix"],
            "last_attempt_unix": row["last_attempt_unix"],
            "ok": bool(row["ok"]),
            "error": row["error"],
        }

    def get(self, source: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM source_state WHERE source = ?", (source,)
            ).fetchone()
        return self._row_to_record(row) if row else None

    def get_all(self) -> dict[str, dict[str, Any]]:
        try:
            with self.connect() as conn:
                rows = conn.execute("SELECT * FROM source_state").fetchall()
        except sqlite3.Error:
            return {}
        return {row["source"]: self._row_to_record(row) for row in rows}
