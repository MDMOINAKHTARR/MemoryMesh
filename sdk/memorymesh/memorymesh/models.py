"""Typed data models returned by the MemoryMesh Python SDK."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class DecisionRecord:
    """Audit record describing how MemoryMesh resolved an incoming claim."""

    id: str
    action: str
    conflict_type: str
    reason: str
    created_at: str = ""
    new_claim_id: str | None = None
    old_claim_id: str | None = None
    source_id: str | None = None
    score_new: float | None = None
    score_old: float | None = None
    margin: float | None = None
    resolved_by: str = "engine"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DecisionRecord:
        """Construct a DecisionRecord from an API JSON object."""
        return cls(
            id=str(data.get("id", "")),
            action=str(data.get("action", "")),
            conflict_type=str(data.get("conflict_type", "NONE")),
            reason=str(data.get("reason", "")),
            created_at=str(data.get("created_at", "")),
            new_claim_id=data.get("new_claim_id"),
            old_claim_id=data.get("old_claim_id"),
            source_id=data.get("source_id"),
            score_new=data.get("score_new"),
            score_old=data.get("score_old"),
            margin=data.get("margin"),
            resolved_by=str(data.get("resolved_by", "engine")),
        )


@dataclass(slots=True)
class IngestResponse:
    """Result returned by Mesh.add() containing logged conflict decisions."""

    source_id: str
    extractor: str
    extracted_count: int
    decisions: list[DecisionRecord] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def primary_action(self) -> str | None:
        """Return the first decision action if any claim was extracted."""
        return self.decisions[0].action if self.decisions else None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> IngestResponse:
        """Construct an IngestResponse from POST /ingest JSON."""
        return cls(
            source_id=str(data.get("source_id", "")),
            extractor=str(data.get("extractor", "")),
            extracted_count=int(data.get("extracted_count", 0)),
            decisions=[
                DecisionRecord.from_dict(d) for d in data.get("decisions", [])
            ],
            warnings=list(data.get("warnings", [])),
        )


@dataclass(slots=True)
class SupportingClaim:
    """A claim supporting an answer returned by Mesh.ask() or Mesh.history()."""

    id: str
    subject: str
    predicate: str
    object: str
    status: str
    confidence: float
    valid_from: str
    source_id: str
    scope: dict[str, Any] = field(default_factory=dict)
    effective_confidence: float | None = None
    valid_to: str | None = None
    raw_text: str = ""
    observed_at: str = ""
    version: int = 1
    score: float | None = None
    supersedes_id: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SupportingClaim:
        """Construct a SupportingClaim from an API claim object."""
        conf = float(data.get("confidence", 0.0))
        eff = data.get("effective_confidence")
        return cls(
            id=str(data.get("id", "")),
            subject=str(data.get("subject", "")),
            predicate=str(data.get("predicate", "")),
            object=str(data.get("object", "")),
            status=str(data.get("status", "")),
            confidence=conf,
            effective_confidence=float(eff) if eff is not None else conf,
            valid_from=str(data.get("valid_from", "")),
            valid_to=data.get("valid_to"),
            source_id=str(data.get("source_id", "")),
            scope=dict(data.get("scope") or {}),
            raw_text=str(data.get("raw_text", "")),
            observed_at=str(data.get("observed_at", "")),
            version=int(data.get("version", 1)),
            score=float(data["score"]) if data.get("score") is not None else None,
            supersedes_id=data.get("supersedes_id"),
        )


@dataclass(slots=True)
class OpenConflict:
    """An open quarantined conflict relevant to a query."""

    claim_id: str
    subject: str
    predicate: str
    object: str
    status: str
    source_id: str
    review_item_id: str | None = None
    decision_id: str | None = None
    reason: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> OpenConflict:
        """Construct an OpenConflict from GET /query open_conflicts entry."""
        return cls(
            claim_id=str(data.get("claim_id", data.get("new_claim_id", ""))),
            subject=str(data.get("subject", "")),
            predicate=str(data.get("predicate", "")),
            object=str(data.get("object", data.get("new_object", ""))),
            status=str(data.get("status", "QUARANTINED")),
            source_id=str(data.get("source_id", data.get("new_source_id", ""))),
            review_item_id=data.get("review_item_id", data.get("review_id")),
            decision_id=data.get("decision_id"),
            reason=data.get("reason"),
        )


@dataclass(slots=True)
class QueryAnswer:
    """Grounded answer returned by Mesh.ask() with supporting claims and confidence."""

    answer: str
    supporting_claims: list[SupportingClaim]
    confidence: float
    question: str = ""
    as_of: str | None = None
    scope: dict[str, str] = field(default_factory=dict)
    open_conflicts: list[OpenConflict] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> QueryAnswer:
        """Construct a QueryAnswer from GET /query JSON."""
        return cls(
            question=str(data.get("question", data.get("query", ""))),
            answer=str(data.get("answer", "")),
            confidence=float(
                data.get(
                    "confidence",
                    (
                        data.get("supporting_claims", [{}])[0].get(
                            "effective_confidence", 0.0
                        )
                        if data.get("supporting_claims")
                        else 0.0
                    ),
                )
            ),
            as_of=data.get("as_of"),
            scope=dict(data.get("scope") or {}),
            supporting_claims=[
                SupportingClaim.from_dict(c) for c in data.get("supporting_claims", [])
            ],
            open_conflicts=[
                OpenConflict.from_dict(oc) for oc in data.get("open_conflicts", [])
            ],
        )


@dataclass(slots=True)
class HistoryResponse:
    """Chronological supersession timeline returned by Mesh.history()."""

    subject: str
    predicate: str
    claims: list[SupportingClaim] = field(default_factory=list)
    decisions: list[DecisionRecord] = field(default_factory=list)

    @property
    def count(self) -> int:
        """Number of historical and active claim versions in the timeline."""
        return len(self.claims)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HistoryResponse:
        """Construct a HistoryResponse from GET /claims/history JSON."""
        return cls(
            subject=str(data.get("subject", "")),
            predicate=str(data.get("predicate", "")),
            claims=[SupportingClaim.from_dict(c) for c in data.get("claims", [])],
            decisions=[DecisionRecord.from_dict(d) for d in data.get("decisions", [])],
        )


@dataclass(slots=True)
class ConflictItem:
    """An open review queue item awaiting human or agent resolution."""

    id: str
    decision_id: str
    kind: str
    status: str
    suggested_action: str
    reason: str | None = None
    score_new: float | None = None
    score_old: float | None = None
    margin: float | None = None
    new_claim: SupportingClaim | None = None
    old_claim: SupportingClaim | None = None
    resolution: str | None = None
    resolved_at: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ConflictItem:
        """Construct a ConflictItem from GET /review JSON."""
        new_c = data.get("new_claim")
        old_c = data.get("old_claim")
        return cls(
            id=str(data.get("id", "")),
            decision_id=str(data.get("decision_id", "")),
            kind=str(data.get("kind", "")),
            status=str(data.get("status", "OPEN")),
            suggested_action=str(data.get("suggested_action", "")),
            reason=data.get("reason"),
            score_new=data.get("score_new"),
            score_old=data.get("score_old"),
            margin=data.get("margin"),
            new_claim=SupportingClaim.from_dict(new_c) if new_c else None,
            old_claim=SupportingClaim.from_dict(old_c) if old_c else None,
            resolution=data.get("resolution"),
            resolved_at=data.get("resolved_at"),
        )


@dataclass(slots=True)
class TrustUpdate:
    """Source Beta trust update emitted when resolving a review item."""

    source_id: str
    outcome: str
    trust_before: float
    trust_after: float
    alpha: float
    beta: float

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TrustUpdate:
        """Construct a TrustUpdate from POST /review/{id}/resolve JSON."""
        return cls(
            source_id=str(data.get("source_id", "")),
            outcome=str(data.get("outcome", "")),
            trust_before=float(data.get("trust_before", 0.0)),
            trust_after=float(data.get("trust_after", 0.0)),
            alpha=float(data.get("alpha", data.get("alpha_after", 0.0))),
            beta=float(data.get("beta", data.get("beta_after", 0.0))),
        )


@dataclass(slots=True)
class ResolutionResult:
    """Result returned by Mesh.resolve() after resolving a conflict item."""

    item_id: str
    status: str
    resolution: str
    decision: DecisionRecord
    trust_updates: list[TrustUpdate] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ResolutionResult:
        """Construct a ResolutionResult from POST /review/{id}/resolve JSON."""
        item = data.get("item") or {}
        trust_updates = data.get("trust_updates") or []
        trust_event = data.get("trust_event")
        if not trust_updates and trust_event:
            trust_updates = [trust_event]
        return cls(
            item_id=str(item.get("id", data.get("review_id", ""))),
            status=str(item.get("status", "RESOLVED")),
            resolution=str(data.get("resolution", "")),
            decision=DecisionRecord.from_dict(data.get("decision") or {}),
            trust_updates=[
                TrustUpdate.from_dict(tu) for tu in trust_updates
            ],
        )
