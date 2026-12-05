"""Human-in-the-loop review queue resolution engine with Beta source trust feedback (PRD F8)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.api.claims import ClaimView
from app.config import Settings
from app.engine.trust import FeedbackResult, apply_feedback
from app.store.models import (
    Action,
    ClaimLink,
    ConflictType,
    Decision,
    FeedbackOutcome,
    LinkKind,
    ResolvedBy,
    ReviewItem,
    ReviewKind,
    ReviewStatus,
    Status,
    utc_now_iso,
)
from app.store.repositories import Store

# Accepted resolution synonyms normalized to canonical resolution verbs.
_RESOLUTION_ALIASES: dict[str, str] = {
    "approve_new": "approve_new",
    "approve": "approve_new",
    "accept_new": "approve_new",
    "replace": "approve_new",
    "keep_old": "keep_old",
    "keep": "keep_old",
    "reject": "keep_old",
    "reject_new": "keep_old",
    "coexist": "coexist",
    "keep_both": "coexist",
    "scope": "coexist",
    "dismiss": "dismiss",
    "acknowledge": "dismiss",
    "rechecked": "dismiss",
}


class ReviewQueueItemView(BaseModel):
    """Enriched review item showing both sides of a conflict, scores, and reason."""

    id: str
    decision_id: str
    kind: ReviewKind
    status: ReviewStatus
    suggested_action: str
    resolution: str | None = None
    resolved_at: str | None = None
    reason: str | None = None
    score_new: float | None = None
    score_old: float | None = None
    margin: float | None = None
    new_claim: ClaimView | None = None
    old_claim: ClaimView | None = None


class ResolveReviewResponse(BaseModel):
    """Structured result of resolving a human review queue item."""

    item: ReviewItem
    resolution: str
    decision: Decision
    trust_updates: list[FeedbackResult] = Field(default_factory=list)


def normalize_resolution(raw: str) -> str:
    """Normalize a resolution verb or raise ValueError if unsupported."""
    key = raw.strip().lower().replace("-", "_").replace(" ", "_")
    if key not in _RESOLUTION_ALIASES:
        allowed = "approve_new, keep_old, coexist, dismiss"
        raise ValueError(f"Unsupported resolution '{raw}'. Expected one of: {allowed}.")
    return _RESOLUTION_ALIASES[key]


def list_review_items(
    store: Store,
    *,
    status: ReviewStatus | None = ReviewStatus.OPEN,
) -> list[ReviewQueueItemView]:
    """Return review queue items enriched with decision context and both claims."""
    items = store.reviews.list_all(status=status)
    views: list[ReviewQueueItemView] = []
    for item in items:
        decision = store.decisions.get(item.decision_id)
        new_claim = (
            store.claims.get(decision.new_claim_id)
            if decision and decision.new_claim_id
            else None
        )
        old_claim = (
            store.claims.get(decision.old_claim_id)
            if decision and decision.old_claim_id
            else None
        )
        views.append(
            ReviewQueueItemView(
                id=item.id,
                decision_id=item.decision_id,
                kind=item.kind,
                status=item.status,
                suggested_action=item.suggested_action,
                resolution=item.resolution,
                resolved_at=item.resolved_at,
                reason=decision.reason if decision else None,
                score_new=decision.score_new if decision else None,
                score_old=decision.score_old if decision else None,
                margin=decision.margin if decision else None,
                new_claim=ClaimView.from_claim(new_claim) if new_claim else None,
                old_claim=ClaimView.from_claim(old_claim) if old_claim else None,
            )
        )
    return views


def resolve_review_item(
    item_id: str,
    resolution: str,
    store: Store,
    settings: Settings,
) -> ResolveReviewResponse:
    """Resolve an open review item, update claim statuses, log human decision, and update trust."""
    item = store.reviews.get(item_id)
    if item is None:
        raise KeyError(f"Review item not found: {item_id}")
    if item.status == ReviewStatus.RESOLVED:
        raise ValueError(f"Review item '{item_id}' is already resolved ({item.resolution}).")

    canonical_res = normalize_resolution(resolution)
    orig_decision = store.decisions.get(item.decision_id)
    new_claim = (
        store.claims.get(orig_decision.new_claim_id)
        if orig_decision and orig_decision.new_claim_id
        else None
    )
    old_claim = (
        store.claims.get(orig_decision.old_claim_id)
        if orig_decision and orig_decision.old_claim_id
        else None
    )

    now_iso = utc_now_iso()
    trust_updates: list[FeedbackResult] = []

    if canonical_res == "approve_new":
        if new_claim is not None:
            new_status = Status.SCOPED if new_claim.scope else Status.CURRENT
            store.claims.update_status(new_claim.id, new_status)
        if old_claim is not None:
            valid_to = new_claim.valid_from if new_claim is not None else now_iso
            store.claims.update_status(old_claim.id, Status.HISTORICAL, valid_to=valid_to)
            if new_claim is not None:
                store.links.upsert(
                    ClaimLink(
                        from_id=new_claim.id,
                        to_id=old_claim.id,
                        kind=LinkKind.SUPERSEDES,
                    )
                )
        action = Action.REPLACE
        reason = (
            f"Human review ({item.id}) approved quarantined claim "
            f"'{new_claim.object if new_claim else 'new'}', superseding "
            f"'{old_claim.object if old_claim else 'old'}'."
        )
        if new_claim is not None:
            trust_updates.append(
                apply_feedback(
                    new_claim.id,
                    FeedbackOutcome.CONFIRMED,
                    store,
                    settings,
                    now=now_iso,
                    note=f"Approved in review {item.id}",
                )
            )
        if old_claim is not None and (
            new_claim is None or old_claim.source_id != new_claim.source_id
        ):
            trust_updates.append(
                apply_feedback(
                    old_claim.id,
                    FeedbackOutcome.REFUTED,
                    store,
                    settings,
                    now=now_iso,
                    note=f"Superseded by review {item.id}",
                )
            )

    elif canonical_res == "keep_old":
        if new_claim is not None:
            store.claims.update_status(new_claim.id, Status.REJECTED, valid_to=now_iso)
        action = Action.REJECT
        reason = (
            f"Human review ({item.id}) kept existing claim "
            f"'{old_claim.object if old_claim else 'old'}' and rejected "
            f"'{new_claim.object if new_claim else 'new'}'."
        )
        if new_claim is not None:
            trust_updates.append(
                apply_feedback(
                    new_claim.id,
                    FeedbackOutcome.REFUTED,
                    store,
                    settings,
                    now=now_iso,
                    note=f"Rejected in review {item.id}",
                )
            )
        if old_claim is not None and (
            new_claim is None or old_claim.source_id != new_claim.source_id
        ):
            trust_updates.append(
                apply_feedback(
                    old_claim.id,
                    FeedbackOutcome.CONFIRMED,
                    store,
                    settings,
                    now=now_iso,
                    note=f"Kept in review {item.id}",
                )
            )

    elif canonical_res == "coexist":
        if new_claim is not None:
            store.claims.update_status(new_claim.id, Status.SCOPED)
        if old_claim is not None:
            store.claims.update_status(old_claim.id, Status.SCOPED)
        if new_claim is not None and old_claim is not None:
            store.links.upsert(
                ClaimLink(
                    from_id=new_claim.id,
                    to_id=old_claim.id,
                    kind=LinkKind.SCOPED_TO,
                )
            )
        action = Action.COEXIST
        reason = (
            f"Human review ({item.id}) marked both claims as SCOPED to coexist: "
            f"'{old_claim.object if old_claim else 'old'}' and "
            f"'{new_claim.object if new_claim else 'new'}'."
        )
        if new_claim is not None:
            trust_updates.append(
                apply_feedback(
                    new_claim.id,
                    FeedbackOutcome.CONFIRMED,
                    store,
                    settings,
                    now=now_iso,
                    note=f"Coexist approved in review {item.id}",
                )
            )

    else:  # dismiss / acknowledge
        action = Action.REINFORCE
        reason = f"Human review ({item.id}) dismissed/acknowledged item ({item.kind.value})."

    human_decision = Decision(
        created_at=now_iso,
        action=action,
        conflict_type=orig_decision.conflict_type if orig_decision else ConflictType.NONE,
        new_claim_id=new_claim.id if new_claim else None,
        old_claim_id=old_claim.id if old_claim else None,
        source_id=new_claim.source_id if new_claim else None,
        score_new=orig_decision.score_new if orig_decision else None,
        score_old=orig_decision.score_old if orig_decision else None,
        margin=orig_decision.margin if orig_decision else None,
        reason=reason,
        resolved_by=ResolvedBy.HUMAN,
    )
    store.decisions.create(human_decision)

    resolved_item = store.reviews.resolve(item.id, canonical_res)
    assert resolved_item is not None
    return ResolveReviewResponse(
        item=resolved_item,
        resolution=canonical_res,
        decision=human_decision,
        trust_updates=trust_updates,
    )
