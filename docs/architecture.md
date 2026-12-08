# MemoryMesh Architecture

## System Overview

MemoryMesh separates **storage**, **deterministic conflict resolution**, and **LLM extraction/classification**:

1. **SQLite (`backend/app/store/`)** is the single source of truth for `claims`, `claim_links`, `decisions`, `sources`, `trust_events`, `review_queue`, `predicates`, and `entity_aliases`. Claims are never deleted; superseded facts transition to `HISTORICAL` with `valid_to` set.
2. **NetworkX (`backend/app/engine/graph.py`)** is an in-memory `MultiDiGraph` derived from SQLite on boot and rebuilt on writes for fast supersession-chain and dependency traversals.
3. **Cached LLM + Fallback (`backend/app/llm/`)** handles only JSON claim extraction, unknown predicate proposals, and ambiguous relation classification. Every response is keyed by `sha256(provider + model + prompt)` on disk in `backend/.llm_cache/`. When `LLM_PROVIDER=none` or `OFFLINE_MODE=true` on a cache miss, a generic SVO fallback runs.
4. **Local Embeddings (`all-MiniLM-L6-v2`)** run locally via `sentence-transformers` and `numpy` cosine search for entity alias resolution, candidate lookup, and retrieval ranking.
5. **SSE Event Bus (`backend/app/engine/events.py`)** pushes every `Decision` and `RECHECK` event to `GET /stream` so the React Flow UI updates live.

## Ingestion & Decision Pipeline

```
POST /ingest
  -> extract_claims()          # Cached LLM JSON or generic SVO fallback
  -> normalize_claim()         # Alias table + embeddings + dynamic predicate registry
  -> find_candidates()         # Active (subject, predicate), else cosine > 0.82
  -> classify()                # Deterministic rules first; LLM only if ambiguous
  -> decide()                  # Ordered rules: SAME -> QUARANTINE -> COEXIST -> MODIFY -> STALE -> MARGIN
  -> apply()                   # Single SQLite transaction + Decision row + NEEDS_RECHECK propagation
  -> SSE publish + graph sync
```

## Configuration

All behavioral thresholds, margins, half-lives, Beta priors, poison weights, and UI metadata live in `backend/engine.yaml` and are served to the frontend via `GET /meta`.
