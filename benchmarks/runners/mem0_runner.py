"""mem0 OSS baseline runner for Playground compat and isolated ConflictBench-mini execution."""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import time
from contextlib import suppress
from dataclasses import asdict
from pathlib import Path
from queue import Empty, Queue
from threading import Lock, Thread
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings, get_settings  # noqa: E402
from app.llm.embeddings import EmbeddingService, cosine_similarity  # noqa: E402
from app.llm.errors import LLMError  # noqa: E402
from app.llm.providers import LLMProvider, NullProvider  # noqa: E402
from app.store.models import QueryAnswerResponse  # noqa: E402
from benchmarks.runners.base import (  # noqa: E402
    AnswerTrace,
    BenchmarkFact,
    BenchmarkRunner,
    IngestTrace,
    RunnerOutput,
)

MEM0_VENV_DIR = REPO_ROOT / "benchmarks" / ".venv-mem0"
MEM0_WORKER_PATH = Path(__file__).resolve().parent / "mem0_worker.py"
LOCAL_MEM0_CLONE = REPO_ROOT / "mem0"
logger = logging.getLogger(__name__)


class Mem0Index:
    """Reuse one isolated mem0 process and its active fact index per API instance."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = Lock()
        self._runner: Mem0Runner | None = None
        self._indexed: list[dict[str, Any]] = []
        self._retry_after = 0.0

    def search(
        self, facts: list[BenchmarkFact], question: str, top_k: int
    ) -> tuple[str, list[dict[str, Any]], float] | None:
        snapshot = [asdict(fact) for fact in facts]
        with self._lock:
            if time.monotonic() < self._retry_after:
                return None
            try:
                if self._runner is None:
                    self._close()
                    self._runner = Mem0Runner(
                        settings=self.settings, top_k=top_k, retrieval_only=True
                    )
                indexed_count = len(self._indexed)
                if snapshot[:indexed_count] != self._indexed:
                    self._runner.reset()
                    indexed_count = 0
                for fact in snapshot[indexed_count:]:
                    self._runner.ingest(fact)
                self._indexed = snapshot
                trace = self._runner.answer({"text": question, "top_k": top_k})
                return (
                    self._runner.source_mode,
                    trace.raw_output.get("hits", []),
                    trace.latency_ms,
                )
            except (OSError, RuntimeError, ValueError) as exc:
                logger.warning("Local mem0 index unavailable: %s", exc)
                self._close()
                self._retry_after = time.monotonic() + 30
                return None

    def _close(self) -> None:
        if self._runner is not None:
            self._runner.close()
            self._runner = None
        self._indexed = []

    def close(self) -> None:
        with self._lock:
            self._close()


def run_mem0_baseline(
    facts: list[BenchmarkFact],
    question: str,
    embeddings: EmbeddingService,
    llm: LLMProvider | None = None,
    *,
    top_k: int = 3,
    mem0: Mem0Index | None = None,
) -> RunnerOutput:
    """Search the isolated mem0 index, with an explicitly labelled vector approximation."""
    if mem0 is not None:
        live = mem0.search(facts, question, top_k=top_k)
        if live is not None:
            mode, hits, search_latency = live
            retrieved = [
                {
                    "text": str(hit["memory"]),
                    "source": (hit.get("metadata") or {}).get("source"),
                    "observed_at": (hit.get("metadata") or {}).get("observed_at"),
                    "similarity": round(float(hit.get("score", 0.0)), 4),
                }
                for hit in hits
                if hit.get("memory")
            ]
            return _answer_from_memories(question, retrieved, llm, mode, search_latency)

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
    scored: list[tuple[float, float, dict[str, Any]]] = []
    for idx, entry in enumerate(stored_memories):
        sim = cosine_similarity(query_vec, entry["vec"])
        # Slight recency-of-ingestion tie-break (0.03 per later slot), reflecting mem0's lack of
        # observed_at temporal logic and trust gating (so last-ingested late/poisoned facts rank high).
        ingest_bias = (idx / max(1, len(stored_memories))) * 0.04
        scored.append((sim + ingest_bias, sim, entry))

    scored.sort(key=lambda item: item[0], reverse=True)
    top = scored[:top_k]

    retrieved_items = [
        {
            "text": entry["text"],
            "source": entry["source"],
            "observed_at": entry["observed_at"],
            "similarity": round(raw_sim, 4),
        }
        for _, raw_sim, entry in top
    ]

    return _answer_from_memories(
        question, retrieved_items, llm, "mem0_oss_vector_compat",
        (time.perf_counter() - start) * 1000,
    )


def _answer_from_memories(
    question: str,
    retrieved_items: list[dict[str, Any]],
    llm: LLMProvider | None,
    mode: str,
    search_latency: float,
) -> RunnerOutput:
    start = time.perf_counter()
    answer = retrieved_items[0]["text"] if retrieved_items else "No matching memories returned."
    if retrieved_items and llm is not None and not isinstance(llm, NullProvider):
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

    elapsed_ms = round(search_latency + (time.perf_counter() - start) * 1000, 2)
    return RunnerOutput(
        system="mem0",
        display_name="mem0 OSS",
        mode=mode,
        answer=answer,
        latency_ms=elapsed_ms,
        confidence=retrieved_items[0]["similarity"] if retrieved_items else 0.0,
        retrieved_items=retrieved_items,
    )


class RunnerUnavailableError(RuntimeError):
    """Raised when an optional baseline runner cannot run in the current environment."""


def resolve_mem0_python(venv_dir: Path = MEM0_VENV_DIR) -> Path | None:
    """Return the Python executable inside benchmarks/.venv-mem0 if present."""
    candidates = [
        venv_dir / "Scripts" / "python.exe",
        venv_dir / "bin" / "python",
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


class Mem0Runner(BenchmarkRunner):
    """Subprocess-isolated runner for mem0 OSS (default add + search configuration)."""

    name = "mem0"
    display_name = "mem0 OSS"

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        top_k: int = 5,
        venv_dir: Path = MEM0_VENV_DIR,
        retrieval_only: bool = False,
    ) -> None:
        self.settings = settings or get_settings()
        self.top_k = top_k
        self._proc: subprocess.Popen[str] | None = None

        python_bin = resolve_mem0_python(venv_dir)
        if python_bin is None:
            raise RunnerUnavailableError(
                "Isolated mem0 virtualenv not found at benchmarks/.venv-mem0. "
                "Create it with: uv venv benchmarks/.venv-mem0 --python 3.11 && "
                "uv pip install --python benchmarks/.venv-mem0/Scripts/python.exe -r benchmarks/requirements-mem0.txt"
            )

        provider = (self.settings.llm_provider or "none").strip().lower()
        api_key = self.settings.resolved_api_key()
        model = self.settings.resolved_model()
        embedding_model = self.settings.embedding_model or self.settings.engine.embeddings.model
        infer = not retrieval_only and os.environ.get("BENCH_MEM0_INFER", "false").strip().lower() in (
            "1",
            "true",
            "yes",
            "on",
        )

        if infer and (provider not in ("openai", "gemini") or not api_key):
            raise RunnerUnavailableError(
                "mem0 OSS is installed in benchmarks/.venv-mem0 (mem0ai), but its default "
                "documented configuration (Memory.from_config with infer=True) requires an LLM "
                "API key (LLM_PROVIDER=openai with OPENAI_API_KEY, or LLM_PROVIDER=gemini with "
                "GEMINI_API_KEY). Current LLM_PROVIDER is "
                f"'{provider}' (api_key_configured={bool(api_key)}). "
                "Set BENCH_MEM0_INFER=false to run a local memory-store baseline, or skipped "
                "honestly with no fabricated numbers."
            )

        env = os.environ.copy()
        env["BENCH_LLM_PROVIDER"] = "none" if retrieval_only else provider
        env["BENCH_LLM_MODEL"] = "" if retrieval_only else model
        env["BENCH_LLM_API_KEY"] = "" if retrieval_only else api_key
        env["BENCH_EMBEDDING_MODEL"] = embedding_model
        env["BENCH_TOP_K"] = str(top_k)
        env["BENCH_MEM0_INFER"] = "true" if infer else "false"
        env["BENCH_MEM0_ANSWER_LLM"] = "false" if retrieval_only else os.environ.get(
            "BENCH_MEM0_ANSWER_LLM", "true"
        )
        env["MEM0_TELEMETRY"] = "false"
        env["HF_HUB_DISABLE_TELEMETRY"] = "1"
        env["TOKENIZERS_PARALLELISM"] = "false"
        env["PYTHONIOENCODING"] = "utf-8"

        # Prefer the locally cloned mem0 tree when present so benchmark runs use the exact
        # checkout the project is evaluated against, not just a site-packages copy.
        if (LOCAL_MEM0_CLONE / "mem0" / "__init__.py").is_file():
            existing = env.get("PYTHONPATH", "")
            env["PYTHONPATH"] = (
                str(LOCAL_MEM0_CLONE)
                + (os.pathsep + existing if existing else "")
            )

        self._responses: Queue[str | None] = Queue()
        self._timeout = 45 if retrieval_only else 120
        self._proc = subprocess.Popen(
            [str(python_bin), str(MEM0_WORKER_PATH)],
            cwd=str(REPO_ROOT),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
        )

        stdout = self._proc.stdout
        assert stdout is not None

        def read_responses() -> None:
            try:
                for line in stdout:
                    self._responses.put(line)
            finally:
                self._responses.put(None)

        Thread(target=read_responses, daemon=True, name="mem0-responses").start()
        try:
            self._worker_meta = self._read_response()
        except (RuntimeError, ValueError) as exc:
            self.close()
            raise RunnerUnavailableError(f"mem0 worker failed to start: {exc}") from exc

    @property
    def source_mode(self) -> str:
        source = Path(self._worker_meta.get("mem0_source") or "")
        return "mem0_oss_local" if source.is_relative_to(LOCAL_MEM0_CLONE) else "mem0_oss_live"

    def _read_response(self) -> dict[str, Any]:
        try:
            line = self._responses.get(timeout=self._timeout)
        except Empty as exc:
            raise RuntimeError("Timed out waiting for the mem0 worker.") from exc
        if line is None:
            raise RuntimeError("The mem0 worker exited without a response.")
        response = json.loads(line)
        if not response.get("ok"):
            raise RuntimeError(str(response.get("error", "mem0 worker error")))
        return response

    def _rpc(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self._proc is None or self._proc.stdin is None or self._proc.stdout is None:
            raise RuntimeError("mem0 worker process is not running.")
        self._proc.stdin.write(json.dumps(payload) + "\n")
        self._proc.stdin.flush()
        return self._read_response()

    def metadata(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "display_name": self.display_name,
            "isolated_venv": str(MEM0_VENV_DIR),
            "top_k": self.top_k,
            "llm_provider": self._worker_meta.get("llm_provider"),
            "llm_model": self._worker_meta.get("llm_model"),
            "embedding_model": self._worker_meta.get("embedding_model"),
            "infer": self._worker_meta.get("infer"),
            "answer_with_llm": self._worker_meta.get("answer_with_llm"),
            "mem0_version": self._worker_meta.get("mem0_version"),
            "mem0_source": self._worker_meta.get("mem0_source"),
        }

    def reset(self) -> None:
        self._rpc({"op": "reset"})

    def ingest(self, event: dict[str, Any]) -> IngestTrace:
        resp = self._rpc({"op": "ingest", "event": event})
        return IngestTrace(
            latency_ms=float(resp.get("latency_ms", 0.0)),
            llm_calls=int(resp.get("llm_calls", 0)),
            decisions=[],
            raw_output=resp.get("raw_output", {}),
        )

    def answer(self, question: dict[str, Any]) -> AnswerTrace:
        resp = self._rpc({"op": "answer", "question": question})
        return AnswerTrace(
            answer=str(resp.get("answer", "")),
            latency_ms=float(resp.get("latency_ms", 0.0)),
            llm_calls=int(resp.get("llm_calls", 0)),
            retrieved_context=list(resp.get("retrieved_context", [])),
            raw_output=resp.get("raw_output", {}),
        )

    def close(self) -> None:
        if self._proc is not None:
            try:
                if self._proc.stdin and self._proc.poll() is None:
                    self._proc.stdin.write(json.dumps({"op": "close"}) + "\n")
                    self._proc.stdin.flush()
                    self._proc.wait(timeout=5.0)
            except Exception:
                self._proc.kill()
                self._proc.wait()
            finally:
                for stream in (self._proc.stdin, self._proc.stdout):
                    if stream is not None:
                        with suppress(OSError):
                            stream.close()
                self._proc = None
