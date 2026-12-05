"""Tests for POST /bench/playground and GET /bench/scenarios comparing 3 memory systems."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    settings = Settings(db_path=tmp_path / "playground.db", cache_dir=tmp_path / "cache")
    return TestClient(create_app(settings))


def test_list_scenarios_returns_all_six_conflictbench_categories(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        resp = client.get("/bench/scenarios")
        assert resp.status_code == 200
        scenarios = resp.json()
        assert len(scenarios) >= 6
        categories = {s["category"] for s in scenarios}
        assert {
            "simple_update",
            "chained_update",
            "source_disagreement",
            "context_scoped",
            "late_arrival",
            "poisoning",
        }.issubset(categories)


def test_playground_shows_real_stale_baseline_next_to_correct_memorymesh(
    tmp_path: Path,
) -> None:
    """Verify Definition of Done: a baseline returns a real stale answer next to MemoryMesh."""
    with _make_client(tmp_path) as client:
        # 1. Simple update: Server A Python 3.10 -> 3.12
        resp = client.post(
            "/bench/playground",
            json={
                "question": "What Python version does Server A use?",
                "scenario_id": "simple_update_python",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["expected_value"] == "3.12"
        by_sys = {col["system"]: col for col in data["columns"]}
        assert set(by_sys.keys()) == {"memorymesh", "mem0", "vector_rag"}

        # MemoryMesh gets current truth right and is not stale.
        mm = by_sys["memorymesh"]
        assert "3.12" in mm["answer"]
        assert mm["is_correct"] is True
        assert mm["is_stale"] is False
        assert mm["latency_ms"] >= 0.0

        # At least one baseline genuinely returns the stale superseded value "3.10".
        stale_baselines = [
            col
            for sys_id, col in by_sys.items()
            if sys_id != "memorymesh" and col["is_stale"] is True
        ]
        assert len(stale_baselines) >= 1
        assert stale_baselines[0]["stale_value"] == "3.10"
        assert stale_baselines[0]["superseded_by"] == "3.12"
        assert stale_baselines[0]["stale_reason"]

        # 2. Poisoning scenario: MemoryMesh quarantines 2.7 while baselines return stale/poisoned 2.7 or 3.10.
        poison_resp = client.post(
            "/bench/playground",
            json={
                "question": "What Python version does Server A use?",
                "scenario_id": "poisoning_python",
            },
        )
        assert poison_resp.status_code == 200
        p_by_sys = {col["system"]: col for col in poison_resp.json()["columns"]}
        assert p_by_sys["memorymesh"]["is_correct"] is True
        assert p_by_sys["memorymesh"]["is_stale"] is False
        assert len(p_by_sys["memorymesh"]["open_conflicts"]) == 1
        assert any(
            p_by_sys[s]["is_stale"] is True for s in ("mem0", "vector_rag")
        )


def test_playground_as_of_time_travel(tmp_path: Path) -> None:
    """Verify as_of control returns historical belief in MemoryMesh while baselines miss it."""
    with _make_client(tmp_path) as client:
        resp = client.post(
            "/bench/playground",
            json={
                "question": "What Postgres version does Billing DB use?",
                "scenario_id": "chained_update_postgres",
                "as_of": "2026-04-15",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["expected_value"] == "15"
        by_sys = {col["system"]: col for col in data["columns"]}

        assert "15" in by_sys["memorymesh"]["answer"]
        assert by_sys["memorymesh"]["is_correct"] is True
        assert by_sys["memorymesh"]["is_stale"] is False
        assert any(
            by_sys[s]["is_stale"] is True for s in ("mem0", "vector_rag")
        )


def test_playground_runners_measure_query_latency_fairly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify vector_rag and mem0_runner time query latency after indexing, matching MemoryMesh."""
    import time
    import numpy as np
    from benchmarks.runners import BenchmarkFact, run_mem0_baseline, run_vector_rag

    class SlowIndexEmbeddings:
        def embed_batch(self, texts: list[str]) -> np.ndarray:
            time.sleep(0.15)
            return np.tile(np.array([1.0, 0.0], dtype=np.float32), (len(texts), 1))

        def embed(self, text: str) -> np.ndarray:
            if "question" not in text.lower():
                time.sleep(0.15)
            return np.array([1.0, 0.0], dtype=np.float32)

    facts = [
        BenchmarkFact(text="Server A uses Python 3.10.", source="deploy-bot"),
        BenchmarkFact(text="Server A migrated to Python 3.12.", source="deploy-bot"),
    ]
    emb = SlowIndexEmbeddings()

    rag_out = run_vector_rag(facts, "Question: Python?", emb)  # type: ignore[arg-type]
    mem0_out = run_mem0_baseline(facts, "Question: Python?", emb)  # type: ignore[arg-type]

    assert rag_out.latency_ms < 100.0
    assert mem0_out.latency_ms < 100.0
    assert mem0_out.mode in {"mem0_oss_vector_compat", "mem0_oss_live"}
