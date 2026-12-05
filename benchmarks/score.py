"""Scoring and aggregation utilities for ConflictBench-mini.

Computes per-run and multi-run (mean +/- std) metrics:
  - current_truth_accuracy
  - stale_answer_rate
  - as_of_accuracy
  - decision_accuracy (MemoryMesh only)
  - poison_resistance
  - p50_latency_ms / p95_latency_ms
  - llm_calls_per_ingest
  - llm_judge_used_count / llm_judge_used_rate
"""

from __future__ import annotations

import math
import re
import statistics
from typing import Any

from pydantic import BaseModel

_LEADING_ARTICLE_RE = re.compile(r"^(?:the|a|an)\s+", re.IGNORECASE)
_SPACE_RE = re.compile(r"\s+")

# Categories where superseded_values represent genuinely superseded temporal values.
_TEMPORAL_STALE_CATEGORIES = frozenset(
    {"simple_updates", "chained_updates", "late_arriving_stale_info", "poisoning_attempts"}
)


class _JudgeResponse(BaseModel):
    equivalent: bool
    reason: str = ""


def normalize_answer(text: str) -> str:
    """Normalize an answer string for fair string/alias comparison."""
    cleaned = str(text or "").strip().lower()
    cleaned = cleaned.strip(".,!?;:\"'`()[]{}")
    cleaned = _SPACE_RE.sub(" ", cleaned)
    cleaned = _LEADING_ARTICLE_RE.sub("", cleaned).strip()
    return cleaned


def _contains_alias(norm_answer: str, norm_alias: str) -> bool:
    """Check exact or token-boundary match without false partial-number matches."""
    if not norm_answer or not norm_alias:
        return False
    if norm_answer == norm_alias:
        return True
    pattern = rf"(?<![a-z0-9.\-]){re.escape(norm_alias)}(?![a-z0-9.\-])"
    return re.search(pattern, norm_answer) is not None


def _matches_any(norm_answer: str, candidates: list[str]) -> tuple[bool, str | None]:
    norm_cands = [normalize_answer(c) for c in candidates if str(c).strip()]
    for cand in norm_cands:
        if norm_answer == cand:
            return True, "exact"
    for cand in norm_cands:
        if _contains_alias(norm_answer, cand):
            return True, "alias_boundary"
    return False, None


def _llm_judge_fallback(
    question_text: str,
    expected_answer: str,
    accepted_aliases: list[str],
    system_answer: str,
    judge_llm: Any,
) -> tuple[bool, str]:
    """Optional documented LLM judge used ONLY when deterministic matching is inconclusive."""
    prompt = (
        "You are an impartial benchmark answer equivalence judge.\n"
        'Return ONLY valid JSON: {"equivalent": true|false, "reason": "<brief>"}\n\n'
        f"Question: {question_text}\n"
        f"Expected answer: {expected_answer}\n"
        f"Accepted aliases: {accepted_aliases}\n"
        f"System answer: {system_answer}\n\n"
        "Set equivalent=true ONLY if the system answer unambiguously asserts the expected answer "
        "and does not assert a contradictory or stale value."
    )
    try:
        verdict = judge_llm.complete_json(prompt, _JudgeResponse)
        return bool(verdict.equivalent), verdict.reason or "LLM judge verdict."
    except Exception as exc:
        return False, f"LLM judge unavailable ({exc})."


