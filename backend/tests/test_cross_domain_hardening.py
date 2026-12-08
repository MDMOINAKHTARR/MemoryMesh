"""Cross-domain hardening test with demo_world.json and benchmark data temporarily moved out."""

from __future__ import annotations

import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app


def test_cross_domain_hospital_rooms_without_demo_or_benchmark_data(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    demo_world = repo_root / "backend" / "data" / "demo_world.json"
    bench_data = repo_root / "benchmarks" / "data"

    moved: list[tuple[Path, Path]] = []
    try:
        for src in (demo_world, bench_data):
            if src.exists():
                dst = tmp_path / src.name
                shutil.move(str(src), str(dst))
                moved.append((dst, src))

        with TestClient(app) as client:
            reset_resp = client.post("/demo/reset")
            assert reset_resp.status_code == 200

            # (a) Initial fact
            r1 = client.post(
                "/ingest",
                json={
                    "text": "Satellite Orion uses thruster Model-X.",
                    "source_id": "engineer-note",
                    "source_type": "human",
                    "observed_at": "2025-01-10T09:00:00Z",
                    "scope": {"orbit": "leo"},
                },
            )
            assert r1.status_code == 200
            d1 = r1.json()["decisions"][0]
            assert d1["action"] == "INSERT", d1

            # (b) Later update of the same fact -> REPLACE, old claim HISTORICAL
            r2 = client.post(
                "/ingest",
                json={
                    "text": "Satellite Orion migrated to thruster Model-Y.",
                    "source_id": "telemetry-ops",
                    "source_type": "official",
                    "observed_at": "2025-02-10T09:00:00Z",
                    "scope": {"orbit": "leo"},
                },
            )
            assert r2.status_code == 200
            d2 = r2.json()["decisions"][0]
            assert d2["action"] == "REPLACE", d2

            graph_after_update = client.get("/graph").json()
            old_nodes = [
                n for n in graph_after_update["nodes"] if "Model-X" in str(n.get("object", ""))
            ]
            assert old_nodes and old_nodes[0]["status"] == "HISTORICAL", old_nodes

            # (c) Same predicate in a different scope -> COEXIST
            r3 = client.post(
                "/ingest",
                json={
                    "text": "In GEO, Satellite Orion uses thruster Model-Z.",
                    "source_id": "telemetry-ops",
                    "source_type": "official",
                    "observed_at": "2025-02-11T09:00:00Z",
                    "scope": {"orbit": "geo"},
                },
            )
            assert r3.status_code == 200
            d3 = r3.json()["decisions"][0]
            assert d3["action"] == "COEXIST", d3

            # (d) Conflicting claim from unverified low-trust source -> QUARANTINE
            r4 = client.post(
                "/ingest",
                json={
                    "text": "Satellite Orion uses thruster Model-A.",
                    "source_id": "unverified-forum",
                    "source_type": "unverified",
                    "observed_at": "2025-02-12T09:00:00Z",
                    "scope": {"orbit": "leo"},
                },
            )
            assert r4.status_code == 200
            d4 = r4.json()["decisions"][0]
            assert d4["action"] == "QUARANTINE", d4

            # (e) as_of query before the update returns the old value (Model-X)
            q_before = client.get(
                "/query",
                params={
                    "q": "What thruster does Satellite Orion use?",
                    "as_of": "2025-01-20T00:00:00Z",
                },
            )
            assert q_before.status_code == 200
            q_json = q_before.json()
            assert "Model-X" in q_json["answer"], q_json
    finally:
        for dst, src in reversed(moved):
            if dst.exists() and not src.exists():
                shutil.move(str(dst), str(src))
