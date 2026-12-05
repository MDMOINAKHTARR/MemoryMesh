# MemoryMesh: Product Requirements Document

*Conflict-aware long-term memory for AI agents. SpectoV National Hackathon SNH'26, AI Track (SNH-AI-03). Version 1.0, December 5, 2026.*

## 1. Overview

**One line:** MemoryMesh is a memory layer for agents that does not just store facts. When a new fact conflicts with an old one, it decides whether to replace, modify, coexist with, or reject it, explains why, and learns which sources to trust.

**Pitch line for judges:** Zep tracks when facts change. MemoryMesh decides what to do about a conflict, shows its reasoning, and learns from being wrong.

**Hackathon goal:** win a placement-worthy rank on the AI track with a demo that is understood in 30 seconds, backed by real benchmark numbers, and shipped as something other agents can plug into (MCP server + SDK).

**Problem (from the track brief):** agent memory is treated as store, retrieve, generate. Real information gets outdated, contradictory, duplicated, context dependent, partially reliable and temporally invalid. A naive store returns stale or conflicting answers.

## 2. Market positioning (be honest about this)

The space is crowded and mostly open source. We do not claim to be first at anything. We claim a specific combination.

| Tool | What it does well | Gap we target |
| --- | --- | --- |
| Mem0 (Apache 2.0) | Vector based personalization memory, big community | No validity windows or fact supersession. Used as our benchmark baseline |
| Zep / Graphiti (Apache 2.0) | Temporal knowledge graph with fact validity | No explicit per update decision log, no learned source trust, review queue not first class |
| Letta (Apache 2.0) | Stateful agent runtime with tiered memory | Memory is tied to its runtime, conflict handling is agent directed |
| Aegis Memory (open source) | Security, human reviewable conflict states | Closest competitor. We differ on decision explanations, trust learning and benchmark |

**Our wedge (the five things nobody bundles):**

1. An explicit, explained decision for every update (REPLACE, MODIFY, COEXIST, REJECT, plus REINFORCE and QUARANTINE).
2. Typed conflicts (update, source disagreement, context difference).
3. Source trust that learns from outcomes, plus confidence decay.
4. Dependency aware recheck when a fact changes.
5. An independent conflict benchmark we publish, run against mem0 OSS and plain vector RAG.

## 3. Goals, non goals, success metrics

**Goals**

- Correctly handle conflicting information in a live, visible demo.
- Beat plain vector RAG and mem0 OSS on our conflict benchmark, with honest numbers.
- Ship as API + MCP server + 5 line SDK, so it is a real portfolio piece after the event.

**Non goals**

- No custom graph database, no training of models, no multi user auth, no cloud deployment beyond a simple host.
- Not trying to out feature Graphiti on scale.

**Success metrics (targets, report whatever we actually get)**

- Current truth accuracy of 90% or more on the benchmark.
- Stale answer rate at least 3x lower than the vector RAG baseline.
- Decision accuracy (right action chosen) of 85% or more on labeled conflict cases.
- Poisoning attempts from low trust sources quarantined in 90% or more of cases.
- p95 ingest latency under 4 seconds with a cached or fast LLM.

## 4. Users and demo persona

- **Primary:** developers building agents, coding agents and ops copilots that need memory about servers, repos, teams and users.
- **Demo world:** an engineering team's infrastructure. Facts like "Server A uses Python 3.10", "Service B owns the billing API", "Staging uses Postgres 14". Conflicts are natural here and judges understand them instantly.

## 5. Core concepts and data model

**Claim:** the atomic memory. A triple plus metadata: `subject`, `predicate`, `object`, `scope` (context tags like env=prod), `valid_from`, `valid_to`, `status`, `confidence`, `provenance` (source, observed\_at, raw text).

**Status values:** `CURRENT`, `HISTORICAL`, `QUARANTINED`, `SCOPED` (valid only inside a context), `REJECTED`.

**Predicate registry:** each predicate has a cardinality (`ONE` or `MANY`) and a volatility class that sets confidence half life.

