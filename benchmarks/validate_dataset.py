"""Validator for benchmarks/data/conflictbench_mini.json.

Verifies structural integrity, balanced category coverage, timestamp validity,
entity/predicate variety, expected decision labels, and as_of / scope coverage.
Prints the canonical SHA-256 hash of the frozen dataset file.
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

DATASET_PATH = Path(__file__).resolve().parent / "data" / "conflictbench_mini.json"

REQUIRED_CATEGORIES = {
    "simple_updates",
    "chained_updates",
    "source_disagreement",
    "context_scoped_facts",
    "late_arriving_stale_info",
    "poisoning_attempts",
}
VALID_SOURCE_TYPES = {"official", "human", "agent", "unverified"}
VALID_DECISIONS = {"INSERT", "REINFORCE", "REPLACE", "MODIFY", "COEXIST", "REJECT", "QUARANTINE"}
AS_OF_REQUIRED_CATEGORIES = {"simple_updates", "chained_updates", "late_arriving_stale_info"}


def compute_dataset_hash(path: Path = DATASET_PATH) -> str:
    """Return the SHA-256 hex digest of the exact dataset file bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _parse_iso(ts: str) -> datetime:
    cleaned = ts.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    return datetime.fromisoformat(cleaned)


def validate_dataset(path: Path = DATASET_PATH) -> tuple[list[str], dict[str, Any]]:
    """Validate dataset file and return (errors, stats)."""
    errors: list[str] = []
    if not path.exists():
        return [f"Dataset file not found: {path}"], {}

    raw = json.loads(path.read_text(encoding="utf-8"))
    scenarios = raw.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        return ["'scenarios' must be a non-empty list."], {}

    if len(scenarios) < 100 or len(scenarios) > 150:
        errors.append(f"Expected ~120 scenarios (100..150), got {len(scenarios)}.")

    cat_counts: Counter[str] = Counter()
    origin_counts: Counter[str] = Counter()
    predicate_counts: Counter[str] = Counter()
    domain_counts: Counter[str] = Counter()
    seen_scenario_ids: set[str] = set()
    seen_question_ids: set[str] = set()
    total_events = 0
    total_questions = 0
    as_of_questions = 0
    scoped_questions = 0

    for idx, sc in enumerate(scenarios):
        sid = sc.get("id", f"<missing-{idx}>")
        if sid in seen_scenario_ids:
            errors.append(f"Duplicate scenario id: {sid}")
        seen_scenario_ids.add(sid)

        cat = sc.get("category")
        if cat not in REQUIRED_CATEGORIES:
            errors.append(f"{sid}: invalid category '{cat}'")
            continue
        cat_counts[cat] += 1
        origin_counts[sc.get("origin", "unknown")] += 1
        predicate_counts[sc.get("predicate_key", "unknown")] += 1
        domain_counts[sc.get("domain", "unknown")] += 1

        events = sc.get("events", [])
        if not isinstance(events, list) or len(events) < 2:
            errors.append(f"{sid}: must have at least 2 ordered events.")
            continue

        for e_idx, ev in enumerate(events):
            total_events += 1
            for req in ("text", "source", "source_type", "observed_at", "expected_decision"):
                if not ev.get(req):
                    errors.append(f"{sid} event[{e_idx}]: missing '{req}'")
            if ev.get("source_type") not in VALID_SOURCE_TYPES:
                errors.append(f"{sid} event[{e_idx}]: invalid source_type '{ev.get('source_type')}'")
            if ev.get("expected_decision") not in VALID_DECISIONS:
                errors.append(
                    f"{sid} event[{e_idx}]: invalid expected_decision '{ev.get('expected_decision')}'"
                )
            try:
                _parse_iso(str(ev.get("observed_at", "")))
            except ValueError as exc:
                errors.append(f"{sid} event[{e_idx}]: invalid observed_at ({exc})")

        questions = sc.get("questions", [])
        if not isinstance(questions, list) or not questions:
            errors.append(f"{sid}: must have at least 1 question.")
            continue

        has_as_of = False
        has_scope = False
        for q_idx, q in enumerate(questions):
            total_questions += 1
            qid = q.get("id", f"{sid}-q{q_idx}")
            if qid in seen_question_ids:
                errors.append(f"Duplicate question id: {qid}")
            seen_question_ids.add(qid)

            if not q.get("text"):
                errors.append(f"{qid}: missing question text")
            expected = q.get("expected_answer")
            if not expected or not isinstance(expected, str):
                errors.append(f"{qid}: missing expected_answer")
            aliases = q.get("accepted_aliases")
            if not isinstance(aliases, list) or not aliases:
                errors.append(f"{qid}: accepted_aliases must be a non-empty list")
            elif expected and expected.lower() not in {a.lower() for a in aliases}:
                errors.append(f"{qid}: expected_answer '{expected}' not in accepted_aliases")

            as_of = q.get("as_of")
            if as_of is not None:
                has_as_of = True
                as_of_questions += 1
                try:
                    _parse_iso(str(as_of))
                except ValueError as exc:
                    errors.append(f"{qid}: invalid as_of '{as_of}' ({exc})")

            scope = q.get("scope")
            if scope is not None:
                if not isinstance(scope, dict) or not scope:
                    errors.append(f"{qid}: scope must be null or a non-empty dict")
                else:
                    has_scope = True
                    scoped_questions += 1

        if cat in AS_OF_REQUIRED_CATEGORIES and not has_as_of:
            errors.append(f"{sid}: category '{cat}' requires at least one as_of question.")
        if cat == "context_scoped_facts" and not has_scope:
            errors.append(f"{sid}: category 'context_scoped_facts' requires scoped questions.")

    for cat in sorted(REQUIRED_CATEGORIES):
        if cat_counts[cat] < 15:
            errors.append(f"Category '{cat}' has only {cat_counts[cat]} scenarios (expected >= 15).")

    python_share = predicate_counts.get("python_version", 0) / max(1, len(scenarios))
    if python_share > 0.25:
        errors.append(
            f"Too many python_version scenarios ({python_share:.1%}); diversify entities/predicates."
        )

    if origin_counts.get("hand_written", 0) < 15:
        errors.append(
            f"Expected at least 15 hand-written edge cases, got {origin_counts.get('hand_written', 0)}."
        )

    stats = {
        "path": str(path),
        "sha256": compute_dataset_hash(path),
        "scenario_count": len(scenarios),
        "total_events": total_events,
        "total_questions": total_questions,
        "as_of_questions": as_of_questions,
        "scoped_questions": scoped_questions,
        "categories": dict(cat_counts),
        "origins": dict(origin_counts),
        "domains": dict(domain_counts),
        "predicates": dict(predicate_counts),
    }
    return errors, stats


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DATASET_PATH
    errors, stats = validate_dataset(path)
    print(json.dumps(stats, indent=2))
    if errors:
        print("\nVALIDATION FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        sys.exit(1)
    print("\nVALIDATION PASSED.")


if __name__ == "__main__":
    main()
