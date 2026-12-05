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
- **Rule based fallback extractor** that is generic and domain agnostic (not tailored to any demo sentence), used when the API is down.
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

## Appendix A: Coding agent prompt pack

How to use this: save the PRD above as `docs/PRD.md` in your repo. Paste the **Global context prompt** once at the start of each agent session. Then for every phase, paste the **Build prompt**, wait for it to finish, and paste the **Verify prompt** in a fresh message. If anything comes back PARTIAL, FAIL or UNVERIFIED, use the **Fix loop prompt** at the end, then verify again before moving on. Phases match the 24 hour plan in section 16.

Also run the **No hardcoding audit** (A1) after every phase and again before you submit. The global prompt carries the H1 to H10 rules that the audit checks.

### A0. Global context prompt (paste once per session)

```
You are building MemoryMesh, a conflict-aware long-term memory layer for AI agents, for a 24 hour hackathon (SpectoV National Hackathon SNH'26, AI track SNH-AI-03). The full PRD is in docs/PRD.md. Read all of it before doing anything and treat it as the source of truth. If something I ask conflicts with the PRD, tell me before acting.

Stack: backend Python 3.11, FastAPI, Pydantic v2, SQLite, NetworkX, numpy, Sentence Transformers (all-MiniLM-L6-v2), Gemini or OpenAI behind a thin provider interface. Frontend React + Vite + TypeScript, Tailwind, shadcn/ui, React Flow (@xyflow/react) with dagre layout, Motion, Recharts, Zustand, TanStack Query, Zod.

Working rules:
1. Work only on the phase I give you. Do not start later phases.
2. Decisions (REPLACE, MODIFY, COEXIST, REJECT, REINFORCE, QUARANTINE) are made by deterministic rules and scores in plain Python, exactly as in PRD section 7. The LLM only extracts claims and classifies ambiguous relations.
3. Every LLM call goes through one cached client (hash of prompt to JSON on disk) and has a generic, domain agnostic fallback that is not tailored to any demo sentence.
4. Never delete a claim. History is kept through status and valid_to.
5. Every memory change writes a row in the decisions table with a human readable reason built from the real scores.
6. Do not copy code from mem0, Graphiti or any other project. Any third party library you add goes into THIRD_PARTY.md.
7. Keep functions small and typed. Write pytest tests for engine logic as you go.
8. No fake, mocked or hardcoded data, results, answers or thresholds anywhere. The NO HARDCODING RULES at the end of this prompt apply to everything you write. The UI must call the real API.
9. Never use em dashes in UI text, docs or comments.
10. Commit at the end of each phase with the message: phase N: <summary>.
11. When finished, report: what you built, what you skipped and why, the exact commands to run and test it. Never claim something works unless you ran it and saw it pass.

NO HARDCODING RULES (strict, they override convenience):
H1. Behavior comes from logic and data, never from special cases. No if statements, dictionaries or branches that name a demo entity, sentence, claim value, server, version or expected answer. If removing the demo world from the repo would break the engine, it is hardcoded.
H2. Every number that affects behavior (similarity thresholds, decision margins, recency bonus, half lives, trust priors and prior strength, feedback weights, poison weights and cutoffs, retrieval status weights, top k, timeouts, retry counts, ports) lives in one config layer (YAML plus .env loaded into a typed Settings object) with a documented default and a comment. Code reads them from Settings, never from literals.
H3. The predicate registry, source type priors, enum lists, labels and status colors live in config or in one shared schema. The frontend gets enums, labels, thresholds and the registry from GET /meta instead of duplicating them. Unknown predicates found in text are handled dynamically (cardinality and volatility proposed by the LLM, validated, stored, editable), never rejected or special cased.
H4. All prompts live in backend/prompts/ as files. Model names and providers come from config. No prompt strings inside code.
H5. All demo and seed content lives in data files (backend/data/*.json) and goes through the exact same ingest pipeline as any user input. There is no demo only code path, no special casing of a demo source, and no precomputed decisions or answers.
H6. Answers, decisions, scores, confidences, trust values, timelines, graphs, charts and benchmark numbers are always computed from stored data at request time. Never return literal results, never fabricate a placeholder number, never keep a lookup table of expected outputs. The UI renders what the API returns and nothing else, and shows an empty state when there is no data.
H7. Expected values for tests and benchmark labels live only in test files and benchmark data files, never in application code. The engine must never read the benchmark dataset or test fixtures.
H8. No secrets, API keys, absolute paths, URLs, ports or model names in code. Use environment variables and provide .env.example.
H9. The LLM cache stores only real provider responses keyed by prompt hash, with provider, model and timestamp. Never hand write cache entries. Offline mode replays real recorded responses and says so in the UI.
H10. If a literal must stay (a protocol constant, a unit, a column name), explain why in a short comment. In your phase report, list every literal you left in application code and justify it. Before finishing, search the repo for demo entity names, magic numbers and string comparisons against status or action values outside the shared enums, and fix what you find.

Reply with a 5 line summary of your understanding of the project and wait for the phase prompt.
```

### A1. No hardcoding audit (run after every phase and again before submission)

