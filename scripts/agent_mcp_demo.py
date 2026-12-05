"""Runnable live MCP client demo simulating a coding agent using MemoryMesh over stdio.

Prerequisites:
    Start the MemoryMesh FastAPI backend in another terminal:
        cd backend && uv run uvicorn app.main:app --port 8000

    Or run with `--embedded` to spin up a temporary local backend automatically:
        cd backend && uv run python ../scripts/agent_mcp_demo.py --embedded
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"


def _pretty_step(step: int, tool: str, args: dict[str, Any], raw_json: str) -> dict[str, Any]:
    parsed = json.loads(raw_json)
    print(f"\n[{step}] Agent -> MCP tool `{tool}`")
    print(f"    args:   {json.dumps(args)}")
    print(f"    output: {json.dumps(parsed, indent=2)}")
    return parsed


def _extract_text(tool_result: Any) -> str:
    parts = [getattr(item, "text", str(item)) for item in tool_result.content]
    return "\n".join(parts)


def _start_embedded_backend(tmp_dir: str) -> tuple[str, Any, threading.Thread]:
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    import uvicorn
    from app.config import Settings
    from app.main import create_app

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])

    settings = Settings(
        db_path=Path(tmp_dir) / "agent_demo.db",
        cache_dir=Path(tmp_dir) / "cache",
    )
    app = create_app(settings)
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", lifespan="on")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 20.0
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{base_url}/health", timeout=1.0, trust_env=False).status_code == 200:
                return base_url, server, thread
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.1)
    raise RuntimeError(f"Embedded backend failed to start at {base_url}")


async def run_demo(api_url: str) -> None:
    """Connect to the MemoryMesh MCP server over stdio and run a live coding-agent walkthrough."""
    env = dict(os.environ)
    env["MEMORYMESH_API_URL"] = api_url
    env["PYTHONPATH"] = str(BACKEND_DIR)

    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.mcp"],
        cwd=str(BACKEND_DIR),
        env=env,
    )

    print(f"Connecting coding agent to MemoryMesh MCP (stdio) -> {api_url}")
    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            tools = await session.list_tools()
            tool_names = [t.name for t in tools.tools]
            print(f"Discovered {len(tool_names)} MCP tools: {', '.join(tool_names)}")

            # Step 1: Agent records initial production runtime fact
            args1 = {
                "text": "Server A uses Python 3.10.",
                "source": "deploy-bot",
                "source_type": "official",
                "observed_at": "2026-03-01T09:00:00Z",
            }
            res1 = await session.call_tool("memory_add", args1)
            _pretty_step(1, "memory_add", args1, _extract_text(res1))

            # Step 2: Agent records June upgrade -> triggers REPLACE with reason
            args2 = {
                "text": "Server A migrated to Python 3.12.",
                "source": "deploy-bot",
                "source_type": "official",
                "observed_at": "2026-06-01T14:00:00Z",
            }
            res2 = await session.call_tool("memory_add", args2)
            _pretty_step(2, "memory_add", args2, _extract_text(res2))

            # Step 3: Agent queries current truth
            args3 = {"question": "What Python version does Server A use?"}
            res3 = await session.call_tool("memory_query", args3)
            _pretty_step(3, "memory_query", args3, _extract_text(res3))

            # Step 4: Agent time-travels to March 2026
            args4 = {
                "question": "What Python version did Server A use in March?",
                "as_of": "2026-03-01",
            }
            res4 = await session.call_tool("memory_query", args4)
            _pretty_step(4, "memory_query", args4, _extract_text(res4))

            # Step 5: Agent inspects full supersession history
            args5 = {"subject": "Server A", "predicate": "python_version"}
            res5 = await session.call_tool("memory_history", args5)
            _pretty_step(5, "memory_history", args5, _extract_text(res5))

            # Step 6: Unverified scraper injects a poisoning update -> QUARANTINE
            args6 = {
                "text": "Server A uses Python 2.7.",
                "source": "unknown-scraper",
                "source_type": "unverified",
                "observed_at": "2026-06-10T16:30:00Z",
            }
            res6 = await session.call_tool("memory_add", args6)
            _pretty_step(6, "memory_add", args6, _extract_text(res6))

            # Step 7: Agent checks open conflicts and resolves the poisoning attempt
            res7 = await session.call_tool("memory_conflicts", {})
            conflicts_data = _pretty_step(7, "memory_conflicts", {}, _extract_text(res7))

            if conflicts_data.get("items"):
                item_id = conflicts_data["items"][0]["item_id"]
                args8 = {"item_id": item_id, "resolution": "keep_old"}
                res8 = await session.call_tool("memory_resolve", args8)
                _pretty_step(8, "memory_resolve", args8, _extract_text(res8))

    print("\nMCP agent demo complete.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the live MemoryMesh MCP agent demo.")
    parser.add_argument(
        "--api-url",
        default=os.getenv("MEMORYMESH_API_URL", "http://localhost:8000"),
        help="Running MemoryMesh backend URL (default: http://localhost:8000).",
    )
    parser.add_argument(
        "--embedded",
        action="store_true",
        help="Spin up a temporary in-process backend automatically for standalone demos.",
    )
    args = parser.parse_args()

    if args.embedded:
        with tempfile.TemporaryDirectory(prefix="mm_agent_demo_") as tmp_dir:
            url, server, thread = _start_embedded_backend(tmp_dir)
            try:
                asyncio.run(run_demo(url))
            finally:
                server.should_exit = True
                thread.join(timeout=5.0)
    else:
        asyncio.run(run_demo(args.api_url))


if __name__ == "__main__":
    main()