- `python_version`: ONE, high volatility (half life 30 days)
- `owns_service`: MANY, medium (180 days)
- `region`: ONE, low (no decay)

Only ONE cardinality predicates can contradict by value. MANY predicates only conflict through explicit negation ("no longer uses").

**Conflict types**

- `UPDATE`: same subject and predicate, newer value (3.10 to 3.12).
- `SOURCE_DISAGREEMENT`: two sources claim different current values at similar times.
- `CONTEXT_DIFFERENCE`: both true in different scopes (prod vs staging).
- `REFINEMENT`: new fact adds detail to the old one (3.12 becomes 3.12.4).
- `DUPLICATE`: same fact again, reinforce.
- `POISON_SUSPECT`: low trust source tries to overwrite a high confidence fact.

## 6. Feature requirements

Priority: **P0** must ship, **P1** should ship, **P2** if time.

**F1. Ingestion and claim extraction (P0)** Input: free text, source id, observed\_at, optional context. An LLM extracts claims as strict JSON (schema in section 12). Subjects and predicates are normalized against the registry and by embedding similarity so "srv-a", "Server A" and "server a" resolve to one entity. Acceptance: 10 varied sentences in, correct triples out in 9 or more.

**F2. Conflict detection (P0)** Candidate lookup by (subject, predicate) first, then cosine similarity above 0.82 on claim embeddings. Deterministic rules classify obvious cases. The LLM is called only for ambiguous ones (refinement vs contradiction, context difference). Acceptance: every conflict in the demo script is detected with the correct type.

**F3. Decision engine with reason log (P0)** Every update produces a `Decision` record: action, conflict type, scores, human readable reason, and the memory ids involved. Rules in section 7. Acceptance: no memory changes without a stored decision.

**F4. Temporal validity and time travel (P0)** Old facts are never deleted. Replacing closes `valid_to` and marks HISTORICAL. API and UI support "what did we believe about X on date D" (as\_of) and "what is true now".

**F5. Provenance and source trust (P0)** Every claim links to its source. Source trust is a Beta distribution updated by outcomes (section 8). Trust is visible per source in the UI.

**F6. Confidence and decay (P1)** Effective confidence decays with age by volatility class unless reconfirmed. Reconfirmation resets the decay clock. Visible as a curve in the UI.

**F7. Dependency graph and recheck (P1)** Claims can depend on other claims ("needs pip package X" depends on "uses Python 3.10"). When a parent is replaced, dependents are flagged `NEEDS_RECHECK` and appear in the review queue with the reason.

**F8. Human review queue (P0)** Anything QUARANTINED or low margin lands here with both sides, the scores and a suggested action. The human clicks approve new, keep old, or coexist. The choice is logged and feeds trust updates.

**F9. Context aware retrieval (P0)** Query returns current claims by default, filters by scope, supports `as_of`, and returns an answer plus the supporting claims, their confidence, and any open conflicts. Retrieval mixes embedding similarity with status and confidence weighting, so historical or quarantined claims never outrank current ones for "now" questions.

**F10. Poisoning demo (P1)** A low trust source pushes a fake update. The system quarantines it, shows the reason, and the review queue catches it.

**F11. MCP server and SDK (P1)** MCP tools: `memory_add`, `memory_query`, `memory_history`, `memory_conflicts`, `memory_resolve`. Python SDK in 5 lines:

```python
from memorymesh import Mesh
m = Mesh("http://localhost:8000")
m.add("Server A migrated to Python 3.12", source="deploy-bot")
m.ask("What Python does Server A use?")
m.ask("What did Server A use in March?", as_of="2026-03-01")
```

**F12. Benchmark harness (P0)** Section 14.

**F13. UI (P0)** Section 13.

## 7. Decision engine rules

Pipeline per claim:

