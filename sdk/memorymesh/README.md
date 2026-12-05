# MemoryMesh Python SDK

Lightweight, typed `httpx`-based Python SDK for connecting any agent or script to a running [MemoryMesh](../../README.md) server.

## Installation

```bash
pip install -e sdk/memorymesh
```

## 5-Line Quickstart (PRD Section 6)

```python
from memorymesh import Mesh
m = Mesh("http://localhost:8000")
m.add("Server A migrated to Python 3.12", source="deploy-bot")
m.ask("What Python does Server A use?")
m.ask("What did Server A use in March?", as_of="2026-03-01")
```

> **Note:** `as_of="2026-03-01"` returns an earlier fact (e.g. Python `3.10`) when a March claim has already been ingested (for example via `POST /demo/seed` or `m.add("Server A uses Python 3.10.", source="deploy-bot", source_type="official", observed_at="2026-03-01T09:00:00Z")`).

## Full API Reference

```python
from memorymesh import Mesh

with Mesh("http://localhost:8000") as m:
    # 1. Add facts with source provenance and optional timestamp/scope
    res = m.add(
        "Server A uses Python 3.10.",
        source="deploy-bot",
        source_type="official",
        observed_at="2026-03-01T09:00:00Z",
    )
    print(res.decisions[0].action, res.decisions[0].reason)

    # 2. Ask current or point-in-time (as_of) questions
    now = m.ask("What Python does Server A use?")
    print(now.answer, now.confidence, len(now.supporting_claims))

    past = m.ask("What did Server A use in March?", as_of="2026-03-01")
    print(past.answer)

    # 3. Inspect supersession history
    hist = m.history("Server A", "python_version")
    for claim in hist.claims:
        print(claim.version, claim.object, claim.status, claim.valid_from, claim.valid_to)

    # 4. Inspect and resolve open conflicts / poisoning attempts
    for conflict in m.conflicts():
        result = m.resolve(conflict.id, "keep_old")
        print(result.decision.action, result.trust_updates)
```

## Running Tests

The SDK tests spin up a real live MemoryMesh FastAPI server on an ephemeral localhost port:

```bash
pytest sdk/memorymesh/tests -v
```
