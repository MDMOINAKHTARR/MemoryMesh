"""Plain vector RAG baseline: embed every event text, top-k cosine retrieval, same LLM answers."""

from __future__ import annotations

import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import BaseModel

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings, get_settings  # noqa: E402
from app.llm.embeddings import EmbeddingService, cosine_similarity  # noqa: E402
from app.llm.errors import LLMError  # noqa: E402
from app.llm.providers import LLMProvider, create_llm_provider  # noqa: E402
from benchmarks.runners.base import AnswerTrace, BenchmarkRunner, IngestTrace  # noqa: E402

_LEADING_SCOPE_RE = re.compile(r"^(?:in|for|on)\s+[a-z0-9_\-]+\s*,\s*", re.IGNORECASE)
_TRAILING_SCOPE_RE = re.compile(
    r"\s+(?:in|for|on)\s+(?:prod|production|staging|stage|dev|development|qa|test|sandbox|canary)$",
    re.IGNORECASE,
)
_VALUE_EXTRACT_RE = re.compile(
    r"(?:migrated\s+to|upgraded\s+to|downgraded\s+to|switched\s+to|moved\s+to|updated\s+to|"
    r"is\s+deployed\s+on|deployed\s+on|is\s+in\s+region|in\s+region|"
    r"has\s+oncall_owner|oncall_owner|uses|runs\s+on|runs|is\s+using|is\s+running)\s+(.+)$",
    re.IGNORECASE,
)


class _RAGAnswerSchema(BaseModel):
    answer: str


@dataclass
class _StoredChunk:
    text: str
    source: str
    source_type: str
    observed_at: str
    vector: np.ndarray


def _extractive_span_from_chunk(chunk_text: str) -> str:
    """Deterministic extractive reader used ONLY when LLM_PROVIDER=none.

    Reads the value span from the highest-ranked retrieved passage without
    applying any conflict resolution, temporal filtering, or trust scoring.
    """
    working = chunk_text.strip().rstrip(".!?")
    working = _LEADING_SCOPE_RE.sub("", working).strip()
    working = _TRAILING_SCOPE_RE.sub("", working).strip()
    match = _VALUE_EXTRACT_RE.search(working)
    if match:
        val = match.group(1).strip().rstrip(".!?")
        val = _TRAILING_SCOPE_RE.sub("", val).strip()
        if val:
            return val
    return working


class VectorRAGRunner(BenchmarkRunner):
    """Plain vector RAG baseline sharing MemoryMesh's embedding model and LLM provider."""

    name = "vector_rag"
    display_name = "Plain Vector RAG"

    def __init__(
        self,
        *,
        top_k: int = 5,
        settings: Settings | None = None,
        embeddings: EmbeddingService | None = None,
        llm: LLMProvider | None = None,
    ) -> None:
        self.top_k = top_k
        self.settings = settings or get_settings()
        self.embeddings = embeddings or EmbeddingService(
            self.settings.embedding_model or self.settings.engine.embeddings.model
        )
        self.llm = llm or create_llm_provider(self.settings)
        self._chunks: list[_StoredChunk] = []

    def metadata(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "display_name": self.display_name,
            "top_k": self.top_k,
            "llm_provider": self.llm.provider_name,
            "llm_model": self.llm.model,
            "answer_mode": (
                "llm" if self.llm.provider_name != "none" else "extractive_top1_fallback"
            ),
            "embedding_model": self.embeddings.model_name,
        }

    def reset(self) -> None:
        self._chunks = []

    def ingest(self, event: dict[str, Any]) -> IngestTrace:
        t0 = time.perf_counter()
        text = str(event["text"])
        vec = self.embeddings.embed(text)
        self._chunks.append(
            _StoredChunk(
                text=text,
                source=str(event.get("source", "")),
                source_type=str(event.get("source_type", "")),
                observed_at=str(event.get("observed_at", "")),
                vector=vec,
            )
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return IngestTrace(
            latency_ms=round(elapsed_ms, 3),
            llm_calls=0,
            decisions=[],
            raw_output={"stored_chunks": len(self._chunks)},
        )

    def answer(self, question: dict[str, Any]) -> AnswerTrace:
        t0 = time.perf_counter()
        llm_calls_before = getattr(self.llm, "call_count", 0)
        q_text = str(question["text"])

        if not self._chunks:
            return AnswerTrace(
                answer="unknown",
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                llm_calls=0,
                retrieved_context=[],
                raw_output={"hits": []},
            )

        q_vec = self.embeddings.embed(q_text)
        scored = [
            (cosine_similarity(q_vec, chunk.vector), idx, chunk)
            for idx, chunk in enumerate(self._chunks)
        ]
        # Standard vector RAG ranks strictly by cosine similarity (ties keep insertion order).
        scored.sort(key=lambda item: item[0], reverse=True)
        top_hits = scored[: self.top_k]
        context_texts = [hit[2].text for hit in top_hits]

        answer_text = _extractive_span_from_chunk(top_hits[0][2].text)
        answer_mode = "extractive_top1_fallback"

        if self.llm.provider_name != "none":
            passages = "\n".join(
                f"{rank}. {chunk.text}" for rank, (_, _, chunk) in enumerate(top_hits, start=1)
            )
            prompt = (
                "Answer the question concisely using ONLY the retrieved passages below.\n"
                'Return ONLY valid JSON: {"answer": "<short direct value>"}\n\n'
                f"Question: {q_text}\n\n"
                f"Retrieved passages:\n{passages}\n"
            )
            try:
                parsed = self.llm.complete_json(prompt, _RAGAnswerSchema)
                if parsed.answer.strip():
                    answer_text = parsed.answer.strip()
                    answer_mode = "llm"
            except LLMError:
                answer_mode = "extractive_top1_fallback"

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        llm_calls_used = max(0, getattr(self.llm, "call_count", 0) - llm_calls_before)
        return AnswerTrace(
            answer=answer_text,
            latency_ms=round(elapsed_ms, 3),
            llm_calls=llm_calls_used,
            retrieved_context=context_texts,
            raw_output={
                "answer_mode": answer_mode,
                "hits": [
                    {"text": chunk.text, "similarity": round(sim, 6)}
                    for sim, _, chunk in top_hits
                ],
            },
        )
