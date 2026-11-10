"""The SQLite index. WAL mode, one connection per process, all writes serialized by a lock."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents (
  id TEXT PRIMARY KEY, title TEXT, start TEXT, end TEXT, service TEXT, split TEXT,
  summary TEXT, cause TEXT
);
CREATE TABLE IF NOT EXISTS decision_points (
  id TEXT PRIMARY KEY, incident_id TEXT, type TEXT, seq INTEGER, cutoff TEXT, decided_at TEXT,
  team_action TEXT, team_target TEXT, also_acceptable TEXT, planted_item INTEGER,
  judge_skip INTEGER DEFAULT 0, skip_reason TEXT
);
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, agent TEXT, adapter TEXT, incident_id TEXT, condition TEXT,
  cards_key TEXT, created_at TEXT, status TEXT
);
CREATE TABLE IF NOT EXISTS agent_decisions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, dp_id TEXT, agent TEXT, condition TEXT,
  attempt INTEGER, final INTEGER, action TEXT, target TEXT, rationale TEXT, evidence TEXT,
  confidence REAL, rules_applied TEXT, tool_calls TEXT, cache_key TEXT, computed_at TEXT,
  adapter TEXT
);
CREATE TABLE IF NOT EXISTS verdicts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, decision_id INTEGER, run_id TEXT, dp_id TEXT,
  verdict TEXT, reason TEXT, likely_cause TEXT, judged_by TEXT, computed_at TEXT
);
CREATE TABLE IF NOT EXISTS cards (
  id TEXT PRIMARY KEY, statement TEXT, reason TEXT, reason_source TEXT, kind TEXT,
  suggested_kind TEXT, scope TEXT, origin TEXT, status TEXT, owner TEXT, confirmed_at TEXT,
  check_json TEXT, draft_check TEXT, original TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS card_evidence (
  id INTEGER PRIMARY KEY AUTOINCREMENT, card_id TEXT, incident_id TEXT, dp_id TEXT,
  source TEXT, quote TEXT
);
CREATE TABLE IF NOT EXISTS single_observations (
  id TEXT PRIMARY KEY, incident_id TEXT, dp_id TEXT, statement TEXT, reason TEXT,
  evidence TEXT, agents TEXT, team TEXT, card_id TEXT
);
CREATE TABLE IF NOT EXISTS limit_blocks (
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, dp_id TEXT, agent TEXT, condition TEXT,
  card_id TEXT, action TEXT, target TEXT, attempt INTEGER, created_at TEXT
);
CREATE TABLE IF NOT EXISTS scores (
  agent TEXT, condition TEXT, split TEXT, dp_type TEXT, n INTEGER, points REAL, rate REAL,
  computed_at TEXT, PRIMARY KEY (agent, condition, split, dp_type)
);
CREATE TABLE IF NOT EXISTS usage (
  id INTEGER PRIMARY KEY CHECK (id = 1), calls INTEGER, input_tokens INTEGER,
  output_tokens INTEGER, cache_hits INTEGER
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE INDEX IF NOT EXISTS ix_dec_run ON agent_decisions(run_id);
CREATE INDEX IF NOT EXISTS ix_ver_run ON verdicts(run_id);
INSERT OR IGNORE INTO usage (id, calls, input_tokens, output_tokens, cache_hits) VALUES (1, 0, 0, 0, 0);
"""


class Index:
    def __init__(self, path: Path | None = None):
        self.path = Path(path or config.db_path())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False, timeout=30, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA busy_timeout=30000")
        self.lock = threading.RLock()
        with self.lock:
            self.conn.executescript(SCHEMA)

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        with self.lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield self.conn
                self.conn.execute("COMMIT")
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise

    def execute(self, sql: str, params: tuple | list = ()) -> sqlite3.Cursor:
        with self.lock:
            return self.conn.execute(sql, params)

    def all(self, sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def one(self, sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
        with self.lock:
            row = self.conn.execute(sql, params).fetchone()
            return dict(row) if row else None

    def get_meta(self, key: str, default: Any = None) -> Any:
        row = self.one("SELECT value FROM meta WHERE key=?", (key,))
        return json.loads(row["value"]) if row else default

    def set_meta(self, key: str, value: Any) -> None:
        self.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, json.dumps(value)))


_index: Index | None = None
_index_lock = threading.Lock()


def get_index() -> Index:
    global _index
    with _index_lock:
        if _index is None or _index.path != config.db_path():
            _index = Index()
        return _index


def set_index(index: Index | None) -> None:
    """Tests point the engine at a temporary index."""
    global _index
    _index = index
