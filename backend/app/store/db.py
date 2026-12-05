"""SQLite database connection and schema initialization."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

# SQLite busy timeout protocol constant (seconds).
_SQLITE_BUSY_TIMEOUT_SECONDS = 30.0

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
    version INTEGER DEFAULT 1,
    needs_recheck INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS claim_links (
    from_id TEXT NOT NULL,
    to_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    PRIMARY KEY (from_id, to_id, kind)
);

CREATE TABLE IF NOT EXISTS claim_provenance (
    claim_id TEXT NOT NULL REFERENCES claims(id),
    source_id TEXT NOT NULL REFERENCES sources(id),
    raw_text TEXT NOT NULL,
    observed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS entity_aliases (
    alias TEXT PRIMARY KEY,
    canonical_name TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decisions (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    action TEXT NOT NULL,
    conflict_type TEXT,
    new_claim_id TEXT,
    old_claim_id TEXT,
    source_id TEXT,
    score_new REAL,
    score_old REAL,
    margin REAL,
    reason TEXT NOT NULL,
    diff_json TEXT,
    resolved_by TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS review_queue (
    id TEXT PRIMARY KEY,
    decision_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    status TEXT DEFAULT 'OPEN',
    suggested_action TEXT NOT NULL,
    resolution TEXT,
    resolved_at TEXT,
    target_claim_id TEXT,
    reason TEXT
);

CREATE TABLE IF NOT EXISTS predicates (
    name TEXT PRIMARY KEY,
    cardinality TEXT NOT NULL,
    half_life_days REAL,
    volatility TEXT DEFAULT 'medium',
    auto_added INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS trust_events (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES sources(id),
    claim_id TEXT,
    outcome TEXT NOT NULL,
    alpha_before REAL NOT NULL,
    alpha_after REAL NOT NULL,
    beta_before REAL NOT NULL,
    beta_after REAL NOT NULL,
    trust_before REAL NOT NULL,
    trust_after REAL NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL
);
"""

INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_claims_subject_predicate
    ON claims (subject, predicate);
CREATE INDEX IF NOT EXISTS idx_claims_status
    ON claims (status);
CREATE INDEX IF NOT EXISTS idx_decisions_created_at
    ON decisions (created_at);
CREATE INDEX IF NOT EXISTS idx_decisions_action
    ON decisions (action);
CREATE INDEX IF NOT EXISTS idx_decisions_source_id
    ON decisions (source_id);
CREATE INDEX IF NOT EXISTS idx_review_queue_status
    ON review_queue (status);
CREATE INDEX IF NOT EXISTS idx_claim_provenance_claim_id
    ON claim_provenance (claim_id);
CREATE INDEX IF NOT EXISTS idx_trust_events_source_id
    ON trust_events (source_id, created_at);
"""

# Column additions for seamless upgrades from Phase 0 SQLite files.
_COLUMN_MIGRATIONS: list[tuple[str, str, str]] = [
    ("claims", "needs_recheck", "INTEGER DEFAULT 0"),
    ("decisions", "source_id", "TEXT"),
    ("decisions", "diff_json", "TEXT"),
    ("predicates", "volatility", "TEXT DEFAULT 'medium'"),
    ("predicates", "auto_added", "INTEGER DEFAULT 0"),
    ("review_queue", "target_claim_id", "TEXT"),
    ("review_queue", "reason", "TEXT"),
]


class Database:
    """Thin SQLite wrapper managing connections and schema setup."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=_SQLITE_BUSY_TIMEOUT_SECONDS)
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
        """Create all tables and indexes if they do not exist, migrating columns safely."""
        with self.connection() as conn:
            conn.executescript(SCHEMA_SQL)
            for table, column, col_def in _COLUMN_MIGRATIONS:
                existing = {
                    str(row["name"])
                    for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
                }
                if column not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")
            conn.executescript(INDEX_SQL)

    def list_tables(self) -> list[str]:
        """Return all user table names present in SQLite."""
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            return [str(row["name"]) for row in rows]
