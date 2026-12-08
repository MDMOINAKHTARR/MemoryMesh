"""MemoryMesh runner executing the real conflict-aware engine for Playground and HTTP benchmarks."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings  # noqa: E402
from app.engine.pipeline import ingest  # noqa: E402
from app.engine.retriever import query_memory  # noqa: E402
from app.llm.embeddings import EmbeddingService  # noqa: E402
from app.llm.providers import LLMProvider  # noqa: E402
from app.store.db import Database  # noqa: E402
from app.store.models import SourceType  # noqa: E402
from app.store.repositories import Store  # noqa: E402
from benchmarks.runners.base import (  # noqa: E402
    AnswerTrace,
    BenchmarkFact,
    BenchmarkRunner,
    IngestTrace,
    RunnerOutput,
)


def _run_playground_query(
    *,
    question: str,
    store: Store,
    embeddings: EmbeddingService,
    settings: Settings,
    llm: LLMProvider,
    scope: dict[str, str] | None,
    as_of: str | None,
) -> Any:
    """Invoke query_memory with stringified scope compatible with retriever.query_memory."""
    scope_arg = json.dumps(scope) if scope else None
    return query_memory(
        q=question,
        store=store,
        embeddings=embeddings,
        settings=settings,
        llm=llm,
        scope=scope_arg,
        as_of=as_of,
    )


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
        result = _run_playground_query(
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
        result = _run_playground_query(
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
            "score": getattr(c, "score", c.rank_score),
        }
        for c in result.supporting_claims
        if c.id in result.answer_claim_ids
    ][:5]
    open_conflicts = [
        {
            "review_item_id": oc.review_item_id or oc.review_id,
            "claim_id": oc.claim_id or oc.new_claim_id,
            "object": oc.object or oc.new_object,
            "source_id": oc.source_id or oc.new_source_id,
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


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class MemoryMeshRunner(BenchmarkRunner):
    """Runs MemoryMesh via POST /demo/reset, POST /ingest, and GET /query."""

    name = "memorymesh"
    display_name = "MemoryMesh"

    def __init__(
        self,
        base_url: str | None = None,
        *,
        timeout_seconds: float = 30.0,
        startup_timeout_seconds: float = 60.0,
    ) -> None:
        self._owns_server = base_url is None
        self._proc: subprocess.Popen[str] | None = None
        self._temp_dir: tempfile.TemporaryDirectory[str] | None = None
        self._timeout = timeout_seconds

        if base_url is not None:
            self.base_url = base_url.rstrip("/")
        else:
            port = _find_free_port()
            self.base_url = f"http://127.0.0.1:{port}"
            self._start_managed_server(port, startup_timeout_seconds)

        self._client = httpx.Client(base_url=self.base_url, timeout=self._timeout)
        self._health = self._fetch_health()

    def _start_managed_server(self, port: int, startup_timeout: float) -> None:
        self._temp_dir = tempfile.TemporaryDirectory(prefix="memorymesh_bench_")
        bench_db = Path(self._temp_dir.name) / "bench.db"

        env = os.environ.copy()
        env["DB_PATH"] = str(bench_db)
        env["API_HOST"] = "127.0.0.1"
        env["API_PORT"] = str(port)

        cmd = [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ]
        self._proc = subprocess.Popen(
            cmd,
            cwd=str(BACKEND_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        deadline = time.perf_counter() + startup_timeout
        last_err = ""
        while time.perf_counter() < deadline:
            if self._proc.poll() is not None:
                stderr = self._proc.stderr.read() if self._proc.stderr else ""
                raise RuntimeError(
                    f"Managed MemoryMesh server exited prematurely (code {self._proc.returncode}): {stderr}"
                )
            try:
                resp = httpx.get(f"{self.base_url}/health", timeout=2.0)
                if resp.status_code == 200:
                    return
            except httpx.HTTPError as exc:
                last_err = str(exc)
            time.sleep(0.25)

        self.close()
        raise RuntimeError(
            f"Timed out waiting for managed MemoryMesh server at {self.base_url}: {last_err}"
        )

    def _fetch_health(self) -> dict[str, Any]:
        resp = self._client.get("/health")
        resp.raise_for_status()
        return dict(resp.json())

    def metadata(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "display_name": self.display_name,
            "transport": "http_api",
            "base_url": self.base_url,
            "managed_server": self._owns_server,
            "llm_provider": self._health.get("llm_provider", "none"),
            "llm_model": self._health.get("llm_model", "none"),
            "embedding_model": self._health.get("embedding_model", "all-MiniLM-L6-v2"),
        }

    def reset(self) -> None:
        resp = self._client.post("/demo/reset")
        resp.raise_for_status()

    def ingest(self, event: dict[str, Any]) -> IngestTrace:
        payload = {
            "text": event["text"],
            "source_id": event["source"],
            "source_type": event["source_type"],
            "observed_at": event["observed_at"],
        }
        t0 = time.perf_counter()
        resp = self._client.post("/ingest", json=payload)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        resp.raise_for_status()
        body = resp.json()
        decisions = [str(d.get("action", "")) for d in body.get("decisions", []) if d.get("action")]
        return IngestTrace(
            latency_ms=round(elapsed_ms, 3),
            llm_calls=int(body.get("llm_calls", 0)),
            decisions=decisions,
            raw_output=body,
        )

    def answer(self, question: dict[str, Any]) -> AnswerTrace:
        params: dict[str, str] = {"q": question["text"]}
        if question.get("as_of"):
            params["as_of"] = str(question["as_of"])
        if question.get("scope"):
            params["scope"] = json.dumps(question["scope"], sort_keys=True)

        t0 = time.perf_counter()
        resp = self._client.get("/query", params=params)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        resp.raise_for_status()
        body = resp.json()
        supporting = body.get("supporting_claims", [])
        context = [
            f"{c.get('subject')} {c.get('predicate')}={c.get('object')} ({c.get('status')})"
            for c in supporting[:5]
        ]
        if body.get("answer_source") == "llm" or not supporting:
            answer_text = str(body.get("answer", ""))
        else:
            answer_text = str(supporting[0].get("object", body.get("answer", "")))
        return AnswerTrace(
            answer=answer_text,
            latency_ms=round(elapsed_ms, 3),
            llm_calls=int(body.get("llm_calls", 0)),
            retrieved_context=context,
            raw_output=body,
        )

    def close(self) -> None:
        if hasattr(self, "_client"):
            self._client.close()
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            self._proc = None
        if self._temp_dir is not None:
            self._temp_dir.cleanup()
            self._temp_dir = None
