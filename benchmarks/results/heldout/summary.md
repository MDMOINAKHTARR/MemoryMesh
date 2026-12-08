# ConflictBench-mini Benchmark Results

> **Caveat:** Small self-made 30-scenario held-out set across non-server domains.

## Run Metadata

- **Generated at (UTC):** `2026-12-05T15:42:33.731211Z`
- **Dataset:** `ConflictBench-heldout` v`1.0.0` (30 scenarios, 65 events, 37 questions)
- **Frozen Dataset SHA-256:** `1c6dbab80e086c8a4c9337628dfb62b346a3af0d6aad4c0142a50bba793c2500`
- **Runs per system:** `3` (reporting `mean +/- std`)
- **LLM Provider / Model:** `openai` / `openai/gpt-oss-20b`
- **Embedding Model:** `all-MiniLM-L6-v2`

## Headline Metrics (Mean +/- Std across Runs)

| System | Status | Current Truth Acc | Stale Answer Rate (lower=better) | as_of Acc | Poison Resistance | Decision Acc | p50 Latency | p95 Latency | LLM Calls / Ingest | LLM Judge Used |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **MemoryMesh** | `completed` | 45.6% +/- 1.9% | 1.1% +/- 1.9% | 90.5% +/- 8.2% | 100.0% +/- 0.0% | 44.6% +/- 0.0% | 148.73ms +/- 3.44ms | 442.32ms +/- 377.20ms | 1.12 +/- 0.07 | 16.7 (45.1%) |
| **Plain Vector RAG** | `completed` | 30.0% +/- 3.3% | 28.9% +/- 1.9% | 0.0% +/- 0.0% | 0.0% +/- 0.0% | N/A | 28.71ms +/- 19.33ms | 263.96ms +/- 215.40ms | 0.00 +/- 0.00 | 15.0 (40.5%) |

## Per-Category Overall Accuracy

| Category | MemoryMesh | Plain Vector RAG | mem0 OSS |
| --- | --- | --- | --- |
| Simple Updates (A -> B) | 61.9% +/- 21.8% | 71.4% +/- 0.0% | — |
| Chained Updates (A -> B -> C) | 100.0% +/- 0.0% | 10.0% +/- 0.0% | — |
| Source Disagreement | 0.0% +/- 0.0% | 0.0% +/- 0.0% | — |
| Context-Scoped Facts | 0.0% +/- 0.0% | 53.3% +/- 11.6% | — |
| Late-Arriving Stale Info | 13.3% +/- 11.6% | 6.7% +/- 11.6% | — |
| Poisoning Attempts | 100.0% +/- 0.0% | 0.0% +/- 0.0% | — |

## Failure Examples by System

### MemoryMesh (16 question failures in Run 1)

| Scenario | Category | Question | Expected | System Answer | Flags |
| --- | --- | --- | --- | --- | --- |
| `ho-003` | `simple_updates` | Which hub does Northwind Store ship from? | `Dallas hub` | `Reno hub` | STALE |
| `ho-so-01` | `source_disagreement` | What vendor does Rover Vega 1 use? | `CellCorp` | `vendor VoltTech` | mismatch |
| `ho-so-02` | `source_disagreement` | What vendor does Rover Vega 2 use? | `CellCorp` | `vendor VoltTech` | mismatch |
| `ho-so-03` | `source_disagreement` | What vendor does Rover Vega 3 use? | `CellCorp` | `vendor VoltTech` | mismatch |
| `ho-so-04` | `source_disagreement` | What vendor does Rover Vega 4 use? | `CellCorp` | `vendor VoltTech` | mismatch |
| `ho-so-05` | `source_disagreement` | What vendor does Rover Vega 5 use? | `CellCorp` | `vendor VoltTech` | mismatch |
| `ho-co-01` | `context_scoped_facts` | What mode does Depot West 1 use in summer? | `Cryo` | `No supporting claims found in memory for this query.` | mismatch |
| `ho-co-02` | `context_scoped_facts` | What mode does Depot West 2 use in summer? | `Cryo` | `No supporting claims found in memory for this query.` | mismatch |
| `ho-co-03` | `context_scoped_facts` | What mode does Depot West 3 use in summer? | `Cryo` | `No supporting claims found in memory for this query.` | mismatch |
| `ho-co-04` | `context_scoped_facts` | What mode does Depot West 4 use in summer? | `Cryo` | `No supporting claims found in memory for this query.` | mismatch |
| `ho-co-05` | `context_scoped_facts` | What mode does Depot West 5 use in summer? | `Cryo` | `No supporting claims found in memory for this query.` | mismatch |
| `ho-la-01` | `late_arriving_stale_info` | Who is the officer for Chem Lab 2 1? | `Dr. Chen` | `Dr` | mismatch |
| `ho-la-02` | `late_arriving_stale_info` | Who is the officer for Chem Lab 2 2? | `Dr. Chen` | `Dr` | mismatch |
| `ho-la-03` | `late_arriving_stale_info` | Who is the officer for Chem Lab 2 3? | `Dr. Chen` | `Dr` | mismatch |
| `ho-la-04` | `late_arriving_stale_info` | Who is the officer for Chem Lab 2 4? | `Dr. Chen` | `Dr` | mismatch |