```
Audit the whole MemoryMesh repo for hardcoding against the NO HARDCODING RULES (H1 to H10) in the global prompt. Do not change code in this step.

Run real searches and tests, then mark each item PASS, PARTIAL, FAIL or UNVERIFIED with evidence (file path, line, command output).

1. Demo removal test: temporarily move backend/data/demo_world.json and the benchmark data out of the repo, start the backend, and ingest three brand new sentences about entities that appear nowhere in the repo (invent a different domain, for example library books or hospital rooms). Show the decisions produced. The engine must behave the same way.
2. Grep application code (not tests, not data files) for demo entity names and values (server a, python, 3.10, 3.12, postgres, staging, prod, billing) and for every token in demo_world.json. List all hits.
3. Magic numbers: grep backend/app and frontend/src for numeric literals used in comparisons, scoring or weighting (thresholds, margins, half lives, weights, priors, top k, timeouts). List each with file and line and say whether it comes from Settings or engine.yaml.
4. String literals compared against action, status, conflict type or predicate values outside the shared enums or config. List all.
5. Prompts: confirm no prompt text is embedded in code and every prompt is a file in backend/prompts/. Confirm model names and providers come from config.
6. Config and /meta: show engine.yaml and the GET /meta output. Prove the frontend reads enums, labels, registry and thresholds from it by changing a value in config and showing that both the engine and the UI change with no code edit.
7. Results are computed: confirm no endpoint, component or chart returns or renders literal results, placeholder numbers or lookup tables of expected outputs. Show the path for answers, confidences, trust values, graph data, charts and benchmark numbers from storage to screen.
8. Demo only paths: search for branches that special case demo sources, demo flags or demo timers. List all.
9. Test and benchmark isolation: expected values live only in tests and benchmark data. Confirm the engine never imports or reads them.
10. Cache honesty: confirm every LLM cache entry holds a real provider response record (provider, model, timestamp) and none were hand written. Show how you checked.
11. Secrets and environment: scan for API keys, absolute paths, URLs, ports and model names in code.
12. Fallback extractor: run it on 5 sentences that are not in the demo world and show the output, including failures.

End with: a results table, every hardcoded item found (file, line, what should replace it), ordered by how badly it could embarrass us in a demo, and the single command to re-run this audit. Then stop and wait.
```

### Phase 0. Setup and skeleton (hours 0 to 2)

**Build prompt**

```
PHASE 0: Setup and skeleton. Goal: both apps boot, the schema exists, LLM and embedding plumbing works, and demo data is ready.

1. Create the repo structure from PRD section 17: backend/app/{api,engine,store,llm,mcp}, backend/prompts, backend/tests, frontend, sdk/memorymesh, benchmarks/{data,runners,results}, docs. Make sure docs/PRD.md exists.
2. Backend: uv project, Python 3.11, FastAPI, Uvicorn, Pydantic v2, numpy, networkx, sentence-transformers, pytest, python-dotenv. A Settings class reading .env: LLM_PROVIDER (gemini, openai or none), API key, DB_PATH, CACHE_DIR. Provide .env.example.
3. SQLite store: create all tables from PRD section 11 on startup. Build a small typed repository layer (no ORM) for claims, sources, decisions, review_queue, claim_links and predicates. All timestamps are UTC ISO strings.
4. The predicate registry and source type priors are loaded from config files (backend/config/predicates.yaml and backend/config/source_types.yaml), never defined in code. Create editable starter files using the example values in PRD sections 5 and 8, a typed loader that validates them, and an import that fills the SQLite predicates table from them. Unknown predicates found at runtime are added dynamically in Phase 1.
5. LLM client: a provider interface with complete_json(prompt, schema). Implement Gemini and OpenAI providers, a disk cache keyed by hash of provider + model + prompt, temperature 0, one retry on invalid JSON, and a NullProvider that raises a typed error so the rule based fallback path is used.
6. Embedding service: load all-MiniLM-L6-v2 once, embed(text) returns float32 numpy, helpers to pack and unpack to BLOB, and a cosine function.
7. GET /health and CORS for the Vite dev origin.
8. Create backend/data/demo_world.json (later prompts call it demo_world) holding the events of the demo script in PRD section 15 as plain data: an ordered list of {source, source_type, observed_at, text, depends_on?}. Include the poisoning attempt and the dependency fact. It contains inputs only, never expected actions or answers. A generic seeder feeds it through the normal ingest pipeline exactly like user input.
9. Frontend: Vite + React + TypeScript, Tailwind, shadcn/ui initialised, and install @xyflow/react, dagre, motion, recharts, zustand, @tanstack/react-query, zod. Dark dossier theme using CSS variables and a monospace font, with colors for CURRENT, HISTORICAL, QUARANTINED, REJECTED. An app shell with sidebar navigation for the 8 pages in PRD section 13 (placeholder pages are fine). A typed API client that calls /health and shows backend status in the footer.
10. A config layer: backend/config/engine.yaml holding every tunable from PRD sections 7 and 8 (candidate similarity threshold, decision margins, recency bonus, retrieval status weights, trust prior strength, feedback increments, poison weights and cutoffs, top k) loaded into the typed Settings object with documented defaults. Add GET /meta returning the enums, the predicate registry and these settings so the frontend never duplicates them.
11. A Makefile with dev-backend, dev-frontend, test, seed.

Definition of done: make dev-backend and make dev-frontend both run, the UI shows backend status OK, tables and seeded predicates exist, pytest runs (at least tests for the cache and cosine helper), and everything is committed.
```

