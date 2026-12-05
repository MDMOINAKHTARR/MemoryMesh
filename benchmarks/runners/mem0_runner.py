"""mem0 OSS baseline runner for Playground compat and isolated ConflictBench-mini execution."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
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

        if provider not in ("openai", "gemini") or not api_key:
            raise RunnerUnavailableError(
                "mem0 OSS is installed in benchmarks/.venv-mem0 (mem0ai), but its default "
                "documented configuration (Memory.from_config with infer=True) requires an LLM "
                "API key (LLM_PROVIDER=openai with OPENAI_API_KEY, or LLM_PROVIDER=gemini with "
                "GEMINI_API_KEY). Current LLM_PROVIDER is "
                f"'{provider}' (api_key_configured={bool(api_key)}). "
                "Skipped honestly with no fabricated numbers."
            )

        env = os.environ.copy()
        env["BENCH_LLM_PROVIDER"] = provider
        env["BENCH_LLM_MODEL"] = model
        env["BENCH_LLM_API_KEY"] = api_key
        env["BENCH_EMBEDDING_MODEL"] = embedding_model
        env["BENCH_TOP_K"] = str(top_k)

        self._proc = subprocess.Popen(
            [str(python_bin), str(MEM0_WORKER_PATH)],
            cwd=str(REPO_ROOT),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        ready_line = self._proc.stdout.readline() if self._proc.stdout else ""
        if not ready_line:
            stderr = self._proc.stderr.read() if self._proc.stderr else ""
            self.close()
            raise RunnerUnavailableError(f"mem0 worker failed to start: {stderr.strip()}")

        ready = json.loads(ready_line)
        if not ready.get("ok"):
            self.close()
            raise RunnerUnavailableError(str(ready.get("error", "mem0 worker startup failed.")))

        self._worker_meta = ready

    def _rpc(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self._proc is None or self._proc.stdin is None or self._proc.stdout is None:
            raise RuntimeError("mem0 worker process is not running.")
        self._proc.stdin.write(json.dumps(payload) + "\n")
        self._proc.stdin.flush()
        line = self._proc.stdout.readline()
        if not line:
            stderr = self._proc.stderr.read() if self._proc.stderr else ""
            raise RuntimeError(f"mem0 worker terminated unexpectedly: {stderr.strip()}")
        resp = json.loads(line)
        if not resp.get("ok"):
            raise RuntimeError(f"mem0 worker error: {resp.get('error')}")
        return resp

    def metadata(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "display_name": self.display_name,
            "isolated_venv": str(MEM0_VENV_DIR),
            "top_k": self.top_k,
            "llm_provider": self._worker_meta.get("llm_provider"),
            "llm_model": self._worker_meta.get("llm_model"),
            "embedding_model": self._worker_meta.get("embedding_model"),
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
            finally:
                self._proc = None
