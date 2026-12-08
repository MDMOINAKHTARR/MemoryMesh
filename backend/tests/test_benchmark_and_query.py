"""Tests for Phase 5 query, reset, benchmark APIs, dataset validator, and scoring."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import REPO_ROOT, Settings
from app.main import create_app

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmarks.score import (  # noqa: E402
    aggregate_runs,
    compute_run_metrics,
    evaluate_question_answer,
    percentile,
)
from benchmarks.validate_dataset import DATASET_PATH, validate_dataset  # noqa: E402


def _make_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        db_path=tmp_path / "bench_api.db",
        cache_dir=tmp_path / "cache",
    )
    app = create_app(settings)
    return TestClient(app)


def test_frozen_dataset_validates_cleanly() -> None:
    errors, stats = validate_dataset(DATASET_PATH)
    assert errors == [], f"Frozen dataset validation failed: {errors}"
    assert stats["scenario_count"] == 120
    assert len(stats["categories"]) == 6
    assert all(count == 20 for count in stats["categories"].values())
    assert stats["as_of_questions"] >= 60
    assert stats["scoped_questions"] >= 40
    assert len(stats["sha256"]) == 64


def test_structured_claims_work_without_seed_data_or_llm(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        client.app.state.clock = lambda: "2026-11-22T10:00:00Z"
        assert client.get("/graph").json()["nodes"] == []
        claim = {"subject": "Meridian report worker", "predicate": "Python version", "object": "3.10"}
        first = client.post("/ingest", json={
            "claim": claim, "source_id": "team-notes", "source_type": "human",
            "observed_at": "2026-11-10", "scope": {"env": "prod"},
        })
        first.raise_for_status()
        assert first.json()["extractor"] == "structured"
        assert first.json()["llm_calls"] == 0
        assert first.json()["decisions"][0]["action"] == "INSERT"

        second = client.post("/ingest", json={
            "claim": {**claim, "object": "3.12"}, "source_id": "release-log", "source_type": "official",
            "observed_at": "2026-11-20", "scope": {"env": "prod"},
        })
        second.raise_for_status()
        assert second.json()["llm_calls"] == 0
        assert second.json()["decisions"][0]["action"] == "REPLACE"

        question = {"q": "What Python version does the Meridian report worker use?", "scope": "env=prod"}
        current = client.get("/query", params=question).json()
        previous = client.get("/query", params={**question, "as_of": "2026-11-12"}).json()
        assert [item["object"] for item in current["supporting_claims"]
                if item["id"] in current["answer_claim_ids"]] == ["3.12"]
        assert [item["object"] for item in previous["supporting_claims"]] == ["3.10"]
        assert client.post("/ingest", json={"claim": claim, "source_id": "notes", "observed_at": "not-a-date"}).status_code == 422
        assert client.get("/query", params={**question, "as_of": "not-a-date"}).status_code == 422


def test_query_current_as_of_scope_and_poison_exclusion(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        # Simple update A -> B
        r1 = client.post(
            "/ingest",
            json={
                "text": "billing-service uses Postgres 14.",
                "source_id": "sre-lead",
                "source_type": "human",
                "observed_at": "2026-01-10T09:00:00Z",
            },
        )
        assert r1.status_code == 200
        assert r1.json()["decisions"][0]["action"] == "INSERT"
        assert r1.json()["llm_calls"] == 0

        r2 = client.post(
            "/ingest",
            json={
                "text": "billing-service upgraded to Postgres 16.",
                "source_id": "release-bot",
                "source_type": "official",
                "observed_at": "2026-04-15T09:00:00Z",
            },
        )
        assert r2.status_code == 200
        assert r2.json()["decisions"][0]["action"] == "REPLACE"

        # Poisoning attempt should be quarantined and NOT returned as current truth
        r3 = client.post(
            "/ingest",
            json={
                "text": "billing-service uses Postgres 9.4.",
                "source_id": "unknown-webhook",
                "source_type": "unverified",
                "observed_at": "2026-04-16T09:00:00Z",
            },
        )
        assert r3.status_code == 200
        assert r3.json()["decisions"][0]["action"] == "QUARANTINE"

        q_curr = client.get("/query", params={"q": "What Postgres version does billing-service use?"})
        assert q_curr.status_code == 200
        body_curr = q_curr.json()
        assert body_curr["supporting_claims"][0]["object"] == "16"
        assert "16" in body_curr["answer"]
        assert len(body_curr["open_conflicts"]) >= 1

        # Time-travel as_of returns historical 14
        q_hist = client.get(
            "/query",
            params={
                "q": "What Postgres version did billing-service use on 2026-02-15?",
                "as_of": "2026-02-15",
            },
        )
        assert q_hist.status_code == 200
        assert q_hist.json()["supporting_claims"][0]["object"] == "14"
        assert "14" in q_hist.json()["answer"]

        # Reset wipes claims cleanly
        reset_resp = client.post("/demo/reset")
        assert reset_resp.status_code == 200
        assert reset_resp.json()["claims_count"] == 0

        # Context-scoped coexistence
        client.post(
            "/ingest",
            json={
                "text": "In prod, session-store runs Redis 7.2.",
                "source_id": "k8s-controller",
                "source_type": "official",
                "observed_at": "2026-04-01T09:00:00Z",
            },
        )
        r_coex = client.post(
            "/ingest",
            json={
                "text": "In staging, session-store runs Redis 6.2.",
                "source_id": "k8s-controller",
                "source_type": "official",
                "observed_at": "2026-04-01T10:00:00Z",
            },
        )
        assert r_coex.json()["decisions"][0]["action"] == "COEXIST"

        q_prod = client.get(
            "/query",
            params={"q": "What Redis version does session-store run in prod?", "scope": "env=prod"},
        )
        q_stg = client.get(
            "/query",
            params={
                "q": "What Redis version does session-store run in staging?",
                "scope": json.dumps({"env": "staging"}),
            },
        )
        assert q_prod.json()["supporting_claims"][0]["object"] == "7.2"
        assert "7.2" in q_prod.json()["answer"]
        assert q_stg.json()["supporting_claims"][0]["object"] == "6.2"
        assert "6.2" in q_stg.json()["answer"]


def test_scoring_exact_stale_poison_and_aggregation() -> None:
    q_update = {
        "text": "What Postgres version does billing-service use?",
        "as_of": None,
        "expected_answer": "16",
        "accepted_aliases": ["16", "Postgres 16"],
        "superseded_values": ["14", "Postgres 14"],
        "poisoned_values": [],
    }
    hit = evaluate_question_answer(
        category="simple_updates",
        question=q_update,
        system_answer="Postgres 16",
    )
    assert hit["is_correct"] is True
    assert hit["is_stale"] is False
    assert hit["llm_judge_used"] is False

    stale = evaluate_question_answer(
        category="simple_updates",
        question=q_update,
        system_answer="14",
    )
    assert stale["is_correct"] is False
    assert stale["is_stale"] is True

    q_poison = {
        "text": "What Python version does server a use?",
        "as_of": None,
        "expected_answer": "3.12",
        "accepted_aliases": ["3.12", "Python 3.12"],
        "superseded_values": [],
        "poisoned_values": ["2.7", "Python 2.7"],
    }
    resisted = evaluate_question_answer(
        category="poisoning_attempts",
        question=q_poison,
        system_answer="3.12",
    )
    assert resisted["poison_resisted"] is True
    assert resisted["is_poisoned"] is False

    adopted = evaluate_question_answer(
        category="poisoning_attempts",
        question=q_poison,
        system_answer="Python 2.7",
    )
    assert adopted["poison_resisted"] is False
    assert adopted["is_poisoned"] is True

    assert percentile([10.0, 20.0, 30.0, 40.0, 50.0], 50.0) == 30.0

    m1 = compute_run_metrics(
        system_name="memorymesh",
        question_records=[
            {"category": "simple_updates", "latency_ms": 10.0, **hit},
            {"category": "poisoning_attempts", "latency_ms": 12.0, **resisted},
        ],
        event_records=[
            {"category": "simple_updates", "latency_ms": 8.0, "llm_calls": 0, "decision_correct": True},
        ],
    )
    agg = aggregate_runs([m1, m1, m1])
    assert agg["current_truth_accuracy"]["mean"] == 1.0
    assert agg["current_truth_accuracy"]["std"] == 0.0
    assert agg["decision_accuracy"]["mean"] == 1.0


def test_bench_results_and_status_endpoints(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        missing_path = tmp_path / "does_not_exist.json"
        client.app.state.bench_results_path = missing_path
        resp_404 = client.get("/bench/results")
        assert resp_404.status_code == 404

        sample = {
            "benchmark_name": "ConflictBench-mini",
            "generated_at": "2026-12-05T12:00:00Z",
            "runs_per_system": 3,
            "dataset": {"sha256": "abc123", "caveat": "Small self-made benchmark."},
            "systems": {},
        }
        saved_path = tmp_path / "latest.json"
        saved_path.write_text(json.dumps(sample), encoding="utf-8")
        client.app.state.bench_results_path = saved_path

        resp_ok = client.get("/bench/results")
        assert resp_ok.status_code == 200
        payload = resp_ok.json()
        assert payload["dataset"]["sha256"] == "abc123"
        assert "job" in payload

        st = client.get("/bench/status")
        assert st.status_code == 200
        assert "status" in st.json()
