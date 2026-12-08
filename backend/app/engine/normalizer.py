"""Entity and predicate normalization using alias tables, abbreviation rules, and embeddings."""

from __future__ import annotations

import re

from app.config import Settings
from app.engine.prompts import render_prompt
from app.llm.embeddings import EmbeddingService, cosine_similarity
from app.llm.errors import LLMError
from app.llm.providers import LLMProvider
from app.store.models import (
    Cardinality,
    ExtractedClaim,
    Predicate,
    PredicateProposalResponse,
    Volatility,
)
from app.store.repositories import Store

PROPOSE_PREDICATE_PROMPT_FILE = "propose_predicate.txt"

_LEADING_ARTICLE_RE = re.compile(r"^(?:the|a|an)\s+", re.IGNORECASE)
_SEPARATOR_RE = re.compile(r"[-_/\s]+")
_NON_PREDICATE_CHARS_RE = re.compile(r"[^a-z0-9_]+")
_VOWELS = frozenset("aeiou")
# Minimum token lengths for domain-agnostic abbreviation matching (linguistic constants).
_MIN_ABBREV_LENGTH = 2
_MIN_PREFIX_LENGTH = 3
_MIN_ABBREV_LENGTH_GAP = 2


def _clean_entity_surface(raw: str) -> str:
    """Lowercase, collapse spaces, and remove leading English articles."""
    cleaned = re.sub(r"\s+", " ", raw.strip().lower())
    cleaned = _LEADING_ARTICLE_RE.sub("", cleaned).strip()
    return cleaned


def _tokenize_entity(text: str) -> list[str]:
    """Split an entity phrase into lowercase alphanumeric tokens across separators."""
    spaced = _SEPARATOR_RE.sub(" ", text.strip().lower()).strip()
    return [tok for tok in spaced.split(" ") if tok]


def _is_discriminator_token(token: str) -> bool:
    """Return True if a token is a short identifier/index (single letter or number)."""
    return len(token) == 1 or token.isdigit()


def _has_conflicting_trailing_discriminator(
    tokens_a: list[str], tokens_b: list[str]
) -> bool:
    """Prevent merging distinct indexed entities such as 'node 1' vs 'node 2'."""
    if not tokens_a or not tokens_b:
        return False
    tail_a, tail_b = tokens_a[-1], tokens_b[-1]
    if _is_discriminator_token(tail_a) and _is_discriminator_token(tail_b):
        return tail_a != tail_b
    return False


def _is_ordered_subsequence(short: str, full: str) -> bool:
    """Return True if every character of short appears in order inside full."""
    idx = 0
    for ch in full:
        if idx < len(short) and ch == short[idx]:
            idx += 1
    return idx == len(short)


def _is_generic_abbreviation(token_a: str, token_b: str) -> bool:
    """Return True when one token is a generic prefix or consonant abbreviation of the other."""
    if token_a == token_b:
        return True
    short, full = (token_a, token_b) if len(token_a) < len(token_b) else (token_b, token_a)
    if len(short) < _MIN_ABBREV_LENGTH or len(full) - len(short) < _MIN_ABBREV_LENGTH_GAP:
        return False
    if short[0] != full[0]:
        return False
    if len(short) >= _MIN_PREFIX_LENGTH and full.startswith(short):
        return True
    # Consonant-skeleton abbreviation (e.g., "srv" -> "server", "db" -> "database", "svc" -> "service").
    short_vowels = sum(1 for ch in short[1:] if ch in _VOWELS)
    if short_vowels == 0 and _is_ordered_subsequence(short, full):
        return True
    return False


def _matches_abbreviated_entity(tokens_a: list[str], tokens_b: list[str]) -> bool:
    """Match multi-token entities whose discriminator tails match and head words abbreviate."""
    if len(tokens_a) != len(tokens_b) or len(tokens_a) < 2:
        return False
    if tokens_a[1:] != tokens_b[1:]:
        return False
    return _is_generic_abbreviation(tokens_a[0], tokens_b[0])


