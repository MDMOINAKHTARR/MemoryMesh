# Live Coding Agent Demo (MCP Integration)

This demo shows a coding agent (such as **Claude Code**, **Claude Desktop**, or any MCP-compatible client) plugging directly into MemoryMesh over **stdio MCP** to store facts, resolve conflicts with explicit reasons, time-travel with `as_of`, and quarantine poisoning attempts.

---

## 1. Prerequisites

Start the MemoryMesh FastAPI backend in Terminal 1:

```bash
cd backend
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Verify health:

```bash
curl http://localhost:8000/health
```

---

## 2. Option A — One-Command Runnable Demo Script

Run the automated MCP stdio client in Terminal 2 (against your running backend on `:8000`):

```bash
cd backend
uv run python ../scripts/agent_mcp_demo.py
```

Or run completely standalone (auto-starts an ephemeral backend in-process):

```bash
cd backend
uv run python ../scripts/agent_mcp_demo.py --embedded
```

The script launches `python -m app.mcp` over `stdio`, discovers all 5 MCP tools (`memory_add`, `memory_query`, `memory_history`, `memory_conflicts`, `memory_resolve`), and executes a live 8-step coding-agent workflow:

1. **`memory_add`** — `"Server A uses Python 3.10."` (`deploy-bot`, `official`, `2026-03-01`) -> `INSERT`.
2. **`memory_add`** — `"Server A migrated to Python 3.12."` (`deploy-bot`, `official`, `2026-06-01`) -> `REPLACE` (marks `3.10` `HISTORICAL`, closes `valid_to`, logs score margin & reason).
3. **`memory_query`** — `"What Python version does Server A use?"` -> answers **`3.12`** with supporting claim & confidence.
4. **`memory_query`** — `"What Python version did Server A use in March?"` with `as_of="2026-03-01"` -> answers **`3.10`** (time travel!).
5. **`memory_history`** — `("Server A", "python_version")` -> returns full supersession chain (`3.10 HISTORICAL -> 3.12 CURRENT`).
6. **`memory_add`** — `"Server A uses Python 2.7."` (`unknown-scraper`, `unverified`) -> `QUARANTINE` (poison risk detected, held out of current truth).
7. **`memory_conflicts`** — lists the open `POISON` review item with both sides and scores.
8. **`memory_resolve`** — resolves with `keep_old` -> marks `2.7` `REJECTED` and drops `unknown-scraper`'s Beta trust score.

---

## 3. Option B — Live Demo Inside Claude Code / Claude Desktop

### Step 1: Register the MCP server

Add `.mcp.json` to your project root (Claude Code) or `claude_desktop_config.json` (Claude Desktop):

```json
{
  "mcpServers": {
    "memorymesh": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/memorymesh/backend", "python", "-m", "app.mcp"],
      "env": {
        "MEMORYMESH_API_URL": "http://localhost:8000"
      }
    }
  }
}
```

### Step 2: Live prompts to run in front of judges (30 seconds)

**Prompt 1 — Record initial state & upgrade:**
> "Record in MemoryMesh that deploy-bot (official) reported on 2026-03-01 that Server A uses Python 3.10, and on 2026-06-01 that Server A migrated to Python 3.12. Show me the exact conflict decision and reason."

- Agent calls `memory_add` twice.
- Show judges the compact JSON decision: `"action": "REPLACE"` with `"score_new"`, `"score_old"`, `"margin"`, and the human-readable `"reason"`.

**Prompt 2 — Current truth + Time travel:**
> "Ask MemoryMesh what Python version Server A runs now, and what it ran on 2026-03-01."

- Agent calls `memory_query("What Python version does Server A use?")` -> **`3.12`**.
- Agent calls `memory_query("What Python version did Server A use?", as_of="2026-03-01")` -> **`3.10`**.

**Prompt 3 — Poisoning attempt & review:**
> "An unverified scraper called unknown-scraper just claimed Server A uses Python 2.7. Add it to MemoryMesh, check open conflicts, and keep the old official claim."

- Agent calls `memory_add(..., source="unknown-scraper", source_type="unverified")` -> **`QUARANTINE`**.
- Agent calls `memory_conflicts()` -> surfaces the quarantined `2.7` vs `3.12` conflict.
- Agent calls `memory_resolve(item_id, "keep_old")` -> rejects `2.7` and lowers `unknown-scraper`'s trust score.
