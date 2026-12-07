<h1 align="center">MemoryMesh</h1>
<p align="center"><strong>Conflict-aware memory for AI agents.</strong><br>
Keep the current answer, the evidence behind it, and the facts it replaced.</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> ·
  <a href="#try-an-update">Try an update</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#integrations">API, SDK & MCP</a> ·
  <a href="#evaluation">Evaluation</a>
</p>

![MemoryMesh dashboard showing claims, relationships, and the details behind a decision](docs/evidence/phase3/05-edges-and-inspector.png)

When two sources report different facts, MemoryMesh records a decision about what to keep. Each claim carries its source, scope, and validity dates, so an agent can answer **what is true now** and **what was true on an earlier date**.

- **Explain changes:** Inspect why a claim was inserted, reinforced, refined, replaced, kept alongside another, rejected, or held for review.
- **Keep context and history:** A production setting can differ from staging, and a superseded value remains available for `as_of` queries.
- **Review uncertain updates:** Compare evidence and resolve conflicts in the Review Queue. Feedback updates source trust.

## Quickstart

You’ll need **Python 3.11**, [uv](https://docs.astral.sh/uv/getting-started/installation/), and **Node.js with npm**. Run these from the repository in two terminals:

```bash
# Terminal 1: API
cd backend
uv sync
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```bash
# Terminal 2: Web UI
cd frontend
npm ci
npm run dev
```

Open **[localhost:5173](http://localhost:5173)**. The API is at **[localhost:8000/docs](http://localhost:8000/docs)**. First startup may download the local embedding model.

The default `LLM_PROVIDER=none` can parse simple statements without an API key. For free-form text, copy [`.env.example`](.env.example) to `.env` and configure Gemini or OpenAI. Example data is optional; your claims are saved to the SQLite database selected by `DB_PATH`. The **Reset** control clears saved workspace data.

## Try an update

![Example timeline showing an earlier version, its replacement, and how a date selects the visible claim](docs/images/claim-history.svg)

1. Record `Meridian worker uses Python 3.10.` from `team-notes`, source type **human**, observed `2026-02-10T09:00:00Z`.
2. Record `Meridian worker upgraded to Python 3.12.` from `release-log`, source type **official**, observed `2026-03-01T09:00:00Z`.
3. Open **Decisions** to see why the release record replaced the earlier value. Ask about the worker in **Time Travel** or at `/query`. The current value is `3.12`; an `as_of` query for `2026-02-20` returns `3.10`.

To update your own facts, reuse the same subject, property, and scope. If the evidence is too close to call, check the **Review Queue**. On checkouts that offer **Subject, property, value** in the claim form, you can use those fields to bypass sentence extraction.

## Architecture

![MemoryMesh architecture: the React app, SDK, and MCP client connect to a FastAPI service; the decision engine reads and writes SQLite, and Mem0 runs in an isolated benchmark worker](docs/images/architecture.svg)

**SQLite is the source of truth.** FastAPI receives claims and queries. The engine extracts or normalizes claims, compares candidates, applies the conflict rules, and records a decision with its supporting evidence. The relationship graph is derived from stored records. The browser receives live decisions over server-sent events (`/stream`).

Local sentence embeddings help find related records. Gemini or OpenAI can assist with language understanding when configured; the conflict rules still decide what to record. [Mem0 OSS](https://github.com/mem0ai/mem0) is an optional comparison baseline, run separately from the backend. It does not own MemoryMesh’s claims or decisions.

## Integrations

| Interface | Use it to |
| --- | --- |
| **Web UI** | Record claims, inspect the timeline and relationships, and resolve review items. |
| **REST API** | Write claims with `POST /ingest`, query with `GET /query`, or subscribe to `GET /stream`. |
| **Python SDK** | Call `add`, `ask`, and `history` from a Python application. See the [SDK guide](sdk/memorymesh/README.md). |
| **MCP (stdio)** | Expose memory tools to a compatible agent or client. See the [agent setup guide](docs/agent_demo.md). |

Install the SDK with `python -m pip install -e sdk/memorymesh` from the project root, then run the example against the local API:

```python
from memorymesh import Mesh

memory = Mesh("http://localhost:8000")
memory.add(
    "Meridian worker uses Python 3.10.",
    source="team-notes",
    source_type="human",
    observed_at="2026-02-10T09:00:00Z",
)
memory.add(
    "Meridian worker upgraded to Python 3.12.",
    source="release-log",
    source_type="official",
    observed_at="2026-03-01T09:00:00Z",
)
print(memory.ask("What Python version does Meridian worker use?").answer)
print(memory.ask("What Python version did Meridian worker use?", as_of="2026-02-20").answer)
```

To start the MCP server against the same local backend, run `uv run python -m app.mcp` from `backend/`. Set `MEMORYMESH_API_URL` if your API is running elsewhere.

## Evaluation

**ConflictBench-mini** is a project-authored set of 120 scenarios covering updates, source disagreement, scoped facts, late reports, and attempts to poison memory. It tests conflict handling rather than general recall.

| System | Current answer accuracy | Historical answer accuracy | Status |
| --- | ---: | ---: | --- |
| MemoryMesh | 99.3% | 100.0% | Measured |
| Plain Vector RAG | 45.0% | 64.9% | Measured |
| Mem0 OSS | — | — | Not measured in this run |

These are means from the [checked-in benchmark run](benchmarks/results/summary.md), using three repetitions and no LLM. The report includes settings, scoring details, and examples the systems got wrong. To reproduce the run, use `make bench`; to install the optional isolated Mem0 environment, use `make bench-setup-mem0` and configure a working provider.

## Development

- Backend tests: `cd backend`, then `uv run pytest -q`
- Frontend build: `cd frontend`, then `npm run build`
- [Project requirements](docs/PRD.md) · [MCP demo](docs/agent_demo.md) · [Third-party credits](THIRD_PARTY.md)
