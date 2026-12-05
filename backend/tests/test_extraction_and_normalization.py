"""Tests for LLM and generic fallback extraction, unknown predicate proposals, and alias resolution."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import BaseModel

from app.config import Settings
from app.engine.extractor import extract_claims, fallback_extract_claims
from app.engine.normalizer import normalize_entity, normalize_predicate
from app.llm.cache import DiskLLMCache
from app.llm.embeddings import EmbeddingService
from app.llm.providers import LLMProvider, NullProvider
from app.store.db import Database
from app.store.models import (
    Cardinality,
    Claim,
    ExtractedClaim,
    SourceType,
    Volatility,
)
from app.store.repositories import Store


@pytest.fixture(scope="module")
def shared_embeddings() -> EmbeddingService:
    settings = Settings()
    return EmbeddingService(settings.embedding_model or settings.engine.embeddings.model)


class ScriptedProvider(LLMProvider):
    """Test-only LLM provider returning scripted JSON responses."""

    provider_name = "scripted"

    def __init__(self, responses: list[str], cache: DiskLLMCache | None = None) -> None:
        super().__init__(model="scripted-v1", cache=cache)
        self._responses = list(responses)
        self.calls = 0

    def _call_model(self, prompt: str, schema: type[BaseModel]) -> str:
        self.calls += 1
        return self._responses.pop(0)


def test_fallback_extractor_handles_non_demo_sentences() -> None:
    """Fallback extractor must handle varied sentences outside the demo world."""
    settings = Settings()
    known = {"region", "uses_package"}

    # 1. General declarative sentence with unseen predicate.
    out_loc = fallback_extract_claims("Alice lives in Berlin.", None, settings, known)
    assert out_loc.extractor == "fallback"
    assert not out_loc.warnings
    assert len(out_loc.claims) == 1
    assert out_loc.claims[0].subject.lower() == "alice"
    assert out_loc.claims[0].predicate == "lives_in"
    assert out_loc.claims[0].object == "Berlin"

    # 2. Version adoption verb with a non-demo runtime.
    out_ver = fallback_extract_claims("Atlas migrated to Rust 1.80.", None, settings, known)
    assert len(out_ver.claims) == 1
    assert out_ver.claims[0].subject.lower() == "atlas"
    assert out_ver.claims[0].predicate == "rust_version"
    assert out_ver.claims[0].object == "1.80"

    # 3. Ownership/management sentence.
    out_own = fallback_extract_claims(
        "Team Phoenix manages the payment gateway.", None, settings, known
    )
    assert len(out_own.claims) == 1
    assert out_own.claims[0].subject.lower() == "team phoenix"
    assert out_own.claims[0].predicate == "manages"
    assert out_own.claims[0].object.lower() == "payment gateway"

    # 4. Explicit negation on a package dependency.
    out_neg = fallback_extract_claims(
        "Worker 4 no longer requires npm package left-pad.", None, settings, known
    )
    assert len(out_neg.claims) == 1
    assert out_neg.claims[0].subject.lower() == "worker 4"
    assert out_neg.claims[0].predicate == "requires_package"
    assert out_neg.claims[0].object == "left-pad"
    assert out_neg.claims[0].negation is True

    # 5. Inline leading scope qualifier.
    out_scope = fallback_extract_claims(
        "In canary, Gateway uses Redis 7.2.", None, settings, known
    )
    assert len(out_scope.claims) == 1
    assert out_scope.claims[0].subject.lower() == "gateway"
    assert out_scope.claims[0].predicate == "redis_version"
    assert out_scope.claims[0].object == "7.2"
    assert out_scope.claims[0].scope == {"env": "canary"}


def test_fallback_extractor_reports_unparseable_text_instead_of_guessing() -> None:
    """When input cannot be parsed into SVO, report empty claims with a clear warning."""
    settings = Settings()
    for bad_input in ("hello", "???", "What version does Atlas use?", "   "):
        outcome = fallback_extract_claims(bad_input, None, settings)
        assert outcome.claims == []
        assert len(outcome.warnings) == 1
        assert "could not parse" in outcome.warnings[0].lower()


def test_llm_extraction_uses_cache_and_merges_context(tmp_path: Path) -> None:
    settings = Settings(cache_dir=tmp_path / "cache")
    payload = json.dumps(
        {
            "claims": [
                {
                    "subject": "Worker 9",
                    "predicate": "go_version",
                    "object": "1.22",
                    "scope": {},
                    "valid_from": "2026-05-01",
                    "negation": False,
                    "certainty": 0.92,
                }
            ]
        }
    )
    provider = ScriptedProvider([payload], cache=DiskLLMCache(settings.cache_dir))

    first = extract_claims(
        "Worker 9 uses Go 1.22.",
        context={"region": "eu-central-1"},
        llm=provider,
        settings=settings,
        known_predicates=["region"],
    )
    second = extract_claims(
        "Worker 9 uses Go 1.22.",
        context={"region": "eu-central-1"},
        llm=provider,
        settings=settings,
        known_predicates=["region"],
    )
    assert first.extractor == "llm"
    assert len(first.claims) == 1
    assert first.claims[0].scope == {"region": "eu-central-1"}
    assert first.claims[0].certainty == pytest.approx(0.92)
    assert second.claims == first.claims
    assert provider.calls == 1


def test_unknown_predicate_is_proposed_validated_and_stored_auto_added(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    settings = Settings(db_path=tmp_path / "pred.db", cache_dir=tmp_path / "cache")
    store = Store(Database(settings.db_path), engine_cfg=settings.engine)
    store.initialize()

    sample = ExtractedClaim(subject="atlas", predicate="rust_version", object="1.80")
    proposal_json = json.dumps(
        {"cardinality": "ONE", "volatility": "high", "rationale": "Compiler versions change often."}
    )
    provider = ScriptedProvider([proposal_json], cache=DiskLLMCache(settings.cache_dir))

    pred = normalize_predicate(
        raw_predicate="rust_version",
        sample_claim=sample,
        raw_text="Atlas migrated to Rust 1.80.",
        store=store,
        llm=provider,
        embeddings=shared_embeddings,
        settings=settings,
    )
    assert pred.name == "rust_version"
    assert pred.cardinality == Cardinality.ONE
    assert pred.volatility == Volatility.HIGH
    assert pred.half_life_days == pytest.approx(30.0)
    assert pred.auto_added is True

    persisted = store.predicates.get("rust_version")
    assert persisted is not None
    assert persisted.auto_added is True

    # Also verify fallback auto-addition when LLM provider is none.
    sample_many = ExtractedClaim(
        subject="team phoenix", predicate="manages_queue", object="orders-q"
    )
    pred_fallback = normalize_predicate(
        raw_predicate="manages_queue",
        sample_claim=sample_many,
        raw_text="Team Phoenix manages orders-q.",
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    assert pred_fallback.name == "manages_queue"
    assert pred_fallback.cardinality == Cardinality.MANY
    assert pred_fallback.auto_added is True


def test_entity_alias_resolution(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    """'srv-a', 'Server A', and 'server a' resolve to one entity; distinct entities stay separate."""
    settings = Settings(db_path=tmp_path / "alias.db")
    store = Store(Database(settings.db_path), engine_cfg=settings.engine)
    store.initialize()
    src = store.sources.get_or_create("ops-bot", SourceType.OFFICIAL)

    first = normalize_entity("Server A", store, shared_embeddings, settings)
    store.claims.create(
        Claim(
            subject=first,
            predicate="python_version",
            object="3.10",
            source_id=src.id,
            raw_text="Server A uses Python 3.10.",
        )
    )

    second = normalize_entity("server a", store, shared_embeddings, settings)
    third = normalize_entity("srv-a", store, shared_embeddings, settings)
    assert first == second == third == "server a"

    # Distinct indexed entity 'Server B' must NOT collapse into 'server a'.
    other = normalize_entity("Server B", store, shared_embeddings, settings)
    assert other == "server b"
    assert other != first

    # Non-demo abbreviation check: 'Database 1' and 'db-1' resolve to one entity.
    db_first = normalize_entity("Database 1", store, shared_embeddings, settings)
    store.claims.create(
        Claim(
            subject=db_first,
            predicate="region",
            object="us-east-1",
            source_id=src.id,
            raw_text="Database 1 has region us-east-1.",
        )
    )
    db_alias = normalize_entity("db-1", store, shared_embeddings, settings)
    assert db_alias == db_first == "database 1"
