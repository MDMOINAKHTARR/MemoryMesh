<p align="center">
  <img src="docs/images/mascot.png" alt="MemoryMesh mascot holding a blue wand" width="144">
</p>

<h1 align="center">MemoryMesh</h1>
<p align="center">
  <strong>Long-term memory that can explain what it believes.</strong><br>
  Give AI agents a record of what’s current, what was true at a given date, and which evidence changed the answer.
</p>

<p align="center">
  <a href="https://memory-mesh-iota.vercel.app/"><img alt="Open the live MemoryMesh demo" src="https://img.shields.io/badge/Live_Demo-A94B18?style=for-the-badge&amp;logo=vercel&amp;logoColor=white"></a>
  <a href="#quickstart"><img alt="Run MemoryMesh locally" src="https://img.shields.io/badge/Run_Locally-25445B?style=for-the-badge&amp;logo=gnubash&amp;logoColor=white"></a>
  <a href="#install-the-memorymesh-skill"><img alt="Install the MemoryMesh agent skill" src="https://img.shields.io/badge/Agent_Skill-2B6358?style=for-the-badge&amp;logo=github&amp;logoColor=white"></a>
  <a href="#benchmark"><img alt="View benchmark results" src="https://img.shields.io/badge/Benchmark-39414D?style=for-the-badge"></a>
</p>

<p align="center">
  <a href="#inside-the-workspace">Workspace</a> ·
  <a href="#how-the-engine-decides">Decision engine</a> ·
  <a href="#integrations">API, SDK &amp; MCP</a> ·
  <a href="#install-the-memorymesh-skill">Agent skill</a> ·
  <a href="#benchmark">Benchmark</a> ·
  <a href="#quickstart">Quickstart</a> ·
  <a href="#where-to-review-the-code">Code tour</a>
</p>

When sources disagree, similarity search can surface both claims without telling an agent which one to use. MemoryMesh resolves each update against its source, scope, and validity dates. The API returns the answer alongside supporting claims and any open conflicts, so another agent can inspect the evidence before acting on it.

Built for the **SpectoV National Hackathon SNH’26 · AI Track (SNH-AI-03)**. The core engineering work spans temporal data modeling, deterministic conflict resolution, a live decision dashboard, and a benchmark that publishes its failure cases.