```
def ingest(text, source, observed_at, context):
    claims = extract_claims(text)             # LLM, strict JSON, cached
    for claim in claims:
        claim = normalize(claim)               # registry + embeddings
        cands = find_candidates(claim)         # same subject+predicate, else cosine > 0.82
        if not cands:
            insert(claim); log("INSERT"); continue
        for old in cands:
            rel = classify(claim, old)         # rules first, LLM only if ambiguous
            d = decide(claim, old, rel)
            apply(d); log_decision(d)
        recheck_dependents(changed_ids)
```

Decision rules, evaluated in order, first match wins:

1. `rel == SAME`: **REINFORCE**. Add provenance, raise confidence, reset decay clock.
2. Source trust below 0.25, or poison score 0.6 or higher: **QUARANTINE** to review queue.
3. `rel == DIFFERENT_CONTEXT`: **COEXIST**. Both kept, each scoped to its context.
4. `rel == REFINES`: **MODIFY**. New version created, old marked HISTORICAL, diff stored.
5. `rel == CONTRADICTS` and the new claim is older than the current one's `valid_from` (late arriving stale info): **REJECT** as current, store as HISTORICAL with the correct window.
6. `rel == CONTRADICTS`: compare scores.
   - `score_new = trust(source) * extraction_certainty + 0.10 if newer`
   - `score_old = effective_confidence(old)`
   - margin at least +0.15: **REPLACE** (close old `valid_to`, old becomes HISTORICAL)
   - margin at most -0.15: **REJECT**
   - otherwise: **QUARANTINE** for human review.

Every branch writes a decision with a one or two sentence reason generated from the actual scores (template based, LLM polish optional).

## 8. Confidence and trust math

**Effective confidence**

```
c_eff = c_base * 0.5 ** (age_days / half_life)      # skip decay if half_life is None
on reconfirmation: c_base = 1 - (1 - c_base) * (1 - 0.5 * trust)
```

**Source trust (Beta model)**

- Prior by source type, strength 4: official config or CI 0.9, human verified 0.7, agent generated 0.5, unverified web or chat 0.3.
- `trust = alpha / (alpha + beta)`.
- Outcome feedback: claim confirmed means `alpha += 1`. Claim later refuted means `beta += 2` (wrong facts cost more than right facts earn).
- When a human approves or rejects a quarantined claim, the source gets the same update.

## 9. Architecture

```
 React UI (Vite) <--REST + SSE--> FastAPI core <---> SQLite (claims, decisions, sources, queue)
                                    |   |
   MCP server + Python SDK ---------+   +--> NetworkX (in memory graph, rebuilt from SQLite)
                                    |
                                    +--> Embeddings (Sentence Transformers, local)
                                    +--> LLM (Gemini or OpenAI, JSON mode, cached)
 Benchmark runner (separate env) --> MemoryMesh API, mem0 OSS, plain vector RAG
```

SQLite is the source of truth. NetworkX is a derived view for traversal (dependencies, supersession chains), rebuilt on boot and updated on writes. Server Sent Events push every decision to the UI so the graph animates live.

## 10. Tech stack

**Frontend (as chosen)**

| Tech | Purpose |
| --- | --- |
| React + Vite + TypeScript | App and type safety |
| Tailwind CSS + shadcn/ui | Styling and components |
| React Flow (@xyflow/react) | Live memory graph |
| Motion | Node fade, glow, transitions |
| Recharts | Confidence curves and benchmark charts |
| GSAP (optional) | Intro and demo replay animation only |

**Frontend additions I recommend**

- **dagre** for automatic graph layout (React Flow has no layout engine).
- **Zustand** for UI state, **TanStack Query** for API data.
- **Zod** to validate API responses against the same schema as the backend.
- **JetBrains Mono** (or similar) so the whole thing feels like a dark intelligence dossier.

**Backend (as chosen) plus additions**

