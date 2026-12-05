"""Loader for demo event data stored in backend/data/demo_world.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TypedDict

from app.config import BACKEND_DIR, DEFAULT_DEMO_DATA_RELATIVE_PATH


class DemoEvent(TypedDict):
    """Single timestamped input event loaded from the demo data file."""

    source: str
    source_type: str
    observed_at: str
    text: str


def load_demo_events(data_path: Path | None = None) -> list[DemoEvent]:
    """Load ordered demo events from JSON so no demo content lives in application code."""
    path = data_path or (BACKEND_DIR / DEFAULT_DEMO_DATA_RELATIVE_PATH)
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError(f"Expected a JSON list of events in {path}")
    return raw


DEMO_EVENTS: list[DemoEvent] = load_demo_events()
