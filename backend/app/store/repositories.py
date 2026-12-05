"""Typed repository classes over SQLite (no ORM)."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from app.config import EngineConfig
from app.store.db import Database
from app.store.models import (
    Action,
    Cardinality,
    Claim,
    ClaimLink,
    ClaimProvenance,
    ConflictType,
    Decision,
    EntityAlias,
    FeedbackOutcome,
    LinkKind,
    Predicate,
    ResolvedBy,
    ReviewItem,
    ReviewKind,
    ReviewStatus,
    Source,
    SourceType,
    SourceTypePrior,
    Status,
    TrustEvent,
    Volatility,
    utc_now_iso,
)
from app.store.seeds import build_source_type_priors, seed_defaults


def _row_to_source(row: sqlite3.Row) -> Source:
    return Source(
        id=row["id"],
        name=row["name"],
        type=SourceType(row["type"]),
        alpha=row["alpha"],
        beta=row["beta"],
        created_at=row["created_at"],
    )


def _row_to_claim(row: sqlite3.Row) -> Claim:
    keys = row.keys()
    return Claim(
        id=row["id"],
        subject=row["subject"],
        predicate=row["predicate"],
        object=row["object"],
        scope=json.loads(row["scope_json"]) if row["scope_json"] else {},
        status=Status(row["status"]),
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
        needs_recheck=bool(row["needs_recheck"]) if "needs_recheck" in keys else False,
    )


def _row_to_link(row: sqlite3.Row) -> ClaimLink:
    return ClaimLink(
        from_id=row["from_id"],
        to_id=row["to_id"],
        kind=LinkKind(row["kind"]),
    )


def _row_to_decision(row: sqlite3.Row) -> Decision:
    keys = row.keys()
    raw_diff = row["diff_json"] if "diff_json" in keys else None
    source_id = row["source_id"] if "source_id" in keys else None
    conflict_raw = row["conflict_type"] or ConflictType.NONE.value
    return Decision(
        id=row["id"],
        created_at=row["created_at"],
        action=Action(row["action"]),
        conflict_type=ConflictType(conflict_raw),
        new_claim_id=row["new_claim_id"],
        old_claim_id=row["old_claim_id"],
        source_id=source_id,
        score_new=row["score_new"],
        score_old=row["score_old"],
        margin=row["margin"],
        reason=row["reason"],
        diff=json.loads(raw_diff) if raw_diff else None,
        resolved_by=ResolvedBy(row["resolved_by"]),
    )


def _row_to_review(row: sqlite3.Row) -> ReviewItem:
    keys = row.keys()
    return ReviewItem(
        id=row["id"],
        decision_id=row["decision_id"],
        kind=ReviewKind(row["kind"]),
        status=ReviewStatus(row["status"]),
        suggested_action=row["suggested_action"],
        resolution=row["resolution"],
        resolved_at=row["resolved_at"],
        target_claim_id=row["target_claim_id"] if "target_claim_id" in keys else None,
        reason=row["reason"] if "reason" in keys else None,
    )


def _row_to_predicate(row: sqlite3.Row) -> Predicate:
    keys = row.keys()
    volatility_raw = (
        row["volatility"]
        if "volatility" in keys and row["volatility"]
        else Volatility.MEDIUM.value
    )
    auto_added_raw = row["auto_added"] if "auto_added" in keys else 0
    return Predicate(
        name=row["name"],
        cardinality=Cardinality(row["cardinality"]),
        half_life_days=row["half_life_days"],
        volatility=Volatility(volatility_raw),
        auto_added=bool(auto_added_raw),
    )


def _row_to_alias(row: sqlite3.Row) -> EntityAlias:
    return EntityAlias(
        alias=row["alias"],
        canonical_name=row["canonical_name"],
        created_at=row["created_at"],
    )


def _row_to_provenance(row: sqlite3.Row) -> ClaimProvenance:
    return ClaimProvenance(
        claim_id=row["claim_id"],
        source_id=row["source_id"],
        raw_text=row["raw_text"],
        observed_at=row["observed_at"],
    )


def _row_to_trust_event(row: sqlite3.Row) -> TrustEvent:
    return TrustEvent(
        id=row["id"],
        source_id=row["source_id"],
        claim_id=row["claim_id"],
        outcome=FeedbackOutcome(row["outcome"]),
        alpha_before=row["alpha_before"],
        alpha_after=row["alpha_after"],
        beta_before=row["beta_before"],
        beta_after=row["beta_after"],
        trust_before=row["trust_before"],
        trust_after=row["trust_after"],
        note=row["note"],
        created_at=row["created_at"],
    )


class SourceRepository:
    """Repository for provenance sources and their Beta trust priors."""

    def __init__(self, db: Database, engine_cfg: EngineConfig | None = None) -> None:
        self.db = db
        self.engine_cfg = engine_cfg

    def get_prior(self, source_type: SourceType) -> SourceTypePrior:
        st = SourceType(source_type)
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT type, prior, alpha, beta FROM source_type_priors WHERE type = ?",
                (st.value,),
            ).fetchone()
        if row is not None:
            return SourceTypePrior(
                type=SourceType(row["type"]),
                prior=row["prior"],
                alpha=row["alpha"],
                beta=row["beta"],
            )
        return build_source_type_priors(self.engine_cfg)[st]

    def list_priors(self) -> list[SourceTypePrior]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT type, prior, alpha, beta FROM source_type_priors ORDER BY prior DESC"
            ).fetchall()
        return [
            SourceTypePrior(
                type=SourceType(r["type"]),
                prior=r["prior"],
                alpha=r["alpha"],
                beta=r["beta"],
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
                    source.type.value,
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

    def get_or_create(
        self, name: str, source_type: SourceType = SourceType.AGENT
    ) -> Source:
        existing = self.get_by_name(name)
        if existing is not None:
            return existing
        st = SourceType(source_type)
        prior = self.get_prior(st)
        source = Source(
            id=name,
            name=name,
            type=st,
            alpha=prior.alpha,
            beta=prior.beta,
            created_at=utc_now_iso(),
        )
        return self.create(source)

    def update_trust_params(
        self,
        source_id: str,
        alpha: float,
        beta: float,
        *,
        conn: sqlite3.Connection | None = None,
    ) -> Source | None:
        if conn is not None:
            conn.execute(
                "UPDATE sources SET alpha = ?, beta = ? WHERE id = ?",
                (alpha, beta, source_id),
            )
            row = conn.execute(
                "SELECT * FROM sources WHERE id = ?", (source_id,)
            ).fetchone()
            return _row_to_source(row) if row is not None else None
        with self.db.connection() as managed:
            managed.execute(
                "UPDATE sources SET alpha = ?, beta = ? WHERE id = ?",
                (alpha, beta, source_id),
            )
        return self.get(source_id)

    def count_claims_by_source(self) -> dict[str, int]:
        """Return the stored claim count grouped by source_id."""
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT source_id, COUNT(*) AS cnt FROM claims GROUP BY source_id"
            ).fetchall()
        return {str(r["source_id"]): int(r["cnt"]) for r in rows}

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

    def create(
        self, claim: Claim, *, conn: sqlite3.Connection | None = None
    ) -> Claim:
        sql = """
            INSERT INTO claims (
                id, subject, predicate, object, scope_json, status,
                confidence, half_life_days, valid_from, valid_to,
                source_id, raw_text, observed_at, last_confirmed_at,
                supersedes_id, embedding, version, needs_recheck
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            claim.id,
            claim.subject,
            claim.predicate,
            claim.object,
            json.dumps(claim.scope, sort_keys=True),
            claim.status.value,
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
            int(claim.needs_recheck),
        )
        if conn is not None:
            conn.execute(sql, params)
            return claim
        with self.db.connection() as managed:
            managed.execute(sql, params)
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
        status: Status | None = None,
        subject: str | None = None,
        predicate: str | None = None,
    ) -> list[Claim]:
        clauses: list[str] = []
        params: list[Any] = []
        if status is not None:
            clauses.append("status = ?")
            params.append(Status(status).value)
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

    def list_active(
        self,
        *,
        subject: str | None = None,
        predicate: str | None = None,
    ) -> list[Claim]:
        """Return active claims (CURRENT or SCOPED), optionally filtered."""
        clauses = ["status IN (?, ?)"]
        params: list[Any] = [Status.CURRENT.value, Status.SCOPED.value]
        if subject is not None:
            clauses.append("subject = ?")
            params.append(subject)
        if predicate is not None:
            clauses.append("predicate = ?")
            params.append(predicate)
        where = f"WHERE {' AND '.join(clauses)}"
        with self.db.connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM claims {where} ORDER BY observed_at ASC, id ASC",
                params,
            ).fetchall()
        return [_row_to_claim(r) for r in rows]

    def list_distinct_subjects(self) -> list[str]:
        """Return all distinct canonical subjects currently stored in claims."""
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT DISTINCT subject FROM claims ORDER BY subject ASC"
            ).fetchall()
        return [str(r["subject"]) for r in rows]

    def update_status(
        self,
        claim_id: str,
        status: Status,
        *,
        valid_to: str | None = None,
        conn: sqlite3.Connection | None = None,
    ) -> Claim | None:
        st = Status(status).value
        if conn is not None:
            if valid_to is not None:
                conn.execute(
                    "UPDATE claims SET status = ?, valid_to = ? WHERE id = ?",
                    (st, valid_to, claim_id),
                )
            else:
                conn.execute(
                    "UPDATE claims SET status = ? WHERE id = ?",
                    (st, claim_id),
                )
            row = conn.execute(
                "SELECT * FROM claims WHERE id = ?", (claim_id,)
            ).fetchone()
            return _row_to_claim(row) if row is not None else None
        with self.db.connection() as managed:
            if valid_to is not None:
                managed.execute(
                    "UPDATE claims SET status = ?, valid_to = ? WHERE id = ?",
                    (st, valid_to, claim_id),
                )
            else:
                managed.execute(
                    "UPDATE claims SET status = ? WHERE id = ?",
                    (st, claim_id),
                )
        return self.get(claim_id)

    def update_confidence(
        self,
        claim_id: str,
        confidence: float,
        last_confirmed_at: str | None = None,
        *,
        conn: sqlite3.Connection | None = None,
    ) -> Claim | None:
        confirmed = last_confirmed_at or utc_now_iso()
        if conn is not None:
            conn.execute(
                "UPDATE claims SET confidence = ?, last_confirmed_at = ? WHERE id = ?",
                (confidence, confirmed, claim_id),
            )
            row = conn.execute(
                "SELECT * FROM claims WHERE id = ?", (claim_id,)
            ).fetchone()
            return _row_to_claim(row) if row is not None else None
        with self.db.connection() as managed:
            managed.execute(
                "UPDATE claims SET confidence = ?, last_confirmed_at = ? WHERE id = ?",
                (confidence, confirmed, claim_id),
            )
        return self.get(claim_id)

    def set_needs_recheck(
        self,
        claim_id: str,
        needs_recheck: bool,
        *,
        conn: sqlite3.Connection | None = None,
    ) -> Claim | None:
        if conn is not None:
            conn.execute(
                "UPDATE claims SET needs_recheck = ? WHERE id = ?",
                (int(needs_recheck), claim_id),
            )
            row = conn.execute(
                "SELECT * FROM claims WHERE id = ?", (claim_id,)
            ).fetchone()
            return _row_to_claim(row) if row is not None else None
        with self.db.connection() as managed:
            managed.execute(
                "UPDATE claims SET needs_recheck = ? WHERE id = ?",
                (int(needs_recheck), claim_id),
            )
        return self.get(claim_id)

    def update_claim_resolution(
        self,
        claim_id: str,
        *,
        status: Status,
        valid_to: str | None = None,
        supersedes_id: str | None = None,
        version: int | None = None,
        needs_recheck: bool | None = None,
        conn: sqlite3.Connection | None = None,
    ) -> Claim | None:
        clauses = ["status = ?"]
        params: list[Any] = [Status(status).value]
        if valid_to is not None:
            clauses.append("valid_to = ?")
            params.append(valid_to)
        if supersedes_id is not None:
            clauses.append("supersedes_id = ?")
            params.append(supersedes_id)
        if version is not None:
            clauses.append("version = ?")
            params.append(version)
        if needs_recheck is not None:
            clauses.append("needs_recheck = ?")
            params.append(int(needs_recheck))
        params.append(claim_id)
        sql = f"UPDATE claims SET {', '.join(clauses)} WHERE id = ?"
        if conn is not None:
            conn.execute(sql, params)
            row = conn.execute(
                "SELECT * FROM claims WHERE id = ?", (claim_id,)
            ).fetchone()
            return _row_to_claim(row) if row is not None else None
        with self.db.connection() as managed:
            managed.execute(sql, params)
        return self.get(claim_id)