def normalize_entity(
    raw_subject: str,
    store: Store,
    embeddings: EmbeddingService,
    settings: Settings,
    *,
    infer_aliases: bool = True,
) -> str:
    """Resolve an entity name to a canonical name via alias table, rules, and embeddings."""
    surface = _clean_entity_surface(raw_subject)
    if not surface:
        return ""
    tokens = _tokenize_entity(surface)
    spaced = " ".join(tokens)

    # 1. Exact alias table lookup (both raw surface and separator-normalized form).
    for candidate_key in (surface, spaced):
        existing_alias = store.aliases.get(candidate_key)
        if existing_alias is not None:
            return existing_alias.canonical_name

    # 2. Check existing canonical subjects stored in claims.
    known_subjects = store.claims.list_distinct_subjects()
    if surface in known_subjects:
        return surface
    if spaced in known_subjects:
        if surface != spaced:
            store.aliases.upsert(surface, spaced)
        return spaced
    if not infer_aliases:
        return spaced or surface

    # 3. Generic abbreviation / separator match against known subjects.
    for known in known_subjects:
        known_tokens = _tokenize_entity(known)
        if tokens == known_tokens or _matches_abbreviated_entity(tokens, known_tokens):
            store.aliases.upsert(surface, known)
            if spaced != surface:
                store.aliases.upsert(spaced, known)
            return known

    # 4. Embedding cosine similarity against known subjects (with discriminator guard).
    if known_subjects:
        threshold = settings.thresholds.entity_alias_similarity
        query_vec = embeddings.embed(spaced)
        best_subject: str | None = None
        best_sim = -1.0
        for known in known_subjects:
            known_tokens = _tokenize_entity(known)
            if _has_conflicting_trailing_discriminator(tokens, known_tokens):
                continue
            sim = cosine_similarity(query_vec, embeddings.embed(known))
            if sim > best_sim:
                best_sim = sim
                best_subject = known
        if best_subject is not None and best_sim >= threshold:
            store.aliases.upsert(surface, best_subject)
            if spaced != surface:
                store.aliases.upsert(spaced, best_subject)
            return best_subject

    # New canonical entity: record separator alias if hyphenated/underscored.
    canonical = spaced if len(tokens) > 1 else surface
    if surface != canonical:
        store.aliases.upsert(surface, canonical)
    return canonical


def canonicalize_predicate_name(raw_predicate: str) -> str:
    """Normalize a raw predicate string into snake_case."""
    lowered = raw_predicate.strip().lower()
    underscored = _SEPARATOR_RE.sub("_", lowered)
    cleaned = _NON_PREDICATE_CHARS_RE.sub("", underscored)
    return re.sub(r"_+", "_", cleaned).strip("_")


def _predicates_have_distinct_version_subject(pred_a: str, pred_b: str) -> bool:
    """Prevent merging distinct '<tool>_version' predicates via embedding similarity."""
    suffix = "_version"
    if pred_a.endswith(suffix) and pred_b.endswith(suffix):
        return pred_a != pred_b
    return False


def _propose_unknown_predicate(
    predicate_name: str,
    sample_claim: ExtractedClaim,
    raw_text: str,
    llm: LLMProvider,
    settings: Settings,
) -> Predicate:
    """Propose cardinality and volatility for an unseen predicate via LLM or config defaults."""
    prompt = render_prompt(
        settings.prompts_dir,
        PROPOSE_PREDICATE_PROMPT_FILE,
        predicate_name=predicate_name,
        subject=sample_claim.subject,
        object=sample_claim.object,
        raw_text=raw_text,
    )
    try:
        proposal = llm.complete_json(prompt, PredicateProposalResponse)
        cardinality = proposal.cardinality
        volatility = proposal.volatility
    except LLMError:
        defaults = settings.engine.unknown_predicate_defaults
        volatility = defaults.default_volatility
        cardinality = defaults.default_cardinality
        for prefix in defaults.many_verb_prefixes:
            if predicate_name == prefix or predicate_name.startswith(f"{prefix}_"):
                cardinality = Cardinality.MANY
                break

    half_life = settings.engine.volatility_half_lives[volatility]
    return Predicate(
        name=predicate_name,
        cardinality=cardinality,
        half_life_days=half_life,
        volatility=volatility,
        auto_added=True,
    )


