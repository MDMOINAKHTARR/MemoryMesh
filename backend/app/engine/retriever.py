"""Context-aware temporal retrieval and grounded answer generation (PRD section 6 F9)."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.config import Settings
from app.engine.candidates import build_claim_embedding_text
from app.engine.prompts import render_prompt
from app.engine.scoring import (
    effective_confidence,
    parse_as_of_timestamp,
    parse_iso_timestamp,
)
from app.engine.temporal import filter_claims_as_of
from app.llm.embeddings import EmbeddingService, cosine_similarity, unpack_embedding
from app.llm.errors import LLMError
from app.llm.providers import LLMProvider
from app.store.models import (
    Claim,
    QueryAnswerResponse,
    ReviewStatus,
    Status,
    utc_now_iso,
)
from app.store.repositories import Store

ANSWER_PROMPT_FILE = "answer_query.txt"

# Precision rounding constant for retrieval scores and similarity values.
_RANK_DECIMAL_PLACES = 4
# Tier ordering constants guaranteeing active claims outrank HISTORICAL and QUARANTINED for "now" queries.
_TIER_ACTIVE = 0
_TIER_HISTORICAL = 1
_TIER_QUARANTINED = 2
_TIER_OTHER = 3


class SupportingClaimView(BaseModel):
    """Ranked supporting claim returned by GET /query."""

    id: str
    subject: str
    predicate: str
    object: str
    scope: dict[str, Any] = Field(default_factory=dict)
    status: Status
    confidence: float
    effective_confidence: float
    similarity: float
    status_weight: float
    rank_score: float
    valid_from: str
    valid_to: str | None = None
    source_id: str
    observed_at: str
    last_confirmed_at: str
    raw_text: str
    version: int


class OpenConflictView(BaseModel):
    """Open review-queue conflict surfaced alongside query results."""

    review_id: str
    decision_id: str
    kind: str
    suggested_action: str
    reason: str
    new_claim_id: str | None = None
    new_object: str | None = None
    new_source_id: str | None = None
    old_claim_id: str | None = None
    old_object: str | None = None
    review_item_id: str | None = None
    claim_id: str | None = None
    object: str | None = None
    source_id: str | None = None
    status: Status | None = None


class QueryResponse(BaseModel):
    """Structured response payload for GET /query."""

    query: str
    question: str
    scope: dict[str, str] = Field(default_factory=dict)
    as_of: str | None = None
    answer: str
    answer_source: str
    confidence: float
    supporting_claims: list[SupportingClaimView] = Field(default_factory=list)
    answer_claim_ids: list[str] = Field(default_factory=list)
    open_conflicts: list[OpenConflictView] = Field(default_factory=list)
    llm_calls: int = 0


def parse_scope_filter(raw_scope: str | None, settings: Settings) -> dict[str, str]:
    """Parse a scope query string ('env=prod', JSON object, or bare scope keyword)."""
    if not raw_scope or not raw_scope.strip():
        return {}
    cleaned = raw_scope.strip()
    scope_cfg = settings.engine.scope_extraction
    parsed: dict[str, str] = {}

    if cleaned.startswith("{"):
        try:
            obj = json.loads(cleaned)
            if isinstance(obj, dict):
                for k, v in obj.items():
                    key_s = str(k).strip().lower()
                    val_s = scope_cfg.canonical_values.get(
                        str(v).strip().lower(), str(v).strip().lower()
                    )
                    if key_s and val_s:
                        parsed[key_s] = val_s
                return parsed
        except json.JSONDecodeError:
            pass

    keyword_lookup: dict[str, tuple[str, str]] = {}
    for dim, words in scope_cfg.dimensions.items():
        for w in words:
            kw = w.strip().lower()
            keyword_lookup[kw] = (dim, scope_cfg.canonical_values.get(kw, kw))

    for part in cleaned.split(","):
        token = part.strip()
        if not token:
            continue
        if "=" in token:
            k, v = token.split("=", 1)
            key_s = k.strip().lower()
            val_s = scope_cfg.canonical_values.get(
                v.strip().lower(), v.strip().lower()
            )
            if key_s and val_s:
                parsed[key_s] = val_s
        elif ":" in token:
            k, v = token.split(":", 1)
            key_s = k.strip().lower()
            val_s = scope_cfg.canonical_values.get(
                v.strip().lower(), v.strip().lower()
            )
            if key_s and val_s:
                parsed[key_s] = val_s
        else:
            low = token.lower()
            if low in keyword_lookup:
                dim, canonical = keyword_lookup[low]
                parsed[dim] = canonical
    return parsed


def parse_scope_param(
    raw_scope: str | dict[str, str] | None,
    settings: Settings,
) -> dict[str, str]:
    """Parse scope values supplied as a dictionary or query string."""
    if isinstance(raw_scope, dict):
        raw_scope = json.dumps(raw_scope)
    return parse_scope_filter(raw_scope, settings)


def _matches_scope(claim: Claim, scope_filter: dict[str, str]) -> bool:
    if not scope_filter:
        return True
    claim_scope = {
        str(k).strip().lower(): str(v).strip().lower()
        for k, v in claim.scope.items()
    }
    return all(claim_scope.get(k) == v for k, v in scope_filter.items())


def _status_tier(status: Status) -> int:
    if status in (Status.CURRENT, Status.SCOPED):
        return _TIER_ACTIVE
    if status == Status.HISTORICAL:
        return _TIER_HISTORICAL
    if status == Status.QUARANTINED:
        return _TIER_QUARANTINED
    return _TIER_OTHER


def _claim_similarity(
    query_vec: Any,
    claim: Claim,
    embeddings: EmbeddingService,
) -> float:
    if claim.embedding is not None:
        vec = unpack_embedding(claim.embedding)
    else:
        text = build_claim_embedding_text(
            claim.subject,
            claim.predicate,
            claim.object,
            {str(k): str(v) for k, v in claim.scope.items()},
        )
        vec = embeddings.embed(text)
    return max(0.0, cosine_similarity(query_vec, vec))


def _find_open_conflicts(
    supporting: list[SupportingClaimView],
    store: Store,
    *,
    as_of_dt: datetime | None = None,
) -> list[OpenConflictView]:
    """Return open review queue conflicts touching any subject+predicate in supporting claims."""
    if not supporting:
        return []
    relevant_keys = {(c.subject, c.predicate) for c in supporting}
    open_reviews = store.reviews.list_all(status=ReviewStatus.OPEN)
    conflicts: list[OpenConflictView] = []
    for rev in open_reviews:
        dec = store.decisions.get(rev.decision_id)
        if dec is None:
            continue
        new_claim = store.claims.get(dec.new_claim_id) if dec.new_claim_id else None
        old_claim = store.claims.get(dec.old_claim_id) if dec.old_claim_id else None
        if as_of_dt is not None and new_claim is not None:
            if parse_iso_timestamp(new_claim.observed_at) > as_of_dt:
                continue
        keys: set[tuple[str, str]] = set()
        if new_claim is not None:
            keys.add((new_claim.subject, new_claim.predicate))
        if old_claim is not None:
            keys.add((old_claim.subject, old_claim.predicate))
        if not (keys & relevant_keys):
            continue
        conflicts.append(
            OpenConflictView(
                review_id=rev.id,
                decision_id=dec.id,
                kind=rev.kind.value,
                suggested_action=rev.suggested_action,
                reason=dec.reason,
                new_claim_id=new_claim.id if new_claim else None,
                new_object=new_claim.object if new_claim else None,
                new_source_id=new_claim.source_id if new_claim else None,
                old_claim_id=old_claim.id if old_claim else None,
                old_object=old_claim.object if old_claim else None,
                review_item_id=rev.id,
                claim_id=new_claim.id if new_claim else None,
                object=new_claim.object if new_claim else None,
                source_id=new_claim.source_id if new_claim else None,
                status=new_claim.status if new_claim else None,
            )
        )
    return conflicts


def _template_answer(
    supporting: list[SupportingClaimView],
    open_conflicts: list[OpenConflictView],
    as_of: str | None,
) -> str:
    """Domain-agnostic template answer built strictly from retrieved supporting claims."""
    if not supporting:
        return "No supporting claims found in memory for this query."

    top = supporting[0]
    same_fact_claims = [
        c
        for c in supporting
        if c.subject == top.subject
        and c.predicate == top.predicate
        and _status_tier(c.status) == _status_tier(top.status)
    ]
    selected = same_fact_claims if same_fact_claims else [top]

    parts: list[str] = []
    for item in selected:
        pred_label = item.predicate.replace("_", " ")
        scope_text = (
            " [" + ", ".join(f"{k}={v}" for k, v in sorted(item.scope.items())) + "]"
            if item.scope
            else ""
        )
        as_of_text = f" as of {as_of}" if as_of else ""
        parts.append(
            f"{item.subject} {pred_label}{scope_text}: {item.object}"
            f" (confidence {item.effective_confidence:.2f}, status {item.status.value},"
            f" source {item.source_id}{as_of_text})"
        )

    answer = "; ".join(parts) + "."
    if open_conflicts:
        answer = f"{answer} Some conflicting evidence is waiting for review."
    return answer


def _generate_answer(
    question: str,
    scope_filter: dict[str, str],
    as_of: str | None,
    supporting: list[SupportingClaimView],
    open_conflicts: list[OpenConflictView],
    llm: LLMProvider,
    settings: Settings,
) -> tuple[str, str]:
    """Generate a grounded answer from supporting claims via cached LLM or template fallback."""
    if not supporting:
        return "No supporting claims found in memory for this query.", "template"

    claims_payload = [
        {
            "id": c.id,
            "subject": c.subject,
            "predicate": c.predicate,
            "object": c.object,
            "scope": c.scope,
            "status": c.status.value,
            "effective_confidence": c.effective_confidence,
            "source_id": c.source_id,
            "valid_from": c.valid_from,
            "valid_to": c.valid_to,
        }
        for c in supporting
    ]
    conflicts_payload = [c.model_dump(mode="json") for c in open_conflicts]

    prompt = render_prompt(
        settings.prompts_dir,
        ANSWER_PROMPT_FILE,
        question=question,
        scope_filter=json.dumps(scope_filter, sort_keys=True) if scope_filter else "none",
        as_of=as_of or "now",
        claims_json=json.dumps(claims_payload, indent=2, sort_keys=True),
        conflicts_json=json.dumps(conflicts_payload, indent=2, sort_keys=True),
    )
    try:
        response = llm.complete_json(prompt, QueryAnswerResponse)
        return response.answer.strip(), "llm"
    except LLMError:
        return _template_answer(supporting, open_conflicts, as_of), "template"


def query_memory(
    q: str,
    *,
    scope: str | None = None,
    as_of: str | None = None,
    top_k: int | None = None,
    now: str | datetime | None = None,
    store: Store,
    llm: LLMProvider,
    embeddings: EmbeddingService,
    settings: Settings,
) -> QueryResponse:
    """Retrieve ranked supporting claims and produce a grounded answer."""
    llm_calls_before = getattr(llm, "call_count", 0)
    retrieval_cfg = settings.engine.retrieval
    scope_filter = parse_scope_filter(scope, settings)

    if as_of is not None and as_of.strip():
        as_of_clean = as_of.strip()
        ref_dt = parse_as_of_timestamp(as_of_clean)
    else:
        as_of_clean = None
        ref_dt = parse_iso_timestamp(now if now is not None else utc_now_iso())
    claims = store.claims.list_all()
    valid = filter_claims_as_of(claims, ref_dt)
    valid_ids = {claim.id for claim in valid}
    pool = valid if as_of_clean is not None else [claim for claim in claims if claim.status != Status.REJECTED]

    filtered = [c for c in pool if _matches_scope(c, scope_filter)]
    query_vec = embeddings.embed(q)

    # Pre-score similarities to apply configured absolute and relative relevance floors.
    scored_sims: list[tuple[Claim, float]] = [
        (claim, _claim_similarity(query_vec, claim, embeddings)) for claim in filtered
    ]
    active_sims = [
        sim
        for claim, sim in scored_sims
        if claim.id in valid_ids
    ]
    best_active_sim = max(active_sims, default=0.0)
    effective_sim_floor = max(
        retrieval_cfg.min_similarity,
        best_active_sim * retrieval_cfg.relative_similarity_ratio,
    )

    ranked_rows: list[tuple[int, float, float, SupportingClaimView]] = []
    for claim, sim in scored_sims:
        if sim < effective_sim_floor:
            continue
        eff_conf = effective_confidence(claim, now=ref_dt)
        if as_of_clean is not None and claim.status == Status.HISTORICAL:
            status_weight = retrieval_cfg.as_of_valid_weight
        else:
            status_weight = retrieval_cfg.status_weights.get(
                claim.status.value, retrieval_cfg.as_of_valid_weight
            )
        rank_score = sim * status_weight * eff_conf
        tier = _TIER_ACTIVE if claim.id in valid_ids else _status_tier(claim.status) + 1
        view = SupportingClaimView(
            id=claim.id,
            subject=claim.subject,
            predicate=claim.predicate,
            object=claim.object,
            scope=claim.scope,
            status=claim.status,
            confidence=round(claim.confidence, _RANK_DECIMAL_PLACES),
            effective_confidence=round(eff_conf, _RANK_DECIMAL_PLACES),
            similarity=round(sim, _RANK_DECIMAL_PLACES),
            status_weight=round(status_weight, _RANK_DECIMAL_PLACES),
            rank_score=round(rank_score, _RANK_DECIMAL_PLACES),
            valid_from=claim.valid_from,
            valid_to=claim.valid_to,
            source_id=claim.source_id,
            observed_at=claim.observed_at,
            last_confirmed_at=claim.last_confirmed_at,
            raw_text=claim.raw_text,
            version=claim.version,
        )
        ranked_rows.append((tier, rank_score, sim, view))

    # A future-dated replacement can leave its predecessor valid until the change takes effect.
    ranked_rows.sort(key=lambda item: (item[0], -item[1], -item[2]))
    supporting = [item[3] for item in ranked_rows[: top_k or retrieval_cfg.top_k]]
    answer_claims = [claim for claim in supporting if claim.id in valid_ids]

    open_conflicts = _find_open_conflicts(
        answer_claims,
        store,
        as_of_dt=ref_dt if as_of_clean is not None else None,
    )
    answer, answer_source = _generate_answer(
        question=q,
        scope_filter=scope_filter,
        as_of=as_of_clean,
        supporting=answer_claims,
        open_conflicts=open_conflicts,
        llm=llm,
        settings=settings,
    )

    return QueryResponse(
        query=q,
        question=q,
        scope=scope_filter,
        as_of=as_of_clean,
        answer=answer,
        answer_source=answer_source,
        confidence=answer_claims[0].effective_confidence if answer_claims else 0.0,
        supporting_claims=supporting,
        answer_claim_ids=[claim.id for claim in answer_claims],
        open_conflicts=open_conflicts,
        llm_calls=max(0, getattr(llm, "call_count", 0) - llm_calls_before),
    )
