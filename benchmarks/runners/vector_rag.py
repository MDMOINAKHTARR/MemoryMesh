"""Plain Vector RAG baseline runner: embed all facts, retrieve top-k by cosine similarity."""

from __future__ import annotations

import time
from typing import Any

from app.llm.embeddings import EmbeddingService, cosine_similarity
from app.llm.errors import LLMError
from app.llm.providers import LLMProvider, NullProvider
from app.store.models import QueryAnswerResponse
from benchmarks.runners.base import BenchmarkFact, RunnerOutput


def run_vector_rag(
    facts: list[BenchmarkFact],
    question: str,
    embeddings: EmbeddingService,
    llm: LLMProvider | None = None,
    *,
    top_k: int = 3,
) -> RunnerOutput:
    """Run plain dense vector RAG with no conflict resolution, supersession, or as_of filtering."""
    if not facts:
        start = time.perf_counter()
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return RunnerOutput(
            system="vector_rag",
            display_name="Plain Vector RAG",
            mode="dense_cosine_topk",
            answer="No documents indexed in vector store.",
            latency_ms=elapsed_ms,
            confidence=0.0,
            retrieved_items=[],
        )

    texts = [f.text for f in facts]
    doc_vecs = embeddings.embed_batch(texts)

    # Measure retrieval + synthesis query latency after indexing, matching run_memorymesh.
    start = time.perf_counter()
    query_vec = embeddings.embed(question)

    scored: list[tuple[float, int, BenchmarkFact]] = []
    for idx, fact in enumerate(facts):
        sim = cosine_similarity(query_vec, doc_vecs[idx])
        scored.append((sim, idx, fact))

    # Plain vector RAG ranks purely by embedding cosine similarity (tie-break by insertion order).
    scored.sort(key=lambda item: (-round(item[0], 6), item[1]))
    top = scored[:top_k]

    retrieved_items: list[dict[str, Any]] = [
        {
            "text": fact.text,
            "source": fact.source,
            "observed_at": fact.observed_at,
            "similarity": round(sim, 4),
        }
        for sim, _, fact in top
    ]

    answer = top[0][2].text
    if llm is not None and not isinstance(llm, NullProvider):
        chunks = "\n".join(f"- {item['text']}" for item in retrieved_items)
        prompt = (
            "Answer the question concisely in one sentence using the retrieved chunks below.\n"
            f"Question: {question}\n"
            f"Chunks:\n{chunks}\n"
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
        system="vector_rag",
        display_name="Plain Vector RAG",
        mode="dense_cosine_topk",
        answer=answer,
        latency_ms=elapsed_ms,
        confidence=round(max(0.0, min(1.0, top[0][0])), 4),
        retrieved_items=retrieved_items,
    )
