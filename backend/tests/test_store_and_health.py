"""Tests for SQLite schema, seeded registries, repositories, demo data, and /health."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.demo_world import DEMO_EVENTS
from app.main import create_app
from app.store.db import Database
from app.store.models import Claim, ClaimLink, Decision, ReviewItem
from app.store.repositories import Store


def test_schema_and_seeds(tmp_path: Path) -> None:
    store = Store(Database(tmp_path / "test.db"))
    store.initialize()

    tables = set(store.db.list_tables())
    expected_tables = {
        "sources",
        "source_type_priors",
        "claims",
        "claim_links",
        "decisions",
        "review_queue",
        "predicates",
    }
    assert expected_tables.issubset(tables)

    preds = {p.name: p for p in store.predicates.list_all()}
    assert len(preds) == 9
    assert preds["python_version"].cardinality == "ONE"
    assert preds["python_version"].half_life_days == 30.0
    assert preds["postgres_version"].half_life_days == 180.0
    assert preds["owns_service"].cardinality == "MANY"
    assert preds["uses_package"].cardinality == "MANY"
    assert preds["region"].half_life_days is None
    assert preds["deployed_on"].half_life_days == 90.0

    priors = {p.type: p for p in store.sources.list_priors()}
    assert priors["official"].prior == pytest.approx(0.9)
    assert priors["official"].alpha == pytest.approx(3.6)
    assert priors["official"].beta == pytest.approx(0.4)
    assert priors["human"].prior == pytest.approx(0.7)
    assert priors["agent"].prior == pytest.approx(0.5)
    assert priors["unverified"].prior == pytest.approx(0.3)


def test_repositories_preserve_history_and_log_decisions(tmp_path: Path) -> None:
    store = Store(Database(tmp_path / "repo.db"))
    store.initialize()

    src = store.sources.get_or_create("deploy-bot", "official")
    assert src.trust == pytest.approx(0.9)

    claim = store.claims.create(
        Claim(
            subject="server a",
            predicate="python_version",
            object="3.10",
            scope={"env": "prod"},
            source_id=src.id,
            raw_text="Server A uses Python 3.10.",
        )
    )
    updated = store.claims.update_status(
        claim.id, "HISTORICAL", valid_to="2026-06-01T14:00:00Z"
    )
    assert updated is not None
    assert updated.status == "HISTORICAL"
    assert updated.valid_to == "2026-06-01T14:00:00Z"

    store.links.upsert(ClaimLink(from_id="clm_new", to_id=claim.id, kind="SUPERSEDES"))
    assert len(store.links.list_for_claim(claim.id)) == 1

    dec = store.decisions.create(
        Decision(
            action="REPLACE",
            conflict_type="UPDATE",
            new_claim_id="clm_new",
            old_claim_id=claim.id,
            score_new=0.95,
            score_old=0.70,
            margin=0.25,
            reason="Newer official fact replaced older Python version.",
        )
    )
    assert store.decisions.get(dec.id) is not None

    rev = store.reviews.create(
        ReviewItem(
            decision_id=dec.id,
            kind="CONFLICT",
            suggested_action="REPLACE",
        )
    )
    resolved = store.reviews.resolve(rev.id, "APPROVE_NEW")
    assert resolved is not None
    assert resolved.status == "RESOLVED"
    assert resolved.resolution == "APPROVE_NEW"


def test_demo_world_events_cover_script() -> None:
    assert len(DEMO_EVENTS) >= 6
    timestamps = [event["observed_at"] for event in DEMO_EVENTS]
    assert timestamps == sorted(timestamps)
    texts = " ".join(event["text"].lower() for event in DEMO_EVENTS)
    assert "python 3.10" in texts
    assert "python 3.12" in texts
    assert "postgres 14" in texts
    assert "postgres 16" in texts
    assert "pip package" in texts
    assert "python 2.7" in texts
    assert any(event["source_type"] == "unverified" for event in DEMO_EVENTS)


def test_health_endpoint_and_cors(tmp_path: Path) -> None:
    settings = Settings(
        llm_provider="none",
        db_path=tmp_path / "health.db",
        cache_dir=tmp_path / "cache",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        response = client.get(
            "/health", headers={"Origin": "http://localhost:5173"}
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ok"
        assert payload["db_ready"] is True
        assert payload["predicates_count"] == 9
        assert payload["source_priors_count"] == 4
        assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"
        assert app.state.embeddings.is_loaded is True

        meta_resp = client.get("/meta")
        assert meta_resp.status_code == 200
        meta = meta_resp.json()
        assert len(meta["statuses"]) == 5
        assert len(meta["actions"]) == 7
        assert len(meta["link_kinds"]) == 4
        assert len(meta["predicates"]) == 9
        assert meta["thresholds"]["replace_margin"] == pytest.approx(0.15)
        assert meta["thresholds"]["reject_margin"] == pytest.approx(-0.15)
        assert meta["thresholds"]["candidate_similarity"] == pytest.approx(0.82)
        assert set(meta["edge_styles"].keys()) == set(meta["link_kinds"])

        events_resp = client.get("/demo/events")
        assert events_resp.status_code == 200
        events = events_resp.json()
        assert len(events) == len(DEMO_EVENTS)
        assert events[0]["index"] == 1
        assert events[0]["text"] == DEMO_EVENTS[0]["text"]
