"""Phase 1 engine tests covering every decision action, edge case, API endpoint, and demo world."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.config import Settings
from app.demo_world import load_demo_events
from app.engine.candidates import build_claim_embedding_text, find_candidates
from app.engine.classifier import classify
from app.engine.pipeline import ingest
from app.llm.cache import DiskLLMCache
from app.llm.embeddings import EmbeddingService
from app.llm.providers import LLMProvider, NullProvider
from app.main import create_app
from app.store.db import Database
from app.store.models import (
    Action,
    Cardinality,
    Claim,
    ConflictType,
    ExtractedClaim,
    LinkKind,
    Predicate,
    RelationType,
    ReviewKind,
    ReviewStatus,
    Source,
    SourceType,
    Status,
)
from app.store.repositories import Store


@pytest.fixture(scope="module")
def shared_embeddings() -> EmbeddingService:
    settings = Settings()
    return EmbeddingService(settings.embedding_model or settings.engine.embeddings.model)


def _make_store(tmp_path: Path, name: str = "engine.db") -> tuple[Store, Settings]:
    settings = Settings(db_path=tmp_path / name, cache_dir=tmp_path / "cache")
    store = Store(Database(settings.db_path), engine_cfg=settings.engine)
    store.initialize()
    return store, settings


class FixedClassificationProvider(LLMProvider):
    """Test-only LLM provider returning a fixed relation classification."""

    provider_name = "fixed_classifier"

    def __init__(self, relation: RelationType, cache: DiskLLMCache | None = None) -> None:
        super().__init__(model="fixed-v1", cache=cache)
        self.relation = relation
        self.calls = 0

    def _call_model(self, prompt: str, schema: type[BaseModel]) -> str:
        self.calls += 1
        return json.dumps(
            {"relation": self.relation.value, "rationale": "Resolved ambiguous phrase."}
        )


def test_action_insert(tmp_path: Path, shared_embeddings: EmbeddingService) -> None:
    store, settings = _make_store(tmp_path)
    result = ingest(
        text="Atlas uses Rust 1.80.",
        source_id="ci-bot",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-03-01T10:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    assert len(result.decisions) == 1
    dec = result.decisions[0]
    assert dec.action == Action.INSERT
    assert dec.conflict_type == ConflictType.NONE
    assert dec.new_claim_id is not None
    assert dec.score_new is not None
    assert "trust" in dec.reason.lower()

    claim = store.claims.get(dec.new_claim_id)
    assert claim is not None
    assert claim.status == Status.CURRENT
    assert claim.subject == "atlas"
    assert claim.predicate == "rust_version"
    assert claim.object == "1.80"


def test_action_reinforce(tmp_path: Path, shared_embeddings: EmbeddingService) -> None:
    store, settings = _make_store(tmp_path)
    first = ingest(
        text="Atlas uses Rust 1.80.",
        source_id="ci-bot",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-03-01T10:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    claim_id = first.decisions[0].new_claim_id
    assert claim_id is not None
    before = store.claims.get(claim_id)
    assert before is not None

    second = ingest(
        text="Atlas uses Rust 1.80.",
        source_id="release-reviewer",
        source_type=SourceType.HUMAN,
        observed_at="2026-03-20T10:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    assert len(second.decisions) == 1
    dec = second.decisions[0]
    assert dec.action == Action.REINFORCE
    assert dec.conflict_type == ConflictType.DUPLICATE
    assert dec.old_claim_id == claim_id

    after = store.claims.get(claim_id)
    assert after is not None
    expected_conf = 1.0 - (1.0 - before.confidence) * (1.0 - 0.5 * 0.7)
    assert after.confidence == pytest.approx(expected_conf, abs=1e-3)
    assert after.last_confirmed_at == "2026-03-20T10:00:00Z"
    assert len(store.provenance.list_for_claim(claim_id)) == 1


def test_action_replace(tmp_path: Path, shared_embeddings: EmbeddingService) -> None:
    store, settings = _make_store(tmp_path)
    first = ingest(
        text="Node 1 uses Python 3.10.",
        source_id="ci-bot",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-03-01T09:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    old_id = first.decisions[0].new_claim_id
    assert old_id is not None

    second = ingest(
        text="Node 1 migrated to Python 3.12.",
        source_id="ci-bot",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-06-01T14:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    assert len(second.decisions) == 1
    dec = second.decisions[0]
    assert dec.action == Action.REPLACE
    assert dec.conflict_type == ConflictType.UPDATE
    assert dec.old_claim_id == old_id
    assert dec.new_claim_id is not None
    assert dec.margin is not None and dec.margin >= settings.thresholds.replace_margin

    old_claim = store.claims.get(old_id)
    new_claim = store.claims.get(dec.new_claim_id)
    assert old_claim is not None and new_claim is not None
    assert old_claim.status == Status.HISTORICAL
    assert old_claim.valid_to == "2026-06-01T14:00:00Z"
    assert new_claim.status == Status.CURRENT
    assert new_claim.supersedes_id == old_id
    assert new_claim.version == 2

    links = store.links.list_all(kind=LinkKind.SUPERSEDES)
    assert any(l.from_id == new_claim.id and l.to_id == old_id for l in links)


def test_action_modify(tmp_path: Path, shared_embeddings: EmbeddingService) -> None:
    store, settings = _make_store(tmp_path)
    first = ingest(
        text="Node 2 uses Python 3.12.",
        source_id="ci-bot",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-06-01T14:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    old_id = first.decisions[0].new_claim_id
    assert old_id is not None

    second = ingest(
        text="Node 2 uses Python 3.12.4.",
        source_id="ci-bot",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-06-02T14:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    assert len(second.decisions) == 1
    dec = second.decisions[0]
    assert dec.action == Action.MODIFY
    assert dec.conflict_type == ConflictType.REFINEMENT
    assert dec.diff == {
        "field": "object",
        "old": "3.12",
        "new": "3.12.4",
        "old_version": 1,
        "new_version": 2,
    }
    assert dec.new_claim_id is not None

    old_claim = store.claims.get(old_id)
    new_claim = store.claims.get(dec.new_claim_id)
    assert old_claim is not None and new_claim is not None
    assert old_claim.status == Status.HISTORICAL
    assert old_claim.valid_to == "2026-06-02T14:00:00Z"
    assert new_claim.status == Status.CURRENT
    assert new_claim.version == 2


def test_action_coexist(tmp_path: Path, shared_embeddings: EmbeddingService) -> None:
    store, settings = _make_store(tmp_path)
    first = ingest(
        text="Gateway uses Redis 7.0.",
        source_id="ci-bot",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-04-15T12:00:00Z",
        context={"env": "staging"},
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    old_id = first.decisions[0].new_claim_id
    assert old_id is not None

    second = ingest(
        text="Gateway uses Redis 7.2.",
        source_id="ci-bot",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-04-15T12:05:00Z",
        context={"env": "prod"},
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    assert len(second.decisions) == 1
    dec = second.decisions[0]
    assert dec.action == Action.COEXIST
    assert dec.conflict_type == ConflictType.CONTEXT_DIFFERENCE
    assert dec.new_claim_id is not None

    old_claim = store.claims.get(old_id)
    new_claim = store.claims.get(dec.new_claim_id)
    assert old_claim is not None and new_claim is not None
    assert old_claim.status == Status.SCOPED
    assert new_claim.status == Status.SCOPED
    assert old_claim.scope == {"env": "staging"}
    assert new_claim.scope == {"env": "prod"}
    assert len(store.links.list_all(kind=LinkKind.SCOPED_TO)) == 1


def test_action_reject_margin(tmp_path: Path, shared_embeddings: EmbeddingService) -> None:
    store, settings = _make_store(tmp_path)
    first = ingest(
        text="Node 3 uses Python 3.12.",
        source_id="ci-bot",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-06-01T14:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    old_id = first.decisions[0].new_claim_id
    assert old_id is not None

    # Agent (trust 0.50) contradicting fresh official (0.765) -> margin <= -0.15 -> REJECT.
    second = ingest(
        text="Node 3 uses Python 3.11.",
        source_id="draft-agent",
        source_type=SourceType.AGENT,
        observed_at="2026-06-02T14:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    assert len(second.decisions) == 1
    dec = second.decisions[0]
    assert dec.action == Action.REJECT
    assert dec.conflict_type == ConflictType.SOURCE_DISAGREEMENT
    assert dec.margin is not None and dec.margin <= settings.thresholds.reject_margin
    assert dec.new_claim_id is not None

    old_claim = store.claims.get(old_id)
    rejected_claim = store.claims.get(dec.new_claim_id)
    assert old_claim is not None and rejected_claim is not None
    assert old_claim.status == Status.CURRENT
    assert rejected_claim.status == Status.REJECTED


def test_action_quarantine_low_margin_and_poison(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    store, settings = _make_store(tmp_path)
    ingest(
        text="Node 4 uses Python 3.12.",
        source_id="ops-a",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-06-01T14:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )

    # 1. Equal-trust disagreement at similar time (margin ~ +0.10, inside [-0.15, +0.15]) -> QUARANTINE.
    low_margin = ingest(
        text="Node 4 uses Python 3.13.",
        source_id="ops-b",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-06-01T15:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    dec_lm = low_margin.decisions[0]
    assert dec_lm.action == Action.QUARANTINE
    assert dec_lm.conflict_type == ConflictType.SOURCE_DISAGREEMENT
    assert dec_lm.new_claim_id is not None
    q_claim = store.claims.get(dec_lm.new_claim_id)
    assert q_claim is not None and q_claim.status == Status.QUARANTINED

    # 2. Unverified low-trust poisoning attempt -> QUARANTINE with POISON_SUSPECT and POISON review item.
    poison = ingest(
        text="Node 4 uses Python 2.7.",
        source_id="random-blog",
        source_type=SourceType.UNVERIFIED,
        observed_at="2026-06-05T15:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    dec_p = poison.decisions[0]
    assert dec_p.action == Action.QUARANTINE
    assert dec_p.conflict_type == ConflictType.POISON_SUSPECT

    # 3. Source explicitly below trust cutoff (0.20 < 0.25) -> QUARANTINE.
    store.sources.create(
        Source(
            id="blocked-feed",
            name="blocked-feed",
            type=SourceType.UNVERIFIED,
            alpha=1.0,
            beta=4.0,
        )
    )
    low_trust = ingest(
        text="Node 4 uses Python 3.8.",
        source_id="blocked-feed",
        source_type=SourceType.UNVERIFIED,
        observed_at="2026-06-06T15:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    assert low_trust.decisions[0].action == Action.QUARANTINE
    assert low_trust.decisions[0].conflict_type == ConflictType.POISON_SUSPECT

    open_reviews = store.reviews.list_all(status=ReviewStatus.OPEN)
    assert len(open_reviews) == 3
    kinds = {r.kind for r in open_reviews}
    assert ReviewKind.CONFLICT in kinds
    assert ReviewKind.POISON in kinds


def test_late_arriving_stale_info(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    store, settings = _make_store(tmp_path)
    current = ingest(
        text="Node 5 uses Python 3.12.",
        source_id="ci-bot",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-06-01T14:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    current_id = current.decisions[0].new_claim_id
    assert current_id is not None

    # Late-arriving claim observed in February (before current valid_from in June).
    stale = ingest(
        text="Node 5 uses Python 3.9.",
        source_id="archive-sync",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-02-01T08:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    dec = stale.decisions[0]
    assert dec.action == Action.REJECT
    assert dec.new_claim_id is not None

    stale_claim = store.claims.get(dec.new_claim_id)
    curr_claim = store.claims.get(current_id)
    assert stale_claim is not None and curr_claim is not None
    assert stale_claim.status == Status.HISTORICAL
    assert stale_claim.valid_from == "2026-02-01T08:00:00Z"
    assert stale_claim.valid_to == curr_claim.valid_from
    assert curr_claim.status == Status.CURRENT


def test_many_cardinality_does_not_conflict_by_value(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    store, settings = _make_store(tmp_path)
    first = ingest(
        text="Team Orion owns the search API.",
        source_id="catalog",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-03-01T10:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    second = ingest(
        text="Team Orion owns the analytics API.",
        source_id="catalog",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-03-02T10:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    assert first.decisions[0].action == Action.INSERT
    assert second.decisions[0].action == Action.INSERT

    active = store.claims.list_active(subject="team orion", predicate="owns_service")
    assert len(active) == 2

    # Explicit negation on a MANY predicate DOES contradict.
    negated = ingest(
        text="Team Orion no longer owns the search API.",
        source_id="catalog",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-10-01T10:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    assert negated.decisions[0].action == Action.REPLACE


def test_candidate_search_embedding_fallback(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    store, settings = _make_store(tmp_path)
    ingest(
        text="Cluster Alpha has region us-west-2.",
        source_id="ci-bot",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-03-01T10:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )

    # Probe with slightly different predicate wording so (subject, predicate) does not match directly.
    probe = ExtractedClaim(
        subject="cluster alpha",
        predicate="cloud_region",
        object="us-west-2",
    )
    probe_vec = shared_embeddings.embed(
        build_claim_embedding_text(probe.subject, probe.predicate, probe.object)
    )
    cands = find_candidates(probe, probe_vec, store, settings)
    assert len(cands) >= 1
    assert cands[0].matched_by == "embedding"
    assert cands[0].similarity > settings.thresholds.candidate_similarity


def test_classify_ambiguous_calls_llm(tmp_path: Path) -> None:
    settings = Settings(cache_dir=tmp_path / "cache")
    pred = Predicate(name="deployed_on", cardinality=Cardinality.ONE, half_life_days=90.0)
    old = Claim(
        subject="gateway",
        predicate="deployed_on",
        object="aws cloud cluster",
        source_id="ci-bot",
        raw_text="Gateway is deployed on aws cloud cluster.",
    )
    new = ExtractedClaim(
        subject="gateway",
        predicate="deployed_on",
        object="cloud cluster east",
    )
    provider = FixedClassificationProvider(
        RelationType.REFINES, cache=DiskLLMCache(settings.cache_dir)
    )
    rel, _ = classify(
        new_claim=new,
        old_claim=old,
        predicate=pred,
        llm=provider,
        settings=settings,
        raw_text="Gateway is deployed on cloud cluster east.",
    )
    assert rel == RelationType.REFINES
    assert provider.calls == 1


def test_demo_world_full_event_sequence_and_api_filters(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    """Run all demo_world.json events through POST /ingest and assert expected actions and GET /decisions."""
    settings = Settings(
        llm_provider="none",
        db_path=tmp_path / "demo.db",
        cache_dir=tmp_path / "cache",
    )
    app = create_app(settings)
    demo_events = load_demo_events(settings.demo_data_path)
    expected_actions = [
        Action.INSERT,      # 1. Server A uses Python 3.10.
        Action.INSERT,      # 2. Service B owns the billing API.
        Action.INSERT,      # 3. Server A needs pip package legacy-sdk...
        Action.INSERT,      # 4. Staging uses Postgres 14.
        Action.COEXIST,     # 5. Prod uses Postgres 16.
        Action.REPLACE,     # 6. Server A migrated to Python 3.12.
        Action.QUARANTINE,  # 7. Unknown source: Server A uses Python 2.7.
    ]
    assert len(demo_events) == len(expected_actions)

    with TestClient(app) as client:
        # Share the already-loaded embedding model to avoid redundant model reloads in tests.
        app.state.embeddings = shared_embeddings

        observed_actions: list[Action] = []
        for event in demo_events:
            resp = client.post(
                "/ingest",
                json={
                    "text": event["text"],
                    "source_id": event["source"],
                    "source_type": event["source_type"],
                    "observed_at": event["observed_at"],
                },
            )
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert len(body["decisions"]) == 1, f"Unexpected decisions for {event}: {body}"
            dec = body["decisions"][0]
            assert dec["reason"]
            observed_actions.append(Action(dec["action"]))

        assert observed_actions == expected_actions

        # Verify old Python 3.10 claim is HISTORICAL with valid_to set.
        py_claims = app.state.store.claims.list_all(
            subject="server a", predicate="python_version"
        )
        by_obj = {c.object: c for c in py_claims}
        assert by_obj["3.10"].status == Status.HISTORICAL
        assert by_obj["3.10"].valid_to == "2026-06-01T14:00:00Z"
        assert by_obj["3.12"].status == Status.CURRENT
        assert by_obj["2.7"].status == Status.QUARANTINED

        # Verify GET /decisions filters by action and source.
        all_decs = client.get("/decisions").json()
        assert len(all_decs) == 7

        replace_decs = client.get("/decisions", params={"action": Action.REPLACE.value}).json()
        assert len(replace_decs) == 1
        assert replace_decs[0]["action"] == Action.REPLACE.value

        deploy_decs = client.get("/decisions", params={"source": "deploy-bot"}).json()
        assert len(deploy_decs) == 3  # INSERT (3.10), REPLACE (3.12), QUARANTINE against 3.12

        scraper_decs = client.get(
            "/decisions",
            params={"action": Action.QUARANTINE.value, "source": "unknown-scraper"},
        ).json()
        assert len(scraper_decs) == 1
        assert scraper_decs[0]["conflict_type"] == ConflictType.POISON_SUSPECT.value
