"""End-to-end ingestion pipeline orchestrating extraction, normalization, classification, and application."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from app.config import Settings
from app.engine.applier import apply
from app.engine.candidates import build_claim_embedding_text, find_candidates
from app.engine.classifier import classify
from app.engine.decider import decide, decide_insert
from app.engine.events import DecisionEventBus
from app.engine.extractor import ExtractionOutcome, extract_claims
from app.engine.graph import MemoryGraphManager
from app.engine.normalizer import normalize_claim
from app.engine.trust import beta_trust
from app.llm.embeddings import EmbeddingService, cosine_similarity, unpack_embedding
from app.llm.providers import LLMProvider, NullProvider
from app.store.models import (
    CandidateMatch,
    Decision,
    ExtractedClaim,
    RelationType,
    ReviewItem,
    SourceType,
    utc_now_iso,
)
from app.store.repositories import Store

_NON_ALNUM_RE = re.compile(r"[^a-z0-9.]+")
_LEADING_DEP_VERB_RE = re.compile(r"^(?:depends\s+on|depend\s+on|requires|needs)\s+", re.IGNORECASE)


class IngestResult(BaseModel):
    """Structured output of ingesting a text payload into MemoryMesh."""

    source_id: str
    extractor: str
    extracted_count: int
    llm_calls: int = 0
    decisions: list[Decision] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def _resolve_dependency_claim_ids(
    claim: ExtractedClaim,
    explicit_depends_on: list[str] | None,
    store: Store,
    embeddings: EmbeddingService,
    settings: Settings,
) -> list[str]:
    """Merge explicit depends_on claim IDs with generically resolved depends_on_text links."""
    matched_ids: list[str] = []
    seen: set[str] = set()

    for dep_id in explicit_depends_on or []:
        cleaned_id = dep_id.strip()
        if cleaned_id and cleaned_id not in seen and store.claims.get(cleaned_id) is not None:
            matched_ids.append(cleaned_id)
            seen.add(cleaned_id)

    if not claim.depends_on_text or not claim.depends_on_text.strip():
        return matched_ids

    dep_clean = _LEADING_DEP_VERB_RE.sub("", claim.depends_on_text.strip()).strip().lower()
    dep_tokens = {tok for tok in _NON_ALNUM_RE.split(dep_clean) if tok}
    same_subject_active = store.claims.list_active(subject=claim.subject)
    if not same_subject_active:
        return matched_ids

    lexical_hits: list[str] = []
    for existing in same_subject_active:
        pred_words = existing.predicate.replace("_", " ").lower()
        obj_low = existing.object.lower()
        existing_tokens = {
            tok for tok in _NON_ALNUM_RE.split(f"{pred_words} {obj_low}") if tok
        }
        if dep_tokens and dep_tokens.issubset(existing_tokens):
            lexical_hits.append(existing.id)

    if lexical_hits:
        for cid in lexical_hits:
            if cid not in seen:
                matched_ids.append(cid)
                seen.add(cid)
        return matched_ids

    dep_vec = embeddings.embed(f"{claim.subject} {dep_clean}")
    threshold = settings.thresholds.candidate_similarity
    best_id: str | None = None
    best_sim = -1.0
    for existing in same_subject_active:
        if existing.embedding is None:
            continue
        sim = cosine_similarity(dep_vec, unpack_embedding(existing.embedding))
        if sim > best_sim:
            best_sim = sim
            best_id = existing.id
    if best_id is not None and best_sim >= threshold and best_id not in seen:
        matched_ids.append(best_id)
    return matched_ids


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
    depends_on: list[str] | None = None,
    event_bus: DecisionEventBus | None = None,
    graph_manager: MemoryGraphManager | None = None,
    structured_claim: ExtractedClaim | None = None,
) -> IngestResult:
    """Run the full conflict-aware ingestion pipeline for an input text event."""
    llm_calls_before = getattr(llm, "call_count", 0)
    effective_observed_at = observed_at or utc_now_iso()
    infer_names = structured_claim is None
    decision_llm = llm if infer_names else NullProvider()

    if structured_claim is not None:
        extraction = ExtractionOutcome(claims=[structured_claim], extractor="structured")
    else:
        extraction = extract_claims(
            text=text,
            context=context,
            llm=llm,
            settings=settings,
            known_predicates=[p.name for p in store.predicates.list_all()],
        )
    if not extraction.claims:
        return IngestResult(
            source_id=source_id, extractor=extraction.extractor, extracted_count=0,
            warnings=extraction.warnings,
            llm_calls=max(0, getattr(llm, "call_count", 0) - llm_calls_before),
        )

    source = store.sources.get_or_create(source_id, source_type)
    source_trust = beta_trust(source)
    source_claim_count = store.sources.count_claims_by_source().get(source.id, 0)
    decisions: list[Decision] = []
    for raw_claim in extraction.claims:
        normalized, predicate = normalize_claim(
            extracted=raw_claim,
            raw_text=text,
            store=store,
            llm=decision_llm,
            embeddings=embeddings,
            settings=settings,
            infer_aliases=infer_names,
        )
        embed_text = build_claim_embedding_text(
            normalized.subject,
            normalized.predicate,
            normalized.object,
            normalized.scope,
        )
        new_embedding = embeddings.embed(embed_text)
        dependency_ids = _resolve_dependency_claim_ids(
            normalized, depends_on, store, embeddings, settings
        )

        candidates = find_candidates(
            new_claim=normalized,
            new_embedding=new_embedding,
            store=store,
            settings=settings,
            allow_semantic=infer_names,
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
                dependency_claim_ids=dependency_ids,
            )
            decisions.append(decision)
            source_claim_count += 1
            if event_bus is not None:
                event_bus.publish(decision)
            continue

        classified: list[tuple[CandidateMatch, RelationType, str]] = []
        for cand in candidates:
            rel, rationale = classify(
                new_claim=normalized,
                old_claim=cand.claim,
                predicate=predicate,
                llm=decision_llm,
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
                dependency_claim_ids=dependency_ids,
            )
            decisions.append(decision)
            source_claim_count += 1
            if event_bus is not None:
                event_bus.publish(decision)
            continue

        primary_match, primary_rel, siblings = _select_primary_relation(classified)
        obj_sim = cosine_similarity(
            embeddings.embed(primary_match.claim.object),
            embeddings.embed(normalized.object),
        )
        semantic_distance = max(0.0, 1.0 - obj_sim)

        plan = decide(
            new_claim=normalized,
            old_claim=primary_match.claim,
            relation=primary_rel,
            source=source,
            source_trust=source_trust,
            observed_at=effective_observed_at,
            settings=settings,
            semantic_distance=semantic_distance,
            source_claim_count=source_claim_count,
        )
        created_rechecks: list[ReviewItem] = []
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
            dependency_claim_ids=dependency_ids,
            created_rechecks=created_rechecks,
        )
        decisions.append(decision)
        source_claim_count += 1
        if event_bus is not None:
            event_bus.publish(decision)
            for recheck in created_rechecks:
                event_bus.publish_recheck(recheck)

    if decisions and graph_manager is not None:
        graph_manager.rebuild(store)

    llm_calls_used = max(0, getattr(llm, "call_count", 0) - llm_calls_before)
    return IngestResult(
        source_id=source.id,
        extractor=extraction.extractor,
        extracted_count=len(extraction.claims),
        llm_calls=llm_calls_used,
        decisions=decisions,
        warnings=extraction.warnings,
    )
