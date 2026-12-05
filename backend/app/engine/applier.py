"""Atomic SQLite applier executing DecisionPlan actions, dependency rechecks, and audit rows."""

from __future__ import annotations

import sqlite3

import numpy as np

from app.config import Settings
from app.engine.decider import DecisionPlan
from app.llm.embeddings import pack_embedding
from app.store.models import (
    Action,
    Claim,
    ClaimLink,
    ClaimProvenance,
    Decision,
    ExtractedClaim,
    LinkKind,
    Predicate,
    ResolvedBy,
    ReviewItem,
    ReviewKind,
    ReviewResolution,
    ReviewStatus,
    Source,
    Status,
    utc_now_iso,
)
from app.store.repositories import Store

# Precision rounding constant for persisted initial claim confidence.
_CONFIDENCE_DECIMAL_PLACES = 4


def _build_new_claim(
    extracted: ExtractedClaim,
    predicate: Predicate,
    source: Source,
    source_trust: float,
    raw_text: str,
    observed_at: str,
    embedding_blob: bytes | None,
    *,
    status: Status,
    valid_from: str | None = None,
    valid_to: str | None = None,
    supersedes_id: str | None = None,
    version: int = 1,
) -> Claim:
    initial_confidence = max(
        0.0,
        min(1.0, round(source_trust * extracted.certainty, _CONFIDENCE_DECIMAL_PLACES)),
    )
    effective_valid_from = valid_from or extracted.valid_from or observed_at
    return Claim(
        subject=extracted.subject,
        predicate=predicate.name,
        object=extracted.object,
        scope=dict(extracted.scope),
        status=status,
        confidence=initial_confidence,
        half_life_days=predicate.half_life_days,
        valid_from=effective_valid_from,
        valid_to=valid_to,
        source_id=source.id,
        raw_text=raw_text,
        observed_at=observed_at,
        last_confirmed_at=observed_at,
        supersedes_id=supersedes_id,
        embedding=embedding_blob,
        version=version,
    )


def _flag_dependents_in_tx(
    parent_old: Claim,
    parent_new_object: str,
    parent_decision_id: str,
    store: Store,
    conn: sqlite3.Connection,
) -> list[ReviewItem]:
    """Flag active claims that depend on parent_old as NEEDS_RECHECK and enqueue RECHECK items."""
    rows = conn.execute(
        """
        SELECT c.id, c.subject, c.predicate, c.object, c.status
        FROM claim_links cl
        JOIN claims c ON c.id = cl.from_id
        WHERE cl.to_id = ? AND cl.kind = ? AND c.status IN (?, ?)
        ORDER BY c.observed_at ASC, c.id ASC
        """,
        (
            parent_old.id,
            LinkKind.DEPENDS_ON.value,
            Status.CURRENT.value,
            Status.SCOPED.value,
        ),
    ).fetchall()

    created: list[ReviewItem] = []
    for row in rows:
        dep_id = str(row["id"])
        dep_subject = str(row["subject"])
        dep_predicate = str(row["predicate"])
        dep_object = str(row["object"])
        store.claims.set_needs_recheck(dep_id, True, conn=conn)
        recheck_reason = (
            f"Dependent claim ({dep_subject}, {dep_predicate} = {dep_object}) flagged NEEDS_RECHECK "
            f"because parent claim ({parent_old.subject}, {parent_old.predicate}) changed "
            f"from '{parent_old.object}' to '{parent_new_object}'."
        )
        review_item = ReviewItem(
            decision_id=parent_decision_id,
            kind=ReviewKind.RECHECK,
            status=ReviewStatus.OPEN,
            suggested_action=ReviewResolution.KEEP_OLD.value,
            target_claim_id=dep_id,
            reason=recheck_reason,
        )
        store.reviews.create(review_item, conn=conn)
        created.append(review_item)
    return created


