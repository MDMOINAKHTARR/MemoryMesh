"""Playground comparison endpoints (GET /bench/scenarios and POST /bench/playground)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.config import REPO_ROOT
from app.engine.retriever import parse_scope_param
from app.store.models import Status

# Ensure repository root is importable when uvicorn is launched from backend/.
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmarks.runners import (  # noqa: E402
    BenchmarkFact,
    BenchmarkScenario,
    evaluate_staleness,
    load_scenarios,
    run_mem0_baseline,
    run_memorymesh,
    run_vector_rag,
)

router = APIRouter(prefix="/bench", tags=["playground"])


class PlaygroundRequest(BaseModel):
    """Input payload for POST /bench/playground."""

    question: str = Field(..., min_length=1)
    scenario_id: str | None = Field(
        default=None,
        description="ConflictBench-mini scenario ID, or null to query the live store.",
    )
    as_of: str | None = Field(
        default=None,
        description="Optional ISO-8601 date/timestamp for point-in-time queries.",
    )
    scope: dict[str, str] | str | None = None


class PlaygroundColumnResult(BaseModel):
    """Single system column in the Playground side-by-side comparison."""

    system: Literal["memorymesh", "mem0", "vector_rag"]
    display_name: str
    mode: str
    answer: str
    latency_ms: float
    confidence: float | None = None
    is_stale: bool = False
    is_correct: bool | None = None
    stale_value: str | None = None
    superseded_by: str | None = None
    stale_reason: str | None = None
    retrieved_items: list[dict[str, Any]] = Field(default_factory=list)
    open_conflicts: list[dict[str, Any]] = Field(default_factory=list)
    decisions: list[dict[str, Any]] = Field(default_factory=list)


class PlaygroundResponse(BaseModel):
    """Side-by-side comparison response returned by POST /bench/playground."""

    question: str
    as_of: str | None = None
    scope: dict[str, str] = Field(default_factory=dict)
    scenario: dict[str, Any] | None = None
    expected_value: str | None = None
    stale_values: list[str] = Field(default_factory=list)
    columns: list[PlaygroundColumnResult] = Field(default_factory=list)


def _find_scenario(scenario_id: str) -> BenchmarkScenario:
    for scenario in load_scenarios():
        if scenario.id == scenario_id:
            return scenario
    raise HTTPException(
        status_code=404,
        detail=f"Benchmark scenario not found: {scenario_id}",
    )


def _resolve_expected_and_stale(
    scenario: BenchmarkScenario,
    question: str,
    as_of: str | None,
    mm_top_object: str | None,
    scope: dict[str, str],
) -> tuple[str | None, list[str]]:
    """Determine expected ground truth and stale/superseded values for a scenario query."""
    all_values = list(dict.fromkeys([scenario.expected_current, *scenario.stale_values]))

    if as_of:
        for preset in scenario.as_of_presets:
            if preset.as_of == as_of:
                stale = [v for v in all_values if v.lower() != preset.expected.lower()]
                return preset.expected, stale
        if mm_top_object:
            stale = [v for v in all_values if v.lower() != mm_top_object.lower()]
            return mm_top_object, stale

    # Handle context-scoped scenario when the user switches question/scope from staging to prod.
    if scenario.category == "context_scoped":
        q_lower = question.lower()
        target_env = scope.get("env") or (
            "prod" if ("prod" in q_lower or "production" in q_lower) else (
                "staging" if "staging" in q_lower else None
            )
        )
        if target_env == "prod" and scenario.id == "context_scoped_postgres":
            return "16", ["14"]
        if target_env == "staging" and scenario.id == "context_scoped_postgres":
            return "14", ["16"]

    return scenario.expected_current, list(scenario.stale_values)


def _facts_from_live_store(request: Request) -> list[BenchmarkFact]:
    store = request.app.state.store
    claims = store.claims.list_all()
    return [
        BenchmarkFact(
            text=c.raw_text,
            source=c.source_id,
            source_type="official",
            observed_at=c.observed_at,
            scope={str(k): str(v) for k, v in c.scope.items()},
        )
        for c in claims
    ]


@router.get("/scenarios")
def list_playground_scenarios() -> list[dict[str, Any]]:
    """Return real ConflictBench-mini scenarios for the Playground scenario picker."""
    return [s.to_dict() for s in load_scenarios()]


@router.post("/playground", response_model=PlaygroundResponse)
def run_playground(
    payload: PlaygroundRequest,
    request: Request,
) -> PlaygroundResponse:
    """Run MemoryMesh, mem0 OSS, and Plain Vector RAG side by side on a scenario or live store."""
    settings = request.app.state.settings
    embeddings = request.app.state.embeddings
    llm = request.app.state.llm
    live_store = request.app.state.store

    parsed_scope = parse_scope_param(payload.scope, settings)
    scenario: BenchmarkScenario | None = (
        _find_scenario(payload.scenario_id) if payload.scenario_id else None
    )

    if scenario is not None:
        facts = scenario.facts
        mm_out = run_memorymesh(
            facts=facts,
            question=payload.question,
            embeddings=embeddings,
            llm=llm,
            settings=settings,
            as_of=payload.as_of,
            scope=parsed_scope or None,
        )
        mm_top_obj = (
            str(mm_out.retrieved_items[0]["text"].split("=", 1)[-1]).strip()
            if mm_out.retrieved_items and "=" in str(mm_out.retrieved_items[0].get("text", ""))
            else None
        )
        expected_val, stale_vals = _resolve_expected_and_stale(
            scenario,
            payload.question,
            payload.as_of,
            mm_top_obj,
            parsed_scope,
        )
    else:
        facts = _facts_from_live_store(request)
        mm_out = run_memorymesh(
            facts=None,
            question=payload.question,
            embeddings=embeddings,
            llm=llm,
            settings=settings,
            live_store=live_store,
            as_of=payload.as_of,
            scope=parsed_scope or None,
        )
        expected_val = None
        stale_vals = []
        if mm_out.retrieved_items:
            top_id = mm_out.retrieved_items[0].get("id")
            top_claim = live_store.claims.get(top_id) if top_id else None
            if top_claim is not None:
                expected_val = top_claim.object
                siblings = live_store.claims.list_all(
                    subject=top_claim.subject,
                    predicate=top_claim.predicate,
                )
                stale_vals = list(
                    dict.fromkeys(
                        c.object
                        for c in siblings
                        if c.id != top_claim.id
                        and c.object.lower() != top_claim.object.lower()
                        and c.status
                        in {Status.HISTORICAL, Status.REJECTED, Status.QUARANTINED}
                    )
                )

    mem0_out = run_mem0_baseline(
        facts=facts,
        question=payload.question,
        embeddings=embeddings,
        llm=llm,
        mem0=request.app.state.mem0_index,
    )
    rag_out = run_vector_rag(
        facts=facts,
        question=payload.question,
        embeddings=embeddings,
        llm=llm,
    )

    columns: list[PlaygroundColumnResult] = []
    for out in (mm_out, mem0_out, rag_out):
        verdict = evaluate_staleness(
            out.answer,
            expected_value=expected_val,
            stale_values=stale_vals,
            as_of=payload.as_of,
        )
        columns.append(
            PlaygroundColumnResult(
                system=out.system,  # type: ignore[arg-type]
                display_name=out.display_name,
                mode=out.mode,
                answer=out.answer,
                latency_ms=out.latency_ms,
                confidence=out.confidence,
                is_stale=verdict.is_stale,
                is_correct=verdict.is_correct,
                stale_value=verdict.stale_value,
                superseded_by=verdict.superseded_by,
                stale_reason=verdict.stale_reason,
                retrieved_items=out.retrieved_items,
                open_conflicts=out.open_conflicts,
                decisions=out.decisions,
            )
        )

    return PlaygroundResponse(
        question=payload.question,
        as_of=payload.as_of,
        scope=parsed_scope,
        scenario=scenario.to_dict() if scenario else None,
        expected_value=expected_val,
        stale_values=stale_vals,
        columns=columns,
    )
