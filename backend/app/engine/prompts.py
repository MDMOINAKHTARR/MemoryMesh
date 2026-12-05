"""Prompt template loader reading prompt files from backend/prompts/."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def load_prompt(prompts_dir: Path, filename: str) -> str:
    """Load a prompt template file from disk."""
    path = prompts_dir / filename
    if not path.exists():
        raise FileNotFoundError(f"Prompt file not found: {path}")
    return path.read_text(encoding="utf-8")


def render_prompt(prompts_dir: Path, filename: str, **kwargs: Any) -> str:
    """Load and format a prompt template file using keyword substitutions."""
    template = load_prompt(prompts_dir, filename)
    return template.format(**kwargs)