**Verify prompt**

```
Audit PHASE 0 of MemoryMesh against docs/PRD.md. Do not change any code in this step.

For each item below, actually run the command or test, then mark PASS, PARTIAL, FAIL or UNVERIFIED with evidence (file path and line, or the real command output). Do not guess. If you cannot verify something, say what is missing.

1. Repo structure matches PRD section 17 and docs/PRD.md exists.
2. Backend starts and GET /health returns ok.
3. All tables from PRD section 11 exist (list them from sqlite).
4. Predicate registry is seeded with cardinality and half life; source type priors exist.
5. LLM client: call the same prompt twice and show that the second call is served from the disk cache. Show that NullProvider raises the typed error. Show that invalid JSON triggers exactly one retry.
6. Embedding service returns a vector of the right size and cosine similarity of near duplicate sentences is clearly higher than unrelated ones (show numbers).
7. backend/data/demo_world.json contains every event of the PRD section 15 demo script, including the poisoning attempt, and holds inputs only (no expected actions or answers). Also show that engine.yaml holds every tunable, GET /meta returns them, and the predicates and source priors load from the YAML files.
8. Frontend builds with no TypeScript errors (npm run build) and the footer reflects real backend status.
9. pytest passes. Show the output.
10. THIRD_PARTY.md exists and lists the libraries added so far.

End with: a results table, gaps ordered by impact on the demo, a rough fix effort for each, and the single command I can run to re-check. Then stop and wait for my go ahead.
```

### Phase 1. Engine core (hours 2 to 6)

**Build prompt**

```
PHASE 1: Engine core. Goal: POST /ingest turns text into claims and applies one of the decision actions with a stored reason. Follow PRD sections 5, 6 (F1 to F3) and 7 exactly.

1. Pydantic models: Claim, ExtractedClaim, Decision, ConflictType, Action, Status. Enums match the PRD.
2. Extraction: prompts/extract_claims.txt plus extract_claims(text, context) that calls the cached LLM client and validates the JSON schema from PRD section 12. Also a generic, domain agnostic fallback extractor (simple subject, verb, object patterns that work for any sentence) used when the provider is none or the call fails. It must not be tailored to the demo_world sentences, its tests must use sentences that are NOT in the demo world, and when it cannot extract anything it reports that clearly instead of guessing.
3. Normalization: resolve subject and predicate to canonical names using an alias table plus embedding similarity against known entities (threshold configurable). "srv-a", "Server A" and "server a" must resolve to one entity. Map predicates to the registry; when a predicate is unknown, have the LLM propose its cardinality and volatility (prompt file in prompts/), validate it, store it in the registry marked as auto added, and carry on.
4. Candidate search: same subject and predicate first, then cosine above 0.82 on claim embeddings. Return candidates with similarity.
5. classify(new, old) returning SAME, REFINES, CONTRADICTS, DIFFERENT_CONTEXT or UNRELATED. Deterministic rules first: identical object means SAME; ONE cardinality with a different object and same scope means CONTRADICTS; different scope values means DIFFERENT_CONTEXT; object that extends the old one (3.12 then 3.12.4) means REFINES; MANY cardinality only conflicts on explicit negation. Call the LLM (prompts/classify_relation.txt) only for ambiguous cases.
6. decide() implementing the ordered rules in PRD section 7 including late arriving stale info (new observed_at older than current valid_from). Include the score formulas: score_new = trust * certainty + recency bonus if newer; score_old = effective confidence; replace and reject margins. The recency bonus, the margins and the candidate similarity threshold all come from engine.yaml (PRD defaults 0.10, 0.15 and 0.82), never literals. For this phase use a simple source trust lookup from source type priors; the Beta model comes in Phase 2.
7. apply(): INSERT, REINFORCE, REPLACE (close old valid_to, old becomes HISTORICAL, add SUPERSEDES link), MODIFY (new version, old HISTORICAL, store a diff), COEXIST (both SCOPED), REJECT (store as REJECTED or HISTORICAL for late arrivals), QUARANTINE (status QUARANTINED plus a review_queue row). Everything in one SQLite transaction.
8. Every apply() writes a decisions row with action, conflict_type, scores, margin and a template based human readable reason that quotes the real numbers.
9. Endpoints: POST /ingest (text, source_id, source_type, observed_at, context) returning the list of decisions, and GET /decisions with filters for action and source.
10. Tests: one pytest per action (INSERT, REINFORCE, REPLACE, MODIFY, COEXIST, REJECT, QUARANTINE), one for late arriving stale info, one for MANY cardinality not conflicting by value, one for entity alias resolution, and one that runs the whole demo_world event list and asserts the expected action for each event.

Definition of done: pytest passes, and I can curl /ingest with the first three demo events and see INSERT, then REPLACE with a reason, and the old claim is HISTORICAL with valid_to set.
```

**Verify prompt**

