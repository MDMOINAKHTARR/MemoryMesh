"""End-to-end MCP stdio client tests calling all 5 tools against a live running backend."""

from __future__ import annotations

import asyncio
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any, Iterator

import httpx
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from app.config import BACKEND_DIR, Settings
from app.main import create_app


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_health(base_url: str, timeout_s: float = 20.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            resp = httpx.get(f"{base_url}/health", timeout=1.0, trust_env=False)
            if resp.status_code == 200:
                return
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.1)
    raise RuntimeError(f"Live backend did not start at {base_url}")


def _tool_json(result: Any) -> dict[str, Any]:
    raw_text = "\n".join(getattr(item, "text", str(item)) for item in result.content)
    return json.loads(raw_text)


@pytest.fixture()
def live_backend_url(tmp_path: Path) -> Iterator[str]:
    port = _free_port()
    settings = Settings(db_path=tmp_path / "mcp_live.db", cache_dir=tmp_path / "cache")
    app = create_app(settings)
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", lifespan="on")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{port}"
    try:
        _wait_for_health(base_url)
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)


def test_mcp_client_calls_all_five_tools_over_stdio(live_backend_url: str) -> None:
    """Spawn the FastMCP server over stdio and exercise all 5 tools against a live backend."""

    async def _run() -> None:
        env = dict(os.environ)
        env["MEMORYMESH_API_URL"] = live_backend_url
        env["PYTHONPATH"] = str(BACKEND_DIR)

        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "app.mcp"],
            cwd=str(BACKEND_DIR),
            env=env,
        )

        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()

                # Verify all 5 tools are advertised by the MCP server.
                tools_resp = await session.list_tools()
                names = {t.name for t in tools_resp.tools}
                assert names == {
                    "memory_add",
                    "memory_query",
                    "memory_history",
                    "memory_conflicts",
                    "memory_resolve",
                }

                # 1. memory_add: INSERT initial claim, then REPLACE with newer version.
                add1 = _tool_json(
                    await session.call_tool(
                        "memory_add",
                        {
                            "text": "Server A uses Python 3.10.",
                            "source": "deploy-bot",
                            "source_type": "official",
                            "observed_at": "2026-03-01T09:00:00Z",
                        },
                    )
                )
                assert add1["decisions"][0]["action"] == "INSERT"
                assert add1["decisions"][0]["reason"]

                add2 = _tool_json(
                    await session.call_tool(
                        "memory_add",
                        {
                            "text": "Server A migrated to Python 3.12.",
                            "source": "deploy-bot",
                            "source_type": "official",
                            "observed_at": "2026-06-01T14:00:00Z",
                        },
                    )
                )
                assert add2["decisions"][0]["action"] == "REPLACE"
                assert "3.12" in add2["decisions"][0]["reason"]

                # 2. memory_query: current truth vs as_of time travel.
                q_now = _tool_json(
                    await session.call_tool(
                        "memory_query",
                        {"question": "What Python version does Server A use?"},
                    )
                )
                assert "3.12" in q_now["answer"]
                assert q_now["confidence"] > 0

                q_past = _tool_json(
                    await session.call_tool(
                        "memory_query",
                        {
                            "question": "What Python version did Server A use in March?",
                            "as_of": "2026-03-01",
                        },
                    )
                )
                assert "3.10" in q_past["answer"]

                # 3. memory_history: chronological supersession chain.
                hist = _tool_json(
                    await session.call_tool(
                        "memory_history",
                        {"subject": "Server A", "predicate": "python_version"},
                    )
                )
                assert hist["count"] == 2
                assert [c["object"] for c in hist["timeline"]] == ["3.10", "3.12"]
                assert hist["timeline"][0]["status"] == "HISTORICAL"
                assert hist["timeline"][1]["status"] == "CURRENT"

                # 4. Poisoning attempt -> QUARANTINE -> memory_conflicts lists it.
                add_poison = _tool_json(
                    await session.call_tool(
                        "memory_add",
                        {
                            "text": "Server A uses Python 2.7.",
                            "source": "unknown-scraper",
                            "source_type": "unverified",
                            "observed_at": "2026-06-10T16:30:00Z",
                        },
                    )
                )
                assert add_poison["decisions"][0]["action"] == "QUARANTINE"

                conflicts = _tool_json(await session.call_tool("memory_conflicts", {}))
                assert conflicts["open_count"] == 1
                item_id = conflicts["items"][0]["item_id"]
                assert conflicts["items"][0]["kind"] == "POISON"
                assert conflicts["items"][0]["new_claim"]["object"] == "2.7"

                # 5. memory_resolve: resolve conflict and verify trust drop.
                resolved = _tool_json(
                    await session.call_tool(
                        "memory_resolve",
                        {"item_id": item_id, "resolution": "keep_old"},
                    )
                )
                assert resolved["status"] == "RESOLVED"
                assert resolved["decision_action"] == "REJECT"
                assert any(
                    tu["source_id"] == "unknown-scraper"
                    and tu["trust_after"] < tu["trust_before"]
                    for tu in resolved["trust_updates"]
                )

                # Confirm open queue is now empty.
                after = _tool_json(await session.call_tool("memory_conflicts", {}))
                assert after["open_count"] == 0

    asyncio.run(_run())
