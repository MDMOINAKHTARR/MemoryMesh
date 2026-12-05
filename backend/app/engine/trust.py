"""Beta source trust model and outcome feedback updates (PRD section 8)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.config import Settings
from app.engine.scoring import parse_iso_timestamp, reinforced_confidence
from app.store.models import FeedbackOutcome, Source, TrustEvent, utc_now_iso
from app.store.repositories import Store

# Precision rounding constant for stored Beta parameters and trust values.
_TRUST_DECIMAL_PLACES = 4


class FeedbackResult(BaseModel):
    """Structured result returned by POST /feedback after updating source Beta trust."""

    event: TrustEvent
    claim_id: str
    source_id: str
    outcome: FeedbackOutcome
    trust_before: float
    trust_after: float
    alpha: float
    beta: float
    claim_confidence: float
    last_confirmed_at: str


def beta_trust(source: Source) -> float:
    """Compute Beta distribution expected trust: alpha / (alpha + beta)."""
    return source.trust


def _to_iso(now: str | datetime | None) -> str:
    if now is None:
        return utc_now_iso()
    if isinstance(now, str):
        return parse_iso_timestamp(now).isoformat().replace("+00:00", "Z")
    return parse_iso_timestamp(now).isoformat().replace("+00:00", "Z")


def apply_feedback(
    claim_id: str,
    outcome: FeedbackOutcome,
    store: Store,
    settings: Settings,
    *,
    now: str | datetime | None = None,
    note: str | None = None,
) -> FeedbackResult:
    """Apply confirmed/refuted outcome feedback to a claim's source Beta trust atomically."""
    claim = store.claims.get(claim_id)
    if claim is None:
        raise KeyError(f"Claim not found: {claim_id}")
    source = store.sources.get(claim.source_id)
    if source is None:
        raise KeyError(f"Source not found: {claim.source_id}")

    now_iso = _to_iso(now)
    alpha_before = source.alpha
    beta_before = source.beta
    trust_before = round(beta_trust(source), _TRUST_DECIMAL_PLACES)

    if outcome == FeedbackOutcome.CONFIRMED:
        alpha_after = round(
            alpha_before + settings.trust.confirm_alpha_delta, _TRUST_DECIMAL_PLACES
        )
        beta_after = beta_before
    else:
        alpha_after = alpha_before
        beta_after = round(
            beta_before + settings.trust.refute_beta_delta, _TRUST_DECIMAL_PLACES
        )

    total = alpha_after + beta_after
    # Mathematical neutral midpoint 0.5 when alpha + beta == 0.
    trust_after = round(alpha_after / total if total > 0.0 else 0.5, _TRUST_DECIMAL_PLACES)

    updated_conf = claim.confidence
    updated_confirmed_at = claim.last_confirmed_at

    event = TrustEvent(
        source_id=source.id,
        claim_id=claim.id,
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

    with store.db.connection() as conn:
        store.sources.update_trust_params(
            source.id, alpha_after, beta_after, conn=conn
        )
        if outcome == FeedbackOutcome.CONFIRMED:
            updated_conf = round(
                reinforced_confidence(claim.confidence, trust_after, settings),
                _TRUST_DECIMAL_PLACES,
            )
            updated_confirmed_at = now_iso
            store.claims.update_confidence(
                claim.id,
                confidence=updated_conf,
                last_confirmed_at=updated_confirmed_at,
                conn=conn,
            )
        store.trust_events.create(event, conn=conn)

    return FeedbackResult(
        event=event,
        claim_id=claim.id,
        source_id=source.id,
        outcome=outcome,
        trust_before=trust_before,
        trust_after=trust_after,
        alpha=alpha_after,
        beta=beta_after,
        claim_confidence=updated_conf,
        last_confirmed_at=updated_confirmed_at,
    )