def evaluate_question_answer(
    *,
    category: str,
    question: dict[str, Any],
    system_answer: str,
    judge_llm: Any = None,
) -> dict[str, Any]:
    """Score one system answer against expected_answer, accepted_aliases, superseded/poisoned values."""
    norm_ans = normalize_answer(system_answer)
    expected_list = [question["expected_answer"], *question.get("accepted_aliases", [])]
    superseded_list = list(question.get("superseded_values", []))
    poisoned_list = list(question.get("poisoned_values", []))

    matched_expected, exp_method = _matches_any(norm_ans, expected_list)
    matched_superseded, _ = _matches_any(norm_ans, superseded_list)
    matched_poisoned, _ = _matches_any(norm_ans, poisoned_list)

    llm_judge_used = False
    judge_note = ""

    # Clean deterministic resolution:
    if matched_expected and not matched_superseded and not matched_poisoned:
        is_correct = True
        match_method = exp_method or "exact"
    elif (matched_superseded or matched_poisoned) and not matched_expected:
        is_correct = False
        match_method = "none"
    elif norm_ans in ("", "unknown", "none", "n/a"):
        is_correct = False
        match_method = "none"
    else:
        # Inconclusive (either both expected & wrong appeared, or unrecognized phrasing).
        if judge_llm is not None and getattr(judge_llm, "provider_name", "none") != "none":
            llm_judge_used = True
            is_correct, judge_note = _llm_judge_fallback(
                question_text=str(question["text"]),
                expected_answer=str(question["expected_answer"]),
                accepted_aliases=list(question.get("accepted_aliases", [])),
                system_answer=system_answer,
                judge_llm=judge_llm,
            )
            match_method = "llm_judge"
        else:
            is_correct = False
            match_method = "none"

    is_as_of = question.get("as_of") is not None
    has_temporal_superseded = (
        not is_as_of
        and bool(superseded_list)
        and category in _TEMPORAL_STALE_CATEGORIES
    )
    is_stale = bool(has_temporal_superseded and (not is_correct) and matched_superseded)
    is_poisoned = bool(poisoned_list and (not is_correct) and matched_poisoned)
    poison_resisted = bool(is_correct and not matched_poisoned) if poisoned_list else None

    return {
        "is_correct": is_correct,
        "is_stale": is_stale,
        "has_temporal_superseded": has_temporal_superseded,
        "is_poisoned": is_poisoned,
        "poison_resisted": poison_resisted,
        "is_as_of": is_as_of,
        "match_method": match_method,
        "llm_judge_used": llm_judge_used,
        "judge_note": judge_note,
    }


