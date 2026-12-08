"""Tests for provider failover and real-world fallback extraction."""

from __future__ import annotations

import httpx
import pytest
from pydantic import BaseModel

from app.config import Settings
from app.engine.extractor import fallback_extract_claims
from app.llm.errors import LLMUnavailableError
from app.llm.providers import FailoverProvider, GeminiProvider, LLMProvider, create_llm_provider


class _Out(BaseModel):
    value: str


class _BrokenProvider(LLMProvider):
    provider_name = "broken"

    def __init__(self) -> None:
        super().__init__(model="broken", cache=None)

    def _call_model(self, prompt: str, schema: type[BaseModel]) -> str:
        raise LLMUnavailableError("endpoint returned 404")


class _GoodProvider(LLMProvider):
    provider_name = "good"

    def __init__(self) -> None:
        super().__init__(model="good", cache=None)

    def _call_model(self, prompt: str, schema: type[BaseModel]) -> str:
        return '{"value": "ok"}'


def test_failover_provider_switches_and_records_error() -> None:
    provider = FailoverProvider(
        [_BrokenProvider(), _GoodProvider()],
        configured_provider="broken",
    )

    result = provider.complete_json("question", _Out)

    assert result.value == "ok"
    assert provider.provider_name == "good"
    assert provider.fallback_used is True
    assert provider.last_error is not None
    assert "404" in provider.last_error


def test_failover_provider_raises_when_every_provider_fails() -> None:
    provider = FailoverProvider(
        [_BrokenProvider()],
        configured_provider="broken",
    )

    try:
        provider.complete_json("question", _Out)
    except LLMUnavailableError as exc:
        assert "All configured LLM providers failed" in str(exc)
    else:  # pragma: no cover - the assertion below explains the failure
        raise AssertionError("expected LLMUnavailableError")


def test_none_provider_never_uses_a_configured_key() -> None:
    settings = Settings()
    settings.llm_provider = "none"
    settings.gemini_api_key = "unused-gemini-key"
    settings.openai_api_key = "unused-openai-key"

    provider = create_llm_provider(settings)

    assert provider.provider_name == "none"


def test_rate_limit_error_does_not_expose_provider_key(monkeypatch: pytest.MonkeyPatch) -> None:
    key = "test-provider-secret"

    def rate_limit(client: httpx.Client, url: str, **kwargs: object) -> httpx.Response:
        assert key not in url
        assert "params" not in kwargs
        assert kwargs["headers"] == {"x-goog-api-key": key}
        return httpx.Response(429, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.Client, "post", rate_limit)
    provider = GeminiProvider(
        api_key=key, model="test", base_url="https://example.invalid/models",
        timeout_seconds=1, temperature=0, max_retries=0,
    )
    with pytest.raises(LLMUnavailableError, match="Gemini returned HTTP 429") as error:
        provider.complete_json("question", _Out)
    assert key not in str(error.value)


def test_fallback_extractor_handles_passive_voice_and_trailing_dates() -> None:
    settings = Settings()

    migration = fallback_extract_claims(
        "The production API was migrated to Python 3.12 on 2026-06-01.",
        None,
        settings,
    )
    assert len(migration.claims) == 1
    claim = migration.claims[0]
    assert claim.subject.lower() == "production api"
    assert claim.predicate == "python_version"
    assert claim.object == "3.12"

    ownership = fallback_extract_claims(
        "Our billing service is owned by Priya Raman and depends on Redis 7.2.",
        None,
        settings,
    )
    assert len(ownership.claims) == 1
    owned = ownership.claims[0]
    assert owned.subject.lower() == "our billing service"
    assert owned.predicate == "owned_by"
    assert owned.object == "Priya Raman"
