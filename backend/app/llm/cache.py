"""Disk cache for deterministic LLM JSON responses."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from app.store.models import utc_now_iso


class DiskLLMCache:
    """Content-addressed JSON disk cache keyed by hash of provider + model + prompt."""

    def __init__(self, cache_dir: Path | str) -> None:
        self.cache_dir = Path(cache_dir)

    @staticmethod
    def build_key(provider: str, model: str, prompt: str) -> str:
        """Compute a deterministic SHA-256 hex key for provider, model, and prompt."""
        raw = f"{provider}\n{model}\n{prompt}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def path_for(self, provider: str, model: str, prompt: str) -> Path:
        """Return the cache file path for the given provider, model, and prompt."""
        key = self.build_key(provider, model, prompt)
        return self.cache_dir / f"{key}.json"

    def get(self, provider: str, model: str, prompt: str) -> dict[str, Any] | None:
        """Read a cached JSON response dict, or return None on miss."""
        path = self.path_for(provider, model, prompt)
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        response = payload.get("response")
        return response if isinstance(response, dict) else None

    def set(
        self,
        provider: str,
        model: str,
        prompt: str,
        response: dict[str, Any],
    ) -> Path:
        """Persist a validated JSON response dict to disk."""
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        key = self.build_key(provider, model, prompt)
        path = self.cache_dir / f"{key}.json"
        envelope = {
            "key": key,
            "provider": provider,
            "model": model,
            "cached_at": utc_now_iso(),
            "response": response,
        }
        tmp_path = path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(envelope, indent=2, sort_keys=True), encoding="utf-8")
        tmp_path.replace(path)
        return path
