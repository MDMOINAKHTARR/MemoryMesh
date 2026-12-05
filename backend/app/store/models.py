"""Typed Pydantic v2 models and shared StrEnums matching PRD sections 5, 11, and 12."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


class Status(StrEnum):
    """Lifecycle status of a claim (PRD section 5)."""

    CURRENT = "CURRENT"
    HISTORICAL = "HISTORICAL"
    QUARANTINED = "QUARANTINED"
    SCOPED = "SCOPED"
    REJECTED = "REJECTED"


class Action(StrEnum):
    """Decision action taken when ingesting a claim (PRD section 7)."""

    INSERT = "INSERT"
    REINFORCE = "REINFORCE"
    REPLACE = "REPLACE"
    MODIFY = "MODIFY"
    COEXIST = "COEXIST"
    REJECT = "REJECT"
    QUARANTINE = "QUARANTINE"


class ConflictType(StrEnum):
    """Typed conflict classification (PRD section 5)."""

    NONE = "NONE"
    UPDATE = "UPDATE"
    SOURCE_DISAGREEMENT = "SOURCE_DISAGREEMENT"
    CONTEXT_DIFFERENCE = "CONTEXT_DIFFERENCE"
    REFINEMENT = "REFINEMENT"
    DUPLICATE = "DUPLICATE"
    POISON_SUSPECT = "POISON_SUSPECT"


class RelationType(StrEnum):
    """Pairwise relation between a new claim and an existing candidate (PRD section 12)."""

    SAME = "SAME"
    REFINES = "REFINES"
    CONTRADICTS = "CONTRADICTS"
    DIFFERENT_CONTEXT = "DIFFERENT_CONTEXT"
    UNRELATED = "UNRELATED"


class LinkKind(StrEnum):
    """Directed edge kind in claim_links (PRD section 11)."""

    DEPENDS_ON = "DEPENDS_ON"
    SUPERSEDES = "SUPERSEDES"
    CONTRADICTS = "CONTRADICTS"
    SCOPED_TO = "SCOPED_TO"


class ResolvedBy(StrEnum):
    """Actor that produced or resolved a decision."""

    ENGINE = "engine"
    HUMAN = "human"


class ReviewKind(StrEnum):
    """Category of a review queue entry (PRD section 11)."""

    CONFLICT = "CONFLICT"
    RECHECK = "RECHECK"
    POISON = "POISON"


class ReviewStatus(StrEnum):
    """Status of a review queue item."""

    OPEN = "OPEN"
    RESOLVED = "RESOLVED"


class Cardinality(StrEnum):
    """Predicate cardinality controlling value contradiction rules (PRD section 5)."""

    ONE = "ONE"
    MANY = "MANY"


class Volatility(StrEnum):
    """Predicate volatility class mapping to confidence half-life (PRD section 5)."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class SourceType(StrEnum):
    """Source reliability tier for Beta trust priors (PRD section 8)."""

    OFFICIAL = "official"
    HUMAN = "human"
    AGENT = "agent"
    UNVERIFIED = "unverified"


class FeedbackOutcome(StrEnum):
    """Outcome submitted via POST /feedback to update source Beta trust."""

    CONFIRMED = "confirmed"
    REFUTED = "refuted"


class ReviewResolution(StrEnum):
    """Human resolution choice submitted via POST /review/{id}/resolve."""

    APPROVE_NEW = "approve_new"
    KEEP_OLD = "keep_old"
    COEXIST = "coexist"


# Backward-compatible type aliases for Phase 0 callers.
ClaimStatus = Status
DecisionAction = Action

# Protocol constant: compact 12-hex-char suffix for readable prefixed IDs.
_ID_HEX_LENGTH = 12


