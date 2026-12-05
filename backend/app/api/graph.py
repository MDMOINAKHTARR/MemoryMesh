"""GET /graph and GET /claims/{id}/history endpoints backed by NetworkX over SQLite."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from app.engine.graph import ClaimHistoryResponse, GraphResponse
from app.engine.scoring import ConfidenceCurveResponse, build_confidence_curve

router = APIRouter(tags=["graph"])


@router.get("/graph", response_model=GraphResponse)
def get_graph(
    request: Request,
    as_of: str | None = Query(default=None),
) -> GraphResponse:
    """Return memory graph nodes and directed edges, optionally as of a past date."""
    return request.app.state.graph.get_graph_view(
        store=request.app.state.store,
        as_of=as_of,
        now=request.app.state.clock(),
    )


@router.get("/claims/{claim_id}/history", response_model=ClaimHistoryResponse)
def get_claim_history(claim_id: str, request: Request) -> ClaimHistoryResponse:
    """Return the full supersession chain containing claim_id ordered oldest to newest."""
    try:
        return request.app.state.graph.get_claim_history(
            claim_id=claim_id,
            store=request.app.state.store,
            now=request.app.state.clock(),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/claims/{claim_id}/confidence-curve", response_model=ConfidenceCurveResponse)
def get_claim_confidence_curve(
    claim_id: str, request: Request
) -> ConfidenceCurveResponse:
    """Return decay curve points including reconfirmation spikes for claim_id."""
    try:
        return build_confidence_curve(
            claim_id=claim_id,
            store=request.app.state.store,
            settings=request.app.state.settings,
            now=request.app.state.clock(),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
