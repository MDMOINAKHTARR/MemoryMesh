"""Health endpoint returning runtime configuration and database readiness."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.store.models import utc_now_iso

router = APIRouter(tags=["health"])

# Protocol metadata and required core SQLite tables from PRD section 11.
_SERVICE_NAME = "memorymesh"
_SERVICE_VERSION = "0.1.0"
_REQUIRED_CORE_TABLES = frozenset(
    {"sources", "claims", "claim_links", "decisions", "review_queue", "predicates"}
)


class HealthResponse(BaseModel):
    """Structured health check response consumed by the UI and CLI."""

    status: str
    service: str
    version: str
    llm_provider: str
    llm_active_provider: str
    llm_model: str
    llm_fallback_used: bool = False
    llm_last_error: str | None = None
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
    llm = request.app.state.llm
    tables = store.db.list_tables()
    predicates = store.predicates.list_all()
    priors = store.sources.list_priors()
    return HealthResponse(
        status="ok",
        service=_SERVICE_NAME,
        version=_SERVICE_VERSION,
        llm_provider=settings.llm_provider,
        llm_active_provider=getattr(llm, "provider_name", settings.llm_provider),
        llm_model=getattr(llm, "model", settings.resolved_model()),
        llm_fallback_used=bool(getattr(llm, "fallback_used", False)),
        llm_last_error=getattr(llm, "last_error", None),
        embedding_model=settings.embedding_model,
        db_ready=_REQUIRED_CORE_TABLES.issubset(set(tables)),
        tables=tables,
        predicates_count=len(predicates),
        source_priors_count=len(priors),
        timestamp=utc_now_iso(),
    )
