"""Live-server integration tests for the MemoryMesh Python SDK (PRD section 6 F11)."""

from __future__ import annotations

import socket
import sys
import threading
import time
from pathlib import Path
from typing import Iterator

import httpx
import pytest
import uvicorn

# Allow running tests directly from repo root or sdk/memorymesh without installing backend globally.
_REPO_ROOT = Path(__file__).resolve().parents[3]
_BACKEND_DIR = _REPO_ROOT / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from memorymesh import Mesh, QueryAnswer  # noqa: E402


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_health(base_url: str, timeout_s: float = 20.0) -> None:
    deadline = time.monotonic() + timeout_s
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            resp = httpx.get(f"{base_url}/health", timeout=1.0, trust_env=False)
            if resp.status_code == 200:
                return
        except Exception as exc:  # noqa: BLE001
            last_err = exc
        time.sleep(0.1)
    raise RuntimeError(f"Live test server did not become ready at {base_url}: {last_err}")


@pytest.fixture()
def live_server_url(tmp_path: Path) -> Iterator[str]:
    """Start a real Uvicorn MemoryMesh server backed by an isolated SQLite DB."""
    port = _free_port()
    settings = Settings(db_path=tmp_path / "sdk_live.db", cache_dir=tmp_path / "cache")
    app = create_app(settings)
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="error",
        lifespan="on",
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    try:
        _wait_for_health(base_url)
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)


def test_prd_five_line_example_and_time_travel(live_server_url: str) -> None:
    """Verify the exact 5-line PRD example plus point-in-time as_of retrieval."""
    with Mesh(live_server_url) as seed:
        seed.add(
            "Server A uses Python 3.10.",
            source="deploy-bot",
            source_type="official",
            observed_at="2026-03-01T09:00:00Z",
        )

    # Exact 5-line usage from PRD section 6 (F11) against the live server:
    m = Mesh(live_server_url)
    try:
        ingest_res = m.add("Server A migrated to Python 3.12", source="deploy-bot")
        now_ans = m.ask("What Python does Server A use?")
        march_ans = m.ask("What did Server A use in March?", as_of="2026-03-01")
    finally:
        m.close()

    assert ingest_res.primary_action == "REPLACE"
    assert isinstance(now_ans, QueryAnswer)
    assert "3.12" in now_ans.answer
    assert len(now_ans.supporting_claims) >= 1
    assert now_ans.supporting_claims[0].object == "3.12"
    assert 0.0 < now_ans.confidence <= 1.0

    assert isinstance(march_ans, QueryAnswer)
    assert march_ans.as_of == "2026-03-01"
    assert "3.10" in march_ans.answer
    assert any(c.object == "3.10" for c in march_ans.supporting_claims)


def test_history_and_scoped_coexistence(live_server_url: str) -> None:
    """Verify Mesh.history() supersession timeline and scope-filtered Mesh.ask()."""
    with Mesh(live_server_url) as m:
        m.add(
            "Server A uses Python 3.10.",
            source="deploy-bot",
            source_type="official",
            observed_at="2026-03-01T09:00:00Z",
        )
        m.add(
            "Server A migrated to Python 3.12.",
            source="deploy-bot",
            source_type="official",
            observed_at="2026-06-01T14:00:00Z",
        )
        m.add(
            "Staging uses Postgres 14.",
            source="infra-ci",
            source_type="official",
            observed_at="2026-04-15T12:00:00Z",
        )
        coexist_res = m.add(
            "Prod uses Postgres 16.",
            source="infra-ci",
            source_type="official",
            observed_at="2026-04-15T12:05:00Z",
        )

        assert coexist_res.primary_action == "COEXIST"

        hist = m.history("Server A", "python_version")
        assert hist.count == 2
        assert [c.object for c in hist.claims] == ["3.10", "3.12"]
        assert hist.claims[0].status == "HISTORICAL"
        assert hist.claims[0].valid_to is not None
        assert hist.claims[1].status == "CURRENT"
        assert hist.claims[1].supersedes_id == hist.claims[0].id

        staging_ans = m.ask("What Postgres version is used?", scope={"env": "staging"})
        prod_ans = m.ask("What Postgres version is used?", scope={"env": "prod"})
        assert "14" in staging_ans.answer
        assert "16" in prod_ans.answer


def test_conflicts_and_resolve_poisoning(live_server_url: str) -> None:
    """Verify Mesh.conflicts() surfaces quarantined poisoning and Mesh.resolve() updates trust."""
    with Mesh(live_server_url) as m:
        m.add(
            "Server A uses Python 3.12.",
            source="deploy-bot",
            source_type="official",
            observed_at="2026-06-01T14:00:00Z",
        )
        poison_res = m.add(
            "Server A uses Python 2.7.",
            source="unknown-scraper",
            source_type="unverified",
            observed_at="2026-06-10T16:30:00Z",
        )
        assert poison_res.primary_action == "QUARANTINE"

        open_conflicts = m.conflicts()
        assert len(open_conflicts) == 1
        item = open_conflicts[0]
        assert item.kind == "POISON"
        assert item.new_claim is not None
        assert item.new_claim.object == "2.7"
        assert item.old_claim is not None
        assert item.old_claim.object == "3.12"

        resolved = m.resolve(item.id, "keep_old")
        assert resolved.status == "RESOLVED"
        assert resolved.decision.action == "REJECT"
        assert any(
            tu.source_id == "unknown-scraper" and tu.trust_after < tu.trust_before
            for tu in resolved.trust_updates
        )

        # Open conflict queue should now be empty and current answer remains 3.12.
        assert m.conflicts() == []
        ans = m.ask("What Python does Server A use?")
        assert "3.12" in ans.answer