```
Audit PHASE 1 of MemoryMesh against docs/PRD.md sections 5 to 7. Do not change any code in this step.

Run real commands and mark each item PASS, PARTIAL, FAIL or UNVERIFIED with evidence (command output or file and line).

1. Extraction: run 10 varied sentences through extract_claims (with the LLM and with the fallback). Report how many produced the correct subject, predicate and object.
2. Alias resolution: "srv-a", "Server A", "server a" resolve to the same entity.
3. For each action, show a real ingest that triggers it and the resulting decision row: INSERT, REINFORCE, REPLACE, MODIFY, COEXIST, REJECT, QUARANTINE.
4. REPLACE closes the old claim valid_to, sets it HISTORICAL, and adds a SUPERSEDES link.
5. Late arriving stale info does not become CURRENT.
6. MANY cardinality predicates do not conflict by value.
7. The decide() rules run in the exact order of PRD section 7 (show the code path) and the margin thresholds come from engine.yaml (defaults +0.15 and -0.15), not literals.
8. The LLM is only called for ambiguous classification and extraction, never for the final decision. Show where.
9. Every apply() is atomic and writes a decision with a reason containing real scores. Show 3 reasons.
10. Run the full demo_world events through /ingest and show the action each one produced next to the expected action.
11. pytest passes (show output) and no claim is ever deleted (grep for DELETE statements on claims).

End with: a results table, gaps ordered by impact on the demo, rough fix effort for each, and the single re-check command. Then stop and wait.
```

### Phase 2. Time, trust and retrieval (hours 6 to 9)

**Build prompt**

```
PHASE 2: Temporal validity, provenance, trust, confidence decay, retrieval and the read APIs. Follow PRD sections 6 (F4, F5, F6, F9), 8 and 12.

1. Temporal: valid_from and valid_to are set correctly on every action. Implement as_of(date) filtering that returns the claims believed valid on that date. A claim with valid_from <= date and (valid_to is null or valid_to > date) is valid.
2. Provenance: every claim stores source_id, observed_at, raw_text. GET /sources lists sources with type, trust, alpha, beta and number of claims.
3. Beta trust model per PRD section 8: priors from source type with strength 4, trust = alpha / (alpha + beta). POST /feedback with {claim_id, outcome: confirmed|refuted} updates the claim source (feedback increments read from engine.yaml, defaults confirmed alpha += 1 and refuted beta += 2) and, on refuted, also records an event. Replace the Phase 1 static trust lookup with the Beta trust everywhere in decide().
4. Confidence: effective_confidence(claim, now) with half life decay by predicate volatility and no decay when half_life is null. REINFORCE and confirmations apply the reconfirmation formula and reset last_confirmed_at. Make now injectable so tests can fast forward time.
5. Retrieval: GET /query?q=&scope=&as_of=. Rank by cosine similarity * status weight (weights read from engine.yaml, defaults CURRENT 1.0, SCOPED 0.9, HISTORICAL 0.3 unless as_of is set, QUARANTINED 0.1) * effective confidence. For "now" questions HISTORICAL and QUARANTINED claims must never outrank CURRENT ones. Return {answer, supporting_claims, open_conflicts}. The answer is generated by the LLM from the supporting claims only (prompt must forbid outside knowledge), with a template fallback.
6. GET /graph?as_of= returning nodes (claims with status, confidence, source) and edges (SUPERSEDES, DEPENDS_ON, CONTRADICTS, SCOPED_TO) built from NetworkX derived from SQLite.
7. GET /claims/{id}/history returning the full supersession chain in order.
8. GET /stream (Server Sent Events) pushing every new decision as JSON the moment it is written.
9. POST /demo/seed (loads demo_world, calls ingest for each event) and POST /demo/reset (wipes claims, decisions, queue, resets source trust).
10. Tests: time travel returns 3.10 for a March date and 3.12 now; decay math with a fast forwarded clock; reconfirmation resets decay; trust drops after a refuted outcome and a later conflicting claim from that source now loses; HISTORICAL never outranks CURRENT for now queries; SSE emits an event on ingest.

Definition of done: with the demo world seeded, /query "what Python does Server A use" returns 3.12, the same query with as_of in March returns 3.10, and /sources shows trust values that changed after a /feedback call.
```

**Verify prompt**

```
Audit PHASE 2 of MemoryMesh against docs/PRD.md sections 6 (F4, F5, F6, F9), 8 and 12. Do not change code in this step.

Run real commands, then mark PASS, PARTIAL, FAIL or UNVERIFIED with evidence.

1. Seed the demo world, then show /query for the current Python version of Server A (expect 3.12) and the same query with as_of in March (expect 3.10). Show the raw responses.
2. valid_from and valid_to are correct for every claim after seeding (print a table).
3. Trust: show alpha, beta and trust for a source, call /feedback with refuted, show the new values (beta increased by 2). Then show that a later conflicting claim from that source now loses or is quarantined where it previously won.
4. Decay: with a fast forwarded clock show effective confidence at 0, 1 and 2 half lives, and no decay for a null half life predicate. Show reconfirmation resetting the decay.
5. Retrieval: prove HISTORICAL and QUARANTINED claims never outrank CURRENT for a now query. Show the ranked list with scores.
6. The answer generation prompt uses only supporting claims and there is a template fallback when the provider is none.
7. /graph returns the right node statuses and all four edge kinds for the seeded world, and /graph?as_of= differs correctly from the current graph.
8. /claims/{id}/history returns the whole supersession chain in order.
9. /stream delivers an SSE event within 1 second of an ingest (show timing).
10. /demo/seed and /demo/reset both work and reset is complete.
11. pytest passes (show output).

End with: results table, gaps by demo impact, rough fix effort, and the single re-check command. Then stop and wait.
```

