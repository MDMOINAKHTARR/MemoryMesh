"""POST /ingest endpoint turning free text into claims and logged decisions."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import AliasChoices, BaseModel, Field, StringConstraints, field_validator, model_validator

from app.engine.pipeline import IngestResult, ingest
from app.engine.retriever import parse_scope_param
from app.engine.normalizer import canonicalize_predicate_name
from app.engine.scoring import parse_iso_timestamp
from app.store.models import ExtractedClaim, SourceType

router = APIRouter(tags=["ingest"])
NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class StructuredClaimInput(BaseModel):
    subject: NonBlank
    predicate: NonBlank
    object: NonBlank

    @field_validator("predicate")
    @classmethod
    def _validate_predicate(cls, value: str) -> str:
        if not canonicalize_predicate_name(value):
            raise ValueError("Property must contain letters or numbers.")
        return value


class IngestRequest(BaseModel):
    """Input payload for POST /ingest."""

    text: NonBlank | None = None
    claim: StructuredClaimInput | None = None
    source_id: NonBlank = Field(
        ...,
        min_length=1,
        validation_alias=AliasChoices("source_id", "source"),
    )
    source_type: SourceType = SourceType.AGENT
    observed_at: str | None = None
    context: dict[str, str] = Field(default_factory=dict)
    scope: dict[str, str] | str | None = None
    depends_on: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _require_claim(self) -> IngestRequest:
        if self.text is None and self.claim is None:
            raise ValueError("Provide claim text or a subject, property, and value.")
        return self

    @field_validator("observed_at")
    @classmethod
    def _validate_observed_at(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return parse_iso_timestamp(value).isoformat().replace("+00:00", "Z")

    @field_validator("depends_on", mode="before")
    @classmethod
    def _coerce_depends_on(cls, value: object) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [value] if value.strip() else []
        if isinstance(value, list):
            return [str(v) for v in value if str(v).strip()]
        return []


@router.post("/ingest", response_model=IngestResult)
def ingest_text(payload: IngestRequest, request: Request) -> IngestResult:
    """Ingest free text, resolve conflicts deterministically, and return decisions."""
    settings = request.app.state.settings
    context = dict(payload.context)
    if payload.scope:
        context.update(parse_scope_param(payload.scope, settings))
    structured = (
        ExtractedClaim(**payload.claim.model_dump(), scope=context) if payload.claim else None
    )
    text = payload.text
    if text is None and structured is not None:
        text = f"{structured.subject} · {structured.predicate}: {structured.object}"
    assert text is not None  # enforced by IngestRequest
    return ingest(
        text=text,
        source_id=payload.source_id,
        source_type=payload.source_type,
        observed_at=payload.observed_at,
        context=context,
        depends_on=payload.depends_on,
        structured_claim=structured,
        store=request.app.state.store,
        llm=request.app.state.llm,
        embeddings=request.app.state.embeddings,
        settings=request.app.state.settings,
        event_bus=request.app.state.event_bus,
        graph_manager=request.app.state.graph,
    )
