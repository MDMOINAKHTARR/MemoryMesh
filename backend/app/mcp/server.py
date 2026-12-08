"""Official MCP Python SDK (FastMCP) server exposing MemoryMesh's 5 agent memory tools."""

from __future__ import annotations

import json
from typing import Any

import httpx

try:
    from mcp.server.fastmcp import FastMCP
except ModuleNotFoundError:  # mcp >= 2.0 renamed FastMCP -> MCPServer
    from mcp.server.mcpserver import MCPServer as FastMCP  # type: ignore[no-redef]

from app.mcp.client import MemoryMeshMCPClient, resolve_api_url


def _compact_json(payload: dict[str, Any]) -> str:
    """Serialize a dict as compact JSON optimized for coding agent tool consumption."""
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


def _format_error(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        detail: Any
        try:
            detail = exc.response.json()
        except ValueError:
            detail = exc.response.text
        return _compact_json(
            {
                "error": "http_error",
                "status_code": exc.response.status_code,
                "detail": detail,
            }
        )
    if isinstance(exc, httpx.RequestError):
        return _compact_json(
            {
                "error": "connection_error",
                "detail": str(exc),
            }
        )
    return _compact_json({"error": type(exc).__name__, "detail": str(exc)})


def create_mcp_server(api_url: str | None = None) -> FastMCP:
    """Create and configure the MemoryMesh FastMCP server with all 5 memory tools."""
    mcp = FastMCP(
        name="MemoryMesh",
        instructions=(
            "Conflict-aware long-term memory layer for AI agents. Use memory_add to record facts "
            "and inspect conflict decisions, memory_query for current or point-in-time answers, "
            "memory_history for temporal supersession chains, and memory_conflicts/memory_resolve "
            "to inspect and resolve quarantined conflicts."
        ),
    )

    def _client() -> MemoryMeshMCPClient:
        return MemoryMeshMCPClient(base_url=resolve_api_url(api_url))

    @mcp.tool()
    def memory_add(
        text: str,
        source: str,
        source_type: str = "agent",
        observed_at: str | None = None,
        scope: dict[str, str] | str | None = None,
    ) -> str:
        """Ingest a fact into MemoryMesh and return compact JSON with conflict decisions and reasons.

        Args:
            text: Free-text statement describing one or more facts.
            source: Identifier of the source (e.g. 'ci-pipeline', 'claude-code').
            source_type: Trust tier ('official', 'human', 'agent', or 'unverified').
            observed_at: Optional ISO-8601 observation timestamp (e.g. '2026-06-01T14:00:00Z').
            scope: Optional context scope dict (e.g. {'env': 'prod'}) or 'env=prod'.
        """
        try:
            result = _client().add(
                text=text,
                source=source,
                source_type=source_type,
                observed_at=observed_at,
                scope=scope,
            )
            return _compact_json(result)
        except Exception as exc:  # noqa: BLE001
            return _format_error(exc)

    @mcp.tool()
    def memory_query(
        question: str,
        scope: dict[str, str] | str | None = None,
        as_of: str | None = None,
    ) -> str:
        """Query MemoryMesh for current truth or point-in-time belief (as_of).

        Args:
            question: Natural-language question to answer from believed claims.
            scope: Optional scope filter dict (e.g. {'env': 'staging'}) or 'env=staging'.
            as_of: Optional ISO-8601 date or timestamp for time-travel queries (e.g. '2026-03-01').
        """
        try:
            result = _client().query(question=question, scope=scope, as_of=as_of)
            return _compact_json(result)
        except Exception as exc:  # noqa: BLE001
            return _format_error(exc)

    @mcp.tool()
    def memory_history(subject: str, predicate: str) -> str:
        """Return the chronological supersession history for a (subject, predicate) pair.

        Args:
            subject: Entity name (e.g. 'service-alpha').
            predicate: Predicate name or alias (e.g. 'python_version').
        """
        try:
            result = _client().history(subject=subject, predicate=predicate)
            return _compact_json(result)
        except Exception as exc:  # noqa: BLE001
            return _format_error(exc)

    @mcp.tool()
    def memory_conflicts() -> str:
        """List all open conflict, poisoning, and recheck items awaiting review."""
        try:
            result = _client().conflicts()
            return _compact_json(result)
        except Exception as exc:  # noqa: BLE001
            return _format_error(exc)

    @mcp.tool()
    def memory_resolve(item_id: str, resolution: str) -> str:
        """Resolve an open review queue conflict and update source trust.

        Args:
            item_id: Review queue item ID (e.g. 'rev_...').
            resolution: One of 'approve_new', 'keep_old', 'coexist', or 'dismiss'.
        """
        try:
            result = _client().resolve(item_id=item_id, resolution=resolution)
            return _compact_json(result)
        except Exception as exc:  # noqa: BLE001
            return _format_error(exc)

    return mcp


mcp = create_mcp_server()