### Phase 3. Live graph UI (hours 9 to 13)

**Build prompt**

```
PHASE 3: Frontend core. Goal: the Live Graph page works against the real API and demo steps 1, 2 and 4 of PRD section 15 are visible. Follow PRD section 13.

1. State and data: Zustand store for UI state (selected claim, as_of, filters). TanStack Query for REST calls. Zod schemas for every API response, validated at the boundary. One SSE hook (useDecisionStream) that pushes new decisions into the store and invalidates the graph query.
2. Live Graph page: React Flow canvas with dagre layout (left to right), re-laid out smoothly when nodes are added. Custom ClaimNode showing subject, predicate, object, a confidence bar, a source badge with trust, and a status chip. Colors by status from the theme: CURRENT accent, HISTORICAL muted, SCOPED teal, QUARANTINED amber, REJECTED red.
3. Animation with Motion: a new claim glows in; a replaced claim fades to HISTORICAL opacity and moves into a dimmed lane; a COEXIST pair shows a scope tag on each node. Animations must be triggered by real SSE decisions, not timers.
4. Edges: SUPERSEDES solid, DEPENDS_ON dashed, CONTRADICTS red, SCOPED_TO dotted. A small legend.
5. Left panel: an ingest box (text, source picker with type, observed_at) with one click preset buttons built from demo_world events, plus Seed Demo and Reset buttons wired to /demo/seed and /demo/reset.
6. Right panel: a Decision Card for the latest decision showing the action chip, conflict type, both scores, margin and the written reason. Clicking any node shows that claim details, provenance and history chain.
7. Decision Log page: a table of all decisions with action chips, filters by action and source, click a row to focus the node on the graph.
8. Quality: loading skeletons, empty state with a hint to seed the demo, error toasts, keyboard accessible controls, no console errors, responsive down to a laptop width. Dark dossier look with monospace type. No em dashes in UI copy. Enums, status and action labels, the predicate registry and every threshold shown in the UI come from GET /meta and never exist as literals in components. The preset buttons are generated from demo_world.json through the API (add GET /demo/events if needed).

Definition of done: pressing the preset buttons for Server A 3.10 then 3.12 shows 3.10 fading to HISTORICAL and 3.12 glowing, and the Decision Card says REPLACE with the real reason. Postgres staging vs prod shows COEXIST.
```

**Verify prompt**

```
Audit PHASE 3 of MemoryMesh against docs/PRD.md section 13 and demo steps 1, 2 and 4. Do not change code in this step.

Use a Playwright script or the browser tooling you have to verify real behavior, and attach evidence (screenshots saved under docs/evidence/phase3/ and command output). Mark each item PASS, PARTIAL, FAIL or UNVERIFIED.

1. npm run build passes with zero TypeScript errors and zero lint errors.
2. The UI uses the real API only. Grep for mock data, hard coded claims or fake timers driving animations and report any.
3. Zod schemas exist for every API response and a malformed response shows an error toast instead of crashing.
4. Press Reset, then the presets for Server A 3.10 and 3.12. Screenshot before and after. Confirm 3.10 becomes HISTORICAL (dimmed) and 3.12 is CURRENT, and the Decision Card shows REPLACE with a reason containing real scores.
5. Press the Postgres staging and prod presets and confirm a COEXIST with scope tags on both nodes.
6. Animations are triggered by SSE events (show the code path) and the graph does not fully remount on each event.
7. All four edge styles render and the legend is correct.
8. Clicking a node shows provenance and the history chain.
9. Decision Log filters by action and source and row click focuses the node.
10. Loading, empty and error states exist. Browser console has no errors during the flow (show the log).

End with: results table, gaps by demo impact, rough fix effort, re-check command. Then stop and wait.
```

### Phase 4. Review queue, time travel, dependencies, poisoning (hours 13 to 16)

**Build prompt**

