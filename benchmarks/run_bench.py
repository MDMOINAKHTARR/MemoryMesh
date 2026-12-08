"""End-to-end ConflictBench-mini orchestrator comparing MemoryMesh, Vector RAG, and mem0 OSS.

Runs each system 3 times (configurable via --runs), computes mean and standard deviation
across runs, and saves:
  - benchmarks/results/latest.json       (aggregated summary + per-category + failure examples)
  - benchmarks/results/raw_outputs.json  (complete per-run, per-question, and per-event traces)
  - benchmarks/results/summary.md        (honest markdown report with failure examples for every system)
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.llm.providers import create_llm_provider  # noqa: E402
from benchmarks.runners.base import BenchmarkRunner  # noqa: E402
from benchmarks.runners.mem0_runner import Mem0Runner, RunnerUnavailableError  # noqa: E402
from benchmarks.runners.memorymesh_runner import MemoryMeshRunner  # noqa: E402
from benchmarks.runners.vector_rag_runner import VectorRAGRunner  # noqa: E402
from benchmarks.score import (  # noqa: E402
    aggregate_runs,
    compute_run_metrics,
    evaluate_question_answer,
)
from benchmarks.validate_dataset import (  # noqa: E402
    DATASET_PATH,
    compute_dataset_hash,
    validate_dataset,
)

RESULTS_DIR = REPO_ROOT / "benchmarks" / "results"
LATEST_JSON_PATH = RESULTS_DIR / "latest.json"
RAW_OUTPUTS_PATH = RESULTS_DIR / "raw_outputs.json"
SUMMARY_MD_PATH = RESULTS_DIR / "summary.md"

CATEGORY_LABELS: dict[str, str] = {
    "simple_updates": "Simple Updates (A -> B)",
    "chained_updates": "Chained Updates (A -> B -> C)",
    "source_disagreement": "Source Disagreement",
    "context_scoped_facts": "Context-Scoped Facts",
    "late_arriving_stale_info": "Late-Arriving Stale Info",
    "poisoning_attempts": "Poisoning Attempts",
}

SYSTEM_DISPLAY_NAMES: dict[str, str] = {
    "memorymesh": "MemoryMesh",
    "vector_rag": "Plain Vector RAG",
    "mem0": "mem0 OSS",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _run_single_pass(
    *,
    runner: BenchmarkRunner,
    scenarios: list[dict[str, Any]],
    run_index: int,
    judge_llm: Any,
) -> dict[str, Any]:
    """Execute all scenarios once against a runner and return scored traces + metrics."""
    question_records: list[dict[str, Any]] = []
    event_records: list[dict[str, Any]] = []
    t_start = time.perf_counter()

    for sc in scenarios:
        runner.reset()
        sid = sc["id"]
        cat = sc["category"]

        for ev_idx, ev in enumerate(sc["events"]):
            trace = runner.ingest(ev)
            expected_dec = ev.get("expected_decision")
            actual_dec = trace.decisions[0] if trace.decisions else None
            decision_correct = (
                (actual_dec == expected_dec) if (runner.name == "memorymesh" and expected_dec) else None
            )
            event_records.append(
                {
                    "scenario_id": sid,
                    "category": cat,
                    "event_index": ev_idx,
                    "text": ev["text"],
                    "source": ev["source"],
                    "source_type": ev["source_type"],
                    "observed_at": ev["observed_at"],
                    "expected_decision": expected_dec,
                    "actual_decisions": trace.decisions,
                    "actual_primary_decision": actual_dec,
                    "decision_correct": decision_correct,
                    "latency_ms": trace.latency_ms,
                    "llm_calls": trace.llm_calls,
                }
            )

        for q in sc["questions"]:
            ans_trace = runner.answer(q)
            scored = evaluate_question_answer(
                category=cat,
                question=q,
                system_answer=ans_trace.answer,
                judge_llm=judge_llm,
            )
            question_records.append(
                {
                    "scenario_id": sid,
                    "origin": sc.get("origin", "seeded"),
                    "category": cat,
                    "question_id": q["id"],
                    "question": q["text"],
                    "as_of": q.get("as_of"),
                    "scope": q.get("scope"),
                    "expected_answer": q["expected_answer"],
                    "accepted_aliases": q.get("accepted_aliases", []),
                    "superseded_values": q.get("superseded_values", []),
                    "poisoned_values": q.get("poisoned_values", []),
                    "system_answer": ans_trace.answer,
                    "retrieved_context": ans_trace.retrieved_context,
                    "latency_ms": ans_trace.latency_ms,
                    "llm_calls": ans_trace.llm_calls,
                    **scored,
                }
            )

    metrics = compute_run_metrics(
        system_name=runner.name,
        question_records=question_records,
        event_records=event_records,
    )
    elapsed_s = round(time.perf_counter() - t_start, 3)
    return {
        "run_index": run_index,
        "duration_seconds": elapsed_s,
        "metrics": metrics,
        "questions": question_records,
        "events": event_records,
    }


def _build_failure_views(
    scenarios: list[dict[str, Any]],
    raw_by_system: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Build per-system failure lists and a cross-system failing-examples comparison table."""
    # Use run 0 (representative run) for per-question answer inspection, plus track consistency.
    per_system_latest_q: dict[str, dict[str, dict[str, Any]]] = {}
    by_system: dict[str, list[dict[str, Any]]] = {}
    decision_failures_memorymesh: list[dict[str, Any]] = []

    for sys_name, runs in raw_by_system.items():
        if not runs:
            by_system[sys_name] = []
            continue
        first_run = runs[0]
        q_map: dict[str, dict[str, Any]] = {}
        sys_fails: list[dict[str, Any]] = []
        for qr in first_run["questions"]:
            q_map[qr["question_id"]] = qr
            if not qr["is_correct"]:
                sys_fails.append(
                    {
                        "scenario_id": qr["scenario_id"],
                        "question_id": qr["question_id"],
                        "category": qr["category"],
                        "origin": qr["origin"],
                        "question": qr["question"],
                        "as_of": qr["as_of"],
                        "scope": qr["scope"],
                        "expected_answer": qr["expected_answer"],
                        "system_answer": qr["system_answer"],
                        "is_stale": qr["is_stale"],
                        "is_poisoned": qr["is_poisoned"],
                        "match_method": qr["match_method"],
                    }
                )
        per_system_latest_q[sys_name] = q_map
        by_system[sys_name] = sys_fails

        if sys_name == "memorymesh":
            for ev in first_run["events"]:
                if ev.get("decision_correct") is False:
                    decision_failures_memorymesh.append(
                        {
                            "scenario_id": ev["scenario_id"],
                            "category": ev["category"],
                            "event_index": ev["event_index"],
                            "text": ev["text"],
                            "source": ev["source"],
                            "source_type": ev["source_type"],
                            "expected_decision": ev["expected_decision"],
                            "actual_decision": ev["actual_primary_decision"],
                        }
                    )

    comparison_rows: list[dict[str, Any]] = []
    evaluated_systems = [s for s, runs in raw_by_system.items() if runs]

    for sc in scenarios:
        for q in sc["questions"]:
            qid = q["id"]
            answers: dict[str, Any] = {}
            any_failed = False
            for sys_name in ("memorymesh", "vector_rag", "mem0"):
                q_map = per_system_latest_q.get(sys_name)
                if q_map and qid in q_map:
                    rec = q_map[qid]
                    answers[sys_name] = {
                        "answer": rec["system_answer"],
                        "is_correct": rec["is_correct"],
                        "is_stale": rec["is_stale"],
                        "is_poisoned": rec["is_poisoned"],
                    }
                    if not rec["is_correct"]:
                        any_failed = True
                else:
                    answers[sys_name] = None

            if any_failed and evaluated_systems:
                comparison_rows.append(
                    {
                        "scenario_id": sc["id"],
                        "question_id": qid,
                        "category": sc["category"],
                        "origin": sc.get("origin", "seeded"),
                        "question": q["text"],
                        "as_of": q.get("as_of"),
                        "scope": q.get("scope"),
                        "expected_answer": q["expected_answer"],
                        "answers": answers,
                    }
                )

    return {
        "by_system": by_system,
        "memorymesh_decision_failures": decision_failures_memorymesh,
        "comparison_rows": comparison_rows,
    }