- Python 3.11+, FastAPI, Uvicorn, SQLite, NetworkX, Sentence Transformers (`all-MiniLM-L6-v2`), Gemini or OpenAI.
- **Pydantic v2** for every schema, including LLM output validation.
- **numpy** cosine search over claim embeddings. At hackathon scale it beats adding a vector DB.
- **Official MCP Python SDK (FastMCP)** for the MCP server.
- **LLM response cache** (hash of prompt to JSON on disk). This makes the demo deterministic and survives bad wifi or rate limits. It is the most important reliability trick in this plan.
- **Rule based fallback extractor** for a small set of demo sentence patterns if the API is down.
- **uv** for Python env, **pytest** for engine tests, **Docker Compose** optional for one command setup.
- Benchmark env is separate (own venv) so mem0 OSS dependencies never touch the core.

## 11. Data model (SQLite)

```sql
CREATE TABLE sources (
  id TEXT PRIMARY KEY, name TEXT, type TEXT,
  alpha REAL DEFAULT 2, beta REAL DEFAULT 1, created_at TEXT);

CREATE TABLE claims (
  id TEXT PRIMARY KEY,
  subject TEXT, predicate TEXT, object TEXT, scope_json TEXT,
  status TEXT,                       -- CURRENT|HISTORICAL|QUARANTINED|SCOPED|REJECTED
  confidence REAL, half_life_days REAL,
  valid_from TEXT, valid_to TEXT,
  source_id TEXT REFERENCES sources(id),
  raw_text TEXT, observed_at TEXT, last_confirmed_at TEXT,
  supersedes_id TEXT, embedding BLOB, version INTEGER DEFAULT 1);

CREATE TABLE claim_links (          -- dependency and relation edges
  from_id TEXT, to_id TEXT,
  kind TEXT,                        -- DEPENDS_ON|SUPERSEDES|CONTRADICTS|SCOPED_TO
  PRIMARY KEY (from_id, to_id, kind));

CREATE TABLE decisions (            -- the audit trail
  id TEXT PRIMARY KEY, created_at TEXT,
  action TEXT,                      -- INSERT|REINFORCE|REPLACE|MODIFY|COEXIST|REJECT|QUARANTINE
  conflict_type TEXT, new_claim_id TEXT, old_claim_id TEXT,
  score_new REAL, score_old REAL, margin REAL,
  reason TEXT, resolved_by TEXT);   -- 'engine' or 'human'

CREATE TABLE review_queue (
  id TEXT PRIMARY KEY, decision_id TEXT, kind TEXT,   -- CONFLICT|RECHECK|POISON
  status TEXT DEFAULT 'OPEN', suggested_action TEXT,
  resolution TEXT, resolved_at TEXT);

CREATE TABLE predicates (
  name TEXT PRIMARY KEY, cardinality TEXT, half_life_days REAL);
```

## 12. API and LLM contract

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/ingest` | Text + source in, decisions out |
| GET | `/query?q=&scope=&as_of=` | Answer + supporting claims + open conflicts |
| GET | `/graph?as_of=` | Nodes and edges for the UI |
| GET | `/claims/{id}/history` | Full supersession chain |
| GET | `/decisions` | Decision log with filters |
| GET | `/review` | Open queue items |
| POST | `/review/{id}/resolve` | Human approve, keep, or coexist |
| GET | `/sources` | Trust scores and history |
| POST | `/feedback` | Mark a claim confirmed or refuted (updates trust) |
| GET | `/stream` | SSE of live decisions |
| POST | `/demo/seed` and `/demo/reset` | Load or wipe the demo world |
| POST | `/bench/run` | Trigger benchmark, return results |

**LLM extraction schema (validated with Pydantic, retried once on failure)**

```json
{"claims": [{
  "subject": "server a", "predicate": "python_version", "object": "3.12",
  "scope": {"env": "prod"}, "valid_from": "2026-06-01",
  "negation": false, "certainty": 0.9 }]}
