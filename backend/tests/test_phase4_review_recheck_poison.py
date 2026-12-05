"""Phase 4 tests: review queue resolution, dependency NEEDS_RECHECK, 5-signal poison scoring, confidence curve, and time travel."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.engine.scoring import compute_poison_score
from app.llm.embeddings import EmbeddingService
from app.main import create_app
from app.store.models import (
    Action,
    ConflictType,
    FeedbackOutcome,
    LinkKind,
    RelationType,
    ResolvedBy,
    ReviewKind,
    ReviewResolution,
    SourceType,
    Status,
)


@pytest.fixture(scope="module")
def shared_embeddings() -> EmbeddingService:
    settings = Settings()
    return EmbeddingService(settings.embedding_model or settings.engine.embeddings.model)


def _make_app(tmp_path: Path, name: str):
    settings = Settings(
        llm_provider="none",
        db_path=tmp_path / name,
        cache_dir=tmp_path / "cache",
    )
    return create_app(settings), settings


def test_five_signal_poison_score_uses_config_cutoffs() -> None:
    settings = Settings()
    # All 5 risk signals active -> 1.00 >= 0.60
    high = compute_poison_score(
        source_trust=0.30,
        source_type=SourceType.UNVERIFIED,
        old_status=Status.CURRENT,
        old_effective_conf=0.80,
        semantic_distance=0.60,
        source_claim_count=0,
        relation=RelationType.CONTRADICTS,
        settings=settings,
    )
    assert high == pytest.approx(1.0)
    assert high >= settings.thresholds.poison_score_cutoff

    # Trusted established official source -> well below 0.60
    low = compute_poison_score(
        source_trust=0.90,
        source_type=SourceType.OFFICIAL,
        old_status=Status.CURRENT,
        old_effective_conf=0.50,
        semantic_distance=0.10,
        source_claim_count=10,
        relation=RelationType.CONTRADICTS,
        settings=settings,
    )
    assert low < settings.thresholds.poison_score_cutoff


def test_poisoning_quarantined_keep_old_drops_trust_and_repeat_quarantined(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    app, _ = _make_app(tmp_path, "poison_loop.db")
    with TestClient(app) as client:
        app.state.embeddings = shared_embeddings

        # Seed demo world: event #7 from unknown-scraper (unverified) is quarantined as POISON.
        seed_res = client.post("/demo/seed")
        assert seed_res.status_code == 200

        open_reviews = client.get("/review").json()
        poison_items = [r for r in open_reviews if r["kind"] == ReviewKind.POISON.value]
        assert len(poison_items) == 1
        poison_review = poison_items[0]
        assert poison_review["new_claim"]["object"] == "2.7"
        assert poison_review["old_claim"]["object"] == "3.12"

        # Resolve with keep_old -> rejects 2.7, logs human decision, lowers unknown-scraper trust.
        res = client.post(
            f"/review/{poison_review['id']}/resolve",
            json={"resolution": ReviewResolution.KEEP_OLD.value},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["decision"]["action"] == Action.REJECT.value
        assert body["decision"]["resolved_by"] == ResolvedBy.HUMAN.value
        assert body["trust_event"]["source_id"] == "unknown-scraper"
        assert body["trust_event"]["trust_before"] == pytest.approx(0.30, abs=1e-3)
        assert body["trust_event"]["trust_after"] == pytest.approx(0.20, abs=1e-3)

        # Verify source trust dropped in GET /sources and trust_history recorded the event.
        sources = {s["id"]: s for s in client.get("/sources").json()}
        assert sources["unknown-scraper"]["trust"] == pytest.approx(0.20, abs=1e-3)
        assert len(sources["unknown-scraper"]["trust_history"]) == 1

        # Repeat poisoning attempt from unknown-scraper is quarantined again.
        repeat = client.post(
            "/ingest",
            json={
                "text": "Server A uses Python 2.6.",
                "source_id": "unknown-scraper",
                "source_type": "unverified",
                "observed_at": "2026-06-12T10:00:00Z",
            },
        )
        assert repeat.status_code == 200
        repeat_dec = repeat.json()["decisions"][0]
        assert repeat_dec["action"] == Action.QUARANTINE.value
        assert repeat_dec["conflict_type"] == ConflictType.POISON_SUSPECT.value

        open_after = client.get("/review").json()
        assert any(
            r["kind"] == ReviewKind.POISON.value and r["new_claim"]["object"] == "2.6"
            for r in open_after
        )


def test_review_resolve_approve_new_and_coexist(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    app, _ = _make_app(tmp_path, "review_approve_coexist.db")
    with TestClient(app) as client:
        app.state.embeddings = shared_embeddings

        # Create a low-margin CONFLICT between two equal-trust official sources.
        client.post(
            "/ingest",
            json={
                "text": "Node 1 uses Python 3.12.",
                "source_id": "ops-a",
                "source_type": "official",
                "observed_at": "2026-06-01T10:00:00Z",
            },
        )
        client.post(
            "/ingest",
            json={
                "text": "Node 1 uses Python 3.13.",
                "source_id": "ops-b",
                "source_type": "official",
                "observed_at": "2026-06-01T11:00:00Z",
            },
        )
        reviews = client.get("/review").json()
        assert len(reviews) == 1
        assert reviews[0]["kind"] == ReviewKind.CONFLICT.value

        # Resolve with approve_new -> replaces 3.12 with 3.13, ops-b alpha += 1.
        res_app = client.post(
            f"/review/{reviews[0]['id']}/resolve",
            json={"resolution": ReviewResolution.APPROVE_NEW.value},
        )
        assert res_app.status_code == 200
        app_body = res_app.json()
        assert app_body["decision"]["action"] == Action.REPLACE.value
        assert app_body["decision"]["resolved_by"] == ResolvedBy.HUMAN.value
        assert app_body["trust_event"]["alpha_after"] == pytest.approx(
            app_body["trust_event"]["alpha_before"] + 1.0
        )

        # Create a second low-margin CONFLICT and resolve with coexist.
        client.post(
            "/ingest",
            json={
                "text": "Node 2 uses Redis 7.0.",
                "source_id": "ops-a",
                "source_type": "official",
                "observed_at": "2026-06-01T10:00:00Z",
            },
        )
        client.post(
            "/ingest",
            json={
                "text": "Node 2 uses Redis 7.2.",
                "source_id": "ops-b",
                "source_type": "official",
                "observed_at": "2026-06-01T11:00:00Z",
            },
        )
        reviews2 = client.get("/review").json()
        assert len(reviews2) == 1
        res_cox = client.post(
            f"/review/{reviews2[0]['id']}/resolve",
            json={"resolution": ReviewResolution.COEXIST.value},
        )
        assert res_cox.status_code == 200
        assert res_cox.json()["decision"]["action"] == Action.COEXIST.value
        assert res_cox.json()["decision"]["resolved_by"] == ResolvedBy.HUMAN.value

        graph = client.get("/graph").json()
        redis_nodes = [n for n in graph["nodes"] if n["subject"] == "node 2"]
        assert all(n["status"] == Status.SCOPED.value for n in redis_nodes)
        assert any(e["kind"] == LinkKind.SCOPED_TO.value for e in graph["edges"])


def test_replacing_parent_creates_recheck_items_for_exact_dependents(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    app, _ = _make_app(tmp_path, "recheck_exact.db")
    with TestClient(app) as client:
        app.state.embeddings = shared_embeddings

        # 1. Parent claim A
        parent_res = client.post(
            "/ingest",
            json={
                "text": "Cluster 1 uses Python 3.10.",
                "source_id": "ci-bot",
                "source_type": "official",
                "observed_at": "2026-03-01T09:00:00Z",
            },
        )
        parent_id = parent_res.json()["decisions"][0]["new_claim_id"]

        # 2. Dependent B via explicit depends_on field on /ingest
        dep_explicit = client.post(
            "/ingest",
            json={
                "text": "Cluster 1 needs pip package analytics-core.",
                "source_id": "ops-eng",
                "source_type": "human",
                "observed_at": "2026-03-05T09:00:00Z",
                "depends_on": [parent_id],
            },
        )
        dep_b_id = dep_explicit.json()["decisions"][0]["new_claim_id"]

        # 3. Dependent C via natural-language clause ("which depends on Python 3.10")
        dep_text = client.post(
            "/ingest",
            json={
                "text": "Cluster 1 needs pip package legacy-sdk which depends on Python 3.10.",
                "source_id": "ops-eng",
                "source_type": "human",
                "observed_at": "2026-03-06T09:00:00Z",
            },
        )
        dep_c_id = dep_text.json()["decisions"][0]["new_claim_id"]

        # 4. Unrelated claim D
        unrel = client.post(
            "/ingest",
            json={
                "text": "Team Orion owns the search API.",
                "source_id": "catalog",
                "source_type": "official",
                "observed_at": "2026-03-07T09:00:00Z",
            },
        )
        unrel_id = unrel.json()["decisions"][0]["new_claim_id"]

        # Replace parent A -> must create RECHECK items for EXACTLY dep B and dep C.
        rep = client.post(
            "/ingest",
            json={
                "text": "Cluster 1 migrated to Python 3.12.",
                "source_id": "ci-bot",
                "source_type": "official",
                "observed_at": "2026-06-01T14:00:00Z",
            },
        )
        assert rep.json()["decisions"][0]["action"] == Action.REPLACE.value

        rechecks = [
            r for r in client.get("/review").json() if r["kind"] == ReviewKind.RECHECK.value
        ]
        recheck_target_ids = {r["old_claim"]["id"] for r in rechecks}
        assert recheck_target_ids == {dep_b_id, dep_c_id}
        assert unrel_id not in recheck_target_ids
        for item in rechecks:
            assert "3.10" in item["reason"] and "3.12" in item["reason"]

        graph_nodes = {n["id"]: n for n in client.get("/graph").json()["nodes"]}
        assert graph_nodes[dep_b_id]["needs_recheck"] is True
        assert graph_nodes[dep_c_id]["needs_recheck"] is True
        assert graph_nodes[dep_b_id]["recheck_review_id"] is not None
        assert graph_nodes[unrel_id]["needs_recheck"] is False

        # Resolve dep B RECHECK as keep_old -> clears needs_recheck flag.
        dep_b_rev = graph_nodes[dep_b_id]["recheck_review_id"]
        res_rec = client.post(
            f"/review/{dep_b_rev}/resolve",
            json={"resolution": ReviewResolution.KEEP_OLD.value},
        )
        assert res_rec.status_code == 200
        assert res_rec.json()["decision"]["resolved_by"] == ResolvedBy.HUMAN.value
        graph_after = {n["id"]: n for n in client.get("/graph").json()["nodes"]}
        assert graph_after[dep_b_id]["needs_recheck"] is False


def test_recheck_emits_sse_event(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    from starlette.requests import Request as StarletteRequest

    from app.api.stream import stream_decisions

    app, _ = _make_app(tmp_path, "sse_recheck.db")

    async def _run() -> list[str]:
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
            sse_resp = await stream_decisions(req)
            seen_events: list[str] = []

            async def _collect() -> None:
                async for raw in sse_resp.body_iterator:
                    text = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
                    for line in text.splitlines():
                        if line.startswith("event:"):
                            seen_events.append(line.split(":", 1)[1].strip())
                    if "recheck" in seen_events:
                        return

            task = asyncio.create_task(_collect())
            for _ in range(50):
                if app.state.event_bus.subscriber_count > 0:
                    break
                await asyncio.sleep(0.02)

            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://testserver"
            ) as client:
                p = await client.post(
                    "/ingest",
                    json={
                        "text": "Host 9 uses Python 3.10.",
                        "source_id": "ci",
                        "source_type": "official",
                        "observed_at": "2026-03-01T00:00:00Z",
                    },
                )
                pid = p.json()["decisions"][0]["new_claim_id"]
                await client.post(
                    "/ingest",
                    json={
                        "text": "Host 9 needs pip package old-lib.",
                        "source_id": "ops",
                        "source_type": "human",
                        "observed_at": "2026-03-02T00:00:00Z",
                        "depends_on": [pid],
                    },
                )
                await client.post(
                    "/ingest",
                    json={
                        "text": "Host 9 migrated to Python 3.12.",
                        "source_id": "ci",
                        "source_type": "official",
                        "observed_at": "2026-06-01T00:00:00Z",
                    },
                )

            await asyncio.wait_for(task, timeout=5.0)
            return seen_events

    events = asyncio.run(_run())
    assert "decision" in events
    assert "recheck" in events


def test_confidence_curve_endpoint_and_time_travel_slider_bounds(
    tmp_path: Path, shared_embeddings: EmbeddingService
) -> None:
    app, _ = _make_app(tmp_path, "curve_and_slider.db")
    with TestClient(app) as client:
        app.state.embeddings = shared_embeddings
        client.post("/demo/seed")

        full_graph = client.get("/graph").json()
        observed_dates = sorted(n["observed_at"] for n in full_graph["nodes"])
        assert observed_dates[0].startswith("2026-03-01")
        assert observed_dates[-1].startswith("2026-06-10")

        # Time travel at March 15 matches /graph?as_of=2026-03-15
        march_graph = client.get("/graph", params={"as_of": "2026-03-15"}).json()
        march_objs = {n["object"] for n in march_graph["nodes"]}
        assert "3.10" in march_objs
        assert "3.12" not in march_objs
        assert "2.7" not in march_objs

        # Time travel at June 5 shows 3.12 active and 3.10 retired
        june_graph = client.get("/graph", params={"as_of": "2026-06-05"}).json()
        june_objs = {n["object"] for n in june_graph["nodes"]}
        assert "3.12" in june_objs
        assert "3.10" not in june_objs

        # Reconfirm 3.12 and verify /claims/{id}/confidence-curve includes a reconfirmed spike.
        py312 = [n for n in full_graph["nodes"] if n["object"] == "3.12"][0]
        app.state.clock = lambda: "2026-06-20T00:00:00Z"
        fb = client.post(
            "/feedback",
            json={"claim_id": py312["id"], "outcome": FeedbackOutcome.CONFIRMED.value},
        )
        assert fb.status_code == 200

        curve = client.get(f"/claims/{py312['id']}/confidence-curve").json()
        assert curve["claim_id"] == py312["id"]
        assert curve["half_life_days"] == pytest.approx(30.0)
        assert len(curve["points"]) >= 20
        event_kinds = {pt["event_kind"] for pt in curve["points"]}
        assert "initial" in event_kinds
        assert "reconfirmed" in event_kinds
