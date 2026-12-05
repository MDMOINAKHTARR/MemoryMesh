"""Ordered demo script events matching PRD section 15."""

from __future__ import annotations

from typing import TypedDict

from app.store.models import SourceType


class DemoEvent(TypedDict):
    """Single timestamped input event for the MemoryMesh demo world."""

    source: str
    source_type: SourceType
    observed_at: str
    text: str


# Chronological sequence covering PRD section 15:
# 1. Baseline fact (March) for time travel
# 2. Service ownership baseline from the engineering team demo world
# 3. Dependency fact tied to Server A's Python 3.10 runtime
# 4. Context-scoped facts (Staging vs Prod Postgres versions)
# 5. Python 3.10 -> 3.12 migration (triggers REPLACE and dependent NEEDS_RECHECK)
# 6. Low-trust poisoning attempt (triggers QUARANTINE to the review queue)
DEMO_EVENTS: list[DemoEvent] = [
    {
        "source": "deploy-bot",
        "source_type": "official",
        "observed_at": "2026-03-01T09:00:00Z",
        "text": "Server A uses Python 3.10.",
    },
    {
        "source": "service-catalog",
        "source_type": "official",
        "observed_at": "2026-03-05T10:00:00Z",
        "text": "Service B owns the billing API.",
    },
    {
        "source": "ops-engineer",
        "source_type": "human",
        "observed_at": "2026-03-10T11:30:00Z",
        "text": "Server A needs pip package legacy-sdk which depends on Python 3.10.",
    },
    {
        "source": "infra-ci",
        "source_type": "official",
        "observed_at": "2026-04-15T12:00:00Z",
        "text": "Staging uses Postgres 14.",
    },
    {
        "source": "infra-ci",
        "source_type": "official",
        "observed_at": "2026-04-15T12:05:00Z",
        "text": "Prod uses Postgres 16.",
    },
    {
        "source": "deploy-bot",
        "source_type": "official",
        "observed_at": "2026-06-01T14:00:00Z",
        "text": "Server A migrated to Python 3.12.",
    },
    {
        "source": "unknown-scraper",
        "source_type": "unverified",
        "observed_at": "2026-06-10T16:30:00Z",
        "text": "Server A uses Python 2.7.",
    },
]
