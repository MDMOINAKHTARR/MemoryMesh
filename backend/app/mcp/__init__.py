"""MemoryMesh MCP server package exposing FastMCP tools over stdio."""

from app.mcp.server import create_mcp_server, mcp

__all__ = ["create_mcp_server", "mcp"]