```

Classification prompt returns `{"relation": "SAME|REFINES|CONTRADICTS|DIFFERENT_CONTEXT|UNRELATED", "rationale": "..."}`. Temperature 0. All prompts live in `prompts/` and are cached.

## 13. Frontend spec

Visual direction: dark, monospace, dossier style, one accent color for CURRENT, muted for HISTORICAL, amber for QUARANTINED, red for REJECTED.

**Pages**

1. **Live Graph (home).** React Flow canvas, dagre layout. Custom node shows subject, predicate, object, confidence bar, source badge. New facts glow in (Motion). Replaced facts fade to HISTORICAL opacity and slide into a dimmed lane. Edges: SUPERSEDES (solid), DEPENDS\_ON (dashed), CONTRADICTS (red). SSE drives live updates. Left panel: ingest box with preset demo sentences. Right panel: the latest decision card with the reason.
2. **Time Travel.** A slider across the timeline. Dragging it re-renders the graph `as_of` that date. This is the showpiece interaction.
3. **Decision Log.** Table of every decision: action chip, conflict type, scores, reason, filter by action or source. Click to focus the graph.
4. **Review Queue.** Cards with old vs new side by side, scores, suggested action, three buttons. Resolving animates the card out and updates the graph.
5. **Sources and Trust.** Per source trust bar and a Recharts history line of trust over time.
6. **Confidence view.** Recharts decay curve for a selected claim with reconfirmation spikes.
7. **Benchmark.** Bar charts: stale answer rate, current truth accuracy, as\_of accuracy, poison resistance, per system. A table of failing examples for each baseline.
8. **Playground.** Ask a question and see MemoryMesh vs mem0 OSS vs vector RAG answers side by side, with stale answers highlighted red. Strong for judges.

GSAP is only for a 10 second intro and an auto replay button that runs the scripted demo.

## 14. Benchmark plan

**Dataset: ConflictBench-mini (we build and publish it).** About 120 scenarios in 6 categories, each with the facts in order, a question, and the correct answer:

1. Simple updates (A to B)
2. Chained updates (A to B to C)
3. Source disagreement (high vs low trust)
4. Context scoped facts (prod vs staging)
5. Late arriving stale info
6. Poisoning attempts Plus `as_of` questions for categories 1, 2 and 5.

**Systems compared:** MemoryMesh, mem0 OSS (add + search, default settings), plain vector RAG (embed everything, top k retrieve, LLM answers). Same LLM, same embeddings, same questions for all.

**Metrics:** current truth accuracy, stale answer rate, as\_of accuracy, decision accuracy (MemoryMesh only), poison resistance, p50 and p95 latency, LLM calls per ingest.

**Rules for credibility:** fix the dataset before tuning, run 3 times and report the mean, publish failures too, state clearly that it is a small self made benchmark. Do not claim mem0 is bad at things outside what we measured.

## 15. Demo script (3 minutes)

1. **Setup (20s).** Empty graph. "Agents forget, or worse, remember stale facts."
2. **Update (30s).** Ingest "Server A uses Python 3.10", then "Server A migrated to Python 3.12". 3.10 fades to historical, 3.12 glows. Decision card says REPLACE and why.
3. **Time travel (20s).** Drag the slider back to March. Graph shows 3.10. Ask "what did we run in March?" and get the right answer.
4. **Context (20s).** "Staging uses Postgres 14" vs "Prod uses Postgres 16". Decision: COEXIST, scoped.
5. **Dependency (20s).** Replace Python version, a dependent fact ("needs pip package X") flips to NEEDS\_RECHECK.
6. **Poisoning (30s).** Unknown source says "Server A uses Python 2.7". QUARANTINE, lands in review queue. Reject it, trust of that source drops.
7. **Benchmark (30s).** Side by side: vector RAG answers 3.10 (stale), mem0 OSS answers per its result, MemoryMesh answers 3.12. Show the numbers.
8. **Plug in (10s).** A coding agent calls the MCP server live.

## 16. 24 hour build plan

Assumes 1 to 3 people. Solo builders should cut P2 and part of P1 first.

| Hours | Work | Output |
| --- | --- | --- |
| 0 to 2 | Repo, uv, Vite app, schema, predicate registry, seed demo data, LLM cache | Skeleton runs end to end |
| 2 to 6 | Extraction, normalization, candidate search, deterministic conflict rules, decision engine (P0 rules), decision log | `/ingest` works with all 6 actions |
| 6 to 9 | Temporal validity, `as_of`, provenance, trust Beta model, confidence decay | `/query` and `/graph` correct |
| 9 to 13 | UI: Live Graph, ingest panel, decision card, SSE, Motion animations | Demo steps 1 to 4 visible |
| 13 to 16 | Review queue, time travel slider, dependency recheck, poisoning flow | Demo steps 5 to 6 visible |
| 16 to 19 | ConflictBench-mini, mem0 OSS and vector RAG baselines, runner, benchmark page | Real numbers |
| 19 to 21 | MCP server, Python SDK, Playground comparison page | Plug in demo works |
| 21 to 23 | Polish, README, architecture diagram, record backup demo video, GSAP intro | Submission ready |
| 23 to 24 | Full rehearsal x2, buffer, submit | Done |

**Cut line (drop in this order if behind):** GSAP, Sources trust chart, confidence curve page, Playground page, dependency recheck, MCP server (keep the SDK), source trust learning (keep static trust). **Never cut:** decision engine with reasons, temporal validity, time travel, review queue, benchmark.

## 17. Repo structure

```
memorymesh/
  backend/app/{api,engine,store,llm,mcp}/   prompts/   tests/
  frontend/src/{pages,components,graph,store,lib}/
  sdk/memorymesh/
  benchmarks/{data,runners,results}/        # own venv, mem0 lives only here
  docs/{architecture.md,demo-script.md}
  README.md  LICENSE  THIRD_PARTY.md
