"""CLI entrypoint to run the MemoryMesh MCP server over stdio transport.

Usage:
    uv run python -m app.mcp
    MEMORYMESH_API_URL=http://localhost:8000 uv run python -m app.mcp
"""

from __future__ import annotations

import argparse
import os

from app.mcp.server import create_mcp_server


def main() -> None:
    """Parse optional CLI arguments and start the stdio MCP server."""
    parser = argparse.ArgumentParser(
        prog="memorymesh-mcp",
        description="Run the MemoryMesh MCP server over stdio transport.",
    )
    parser.add_argument(
        "--api-url",
        default=None,
        help="MemoryMesh FastAPI base URL (defaults to MEMORYMESH_API_URL or configured API host/port).",
    )
    args = parser.parse_args()
    if args.api_url:
        os.environ["MEMORYMESH_API_URL"] = args.api_url

    server = create_mcp_server(api_url=args.api_url)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