class ClaimLinkRepository:
    """Repository for directed edges between claims."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def upsert(
        self, link: ClaimLink, *, conn: sqlite3.Connection | None = None
    ) -> ClaimLink:
        sql = """
            INSERT OR IGNORE INTO claim_links (from_id, to_id, kind)
            VALUES (?, ?, ?)
        """
        params = (link.from_id, link.to_id, link.kind.value)
        if conn is not None:
            conn.execute(sql, params)
            return link
        with self.db.connection() as managed:
            managed.execute(sql, params)
        return link

    def list_all(self, *, kind: LinkKind | None = None) -> list[ClaimLink]:
        with self.db.connection() as conn:
            if kind is not None:
                rows = conn.execute(
                    "SELECT * FROM claim_links WHERE kind = ?", (LinkKind(kind).value,)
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


class ClaimProvenanceRepository:
    """Repository for reinforcing provenance entries attached to claims."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def add(
        self,
        entry: ClaimProvenance,
        *,
        conn: sqlite3.Connection | None = None,
    ) -> ClaimProvenance:
        sql = """
            INSERT INTO claim_provenance (claim_id, source_id, raw_text, observed_at)
            VALUES (?, ?, ?, ?)
        """
        params = (entry.claim_id, entry.source_id, entry.raw_text, entry.observed_at)
        if conn is not None:
            conn.execute(sql, params)
            return entry
        with self.db.connection() as managed:
            managed.execute(sql, params)
        return entry

    def list_for_claim(self, claim_id: str) -> list[ClaimProvenance]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM claim_provenance WHERE claim_id = ? ORDER BY observed_at ASC",
                (claim_id,),
            ).fetchall()
        return [_row_to_provenance(r) for r in rows]


