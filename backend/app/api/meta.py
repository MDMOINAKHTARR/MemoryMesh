"""GET /meta endpoint exposing shared enums, labels, colors, thresholds, priors, and predicates."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.config import EdgeStyleConfig, ThresholdsConfig
from app.store.models import (
    Action,
    Cardinality,
    ConflictType,
    LinkKind,
    Predicate,
    SourceType,
    SourceTypePrior,
    Status,
    Volatility,
)

router = APIRouter(tags=["meta"])


class MetaResponse(BaseModel):
    """Single source of truth for frontend enums, labels, colors, thresholds, and registries."""

    statuses: list[str]
    actions: list[str]
    conflict_types: list[str]
    link_kinds: list[str]
    source_types: list[str]
    cardinalities: list[str]
    volatilities: list[str]
    status_colors: dict[str, str] = Field(default_factory=dict)
    status_labels: dict[str, str] = Field(default_factory=dict)
    status_roles: dict[str, list[str]] = Field(default_factory=dict)
    action_labels: dict[str, str] = Field(default_factory=dict)
    action_colors: dict[str, str] = Field(default_factory=dict)
    conflict_labels: dict[str, str] = Field(default_factory=dict)
    edge_styles: dict[str, EdgeStyleConfig] = Field(default_factory=dict)
    thresholds: ThresholdsConfig
    source_type_priors: list[SourceTypePrior] = Field(default_factory=list)
    predicates: list[Predicate] = Field(default_factory=list)
    llm_provider: str
    offline_mode: bool


@router.get("/meta", response_model=MetaResponse)
def get_meta(request: Request) -> MetaResponse:
    """Return engine enums, visual metadata, thresholds, priors, and predicate registry."""
    settings = request.app.state.settings
    store = request.app.state.store
    ui_meta = settings.engine.ui_meta
    provider = settings.llm_provider or settings.engine.llm.provider
    return MetaResponse(
        statuses=[item.value for item in Status],
        actions=[item.value for item in Action],
        conflict_types=[item.value for item in ConflictType],
        link_kinds=[item.value for item in LinkKind],
        source_types=[item.value for item in SourceType],
        cardinalities=[item.value for item in Cardinality],
        volatilities=[item.value for item in Volatility],
        status_colors=ui_meta.status_colors,
        status_labels=ui_meta.status_labels,
        status_roles=ui_meta.status_roles,
        action_labels=ui_meta.action_labels,
        action_colors=ui_meta.action_colors,
        conflict_labels=ui_meta.conflict_labels,
        edge_styles=ui_meta.edge_styles,
        thresholds=settings.thresholds,
        source_type_priors=store.sources.list_priors(),
        predicates=store.predicates.list_all(),
        llm_provider=provider,
        offline_mode=(provider == "none"),
    )