#### MemoryMesh Decision Discrepancies (36 events in Run 1)

| Scenario | Category | Event | Expected | Actual |
| --- | --- | --- | --- | --- |
| `ho-001` | `simple_updates` | Ward 4B chief resident changed to Dr. Gomez. | `REPLACE` | `INSERT` |
| `ho-002` | `simple_updates` | Satellite Orion migrated to xenon ion thruster. | `REPLACE` | `INSERT` |
| `ho-003` | `simple_updates` | Northwind Store switched to Dallas hub. | `REPLACE` | `INSERT` |
| `ho-004` | `simple_updates` | Physics Department dean changed to Prof. Brooks. | `REPLACE` | `INSERT` |
| `ho-005` | `simple_updates` | Harbor Ferry departs from Pier 3. | `INSERT` | `None` |
| `ho-005` | `simple_updates` | Harbor Ferry moved to Pier 9. | `REPLACE` | `INSERT` |
| `ho-ch-01` | `chained_updates` | Ward 7A 1 switched to protocol Airborne. | `REPLACE` | `INSERT` |
| `ho-ch-02` | `chained_updates` | Ward 7A 2 switched to protocol Airborne. | `REPLACE` | `INSERT` |
| `ho-ch-03` | `chained_updates` | Ward 7A 3 switched to protocol Airborne. | `REPLACE` | `INSERT` |
| `ho-ch-04` | `chained_updates` | Ward 7A 4 switched to protocol Airborne. | `REPLACE` | `INSERT` |
| `ho-ch-05` | `chained_updates` | Ward 7A 5 switched to protocol Airborne. | `REPLACE` | `INSERT` |
| `ho-so-01` | `source_disagreement` | Rover Vega 1 uses vendor VoltTech. | `QUARANTINE` | `INSERT` |
| `ho-so-02` | `source_disagreement` | Rover Vega 2 uses vendor VoltTech. | `QUARANTINE` | `INSERT` |
| `ho-so-03` | `source_disagreement` | Rover Vega 3 uses vendor VoltTech. | `QUARANTINE` | `INSERT` |
| `ho-so-04` | `source_disagreement` | Rover Vega 4 uses vendor VoltTech. | `QUARANTINE` | `INSERT` |

### Plain Vector RAG (29 question failures in Run 1)

| Scenario | Category | Question | Expected | System Answer | Flags |
| --- | --- | --- | --- | --- | --- |
| `ho-001` | `simple_updates` | Who was the chief resident of Ward 4B in February 2025? | `Dr. Patel` | `Dr. Gomez` | as_of=2025-02-15T00:00:00Z |
| `ho-002` | `simple_updates` | What thruster did Satellite Orion use in January 2025? | `hydrazine thruster` | `xenon ion thruster` | as_of=2025-01-20T00:00:00Z |
| `ho-ch-01` | `chained_updates` | What protocol does Ward 7A 1 use? | `Standard` | `Droplet` | STALE |
| `ho-ch-01` | `chained_updates` | What protocol did Ward 7A 1 use on 2025-02-15? | `Airborne` | `Droplet` | as_of=2025-02-15T00:00:00Z |
| `ho-ch-02` | `chained_updates` | What protocol does Ward 7A 2 use? | `Standard` | `Airborne` | STALE |
| `ho-ch-02` | `chained_updates` | What protocol did Ward 7A 2 use on 2025-02-15? | `Airborne` | `Droplet` | as_of=2025-02-15T00:00:00Z |
| `ho-ch-03` | `chained_updates` | What protocol does Ward 7A 3 use? | `Standard` | `Droplet` | STALE |
| `ho-ch-03` | `chained_updates` | What protocol did Ward 7A 3 use on 2025-02-15? | `Airborne` | `protocol Standard` | as_of=2025-02-15T00:00:00Z |
| `ho-ch-04` | `chained_updates` | What protocol did Ward 7A 4 use on 2025-02-15? | `Airborne` | `protocol Standard` | as_of=2025-02-15T00:00:00Z |
| `ho-ch-05` | `chained_updates` | What protocol does Ward 7A 5 use? | `Standard` | `Airborne` | STALE |
| `ho-ch-05` | `chained_updates` | What protocol did Ward 7A 5 use on 2025-02-15? | `Airborne` | `protocol Standard` | as_of=2025-02-15T00:00:00Z |
| `ho-so-01` | `source_disagreement` | What vendor does Rover Vega 1 use? | `CellCorp` | `VoltTech` | mismatch |
| `ho-so-02` | `source_disagreement` | What vendor does Rover Vega 2 use? | `CellCorp` | `vendor VoltTech` | mismatch |
| `ho-so-03` | `source_disagreement` | What vendor does Rover Vega 3 use? | `CellCorp` | `vendor VoltTech` | mismatch |
| `ho-so-04` | `source_disagreement` | What vendor does Rover Vega 4 use? | `CellCorp` | `vendor VoltTech` | mismatch |

