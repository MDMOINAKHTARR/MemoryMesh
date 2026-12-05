"""GET /review and POST /review/{id}/resolve endpoints for human-in-the-loop review."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from app.engine.review import (
    ResolveReviewResponse,
    ReviewDetail,
    list_review_items,
    resolve_review_item,
)
from app.store.models import ReviewResolution, ReviewStatus

router = APIRouter(prefix="/review", tags=["review"])


class ResolveReviewRequest(BaseModel):
    """Payload for POST /review/{id}/resolve."""

    resolution: ReviewResolution


@router.get("", response_model=list[ReviewDetail])
def get_review_queue(
    request: Request,
    status: ReviewStatus | None = Query(default=ReviewStatus.OPEN),
) -> list[ReviewDetail]:
    """Return review queue items (OPEN by default) hydrated with both claims and scores."""
    return list_review_items(
        store=request.app.state.store,
        status=status,
        now=request.app.state.clock(),
    )


@router.post("/{review_id}/resolve", response_model=ResolveReviewResponse)
def resolve_review(
    review_id: str,
    payload: ResolveReviewRequest,
    request: Request,
) -> ResolveReviewResponse:
    """Resolve an open review item via apply(), logging a human decision and updating trust."""
    try:
        return resolve_review_item(
            review_id=review_id,
            resolution=payload.resolution,
            store=request.app.state.store,
            settings=request.app.state.settings,
            now=request.app.state.clock(),
            event_bus=request.app.state.event_bus,
            graph_manager=request.app.state.graph,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
