"""GET /query endpoint for context-aware and point-in-time memory retrieval."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from app.engine.retriever import QueryResponse, query_memory
from app.engine.scoring import parse_as_of_timestamp
from app.store.models import Claim, Status
from benchmarks.runners.base import BenchmarkFact

router = APIRouter(tags=["query"])


class MemoryMatch(BaseModel):
    id: str
    subject: str
    predicate: str
    object: str
    source: str
    status: Status


class MemorySearchResponse(BaseModel):
    engine: str | None = None
    matches: list[MemoryMatch]


def _memory_text(claim: Claim) -> str:
    text = f"{claim.subject} {claim.predicate.replace('_', ' ')} {claim.object}"
    if claim.scope:
        scope = ", ".join(f"{key}={value}" for key, value in sorted(claim.scope.items()))
        return f"{text} ({scope})"
    return text


@router.get("/memory/search", response_model=MemorySearchResponse)
def search_active_memory(
    request: Request,
    q: str | None = Query(default=None, min_length=1, max_length=500),
    related_to: str | None = Query(default=None, min_length=1, max_length=100),
) -> MemorySearchResponse:
    """Find active claims by meaning with the same local mem0 worker used in Playground."""
    store = request.app.state.store
    if related_to is not None:
        anchor = store.claims.get(related_to)
        if anchor is None:
            raise HTTPException(404, "The selected claim no longer exists.")
        phrase = _memory_text(anchor)
    elif q and q.strip():
        phrase = q.strip()
    else:
        raise HTTPException(422, "Enter a search phrase or select a claim.")
    claims = store.claims.list_active()
    if not claims:
        return MemorySearchResponse(matches=[])
    sources = {source.id: source.type.value for source in store.sources.list_all()}
    facts = []
    for claim in claims:
        facts.append(
            BenchmarkFact(
                text=_memory_text(claim),
                source=claim.source_id,
                source_type=sources.get(claim.source_id, "unverified"),
                observed_at=claim.observed_at,
                claim_id=claim.id,
            )
        )
    found = request.app.state.mem0_index.search(facts, phrase, top_k=7 if related_to else 6)
    if found is None:
        raise HTTPException(503, "Mem0 search is unavailable. The timeline’s text filter is still available.")

    engine, hits, _ = found
    matches: list[MemoryMatch] = []
    for hit in hits:
        claim_id = (hit.get("metadata") or {}).get("claim_id")
        if claim_id == related_to:
            continue
        claim = store.claims.get(claim_id) if claim_id else None
        if claim and claim.status in (Status.CURRENT, Status.SCOPED):
            matches.append(MemoryMatch(
                id=claim.id, subject=claim.subject, predicate=claim.predicate,
                object=claim.object, source=claim.source_id, status=claim.status,
            ))
    return MemorySearchResponse(engine=engine, matches=matches[:6])


@router.get("/query", response_model=QueryResponse)
def query_claims(
    request: Request,
    q: str = Query(..., min_length=1),
    scope: str | None = Query(default=None),
    as_of: str | None = Query(default=None),
    top_k: int | None = Query(default=None, ge=1, le=50),
) -> QueryResponse:
    """Retrieve ranked supporting claims, open conflicts, and a grounded answer."""
    if not q.strip():
        raise HTTPException(422, "Enter a question.")
    if as_of and as_of.strip():
        try:
            parse_as_of_timestamp(as_of)
        except ValueError:
            raise HTTPException(422, "Use an ISO 8601 date or timestamp for as_of.") from None
    return query_memory(
        q=q.strip(),
        scope=scope,
        as_of=as_of,
        top_k=top_k,
        now=request.app.state.clock(),
        store=request.app.state.store,
        llm=request.app.state.llm,
        embeddings=request.app.state.embeddings,
        settings=request.app.state.settings,
    )
