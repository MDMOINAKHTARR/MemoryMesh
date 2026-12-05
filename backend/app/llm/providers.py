"""Cached LLM provider abstraction with Gemini, OpenAI, and Null implementations."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.llm.cache import DiskLLMCache
from app.llm.errors import LLMUnavailableError, LLMValidationError

SchemaT = TypeVar("SchemaT", bound=BaseModel)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _strip_json_fences(raw: str) -> str:
    """Remove optional markdown code fences surrounding a JSON payload."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = _CODE_FENCE_RE.sub("", cleaned).strip()
    return cleaned


def _parse_and_validate(raw: str, schema: type[SchemaT]) -> SchemaT:
    """Parse raw JSON text and validate against a Pydantic v2 model."""
    cleaned = _strip_json_fences(raw)
    data = json.loads(cleaned)
    return schema.model_validate(data)


class LLMProvider(ABC):
    """Thin provider interface with disk caching and configurable retry JSON validation."""

    provider_name: str = "base"

    def __init__(
        self,
        model: str,
        cache: DiskLLMCache | None = None,
        max_retries: int = 1,
    ) -> None:
        self.model = model
        self.cache = cache
        self.max_retries = max(0, max_retries)
        self.call_count = 0
        self.network_call_count = 0

    @abstractmethod
    def _call_model(self, prompt: str, schema: type[BaseModel]) -> str:
        """Execute a structured JSON completion call against the underlying provider."""

    def complete_json(self, prompt: str, schema: type[SchemaT]) -> SchemaT:
        """Return a schema-validated response using disk cache and configured retries."""
        if self.provider_name != "none":
            self.call_count += 1
        if self.cache is not None:
            cached = self.cache.get(self.provider_name, self.model, prompt)
            if cached is not None:
                try:
                    return schema.model_validate(cached)
                except ValidationError:
                    pass

        last_error: Exception | None = None
        current_prompt = prompt
        total_attempts = 1 + self.max_retries
        for attempt in range(total_attempts):
            self.network_call_count += 1
            raw = self._call_model(current_prompt, schema)
            try:
                parsed = _parse_and_validate(raw, schema)
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = exc
                if attempt < self.max_retries:
                    schema_json = json.dumps(schema.model_json_schema())
                    current_prompt = (
                        f"{prompt}\n\n"
                        "Your previous output was invalid JSON or did not match the schema.\n"
                        f"Validation error: {exc}\n"
                        f"Return ONLY valid JSON matching this schema: {schema_json}"
                    )
                    continue
                raise LLMValidationError(
                    f"Provider {self.provider_name} returned invalid JSON after retry: {exc}"
                ) from exc

            if self.cache is not None:
                self.cache.set(
                    self.provider_name,
                    self.model,
                    prompt,
                    parsed.model_dump(mode="json"),
                )
            return parsed

        raise LLMValidationError(f"Unexpected LLM validation failure: {last_error}")


class GeminiProvider(LLMProvider):
    """Google Gemini REST provider with JSON response mode."""

    provider_name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str,
        timeout_seconds: float,
        temperature: float,
        max_retries: int,
        cache: DiskLLMCache | None = None,
    ) -> None:
        super().__init__(model=model, cache=cache, max_retries=max_retries)
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.temperature = temperature

    def _call_model(self, prompt: str, schema: type[BaseModel]) -> str:
        if not self.api_key:
            raise LLMUnavailableError("Gemini API key is missing.")
        url = f"{self.base_url}/{self.model}:generateContent"
        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": self.temperature,
                "responseMimeType": "application/json",
            },
        }
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                response = client.post(url, params={"key": self.api_key}, json=payload)
                response.raise_for_status()
                body = response.json()
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(f"Gemini request failed: {exc}") from exc

        try:
            return str(body["candidates"][0]["content"]["parts"][0]["text"])
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMValidationError(f"Unexpected Gemini response envelope: {body}") from exc


class OpenAIProvider(LLMProvider):
    """OpenAI Chat Completions provider with JSON object mode."""

    provider_name = "openai"

    def __init__(
        self,
        api_key: str,
        model: str,
        endpoint_url: str,
        timeout_seconds: float,
        temperature: float,
        max_retries: int,
        cache: DiskLLMCache | None = None,
    ) -> None:
        super().__init__(model=model, cache=cache, max_retries=max_retries)
        self.api_key = api_key
        self.endpoint_url = endpoint_url
        self.timeout_seconds = timeout_seconds
        self.temperature = temperature

    def _call_model(self, prompt: str, schema: type[BaseModel]) -> str:
        if not self.api_key:
            raise LLMUnavailableError("OpenAI API key is missing.")
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "temperature": self.temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": "Return only valid JSON matching the requested schema.",
                },
                {"role": "user", "content": prompt},
            ],
        }
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                response = client.post(
                    self.endpoint_url, headers=headers, json=payload
                )
                response.raise_for_status()
                body = response.json()
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(f"OpenAI request failed: {exc}") from exc

        try:
            return str(body["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMValidationError(f"Unexpected OpenAI response envelope: {body}") from exc


class NullProvider(LLMProvider):
    """Fallback provider that always signals unavailability so rule-based logic runs."""

    provider_name = "none"

    def __init__(self, cache: DiskLLMCache | None = None) -> None:
        super().__init__(model="none", cache=cache)

    def _call_model(self, prompt: str, schema: type[BaseModel]) -> str:
        raise LLMUnavailableError(
            "LLM provider is set to 'none'; use the generic fallback parser."
        )

    def complete_json(self, prompt: str, schema: type[SchemaT]) -> SchemaT:
        raise LLMUnavailableError(
            "LLM provider is set to 'none'; use the generic fallback parser."
        )


def create_llm_provider(settings: Settings) -> LLMProvider:
    """Instantiate the configured LLM provider wrapped with disk caching."""
    cache = DiskLLMCache(settings.cache_dir)
    llm_cfg = settings.engine.llm
    if settings.llm_provider == "gemini":
        return GeminiProvider(
            api_key=settings.resolved_api_key(),
            model=settings.resolved_model(),
            base_url=llm_cfg.provider_urls["gemini_base"],
            cache=cache,
            timeout_seconds=llm_cfg.timeout_seconds,
            temperature=llm_cfg.temperature,
            max_retries=llm_cfg.max_retries,
        )
    if settings.llm_provider == "openai":
        return OpenAIProvider(
            api_key=settings.resolved_api_key(),
            model=settings.resolved_model(),
            endpoint_url=llm_cfg.provider_urls["openai_chat"],
            cache=cache,
            timeout_seconds=llm_cfg.timeout_seconds,
            temperature=llm_cfg.temperature,
            max_retries=llm_cfg.max_retries,
        )
    return NullProvider(cache=cache)
