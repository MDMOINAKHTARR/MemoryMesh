"""Context-aware and temporal (as_of) retrieval engine for MemoryMesh (PRD F9)."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field

from app.config import Settings
from app.engine.candidates import build_claim_embedding_text
from app.engine.scoring import effective_confidence
from app.engine.temporal import claims_as_of
from app.llm.embeddings import EmbeddingService, cosine_similarity, unpack_embedding
from app.llm.errors import LLMError
from app.llm.providers import LLMProvider, NullProvider
from app.store.models import (
    Claim,
    QueryAnswerResponse,
    ReviewStatus,
    Status,
)
from app.store.repositories import Store

# Tokenization regex for lightweight lexical precision boost alongside dense cosine similarity.
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "what",
        "which",
        "who",
        "where",
        "when",
        "does",
        "do",
        "did",
        "is",
        "are",
        "was",
        "were",
        "use",
        "uses",
        "used",
        "run",
        "runs",
        "running",
        "in",
        "on",
        "of",
        "for",
        "to",
        "at",
        "by",
        "with",
        "we",
        "our",
        "currently",
        "now",
        "version",
    }
)
_SCORE_DECIMAL_PLACES = 4


class SupportingClaimView(BaseModel):
    """Serialized supporting claim returned by GET /query (without raw embedding blob)."""

    id: str
    subject: str
    predicate: str
    object: str
    scope: dict[str, Any] = Field(default_factory=dict)
    status: Status
    confidence: float
    effective_confidence: float
    valid_from: str
    valid_to: str | None = None
    source_id: str
    raw_text: str
    observed_at: str
    version: int = 1
    score: float


class OpenConflictView(BaseModel):
    """Open quarantined conflict relevant to the queried topic."""

    review_item_id: str | None = None
    decision_id: str | None = None
    claim_id: str
    subject: str
    predicate: str
    object: str
    status: Status
    source_id: str
    reason: str | None = None


class QueryResponse(BaseModel):
    """Structured response for GET /query, MCP memory_query, and Python SDK Mesh.ask."""

    question: str
    answer: str
    confidence: float
    as_of: str | None = None
    scope: dict[str, str] = Field(default_factory=dict)
    supporting_claims: list[SupportingClaimView] = Field(default_factory=list)
    open_conflicts: list[OpenConflictView] = Field(default_factory=list)


def parse_scope_param(raw: str | dict[str, str] | None) -> dict[str, str]:
    """Parse scope from a dict, JSON object string, or comma-separated key=value string."""
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return {
            str(k).strip().lower(): str(v).strip().lower()
            for k, v in raw.items()
            if str(k).strip() and str(v).strip()
        }
    cleaned = raw.strip()
    if not cleaned:
        return {}
    if cleaned.startswith("{"):
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return {
                str(k).strip().lower(): str(v).strip().lower()
                for k, v in parsed.items()
                if str(k).strip() and str(v).strip()
            }
    result: dict[str, str] = {}
    for part in cleaned.split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            k_clean = k.strip().lower()
            v_clean = v.strip().lower()
            if k_clean and v_clean:
                result[k_clean] = v_clean
    return result


def infer_scope_from_question(question: str, settings: Settings) -> dict[str, str]:
    """Infer scope tags mentioned in a natural-language question using engine.yaml dimensions."""
    tokens = set(_TOKEN_RE.findall(question.lower()))
    inferred: dict[str, str] = {}
    scope_cfg = settings.engine.scope_extraction
    for dim, keywords in scope_cfg.dimensions.items():
        for kw in keywords:
            if kw.lower() in tokens:
                canonical = scope_cfg.canonical_values.get(kw.lower(), kw.lower())
                inferred[dim.lower()] = canonical.lower()
                break
    return inferred


def _normalize_scope_values(scope: dict[str, Any], settings: Settings) -> dict[str, str]:
    canonical_map = settings.engine.scope_extraction.canonical_values
    out: dict[str, str] = {}
    for k, v in scope.items():
        k_norm = str(k).strip().lower()
        v_norm = str(v).strip().lower()
        out[k_norm] = canonical_map.get(v_norm, v_norm)
    return out


def _scope_matches(
    claim_scope: dict[str, Any],
    requested_scope: dict[str, str],
    settings: Settings,
) -> bool:
    if not requested_scope:
        return True
    norm_claim = _normalize_scope_values(claim_scope, settings)
    norm_req = _normalize_scope_values(requested_scope, settings)
    return all(norm_claim.get(k) == v for k, v in norm_req.items())


def _lexical_overlap(question: str, claim: Claim) -> float:
    q_tokens = set(_TOKEN_RE.findall(question.lower())) - _STOPWORDS
    if not q_tokens:
        return 0.0
    claim_text = f"{claim.subject} {claim.predicate.replace('_', ' ')} {claim.object}"
    c_tokens = set(_TOKEN_RE.findall(claim_text.lower())) - _STOPWORDS
    if not c_tokens:
        return 0.0
    hits = len(q_tokens & c_tokens)
    subj_tokens = set(_TOKEN_RE.findall(claim.subject.lower()))
    subj_match = 1.0 if subj_tokens and subj_tokens.issubset(q_tokens) else 0.0
    return (hits / len(q_tokens)) * 0.35 + subj_match * 0.25


def _format_subject(subject: str) -> str:
    words = subject.split()
    formatted = []
    for w in words:
        if len(w) <= 2 and w.isalpha():
            formatted.append(w.upper())
        else:
            formatted.append(w.capitalize())
    return " ".join(formatted)


def _format_claim_sentence(claim: Claim) -> str:
    subj = _format_subject(claim.subject)
    pred = claim.predicate
    obj = claim.object
    scope_suffix = ""
    if claim.scope:
        parts = [f"{k}={v}" for k, v in sorted(claim.scope.items())]
        scope_suffix = f" ({', '.join(parts)})"

    if pred.endswith("_version"):
        tech = pred[: -len("_version")].replace("_", " ").title()
        if claim.subject == "environment" and claim.scope.get("env"):
            env_name = str(claim.scope["env"]).capitalize()
            return f"{env_name} uses {tech} {obj}."
        return f"{subj} uses {tech} {obj}{scope_suffix}."
    if pred == "owns_service":
        return f"{subj} owns {obj}{scope_suffix}."
    if pred == "region":
        return f"{subj} is deployed in region {obj}{scope_suffix}."
    if pred == "uses_package":
        return f"{subj} uses package {obj}{scope_suffix}."
    if pred == "oncall_owner":
        return f"{subj} on-call owner is {obj}{scope_suffix}."
    return f"{subj} {pred.replace('_', ' ')} {obj}{scope_suffix}."


def _synthesize_answer(
    question: str,
    ranked: list[tuple[Claim, float, float]],
    as_of: str | None,
    llm: LLMProvider | None,
) -> str:
    if not ranked:
        if as_of:
            return f"No believed claims found matching '{question}' as of {as_of}."
        return f"No current claims found matching '{question}'."

    if llm is not None and not isinstance(llm, NullProvider):
        top_lines = [
            f"- [{c.id}] ({c.status.value}) {c.subject} | {c.predicate} | {c.object} "
            f"(scope={c.scope}, valid_from={c.valid_from}, valid_to={c.valid_to}, conf={eff:.2f})"
            for c, _, eff in ranked[:5]
        ]
        prompt = (
            "Answer the user's question concisely in one sentence using ONLY the supporting claims below.\n"
            f"Question: {question}\n"
            f"As-of date: {as_of or 'current'}\n"
            "Supporting claims:\n"
            + "\n".join(top_lines)
            + '\nReturn strict JSON: {"answer": "...", "cited_claim_ids": ["..."]}'
        )
        try:
            resp = llm.complete_json(prompt, QueryAnswerResponse)
            if resp.answer.strip():
                return resp.answer.strip()
        except LLMError:
            pass

    top_claim, _, _ = ranked[0]
    sentence = _format_claim_sentence(top_claim)
    if as_of:
        return f"As of {as_of}, {sentence[0].lower() + sentence[1:] if len(sentence) > 1 else sentence}"
    return sentence


def _collect_open_conflicts(
    store: Store,
    supporting_claims: list[Claim],
    question_vec: Any,
    settings: Settings,
) -> list[OpenConflictView]:
    quarantined = store.claims.list_all(status=Status.QUARANTINED)
    if not quarantined:
        return []

    target_keys = {(c.subject, c.predicate) for c in supporting_claims}
    open_reviews = store.reviews.list_all(status=ReviewStatus.OPEN)
    review_by_claim: dict[str, tuple[str, str, str]] = {}
    for rev in open_reviews:
        dec = store.decisions.get(rev.decision_id)
        if dec is not None and dec.new_claim_id is not None:
            review_by_claim[dec.new_claim_id] = (rev.id, dec.id, dec.reason)

    conflicts: list[OpenConflictView] = []
    min_sim = settings.engine.retrieval.min_similarity
    for q_claim in quarantined:
        key_match = (q_claim.subject, q_claim.predicate) in target_keys
        sim_match = False
        if not key_match and q_claim.embedding is not None:
            sim = cosine_similarity(question_vec, unpack_embedding(q_claim.embedding))
            sim_match = sim >= max(min_sim, 0.45)
        if not (key_match or sim_match):
            continue
        rev_id, dec_id, reason = review_by_claim.get(q_claim.id, (None, None, None))
        conflicts.append(
            OpenConflictView(
                review_item_id=rev_id,
                decision_id=dec_id,
                claim_id=q_claim.id,
                subject=q_claim.subject,
                predicate=q_claim.predicate,
                object=q_claim.object,
                status=q_claim.status,
                source_id=q_claim.source_id,
                reason=reason,
            )
        )
    return conflicts


def query_memory(
    question: str,
    store: Store,
    embeddings: EmbeddingService,
    settings: Settings,
    llm: LLMProvider | None = None,
    *,
    scope: dict[str, str] | None = None,
    as_of: str | None = None,
    top_k: int | None = None,
) -> QueryResponse:
    """Query MemoryMesh with status weighting, scope filtering, and optional as_of time travel."""
    retrieval_cfg = settings.engine.retrieval
    effective_top_k = top_k or retrieval_cfg.top_k

    explicit_scope = parse_scope_param(scope)
    inferred_scope = (
        infer_scope_from_question(question, settings) if not explicit_scope else {}
    )
    active_scope = explicit_scope or inferred_scope

    if as_of:
        pool = claims_as_of(store, as_of)
    else:
        # For "now" queries, historical/quarantined/rejected claims never outrank current truth.
        pool = store.claims.list_active()

    if explicit_scope:
        pool = [c for c in pool if _scope_matches(c.scope, explicit_scope, settings)]
    elif inferred_scope:
        scoped_subset = [
            c for c in pool if _scope_matches(c.scope, inferred_scope, settings)
        ]
        if scoped_subset:
            pool = scoped_subset

    question_vec = embeddings.embed(question)

    ranked: list[tuple[Claim, float, float]] = []
    for claim in pool:
        if claim.embedding is not None:
            claim_vec = unpack_embedding(claim.embedding)
        else:
            claim_vec = embeddings.embed(
                build_claim_embedding_text(
                    claim.subject, claim.predicate, claim.object, claim.scope
                )
            )
        sim = cosine_similarity(question_vec, claim_vec)
        lex = _lexical_overlap(question, claim)
        if sim < retrieval_cfg.min_similarity and lex < 0.25:
            continue

        eff_conf = effective_confidence(claim, as_of=as_of)
        if as_of:
            status_weight = retrieval_cfg.as_of_valid_weight
        else:
            status_weight = retrieval_cfg.status_weights.get(claim.status.value, 0.5)

        combined = sim * status_weight * (0.5 + 0.5 * eff_conf) + lex
        ranked.append((claim, round(combined, _SCORE_DECIMAL_PLACES), round(eff_conf, _SCORE_DECIMAL_PLACES)))

    ranked.sort(key=lambda item: (item[1], item[2], item[0].observed_at), reverse=True)
    top_ranked = ranked[:effective_top_k]

    supporting_views = [
        SupportingClaimView(
            id=claim.id,
            subject=claim.subject,
            predicate=claim.predicate,
            object=claim.object,
            scope=claim.scope,
            status=claim.status,
            confidence=round(claim.confidence, _SCORE_DECIMAL_PLACES),
            effective_confidence=eff_conf,
            valid_from=claim.valid_from,
            valid_to=claim.valid_to,
            source_id=claim.source_id,
            raw_text=claim.raw_text,
            observed_at=claim.observed_at,
            version=claim.version,
            score=score,
        )
        for claim, score, eff_conf in top_ranked
    ]

    answer = _synthesize_answer(question, top_ranked, as_of, llm)
    top_confidence = top_ranked[0][2] if top_ranked else 0.0
    open_conflicts = _collect_open_conflicts(
        store,
        [c for c, _, _ in top_ranked],
        question_vec,
        settings,
    )

    return QueryResponse(
        question=question,
        answer=answer,
        confidence=top_confidence,
        as_of=as_of,
        scope=active_scope,
        supporting_claims=supporting_views,
        open_conflicts=open_conflicts,
    )
