<p align="center">
  <img src="docs/images/mascot.png" alt="MemoryMesh mascot holding a blue wand" width="160">
</p>

<h1 align="center">MemoryMesh</h1>
<p align="center">
  <strong>Conflict-aware memory for AI agents.</strong><br>
  Know what’s true now, what changed, and why.
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> ·
  <a href="#walk-through-a-conflict">Demo</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#integrations">API, SDK &amp; MCP</a> ·
  <a href="#benchmark">Benchmark</a>
</p>

![MemoryMesh Belief Timeline showing scoped environments, a superseded Python version, and a quarantined claim](docs/images/dashboard.png)

An agent hears that a server runs Python `3.10`. Later, a deployment record says it moved to `3.12`, and an unverified source reports `2.7`. MemoryMesh can keep `3.12` current, preserve `3.10` for historical queries, and hold `2.7` for review. Each decision records the evidence and the reason.

## What is new here

| Capability | What it gives your agent |
| --- | --- |
| **Explained decisions** | See what was kept, refined, replaced, rejected, or held for review, and why. |
| **Typed conflicts and time travel** | Distinguish an update from a source disagreement or a difference in scope; query the record as of a specific date. |
| **Source trust and confidence decay** | Update trust from feedback and weigh aging evidence by how quickly it goes out of date. |
| **Dependency rechecks** | Flag claims that rely on a fact when that fact changes. |
| **Reproducible evaluation** | Compare answers against baselines on a published conflict benchmark. |

## Quickstart

You’ll need **Python 3.11**, [uv](https://docs.astral.sh/uv/getting-started/installation/), and **Node.js with npm**. Open two terminals at the repository root.

**Terminal 1 · API**

```bash
cd backend
uv sync
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 · Web app**

Set `VITE_API_BASE_URL=http://localhost:8000` in `frontend/.env`, then run:

```bash
cd frontend
npm ci
npm run dev
```

Open **[the dashboard](http://localhost:5173)** or **[the interactive API docs](http://localhost:8000/docs)**. First startup may download the local embedding model.

The default `LLM_PROVIDER=none` handles simple statements without an API key. For free-form text, copy [`.env.example`](.env.example) to `.env` at the repository root and configure Gemini or OpenAI.

## Walk through a conflict

Load the built-in example data from the dashboard, then follow **Server A**:

1. **Timeline:** See the earlier `3.10` claim and the current `3.12` claim side by side.
2. **Time Travel:** Select March 15, 2026, to see what the agent knew before the upgrade.
3. **Decisions and Review:** Read the reason for replacing `3.10` and for holding the `2.7` report for review.

![How a later claim supersedes an earlier one while preserving what was known on a prior date](docs/images/claim-history.svg)

## Architecture

![MemoryMesh architecture: the React app, SDK, and MCP client connect to a FastAPI service; the decision engine reads and writes SQLite, and Mem0 runs in an isolated benchmark worker](docs/images/architecture.svg)

FastAPI accepts claims from the React UI, REST clients, the Python SDK, and the MCP server. Local embeddings help find related claims; an optional LLM extracts claims and helps classify ambiguous relationships. Deterministic rules make the final conflict decision.

**SQLite** stores the claims, validity windows, source trust, and decision history. The relationship graph is derived from those records, and server-sent events keep the dashboard up to date.

## Integrations

| Interface | Use it to |
| --- | --- |
| **REST API** | Write claims with `POST /ingest`, query with `GET /query`, or subscribe to `GET /stream`. |
| **Python SDK** | Call `add`, `ask`, and `history` from a Python application. See the [SDK guide](sdk/memorymesh/README.md). |
| **MCP (stdio)** | Expose memory tools to a compatible agent or client. See the [agent setup guide](docs/agent_demo.md). |

Install the SDK with `python -m pip install -e sdk/memorymesh` from the repository root. After loading the examples, ask the same question at two points in time:

```python
from memorymesh import Mesh

with Mesh("http://localhost:8000") as memory:
    question = "What Python version does Server A use?"
    print(memory.ask(question).answer)                       # 3.12
    print(memory.ask(question, as_of="2026-03-15").answer)  # 3.10
```

**Connect an agent:** Run `uv run python -m app.mcp` from `backend/` with the API running. Set `MEMORYMESH_API_URL` if the backend is at a different address.

## Benchmark

**ConflictBench-mini** is a project-authored set of 120 scenarios covering updates, source disagreement, scoped facts, late reports, and attempts to poison memory. It tests conflict handling rather than general recall.

| System | Current accuracy ↑ | Historical accuracy ↑ | Stale answers ↓ |
| --- | ---: | ---: | --- |
| **MemoryMesh** | **99.3%** | **100.0%** | **1.6%** |
| Plain vector RAG | 45.0% | 64.9% | 91.8% |
| mem0 OSS | N/A | N/A | N/A |

Results are means over three runs using `all-MiniLM-L6-v2` embeddings without an LLM. mem0 OSS was not measured in this run.

[Read the full results and failure examples](benchmarks/results/summary.md). Run `make bench` to reproduce the benchmark.

## Development

- Backend tests: `cd backend`, then `uv run pytest -q`
- Frontend build: `cd frontend`, then `npm run build`
- [Project requirements](docs/PRD.md) · [Third-party credits](THIRD_PARTY.md)

Thanks to [Graphiti and Zep](https://github.com/getzep/graphiti) for inspiration on temporal facts and to [mem0](https://github.com/mem0ai/mem0) for the open-source benchmark integration.
