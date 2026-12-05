"""MemoryMesh runner executing the real conflict-aware engine for benchmarks and Playground."""

from __future__ import annotations

import tempfile
import time
from pathlib import Path
from typing import Any

from app.config import Settings
from app.engine.pipeline import ingest
from app.engine.retriever import query_memory
from app.llm.embeddings import EmbeddingService
from app.llm.providers import LLMProvider
from app.store.db import Database
from app.store.models import SourceType
from app.store.repositories import Store
from benchmarks.runners.base import BenchmarkFact, RunnerOutput


def run_memorymesh(
    facts: list[BenchmarkFact] | None,
    question: str,
    embeddings: EmbeddingService,
    llm: LLMProvider,
    settings: Settings,
    *,
    live_store: Store | None = None,
    as_of: str | None = None,
    scope: dict[str, str] | None = None,
) -> RunnerOutput:
    """Run MemoryMesh's real ingest + retrieval engine on scenario facts or a live store."""
    if facts is None and live_store is not None:
        start = time.perf_counter()
        result = query_memory(
            question=question,
            store=live_store,
            embeddings=embeddings,
            settings=settings,
            llm=llm,
            scope=scope,
            as_of=as_of,
        )
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return _format_output(result, elapsed_ms, decisions=[])

    with tempfile.TemporaryDirectory(prefix="mm_playground_") as tmp_dir:
        temp_db = Path(tmp_dir) / "scenario.db"
        store = Store(Database(temp_db), engine_cfg=settings.engine)
        store.initialize()

        decisions_summary: list[dict[str, Any]] = []
        for fact in facts or []:
            ingest_res = ingest(
                text=fact.text,
                source_id=fact.source,
                source_type=SourceType(fact.source_type),
                observed_at=fact.observed_at,
                context=fact.scope or None,
                store=store,
                llm=llm,
                embeddings=embeddings,
                settings=settings,
            )
            for dec in ingest_res.decisions:
                decisions_summary.append(
                    {
                        "action": dec.action.value,
                        "conflict_type": dec.conflict_type.value,
                        "reason": dec.reason,
                        "source_id": dec.source_id,
                    }
                )

        # Measure retrieval query latency cleanly after scenario indexing.
        start = time.perf_counter()
        result = query_memory(
            question=question,
            store=store,
            embeddings=embeddings,
            settings=settings,
            llm=llm,
            scope=scope,
            as_of=as_of,
        )
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return _format_output(result, elapsed_ms, decisions=decisions_summary)


def _format_output(
    result: Any,
    elapsed_ms: float,
    *,
    decisions: list[dict[str, Any]],
) -> RunnerOutput:
    retrieved_items = [
        {
            "id": c.id,
            "text": f"{c.subject} | {c.predicate} = {c.object}",
            "raw_text": c.raw_text,
            "status": c.status.value,
            "source": c.source_id,
            "confidence": c.effective_confidence,
            "valid_from": c.valid_from,
            "valid_to": c.valid_to,
            "scope": c.scope,
            "score": c.score,
        }
        for c in result.supporting_claims[:5]
    ]
    open_conflicts = [
        {
            "review_item_id": oc.review_item_id,
            "claim_id": oc.claim_id,
            "object": oc.object,
            "source_id": oc.source_id,
            "reason": oc.reason,
        }
        for oc in result.open_conflicts
    ]
    return RunnerOutput(
        system="memorymesh",
        display_name="MemoryMesh",
        mode="conflict_aware_engine",
        answer=result.answer,
        latency_ms=elapsed_ms,
        confidence=result.confidence,
        retrieved_items=retrieved_items,
        open_conflicts=open_conflicts,
        decisions=decisions,
    )
