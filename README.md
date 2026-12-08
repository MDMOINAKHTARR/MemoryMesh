<p align="center">
  <img src="docs/images/mascot.png" alt="MemoryMesh mascot holding a blue wand" width="144">
</p>

<h1 align="center">MemoryMesh</h1>
<p align="center">
  <strong>Long-term memory that can explain what it believes.</strong><br>
  Give AI agents a record of what’s current, what was true at a given date, and which evidence changed the answer.
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> ·
  <a href="#inside-the-workspace">Workspace</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#integrations">API, SDK &amp; MCP</a> ·
  <a href="#benchmark">Benchmark</a>
</p>

When sources disagree, similarity search can surface both claims without telling an agent which one to use. MemoryMesh resolves each update against its source, scope, and validity dates. The API returns the answer alongside supporting claims and any open conflicts, so another agent can inspect the evidence before acting on it.

## What is new here

| Capability | What it gives your agent |
| --- | --- |
| **Explained decisions** | Inspect the action, confidence scores, and reason recorded for each update. |
| **Typed conflicts and time travel** | Keep facts that differ by environment, and query which claims were valid on a past date. |
| **Source trust and confidence decay** | Learn from confirmed or refuted claims; let confidence decay at a rate set by the claim’s predicate. |
| **Dependency rechecks** | Send affected claims to review when a fact they depend on is replaced or refined. |
| **Reproducible evaluation** | Compare retrieval behavior against baselines on the published ConflictBench-mini dataset. |

## Inside the workspace

Load the built-in examples to explore how claims move from evidence to a decision:

1. **Timeline** shows current, superseded, and scoped claims in their validity windows. Switch to **Relations Graph** to trace links between them.
2. **Time Travel** applies a date to the view and to questions you ask about the past.
3. **Decisions** shows the scores and rationale behind each change. **Review** lets a person resolve ambiguous updates and see how that affects source trust.

![MemoryMesh workspace showing the Belief Timeline, scoped environments, a superseded claim, and a claim held for review](docs/images/dashboard.png)

*The Belief Timeline groups claims by subject. Bars show when a claim was valid, and links connect events such as replacements and conflicts.*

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

## Architecture

![MemoryMesh architecture: the React app, SDK, and MCP client connect to a FastAPI service; the decision engine reads and writes SQLite, and Mem0 runs in an isolated benchmark worker](docs/images/architecture.svg)

**Write path.** FastAPI accepts claims from the dashboard and integrations. The engine looks for a matching subject and predicate first, then uses local embeddings to find nearby candidates. The optional LLM handles extraction and ambiguous relationships; deterministic rules choose the action. The claim change and its decision are recorded together in SQLite.

**Read path.** Retrieval filters claims by date and scope before ranking supporting evidence. The relationship graph is derived from SQLite, and server-sent events carry new decisions to the dashboard.

## Integrations

| Interface | Use it to |
| --- | --- |
| **REST API** | Write claims with `POST /ingest`, query with `GET /query`, or subscribe to `GET /stream`. |
| **Python SDK** | Call `add`, `ask`, and `history` from a Python application. See the [SDK guide](sdk/memorymesh/README.md). |
| **MCP (stdio)** | Expose memory tools to a compatible agent or client. See the [agent setup guide](docs/agent_demo.md). |

Install the SDK with `python -m pip install -e sdk/memorymesh` from the repository root. After loading the examples, pass a scope to ask about just one environment:

```python
from memorymesh import Mesh

with Mesh("http://localhost:8000") as memory:
    result = memory.ask("What Postgres version is used?", scope={"env": "staging"})
    print(result.answer)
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
