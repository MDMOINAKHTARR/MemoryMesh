"""Health endpoint returning runtime configuration and database readiness."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.store.models import utc_now_iso

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Structured health check response consumed by the UI and CLI."""

    status: str
    service: str
    version: str
    llm_provider: str
    llm_model: str
    embedding_model: str
    db_ready: bool
    tables: list[str]
    predicates_count: int
    source_priors_count: int
    timestamp: str


@router.get("/health", response_model=HealthResponse)
def health_check(request: Request) -> HealthResponse:
    """Return service health, SQLite table status, and active provider metadata."""
    settings = request.app.state.settings
    store = request.app.state.store
    tables = store.db.list_tables()
    predicates = store.predicates.list_all()
    priors = store.sources.list_priors()
    return HealthResponse(
        status="ok",
        service="memorymesh",
        version="0.1.0",
        llm_provider=settings.llm_provider,
        llm_model=settings.resolved_model(),
        embedding_model=settings.embedding_model,
        db_ready=len(tables) >= 6,
        tables=tables,
        predicates_count=len(predicates),
        source_priors_count=len(priors),
        timestamp=utc_now_iso(),
    )
