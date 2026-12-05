"""Typed repository classes over SQLite (no ORM)."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from app.store.db import Database
from app.store.models import (
    Claim,
    ClaimLink,
    ClaimStatus,
    Decision,
    LinkKind,
    Predicate,
    ReviewItem,
    ReviewStatus,
    Source,
    SourceType,
    SourceTypePrior,
    utc_now_iso,
)
from app.store.seeds import SOURCE_TYPE_PRIORS, seed_defaults


def _row_to_source(row: sqlite3.Row) -> Source:
    return Source(
        id=row["id"],
        name=row["name"],
        type=row["type"],
        alpha=row["alpha"],
        beta=row["beta"],
        created_at=row["created_at"],
    )


def _row_to_claim(row: sqlite3.Row) -> Claim:
    return Claim(
        id=row["id"],
        subject=row["subject"],
        predicate=row["predicate"],
        object=row["object"],
        scope=json.loads(row["scope_json"]) if row["scope_json"] else {},
        status=row["status"],
        confidence=row["confidence"],
        half_life_days=row["half_life_days"],
        valid_from=row["valid_from"],
        valid_to=row["valid_to"],
        source_id=row["source_id"],
        raw_text=row["raw_text"],
        observed_at=row["observed_at"],
        last_confirmed_at=row["last_confirmed_at"],
        supersedes_id=row["supersedes_id"],
        embedding=bytes(row["embedding"]) if row["embedding"] is not None else None,
        version=row["version"],
    )


def _row_to_link(row: sqlite3.Row) -> ClaimLink:
    return ClaimLink(from_id=row["from_id"], to_id=row["to_id"], kind=row["kind"])


def _row_to_decision(row: sqlite3.Row) -> Decision:
    return Decision(
        id=row["id"],
        created_at=row["created_at"],
        action=row["action"],
        conflict_type=row["conflict_type"] or "NONE",
        new_claim_id=row["new_claim_id"],
        old_claim_id=row["old_claim_id"],
        score_new=row["score_new"],
        score_old=row["score_old"],
        margin=row["margin"],
        reason=row["reason"],
        resolved_by=row["resolved_by"],
    )


def _row_to_review(row: sqlite3.Row) -> ReviewItem:
    return ReviewItem(
        id=row["id"],
        decision_id=row["decision_id"],
        kind=row["kind"],
        status=row["status"],
        suggested_action=row["suggested_action"],
        resolution=row["resolution"],
        resolved_at=row["resolved_at"],
    )


def _row_to_predicate(row: sqlite3.Row) -> Predicate:
    return Predicate(
        name=row["name"],
        cardinality=row["cardinality"],
        half_life_days=row["half_life_days"],
    )


class SourceRepository:
    """Repository for provenance sources and their Beta trust priors."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def get_prior(self, source_type: SourceType) -> SourceTypePrior:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT type, prior, alpha, beta FROM source_type_priors WHERE type = ?",
                (source_type,),
            ).fetchone()
        if row is not None:
            return SourceTypePrior(
                type=row["type"],
                prior=row["prior"],
                alpha=row["alpha"],
                beta=row["beta"],
            )
        return SOURCE_TYPE_PRIORS[source_type]

    def list_priors(self) -> list[SourceTypePrior]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT type, prior, alpha, beta FROM source_type_priors ORDER BY prior DESC"
            ).fetchall()
        return [
            SourceTypePrior(
                type=r["type"], prior=r["prior"], alpha=r["alpha"], beta=r["beta"]
            )
            for r in rows
        ]

    def create(self, source: Source) -> Source:
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO sources (id, name, type, alpha, beta, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    source.id,
                    source.name,
                    source.type,
                    source.alpha,
                    source.beta,
                    source.created_at,
                ),
            )
        return source

    def get(self, source_id: str) -> Source | None:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM sources WHERE id = ?", (source_id,)
            ).fetchone()
        return _row_to_source(row) if row is not None else None

    def get_by_name(self, name: str) -> Source | None:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM sources WHERE name = ?", (name,)
            ).fetchone()
        return _row_to_source(row) if row is not None else None

    def get_or_create(self, name: str, source_type: SourceType = "agent") -> Source:
        existing = self.get_by_name(name)
        if existing is not None:
            return existing
        prior = self.get_prior(source_type)
        source = Source(
            id=name,
            name=name,
            type=source_type,
            alpha=prior.alpha,
            beta=prior.beta,
            created_at=utc_now_iso(),
        )
        return self.create(source)

    def update_trust_params(self, source_id: str, alpha: float, beta: float) -> Source | None:
        with self.db.connection() as conn:
            conn.execute(
                "UPDATE sources SET alpha = ?, beta = ? WHERE id = ?",
                (alpha, beta, source_id),
            )
        return self.get(source_id)

    def list_all(self) -> list[Source]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM sources ORDER BY created_at ASC"
            ).fetchall()
        return [_row_to_source(r) for r in rows]


