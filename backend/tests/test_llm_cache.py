"""Tests for disk LLM cache, retry validation, and NullProvider."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel

from app.llm.cache import DiskLLMCache
from app.llm.errors import LLMUnavailableError, LLMValidationError
from app.llm.providers import LLMProvider, NullProvider


class SampleOutput(BaseModel):
    subject: str
    value: str


class FakeProvider(LLMProvider):
    """Deterministic in-memory provider for testing cache and retry behavior."""

    provider_name = "fake"

    def __init__(self, responses: list[str], cache: DiskLLMCache | None = None) -> None:
        super().__init__(model="fake-v1", cache=cache)
        self._responses = list(responses)
        self.calls = 0

    def _call_model(self, prompt: str, schema: type[BaseModel]) -> str:
        self.calls += 1
        return self._responses.pop(0)


def test_disk_cache_key_and_roundtrip(tmp_path: Path) -> None:
    cache = DiskLLMCache(tmp_path / "llm_cache")
    key_a = cache.build_key("gemini", "gemini-2.0-flash", "extract server a")
    key_b = cache.build_key("gemini", "gemini-2.0-flash", "extract server a")
    key_c = cache.build_key("openai", "gemini-2.0-flash", "extract server a")
    assert key_a == key_b
    assert key_a != key_c

    assert cache.get("gemini", "gemini-2.0-flash", "extract server a") is None
    cache.set(
        "gemini",
        "gemini-2.0-flash",
        "extract server a",
        {"subject": "server a", "value": "3.12"},
    )
    loaded = cache.get("gemini", "gemini-2.0-flash", "extract server a")
    assert loaded == {"subject": "server a", "value": "3.12"}


def test_provider_uses_disk_cache_on_repeat_prompt(tmp_path: Path) -> None:
    cache = DiskLLMCache(tmp_path / "cache")
    provider = FakeProvider(
        responses=['{"subject": "server a", "value": "3.10"}'],
        cache=cache,
    )
    first = provider.complete_json("extract fact", SampleOutput)
    second = provider.complete_json("extract fact", SampleOutput)

    assert first == SampleOutput(subject="server a", value="3.10")
    assert second == first
    assert provider.calls == 1


def test_provider_retries_once_on_invalid_json(tmp_path: Path) -> None:
    cache = DiskLLMCache(tmp_path / "cache")
    provider = FakeProvider(
        responses=[
            "not valid json at all",
            '```json\n{"subject": "server a", "value": "3.12"}\n```',
        ],
        cache=cache,
    )
    result = provider.complete_json("extract fact", SampleOutput)
    assert result == SampleOutput(subject="server a", value="3.12")
    assert provider.calls == 2


def test_provider_raises_validation_error_after_retry_exhausted(tmp_path: Path) -> None:
    cache = DiskLLMCache(tmp_path / "cache")
    provider = FakeProvider(
        responses=['{"wrong": 1}', '{"still_wrong": 2}'],
        cache=cache,
    )
    with pytest.raises(LLMValidationError):
        provider.complete_json("extract fact", SampleOutput)
    assert provider.calls == 2


def test_null_provider_raises_unavailable_error() -> None:
    provider = NullProvider()
    with pytest.raises(LLMUnavailableError):
        provider.complete_json("anything", SampleOutput)
