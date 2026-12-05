"""MemoryMesh Phase 1 core conflict-aware ingestion engine."""

from app.engine.applier import apply
from app.engine.candidates import build_claim_embedding_text, find_candidates
from app.engine.classifier import classify
from app.engine.decider import DecisionPlan, decide, decide_insert
from app.engine.extractor import ExtractionOutcome, extract_claims, fallback_extract_claims
from app.engine.normalizer import normalize_claim, normalize_entity, normalize_predicate
from app.engine.pipeline import IngestResult, ingest
from app.engine.scoring import (
    compute_poison_score,
    effective_confidence,
    parse_iso_timestamp,
    reinforced_confidence,
)

__all__ = [
    "DecisionPlan",
    "ExtractionOutcome",
    "IngestResult",
    "apply",
    "build_claim_embedding_text",
    "classify",
    "compute_poison_score",
    "decide",
    "decide_insert",
    "effective_confidence",
    "extract_claims",
    "fallback_extract_claims",
    "find_candidates",
    "ingest",
    "normalize_claim",
    "normalize_entity",
    "normalize_predicate",
    "parse_iso_timestamp",
    "reinforced_confidence",
]