class EntityAliasRepository:
    """Repository for canonical entity alias mappings."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def upsert(self, alias: str, canonical_name: str) -> EntityAlias:
        record = EntityAlias(
            alias=alias.strip().lower(),
            canonical_name=canonical_name.strip().lower(),
            created_at=utc_now_iso(),
        )
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO entity_aliases (alias, canonical_name, created_at)
                VALUES (?, ?, ?)
                """,
                (record.alias, record.canonical_name, record.created_at),
            )
        return record

    def get(self, alias: str) -> EntityAlias | None:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM entity_aliases WHERE alias = ?",
                (alias.strip().lower(),),
            ).fetchone()
        return _row_to_alias(row) if row is not None else None

    def list_all(self) -> list[EntityAlias]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM entity_aliases ORDER BY alias ASC"
            ).fetchall()
        return [_row_to_alias(r) for r in rows]


class DecisionRepository:
    """Append-only audit trail repository for memory decisions."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def create(
        self, decision: Decision, *, conn: sqlite3.Connection | None = None
    ) -> Decision:
        sql = """
            INSERT INTO decisions (
                id, created_at, action, conflict_type, new_claim_id,
                old_claim_id, source_id, score_new, score_old, margin,
                reason, diff_json, resolved_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            decision.id,
            decision.created_at,
            decision.action.value,
            decision.conflict_type.value,
            decision.new_claim_id,
            decision.old_claim_id,
            decision.source_id,
            decision.score_new,
            decision.score_old,
            decision.margin,
            decision.reason,
            json.dumps(decision.diff, sort_keys=True)
            if decision.diff is not None
            else None,
            decision.resolved_by.value,
        )
        if conn is not None:
            conn.execute(sql, params)
            return decision
        with self.db.connection() as managed:
            managed.execute(sql, params)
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
        action: Action | str | None = None,
        source: str | None = None,
        limit: int | None = None,
    ) -> list[Decision]:
        clauses: list[str] = []
        params: list[Any] = []
        if action is not None:
            clauses.append("d.action = ?")
            params.append(Action(action).value)
        if source is not None:
            clauses.append(
                "(d.source_id = ? OR nc.source_id = ? OR oc.source_id = ?)"
            )
            params.extend([source, source, source])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        limit_clause = ""
        if limit is not None:
            limit_clause = "LIMIT ?"
            params.append(limit)
        with self.db.connection() as conn:
            rows = conn.execute(
                f"""
                SELECT d.*
                FROM decisions d
                LEFT JOIN claims nc ON d.new_claim_id = nc.id
                LEFT JOIN claims oc ON d.old_claim_id = oc.id
                {where}
                ORDER BY d.created_at DESC, d.rowid DESC
                {limit_clause}
                """,
                params,
            ).fetchall()
        return [_row_to_decision(r) for r in rows]