```
PHASE 4: Human in the loop and the showpiece features. Demo steps 3, 5 and 6 of PRD section 15 must work end to end. Follow PRD section 6 (F7, F8, F10).

Backend:
1. Review queue: GET /review (open items with both claims, scores, suggested action, kind CONFLICT, RECHECK or POISON) and POST /review/{id}/resolve with {resolution: approve_new|keep_old|coexist}. Resolution applies the matching action through the same apply() path, writes a decision with resolved_by = human, and updates source trust (approve_new on a quarantined claim gives its source alpha += 1; keep_old gives its source beta += 2).
2. Dependencies: support claims with DEPENDS_ON links (extracted by the LLM when text says a fact needs another, plus an explicit depends_on field on /ingest). When a parent claim is replaced or modified, set dependents to NEEDS_RECHECK (status flag), create a RECHECK review item that names the parent change as the reason, and emit an SSE event.
3. Poison scoring: poison_score in 0..1 from these signals (every cutoff comes from engine.yaml, defaults in brackets): source trust below a cutoff [0.4], source type unverified, the claim would overwrite a CURRENT claim with effective confidence above a cutoff [0.7], large semantic distance between old and new objects, and the source being new (few claims). Combine with documented weights in one function. A score at or above the poison threshold from engine.yaml (default 0.6) quarantines with kind POISON. Put the weights in config and explain them in a docstring.
4. Add GET /claims/{id}/confidence-curve returning points for the decay curve including reconfirmation events.

Frontend:
5. Review Queue page: cards showing old vs new side by side, scores, the reason, suggested action, and three buttons. Resolving animates the card out, updates the graph and shows the trust change in a toast.
6. Time Travel: a slider component under the graph spanning the first to last observed_at. Dragging it calls /graph?as_of= and re-renders with smooth transitions. Show the selected date, and a Back to now button. Add a quick ask box that runs /query with the same as_of.
7. NEEDS_RECHECK nodes get a visible badge and link to their review item.
8. Sources and Trust page: per source trust bar, alpha and beta, and a Recharts line of trust over time (store trust history rows on each update).
9. Confidence view: Recharts decay curve for a selected claim.

Tests: poisoning from a low trust source is quarantined; resolving keep_old lowers that source trust and a repeat attempt from it is quarantined again; replacing a parent creates RECHECK items for exactly its dependents; time travel slider data matches /graph?as_of.

Definition of done: demo steps 3 (time travel), 5 (dependency recheck) and 6 (poisoning, quarantine, reject, trust drop) all work in the browser.
```

**Verify prompt**

```
Audit PHASE 4 of MemoryMesh against docs/PRD.md sections 6 (F7, F8, F10) and demo steps 3, 5 and 6. Do not change code in this step.

Use a Playwright script and API calls to verify real behavior. Save screenshots and logs under docs/evidence/phase4/. Mark each PASS, PARTIAL, FAIL or UNVERIFIED with evidence.

1. Poisoning: from the demo world, ingest the fake update from the unknown source. Show it is QUARANTINED with kind POISON, show the poison_score and the signals that contributed, and show the review queue item.
2. Resolve it with keep_old. Show the source beta increased by 2, trust dropped, and that a repeat attempt from the same source is quarantined again with a higher poison_score.
3. Resolve a different CONFLICT item with approve_new and show alpha increased and the graph updated.
4. Dependency: replace the Python version and show exactly the dependent claims flip to NEEDS_RECHECK, a RECHECK item exists naming the parent change, and unrelated claims are untouched.
5. Time travel: drag the slider to a March date in the browser, screenshot the graph, and confirm it matches GET /graph?as_of= (diff the node ids and statuses). Confirm Back to now restores the current graph.
6. The quick ask box returns 3.10 for the March date and 3.12 for now.
7. Resolution always goes through apply() and writes a decision with resolved_by = human (show the rows).
8. Sources page and Confidence view render real data, and the trust history chart has a point for each update you made.
9. pytest and npm run build pass (show output). No console errors in the browser during the flow.

End with: results table, gaps by demo impact, rough fix effort, re-check command. Then stop and wait.
```

### Phase 5. Benchmark (hours 16 to 19)

**Build prompt**

```
PHASE 5: Benchmark. Build ConflictBench-mini and compare MemoryMesh, mem0 OSS and plain vector RAG honestly. Follow PRD section 14. Credibility matters more than flattering numbers.

1. Dataset in benchmarks/data/conflictbench_mini.json. About 120 scenarios across 6 categories: simple updates, chained updates (A to B to C), source disagreement, context scoped facts, late arriving stale info, poisoning attempts. Each scenario has: id, category, ordered events (text, source, source_type, observed_at), questions (text, as_of or null, scope or null, expected_answer, accepted_aliases), and a label for the expected decision at each event (MemoryMesh only). Use varied entities (servers, services, teams, repos, versions, owners), not only Python versions. Write a validator script and generate scenarios with a seeded script plus hand written edge cases, then review them. FREEZE the dataset (commit it, record its hash in the results) before tuning anything.
2. Runners in benchmarks/runners/, each exposing the same interface: reset(), ingest(event), answer(question). (a) MemoryMesh via its HTTP API. (b) Plain vector RAG: embed every event text, top k retrieval, the same LLM answers. (c) mem0 OSS: add the events and search then answer, using the default documented configuration and the same LLM and embeddings where the library allows it. Put mem0 in its own virtualenv under benchmarks/ (own requirements file) so it never touches the core backend. Time box mem0 setup to 2 hours. If it cannot run, say so in the results, run it on a smaller subset if possible, and never invent its numbers.
3. Scoring script: current truth accuracy, stale answer rate (answer equals a superseded value), as_of accuracy, decision accuracy (MemoryMesh only), poison resistance, p50 and p95 latency, LLM calls per ingest. Answer matching is by normalized string or accepted aliases, with an LLM judge only as a documented fallback, and report how often it was used.
4. Run each system 3 times and report mean and standard deviation. Save raw outputs and per question results to benchmarks/results/ as JSON plus a markdown summary that lists failure examples for every system, including MemoryMesh.
5. Backend: POST /bench/run (async job with status) and GET /bench/results reading the saved results.
6. Frontend Benchmark page: Recharts bar charts for the key metrics per system, a per category breakdown, a table of failing examples per system with the question, expected answer and each system answer (stale answers highlighted red), the dataset hash and the caveat text that this is a small self made benchmark.

Definition of done: one command (make bench) runs everything and regenerates the results, and the Benchmark page shows real numbers from the latest run.
```

