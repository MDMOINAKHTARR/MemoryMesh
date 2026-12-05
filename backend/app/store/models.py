"""Typed Pydantic v2 models matching the SQLite schema in PRD section 11."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field

ClaimStatus = Literal["CURRENT", "HISTORICAL", "QUARANTINED", "SCOPED", "REJECTED"]
LinkKind = Literal["DEPENDS_ON", "SUPERSEDES", "CONTRADICTS", "SCOPED_TO"]
DecisionAction = Literal[
    "INSERT",
    "REINFORCE",
    "REPLACE",
    "MODIFY",
    "COEXIST",
    "REJECT",
    "QUARANTINE",
]
ConflictType = Literal[
    "NONE",
    "UPDATE",
    "SOURCE_DISAGREEMENT",
    "CONTEXT_DIFFERENCE",
    "REFINEMENT",
    "DUPLICATE",
    "POISON_SUSPECT",
]
ResolvedBy = Literal["engine", "human"]
ReviewKind = Literal["CONFLICT", "RECHECK", "POISON"]
ReviewStatus = Literal["OPEN", "RESOLVED"]
Cardinality = Literal["ONE", "MANY"]
SourceType = Literal["official", "human", "agent", "unverified"]


def utc_now_iso() -> str:
    """Return the current UTC time as an ISO-8601 string with Z suffix."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def new_id(prefix: str = "") -> str:
    """Generate a compact unique identifier with an optional prefix."""
    token = uuid4().hex[:12]
    return f"{prefix}_{token}" if prefix else token


class SourceTypePrior(BaseModel):
    """Beta prior parameters for a source type (prior strength 4)."""

    type: SourceType
    prior: float
    alpha: float
    beta: float


class Source(BaseModel):
    """A provenance source tracked with Beta trust parameters."""

    id: str = Field(default_factory=lambda: new_id("src"))
    name: str
    type: SourceType
    alpha: float = 2.0
    beta: float = 1.0
    created_at: str = Field(default_factory=utc_now_iso)

    @property
    def trust(self) -> float:
        """Expected trust value alpha / (alpha + beta)."""
        total = self.alpha + self.beta
        return self.alpha / total if total > 0 else 0.5


class Claim(BaseModel):
    """Atomic memory triple with temporal validity, scope, and provenance."""

    id: str = Field(default_factory=lambda: new_id("clm"))
    subject: str
    predicate: str
    object: str
    scope: dict[str, Any] = Field(default_factory=dict)
    status: ClaimStatus = "CURRENT"
    confidence: float = 0.8
    half_life_days: float | None = None
    valid_from: str = Field(default_factory=utc_now_iso)
    valid_to: str | None = None
    source_id: str
    raw_text: str
    observed_at: str = Field(default_factory=utc_now_iso)
    last_confirmed_at: str = Field(default_factory=utc_now_iso)
    supersedes_id: str | None = None
    embedding: bytes | None = None
    version: int = 1


class ClaimLink(BaseModel):
    """Directed edge between two claims."""

    from_id: str
    to_id: str
    kind: LinkKind


class Decision(BaseModel):
    """Immutable audit record for every memory change."""

    id: str = Field(default_factory=lambda: new_id("dec"))
    created_at: str = Field(default_factory=utc_now_iso)
    action: DecisionAction
    conflict_type: str = "NONE"
    new_claim_id: str | None = None
    old_claim_id: str | None = None
    score_new: float | None = None
    score_old: float | None = None
    margin: float | None = None
    reason: str
    resolved_by: ResolvedBy = "engine"


class ReviewItem(BaseModel):
    """Human review queue item for conflicts, poisoning, or dependency rechecks."""

    id: str = Field(default_factory=lambda: new_id("rev"))
    decision_id: str
    kind: ReviewKind
    status: ReviewStatus = "OPEN"
    suggested_action: str
    resolution: str | None = None
    resolved_at: str | None = None


class Predicate(BaseModel):
    """Predicate metadata defining cardinality and confidence decay half-life."""

    name: str
    cardinality: Cardinality
    half_life_days: float | None = None
