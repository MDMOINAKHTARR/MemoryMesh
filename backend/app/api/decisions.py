"""GET /decisions endpoint returning the immutable decision audit log with filters."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request

from app.store.models import Action, Decision

router = APIRouter(tags=["decisions"])


@router.get("/decisions", response_model=list[Decision])
def list_decisions(
    request: Request,
    action: Action | None = Query(default=None),
    source: str | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1),
) -> list[Decision]:
    """List decisions filtered optionally by action and source."""
    settings = request.app.state.settings
    store = request.app.state.store
    api_cfg = settings.engine.decisions_api
    effective_limit = (
        min(limit, api_cfg.max_limit) if limit is not None else api_cfg.default_limit
    )
    return store.decisions.list_all(
        action=action,
        source=source,
        limit=effective_limit,
    )
