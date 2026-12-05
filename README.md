# MemoryMesh

**Conflict-aware long-term memory for AI agents.**

MemoryMesh is a memory layer for agents that does not just store facts. When a new fact conflicts with an old one, it decides whether to **REPLACE**, **MODIFY**, **COEXIST**, **REJECT**, **REINFORCE**, or **QUARANTINE** it, explains why with scores and audit logs, supports `as_of` time-travel queries, and learns which sources to trust.

## What Is New Here

1. **Explicit, explained decisions** for every memory update (`INSERT`, `REINFORCE`, `REPLACE`, `MODIFY`, `COEXIST`, `REJECT`, `QUARANTINE`).
2. **Typed conflict classification** (`UPDATE`, `SOURCE_DISAGREEMENT`, `CONTEXT_DIFFERENCE`, `REFINEMENT`, `DUPLICATE`, `POISON_SUSPECT`).
3. **Learned source trust (Beta model) + confidence decay** by predicate volatility class.
4. **Temporal validity & `as_of` time travel** without deleting superseded facts.
5. **Pluggable interfaces + Playground**: REST API, Official MCP server (stdio), 5-line Python SDK, and side-by-side comparison against mem0 OSS and plain vector RAG.

---

## Quick Start

### 1. Run the Backend API

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 2. Run the Frontend UI (including Playground)

```bash
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173` and select **08 Playground** in the sidebar to run real ConflictBench-mini scenarios comparing **MemoryMesh** vs **mem0 OSS** vs **Plain Vector RAG** side by side with stale-answer highlighting, `as_of` controls, and latency metrics.

---

## Python SDK (5-Line Quickstart)

Install the lightweight `httpx`-based SDK from `sdk/memorymesh/`:

```bash
pip install -e sdk/memorymesh
```

```python
from memorymesh import Mesh
m = Mesh("http://localhost:8000")
m.add("Server A migrated to Python 3.12", source="deploy-bot")
m.ask("What Python does Server A use?")
m.ask("What did Server A use in March?", as_of="2026-03-01")
```

Full SDK reference and live-server tests live in [`sdk/memorymesh/README.md`](sdk/memorymesh/README.md).

---

## MCP Server (FastMCP / stdio)

MemoryMesh ships an MCP server in `backend/app/mcp/` built on the official MCP Python SDK supporting `stdio` transport and exposing 5 compact-JSON tools:

| Tool | Parameters | Returns |
| --- | --- | --- |
| `memory_add` | `text`, `source`, `source_type?`, `observed_at?`, `scope?` | Decisions list with `action`, `conflict_type`, scores, and `reason` |
| `memory_query` | `question`, `scope?`, `as_of?` | Grounded `answer`, `confidence`, `supporting_claims`, and `open_conflicts` |
| `memory_history` | `subject`, `predicate` | Chronological supersession `timeline` and related `decisions` |
| `memory_conflicts` | *(none)* | Open review queue items (`CONFLICT`, `POISON`, `RECHECK`) with both sides |
| `memory_resolve` | `item_id`, `resolution` | Resolution result, human decision record, and source `trust_updates` |

Run standalone over stdio:

```bash
cd backend
MEMORYMESH_API_URL=http://localhost:8000 uv run python -m app.mcp
```

### Claude Desktop Config (`claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "memorymesh": {
      "command": "uv",
      "args": [
        "run",
        "--directory",
        "/ABSOLUTE/PATH/TO/memorymesh/backend",
        "python",
        "-m",
        "app.mcp"
      ],
      "env": {
        "MEMORYMESH_API_URL": "http://localhost:8000"
      }
    }
  }
}
```

### Claude Code Config (`.mcp.json` or CLI)

Add `.mcp.json` to your repository root:

```json
{
  "mcpServers": {
    "memorymesh": {
      "type": "stdio",
      "command": "uv",
      "args": [
        "run",
        "--directory",
        "/ABSOLUTE/PATH/TO/memorymesh/backend",
        "python",
        "-m",
        "app.mcp"
      ],
      "env": {
        "MEMORYMESH_API_URL": "http://localhost:8000"
      }
    }
  }
}
```

Or register via CLI:

```bash
claude mcp add memorymesh --env MEMORYMESH_API_URL=http://localhost:8000 -- \
  uv run --directory /ABSOLUTE/PATH/TO/memorymesh/backend python -m app.mcp
```

### Live Coding Agent Demo

See [`docs/agent_demo.md`](docs/agent_demo.md) or run the interactive MCP client script directly:

```bash
cd backend
uv run python ../scripts/agent_mcp_demo.py --embedded
```

---

## Testing

```bash
# Backend + MCP + Playground tests
cd backend && uv run pytest -v

# Python SDK live-server tests
cd backend && uv run pytest ../sdk/memorymesh/tests -v

# Frontend production typecheck & build
cd frontend && npm run build
```

---

## Attribution

- `mem0` OSS (Apache 2.0) is used strictly as a benchmark baseline inside `benchmarks/`. See [`THIRD_PARTY.md`](THIRD_PARTY.md) for full library and model credits.
