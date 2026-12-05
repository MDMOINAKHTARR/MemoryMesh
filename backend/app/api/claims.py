"""Claims inspection and temporal supersession history endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.engine.normalizer import canonicalize_predicate_name
from app.store.models import Claim, Decision, Status

router = APIRouter(tags=["claims"])


class ClaimView(BaseModel):
    """JSON-safe view of a claim without raw embedding bytes."""

    id: str
    subject: str
    predicate: str
    object: str
    scope: dict[str, Any] = Field(default_factory=dict)
    status: Status
    confidence: float
    half_life_days: float | None = None
    valid_from: str
    valid_to: str | None = None
    source_id: str
    raw_text: str
    observed_at: str
    last_confirmed_at: str
    supersedes_id: str | None = None
    version: int = 1

    @classmethod
    def from_claim(cls, claim: Claim) -> ClaimView:
        return cls(
            id=claim.id,
            subject=claim.subject,
            predicate=claim.predicate,
            object=claim.object,
            scope=claim.scope,
            status=claim.status,
            confidence=claim.confidence,
            half_life_days=claim.half_life_days,
            valid_from=claim.valid_from,
            valid_to=claim.valid_to,
            source_id=claim.source_id,
            raw_text=claim.raw_text,
            observed_at=claim.observed_at,
            last_confirmed_at=claim.last_confirmed_at,
            supersedes_id=claim.supersedes_id,
            version=claim.version,
        )


class ClaimHistoryResponse(BaseModel):
    """Chronological claim evolution timeline and related decisions."""

    subject: str
    predicate: str
    count: int
    claims: list[ClaimView] = Field(default_factory=list)
    decisions: list[Decision] = Field(default_factory=list)


def _resolve_subject(raw_subject: str, request: Request) -> str:
    store = request.app.state.store
    cleaned = " ".join(raw_subject.strip().lower().split())
    if not cleaned:
        return cleaned
    alias = store.aliases.get(cleaned)
    if alias is not None:
        return alias.canonical_name
    spaced = cleaned.replace("-", " ").replace("_", " ")
    alias_spaced = store.aliases.get(spaced)
    if alias_spaced is not None:
        return alias_spaced.canonical_name
    return spaced


def _resolve_predicate(raw_predicate: str, request: Request) -> str:
    settings = request.app.state.settings
    canonical = canonicalize_predicate_name(raw_predicate)
    return settings.predicate_aliases.get(canonical, canonical)


def _decisions_for_claim_ids(claim_ids: set[str], request: Request) -> list[Decision]:
    if not claim_ids:
        return []
    all_decisions = request.app.state.store.decisions.list_all()
    matched = [
        dec
        for dec in all_decisions
        if (dec.new_claim_id in claim_ids) or (dec.old_claim_id in claim_ids)
    ]
    matched.sort(key=lambda d: d.created_at)
    return matched


@router.get("/claims", response_model=list[ClaimView])
def list_claims(
    request: Request,
    subject: str | None = Query(default=None),
    predicate: str | None = Query(default=None),
    status: Status | None = Query(default=None),
) -> list[ClaimView]:
    """List claims with optional filters."""
    store = request.app.state.store
    norm_subject = _resolve_subject(subject, request) if subject else None
    norm_predicate = _resolve_predicate(predicate, request) if predicate else None
    claims = store.claims.list_all(
        status=status,
        subject=norm_subject,
        predicate=norm_predicate,
    )
    return [ClaimView.from_claim(c) for c in claims]


@router.get("/claims/history", response_model=ClaimHistoryResponse)
def get_subject_predicate_history(
    request: Request,
    subject: str = Query(..., min_length=1),
    predicate: str = Query(..., min_length=1),
) -> ClaimHistoryResponse:
    """Return full chronological history of claims for a (subject, predicate) pair."""
    store = request.app.state.store
    norm_subject = _resolve_subject(subject, request)
    norm_predicate = _resolve_predicate(predicate, request)
    claims = store.claims.list_all(subject=norm_subject, predicate=norm_predicate)
    claims.sort(key=lambda c: (c.valid_from, c.version, c.observed_at))
    claim_ids = {c.id for c in claims}
    decisions = _decisions_for_claim_ids(claim_ids, request)
    return ClaimHistoryResponse(
        subject=norm_subject,
        predicate=norm_predicate,
        count=len(claims),
        claims=[ClaimView.from_claim(c) for c in claims],
        decisions=decisions,
    )


@router.get("/claims/{claim_id}/history", response_model=ClaimHistoryResponse)
def get_claim_history(claim_id: str, request: Request) -> ClaimHistoryResponse:
    """Return the full supersession chain for a claim ID (PRD section 12)."""
    store = request.app.state.store
    target = store.claims.get(claim_id)
    if target is None:
        raise HTTPException(status_code=404, detail=f"Claim not found: {claim_id}")

    all_for_pair = store.claims.list_all(
        subject=target.subject, predicate=target.predicate
    )
    by_id = {c.id: c for c in all_for_pair}

    # Walk backward via supersedes_id and forward via reverse supersedes links.
    chain_ids: set[str] = {target.id}
    cursor: Claim | None = target
    while cursor is not None and cursor.supersedes_id:
        prev = by_id.get(cursor.supersedes_id) or store.claims.get(cursor.supersedes_id)
        if prev is None or prev.id in chain_ids:
            break
        chain_ids.add(prev.id)
        by_id[prev.id] = prev
        cursor = prev

    changed = True
    while changed:
        changed = False
        for candidate in all_for_pair:
            if candidate.supersedes_id in chain_ids and candidate.id not in chain_ids:
                chain_ids.add(candidate.id)
                changed = True

    chain = [by_id[cid] for cid in chain_ids if cid in by_id]
    chain.sort(key=lambda c: (c.valid_from, c.version, c.observed_at))
    decisions = _decisions_for_claim_ids(chain_ids, request)
    return ClaimHistoryResponse(
        subject=target.subject,
        predicate=target.predicate,
        count=len(chain),
        claims=[ClaimView.from_claim(c) for c in chain],
        decisions=decisions,
    )