**Verify prompt**

```
Audit PHASE 5 of MemoryMesh against docs/PRD.md section 14. Do not change code in this step. Be strict, a benchmark that cannot be trusted is worse than none.

Mark each PASS, PARTIAL, FAIL or UNVERIFIED with evidence (command output, file paths).

1. The dataset has about 120 scenarios across all 6 categories. Print counts per category and the number of as_of questions. The validator passes.
2. Dataset integrity: show the committed hash, and show that the hash in the latest results file matches it (proving the data was frozen before the final run).
3. All 3 systems implement the same interface and receive identical events and questions. Show the code that guarantees this.
4. mem0 OSS really ran in its own virtualenv. Show its version, the configuration used and a sample of raw outputs. If it did not fully run, state exactly what was and was not measured. Flag any number that was estimated or invented (there must be none).
5. Same LLM and same embeddings across systems where possible. List any differences and why.
6. Answer matching: show the rules, and report how many answers needed the LLM judge fallback.
7. Show 3 runs per system with mean and standard deviation for every metric.
8. Show at least 3 failure examples for each system including MemoryMesh. Do any of MemoryMesh own failures expose a bug rather than a limitation? List them.
9. Check for data leakage: the engine and prompts do not contain scenario specific logic or expected answers from the dataset (grep and report).
10. make bench regenerates results from scratch. /bench/results and the Benchmark page show exactly the numbers in the results file (compare them).

End with: results table, gaps ordered by credibility risk, rough fix effort, re-check command. Then stop and wait.
```

### Phase 6. MCP server, SDK and Playground (hours 19 to 21)

**Build prompt**

```
PHASE 6: Make MemoryMesh pluggable. Follow PRD section 6 (F11) and section 13 (Playground).

1. MCP server in backend/app/mcp/ using the official MCP Python SDK (FastMCP). Tools: memory_add(text, source, source_type, observed_at?, scope?), memory_query(question, scope?, as_of?), memory_history(subject, predicate), memory_conflicts() for open review items, memory_resolve(item_id, resolution). Each tool returns compact JSON that a coding agent can read, including the decision action and reason for memory_add. Support stdio transport, and document the config snippet for Claude Desktop and Claude Code style clients in the README.
2. Python SDK in sdk/memorymesh/ (pip installable, httpx based). Class Mesh(base_url) with add(), ask(), history(), conflicts(), resolve(). ask(question, as_of=None, scope=None) returns an object with answer, supporting claims and confidence. Include type hints, docstrings, a README with the 5 line example from PRD section 6 and 3 tests that run against a live test server.
3. Playground page in the frontend: one question box, three answer columns (MemoryMesh, mem0 OSS, plain vector RAG) populated from the benchmark runners through a new endpoint POST /bench/playground. Stale answers are highlighted red with the superseded value named. Include a scenario picker using real benchmark scenarios and an as_of control. Show latency per column.
4. Add an Agent Demo script in docs/agent_demo.md (and a tiny runnable script) that shows a coding agent calling memory_add and memory_query through MCP during a live demo.

Definition of done: an MCP client can call all 5 tools against a running backend, the SDK 5 line example works as written, and the Playground shows a real stale answer from a baseline next to a correct MemoryMesh answer.
```

**Verify prompt**

```
Audit PHASE 6 of MemoryMesh against docs/PRD.md section 6 (F11) and section 13. Do not change code in this step.

Run real commands and mark PASS, PARTIAL, FAIL or UNVERIFIED with evidence.

1. Start the MCP server and list its tools. Call each of the 5 tools through an MCP client (write a tiny client script if needed) and show real inputs and outputs, including a memory_add that returns the decision action and reason.
2. The documented MCP config snippet is correct: follow the README steps from scratch in a clean shell and report whether it works.
3. The SDK installs with pip into a fresh venv and the exact 5 line example from the PRD runs and returns the expected answers, including the as_of query. Show output.
4. SDK tests pass against a live test server (show output).
5. Playground: take a real scenario, run all three systems and show the three answers, latency, and that a stale baseline answer is highlighted. Confirm the numbers come from real runs, not hard coded.
6. The agent demo script runs end to end.
7. Failure behavior: stop the backend and show that the SDK and MCP tools return clear errors rather than hanging (time them).
8. npm run build and pytest still pass. No regressions in earlier phase tests (run the full suite).

End with: results table, gaps by demo impact, rough fix effort, re-check command. Then stop and wait.
```

### Phase 7. Polish, docs and demo readiness (hours 21 to 23)

**Build prompt**

