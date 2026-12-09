"""The hosted public demo never mutates another visitor's ledger."""

import json

import httpx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_hosted_sandbox_isolated_across_backend_instances(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORYMESH_HOSTED_DEMO", "1")
    monkeypatch.setenv("UPSTASH_REDIS_REST_URL", "https://redis.example")
    monkeypatch.setenv("UPSTASH_REDIS_REST_TOKEN", "test")
    snapshots = {}
    reject_save = False

    def redis(request):
        assert request.headers["authorization"] == "Bearer test"
        command, *args = json.loads(request.content)
        if command == "GET":
            return httpx.Response(200, json={"result": snapshots.get(args[0])})
        assert command == "EVAL"
        _, key_count, key, revision, value, ttl = args
        assert key_count == 1
        assert ttl == 7 * 24 * 60 * 60
        if reject_save or snapshots.get(key, "")[:32] != revision:
            return httpx.Response(200, json={"result": 0})
        snapshots[key] = value
        return httpx.Response(200, json={"result": 1})

    async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient",
        lambda **options: async_client(transport=httpx.MockTransport(redis), **options),
    )
    first = {"X-MemoryMesh-Sandbox": "a" * 64}
    second = {"X-MemoryMesh-Sandbox": "b" * 64}
    claim = {
        "claim": {"subject": "visitor service", "predicate": "python_version", "object": "3.11"},
        "source_id": "visitor",
        "source_type": "human",
    }

    def backend(name):
        return create_app(Settings(
            llm_provider="none", db_path=tmp_path / f"{name}.db", cache_dir=tmp_path / "cache",
        ))

    with TestClient(backend("first")) as client:
        assert client.get("/meta", headers=first).json()["sandbox_available"]
        assert not client.get("/meta").json()["sandbox_available"]
        initial_graph = client.get("/graph", headers=first).json()
        assert initial_graph["nodes"] == []
        assert initial_graph["edges"] == []
        assert client.get("/decisions", headers=first).json() == []
        assert client.post("/ingest", json=claim).status_code == 503
        assert client.post("/ingest", json=claim, headers=first).status_code == 200
        assert client.get("/graph", headers=second).json()["nodes"] == []
        reject_save = True
        assert client.post("/demo/reset", headers=first).status_code == 409
        reject_save = False

    with TestClient(backend("second")) as client:
        assert "visitor service" in client.get("/graph", headers=first).text
        assert client.post("/demo/seed", headers=second).json()["events_processed"] > 0
        assert client.post("/demo/reset", headers=first).json()["claims_count"] == 0
        assert client.get("/graph", headers=first).json()["nodes"] == []
        assert client.get("/graph", headers=second).json()["nodes"]
        assert client.get("/graph").json()["nodes"] == []
