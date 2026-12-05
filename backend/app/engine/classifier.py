"""Deterministic-first pairwise claim relation classifier with LLM fallback for ambiguity."""

from __future__ import annotations

import json
import re

from app.config import Settings
from app.engine.prompts import render_prompt
from app.llm.errors import LLMError
from app.llm.providers import LLMProvider
from app.store.models import (
    Cardinality,
    Claim,
    ClassificationResponse,
    ExtractedClaim,
    Predicate,
    RelationType,
)

CLASSIFY_PROMPT_FILE = "classify_relation.txt"

_REFINEMENT_DELIMITERS = (".", "-", " ", ",", "/", ":")
_TOKEN_SPLIT_RE = re.compile(r"[^a-z0-9]+")


def _normalize_value(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def _normalize_scope(scope: dict[str, object]) -> dict[str, str]:
    return {
        str(k).strip().lower(): str(v).strip().lower()
        for k, v in scope.items()
        if str(k).strip() and str(v).strip()
    }


def _is_refinement(new_obj: str, old_obj: str) -> bool:
    """Return True when new_obj extends old_obj with narrower detail (e.g. 1.2 -> 1.2.4)."""
    if len(new_obj) <= len(old_obj):
        return False
    if not new_obj.startswith(old_obj):
        return False
    next_char = new_obj[len(old_obj)]
    return next_char in _REFINEMENT_DELIMITERS


def _is_ambiguous_value_pair(new_obj: str, old_obj: str) -> bool:
    """Return True when multi-word values partially overlap without a clean prefix extension."""
    new_tokens = {tok for tok in _TOKEN_SPLIT_RE.split(new_obj) if len(tok) > 1}
    old_tokens = {tok for tok in _TOKEN_SPLIT_RE.split(old_obj) if len(tok) > 1}
    if len(new_tokens) <= 1 and len(old_tokens) <= 1:
        return False
    overlap = new_tokens & old_tokens
    return bool(overlap) and new_tokens != old_tokens


def _classify_with_llm(
    new_claim: ExtractedClaim,
    old_claim: Claim,
    predicate: Predicate,
    raw_text: str,
    llm: LLMProvider,
    settings: Settings,
    fallback_relation: RelationType,
) -> tuple[RelationType, str]:
    """Call cached LLM relation classifier for ambiguous cases, with safe deterministic fallback."""
    prompt = render_prompt(
        settings.prompts_dir,
        CLASSIFY_PROMPT_FILE,
        predicate_name=predicate.name,
        cardinality=predicate.cardinality.value,
        old_subject=old_claim.subject,
        old_predicate=old_claim.predicate,
        old_object=old_claim.object,
        old_scope=json.dumps(old_claim.scope, sort_keys=True),
        old_raw_text=old_claim.raw_text,
        new_subject=new_claim.subject,
        new_predicate=new_claim.predicate,
        new_object=new_claim.object,
        new_scope=json.dumps(new_claim.scope, sort_keys=True),
        new_negation=str(new_claim.negation).lower(),
        new_raw_text=raw_text,
    )
    try:
        response = llm.complete_json(prompt, ClassificationResponse)
        return response.relation, response.rationale or "Classified by LLM."
    except LLMError:
        return (
            fallback_relation,
            f"Ambiguous pair resolved via deterministic fallback ({fallback_relation.value}).",
        )


def classify(
    new_claim: ExtractedClaim,
    old_claim: Claim,
    predicate: Predicate,
    llm: LLMProvider,
    settings: Settings,
    raw_text: str = "",
) -> tuple[RelationType, str]:
    """Classify the relation between a new claim and an existing candidate claim."""
    # Cross-subject or cross-predicate matches (from embedding search) are ambiguous -> LLM.
    if new_claim.subject != old_claim.subject or new_claim.predicate != old_claim.predicate:
        return _classify_with_llm(
            new_claim=new_claim,
            old_claim=old_claim,
            predicate=predicate,
            raw_text=raw_text,
            llm=llm,
            settings=settings,
            fallback_relation=RelationType.UNRELATED,
        )

    new_scope = _normalize_scope(new_claim.scope)
    old_scope = _normalize_scope(old_claim.scope)
    if new_scope != old_scope:
        return (
            RelationType.DIFFERENT_CONTEXT,
            f"Scopes differ ({new_scope or 'global'} vs {old_scope or 'global'}).",
        )

    new_obj = _normalize_value(new_claim.object)
    old_obj = _normalize_value(old_claim.object)

    if new_claim.negation and new_obj == old_obj:
        return (
            RelationType.CONTRADICTS,
            f"Explicit negation contradicts existing value '{old_claim.object}'.",
        )

    if not new_claim.negation and new_obj == old_obj:
        return (
            RelationType.SAME,
            f"Identical value '{old_claim.object}' in the same scope.",
        )

    if not new_claim.negation and _is_refinement(new_obj, old_obj):
        return (
            RelationType.REFINES,
            f"New value '{new_claim.object}' refines existing value '{old_claim.object}'.",
        )

    if predicate.cardinality == Cardinality.MANY:
        return (
            RelationType.UNRELATED,
            f"Predicate '{predicate.name}' has MANY cardinality and values do not conflict.",
        )

    # ONE cardinality with differing values in the same scope:
    # Call LLM only for ambiguous multi-word overlapping descriptions.
    if not new_claim.negation and _is_ambiguous_value_pair(new_obj, old_obj):
        return _classify_with_llm(
            new_claim=new_claim,
            old_claim=old_claim,
            predicate=predicate,
            raw_text=raw_text,
            llm=llm,
            settings=settings,
            fallback_relation=RelationType.CONTRADICTS,
        )

    return (
        RelationType.CONTRADICTS,
        f"ONE-cardinality predicate '{predicate.name}' has conflicting values "
        f"('{old_claim.object}' vs '{new_claim.object}') in the same scope.",
    )
