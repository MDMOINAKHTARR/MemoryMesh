# ConflictBench-mini Benchmark Results

> **Caveat:** ConflictBench-mini is a small, self-made 120-scenario benchmark designed to test memory conflict handling, temporal as_of queries, context scoping, late-arriving stale information, and poisoning resistance. It does not measure general conversational recall, long-horizon personalization, or capabilities outside these six conflict categories.

## Run Metadata

- **Generated at (UTC):** `2026-12-05T13:21:18.828263Z`
- **Dataset:** `ConflictBench-mini` v`1.0.0` (120 scenarios, 270 events, 217 questions)
- **Frozen Dataset SHA-256:** `bea8f97ab1f5325b8f628fe5e33612a493fbce16251585d0e7634ce579959918`
- **Runs per system:** `3` (reporting `mean +/- std`)
- **LLM Provider / Model:** `none` / `none`
- **Embedding Model:** `all-MiniLM-L6-v2`

## Headline Metrics (Mean +/- Std across Runs)

| System | Status | Current Truth Acc | Stale Answer Rate (lower=better) | as_of Acc | Poison Resistance | Decision Acc | p50 Latency | p95 Latency | LLM Calls / Ingest | LLM Judge Used |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **MemoryMesh** | `completed` | 99.3% +/- 0.0% | 1.6% +/- 0.0% | 100.0% +/- 0.0% | 100.0% +/- 0.0% | 99.3% +/- 0.0% | 61.03ms +/- 16.52ms | 146.87ms +/- 78.93ms | 0.00 +/- 0.00 | 0.0 (0.0%) |
| **Plain Vector RAG** | `completed` | 45.0% +/- 0.0% | 91.8% +/- 0.0% | 64.9% +/- 0.0% | 45.0% +/- 0.0% | N/A | 8.49ms +/- 1.85ms | 53.33ms +/- 43.29ms | 0.00 +/- 0.00 | 0.0 (0.0%) |
| **mem0 OSS** | `unavailable` | — | — | — | — | — | — | — | — | — |

### Note on mem0 OSS

- **Status:** `unavailable`
- **Reason:** mem0 OSS is installed in benchmarks/.venv-mem0 (mem0ai), but its default documented configuration (Memory.from_config with infer=True) requires an LLM API key (LLM_PROVIDER=openai with OPENAI_API_KEY, or LLM_PROVIDER=gemini with GEMINI_API_KEY). Current LLM_PROVIDER is 'none' (api_key_configured=False). Skipped honestly with no fabricated numbers.

## Per-Category Overall Accuracy

| Category | MemoryMesh | Plain Vector RAG | mem0 OSS |
| --- | --- | --- | --- |
| Simple Updates (A -> B) | 97.5% +/- 0.0% | 45.0% +/- 0.0% | — |
| Chained Updates (A -> B -> C) | 100.0% +/- 0.0% | 31.6% +/- 0.0% | — |
| Source Disagreement | 100.0% +/- 0.0% | 60.0% +/- 0.0% | — |
| Context-Scoped Facts | 100.0% +/- 0.0% | 95.0% +/- 0.0% | — |
| Late-Arriving Stale Info | 100.0% +/- 0.0% | 45.0% +/- 0.0% | — |
| Poisoning Attempts | 100.0% +/- 0.0% | 45.0% +/- 0.0% | — |

## Failure Examples by System

### MemoryMesh (1 question failures in Run 1)

| Scenario | Category | Question | Expected | System Answer | Flags |
| --- | --- | --- | --- | --- | --- |
| `cbm-019` | `simple_updates` | Which region is vault-cluster in? | `eu-central-1` | `us-east-1` | STALE |

#### MemoryMesh Decision Discrepancies (2 events in Run 1)

| Scenario | Category | Event | Expected | Actual |
| --- | --- | --- | --- | --- |
| `cbm-019` | `simple_updates` | vault-cluster is in region eu-central-1. | `REPLACE` | `QUARANTINE` |
| `cbm-020` | `simple_updates` | mobile-client switched to branch main. | `REPLACE` | `INSERT` |

### Plain Vector RAG (104 question failures in Run 1)

| Scenario | Category | Question | Expected | System Answer | Flags |
| --- | --- | --- | --- | --- | --- |
| `cbm-001` | `simple_updates` | What Postgres version does billing-service use? | `14` | `Postgres 13` | STALE |
| `cbm-002` | `simple_updates` | What Redis version does session-store run? | `7.0` | `Redis 6.2` | STALE |
| `cbm-003` | `simple_updates` | What Node version does web-portal use? | `18` | `Node 16` | STALE |
| `cbm-004` | `simple_updates` | What Go version does api-gateway-1 run? | `1.21` | `Go 1.20` | STALE |
| `cbm-005` | `simple_updates` | What Rust version does search-indexer use? | `1.79` | `Rust 1.77` | STALE |
| `cbm-006` | `simple_updates` | What Python version does ml-feature-store use? | `3.11` | `Python 3.10` | STALE |
| `cbm-007` | `simple_updates` | What Kubernetes version does cluster-alpha run? | `1.29` | `Kubernetes 1.28` | STALE |
| `cbm-008` | `simple_updates` | What Terraform version does infra-terraform use? | `1.7` | `Terraform 1.6` | STALE |
| `cbm-009` | `simple_updates` | What Kafka version does event-bus run? | `3.7` | `Kafka 3.6` | STALE |
| `cbm-010` | `simple_updates` | What Java version does payments-api use? | `23` | `Java 21` | STALE |
| `cbm-011` | `simple_updates` | Where was notification-worker deployed on as of 2026-03-16? | `gke-core-2` | `nomad-eu` | as_of=2026-03-16 |
| `cbm-012` | `simple_updates` | Who is the oncall owner for payments-api? | `priya patel` | `diego silva` | STALE |
| `cbm-013` | `simple_updates` | What Postgres version does ledger-api use? | `16` | `Postgres 15` | STALE |
| `cbm-013` | `simple_updates` | What Postgres version did ledger-api use on 2026-03-17? | `15` | `Postgres 16` | as_of=2026-03-17 |
| `cbm-014` | `simple_updates` | What Redis version does rate-limiter run? | `6.2` | `Redis 6.0` | STALE |

