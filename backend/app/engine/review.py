"""Human-in-the-loop review queue listing and resolution through apply() + Beta trust updates."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.config import Settings
from app.engine.applier import apply
from app.engine.decider import DecisionPlan
from app.engine.events import DecisionEventBus
from app.engine.graph import GraphNode, MemoryGraphManager, _to_graph_node
from app.engine.scoring import parse_iso_timestamp, reinforced_confidence
from app.engine.trust import beta_trust
from app.store.models import (
    Action,
    Cardinality,
    ConflictType,
    Decision,
    ExtractedClaim,
    FeedbackOutcome,
    Predicate,
    ResolvedBy,
    ReviewItem,
    ReviewKind,
    ReviewResolution,
    ReviewStatus,
    Status,
    TrustEvent,
    utc_now_iso,
)
from app.store.repositories import Store

# Precision rounding constant for human-review Beta trust updates.
_REVIEW_TRUST_DECIMAL_PLACES = 4


class ReviewDetail(BaseModel):
    """Hydrated review queue item returned by GET /review with both sides and scores."""

    id: str
    decision_id: str
    kind: ReviewKind
    status: ReviewStatus
    suggested_action: str
    resolution: str | None = None
    resolved_at: str | None = None
    reason: str
    score_new: float | None = None
    score_old: float | None = None
    margin: float | None = None
    conflict_type: ConflictType
    new_claim: GraphNode | None = None
    old_claim: GraphNode | None = None


class ResolveReviewResponse(BaseModel):
    """Outcome returned by POST /review/{id}/resolve."""

    review_id: str
    kind: ReviewKind
    resolution: ReviewResolution
    decision: Decision
    trust_event: TrustEvent | None = None
    rechecks_created: int = 0


def _to_iso(now: str | datetime | None) -> str:
    if now is None:
        return utc_now_iso()
    return parse_iso_timestamp(now).isoformat().replace("+00:00", "Z")


def list_review_items(
    store: Store,
    *,
    status: ReviewStatus | None = ReviewStatus.OPEN,
    now: str | datetime | None = None,
) -> list[ReviewDetail]:
    """List review queue items hydrated with both claims, scores, and written reason."""
    ref_dt = parse_iso_timestamp(now if now is not None else utc_now_iso())
    sources_by_id = {s.id: s for s in store.sources.list_all()}
    items = store.reviews.list_all(status=status)

    details: list[ReviewDetail] = []
    for item in items:
        dec = store.decisions.get(item.decision_id)
        if dec is None:
            continue

        if item.kind == ReviewKind.RECHECK:
            dep_claim = (
                store.claims.get(item.target_claim_id)
                if item.target_claim_id
                else None
            )
            parent_new = (
                store.claims.get(dec.new_claim_id) if dec.new_claim_id else None
            )
            old_node = (
                _to_graph_node(
                    dep_claim,
                    sources_by_id.get(dep_claim.source_id),
                    ref_dt,
                    recheck_review_id=item.id if item.status == ReviewStatus.OPEN else None,
                )
                if dep_claim is not None
                else None
            )
            new_node = (
                _to_graph_node(
                    parent_new, sources_by_id.get(parent_new.source_id), ref_dt
                )
                if parent_new is not None
                else None
            )
        else:
            old_claim = (
                store.claims.get(dec.old_claim_id) if dec.old_claim_id else None
            )
            new_claim = (
                store.claims.get(dec.new_claim_id) if dec.new_claim_id else None
            )
            old_node = (
                _to_graph_node(
                    old_claim, sources_by_id.get(old_claim.source_id), ref_dt
                )
                if old_claim is not None
                else None
            )
            new_node = (
                _to_graph_node(
                    new_claim, sources_by_id.get(new_claim.source_id), ref_dt
                )
                if new_claim is not None
                else None
            )

        details.append(
            ReviewDetail(
                id=item.id,
                decision_id=item.decision_id,
                kind=item.kind,
                status=item.status,
                suggested_action=item.suggested_action,
                resolution=item.resolution,
                resolved_at=item.resolved_at,
                reason=item.reason or dec.reason,
                score_new=dec.score_new,
                score_old=dec.score_old,
                margin=dec.margin,
                conflict_type=dec.conflict_type,
                new_claim=new_node,
                old_claim=old_node,
            )
        )
    return details


def _record_trust_update_in_tx(
    source_id: str,
    claim_id: str,
    outcome: FeedbackOutcome,
    note: str,
    now_iso: str,
    store: Store,
    settings: Settings,
    conn,
) -> TrustEvent | None:
    source = store.sources.get(source_id)
    if source is None:
        return None
    alpha_before = source.alpha
    beta_before = source.beta
    trust_before = round(beta_trust(source), _REVIEW_TRUST_DECIMAL_PLACES)

    if outcome == FeedbackOutcome.CONFIRMED:
        alpha_after = round(
            alpha_before + settings.trust.confirm_alpha_delta,
            _REVIEW_TRUST_DECIMAL_PLACES,
        )
        beta_after = beta_before
    else:
        alpha_after = alpha_before
        beta_after = round(
            beta_before + settings.trust.refute_beta_delta,
            _REVIEW_TRUST_DECIMAL_PLACES,
        )

    total = alpha_after + beta_after
    # Mathematical neutral midpoint 0.5 when alpha + beta == 0.
    trust_after = round(
        alpha_after / total if total > 0.0 else 0.5, _REVIEW_TRUST_DECIMAL_PLACES
    )
    store.sources.update_trust_params(source.id, alpha_after, beta_after, conn=conn)
    event = TrustEvent(
        source_id=source.id,
        claim_id=claim_id,
        outcome=outcome,
        alpha_before=alpha_before,
        alpha_after=alpha_after,
        beta_before=beta_before,
        beta_after=beta_after,
        trust_before=trust_before,
        trust_after=trust_after,
        note=note,
        created_at=now_iso,
    )
    store.trust_events.create(event, conn=conn)
    return event


def resolve_review_item(
    review_id: str,
    resolution: ReviewResolution,
    store: Store,
    settings: Settings,
    *,
    now: str | datetime | None = None,
    event_bus: DecisionEventBus | None = None,
    graph_manager: MemoryGraphManager | None = None,
) -> ResolveReviewResponse:
    """Resolve an open review queue item via apply(), logging a human decision and updating trust."""
    item = store.reviews.get(review_id)
    if item is None:
        raise KeyError(f"Review item not found: {review_id}")
    if item.status == ReviewStatus.RESOLVED:
        raise ValueError(f"Review item already resolved: {review_id}")

    orig_dec = store.decisions.get(item.decision_id)
    if orig_dec is None:
        raise KeyError(f"Decision not found for review item: {item.decision_id}")

    now_iso = _to_iso(now)
    created_rechecks: list[ReviewItem] = []
    trust_event: TrustEvent | None = None

    with store.db.connection() as conn:
        if item.kind == ReviewKind.RECHECK:
            dep_claim = (
                store.claims.get(item.target_claim_id)
                if item.target_claim_id
                else None
            )
            if dep_claim is None:
                raise KeyError("Dependent claim not found for RECHECK item.")
            dep_source = store.sources.get(dep_claim.source_id)
            if dep_source is None:
                raise KeyError(f"Source not found: {dep_claim.source_id}")
            dep_trust = beta_trust(dep_source)
            pred = store.predicates.get(dep_claim.predicate) or Predicate(
                name=dep_claim.predicate, cardinality=Cardinality.MANY
            )
            extracted = ExtractedClaim(
                subject=dep_claim.subject,
                predicate=dep_claim.predicate,
                object=dep_claim.object,
                scope={str(k): str(v) for k, v in dep_claim.scope.items()},
                certainty=1.0,
            )

            if resolution in (ReviewResolution.KEEP_OLD, ReviewResolution.COEXIST):
                new_conf = round(
                    reinforced_confidence(dep_claim.confidence, dep_trust, settings),
                    _REVIEW_TRUST_DECIMAL_PLACES,
                )
                store.claims.set_needs_recheck(dep_claim.id, False, conn=conn)
                plan = DecisionPlan(
                    action=Action.REINFORCE,
                    conflict_type=ConflictType.NONE,
                    score_new=round(dep_trust, _REVIEW_TRUST_DECIMAL_PLACES),
                    score_old=round(dep_claim.confidence, _REVIEW_TRUST_DECIMAL_PLACES),
                    margin=round(
                        dep_trust - dep_claim.confidence, _REVIEW_TRUST_DECIMAL_PLACES
                    ),
                    reason=(
                        f"Human confirmed dependent claim '{dep_claim.object}' remains valid after "
                        f"parent update (resolution={resolution.value}; confidence raised to {new_conf:.2f})."
                    ),
                    reinforced_confidence=new_conf,
                )
                decision = apply(
                    plan=plan,
                    extracted=extracted,
                    old_claim=dep_claim,
                    predicate=pred,
                    source=dep_source,
                    source_trust=dep_trust,
                    raw_text=dep_claim.raw_text,
                    observed_at=now_iso,
                    new_embedding=None,
                    store=store,
                    settings=settings,
                    resolved_by=ResolvedBy.HUMAN,
                    conn=conn,
                )
                trust_event = _record_trust_update_in_tx(
                    dep_source.id,
                    dep_claim.id,
                    FeedbackOutcome.CONFIRMED,
                    f"Human review {review_id} ({resolution.value})",
                    now_iso,
                    store,
                    settings,
                    conn,
                )
            else:
                store.claims.update_claim_resolution(
                    dep_claim.id,
                    status=Status.HISTORICAL,
                    valid_to=now_iso,
                    needs_recheck=False,
                    conn=conn,
                )
                decision = Decision(
                    created_at=now_iso,
                    action=Action.REJECT,
                    conflict_type=ConflictType.UPDATE,
                    new_claim_id=orig_dec.new_claim_id,
                    old_claim_id=dep_claim.id,
                    source_id=dep_source.id,
                    score_new=orig_dec.score_new,
                    score_old=round(dep_claim.confidence, _REVIEW_TRUST_DECIMAL_PLACES),
                    margin=orig_dec.margin,
                    reason=(
                        f"Human retired dependent claim '{dep_claim.object}' as HISTORICAL "
                        f"following parent change (resolution={resolution.value})."
                    ),
                    resolved_by=ResolvedBy.HUMAN,
                )
                store.decisions.create(decision, conn=conn)

            store.reviews.resolve(
                review_id, resolution.value, resolved_at=now_iso, conn=conn
            )
        else:
            old_claim = (
                store.claims.get(orig_dec.old_claim_id)
                if orig_dec.old_claim_id
                else None
            )
            new_claim = (
                store.claims.get(orig_dec.new_claim_id)
                if orig_dec.new_claim_id
                else None
            )
            if old_claim is None or new_claim is None:
                raise KeyError("Both old and new claims are required to resolve conflict review.")
            new_source = store.sources.get(new_claim.source_id)
            if new_source is None:
                raise KeyError(f"Source not found: {new_claim.source_id}")
            new_trust = beta_trust(new_source)
            pred = store.predicates.get(new_claim.predicate) or Predicate(
                name=new_claim.predicate, cardinality=Cardinality.ONE
            )
            extracted = ExtractedClaim(
                subject=new_claim.subject,
                predicate=new_claim.predicate,
                object=new_claim.object,
                scope={str(k): str(v) for k, v in new_claim.scope.items()},
                valid_from=new_claim.valid_from,
                certainty=1.0,
            )

            score_new = orig_dec.score_new if orig_dec.score_new is not None else new_trust
            score_old = (
                orig_dec.score_old
                if orig_dec.score_old is not None
                else old_claim.confidence
            )
            margin = (
                orig_dec.margin
                if orig_dec.margin is not None
                else round(score_new - score_old, _REVIEW_TRUST_DECIMAL_PLACES)
            )

            if resolution == ReviewResolution.APPROVE_NEW:
                action = Action.REPLACE
                conflict_type = orig_dec.conflict_type
                feedback_outcome = FeedbackOutcome.CONFIRMED
                reason = (
                    f"Human approved quarantined claim '{new_claim.object}' from '{new_source.name}' "
                    f"to replace '{old_claim.object}' (score_new {score_new:.2f}, score_old {score_old:.2f}, "
                    f"margin {margin:+.2f}; source alpha +{settings.trust.confirm_alpha_delta:.0f})."
                )
            elif resolution == ReviewResolution.KEEP_OLD:
                action = Action.REJECT
                conflict_type = orig_dec.conflict_type
                feedback_outcome = FeedbackOutcome.REFUTED
                reason = (
                    f"Human kept existing claim '{old_claim.object}' and rejected quarantined claim "
                    f"'{new_claim.object}' from '{new_source.name}' (score_new {score_new:.2f}, "
                    f"score_old {score_old:.2f}, margin {margin:+.2f}; "
                    f"source beta +{settings.trust.refute_beta_delta:.0f})."
                )
            else:
                action = Action.COEXIST
                conflict_type = ConflictType.CONTEXT_DIFFERENCE
                feedback_outcome = FeedbackOutcome.CONFIRMED
                reason = (
                    f"Human marked '{old_claim.object}' and '{new_claim.object}' to coexist as SCOPED "
                    f"(score_new {score_new:.2f}, score_old {score_old:.2f}, margin {margin:+.2f}; "
                    f"source alpha +{settings.trust.confirm_alpha_delta:.0f})."
                )

            plan = DecisionPlan(
                action=action,
                conflict_type=conflict_type,
                score_new=score_new,
                score_old=score_old,
                margin=margin,
                reason=reason,
            )
            decision = apply(
                plan=plan,
                extracted=extracted,
                old_claim=old_claim,
                predicate=pred,
                source=new_source,
                source_trust=new_trust,
                raw_text=new_claim.raw_text,
                observed_at=new_claim.observed_at,
                new_embedding=None,
                store=store,
                settings=settings,
                existing_new_claim=new_claim,
                resolved_by=ResolvedBy.HUMAN,
                created_rechecks=created_rechecks,
                conn=conn,
            )
            trust_event = _record_trust_update_in_tx(
                new_source.id,
                new_claim.id,
                feedback_outcome,
                f"Human review {review_id} ({resolution.value})",
                now_iso,
                store,
                settings,
                conn,
            )
            store.reviews.resolve(
                review_id, resolution.value, resolved_at=now_iso, conn=conn
            )

    if event_bus is not None:
        event_bus.publish(decision)
        for recheck in created_rechecks:
            event_bus.publish_recheck(recheck)
    if graph_manager is not None:
        graph_manager.rebuild(store)

    return ResolveReviewResponse(
        review_id=review_id,
        kind=item.kind,
        resolution=resolution,
        decision=decision,
        trust_event=trust_event,
        rechecks_created=len(created_rechecks),
    )
