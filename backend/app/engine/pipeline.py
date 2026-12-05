"""End-to-end ingestion pipeline orchestrating extraction, normalization, classification, and application."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.config import Settings
from app.engine.applier import apply
from app.engine.candidates import build_claim_embedding_text, find_candidates
from app.engine.classifier import classify
from app.engine.decider import decide, decide_insert
from app.engine.extractor import extract_claims
from app.engine.normalizer import normalize_claim
from app.llm.embeddings import EmbeddingService
from app.llm.providers import LLMProvider
from app.store.models import (
    CandidateMatch,
    Decision,
    RelationType,
    Source,
    SourceType,
    utc_now_iso,
)
from app.store.repositories import Store


class IngestResult(BaseModel):
    """Structured output of ingesting a text payload into MemoryMesh."""

    source_id: str
    extractor: str
    extracted_count: int
    decisions: list[Decision] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def _lookup_source_trust(source: Source, store: Store) -> float:
    """Phase 1 source trust lookup using Beta parameters seeded from source type priors."""
    # Newly created sources inherit alpha/beta from source_type_priors so source.trust == prior.
    # If an existing source had custom trust parameters configured, source.trust reflects them.
    if source.alpha + source.beta > 0.0:
        return source.trust
    return store.sources.get_prior(source.type).prior


def _select_primary_relation(
    classified: list[tuple[CandidateMatch, RelationType, str]],
) -> tuple[CandidateMatch, RelationType, list[CandidateMatch]]:
    """Select the primary candidate to evaluate so each incoming claim applies cleanly once."""
    priority_order = (
        RelationType.SAME,
        RelationType.CONTRADICTS,
        RelationType.REFINES,
        RelationType.DIFFERENT_CONTEXT,
    )
    for target_rel in priority_order:
        group = [item for item in classified if item[1] == target_rel]
        if group:
            primary_match, primary_rel, _ = group[0]
            siblings = [item[0] for item in group[1:]]
            return primary_match, primary_rel, siblings
    primary_match, primary_rel, _ = classified[0]
    return primary_match, primary_rel, []


def ingest(
    text: str,
    source_id: str,
    source_type: SourceType,
    observed_at: str | None,
    context: dict[str, str] | None,
    *,
    store: Store,
    llm: LLMProvider,
    embeddings: EmbeddingService,
    settings: Settings,
) -> IngestResult:
    """Run the full Phase 1 ingestion pipeline for an input text event."""
    effective_observed_at = observed_at or utc_now_iso()
    source = store.sources.get_or_create(source_id, source_type)
    source_trust = _lookup_source_trust(source, store)

    known_predicates = [p.name for p in store.predicates.list_all()]
    extraction = extract_claims(
        text=text,
        context=context,
        llm=llm,
        settings=settings,
        known_predicates=known_predicates,
    )

    decisions: list[Decision] = []
    for raw_claim in extraction.claims:
        normalized, predicate = normalize_claim(
            extracted=raw_claim,
            raw_text=text,
            store=store,
            llm=llm,
            embeddings=embeddings,
            settings=settings,
        )
        embed_text = build_claim_embedding_text(
            normalized.subject,
            normalized.predicate,
            normalized.object,
            normalized.scope,
        )
        new_embedding = embeddings.embed(embed_text)

        candidates = find_candidates(
            new_claim=normalized,
            new_embedding=new_embedding,
            store=store,
            settings=settings,
        )

        if not candidates:
            plan = decide_insert(normalized, source, source_trust, settings)
            decision = apply(
                plan=plan,
                extracted=normalized,
                old_claim=None,
                predicate=predicate,
                source=source,
                source_trust=source_trust,
                raw_text=text,
                observed_at=effective_observed_at,
                new_embedding=new_embedding,
                store=store,
                settings=settings,
            )
            decisions.append(decision)
            continue

        classified: list[tuple[CandidateMatch, RelationType, str]] = []
        for cand in candidates:
            rel, rationale = classify(
                new_claim=normalized,
                old_claim=cand.claim,
                predicate=predicate,
                llm=llm,
                settings=settings,
                raw_text=text,
            )
            if rel != RelationType.UNRELATED:
                classified.append((cand, rel, rationale))

        if not classified:
            plan = decide_insert(normalized, source, source_trust, settings)
            decision = apply(
                plan=plan,
                extracted=normalized,
                old_claim=None,
                predicate=predicate,
                source=source,
                source_trust=source_trust,
                raw_text=text,
                observed_at=effective_observed_at,
                new_embedding=new_embedding,
                store=store,
                settings=settings,
            )
            decisions.append(decision)
            continue

        primary_match, primary_rel, siblings = _select_primary_relation(classified)
        plan = decide(
            new_claim=normalized,
            old_claim=primary_match.claim,
            relation=primary_rel,
            source=source,
            source_trust=source_trust,
            observed_at=effective_observed_at,
            settings=settings,
        )
        decision = apply(
            plan=plan,
            extracted=normalized,
            old_claim=primary_match.claim,
            predicate=predicate,
            source=source,
            source_trust=source_trust,
            raw_text=text,
            observed_at=effective_observed_at,
            new_embedding=new_embedding,
            store=store,
            settings=settings,
            sibling_scoped_claims=[s.claim for s in siblings],
        )
        decisions.append(decision)

    return IngestResult(
        source_id=source.id,
        extractor=extraction.extractor,
        extracted_count=len(extraction.claims),
        decisions=decisions,
        warnings=extraction.warnings,
    )