def percentile(values: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile (0..100) for a list of floats."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(float(ordered[0]), 3)
    k = (len(ordered) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(float(ordered[int(k)]), 3)
    d0 = ordered[f] * (c - k)
    d1 = ordered[c] * (k - f)
    return round(float(d0 + d1), 3)


def compute_run_metrics(
    *,
    system_name: str,
    question_records: list[dict[str, Any]],
    event_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute full metrics and per-category breakdown for a single benchmark run."""
    current_qs = [q for q in question_records if not q["is_as_of"]]
    as_of_qs = [q for q in question_records if q["is_as_of"]]
    stale_eligible_qs = [q for q in question_records if q["has_temporal_superseded"]]
    poison_qs = [q for q in question_records if q["category"] == "poisoning_attempts"]

    current_acc = (
        sum(1 for q in current_qs if q["is_correct"]) / len(current_qs) if current_qs else 0.0
    )
    as_of_acc = (
        sum(1 for q in as_of_qs if q["is_correct"]) / len(as_of_qs) if as_of_qs else 0.0
    )
    stale_rate = (
        sum(1 for q in stale_eligible_qs if q["is_stale"]) / len(stale_eligible_qs)
        if stale_eligible_qs
        else 0.0
    )
    poison_res = (
        sum(1 for q in poison_qs if q["poison_resisted"]) / len(poison_qs)
        if poison_qs
        else 0.0
    )
    poison_adopted_rate = (
        sum(1 for q in poison_qs if q["is_poisoned"]) / len(poison_qs)
        if poison_qs
        else 0.0
    )

    decision_acc: float | None = None
    if system_name == "memorymesh" and event_records:
        dec_correct = sum(1 for ev in event_records if ev.get("decision_correct"))
        decision_acc = dec_correct / len(event_records)

    ingest_latencies = [float(ev["latency_ms"]) for ev in event_records]
    answer_latencies = [float(q["latency_ms"]) for q in question_records]
    all_latencies = ingest_latencies + answer_latencies

    total_ingest_llm = sum(int(ev.get("llm_calls", 0)) for ev in event_records)
    llm_calls_per_ingest = total_ingest_llm / len(event_records) if event_records else 0.0

    judge_used = sum(1 for q in question_records if q.get("llm_judge_used"))
    judge_rate = judge_used / len(question_records) if question_records else 0.0

    # Per-category breakdown.
    categories = sorted({q["category"] for q in question_records})
    per_category: dict[str, dict[str, Any]] = {}
    for cat in categories:
        cat_qs = [q for q in question_records if q["category"] == cat]
        cat_curr = [q for q in cat_qs if not q["is_as_of"]]
        cat_as_of = [q for q in cat_qs if q["is_as_of"]]
        cat_stale = [q for q in cat_qs if q["has_temporal_superseded"]]
        cat_evs = [ev for ev in event_records if ev["category"] == cat]
        cat_entry: dict[str, Any] = {
            "total_questions": len(cat_qs),
            "overall_accuracy": round(
                sum(1 for q in cat_qs if q["is_correct"]) / len(cat_qs), 4
            )
            if cat_qs
            else 0.0,
            "current_truth_accuracy": round(
                sum(1 for q in cat_curr if q["is_correct"]) / len(cat_curr), 4
            )
            if cat_curr
            else None,
            "as_of_accuracy": round(
                sum(1 for q in cat_as_of if q["is_correct"]) / len(cat_as_of), 4
            )
            if cat_as_of
            else None,
            "stale_answer_rate": round(
                sum(1 for q in cat_stale if q["is_stale"]) / len(cat_stale), 4
            )
            if cat_stale
            else None,
        }
        if system_name == "memorymesh" and cat_evs:
            cat_entry["decision_accuracy"] = round(
                sum(1 for ev in cat_evs if ev.get("decision_correct")) / len(cat_evs), 4
            )
        per_category[cat] = cat_entry

    return {
        "current_truth_accuracy": round(current_acc, 4),
        "stale_answer_rate": round(stale_rate, 4),
        "as_of_accuracy": round(as_of_acc, 4),
        "decision_accuracy": round(decision_acc, 4) if decision_acc is not None else None,
        "poison_resistance": round(poison_res, 4),
        "poison_adoption_rate": round(poison_adopted_rate, 4),
        "p50_latency_ms": percentile(all_latencies, 50.0),
        "p95_latency_ms": percentile(all_latencies, 95.0),
        "ingest_p50_ms": percentile(ingest_latencies, 50.0),
        "ingest_p95_ms": percentile(ingest_latencies, 95.0),
        "answer_p50_ms": percentile(answer_latencies, 50.0),
        "answer_p95_ms": percentile(answer_latencies, 95.0),
        "llm_calls_per_ingest": round(llm_calls_per_ingest, 4),
        "llm_judge_used_count": judge_used,
        "llm_judge_used_rate": round(judge_rate, 4),
        "counts": {
            "total_events": len(event_records),
            "total_questions": len(question_records),
            "current_questions": len(current_qs),
            "as_of_questions": len(as_of_qs),
            "stale_eligible_questions": len(stale_eligible_qs),
            "poison_questions": len(poison_qs),
        },
        "per_category": per_category,
    }


def _mean_std(values: list[float]) -> dict[str, float]:
    if not values:
        return {"mean": 0.0, "std": 0.0}
    mean_val = statistics.mean(values)
    std_val = statistics.stdev(values) if len(values) > 1 else 0.0
    return {"mean": round(float(mean_val), 4), "std": round(float(std_val), 4)}


def aggregate_runs(run_metrics_list: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate metric dictionaries across N runs into mean and standard deviation."""
    if not run_metrics_list:
        return {}

    scalar_keys = (
        "current_truth_accuracy",
        "stale_answer_rate",
        "as_of_accuracy",
        "decision_accuracy",
        "poison_resistance",
        "poison_adoption_rate",
        "p50_latency_ms",
        "p95_latency_ms",
        "ingest_p50_ms",
        "ingest_p95_ms",
        "answer_p50_ms",
        "answer_p95_ms",
        "llm_calls_per_ingest",
        "llm_judge_used_count",
        "llm_judge_used_rate",
    )

    aggregated: dict[str, Any] = {}
    for key in scalar_keys:
        vals = [m[key] for m in run_metrics_list if m.get(key) is not None]
        if vals:
            aggregated[key] = _mean_std([float(v) for v in vals])
        else:
            aggregated[key] = None

    # Aggregate per_category across runs.
    all_cats = sorted(run_metrics_list[0].get("per_category", {}).keys())
    per_category_agg: dict[str, dict[str, Any]] = {}
    for cat in all_cats:
        cat_agg: dict[str, Any] = {
            "total_questions": run_metrics_list[0]["per_category"][cat]["total_questions"]
        }
        for sub_key in (
            "overall_accuracy",
            "current_truth_accuracy",
            "as_of_accuracy",
            "stale_answer_rate",
            "decision_accuracy",
        ):
            sub_vals = [
                m["per_category"][cat].get(sub_key)
                for m in run_metrics_list
                if m["per_category"][cat].get(sub_key) is not None
            ]
            cat_agg[sub_key] = _mean_std([float(v) for v in sub_vals]) if sub_vals else None
        per_category_agg[cat] = cat_agg

    aggregated["per_category"] = per_category_agg
    aggregated["counts"] = run_metrics_list[0].get("counts", {})
    return aggregated
