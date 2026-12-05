"""Shared schemas, scenario loader, and stale-answer evaluator for ConflictBench runners."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

BENCHMARKS_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SCENARIOS_PATH = BENCHMARKS_DIR / "data" / "conflictbench_scenarios.json"


@dataclass(slots=True)
class BenchmarkFact:
    """Single timestamped fact event belonging to a benchmark scenario."""

    text: str
    source: str
    source_type: str = "official"
    observed_at: str = "2026-06-01T00:00:00Z"
    scope: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class AsOfPreset:
    """Quick temporal query preset associated with a scenario."""

    label: str
    as_of: str | None
    expected: str


@dataclass(slots=True)
class BenchmarkScenario:
    """One ConflictBench-mini scenario used by both benchmarks and the Playground UI."""

    id: str
    title: str
    category: str
    description: str
    default_question: str
    expected_current: str
    stale_values: list[str]
    superseded_by: str
    facts: list[BenchmarkFact]
    as_of_presets: list[AsOfPreset] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "category": self.category,
            "description": self.description,
            "default_question": self.default_question,
            "expected_current": self.expected_current,
            "stale_values": list(self.stale_values),
            "superseded_by": self.superseded_by,
            "as_of_presets": [
                {"label": p.label, "as_of": p.as_of, "expected": p.expected}
                for p in self.as_of_presets
            ],
            "facts": [
                {
                    "text": f.text,
                    "source": f.source,
                    "source_type": f.source_type,
                    "observed_at": f.observed_at,
                    "scope": dict(f.scope),
                }
                for f in self.facts
            ],
        }


@dataclass(slots=True)
class RunnerOutput:
    """Standardized output produced by each system runner for side-by-side comparison."""

    system: str
    display_name: str
    mode: str
    answer: str
    latency_ms: float
    confidence: float | None = None
    retrieved_items: list[dict[str, Any]] = field(default_factory=list)
    open_conflicts: list[dict[str, Any]] = field(default_factory=list)
    decisions: list[dict[str, Any]] = field(default_factory=list)


@dataclass(slots=True)
class StalenessVerdict:
    """Result of checking whether a system's answer returned a superseded/stale value."""

    is_stale: bool
    is_correct: bool | None
    stale_value: str | None = None
    superseded_by: str | None = None
    stale_reason: str | None = None


def load_scenarios(path: Path | None = None) -> list[BenchmarkScenario]:
    """Load real ConflictBench-mini scenarios from JSON."""
    target = path or DEFAULT_SCENARIOS_PATH
    raw = json.loads(target.read_text(encoding="utf-8"))
    scenarios: list[BenchmarkScenario] = []
    for item in raw:
        scenarios.append(
            BenchmarkScenario(
                id=item["id"],
                title=item["title"],
                category=item["category"],
                description=item["description"],
                default_question=item["default_question"],
                expected_current=item["expected_current"],
                stale_values=list(item.get("stale_values", [])),
                superseded_by=item.get("superseded_by", item["expected_current"]),
                as_of_presets=[
                    AsOfPreset(
                        label=p["label"],
                        as_of=p.get("as_of"),
                        expected=p["expected"],
                    )
                    for p in item.get("as_of_presets", [])
                ],
                facts=[
                    BenchmarkFact(
                        text=f["text"],
                        source=f["source"],
                        source_type=f.get("source_type", "official"),
                        observed_at=f["observed_at"],
                        scope=dict(f.get("scope") or {}),
                    )
                    for f in item.get("facts", [])
                ],
            )
        )
    return scenarios


def _contains_token(text: str, value: str) -> bool:
    if not value:
        return False
    # Match exact token without matching inside a longer word or dotted version (e.g. 3.12 inside 3.12.4),
    # while still allowing a trailing sentence period such as "3.12.".
    pattern = rf"(?<![A-Za-z0-9_])(?<!\d\.){re.escape(value.lower())}(?![A-Za-z0-9_])(?!\.\d)"
    return re.search(pattern, text.lower()) is not None


def evaluate_staleness(
    answer: str,
    *,
    expected_value: str | None,
    stale_values: list[str],
    as_of: str | None = None,
) -> StalenessVerdict:
    """Evaluate whether `answer` matches `expected_value` or returned a superseded/stale value."""
    if not expected_value:
        return StalenessVerdict(is_stale=False, is_correct=None)

    has_expected = _contains_token(answer, expected_value)
    matched_stale = [val for val in stale_values if val.lower() != expected_value.lower() and _contains_token(answer, val)]

    if matched_stale and not has_expected:
        stale_val = matched_stale[0]
        if as_of:
            reason = (
                f"Ignored as_of={as_of} temporal validity; returned '{stale_val}' "
                f"instead of '{expected_value}'."
            )
        else:
            reason = (
                f"Returned superseded/stale value '{stale_val}' "
                f"(superseded by '{expected_value}')."
            )
        return StalenessVerdict(
            is_stale=True,
            is_correct=False,
            stale_value=stale_val,
            superseded_by=expected_value,
            stale_reason=reason,
        )

    if matched_stale and has_expected:
        # Both stale and current values leaked into the answer without resolving the conflict.
        stale_val = matched_stale[0]
        return StalenessVerdict(
            is_stale=True,
            is_correct=False,
            stale_value=stale_val,
            superseded_by=expected_value,
            stale_reason=(
                f"Returned unresolved conflicting value '{stale_val}' alongside "
                f"'{expected_value}'."
            ),
        )

    if has_expected:
        return StalenessVerdict(is_stale=False, is_correct=True)

    return StalenessVerdict(
        is_stale=False,
        is_correct=False,
        superseded_by=expected_value,
        stale_reason=f"Answer did not contain expected value '{expected_value}'.",
    )