def utc_now_iso() -> str:
    """Return the current UTC time as an ISO-8601 string with Z suffix."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def new_id(prefix: str = "") -> str:
    """Generate a compact unique identifier with an optional prefix."""
    token = uuid4().hex[:_ID_HEX_LENGTH]
    return f"{prefix}_{token}" if prefix else token


class SourceTypePrior(BaseModel):
    """Beta prior parameters for a source type."""

    type: SourceType
    prior: float
    alpha: float
    beta: float


class Source(BaseModel):
    """A provenance source tracked with Beta trust parameters."""

    id: str = Field(default_factory=lambda: new_id("src"))
    name: str
    type: SourceType
    # Schema fallback defaults matching PRD section 11 (overridden by source_type_priors on creation).
    alpha: float = 2.0
    beta: float = 1.0
    created_at: str = Field(default_factory=utc_now_iso)

    @property
    def trust(self) -> float:
        """Expected trust value alpha / (alpha + beta)."""
        total = self.alpha + self.beta
        # Mathematical neutral midpoint 0.5 when alpha + beta == 0.
        return self.alpha / total if total > 0 else 0.5


class ExtractedClaim(BaseModel):
    """Structured claim emitted by claim extraction (PRD section 12)."""

    subject: str = Field(..., min_length=1)
    predicate: str = Field(..., min_length=1)
    object: str = Field(..., min_length=1)
    scope: dict[str, str] = Field(default_factory=dict)
    valid_from: str | None = None
    negation: bool = False
    # Unit probability bounds [0.0, 1.0]; fallback extractor sets certainty from engine.yaml.
    certainty: float = Field(default=1.0, ge=0.0, le=1.0)
    depends_on_text: str | None = None


class ExtractionResponse(BaseModel):
    """JSON envelope validated against LLM claim extraction output (PRD section 12)."""

    claims: list[ExtractedClaim] = Field(default_factory=list)


class ClassificationResponse(BaseModel):
    """JSON envelope validated against LLM relation classification output (PRD section 12)."""

    relation: RelationType
    rationale: str = ""


class PredicateProposalResponse(BaseModel):
    """JSON envelope validated against LLM unknown-predicate proposal output."""

    cardinality: Cardinality
    volatility: Volatility
    rationale: str = ""


class QueryAnswerResponse(BaseModel):
    """JSON envelope validated against LLM grounded query answer output."""

    answer: str
    cited_claim_ids: list[str] = Field(default_factory=list)


class TrustEvent(BaseModel):
    """Audit record for a source Beta trust change triggered by feedback or review."""

    id: str = Field(default_factory=lambda: new_id("tev"))
    source_id: str
    claim_id: str | None = None
    outcome: FeedbackOutcome
    alpha_before: float
    alpha_after: float
    beta_before: float
    beta_after: float
    trust_before: float
    trust_after: float
    note: str | None = None
    created_at: str = Field(default_factory=utc_now_iso)


class Claim(BaseModel):
    """Atomic memory triple with temporal validity, scope, and provenance."""

    id: str = Field(default_factory=lambda: new_id("clm"))
    subject: str
    predicate: str
    object: str
    scope: dict[str, Any] = Field(default_factory=dict)
    status: Status = Status.CURRENT
    # Unit probability upper bound default; applier computes actual confidence from source trust * certainty.
    confidence: float = 1.0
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
    needs_recheck: bool = False


class CandidateMatch(BaseModel):
    """Candidate existing claim returned by candidate search with real cosine similarity."""

    claim: Claim
    similarity: float
    matched_by: str


class ClaimLink(BaseModel):
    """Directed edge between two claims."""

    from_id: str
    to_id: str
    kind: LinkKind


class ClaimProvenance(BaseModel):
    """Additional reinforcing provenance record for an existing claim."""

    claim_id: str
    source_id: str
    raw_text: str
    observed_at: str


class EntityAlias(BaseModel):
    """Canonical entity alias mapping persisted in SQLite."""

    alias: str
    canonical_name: str
    created_at: str = Field(default_factory=utc_now_iso)


class Decision(BaseModel):
    """Immutable audit record for every memory change."""

    id: str = Field(default_factory=lambda: new_id("dec"))
    created_at: str = Field(default_factory=utc_now_iso)
    action: Action
    conflict_type: ConflictType = ConflictType.NONE
    new_claim_id: str | None = None
    old_claim_id: str | None = None
    source_id: str | None = None
    score_new: float | None = None
    score_old: float | None = None
    margin: float | None = None
    reason: str
    diff: dict[str, Any] | None = None
    resolved_by: ResolvedBy = ResolvedBy.ENGINE


class ReviewItem(BaseModel):
    """Human review queue item for conflicts, poisoning, or dependency rechecks."""

    id: str = Field(default_factory=lambda: new_id("rev"))
    decision_id: str
    kind: ReviewKind
    status: ReviewStatus = ReviewStatus.OPEN
    suggested_action: str
    resolution: str | None = None
    resolved_at: str | None = None
    target_claim_id: str | None = None
    reason: str | None = None


class Predicate(BaseModel):
    """Predicate metadata defining cardinality, volatility, and confidence decay half-life."""

    name: str
    cardinality: Cardinality
    half_life_days: float | None = None
    volatility: Volatility = Volatility.MEDIUM
    auto_added: bool = False
