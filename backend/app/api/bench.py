"""POST /bench/run (async job with status) and GET /bench/results endpoints."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.config import REPO_ROOT
from app.store.models import new_id, utc_now_iso

router = APIRouter(prefix="/bench", tags=["benchmark"])

RESULTS_DIR = REPO_ROOT / "benchmarks" / "results"
LATEST_RESULTS_PATH = RESULTS_DIR / "latest.json"
BENCH_SCRIPT_PATH = REPO_ROOT / "benchmarks" / "run_bench.py"


class BenchRunRequest(BaseModel):
    """Optional configuration overrides for triggering a benchmark run."""

    runs: int = Field(default=3, ge=1, le=10)
    systems: list[str] | None = Field(
        default=None,
        description="Subset of systems to run: memorymesh, vector_rag, mem0",
    )
    limit: int | None = Field(
        default=None,
        ge=1,
        le=200,
        description="Optional scenario limit for quick smoke tests",
    )


class BenchJobStatus(BaseModel):
    """Live status of an asynchronous benchmark execution job."""

    job_id: str
    status: str  # idle | queued | running | completed | failed
    runs: int = 3
    systems: list[str] = Field(default_factory=list)
    limit: int | None = None
    started_at: str | None = None
    finished_at: str | None = None
    progress: str = ""
    error: str | None = None
    already_running: bool = False


class _BenchJobManager:
    """Thread-safe manager tracking async benchmark subprocess jobs."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, BenchJobStatus] = {}
        self._latest_job_id: str | None = None

    def get_latest(self) -> BenchJobStatus:
        with self._lock:
            if self._latest_job_id and self._latest_job_id in self._jobs:
                return self._jobs[self._latest_job_id].model_copy()
            return BenchJobStatus(job_id="none", status="idle", progress="No benchmark job started.")

    def get_job(self, job_id: str) -> BenchJobStatus | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return job.model_copy() if job is not None else None

    def start_job(self, req: BenchRunRequest) -> BenchJobStatus:
        with self._lock:
            if self._latest_job_id and self._latest_job_id in self._jobs:
                current = self._jobs[self._latest_job_id]
                if current.status in ("queued", "running"):
                    return current.model_copy(update={"already_running": True})

            job_id = new_id("bench")
            requested_systems = req.systems or ["memorymesh", "vector_rag", "mem0"]
            job = BenchJobStatus(
                job_id=job_id,
                status="queued",
                runs=req.runs,
                systems=requested_systems,
                limit=req.limit,
                started_at=utc_now_iso(),
                progress="Queued benchmark execution.",
            )
            self._jobs[job_id] = job
            self._latest_job_id = job_id

        worker = threading.Thread(
            target=self._run_subprocess,
            args=(job_id, req),
            daemon=True,
            name=f"memorymesh-{job_id}",
        )
        worker.start()
        return job.model_copy()

    def _update(self, job_id: str, **updates: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is not None:
                self._jobs[job_id] = job.model_copy(update=updates)

    def _run_subprocess(self, job_id: str, req: BenchRunRequest) -> None:
        self._update(job_id, status="running", progress="Executing ConflictBench-mini benchmark...")
        cmd = [
            sys.executable,
            str(BENCH_SCRIPT_PATH),
            "--runs",
            str(req.runs),
        ]
        if req.systems:
            cmd.extend(["--systems", ",".join(req.systems)])
        if req.limit is not None:
            cmd.extend(["--limit", str(req.limit)])

        try:
            proc = subprocess.run(
                cmd,
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                stderr_tail = (proc.stderr or proc.stdout or "").strip()[-1200:]
                self._update(
                    job_id,
                    status="failed",
                    finished_at=utc_now_iso(),
                    progress="Benchmark process exited with an error.",
                    error=stderr_tail or f"Exit code {proc.returncode}",
                )
                return

            self._update(
                job_id,
                status="completed",
                finished_at=utc_now_iso(),
                progress="Benchmark completed and results saved to benchmarks/results/latest.json.",
                error=None,
            )
        except Exception as exc:
            self._update(
                job_id,
                status="failed",
                finished_at=utc_now_iso(),
                progress="Benchmark failed unexpectedly.",
                error=str(exc),
            )


_job_manager = _BenchJobManager()


def get_results_path(request: Request | None = None) -> Path:
    """Resolve the saved benchmark results JSON path (overridable on app.state for tests)."""
    if request is not None:
        custom = getattr(request.app.state, "bench_results_path", None)
        if custom is not None:
            return Path(custom)
    return LATEST_RESULTS_PATH


@router.post("/run", response_model=BenchJobStatus, status_code=status.HTTP_202_ACCEPTED)
def trigger_benchmark(payload: BenchRunRequest | None = None) -> BenchJobStatus:
    """Trigger an asynchronous ConflictBench-mini run and return job status."""
    req = payload or BenchRunRequest()
    return _job_manager.start_job(req)


@router.get("/status", response_model=BenchJobStatus)
def get_latest_bench_status() -> BenchJobStatus:
    """Return the status of the most recent asynchronous benchmark job."""
    return _job_manager.get_latest()


@router.get("/jobs/{job_id}", response_model=BenchJobStatus)
def get_bench_job_status(job_id: str) -> BenchJobStatus:
    """Return the status of a specific benchmark job by ID."""
    job = _job_manager.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Benchmark job '{job_id}' not found.")
    return job


@router.get("/results")
def get_benchmark_results(request: Request) -> dict[str, Any]:
    """Read and return the latest saved ConflictBench-mini benchmark results JSON."""
    results_path = get_results_path(request)
    if not results_path.exists():
        raise HTTPException(
            status_code=404,
            detail=(
                f"No benchmark results found at {results_path}. "
                "Run 'make bench' or POST /bench/run to generate results."
            ),
        )
    try:
        data = json.loads(results_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=500, detail=f"Saved benchmark results JSON is malformed: {exc}"
        ) from exc

    if isinstance(data, dict):
        data["job"] = _job_manager.get_latest().model_dump(mode="json")
    return data