class ReviewQueueRepository:
    """Repository for human-in-the-loop review items."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def create(
        self, item: ReviewItem, *, conn: sqlite3.Connection | None = None
    ) -> ReviewItem:
        sql = """
            INSERT INTO review_queue (
                id, decision_id, kind, status, suggested_action,
                resolution, resolved_at, target_claim_id, reason
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            item.id,
            item.decision_id,
            item.kind.value,
            item.status.value,
            item.suggested_action,
            item.resolution,
            item.resolved_at,
            item.target_claim_id,
            item.reason,
        )
        if conn is not None:
            conn.execute(sql, params)
            return item
        with self.db.connection() as managed:
            managed.execute(sql, params)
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
                    "SELECT * FROM review_queue WHERE status = ? ORDER BY rowid DESC",
                    (ReviewStatus(status).value,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM review_queue ORDER BY rowid DESC"
                ).fetchall()
        return [_row_to_review(r) for r in rows]

    def resolve(
        self,
        item_id: str,
        resolution: str,
        *,
        resolved_at: str | None = None,
        conn: sqlite3.Connection | None = None,
    ) -> ReviewItem | None:
        ts = resolved_at or utc_now_iso()
        sql = """
            UPDATE review_queue
            SET status = ?, resolution = ?, resolved_at = ?
            WHERE id = ?
        """
        params = (ReviewStatus.RESOLVED.value, resolution, ts, item_id)
        if conn is not None:
            conn.execute(sql, params)
            row = conn.execute(
                "SELECT * FROM review_queue WHERE id = ?", (item_id,)
            ).fetchone()
            return _row_to_review(row) if row is not None else None
        with self.db.connection() as managed:
            managed.execute(sql, params)
        return self.get(item_id)


