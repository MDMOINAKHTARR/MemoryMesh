"""Candidate lookup by (subject, predicate) first, then cosine similarity on embeddings."""

from __future__ import annotations

import numpy as np

from app.config import Settings
from app.llm.embeddings import cosine_similarity, unpack_embedding
from app.store.models import CandidateMatch, ExtractedClaim
from app.store.repositories import Store

# Precision rounding constant for stored cosine similarity scores.
_SIMILARITY_DECIMAL_PLACES = 6


def build_claim_embedding_text(
    subject: str,
    predicate: str,
    obj: str,
    scope: dict[str, str] | None = None,
) -> str:
    """Build a canonical text representation of a claim for embedding generation."""
    predicate_words = predicate.replace("_", " ")
    base = f"{subject} {predicate_words} {obj}".strip()
    if scope:
        scope_parts = " ".join(f"{k}={v}" for k, v in sorted(scope.items()))
        return f"{base} ({scope_parts})"
    return base


def _normalized_scope(scope: dict[str, object]) -> dict[str, str]:
    return {str(k).strip().lower(): str(v).strip().lower() for k, v in scope.items()}


def find_candidates(
    new_claim: ExtractedClaim,
    new_embedding: np.ndarray,
    store: Store,
    settings: Settings,
    *,
    allow_semantic: bool = True,
) -> list[CandidateMatch]:
    """Find active candidate claims by (subject, predicate) first, else cosine above threshold."""
    exact_active = store.claims.list_active(
        subject=new_claim.subject,
        predicate=new_claim.predicate,
    )
    if exact_active:
        new_scope = _normalized_scope(new_claim.scope)
        scored_all: list[CandidateMatch] = []
        scored_same_scope: list[CandidateMatch] = []
        for old in exact_active:
            if old.embedding is not None:
                sim = cosine_similarity(new_embedding, unpack_embedding(old.embedding))
            else:
                sim = 0.0
            match = CandidateMatch(
                claim=old,
                similarity=round(sim, _SIMILARITY_DECIMAL_PLACES),
                matched_by="subject_predicate",
            )
            scored_all.append(match)
            if _normalized_scope(old.scope) == new_scope:
                scored_same_scope.append(match)

        chosen = scored_same_scope if scored_same_scope else scored_all
        chosen.sort(key=lambda m: (m.similarity, m.claim.observed_at), reverse=True)
        return chosen

    if not allow_semantic:
        return []
    threshold = settings.thresholds.candidate_similarity
    all_active = store.claims.list_active()
    matches: list[CandidateMatch] = []
    for old in all_active:
        if old.embedding is None:
            continue
        sim = cosine_similarity(new_embedding, unpack_embedding(old.embedding))
        if sim > threshold:
            matches.append(
                CandidateMatch(
                    claim=old,
                    similarity=round(sim, _SIMILARITY_DECIMAL_PLACES),
                    matched_by="embedding",
                )
            )
    matches.sort(key=lambda m: (m.similarity, m.claim.observed_at), reverse=True)
    return matches
