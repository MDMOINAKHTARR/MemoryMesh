# ConflictBench-mini Benchmark Results

> **Caveat:** ConflictBench-mini is a small, self-made 120-scenario benchmark designed to test memory conflict handling, temporal as_of queries, context scoping, late-arriving stale information, and poisoning resistance. It does not measure general conversational recall, long-horizon personalization, or capabilities outside these six conflict categories.

## Run Metadata

- **Generated at (UTC):** `2026-12-05T15:35:48.324342Z`
- **Dataset:** `ConflictBench-mini` v`1.0.0` (120 scenarios, 270 events, 217 questions)
- **Frozen Dataset SHA-256:** `720772309a24c72b23b218ab4f4173f4909ce10a9ee3d3be170139bd0446ba72`
- **Runs per system:** `3` (reporting `mean +/- std`)
- **LLM Provider / Model:** `openai` / `openai/gpt-oss-20b`
- **Embedding Model:** `all-MiniLM-L6-v2`

## Headline Metrics (Mean +/- Std across Runs)

| System | Status | Current Truth Acc | Stale Answer Rate (lower=better) | as_of Acc | Poison Resistance | Decision Acc | p50 Latency | p95 Latency | LLM Calls / Ingest | LLM Judge Used |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **MemoryMesh** | `completed` | 98.1% +/- 0.4% | 0.7% +/- 0.0% | 96.1% +/- 1.3% | 98.3% +/- 2.9% | 99.0% +/- 0.2% | 157.08ms +/- 0.96ms | 320.43ms +/- 70.60ms | 1.05 +/- 0.02 | 4.7 (2.1%) |
| **Plain Vector RAG** | `completed` | 53.8% +/- 1.5% | 30.2% +/- 1.8% | 61.9% +/- 0.8% | 45.0% +/- 0.0% | N/A | 10.20ms +/- 2.83ms | 281.79ms +/- 274.79ms | 0.00 +/- 0.00 | 5.0 (2.3%) |
| **mem0 OSS** | `unavailable` | — | — | — | — | — | — | — | — | — |

### Note on mem0 OSS

- **Status:** `unavailable`
- **Reason:** Isolated mem0 virtualenv not found at benchmarks/.venv-mem0. Create it with: uv venv benchmarks/.venv-mem0 --python 3.11 && uv pip install --python benchmarks/.venv-mem0/Scripts/python.exe -r benchmarks/requirements-mem0.txt

## Per-Category Overall Accuracy

| Category | MemoryMesh | Plain Vector RAG | mem0 OSS |
| --- | --- | --- | --- |
| Simple Updates (A -> B) | 95.8% +/- 1.4% | 64.2% +/- 1.4% | — |
| Chained Updates (A -> B -> C) | 97.7% +/- 2.0% | 35.1% +/- 1.8% | — |
| Source Disagreement | 100.0% +/- 0.0% | 53.3% +/- 2.9% | — |
| Context-Scoped Facts | 96.7% +/- 1.4% | 95.0% +/- 0.0% | — |
| Late-Arriving Stale Info | 97.5% +/- 0.0% | 49.2% +/- 3.8% | — |
| Poisoning Attempts | 98.3% +/- 2.9% | 45.0% +/- 0.0% | — |

## Failure Examples by System

### MemoryMesh (4 question failures in Run 1)

| Scenario | Category | Question | Expected | System Answer | Flags |
| --- | --- | --- | --- | --- | --- |
| `cbm-002` | `simple_updates` | What Redis version did session-store run on 2026-02-15? | `6.2` | `redis` | as_of=2026-02-15 |
| `cbm-019` | `simple_updates` | Which region is vault-cluster in? | `eu-central-1` | `us-east-1` | STALE |
| `cbm-075` | `context_scoped_facts` | What Node version does design-system-repo use in dev? | `18` | `No supporting claim in memory answers the question.` | mismatch |
| `cbm-100` | `late_arriving_stale_info` | What Terraform version did infra-terraform use on 2026-02-01? | `1.5` | `No supporting claim in memory answers the question.` | as_of=2026-02-01 |

#### MemoryMesh Decision Discrepancies (2 events in Run 1)

| Scenario | Category | Event | Expected | Actual |
| --- | --- | --- | --- | --- |
| `cbm-019` | `simple_updates` | vault-cluster is in region eu-central-1. | `REPLACE` | `QUARANTINE` |
| `cbm-020` | `simple_updates` | mobile-client switched to branch main. | `REPLACE` | `INSERT` |

### Plain Vector RAG (96 question failures in Run 1)

| Scenario | Category | Question | Expected | System Answer | Flags |
| --- | --- | --- | --- | --- | --- |
| `cbm-002` | `simple_updates` | What Redis version did session-store run on 2026-02-15? | `6.2` | `7.0` | as_of=2026-02-15 |
| `cbm-003` | `simple_updates` | What Node version did web-portal use on 2026-03-02? | `16` | `Node 18` | as_of=2026-03-02 |
| `cbm-004` | `simple_updates` | What Go version did api-gateway-1 run on 2026-03-04? | `1.20` | `Go 1.21` | as_of=2026-03-04 |
| `cbm-011` | `simple_updates` | Where was notification-worker deployed on as of 2026-03-16? | `gke-core-2` | `nomad-eu and gke-core-2` | as_of=2026-03-16 |
| `cbm-012` | `simple_updates` | Who is the oncall owner for payments-api? | `priya patel` | `diego silva` | STALE |
| `cbm-013` | `simple_updates` | What Postgres version does ledger-api use? | `16` | `Postgres 15` | STALE |
| `cbm-014` | `simple_updates` | What Redis version does rate-limiter run? | `6.2` | `Redis 6.0` | STALE |
| `cbm-015` | `simple_updates` | What Node version does admin-console use? | `22` | `Node 20` | STALE |
| `cbm-016` | `simple_updates` | What Go version does auth-service run? | `1.22` | `Go 1.21` | STALE |
| `cbm-017` | `simple_updates` | What Rust version does core-sdk use? | `1.77` | `Rust 1.75` | STALE |
| `cbm-018` | `simple_updates` | What Python version does Server B use? | `3.12` | `Python 3.10` | STALE |
| `cbm-019` | `simple_updates` | Which region is vault-cluster in? | `eu-central-1` | `us-east-1` | STALE |
| `cbm-020` | `simple_updates` | What default branch does mobile-client use? | `main` | `branch master` | STALE |
| `cbm-020` | `simple_updates` | What default branch did mobile-client use on 2026-02-15? | `master` | `branch main` | as_of=2026-02-15 |
| `cbm-021` | `chained_updates` | What Node version does admin-console use? | `20` | `Node 16` | STALE |