class PredicateRepository:
    """Repository for the predicate cardinality and decay registry."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def upsert(self, predicate: Predicate) -> Predicate:
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO predicates
                    (name, cardinality, half_life_days, volatility, auto_added)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    predicate.name,
                    predicate.cardinality.value,
                    predicate.half_life_days,
                    predicate.volatility.value,
                    int(predicate.auto_added),
                ),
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


class TrustEventRepository:
    """Append-only repository for source Beta trust update events."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def create(
        self, event: TrustEvent, *, conn: sqlite3.Connection | None = None
    ) -> TrustEvent:
        sql = """
            INSERT INTO trust_events (
                id, source_id, claim_id, outcome, alpha_before, alpha_after,
                beta_before, beta_after, trust_before, trust_after, note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            event.id,
            event.source_id,
            event.claim_id,
            event.outcome.value,
            event.alpha_before,
            event.alpha_after,
            event.beta_before,
            event.beta_after,
            event.trust_before,
            event.trust_after,
            event.note,
            event.created_at,
        )
        if conn is not None:
            conn.execute(sql, params)
            return event
        with self.db.connection() as managed:
            managed.execute(sql, params)
        return event

    def list_for_source(self, source_id: str) -> list[TrustEvent]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM trust_events WHERE source_id = ? ORDER BY created_at ASC, rowid ASC",
                (source_id,),
            ).fetchall()
        return [_row_to_trust_event(r) for r in rows]

    def list_all(self) -> list[TrustEvent]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM trust_events ORDER BY created_at ASC, rowid ASC"
            ).fetchall()
        return [_row_to_trust_event(r) for r in rows]


class Store:
    """Facade combining the SQLite database and all typed repositories."""

    def __init__(self, db: Database, engine_cfg: EngineConfig | None = None) -> None:
        self.db = db
        self.engine_cfg = engine_cfg
        self.sources = SourceRepository(db, engine_cfg=engine_cfg)
        self.claims = ClaimRepository(db)
        self.links = ClaimLinkRepository(db)
        self.provenance = ClaimProvenanceRepository(db)
        self.aliases = EntityAliasRepository(db)
        self.decisions = DecisionRepository(db)
        self.reviews = ReviewQueueRepository(db)
        self.predicates = PredicateRepository(db)
        self.trust_events = TrustEventRepository(db)

    def initialize(self) -> None:
        """Create schema and seed predicate registry and source type priors."""
        self.db.init_schema()
        seed_defaults(self.db, self.engine_cfg)

    def reset_demo_state(self) -> None:
        """Clear runtime tables for reset while keeping seeded registries."""
        with self.db.connection() as conn:
            conn.execute("DELETE FROM review_queue")
            conn.execute("DELETE FROM decisions")
            conn.execute("DELETE FROM trust_events")
            conn.execute("DELETE FROM claim_provenance")
            conn.execute("DELETE FROM claim_links")
            conn.execute("DELETE FROM claims")
            conn.execute("DELETE FROM sources")
            conn.execute("DELETE FROM entity_aliases")
        seed_defaults(self.db, self.engine_cfg)