def apply(
    plan: DecisionPlan,
    extracted: ExtractedClaim,
    old_claim: Claim | None,
    predicate: Predicate,
    source: Source,
    source_trust: float,
    raw_text: str,
    observed_at: str,
    new_embedding: np.ndarray | None,
    store: Store,
    settings: Settings,
    *,
    sibling_scoped_claims: list[Claim] | None = None,
    dependency_claim_ids: list[str] | None = None,
    existing_new_claim: Claim | None = None,
    resolved_by: ResolvedBy = ResolvedBy.ENGINE,
    created_rechecks: list[ReviewItem] | None = None,
    conn: sqlite3.Connection | None = None,
) -> Decision:
    """Apply a DecisionPlan atomically inside a single SQLite transaction.

    Supports both new ingestions (`existing_new_claim=None`) and human review resolutions
    (`existing_new_claim=<quarantined claim>`, `resolved_by=ResolvedBy.HUMAN`).
    """
    embedding_blob = pack_embedding(new_embedding) if new_embedding is not None else None
    created_at = utc_now_iso()

    def _execute(tx: sqlite3.Connection) -> Decision:
        new_claim_id: str | None = None
        old_claim_id: str | None = old_claim.id if old_claim is not None else None

        if plan.action == Action.INSERT:
            if existing_new_claim is not None:
                store.claims.update_claim_resolution(
                    existing_new_claim.id, status=Status.CURRENT, conn=tx
                )
                new_claim_id = existing_new_claim.id
            else:
                claim = _build_new_claim(
                    extracted,
                    predicate,
                    source,
                    source_trust,
                    raw_text,
                    observed_at,
                    embedding_blob,
                    status=Status.CURRENT,
                )
                store.claims.create(claim, conn=tx)
                new_claim_id = claim.id

        elif plan.action == Action.REINFORCE:
            if old_claim is None:
                raise ValueError("REINFORCE requires an existing target claim.")
            updated_conf = (
                plan.reinforced_confidence
                if plan.reinforced_confidence is not None
                else old_claim.confidence
            )
            store.claims.update_confidence(
                old_claim.id,
                confidence=updated_conf,
                last_confirmed_at=observed_at,
                conn=tx,
            )
            store.provenance.add(
                ClaimProvenance(
                    claim_id=old_claim.id,
                    source_id=source.id,
                    raw_text=raw_text,
                    observed_at=observed_at,
                ),
                conn=tx,
            )

        elif plan.action == Action.REPLACE:
            if old_claim is None:
                raise ValueError("REPLACE requires an existing target claim.")
            effective_valid_from = (
                existing_new_claim.valid_from
                if existing_new_claim is not None
                else (extracted.valid_from or observed_at)
            )
            new_status = (
                Status.SCOPED
                if old_claim.status == Status.SCOPED and extracted.scope
                else Status.CURRENT
            )
            store.claims.update_status(
                old_claim.id,
                Status.HISTORICAL,
                valid_to=effective_valid_from,
                conn=tx,
            )
            if existing_new_claim is not None:
                store.claims.update_claim_resolution(
                    existing_new_claim.id,
                    status=new_status,
                    supersedes_id=old_claim.id,
                    version=old_claim.version + 1,
                    needs_recheck=False,
                    conn=tx,
                )
                new_claim_id = existing_new_claim.id
            else:
                claim = _build_new_claim(
                    extracted,
                    predicate,
                    source,
                    source_trust,
                    raw_text,
                    observed_at,
                    embedding_blob,
                    status=new_status,
                    valid_from=effective_valid_from,
                    supersedes_id=old_claim.id,
                    version=old_claim.version + 1,
                )
                store.claims.create(claim, conn=tx)
                new_claim_id = claim.id
            store.links.upsert(
                ClaimLink(
                    from_id=new_claim_id,
                    to_id=old_claim.id,
                    kind=LinkKind.SUPERSEDES,
                ),
                conn=tx,
            )

        elif plan.action == Action.MODIFY:
            if old_claim is None:
                raise ValueError("MODIFY requires an existing target claim.")
            effective_valid_from = (
                existing_new_claim.valid_from
                if existing_new_claim is not None
                else (extracted.valid_from or observed_at)
            )
            new_status = (
                Status.SCOPED
                if old_claim.status == Status.SCOPED and extracted.scope
                else Status.CURRENT
            )
            store.claims.update_status(
                old_claim.id,
                Status.HISTORICAL,
                valid_to=effective_valid_from,
                conn=tx,
            )
            if existing_new_claim is not None:
                store.claims.update_claim_resolution(
                    existing_new_claim.id,
                    status=new_status,
                    supersedes_id=old_claim.id,
                    version=old_claim.version + 1,
                    needs_recheck=False,
                    conn=tx,
                )
                new_claim_id = existing_new_claim.id
            else:
                claim = _build_new_claim(
                    extracted,
                    predicate,
                    source,
                    source_trust,
                    raw_text,
                    observed_at,
                    embedding_blob,
                    status=new_status,
                    valid_from=effective_valid_from,
                    supersedes_id=old_claim.id,
                    version=old_claim.version + 1,
                )
                store.claims.create(claim, conn=tx)
                new_claim_id = claim.id
            store.links.upsert(
                ClaimLink(
                    from_id=new_claim_id,
                    to_id=old_claim.id,
                    kind=LinkKind.SUPERSEDES,
                ),
                conn=tx,
            )

        elif plan.action == Action.COEXIST:
            if old_claim is None:
                raise ValueError("COEXIST requires an existing target claim.")
            store.claims.update_status(old_claim.id, Status.SCOPED, conn=tx)
            if existing_new_claim is not None:
                store.claims.update_claim_resolution(
                    existing_new_claim.id,
                    status=Status.SCOPED,
                    needs_recheck=False,
                    conn=tx,
                )
                new_claim_id = existing_new_claim.id
            else:
                claim = _build_new_claim(
                    extracted,
                    predicate,
                    source,
                    source_trust,
                    raw_text,
                    observed_at,
                    embedding_blob,
                    status=Status.SCOPED,
                )
                store.claims.create(claim, conn=tx)
                new_claim_id = claim.id
            store.links.upsert(
                ClaimLink(
                    from_id=new_claim_id,
                    to_id=old_claim.id,
                    kind=LinkKind.SCOPED_TO,
                ),
                conn=tx,
            )
            for sibling in sibling_scoped_claims or []:
                if sibling.id != old_claim.id:
                    store.claims.update_status(sibling.id, Status.SCOPED, conn=tx)
                    store.links.upsert(
                        ClaimLink(
                            from_id=new_claim_id,
                            to_id=sibling.id,
                            kind=LinkKind.SCOPED_TO,
                        ),
                        conn=tx,
                    )

        elif plan.action == Action.REJECT:
            if old_claim is None:
                raise ValueError("REJECT requires an existing target claim.")
            if existing_new_claim is not None:
                store.claims.update_claim_resolution(
                    existing_new_claim.id,
                    status=Status.REJECTED,
                    valid_to=existing_new_claim.observed_at,
                    needs_recheck=False,
                    conn=tx,
                )
                new_claim_id = existing_new_claim.id
            elif plan.is_late_arrival:
                claim = _build_new_claim(
                    extracted,
                    predicate,
                    source,
                    source_trust,
                    raw_text,
                    observed_at,
                    embedding_blob,
                    status=Status.HISTORICAL,
                    valid_from=extracted.valid_from or observed_at,
                    valid_to=old_claim.valid_from,
                )
                store.claims.create(claim, conn=tx)
                new_claim_id = claim.id
            else:
                claim = _build_new_claim(
                    extracted,
                    predicate,
                    source,
                    source_trust,
                    raw_text,
                    observed_at,
                    embedding_blob,
                    status=Status.REJECTED,
                    valid_from=extracted.valid_from or observed_at,
                    valid_to=observed_at,
                )
                store.claims.create(claim, conn=tx)
                new_claim_id = claim.id
            store.links.upsert(
                ClaimLink(
                    from_id=new_claim_id,
                    to_id=old_claim.id,
                    kind=LinkKind.CONTRADICTS,
                ),
                conn=tx,
            )

        elif plan.action == Action.QUARANTINE:
            if old_claim is None:
                raise ValueError("QUARANTINE requires an existing target claim.")
            claim = _build_new_claim(
                extracted,
                predicate,
                source,
                source_trust,
                raw_text,
                observed_at,
                embedding_blob,
                status=Status.QUARANTINED,
            )
            store.claims.create(claim, conn=tx)
            store.links.upsert(
                ClaimLink(
                    from_id=claim.id,
                    to_id=old_claim.id,
                    kind=LinkKind.CONTRADICTS,
                ),
                conn=tx,
            )
            new_claim_id = claim.id

        if new_claim_id is not None and dependency_claim_ids:
            for dep_id in dependency_claim_ids:
                if dep_id != new_claim_id:
                    store.links.upsert(
                        ClaimLink(
                            from_id=new_claim_id,
                            to_id=dep_id,
                            kind=LinkKind.DEPENDS_ON,
                        ),
                        conn=tx,
                    )

        decision = Decision(
            created_at=created_at,
            action=plan.action,
            conflict_type=plan.conflict_type,
            new_claim_id=new_claim_id,
            old_claim_id=old_claim_id,
            source_id=source.id,
            score_new=plan.score_new,
            score_old=plan.score_old,
            margin=plan.margin,
            reason=plan.reason,
            diff=plan.diff,
            resolved_by=resolved_by,
        )
        store.decisions.create(decision, conn=tx)

        if plan.action == Action.QUARANTINE:
            review_item = ReviewItem(
                decision_id=decision.id,
                kind=plan.review_kind or ReviewKind.CONFLICT,
                status=ReviewStatus.OPEN,
                suggested_action=(plan.suggested_action or Action.REJECT).value,
                target_claim_id=new_claim_id,
                reason=plan.reason,
            )
            store.reviews.create(review_item, conn=tx)

        # Dependency recheck propagation (PRD section 6 F7):
        # Whenever a parent claim is replaced or modified, flag active dependents NEEDS_RECHECK.
        if plan.action in (Action.REPLACE, Action.MODIFY) and old_claim is not None:
            rechecks = _flag_dependents_in_tx(
                parent_old=old_claim,
                parent_new_object=extracted.object,
                parent_decision_id=decision.id,
                store=store,
                conn=tx,
            )
            if created_rechecks is not None:
                created_rechecks.extend(rechecks)

        return decision

    if conn is not None:
        return _execute(conn)
    with store.db.connection() as managed:
        return _execute(managed)
