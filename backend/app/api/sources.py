"""GET /sources and POST /feedback endpoints for provenance and Beta source trust."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.engine.trust import FeedbackResult, apply_feedback, beta_trust
from app.store.models import FeedbackOutcome, SourceType, TrustEvent

router = APIRouter(tags=["sources"])

# Precision rounding constant for source trust summaries.
_SOURCE_TRUST_DECIMAL_PLACES = 4


class SourceSummary(BaseModel):
    """Provenance source with Beta trust parameters, claim count, and trust history."""

    id: str
    name: str
    type: SourceType
    trust: float
    alpha: float
    beta: float
    claim_count: int
    created_at: str
    trust_history: list[TrustEvent] = Field(default_factory=list)


class FeedbackRequest(BaseModel):
    """Payload for POST /feedback updating source Beta trust from a claim outcome."""

    claim_id: str = Field(..., min_length=1)
    outcome: FeedbackOutcome
    note: str | None = None


@router.get("/sources", response_model=list[SourceSummary])
def list_sources(request: Request) -> list[SourceSummary]:
    """Return all provenance sources with live Beta trust, claim counts, and trust history."""
    store = request.app.state.store
    sources = store.sources.list_all()
    counts = store.sources.count_claims_by_source()
    all_events = store.trust_events.list_all()
    events_by_source: dict[str, list[TrustEvent]] = {}
    for ev in all_events:
        events_by_source.setdefault(ev.source_id, []).append(ev)

    return [
        SourceSummary(
            id=src.id,
            name=src.name,
            type=src.type,
            trust=round(beta_trust(src), _SOURCE_TRUST_DECIMAL_PLACES),
            alpha=src.alpha,
            beta=src.beta,
            claim_count=counts.get(src.id, 0),
            created_at=src.created_at,
            trust_history=events_by_source.get(src.id, []),
        )
        for src in sources
    ]


@router.post("/feedback", response_model=FeedbackResult)
def submit_feedback(payload: FeedbackRequest, request: Request) -> FeedbackResult:
    """Confirm or refute a claim and update its source Beta trust atomically."""
    store = request.app.state.store
    settings = request.app.state.settings
    now_value = request.app.state.clock()
    try:
        result = apply_feedback(
            claim_id=payload.claim_id,
            outcome=payload.outcome,
            store=store,
            settings=settings,
            now=now_value,
            note=payload.note,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    request.app.state.graph.rebuild(store)
    return result
