"""POST /ingest endpoint turning free text into claims and logged decisions."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import AliasChoices, BaseModel, Field

from app.engine.pipeline import IngestResult, ingest
from app.store.models import SourceType

router = APIRouter(tags=["ingest"])


class IngestRequest(BaseModel):
    """Input payload for POST /ingest."""

    text: str = Field(..., min_length=1)
    source_id: str = Field(
        ...,
        min_length=1,
        validation_alias=AliasChoices("source_id", "source"),
    )
    source_type: SourceType = SourceType.AGENT
    observed_at: str | None = None
    context: dict[str, str] = Field(default_factory=dict)


@router.post("/ingest", response_model=IngestResult)
def ingest_text(payload: IngestRequest, request: Request) -> IngestResult:
    """Ingest free text, resolve conflicts deterministically, and return decisions."""
    return ingest(
        text=payload.text,
        source_id=payload.source_id,
        source_type=payload.source_type,
        observed_at=payload.observed_at,
        context=payload.context,
        store=request.app.state.store,
        llm=request.app.state.llm,
        embeddings=request.app.state.embeddings,
        settings=request.app.state.settings,
        event_bus=request.app.state.event_bus,
        graph_manager=request.app.state.graph,
    )