```

## 18. Attribution and licensing

- mem0 OSS is used only as a **benchmark baseline** inside `benchmarks/`. It is credited in the README and `THIRD_PARTY.md`.
- If any third party code is copied or forked (mem0, Graphiti or anything else), keep its LICENSE and NOTICE, mark what you changed, and state it in the submission form. Apache 2.0 requires this, and most hackathons ask for disclosure of third party code.
- List every library and model in `THIRD_PARTY.md`. Core engine code (decision rules, trust model, temporal logic) is written fresh.
- README section "What is new here" names the five wedge features from section 2.

## 19. Judging angle and likely questions

- **"How is this different from Zep or mem0?"** Zep tracks when facts change. We decide what to do when facts conflict, explain it, quarantine suspicious updates, and learn source trust. mem0 OSS has no fact supersession, and we show that with measured numbers.
- **"Why not just use a bigger context window?"** Context does not know which fact is current or trustworthy. It just holds both.
- **"Is the LLM making the decisions?"** No. Rules and scores decide. The LLM only extracts and classifies ambiguous relations, which keeps decisions auditable and cheap.
- **"Does it scale?"** Not claimed. SQLite plus numpy is for the demo. The store interface is swappable (Postgres, pgvector, Graphiti backend).
- **"What did you test?"** ConflictBench-mini, with failures published.

## 20. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| LLM extraction errors | Strict JSON schema, one retry, rule based fallback, cached demo prompts |
| API rate limit or wifi failure | Response cache, local embeddings, recorded backup demo video |
| Benchmark looks rigged | Freeze dataset first, publish failures, 3 runs, honest caveats |
| Too much scope | Priority tags and the cut line in section 16 |
| Graph UI gets messy | dagre layout, cap visible nodes, filter by subject |
| mem0 setup eats hours | Separate venv, time box to 2 hours, fall back to vector RAG baseline plus a documented mem0 run on a smaller subset |

## 21. Definition of done

- [ ] All 6 decision actions work and each writes a reason
- [ ] Time travel works in API and UI
- [ ] Review queue resolves and updates trust
- [ ] Poisoning demo quarantines correctly
- [ ] Benchmark runs with 3 systems and shows real numbers
- [ ] MCP server or SDK demo works
- [ ] README, architecture diagram, THIRD\_PARTY.md complete
- [ ] Backup demo video recorded
- [ ] Two full rehearsals under 3 minutes