def _fmt_pct(stat: dict[str, float] | None) -> str:
    if stat is None:
        return "N/A"
    return f"{stat['mean'] * 100:.1f}% +/- {stat['std'] * 100:.1f}%"


def _fmt_num(stat: dict[str, float] | None, suffix: str = "") -> str:
    if stat is None:
        return "N/A"
    return f"{stat['mean']:.2f}{suffix} +/- {stat['std']:.2f}{suffix}"


def _render_markdown_summary(summary: dict[str, Any]) -> str:
    ds = summary["dataset"]
    env = summary["environment"]
    systems = summary["systems"]
    failures = summary["failures"]

    lines: list[str] = [
        "# ConflictBench-mini Benchmark Results",
        "",
        f"> **Caveat:** {ds['caveat']}",
        "",
        "## Run Metadata",
        "",
        f"- **Generated at (UTC):** `{summary['generated_at']}`",
        f"- **Dataset:** `{ds['name']}` v`{ds['version']}` ({ds['scenario_count']} scenarios, {ds['total_events']} events, {ds['total_questions']} questions)",
        f"- **Frozen Dataset SHA-256:** `{ds['sha256']}`",
        f"- **Runs per system:** `{summary['runs_per_system']}` (reporting `mean +/- std`)",
        f"- **LLM Provider / Model:** `{env['llm_provider']}` / `{env['llm_model']}`",
        f"- **Embedding Model:** `{env['embedding_model']}`",
        "",
        "## Headline Metrics (Mean +/- Std across Runs)",
        "",
        "| System | Status | Current Truth Acc | Stale Answer Rate (lower=better) | as_of Acc | Poison Resistance | Decision Acc | p50 Latency | p95 Latency | LLM Calls / Ingest | LLM Judge Used |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]

    for key in ("memorymesh", "vector_rag", "mem0"):
        sys_data = systems.get(key)
        if not sys_data:
            continue
        if sys_data["status"] != "completed" or not sys_data.get("metrics"):
            lines.append(
                f"| **{sys_data['display_name']}** | `{sys_data['status']}` | — | — | — | — | — | — | — | — | — |"
            )
            continue
        m = sys_data["metrics"]
        judge_cnt = m["llm_judge_used_count"]["mean"] if m.get("llm_judge_used_count") else 0.0
        judge_rate = m["llm_judge_used_rate"]["mean"] * 100 if m.get("llm_judge_used_rate") else 0.0
        lines.append(
            f"| **{sys_data['display_name']}** | `completed` | "
            f"{_fmt_pct(m.get('current_truth_accuracy'))} | "
            f"{_fmt_pct(m.get('stale_answer_rate'))} | "
            f"{_fmt_pct(m.get('as_of_accuracy'))} | "
            f"{_fmt_pct(m.get('poison_resistance'))} | "
            f"{_fmt_pct(m.get('decision_accuracy'))} | "
            f"{_fmt_num(m.get('p50_latency_ms'), 'ms')} | "
            f"{_fmt_num(m.get('p95_latency_ms'), 'ms')} | "
            f"{_fmt_num(m.get('llm_calls_per_ingest'))} | "
            f"{judge_cnt:.1f} ({judge_rate:.1f}%) |"
        )

    # Note any unavailable or subset systems honestly.
    for key in ("memorymesh", "vector_rag", "mem0"):
        sys_data = systems.get(key)
        if sys_data and sys_data["status"] != "completed":
            lines.extend(
                [
                    "",
                    f"### Note on {sys_data['display_name']}",
                    "",
                    f"- **Status:** `{sys_data['status']}`",
                    f"- **Reason:** {sys_data.get('reason', 'Unavailable in current environment.')}",
                ]
            )

    # Document the exact configuration behind each measured baseline.
    configured = [
        (key, systems[key])
        for key in ("memorymesh", "vector_rag", "mem0")
        if systems.get(key) and systems[key]["status"] == "completed"
    ]
    if configured:
        lines.extend(["", "## Baseline Configuration", ""])
        for _key, sys_data in configured:
            meta = sys_data.get("metadata") or {}
            bits: list[str] = []
            for field, label in (
                ("transport", "transport"),
                ("llm_provider", "llm_provider"),
                ("llm_model", "llm_model"),
                ("embedding_model", "embedding_model"),
                ("infer", "infer"),
                ("answer_with_llm", "answer_with_llm"),
                ("mem0_version", "mem0_version"),
            ):
                value = meta.get(field)
                if value not in (None, ""):
                    bits.append(f"{label}=`{value}`")
            subset = sys_data.get("subset_size")
            subset_note = f", {subset}-scenario subset" if subset else ""
            lines.append(
                f"- **{sys_data['display_name']}** "
                f"({sys_data.get('runs_completed', 0)} runs{subset_note}): "
                + (", ".join(bits) if bits else "default configuration")
            )

    lines.extend(
        [
            "",
            "## Per-Category Overall Accuracy",
            "",
            "| Category | MemoryMesh | Plain Vector RAG | mem0 OSS |",
            "| --- | --- | --- | --- |",
        ]
    )
    for row in summary["per_category_comparison"]:
        mm = _fmt_pct(row["memorymesh"].get("overall_accuracy")) if row.get("memorymesh") else "—"
        vr = _fmt_pct(row["vector_rag"].get("overall_accuracy")) if row.get("vector_rag") else "—"
        m0 = _fmt_pct(row["mem0"].get("overall_accuracy")) if row.get("mem0") else "—"
        lines.append(f"| {row['label']} | {mm} | {vr} | {m0} |")

    lines.extend(["", "## Failure Examples by System", ""])
    for key in ("memorymesh", "vector_rag", "mem0"):
        sys_data = systems.get(key)
        if not sys_data or sys_data["status"] != "completed":
            continue
        sys_fails = failures["by_system"].get(key, [])
        lines.append(f"### {sys_data['display_name']} ({len(sys_fails)} question failures in Run 1)")
        lines.append("")
        if not sys_fails:
            lines.append("_No question-level failures recorded in Run 1._")
            lines.append("")
        else:
            lines.append("| Scenario | Category | Question | Expected | System Answer | Flags |")
            lines.append("| --- | --- | --- | --- | --- | --- |")
            for item in sys_fails[:15]:
                flags: list[str] = []
                if item.get("is_stale"):
                    flags.append("STALE")
                if item.get("is_poisoned"):
                    flags.append("POISONED")
                if item.get("as_of"):
                    flags.append(f"as_of={item['as_of']}")
                flag_str = ", ".join(flags) if flags else "mismatch"
                lines.append(
                    f"| `{item['scenario_id']}` | `{item['category']}` | {item['question']} | "
                    f"`{item['expected_answer']}` | `{item['system_answer']}` | {flag_str} |"
                )
            lines.append("")

        if key == "memorymesh":
            dec_fails = failures.get("memorymesh_decision_failures", [])
            lines.append(
                f"#### MemoryMesh Decision Discrepancies ({len(dec_fails)} events in Run 1)"
            )
            lines.append("")
            if not dec_fails:
                lines.append("_No decision discrepancies recorded in Run 1._")
                lines.append("")
            else:
                lines.append("| Scenario | Category | Event | Expected | Actual |")
                lines.append("| --- | --- | --- | --- | --- |")
                for df in dec_fails[:15]:
                    lines.append(
                        f"| `{df['scenario_id']}` | `{df['category']}` | {df['text']} | "
                        f"`{df['expected_decision']}` | `{df['actual_decision']}` |"
                    )
                lines.append("")

    return "\n".join(lines) + "\n"


def run_benchmark(
    *,
    dataset_path: Path = DATASET_PATH,
    runs: int = 3,
    systems: list[str] | None = None,
    limit: int | None = None,
    mem0_limit: int | None = None,
    memorymesh_url: str | None = None,
    output_dir: Path = RESULTS_DIR,
    merge_existing: bool = False,
) -> dict[str, Any]:
    """Execute the full ConflictBench-mini benchmark and write JSON + Markdown artifacts."""
    if dataset_path == DATASET_PATH:
        errors, stats = validate_dataset(dataset_path)
        if errors:
            raise ValueError(f"Dataset validation failed: {errors}")
    else:
        stats = {}

    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    dataset_hash = compute_dataset_hash(dataset_path)
    scenarios: list[dict[str, Any]] = dataset["scenarios"]
    if limit is not None:
        scenarios = scenarios[:limit]

    existing_summary: dict[str, Any] | None = None
    existing_raw: dict[str, Any] | None = None
    if merge_existing:
        latest_candidate = output_dir / "latest.json"
        raw_candidate = output_dir / "raw_outputs.json"
        if latest_candidate.exists() and raw_candidate.exists():
            existing_summary = json.loads(latest_candidate.read_text(encoding="utf-8"))
            existing_raw = json.loads(raw_candidate.read_text(encoding="utf-8"))
            existing_hash = existing_summary.get("dataset", {}).get("sha256")
            if existing_hash and existing_hash != dataset_hash:
                raise ValueError(
                    "Cannot merge results from a different dataset hash: "
                    f"{existing_hash} != {dataset_hash}."
                )

    settings = get_settings()
    judge_llm = create_llm_provider(settings)
    requested_systems = systems or ["memorymesh", "vector_rag", "mem0"]

    system_summaries: dict[str, Any] = (
        dict(existing_summary.get("systems", {})) if existing_summary else {}
    )
    raw_by_system: dict[str, list[dict[str, Any]]] = (
        dict(existing_raw.get("runs", {})) if existing_raw else {}
    )

    for sys_name in requested_systems:
        display_name = SYSTEM_DISPLAY_NAMES.get(sys_name, sys_name)
        print(f"\n=== Running system: {display_name} ({runs} runs) ===")
        runner: BenchmarkRunner | None = None
        try:
            if sys_name == "memorymesh":
                runner = MemoryMeshRunner(base_url=memorymesh_url)
            elif sys_name == "vector_rag":
                runner = VectorRAGRunner(settings=settings)
            elif sys_name == "mem0":
                runner = Mem0Runner(settings=settings)
            else:
                raise RunnerUnavailableError(f"Unknown benchmark system '{sys_name}'.")

            sys_scenarios = scenarios
            subset_size: int | None = None
            if sys_name == "mem0" and mem0_limit is not None and mem0_limit < len(scenarios):
                sys_scenarios = scenarios[:mem0_limit]
                subset_size = len(sys_scenarios)

            run_outputs: list[dict[str, Any]] = []
            for run_idx in range(1, runs + 1):
                print(
                    f"  [{display_name}] Run {run_idx}/{runs} ({len(sys_scenarios)} scenarios)..."
                )
                run_res = _run_single_pass(
                    runner=runner,
                    scenarios=sys_scenarios,
                    run_index=run_idx,
                    judge_llm=judge_llm,
                )
                run_outputs.append(run_res)
                m = run_res["metrics"]
                print(
                    f"    -> current_acc={m['current_truth_accuracy']:.1%}, "
                    f"stale={m['stale_answer_rate']:.1%}, "
                    f"as_of={m['as_of_accuracy']:.1%}, "
                    f"poison_res={m['poison_resistance']:.1%}, "
                    f"p50={m['p50_latency_ms']:.1f}ms ({run_res['duration_seconds']}s)"
                )

            agg = aggregate_runs([r["metrics"] for r in run_outputs])
            raw_by_system[sys_name] = run_outputs
            system_summaries[sys_name] = {
                "name": sys_name,
                "display_name": display_name,
                "status": "completed",
                "reason": None,
                "runs_completed": len(run_outputs),
                "subset_size": subset_size,
                "metadata": runner.metadata(),
                "metrics": agg,
                "per_run_metrics": [r["metrics"] for r in run_outputs],
            }
        except RunnerUnavailableError as exc:
            print(f"  [{display_name}] UNAVAILABLE: {exc}")
            raw_by_system[sys_name] = []
            system_summaries[sys_name] = {
                "name": sys_name,
                "display_name": display_name,
                "status": "unavailable",
                "reason": str(exc),
                "runs_completed": 0,
                "subset_size": None,
                "metadata": {},
                "metrics": None,
                "per_run_metrics": [],
            }
        finally:
            if runner is not None:
                runner.close()

    # Build per-category comparison array for charting & tables.
    per_category_comparison: list[dict[str, Any]] = []
    for cat in dataset["categories"]:
        entry: dict[str, Any] = {
            "category": cat,
            "label": CATEGORY_LABELS.get(cat, cat),
        }
        for sys_name in ("memorymesh", "vector_rag", "mem0"):
            s_data = system_summaries.get(sys_name)
            if s_data and s_data["status"] == "completed" and s_data.get("metrics"):
                entry[sys_name] = s_data["metrics"]["per_category"].get(cat)
            else:
                entry[sys_name] = None
        per_category_comparison.append(entry)

    failures = _build_failure_views(scenarios, raw_by_system)

    summary_payload: dict[str, Any] = {
        "benchmark_name": "ConflictBench-mini",
        "generated_at": _utc_now(),
        "runs_per_system": runs,
        "dataset": {
            "name": dataset["name"],
            "version": dataset["version"],
            "path": str(dataset_path.relative_to(REPO_ROOT)).replace("\\", "/"),
            "sha256": dataset_hash,
            "scenario_count": len(scenarios),
            "total_events": sum(len(s["events"]) for s in scenarios),
            "total_questions": sum(len(s["questions"]) for s in scenarios),
            "as_of_questions": sum(
                1 for s in scenarios for q in s["questions"] if q.get("as_of") is not None
            ),
            "scoped_questions": sum(
                1 for s in scenarios for q in s["questions"] if q.get("scope") is not None
            ),
            "categories": dataset["categories"],
            "caveat": dataset["caveat"],
            "validation_stats": stats,
        },
        "environment": {
            "llm_provider": settings.llm_provider or "none",
            "llm_model": settings.resolved_model(),
            "embedding_model": settings.embedding_model or settings.engine.embeddings.model,
            "python_version": platform.python_version(),
        },
        "systems": system_summaries,
        "per_category_comparison": per_category_comparison,
        "failures": failures,
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    latest_path = output_dir / "latest.json"
    raw_path = output_dir / "raw_outputs.json"
    summary_md_path = output_dir / "summary.md"

    latest_path.write_bytes((json.dumps(summary_payload, indent=2) + "\n").encode("utf-8"))
    raw_payload = {
        "benchmark_name": "ConflictBench-mini",
        "generated_at": summary_payload["generated_at"],
        "dataset_sha256": dataset_hash,
        "runs_per_system": runs,
        "runs": raw_by_system,
    }
    raw_path.write_bytes((json.dumps(raw_payload, indent=2) + "\n").encode("utf-8"))
    summary_md_path.write_bytes(_render_markdown_summary(summary_payload).encode("utf-8"))

    print(f"\nSaved summary JSON:  {latest_path}")
    print(f"Saved raw outputs:   {raw_path}")
    print(f"Saved markdown:      {summary_md_path}")
    return summary_payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Run ConflictBench-mini benchmark suite.")
    parser.add_argument("--runs", type=int, default=3, help="Number of runs per system (default: 3).")
    parser.add_argument(
        "--systems",
        type=str,
        default="memorymesh,vector_rag,mem0",
        help="Comma-separated systems to run (memorymesh,vector_rag,mem0).",
    )
    parser.add_argument("--limit", type=int, default=None, help="Optional max scenarios to evaluate.")
    parser.add_argument(
        "--mem0-limit",
        type=int,
        default=None,
        help="Optional smaller scenario subset specifically for mem0 OSS.",
    )
    parser.add_argument(
        "--memorymesh-url",
        type=str,
        default=None,
        help="Optional running MemoryMesh HTTP API URL; if omitted, spawns an isolated server.",
    )
    parser.add_argument(
        "--dataset",
        type=str,
        default=None,
        help="Optional path to dataset JSON (defaults to benchmarks/data/conflictbench_mini.json).",
    )
    parser.add_argument(
        "--results-dir",
        type=str,
        default=None,
        help="Optional output directory for results (defaults to benchmarks/results).",
    )
    parser.add_argument(
        "--merge-existing",
        action="store_true",
        help=(
            "Keep previously measured systems from the output directory and only replace "
            "the systems named in --systems. Useful for re-measuring a single baseline."
        ),
    )
    args = parser.parse_args()
    systems = [s.strip() for s in args.systems.split(",") if s.strip()]
    run_benchmark(
        runs=args.runs,
        systems=systems,
        limit=args.limit,
        mem0_limit=args.mem0_limit,
        memorymesh_url=args.memorymesh_url,
        dataset_path=Path(args.dataset).resolve() if args.dataset else DATASET_PATH,
        output_dir=Path(args.results_dir).resolve() if args.results_dir else RESULTS_DIR,
        merge_existing=args.merge_existing,
    )


if __name__ == "__main__":
    main()
