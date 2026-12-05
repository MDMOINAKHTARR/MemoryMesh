"""Phase 2 tests: temporal as_of, Beta trust, decay, retrieval, NetworkX graph, history, demo, and SSE."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.config import Settings
from app.engine.events import DecisionEventBus
from app.engine.graph import MemoryGraphManager
from app.engine.pipeline import ingest
from app.engine.retriever import query_memory
from app.engine.scoring import effective_confidence
from app.engine.trust import apply_feedback
from app.llm.cache import DiskLLMCache
from app.llm.embeddings import EmbeddingService
from app.llm.providers import LLMProvider, NullProvider
from app.main import create_app
from app.store.db import Database
from app.store.models import (
    Action,
    Claim,
    FeedbackOutcome,
    LinkKind,
    SourceType,
    Status,
)
from app.store.repositories import Store


@pytest.fixture(scope="module")
def shared_embeddings() -> EmbeddingService:
    settings = Settings()
    return EmbeddingService(settings.embedding_model or settings.engine.embeddings.model)


def _make_test_app(tmp_path: Path, name: str, embeddings: EmbeddingService):
    settings = Settings(
        llm_provider="none",
        db_path=tmp_path / name,
        cache_dir=tmp_path / "cache",
    )
    app = create_app(settings)
    return app, settings


class GroundedAnswerProvider(LLMProvider):
    """Test-only LLM provider verifying answer_query.txt prompt grounding."""

    provider_name = "grounded_test"

    def __init__(self, answer_text: str, cache: DiskLLMCache | None = None) -> None:
        super().__init__(model="grounded-v1", cache=cache)
        self.answer_text = answer_text
        self.last_prompt = ""
        self.calls = 0

    def _call_model(self, prompt: str, schema: type[BaseModel]) -> str:
        self.calls += 1
        self.last_prompt = prompt
        return json.dumps({"answer": self.answer_text, "cited_claim_ids": []})


def test_time_travel_returns_3_10_in_march_and_3_12_now(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    app, _ = _make_test_app(tmp_path, "time_travel.db", shared_embeddings)
    with TestClient(app) as client:
        app.state.embeddings = shared_embeddings

        seed_resp = client.post("/demo/seed")
        assert seed_resp.status_code == 200
        assert seed_resp.json()["events_processed"] == 7

        # Query "now": must return 3.12 and surface open conflict for quarantined 2.7.
        now_resp = client.get("/query", params={"q": "what Python does Server A use"})
        assert now_resp.status_code == 200
        now_body = now_resp.json()
        assert "3.12" in now_body["answer"]
        assert now_body["supporting_claims"][0]["object"] == "3.12"
        assert now_body["supporting_claims"][0]["status"] == Status.CURRENT.value
        assert any(c["new_object"] == "2.7" for c in now_body["open_conflicts"])

        # Same query with as_of in March (both mid-March and exact March 1 date-only): must return 3.10.
        for march_date in ("2026-03-15", "2026-03-01"):
            march_resp = client.get(
                "/query",
                params={"q": "what Python does Server A use", "as_of": march_date},
            )
            assert march_resp.status_code == 200
            march_body = march_resp.json()
            assert "3.10" in march_body["answer"]
            assert march_body["supporting_claims"][0]["object"] == "3.10"
            assert all(c["object"] != "3.12" for c in march_body["supporting_claims"])
            assert march_body["open_conflicts"] == []

        # Scope-filtered queries separate staging (14) and prod (16).
        staging_resp = client.get(
            "/query", params={"q": "Postgres version", "scope": "env=staging"}
        )
        assert staging_resp.status_code == 200
        assert "14" in staging_resp.json()["answer"]
        assert all(c["object"] == "14" for c in staging_resp.json()["supporting_claims"])

        prod_resp = client.get(
            "/query", params={"q": "Postgres version", "scope": "env=prod"}
        )
        assert prod_resp.status_code == 200
        assert "16" in prod_resp.json()["answer"]
        assert all(c["object"] == "16" for c in prod_resp.json()["supporting_claims"])


def test_confidence_decay_math_with_fast_forwarded_clock() -> None:
    high_vol = Claim(
        subject="node 1",
        predicate="python_version",
        object="3.12",
        confidence=0.80,
        half_life_days=30.0,
        source_id="ci",
        raw_text="Node 1 uses Python 3.12.",
        observed_at="2026-06-01T00:00:00Z",
        last_confirmed_at="2026-06-01T00:00:00Z",
    )
    no_decay = Claim(
        subject="node 1",
        predicate="region",
        object="us-east-1",
        confidence=0.80,
        half_life_days=None,
        source_id="ci",
        raw_text="Node 1 has region us-east-1.",
        observed_at="2026-06-01T00:00:00Z",
        last_confirmed_at="2026-06-01T00:00:00Z",
    )

    assert effective_confidence(high_vol, now="2026-06-01T00:00:00Z") == pytest.approx(0.80)
    # 30 days later = 1 half-life -> 0.40
    assert effective_confidence(high_vol, now="2026-07-01T00:00:00Z") == pytest.approx(0.40, abs=1e-4)
    # 60 days later = 2 half-lives -> 0.20
    assert effective_confidence(high_vol, now="2026-07-31T00:00:00Z") == pytest.approx(0.20, abs=1e-4)
    # Null half-life never decays even 10 years later.
    assert effective_confidence(no_decay, now="2036-06-01T00:00:00Z") == pytest.approx(0.80)


def test_reconfirmation_resets_decay_clock(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    settings = Settings(db_path=tmp_path / "reconfirm.db")
    store = Store(Database(settings.db_path), engine_cfg=settings.engine)
    store.initialize()

    res1 = ingest(
        text="Atlas uses Python 3.12.",
        source_id="ci-bot",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-06-01T00:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    claim_id = res1.decisions[0].new_claim_id
    assert claim_id is not None
    c_initial = store.claims.get(claim_id)
    assert c_initial is not None

    # Fast-forward 30 days: confidence decays by half.
    decayed = effective_confidence(c_initial, now="2026-07-01T00:00:00Z")
    assert decayed == pytest.approx(c_initial.confidence * 0.5, abs=1e-4)

    # Reconfirm via POST /feedback logic at fast-forwarded clock (2026-07-01).
    fb = apply_feedback(
        claim_id=claim_id,
        outcome=FeedbackOutcome.CONFIRMED,
        store=store,
        settings=settings,
        now="2026-07-01T00:00:00Z",
    )
    c_after = store.claims.get(claim_id)
    assert c_after is not None
    assert c_after.last_confirmed_at == "2026-07-01T00:00:00Z"
    assert c_after.confidence > c_initial.confidence
    # Decay clock reset -> effective_confidence at 2026-07-01 equals the new base confidence.
    assert effective_confidence(c_after, now="2026-07-01T00:00:00Z") == pytest.approx(
        fb.claim_confidence, abs=1e-4
    )
    assert fb.trust_after > fb.trust_before


def test_refuted_feedback_drops_trust_and_later_conflict_loses(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    app, _ = _make_test_app(tmp_path, "trust_drop.db", shared_embeddings)
    with TestClient(app) as client:
        app.state.embeddings = shared_embeddings

        # Source B starts as official (prior 0.90, alpha=3.6, beta=0.4).
        bad_ing = client.post(
            "/ingest",
            json={
                "text": "Worker 9 uses Python 3.8.",
                "source_id": "flaky-ci",
                "source_type": "official",
                "observed_at": "2026-05-01T00:00:00Z",
            },
        )
        bad_claim_id = bad_ing.json()["decisions"][0]["new_claim_id"]

        # Refute Source B's claim via POST /feedback -> beta increases by 2.0 (trust 3.6/6.0 = 0.60).
        fb_resp = client.post(
            "/feedback",
            json={"claim_id": bad_claim_id, "outcome": "refuted", "note": "Wrong version"},
        )
        assert fb_resp.status_code == 200
        fb_body = fb_resp.json()
        assert fb_body["trust_before"] == pytest.approx(0.90, abs=1e-4)
        assert fb_body["trust_after"] == pytest.approx(0.60, abs=1e-4)
        assert fb_body["beta"] == pytest.approx(2.4, abs=1e-4)
        assert fb_body["event"]["outcome"] == FeedbackOutcome.REFUTED.value

        # Verify GET /sources reflects updated trust, alpha, beta, claim_count, and trust_history.
        sources = {s["id"]: s for s in client.get("/sources").json()}
        assert sources["flaky-ci"]["trust"] == pytest.approx(0.60, abs=1e-4)
        assert sources["flaky-ci"]["claim_count"] == 1
        assert len(sources["flaky-ci"]["trust_history"]) == 1

        # Trusted Source A establishes a fresh claim (trust 0.90 -> c_base 0.765).
        client.post(
            "/ingest",
            json={
                "text": "Worker 10 uses Python 3.12.",
                "source_id": "reliable-ci",
                "source_type": "official",
                "observed_at": "2026-06-01T00:00:00Z",
            },
        )

        # Now flaky-ci (trust dropped to 0.60) tries to overwrite Worker 10 -> score_new=0.61 vs 0.765 -> margin=-0.155 -> REJECT!
        conflict_resp = client.post(
            "/ingest",
            json={
                "text": "Worker 10 uses Python 3.11.",
                "source_id": "flaky-ci",
                "source_type": "official",
                "observed_at": "2026-06-01T01:00:00Z",
            },
        )
        assert conflict_resp.status_code == 200
        dec = conflict_resp.json()["decisions"][0]
        assert dec["action"] == Action.REJECT.value
        assert dec["margin"] <= -0.15


def test_historical_and_quarantined_never_outrank_current_for_now_queries(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    app, _ = _make_test_app(tmp_path, "rank_order.db", shared_embeddings)
    with TestClient(app) as client:
        app.state.embeddings = shared_embeddings
        client.post("/demo/seed")

        # Fast-forward clock far into the future so CURRENT Python 3.12 has decayed heavily,
        # while QUARANTINED Python 2.7 (observed 9 days later) has slightly higher raw recency/cosine.
        app.state.clock = lambda: "2026-12-05T00:00:00Z"

        resp = client.get("/query", params={"q": "what Python does Server A use"})
        assert resp.status_code == 200
        claims = resp.json()["supporting_claims"]
        assert len(claims) >= 2
        assert claims[0]["status"] == Status.CURRENT.value
        assert claims[0]["object"] == "3.12"

        # Verify no HISTORICAL or QUARANTINED claim appears before any CURRENT claim.
        seen_non_active = False
        for c in claims:
            if c["status"] in (Status.HISTORICAL.value, Status.QUARANTINED.value):
                seen_non_active = True
            elif c["status"] == Status.CURRENT.value:
                assert not seen_non_active


def test_graph_as_of_and_claim_history_supersession_chain(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    app, _ = _make_test_app(tmp_path, "graph_hist.db", shared_embeddings)
    with TestClient(app) as client:
        app.state.embeddings = shared_embeddings
        client.post("/demo/seed")

        # Refine 3.12 -> 3.12.4 so we have a 3-node supersession chain: 3.10 -> 3.12 -> 3.12.4.
        mod_resp = client.post(
            "/ingest",
            json={
                "text": "Server A uses Python 3.12.4.",
                "source_id": "deploy-bot",
                "source_type": "official",
                "observed_at": "2026-06-15T10:00:00Z",
            },
        )
        assert mod_resp.json()["decisions"][0]["action"] == Action.MODIFY.value
        latest_id = mod_resp.json()["decisions"][0]["new_claim_id"]

        # Full graph includes SUPERSEDES, SCOPED_TO, CONTRADICTS, and DEPENDS_ON edges.
        full_graph = client.get("/graph").json()
        assert full_graph["node_count"] == 8
        edge_kinds = {e["kind"] for e in full_graph["edges"]}
        assert LinkKind.SUPERSEDES.value in edge_kinds
        assert LinkKind.SCOPED_TO.value in edge_kinds
        assert LinkKind.CONTRADICTS.value in edge_kinds
        assert LinkKind.DEPENDS_ON.value in edge_kinds

        # Point-in-time graph as of March 15 excludes April/June facts and shows 3.10 active.
        march_graph = client.get("/graph", params={"as_of": "2026-03-15"}).json()
        march_objs = [n["object"] for n in march_graph["nodes"]]
        assert "3.10" in march_objs
        assert "3.12" not in march_objs
        assert "3.12.4" not in march_objs
        assert "2.7" not in march_objs
        py_march = [n for n in march_graph["nodes"] if n["predicate"] == "python_version"][0]
        assert py_march["status"] == Status.CURRENT.value

        # Claim history returns full ordered chain [3.10, 3.12, 3.12.4] regardless of which ID is queried.
        hist = client.get(f"/claims/{latest_id}/history").json()
        assert [c["object"] for c in hist["chain"]] == ["3.10", "3.12", "3.12.4"]
        assert len(hist["edges"]) == 2
        first_id = hist["chain"][0]["id"]
        hist_from_first = client.get(f"/claims/{first_id}/history").json()
        assert [c["object"] for c in hist_from_first["chain"]] == ["3.10", "3.12", "3.12.4"]


def test_demo_reset_wipes_runtime_state(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    app, _ = _make_test_app(tmp_path, "reset.db", shared_embeddings)
    with TestClient(app) as client:
        app.state.embeddings = shared_embeddings
        client.post("/demo/seed")
        assert len(client.get("/sources").json()) > 0
        assert len(client.get("/decisions").json()) == 7

        reset_resp = client.post("/demo/reset")
        assert reset_resp.status_code == 200
        assert reset_resp.json()["claims_count"] == 0
        assert reset_resp.json()["decisions_count"] == 0
        assert reset_resp.json()["sources_count"] == 0
        assert client.get("/sources").json() == []
        assert client.get("/decisions").json() == []
        assert client.get("/graph").json()["node_count"] == 0


def test_query_answer_prompt_forbids_outside_knowledge(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    settings = Settings(db_path=tmp_path / "llm_q.db", cache_dir=tmp_path / "cache")
    store = Store(Database(settings.db_path), engine_cfg=settings.engine)
    store.initialize()
    ingest(
        text="Atlas uses Rust 1.80.",
        source_id="ci-bot",
        source_type=SourceType.OFFICIAL,
        observed_at="2026-06-01T10:00:00Z",
        context=None,
        store=store,
        llm=NullProvider(),
        embeddings=shared_embeddings,
        settings=settings,
    )
    provider = GroundedAnswerProvider(
        "Atlas uses Rust 1.80.", cache=DiskLLMCache(settings.cache_dir)
    )
    resp = query_memory(
        q="What Rust version does Atlas use?",
        now="2026-06-02T10:00:00Z",
        store=store,
        llm=provider,
        embeddings=shared_embeddings,
        settings=settings,
    )
    assert resp.answer_source == "llm"
    assert resp.answer == "Atlas uses Rust 1.80."
    assert provider.calls == 1
    assert "never use outside knowledge" in provider.last_prompt.lower()


def test_sse_stream_emits_decision_event_on_ingest(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    """Verify GET /stream emits an SSE decision JSON event the moment POST /ingest runs."""
    from starlette.requests import Request as StarletteRequest

    from app.api.stream import stream_decisions

    app, _ = _make_test_app(tmp_path, "sse.db", shared_embeddings)

    async def _run_sse_check() -> dict:
        async with app.router.lifespan_context(app):
            app.state.embeddings = shared_embeddings

            async def _receive() -> dict:
                await asyncio.sleep(60)
                return {"type": "http.disconnect"}

            scope = {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "GET",
                "scheme": "http",
                "path": "/stream",
                "raw_path": b"/stream",
                "query_string": b"",
                "headers": [],
                "app": app,
            }
            req = StarletteRequest(scope, receive=_receive)
            sse_response = await stream_decisions(req)
            assert sse_response.media_type == "text/event-stream"

            received: dict = {}

            async def _consume_one() -> None:
                async for raw_chunk in sse_response.body_iterator:
                    text = (
                        raw_chunk.decode("utf-8")
                        if isinstance(raw_chunk, bytes)
                        else str(raw_chunk)
                    )
                    if text.startswith(":"):
                        continue
                    event_name = ""
                    for line in text.splitlines():
                        if line.startswith("event:"):
                            event_name = line.split(":", 1)[1].strip()
                        elif line.startswith("data:"):
                            received["event"] = event_name
                            received["data"] = json.loads(line.split(":", 1)[1].strip())
                            return

            consumer_task = asyncio.create_task(_consume_one())
            for _ in range(50):
                if app.state.event_bus.subscriber_count > 0:
                    break
                await asyncio.sleep(0.02)
            assert app.state.event_bus.subscriber_count == 1

            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://testserver"
            ) as client:
                ing_resp = await client.post(
                    "/ingest",
                    json={
                        "text": "Atlas uses Rust 1.80.",
                        "source_id": "ci-bot",
                        "source_type": "official",
                        "observed_at": "2026-06-01T10:00:00Z",
                    },
                )
            assert ing_resp.status_code == 200
            expected_dec = ing_resp.json()["decisions"][0]

            await asyncio.wait_for(consumer_task, timeout=5.0)
            received["expected_id"] = expected_dec["id"]
            return received

    result = asyncio.run(_run_sse_check())
    assert result["event"] == "decision"
    assert result["data"]["id"] == result["expected_id"]
    assert result["data"]["action"] == Action.INSERT.value
