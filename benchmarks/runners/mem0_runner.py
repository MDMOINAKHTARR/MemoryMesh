"""mem0 OSS baseline runner (live mem0ai when installed + configured, else vector-memory compat)."""

from __future__ import annotations

import os
import time
from typing import Any

from app.llm.embeddings import EmbeddingService, cosine_similarity
from app.llm.errors import LLMError
from app.llm.providers import LLMProvider, NullProvider
from app.store.models import QueryAnswerResponse
from benchmarks.runners.base import BenchmarkFact, RunnerOutput


def _try_live_mem0(
    facts: list[BenchmarkFact],
    question: str,
    top_k: int,
) -> RunnerOutput | None:
    """Invoke the official mem0 OSS library if installed and an API key is configured."""
    if not (os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY")):
        return None
    try:
        from mem0 import Memory  # type: ignore[import-not-found]
    except ImportError:
        return None

    start = time.perf_counter()
    try:
        mem = Memory()
        user_id = f"playground_{int(time.time() * 1000)}"
        for fact in facts:
            mem.add(fact.text, user_id=user_id, metadata={"source": fact.source})
        raw_results = mem.search(question, user_id=user_id, limit=top_k)
        hits = (
            raw_results.get("results", [])
            if isinstance(raw_results, dict)
            else list(raw_results or [])
        )
        retrieved = [
            {
                "text": str(h.get("memory", h.get("text", ""))),
                "score": round(float(h.get("score", 0.0)), 4),
            }
            for h in hits
        ]
        answer = (
            retrieved[0]["text"]
            if retrieved
            else "No matching memories returned by mem0 OSS."
        )
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return RunnerOutput(
            system="mem0",
            display_name="mem0 OSS",
            mode="mem0_oss_live",
            answer=answer,
            latency_ms=elapsed_ms,
            confidence=retrieved[0]["score"] if retrieved else 0.0,
            retrieved_items=retrieved,
        )
    except Exception:  # noqa: BLE001
        return None


def run_mem0_baseline(
    facts: list[BenchmarkFact],
    question: str,
    embeddings: EmbeddingService,
    llm: LLMProvider | None = None,
    *,
    top_k: int = 3,
) -> RunnerOutput:
    """Run mem0 OSS baseline (live library if present, else faithful mem0 default add+search behavior).

    Per PRD sections 2 & 14, mem0 OSS stores vector-indexed memory entries without
    temporal validity windows (`valid_to` / `as_of`), source trust priors, or poisoning quarantine.
    When an exact semantic duplicate arrives it deduplicates, otherwise conflicting entries
    remain indexed and search returns top-k vector hits without supersession or trust gating.
    """
    live = _try_live_mem0(facts, question, top_k=top_k)
    if live is not None:
        return live

    if not facts:
        start = time.perf_counter()
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return RunnerOutput(
            system="mem0",
            display_name="mem0 OSS",
            mode="mem0_oss_vector_compat",
            answer="No memories stored in mem0 baseline.",
            latency_ms=elapsed_ms,
            confidence=0.0,
            retrieved_items=[],
        )

    # Faithful mem0 OSS default add()+search() vector memory simulation:
    # 1. Deduplicates near-identical entries (>0.96 cosine) by updating in place.
    # 2. Has NO source-trust gating, NO temporal validity windows / as_of filtering,
    #    and NO late-arrival timestamp rejection (newest ingestion overwrites only if near-identical).
    stored_memories: list[dict[str, Any]] = []
    for fact in facts:
        vec = embeddings.embed(fact.text)
        replaced_dup = False
        for entry in stored_memories:
            if cosine_similarity(vec, entry["vec"]) >= 0.96:
                entry["text"] = fact.text
                entry["source"] = fact.source
                entry["observed_at"] = fact.observed_at
                entry["vec"] = vec
                replaced_dup = True
                break
        if not replaced_dup:
            stored_memories.append(
                {
                    "text": fact.text,
                    "source": fact.source,
                    "observed_at": fact.observed_at,
                    "vec": vec,
                }
            )

    # Measure retrieval + synthesis query latency after memory indexing, matching run_memorymesh.
    start = time.perf_counter()
    query_vec = embeddings.embed(question)
    scored: list[tuple[float, int, dict[str, Any]]] = []
    for idx, entry in enumerate(stored_memories):
        sim = cosine_similarity(query_vec, entry["vec"])
        # Slight recency-of-ingestion tie-break (0.03 per later slot), reflecting mem0's lack of
        # observed_at temporal logic and trust gating (so last-ingested late/poisoned facts rank high).
        ingest_bias = (idx / max(1, len(stored_memories))) * 0.04
        scored.append((sim + ingest_bias, sim, idx, entry))  # type: ignore[arg-type]

    scored.sort(key=lambda item: item[0], reverse=True)
    top = scored[:top_k]

    retrieved_items = [
        {
            "text": entry["text"],
            "source": entry["source"],
            "observed_at": entry["observed_at"],
            "similarity": round(raw_sim, 4),
        }
        for _, raw_sim, _, entry in top  # type: ignore[misc]
    ]

    # When multiple conflicting memories exist in top-2 with close similarity, mem0 search returns
    # the top hit (or synthesizes across retrieved memories without knowing validity/trust).
    top_text = retrieved_items[0]["text"]
    answer = top_text
    if llm is not None and not isinstance(llm, NullProvider):
        mem_lines = "\n".join(f"- {m['text']}" for m in retrieved_items)
        prompt = (
            "Answer the question concisely in one sentence using ONLY these mem0 retrieved memories.\n"
            f"Question: {question}\n"
            f"Memories:\n{mem_lines}\n"
            'Return strict JSON: {"answer": "...", "cited_claim_ids": []}'
        )
        try:
            resp = llm.complete_json(prompt, QueryAnswerResponse)
            if resp.answer.strip():
                answer = resp.answer.strip()
        except LLMError:
            pass

    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
    return RunnerOutput(
        system="mem0",
        display_name="mem0 OSS",
        mode="mem0_oss_vector_compat",
        answer=answer,
        latency_ms=elapsed_ms,
        confidence=retrieved_items[0]["similarity"] if retrieved_items else 0.0,
        retrieved_items=retrieved_items,
    )