```
PHASE 7: Polish and submission readiness. Do not add new features. Follow PRD sections 15, 16, 18 and 21.

1. README.md: one line pitch, a GIF or screenshot of the graph, the five wedge features from PRD section 2 under a heading What is new here, quickstart (3 commands), architecture diagram (Mermaid, matching PRD section 9), the benchmark results table with the honest caveat, MCP and SDK usage, and a Credits section that thanks and links mem0 (benchmark baseline), Graphiti and Zep (inspiration), and every major library.
2. THIRD_PARTY.md complete with name, version, license and how it is used. LICENSE file for our code. Confirm no third party source code is copied into the repo without its license and notice, and report anything you find.
3. docs/architecture.md and docs/demo-script.md (the 3 minute script from PRD section 15 with exact clicks, exact sentences to ingest, and what to say).
4. One click Demo mode in the UI: a Run Demo button that plays the scripted scenario step by step with captions (real API calls, real SSE events, short pauses). Optional GSAP intro animation of about 10 seconds that can be skipped.
5. Reliability: pre warm the LLM cache by running the real demo and the Playground scenarios once with the real provider, so the cache holds only genuine recorded responses (never hand written) and the demo works with no internet. Add an offline mode flag that uses cache plus the rule based fallback. Show a small indicator in the UI when running offline.
6. A smoke test script (scripts/smoke.sh or a Playwright test) that resets, runs the whole demo world and asserts the expected action sequence from PRD section 15.
7. UI polish: consistent spacing, favicon, page titles, responsive at laptop and projector resolutions (1366x768 and 1920x1080), accessible contrast, no console warnings, and a visible Reset button.
8. Performance: the first graph paint under 1 second for the demo world, ingest p95 under 4 seconds with a warm cache.
9. Prepare a recording checklist in docs/recording.md for the backup demo video (resolution, order of clicks, voiceover points).

Definition of done: a clean clone follows the README and gets a working demo in under 10 minutes, the smoke test passes, and offline mode works.
```

**Verify prompt**

```
Audit PHASE 7 of MemoryMesh against docs/PRD.md sections 15, 16, 18 and 21. Do not change code in this step.

Mark each PASS, PARTIAL, FAIL or UNVERIFIED with evidence. Save logs under docs/evidence/phase7/.

1. Clone the repo into a fresh temp directory and follow the README quickstart exactly. Report every place it fails or is unclear and the time it took.
2. README contains all required parts: pitch, screenshot, What is new here, quickstart, Mermaid architecture, honest benchmark table with the caveat, MCP and SDK usage, Credits. List anything missing.
3. Licensing audit: THIRD_PARTY.md matches the actual dependency files (compare them). Search the repo for copied third party code or license headers from mem0, Graphiti or others and report all findings. Confirm mem0 is only referenced under benchmarks/ and in credits.
4. Run the smoke test and show the action sequence versus the expected sequence from PRD section 15.
5. Run the Run Demo button flow in a browser, record screenshots at 1366x768 and 1920x1080, and report any layout issue.
6. Offline mode: disconnect the network (or unset the API key), reset, run the demo, and show it still completes using the cache and fallback. Show the UI indicator.
7. Performance numbers: first graph paint time and ingest p50 and p95 on a warm cache.
8. Browser console has no errors or warnings across the full demo.
9. The em dash rule: search UI text, README and docs for the em dash character and report hits.
10. docs/demo-script.md can be performed in under 3 minutes (estimate from the steps and the Run Demo timings).

End with: results table, gaps ordered by risk on demo day, rough fix effort, re-check command. Then stop and wait.
```

### Final audit (hour 23 to 24): Definition of done

```
FINAL AUDIT of MemoryMesh against the Definition of done in docs/PRD.md section 21. Do not change code in this step.

For each checkbox in section 21 mark PASS, PARTIAL, FAIL or UNVERIFIED and give real evidence (command output, screenshots, file paths). Additionally:

1. Run the entire test suite (backend, SDK, frontend build, smoke test) and show the output.
2. Run the demo script in docs/demo-script.md against a freshly reset system and compare each step with PRD section 15.
3. Check the success metrics in PRD section 3 against the latest benchmark results and state which targets were met, missed or not measured. Do not round up.
4. List the 5 most likely questions a judge would ask (see PRD section 19) and for each say whether the repo or the demo has concrete evidence to answer it.
5. List the top 5 risks for demo day with a one line mitigation each, and check that the backup video checklist exists.
6. Verify git state: everything committed, no secrets in history or in .env files (scan for API keys), and .env.example is present.
7. Run the full NO HARDCODING audit from A1 across the whole repo and include its results table. Any FAIL on items 1, 2, 6 or 7 of that audit is an automatic no go.

End with a go or no go recommendation and the shortest list of fixes that would change a no go into a go.
```

### Fix loop prompt (use after any Verify prompt that is not all PASS)

```
Fix the gaps from the last audit of PHASE <N>. Work through them in the order of demo impact. For each gap: state the cause in one sentence, fix it with the smallest change that works, add or update a test that would have caught it, run that test and show it passing. Do not refactor unrelated code and do not start the next phase. When done, rerun the exact audit again and show the new results table. Commit with the message: phase <N> fixes.
```

### Tips for using these prompts

- Run Verify in a **fresh message** (or a fresh session with the repo), so the agent audits the code as it is, not what it remembers intending.
- If a phase runs long, cut using section 16 of the PRD. Never cut: the decision engine with reasons, temporal validity and time travel, the review queue, the benchmark.
- Make the agent show **real output**. A PASS without evidence counts as UNVERIFIED.
- Commit after every PASS so you can roll back safely.
