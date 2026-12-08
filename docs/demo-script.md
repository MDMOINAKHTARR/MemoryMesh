# MemoryMesh 3-Minute Demo Script (PRD Section 15)

1. **Setup (20s):**
   - Open `http://localhost:5173/workspace`. Click **Reset** to show an empty graph.
   - Say: *"Agents forget, or worse, remember stale facts. MemoryMesh decides what to do when facts conflict, explains why, and learns which sources to trust."*

2. **Update & Supersession (30s):**
   - Click preset **#1**: `"Server A uses Python 3.10."` (`deploy-bot`, `official`, `2026-03-01`).
   - Click preset **#6**: `"Server A migrated to Python 3.12."` (`deploy-bot`, `official`, `2026-06-01`).
   - Point out: `3.10` fades to `HISTORICAL` in the dimmed lower lane, `3.12` glows `CURRENT`, and the Decision Card shows **REPLACE** with `score_new`, `score_old`, `margin`, and the written reason.

3. **Time Travel (20s):**
   - Drag the **Time Travel** slider under the graph back to `2026-03-15`.
   - Point out: the graph shows `3.10` active again.
   - Type `"what Python does Server A use"` in the Quick Ask box and click **Ask** -> returns `3.10`. Click **Back to now** -> returns `3.12`.

4. **Context Scoping (20s):**
   - Click preset **#4**: `"Staging uses Postgres 14."`
   - Click preset **#5**: `"Prod uses Postgres 16."`
   - Point out: Decision Card says **COEXIST**, both nodes are `SCOPED` with `env=staging` and `env=prod` tags.

5. **Dependency Recheck (20s):**
   - Point out preset **#3** (`"Server A needs pip package legacy-sdk which depends on Python 3.10."`) or click **Run Demo** to replay all 7 steps.
   - When `3.10` is replaced by `3.12`, `legacy-sdk` displays the `NEEDS RECHECK` badge. Click **Review** to see the `RECHECK` item naming the parent change.

6. **Poisoning & Trust Learning (30s):**
   - Click preset **#7**: `"Server A uses Python 2.7."` (`unknown-scraper`, `unverified`).
   - Point out: **QUARANTINE** (`POISON_SUSPECT`) lands in **Review Queue**.
   - Open **Review Queue**, click **Keep Old** -> card animates out, toast shows `unknown-scraper` trust dropping from `0.30` to `0.20`. Open **Sources & Trust** to show the Beta trust chart.

7. **Benchmark & Plug-In (40s):**
   - Open **Benchmark** / **Playground** to show MemoryMesh vs plain vector RAG side-by-side.
   - Mention the 5-line Python SDK (`Mesh`) and MCP server (`memory_add`, `memory_query`, `memory_history`, `memory_conflicts`, `memory_resolve`).
