"""Deterministic ordered decision rules matching PRD section 7."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from app.config import Settings
from app.engine.scoring import (
    compute_poison_score,
    effective_confidence,
    parse_iso_timestamp,
    reinforced_confidence,
)
from app.store.models import (
    Action,
    Claim,
    ConflictType,
    ExtractedClaim,
    RelationType,
    ReviewKind,
    Source,
)

# Precision rounding constant for recorded decision scores and margins.
_SCORE_DECIMAL_PLACES = 4


class DecisionPlan(BaseModel):
    """Structured outcome produced by decide() and executed atomically by apply()."""

    action: Action
    conflict_type: ConflictType
    relation: RelationType | None = None
    score_new: float
    score_old: float | None = None
    margin: float | None = None
    poison_score: float = 0.0
    reason: str
    is_late_arrival: bool = False
    diff: dict[str, Any] | None = None
    review_kind: ReviewKind | None = None
    suggested_action: Action | None = None
    reinforced_confidence: float | None = None


def _format_scope(scope: dict[str, Any]) -> str:
    if not scope:
        return "global"
    return ", ".join(f"{k}={v}" for k, v in sorted(scope.items()))


def decide_insert(
    new_claim: ExtractedClaim,
    source: Source,
    source_trust: float,
    settings: Settings,
) -> DecisionPlan:
    """Create an INSERT plan when no conflicting or matching candidate exists."""
    score_new = round(source_trust * new_claim.certainty, _SCORE_DECIMAL_PLACES)
    reason = (
        f"Inserted new claim for ({new_claim.subject}, {new_claim.predicate} = {new_claim.object}) "
        f"from source '{source.name}' (trust {source_trust:.2f}, certainty {new_claim.certainty:.2f}, "
        f"score_new {score_new:.2f}); no conflicting active candidates found."
    )
    return DecisionPlan(
        action=Action.INSERT,
        conflict_type=ConflictType.NONE,
        relation=None,
        score_new=score_new,
        score_old=None,
        margin=None,
        poison_score=0.0,
        reason=reason,
    )


def decide(
    new_claim: ExtractedClaim,
    old_claim: Claim,
    relation: RelationType,
    source: Source,
    source_trust: float,
    observed_at: str,
    settings: Settings,
    *,
    semantic_distance: float = 0.0,
    source_claim_count: int = 0,
) -> DecisionPlan:
    """Evaluate PRD section 7 decision rules in strict order; first match wins."""
    thresholds = settings.thresholds
    new_dt = parse_iso_timestamp(observed_at)
    old_obs_dt = parse_iso_timestamp(old_claim.observed_at)
    old_valid_from_dt = parse_iso_timestamp(old_claim.valid_from)
    is_newer = new_dt > old_obs_dt

    recency_add = thresholds.recency_bonus if is_newer else 0.0
    score_new = round(
        source_trust * new_claim.certainty + recency_add,
        _SCORE_DECIMAL_PLACES,
    )
    score_old = round(
        effective_confidence(old_claim, now=observed_at),
        _SCORE_DECIMAL_PLACES,
    )
    margin = round(score_new - score_old, _SCORE_DECIMAL_PLACES)
    poison_score = round(
        compute_poison_score(
            source_trust=source_trust,
            source_type=source.type,
            old_status=old_claim.status,
            old_effective_conf=score_old,
            semantic_distance=semantic_distance,
            source_claim_count=source_claim_count,
            relation=relation,
            settings=settings,
        ),
        _SCORE_DECIMAL_PLACES,
    )

    # Rule 1: rel == SAME -> REINFORCE.
    if relation == RelationType.SAME:
        new_conf = round(
            reinforced_confidence(old_claim.confidence, source_trust, settings),
            _SCORE_DECIMAL_PLACES,
        )
        reason = (
            f"Reinforced existing claim '{old_claim.object}' from source '{source.name}' "
            f"(trust {source_trust:.2f}); base confidence rose from {old_claim.confidence:.2f} "
            f"to {new_conf:.2f} (score_new {score_new:.2f}, score_old {score_old:.2f}) "
            f"and decay clock reset."
        )
        return DecisionPlan(
            action=Action.REINFORCE,
            conflict_type=ConflictType.DUPLICATE,
            relation=relation,
            score_new=score_new,
            score_old=score_old,
            margin=margin,
            poison_score=poison_score,
            reason=reason,
            reinforced_confidence=new_conf,
        )

    # Rule 2: Source trust below cutoff OR poison score at or above cutoff -> QUARANTINE.
    if (
        source_trust < thresholds.quarantine_trust_cutoff
        or poison_score >= thresholds.poison_score_cutoff
    ):
        reason = (
            f"Quarantined suspect claim '{new_claim.object}' from source '{source.name}' "
            f"(trust {source_trust:.2f} vs cutoff {thresholds.quarantine_trust_cutoff:.2f}, "
            f"poison_score {poison_score:.2f} vs cutoff {thresholds.poison_score_cutoff:.2f}; "
            f"score_new {score_new:.2f}, score_old {score_old:.2f}, margin {margin:+.2f})."
        )
        return DecisionPlan(
            action=Action.QUARANTINE,
            conflict_type=ConflictType.POISON_SUSPECT,
            relation=relation,
            score_new=score_new,
            score_old=score_old,
            margin=margin,
            poison_score=poison_score,
            reason=reason,
            review_kind=ReviewKind.POISON,
            suggested_action=Action.REJECT,
        )

    # Rule 3: rel == DIFFERENT_CONTEXT -> COEXIST.
    if relation == RelationType.DIFFERENT_CONTEXT:
        reason = (
            f"Coexisting scoped claims for ({new_claim.subject}, {new_claim.predicate}): "
            f"'{old_claim.object}' [{_format_scope(old_claim.scope)}] and "
            f"'{new_claim.object}' [{_format_scope(new_claim.scope)}] "
            f"(score_new {score_new:.2f}, score_old {score_old:.2f})."
        )
        return DecisionPlan(
            action=Action.COEXIST,
            conflict_type=ConflictType.CONTEXT_DIFFERENCE,
            relation=relation,
            score_new=score_new,
            score_old=score_old,
            margin=margin,
            poison_score=poison_score,
            reason=reason,
        )

    # Rule 4: rel == REFINES -> MODIFY.
    if relation == RelationType.REFINES:
        next_version = old_claim.version + 1
        diff = {
            "field": "object",
            "old": old_claim.object,
            "new": new_claim.object,
            "old_version": old_claim.version,
            "new_version": next_version,
        }
        reason = (
            f"Modified claim from '{old_claim.object}' (v{old_claim.version}) to refined value "
            f"'{new_claim.object}' (v{next_version}) from source '{source.name}' "
            f"(score_new {score_new:.2f}, score_old {score_old:.2f}, margin {margin:+.2f})."
        )
        return DecisionPlan(
            action=Action.MODIFY,
            conflict_type=ConflictType.REFINEMENT,
            relation=relation,
            score_new=score_new,
            score_old=score_old,
            margin=margin,
            poison_score=poison_score,
            reason=reason,
            diff=diff,
        )

    # Rule 5: rel == CONTRADICTS and late arriving stale info (observed_at < old.valid_from) -> REJECT as HISTORICAL.
    if relation == RelationType.CONTRADICTS and new_dt < old_valid_from_dt:
        reason = (
            f"Rejected stale late-arriving claim '{new_claim.object}' observed at {observed_at}, "
            f"which predates current claim '{old_claim.object}' valid_from {old_claim.valid_from} "
            f"(score_new {score_new:.2f}, score_old {score_old:.2f}, margin {margin:+.2f}); "
            f"stored as HISTORICAL."
        )
        return DecisionPlan(
            action=Action.REJECT,
            conflict_type=ConflictType.UPDATE,
            relation=relation,
            score_new=score_new,
            score_old=score_old,
            margin=margin,
            poison_score=poison_score,
            reason=reason,
            is_late_arrival=True,
        )

    # Rule 6: rel == CONTRADICTS -> compare score margin against configured replace/reject margins.
    if margin >= thresholds.replace_margin:
        reason = (
            f"Replaced '{old_claim.object}' with '{new_claim.object}' from source '{source.name}' "
            f"(score_new {score_new:.2f} vs score_old {score_old:.2f}, margin {margin:+.2f} "
            f">= replace threshold {thresholds.replace_margin:+.2f}; trust {source_trust:.2f}, "
            f"recency bonus {recency_add:.2f})."
        )
        return DecisionPlan(
            action=Action.REPLACE,
            conflict_type=ConflictType.UPDATE,
            relation=relation,
            score_new=score_new,
            score_old=score_old,
            margin=margin,
            poison_score=poison_score,
            reason=reason,
        )

    if margin <= thresholds.reject_margin:
        reason = (
            f"Rejected conflicting claim '{new_claim.object}' from source '{source.name}' "
            f"in favor of '{old_claim.object}' (score_new {score_new:.2f} vs score_old {score_old:.2f}, "
            f"margin {margin:+.2f} <= reject threshold {thresholds.reject_margin:+.2f})."
        )
        return DecisionPlan(
            action=Action.REJECT,
            conflict_type=ConflictType.SOURCE_DISAGREEMENT,
            relation=relation,
            score_new=score_new,
            score_old=score_old,
            margin=margin,
            poison_score=poison_score,
            reason=reason,
        )

    suggested = Action.REPLACE if margin >= 0.0 else Action.REJECT
    reason = (
        f"Quarantined conflicting claim '{new_claim.object}' against '{old_claim.object}' for human review "
        f"(score_new {score_new:.2f} vs score_old {score_old:.2f}, margin {margin:+.2f} "
        f"within [{thresholds.reject_margin:+.2f}, {thresholds.replace_margin:+.2f}])."
    )
    return DecisionPlan(
        action=Action.QUARANTINE,
        conflict_type=ConflictType.SOURCE_DISAGREEMENT,
        relation=relation,
        score_new=score_new,
        score_old=score_old,
        margin=margin,
        poison_score=poison_score,
        reason=reason,
        review_kind=ReviewKind.CONFLICT,
        suggested_action=suggested,
    )