**[Open the live demo on Vercel](https://memory-mesh-iota.vercel.app)**

![MemoryMesh landing page](docs/images/landing-page.png)

## Inside the workspace

The dashboard shows which claims are current, which were superseded, and which need a human decision.

![MemoryMesh workspace showing the Belief Timeline, scoped environments, a superseded claim, and a claim held for review](docs/images/dashboard.png)

*Each row groups claims by subject. Bars show when a claim was valid, and links trace replacements and conflicts.*

Load the built-in examples, then switch to **Relations Graph** to follow the links, **Time Travel** to inspect a past date, or **Decisions** and **Review** to see the scores behind each change and resolve open conflicts.

## What is new here

| Capability | What it gives your agent |
| --- | --- |
| **Explained decisions** | Inspect the action, confidence scores, and reason recorded for each update. |
| **Typed conflicts and time travel** | Keep facts that differ by environment, and query which claims were valid on a past date. |
| **Source trust and confidence decay** | Learn from confirmed or refuted claims; let confidence decay at a rate set by the claim’s predicate. |
| **Dependency rechecks** | Send affected claims to review when a fact they depend on is replaced or refined. |
| **Reproducible evaluation** | Compare retrieval behavior against baselines on the published ConflictBench-mini dataset. |

## Where it fits

| Use case | Why a memory layer helps |
| --- | --- |
| **Coding agents** | Find the owner of a service or the settings for a target environment, with the source attached to the answer. |
| **Operations copilots** | Check which configuration was recorded at the time of an incident and trace what replaced it. |
| **Agent workflows with human review** | Hold disputed inputs for an operator while keeping them out of answers about the current state. |

## How the engine decides

A **claim** is a subject, predicate, and value, with optional scope tags, source provenance, and a validity window. The [predicate registry](backend/engine.yaml) specifies whether a property can have one value or many. That distinction keeps a single-valued deployment setting from being treated the same way as a list of services a team owns.

| What the engine sees | What it records |
| --- | --- |
| No related claim, or a duplicate | `INSERT` creates a claim. `REINFORCE` adds provenance and refreshes confidence on the existing claim. |
| A different scope, or a more precise value | `COEXIST` preserves both scoped claims. `MODIFY` creates a new version and records the diff. |
| A contradiction with stronger or weaker evidence | `REPLACE` closes the old validity window. `REJECT` keeps the weaker input from becoming current; an older report can still be recorded as historical. |
| A narrow margin or evidence of poisoning | `QUARANTINE` opens a review item with the competing claims, scores, and reason. A reviewer can approve the new claim, keep the old one, or keep both. |

For contradictory claims that reach the scoring rule, the incoming score is **source trust × extraction certainty**, plus a configurable recency bonus when the report is newer. The engine compares that score with the existing claim’s confidence after decay. The [decision code](backend/app/engine/decider.py) applies the ordered rules, while [engine settings](backend/engine.yaml) define the thresholds, priors, and half-lives.

![Conflict margin ruler: at the default thresholds, reject at −0.15 or below, quarantine between the thresholds, and replace at +0.15 or above](docs/images/conflict-margin.svg)

**Trust and confidence are separate.** Trust tracks a source’s record of confirmed and refuted claims using a Beta model. Confidence belongs to a claim: it decays according to its predicate, and reconfirmation resets its decay clock. This lets a trusted source have old evidence without making all of its other claims less credible.

## Architecture

![MemoryMesh architecture: the React app, SDK, and MCP client connect to a FastAPI service; the decision engine reads and writes SQLite, and Mem0 runs in an isolated benchmark worker](docs/images/architecture.svg)

**Write path.** FastAPI accepts claims from the dashboard and integrations. The engine looks for a matching subject and predicate first, then uses local embeddings to find nearby candidates. The optional LLM handles extraction and ambiguous relationships; deterministic rules choose the action. The claim change and its decision are recorded together in SQLite.

**Read path.** Retrieval filters claims by date and scope before ranking supporting evidence. The relationship graph is derived from SQLite, and server-sent events carry new decisions to the dashboard.

### Engineering trade-offs

- **SQLite and local embeddings keep the setup small.** The graph is a derived view rather than a second database to synchronize. The project targets a single shared workspace; the benchmark does not measure throughput at production scale.
- **Rules keep decisions inspectable.** An LLM can improve extraction and help with ambiguous relationships, but the engine still chooses the action. Local mode supports simpler inputs when a provider is unavailable.
- **Review gives uncertain writes a place to go.** An agent can continue to use accepted evidence while a human examines a conflicting report. The resolution leaves an audit trail and can update source trust.

## Integrations

### REST API

| Task | Endpoint |
| --- | --- |
| Record evidence and inspect the decision | `POST /ingest` |
| Ask with optional `scope` or `as_of` | `GET /query` |
| Trace a claim through earlier versions | `GET /claims/{id}/history` |
| Inspect or resolve queued conflicts | `GET /review` · `POST /review/{id}/resolve` |
| Follow decisions live | `GET /stream` |

![Two queries for the same subject and scope: the earlier date finds the original claim, today finds its replacement, and the report held for review is excluded](docs/images/as-of-query.svg)

Pass `as_of` to select a historical validity window. The API still returns the supporting claims alongside the answer.

### Python SDK

Install the SDK with `python -m pip install -e sdk/memorymesh` from the repository root. After loading the examples, pass a scope to ask about just one environment:

```python
from memorymesh import Mesh

with Mesh("http://localhost:8000") as memory:
    result = memory.ask("What Postgres version is used?", scope={"env": "staging"})
    print(result.answer)
```

The [SDK guide](sdk/memorymesh/README.md) also covers storing claims, reading history, and resolving conflicts.

### MCP for coding agents

Run `uv run python -m app.mcp` from `backend/` with the API running. Set `MEMORYMESH_API_URL` if the backend is at a different address. The stdio server exposes `memory_add`, `memory_query`, `memory_history`, `memory_conflicts`, and `memory_resolve`. The [agent setup guide](docs/agent_demo.md) includes client configuration and a runnable walkthrough.

### Install the MemoryMesh skill

MemoryMesh works with coding agents that support MCP, including Claude Code and
Codex. The [skill](skills/memorymesh/SKILL.md) teaches your agent to verify
project facts, keep their source and scope, and ask before resolving a conflict.

From the root of your project, run this and choose your agent when prompted:

```text
npx skills add https://github.com/MDMOINAKHTARR/MemoryMesh --skill memorymesh
```

<p align="center">
  <img src="docs/images/claude-code-memorymesh.svg" alt="The MemoryMesh mascot points its wand at a shared laptop while Claude Code’s Clawd types." width="760"><br>
  <em>Claude Code is one example of an agent you can connect.</em>
</p>

<details>
<summary>Claude Code install command</summary>

To select Claude Code directly:

```text
npx skills add https://github.com/MDMOINAKHTARR/MemoryMesh --skill memorymesh --agent claude-code
```

</details>

Start MemoryMesh and [register its MCP server](docs/agent_demo.md) in your
agent’s MCP settings to enable memory reads and writes. The skill installer
does not start or connect the backend.

**Try it:** “Check the deployment config for the database version this service
uses. If it’s confirmed, save it in MemoryMesh with its source and environment.
Then look up the saved fact and show me its source.”

## Benchmark

**ConflictBench-mini** contains [120 scenarios](benchmarks/data/conflictbench_mini.json) across six categories: simple updates, chained updates, source disagreement, scoped facts, late reports, and poisoning attempts. The comparison replays the same events and questions for each runner. Current accuracy measures present-day answers, historical accuracy measures `as_of` answers, and the stale-answer metric tracks when a reply returns a superseded value.

| System | Current accuracy ↑ | Historical accuracy ↑ | Stale answers ↓ |
| --- | ---: | ---: | --- |
| **MemoryMesh** | **98.1%** | **96.1%** | **0.7%** |
| Plain vector RAG | 53.8% | 61.9% | 30.2% |
| mem0 OSS | N/A | N/A | N/A |

Results are means over three runs using `all-MiniLM-L6-v2` embeddings and the OpenAI-compatible `openai/gpt-oss-20b` model. mem0 OSS was not measured in this run.

This is a small, project-authored benchmark for conflict handling. It does not measure general recall or production performance. The [full report](benchmarks/results/summary.md) includes per-category results, run settings, and failure examples for MemoryMesh and the measured baseline. Run `make bench-validate` to check the dataset or `make bench` to run the comparison.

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

Open **[the landing page](http://localhost:5173)**, go straight to **[the workspace](http://localhost:5173/workspace)**, or open **[the interactive API docs](http://localhost:8000/docs)**. First startup may download the local embedding model.

### Deploy the sample workspace to Vercel

Use the **repository root** as the Vercel project root. [`vercel.json`](vercel.json)
defines three services:

| Service | Public entry point | Role |
| --- | --- | --- |
| `frontend` | `/` and `/workspace` | Vite landing page and read-only workspace |
| `api_gateway` | `/api/*` | Node function that forwards permitted reads to the private backend |
| `backend` | Internal | FastAPI and the bundled example ledger |

The gateway reads the deployment-specific `MEMORYMESH_BACKEND_URL` binding at
runtime. Vercel supplies it automatically. The browser calls `/api` on the same
origin, so no frontend API URL or binding secret is needed for Vercel. The Python
SDK remains a package; when using it with a hosted sample, supply
`https://<your-project>.vercel.app/api` as its base URL.

Run `vercel dev --local` from the repository root with a running Docker daemon
to test the services together. The first container build installs the CPU
embedding runtime and downloads the model before seeding the built-in example
data. The backend container's build context is the repo root because the app
also imports the checked-in `benchmarks` package.

This deployment is for inspecting examples: the public gateway does not expose
ingestion, review actions, reset, benchmark runs, or a live event stream. SQLite
storage and the in-memory event bus are instance-local on Vercel; the sample
does not persist user data. A shared writable deployment needs a durable shared
store and access controls.

The default `LLM_PROVIDER=none` handles simple statements without an API key. For free-form text, copy [`.env.example`](.env.example) to `.env` at the repository root and configure Gemini or OpenAI.

## Where to review the code

| Area | Start here |
| --- | --- |
| **Decision rules and scoring** | [Decision engine](backend/app/engine/decider.py) · [Configuration](backend/engine.yaml) · [Action tests](backend/tests/test_engine_actions.py) |
| **Consistency and time travel** | [Transactional writes](backend/app/engine/applier.py) · [Temporal logic](backend/app/engine/temporal.py) · [Retrieval and trust tests](backend/tests/test_phase2_temporal_trust_retrieval.py) |
| **Human review** | [Review engine](backend/app/engine/review.py) · [Review and poisoning tests](backend/tests/test_phase4_review_recheck_poison.py) |
| **Product and interfaces** | [React workspace](frontend/src) · [Python SDK](sdk/memorymesh) · [MCP server](backend/app/mcp) |
| **Evaluation** | [Benchmark runners](benchmarks/runners) · [Scoring](benchmarks/score.py) · [Dataset validator](benchmarks/validate_dataset.py) |

## Development

From the repository root, after installing the dependencies:

```bash
uv run --project backend pytest backend/tests -q
npm --prefix frontend run build
uv run --project backend python benchmarks/validate_dataset.py
```

[Project requirements](docs/PRD.md) · [Third-party credits](THIRD_PARTY.md)

Thanks to [Graphiti and Zep](https://github.com/getzep/graphiti) for inspiration on temporal facts and to [mem0](https://github.com/mem0ai/mem0) for the open-source benchmark integration.
