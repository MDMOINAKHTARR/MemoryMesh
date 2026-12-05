"""GET /review and POST /review/{id}/resolve endpoints for human/agent conflict resolution."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.engine.review import (
    ResolveReviewResponse,
    ReviewQueueItemView,
    list_review_items,
    resolve_review_item,
)
from app.store.models import ReviewStatus

router = APIRouter(tags=["review"])


class ResolveReviewRequest(BaseModel):
    """Input payload for POST /review/{item_id}/resolve."""

    resolution: str = Field(
        ...,
        min_length=1,
        description="Resolution action: approve_new, keep_old, coexist, or dismiss",
    )


@router.get("/review", response_model=list[ReviewQueueItemView])
def get_review_queue(
    request: Request,
    status: ReviewStatus | None = Query(default=ReviewStatus.OPEN),
) -> list[ReviewQueueItemView]:
    """List review queue items (defaults to OPEN items)."""
    return list_review_items(request.app.state.store, status=status)


@router.post("/review/{item_id}/resolve", response_model=ResolveReviewResponse)
def resolve_review(
    item_id: str,
    payload: ResolveReviewRequest,
    request: Request,
) -> ResolveReviewResponse:
    """Resolve an open review item, updating claims, decisions, and source trust."""
    try:
        return resolve_review_item(
            item_id=item_id,
            resolution=payload.resolution,
            store=request.app.state.store,
            settings=request.app.state.settings,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
