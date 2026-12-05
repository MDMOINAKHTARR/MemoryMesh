"""Atomic SQLite applier executing DecisionPlan actions and writing decision audit rows."""

from __future__ import annotations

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
    embedding_blob: bytes,
    *,
    status: Status,
    valid_from: str | None = None,
    valid_to: str | None = None,
    supersedes_id: str | None = None,
    version: int = 1,
) -> Claim:
    initial_confidence = max(
        0.0, min(1.0, round(source_trust * extracted.certainty, _CONFIDENCE_DECIMAL_PLACES))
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


def apply(
    plan: DecisionPlan,
    extracted: ExtractedClaim,
    old_claim: Claim | None,
    predicate: Predicate,
    source: Source,
    source_trust: float,
    raw_text: str,
    observed_at: str,
    new_embedding: np.ndarray,
    store: Store,
    settings: Settings,
    *,
    sibling_scoped_claims: list[Claim] | None = None,
    dependency_claim_ids: list[str] | None = None,
) -> Decision:
    """Apply a DecisionPlan atomically inside a single SQLite transaction."""
    embedding_blob = pack_embedding(new_embedding)
    created_at = utc_now_iso()

    with store.db.connection() as conn:
        new_claim_id: str | None = None
        old_claim_id: str | None = old_claim.id if old_claim is not None else None

        if plan.action == Action.INSERT:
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
            store.claims.create(claim, conn=conn)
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
                conn=conn,
            )
            store.provenance.add(
                ClaimProvenance(
                    claim_id=old_claim.id,
                    source_id=source.id,
                    raw_text=raw_text,
                    observed_at=observed_at,
                ),
                conn=conn,
            )

        elif plan.action == Action.REPLACE:
            if old_claim is None:
                raise ValueError("REPLACE requires an existing target claim.")
            effective_valid_from = extracted.valid_from or observed_at
            new_status = (
                Status.SCOPED
                if old_claim.status == Status.SCOPED and extracted.scope
                else Status.CURRENT
            )
            store.claims.update_status(
                old_claim.id,
                Status.HISTORICAL,
                valid_to=effective_valid_from,
                conn=conn,
            )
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
            store.claims.create(claim, conn=conn)
            store.links.upsert(
                ClaimLink(
                    from_id=claim.id,
                    to_id=old_claim.id,
                    kind=LinkKind.SUPERSEDES,
                ),
                conn=conn,
            )
            new_claim_id = claim.id

        elif plan.action == Action.MODIFY:
            if old_claim is None:
                raise ValueError("MODIFY requires an existing target claim.")
            effective_valid_from = extracted.valid_from or observed_at
            new_status = (
                Status.SCOPED
                if old_claim.status == Status.SCOPED and extracted.scope
                else Status.CURRENT
            )
            store.claims.update_status(
                old_claim.id,
                Status.HISTORICAL,
                valid_to=effective_valid_from,
                conn=conn,
            )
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
            store.claims.create(claim, conn=conn)
            store.links.upsert(
                ClaimLink(
                    from_id=claim.id,
                    to_id=old_claim.id,
                    kind=LinkKind.SUPERSEDES,
                ),
                conn=conn,
            )
            new_claim_id = claim.id

        elif plan.action == Action.COEXIST:
            if old_claim is None:
                raise ValueError("COEXIST requires an existing target claim.")
            store.claims.update_status(old_claim.id, Status.SCOPED, conn=conn)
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
            store.claims.create(claim, conn=conn)
            store.links.upsert(
                ClaimLink(
                    from_id=claim.id,
                    to_id=old_claim.id,
                    kind=LinkKind.SCOPED_TO,
                ),
                conn=conn,
            )
            for sibling in sibling_scoped_claims or []:
                if sibling.id != old_claim.id:
                    store.claims.update_status(sibling.id, Status.SCOPED, conn=conn)
                    store.links.upsert(
                        ClaimLink(
                            from_id=claim.id,
                            to_id=sibling.id,
                            kind=LinkKind.SCOPED_TO,
                        ),
                        conn=conn,
                    )
            new_claim_id = claim.id

        elif plan.action == Action.REJECT:
            if old_claim is None:
                raise ValueError("REJECT requires an existing target claim.")
            if plan.is_late_arrival:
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
            store.claims.create(claim, conn=conn)
            store.links.upsert(
                ClaimLink(
                    from_id=claim.id,
                    to_id=old_claim.id,
                    kind=LinkKind.CONTRADICTS,
                ),
                conn=conn,
            )
            new_claim_id = claim.id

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
            store.claims.create(claim, conn=conn)
            store.links.upsert(
                ClaimLink(
                    from_id=claim.id,
                    to_id=old_claim.id,
                    kind=LinkKind.CONTRADICTS,
                ),
                conn=conn,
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
                        conn=conn,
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
            resolved_by=ResolvedBy.ENGINE,
        )
        store.decisions.create(decision, conn=conn)

        if plan.action == Action.QUARANTINE:
            review_item = ReviewItem(
                decision_id=decision.id,
                kind=plan.review_kind or ReviewKind.CONFLICT,
                status=ReviewStatus.OPEN,
                suggested_action=(plan.suggested_action or Action.REJECT).value,
            )
            store.reviews.create(review_item, conn=conn)

    return decision