class ClaimRepository:
    """Append-and-version repository for claims. Claims are never deleted."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def create(self, claim: Claim) -> Claim:
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO claims (
                    id, subject, predicate, object, scope_json, status,
                    confidence, half_life_days, valid_from, valid_to,
                    source_id, raw_text, observed_at, last_confirmed_at,
                    supersedes_id, embedding, version
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    claim.id,
                    claim.subject,
                    claim.predicate,
                    claim.object,
                    json.dumps(claim.scope, sort_keys=True),
                    claim.status,
                    claim.confidence,
                    claim.half_life_days,
                    claim.valid_from,
                    claim.valid_to,
                    claim.source_id,
                    claim.raw_text,
                    claim.observed_at,
                    claim.last_confirmed_at,
                    claim.supersedes_id,
                    claim.embedding,
                    claim.version,
                ),
            )
        return claim

    def get(self, claim_id: str) -> Claim | None:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM claims WHERE id = ?", (claim_id,)
            ).fetchone()
        return _row_to_claim(row) if row is not None else None

    def list_all(
        self,
        *,
        status: ClaimStatus | None = None,
        subject: str | None = None,
        predicate: str | None = None,
    ) -> list[Claim]:
        clauses: list[str] = []
        params: list[Any] = []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if subject is not None:
            clauses.append("subject = ?")
            params.append(subject)
        if predicate is not None:
            clauses.append("predicate = ?")
            params.append(predicate)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.db.connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM claims {where} ORDER BY observed_at ASC, id ASC",
                params,
            ).fetchall()
        return [_row_to_claim(r) for r in rows]

    def update_status(
        self,
        claim_id: str,
        status: ClaimStatus,
        *,
        valid_to: str | None = None,
    ) -> Claim | None:
        with self.db.connection() as conn:
            if valid_to is not None:
                conn.execute(
                    "UPDATE claims SET status = ?, valid_to = ? WHERE id = ?",
                    (status, valid_to, claim_id),
                )
            else:
                conn.execute(
                    "UPDATE claims SET status = ? WHERE id = ?",
                    (status, claim_id),
                )
        return self.get(claim_id)

    def update_confidence(
        self,
        claim_id: str,
        confidence: float,
        last_confirmed_at: str | None = None,
    ) -> Claim | None:
        confirmed = last_confirmed_at or utc_now_iso()
        with self.db.connection() as conn:
            conn.execute(
                "UPDATE claims SET confidence = ?, last_confirmed_at = ? WHERE id = ?",
                (confidence, confirmed, claim_id),
            )
        return self.get(claim_id)


class ClaimLinkRepository:
    """Repository for directed edges between claims."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def upsert(self, link: ClaimLink) -> ClaimLink:
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO claim_links (from_id, to_id, kind)
                VALUES (?, ?, ?)
                """,
                (link.from_id, link.to_id, link.kind),
            )
        return link

    def list_all(self, *, kind: LinkKind | None = None) -> list[ClaimLink]:
        with self.db.connection() as conn:
            if kind is not None:
                rows = conn.execute(
                    "SELECT * FROM claim_links WHERE kind = ?", (kind,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM claim_links").fetchall()
        return [_row_to_link(r) for r in rows]

    def list_for_claim(self, claim_id: str) -> list[ClaimLink]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM claim_links WHERE from_id = ? OR to_id = ?",
                (claim_id, claim_id),
            ).fetchall()
        return [_row_to_link(r) for r in rows]


class DecisionRepository:
    """Append-only audit trail repository for memory decisions."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def create(self, decision: Decision) -> Decision:
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO decisions (
                    id, created_at, action, conflict_type, new_claim_id,
                    old_claim_id, score_new, score_old, margin, reason, resolved_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    decision.id,
                    decision.created_at,
                    decision.action,
                    decision.conflict_type,
                    decision.new_claim_id,
                    decision.old_claim_id,
                    decision.score_new,
                    decision.score_old,
                    decision.margin,
                    decision.reason,
                    decision.resolved_by,
                ),
            )
        return decision

    def get(self, decision_id: str) -> Decision | None:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM decisions WHERE id = ?", (decision_id,)
            ).fetchone()
        return _row_to_decision(row) if row is not None else None

    def list_all(
        self,
        *,
        action: str | None = None,
        limit: int = 200,
    ) -> list[Decision]:
        with self.db.connection() as conn:
            if action is not None:
                rows = conn.execute(
                    "SELECT * FROM decisions WHERE action = ? ORDER BY created_at DESC LIMIT ?",
                    (action, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM decisions ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [_row_to_decision(r) for r in rows]


class ReviewQueueRepository:
    """Repository for human-in-the-loop review items."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def create(self, item: ReviewItem) -> ReviewItem:
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO review_queue (
                    id, decision_id, kind, status, suggested_action, resolution, resolved_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.id,
                    item.decision_id,
                    item.kind,
                    item.status,
                    item.suggested_action,
                    item.resolution,
                    item.resolved_at,
                ),
            )
        return item

    def get(self, item_id: str) -> ReviewItem | None:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM review_queue WHERE id = ?", (item_id,)
            ).fetchone()
        return _row_to_review(row) if row is not None else None

    def list_all(self, *, status: ReviewStatus | None = None) -> list[ReviewItem]:
        with self.db.connection() as conn:
            if status is not None:
                rows = conn.execute(
                    "SELECT * FROM review_queue WHERE status = ? ORDER BY id ASC",
                    (status,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM review_queue ORDER BY id ASC"
                ).fetchall()
        return [_row_to_review(r) for r in rows]

    def resolve(self, item_id: str, resolution: str) -> ReviewItem | None:
        resolved_at = utc_now_iso()
        with self.db.connection() as conn:
            conn.execute(
                """
                UPDATE review_queue
                SET status = 'RESOLVED', resolution = ?, resolved_at = ?
                WHERE id = ?
                """,
                (resolution, resolved_at, item_id),
            )
        return self.get(item_id)


class PredicateRepository:
    """Repository for the predicate cardinality and decay registry."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def upsert(self, predicate: Predicate) -> Predicate:
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO predicates (name, cardinality, half_life_days)
                VALUES (?, ?, ?)
                """,
                (predicate.name, predicate.cardinality, predicate.half_life_days),
            )
        return predicate

    def get(self, name: str) -> Predicate | None:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM predicates WHERE name = ?", (name,)
            ).fetchone()
        return _row_to_predicate(row) if row is not None else None

    def list_all(self) -> list[Predicate]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM predicates ORDER BY name ASC"
            ).fetchall()
        return [_row_to_predicate(r) for r in rows]


class Store:
    """Facade combining the SQLite database and all typed repositories."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.sources = SourceRepository(db)
        self.claims = ClaimRepository(db)
        self.links = ClaimLinkRepository(db)
        self.decisions = DecisionRepository(db)
        self.reviews = ReviewQueueRepository(db)
        self.predicates = PredicateRepository(db)

    def initialize(self) -> None:
        """Create schema and seed predicate registry and source type priors."""
        self.db.init_schema()
        seed_defaults(self.db)

    def reset_demo_state(self) -> None:
        """Clear runtime tables for demo reset while keeping seeded registries."""
        with self.db.connection() as conn:
            conn.execute("DELETE FROM review_queue")
            conn.execute("DELETE FROM decisions")
            conn.execute("DELETE FROM claim_links")
            conn.execute("DELETE FROM claims")
            conn.execute("DELETE FROM sources")
        seed_defaults(self.db)
