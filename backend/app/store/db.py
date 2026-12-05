"""SQLite database connection and schema initialization."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    alpha REAL DEFAULT 2,
    beta REAL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_type_priors (
    type TEXT PRIMARY KEY,
    prior REAL NOT NULL,
    alpha REAL NOT NULL,
    beta REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS claims (
    id TEXT PRIMARY KEY,
    subject TEXT NOT NULL,
    predicate TEXT NOT NULL,
    object TEXT NOT NULL,
    scope_json TEXT NOT NULL,
    status TEXT NOT NULL,
    confidence REAL NOT NULL,
    half_life_days REAL,
    valid_from TEXT NOT NULL,
    valid_to TEXT,
    source_id TEXT NOT NULL REFERENCES sources(id),
    raw_text TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    last_confirmed_at TEXT NOT NULL,
    supersedes_id TEXT,
    embedding BLOB,
    version INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS claim_links (
    from_id TEXT NOT NULL,
    to_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    PRIMARY KEY (from_id, to_id, kind)
);

CREATE TABLE IF NOT EXISTS decisions (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    action TEXT NOT NULL,
    conflict_type TEXT,
    new_claim_id TEXT,
    old_claim_id TEXT,
    score_new REAL,
    score_old REAL,
    margin REAL,
    reason TEXT NOT NULL,
    resolved_by TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS review_queue (
    id TEXT PRIMARY KEY,
    decision_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    status TEXT DEFAULT 'OPEN',
    suggested_action TEXT NOT NULL,
    resolution TEXT,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS predicates (
    name TEXT PRIMARY KEY,
    cardinality TEXT NOT NULL,
    half_life_days REAL
);

CREATE INDEX IF NOT EXISTS idx_claims_subject_predicate
    ON claims (subject, predicate);
CREATE INDEX IF NOT EXISTS idx_claims_status
    ON claims (status);
CREATE INDEX IF NOT EXISTS idx_decisions_created_at
    ON decisions (created_at);
CREATE INDEX IF NOT EXISTS idx_review_queue_status
    ON review_queue (status);
"""


class Database:
    """Thin SQLite wrapper managing connections and schema setup."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a transactional SQLite connection."""
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        """Create all tables and indexes if they do not exist."""
        with self.connection() as conn:
            conn.executescript(SCHEMA_SQL)

    def list_tables(self) -> list[str]:
        """Return all user table names present in SQLite."""
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            return [str(row["name"]) for row in rows]