def normalize_predicate(
    raw_predicate: str,
    sample_claim: ExtractedClaim,
    raw_text: str,
    store: Store,
    llm: LLMProvider,
    embeddings: EmbeddingService,
    settings: Settings,
    *,
    infer_aliases: bool = True,
) -> Predicate:
    """Resolve a predicate to the SQLite registry, auto-adding unknown predicates dynamically."""
    canonical = canonicalize_predicate_name(raw_predicate)
    if not canonical:
        canonical = "related_to"

    # 1. Exact registry match.
    existing = store.predicates.get(canonical)
    if existing is not None:
        return existing

    # 2. Alias map from engine.yaml.
    alias_target = settings.predicate_aliases.get(canonical)
    if alias_target is not None:
        aliased = store.predicates.get(alias_target)
        if aliased is not None:
            return aliased

    # 3. Embedding similarity against existing predicates in the registry.
    all_predicates = store.predicates.list_all() if infer_aliases else []
    if all_predicates:
        threshold = settings.thresholds.predicate_similarity
        query_vec = embeddings.embed(canonical.replace("_", " "))
        best_pred: Predicate | None = None
        best_sim = -1.0
        for pred in all_predicates:
            if _predicates_have_distinct_version_subject(canonical, pred.name):
                continue
            sim = cosine_similarity(query_vec, embeddings.embed(pred.name.replace("_", " ")))
            if sim > best_sim:
                best_sim = sim
                best_pred = pred
        if best_pred is not None and best_sim >= threshold:
            return best_pred

    # 4. Unknown predicate: propose cardinality and volatility, validate, store as auto_added.
    proposed = _propose_unknown_predicate(
        predicate_name=canonical,
        sample_claim=sample_claim,
        raw_text=raw_text,
        llm=llm,
        settings=settings,
    )
    return store.predicates.upsert(proposed)


def normalize_object(raw_object: str) -> str:
    """Clean whitespace and leading articles while preserving version and identifier casing."""
    cleaned = re.sub(r"\s+", " ", raw_object.strip())
    cleaned = _LEADING_ARTICLE_RE.sub("", cleaned).strip()
    return cleaned


def normalize_claim(
    extracted: ExtractedClaim,
    raw_text: str,
    store: Store,
    llm: LLMProvider,
    embeddings: EmbeddingService,
    settings: Settings,
    *,
    infer_aliases: bool = True,
) -> tuple[ExtractedClaim, Predicate]:
    """Normalize subject, predicate, object, and scope of an ExtractedClaim."""
    scope_cfg = settings.engine.scope_extraction
    scope_lookup: dict[str, tuple[str, str]] = {}
    for dimension, keywords in scope_cfg.dimensions.items():
        for kw in keywords:
            key = kw.strip().lower()
            scope_lookup[key] = (dimension, scope_cfg.canonical_values.get(key, key))

    normalized_scope = {
        k.strip().lower(): scope_cfg.canonical_values.get(
            v.strip().lower(), v.strip().lower()
        )
        for k, v in extracted.scope.items()
        if k.strip() and v.strip()
    }

    raw_subject = extracted.subject
    subj_clean = _clean_entity_surface(raw_subject)
    if infer_aliases and subj_clean in scope_lookup:
        dim, canonical_val = scope_lookup[subj_clean]
        normalized_scope.setdefault(dim, canonical_val)
        raw_subject = scope_cfg.default_scoped_subject

    canonical_subject = normalize_entity(
        raw_subject, store=store, embeddings=embeddings, settings=settings,
        infer_aliases=infer_aliases,
    )
    predicate = normalize_predicate(
        extracted.predicate,
        sample_claim=extracted,
        raw_text=raw_text,
        store=store,
        llm=llm,
        embeddings=embeddings,
        settings=settings,
        infer_aliases=infer_aliases,
    )
    canonical_object = normalize_object(extracted.object) if infer_aliases else extracted.object
    normalized = extracted.model_copy(
        update={
            "subject": canonical_subject,
            "predicate": predicate.name,
            "object": canonical_object,
            "scope": normalized_scope,
        }
    )
    return normalized, predicate
