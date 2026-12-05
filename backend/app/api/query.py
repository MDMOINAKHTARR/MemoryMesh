"""GET /query endpoint for context-aware and temporal (as_of) retrieval."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from app.engine.retriever import QueryResponse, parse_scope_param, query_memory

router = APIRouter(tags=["query"])


@router.get("/query", response_model=QueryResponse)
def query_claims(
    request: Request,
    q: str = Query(..., min_length=1, description="Natural-language question"),
    scope: str | None = Query(
        default=None,
        description="Optional scope filter as JSON object or key=value pairs",
    ),
    as_of: str | None = Query(
        default=None,
        description="Optional ISO-8601 date or timestamp for point-in-time retrieval",
    ),
    top_k: int | None = Query(default=None, ge=1, le=50),
) -> QueryResponse:
    """Return a grounded answer, supporting claims, confidence, and open conflicts."""
    try:
        parsed_scope = parse_scope_param(scope)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid scope parameter: {exc}") from exc

    try:
        return query_memory(
            question=q,
            store=request.app.state.store,
            embeddings=request.app.state.embeddings,
            settings=request.app.state.settings,
            llm=request.app.state.llm,
            scope=parsed_scope or None,
            as_of=as_of,
            top_k=top_k,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
