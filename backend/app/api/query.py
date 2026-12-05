"""GET /query endpoint for context-aware and point-in-time memory retrieval."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request

from app.engine.retriever import QueryResponse, query_memory

router = APIRouter(tags=["query"])


@router.get("/query", response_model=QueryResponse)
def query_claims(
    request: Request,
    q: str = Query(..., min_length=1),
    scope: str | None = Query(default=None),
    as_of: str | None = Query(default=None),
    top_k: int | None = Query(default=None, ge=1, le=50),
) -> QueryResponse:
    """Retrieve ranked supporting claims, open conflicts, and a grounded answer."""
    return query_memory(
        q=q,
        scope=scope,
        as_of=as_of,
        top_k=top_k,
        now=request.app.state.clock(),
        store=request.app.state.store,
        llm=request.app.state.llm,
        embeddings=request.app.state.embeddings,
        settings=request.app.state.settings,
    )
