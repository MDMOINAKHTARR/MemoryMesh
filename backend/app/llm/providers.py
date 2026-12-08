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
        offline_mode: bool = False,
    ) -> None:
        self.model = model
        self.cache = cache
        self.max_retries = max(0, max_retries)
        self.offline_mode = offline_mode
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

        if self.offline_mode:
            raise LLMUnavailableError(
                "Offline mode is enabled and prompt is not cached; using generic fallback."
            )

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
        offline_mode: bool = False,
    ) -> None:
        super().__init__(
            model=model,
            cache=cache,
            max_retries=max_retries,
            offline_mode=offline_mode,
        )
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
                response = client.post(url, headers={"x-goog-api-key": self.api_key}, json=payload)
                response.raise_for_status()
                body = response.json()
        except httpx.HTTPStatusError as exc:
            raise LLMUnavailableError(f"Gemini returned HTTP {exc.response.status_code}.") from None
        except httpx.HTTPError:
            raise LLMUnavailableError("Could not reach Gemini.") from None
        except ValueError:
            raise LLMValidationError("Gemini returned a non-JSON response.") from None

        try:
            return str(body["candidates"][0]["content"]["parts"][0]["text"])
        except (KeyError, IndexError, TypeError):
            raise LLMValidationError("Gemini returned an unexpected response.") from None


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
        offline_mode: bool = False,
    ) -> None:
        super().__init__(
            model=model,
            cache=cache,
            max_retries=max_retries,
            offline_mode=offline_mode,
        )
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
        except httpx.HTTPStatusError as exc:
            raise LLMUnavailableError(f"OpenAI returned HTTP {exc.response.status_code}.") from None
        except httpx.HTTPError:
            raise LLMUnavailableError("Could not reach the OpenAI-compatible endpoint.") from None
        except ValueError:
            raise LLMValidationError("OpenAI returned a non-JSON response.") from None

        try:
            return str(body["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError):
            raise LLMValidationError("OpenAI returned an unexpected response.") from None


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


class FailoverProvider(LLMProvider):
    """Try the configured provider first, then other keyed providers on transport failures.

    A provider that returns valid JSON is kept as the active provider for the rest of the
    process. This makes the engine usable when one configured endpoint is unreachable
    (bad base URL, geo-block, expired key) but another provider key is present.
    """

    def __init__(
        self,
        providers: list[LLMProvider],
        *,
        configured_provider: str,
    ) -> None:
        real = [p for p in providers if p.provider_name != "none"]
        selected = real or providers
        if not selected:
            raise ValueError("FailoverProvider requires at least one provider.")
        super().__init__(model=selected[0].model, cache=None)
        self.providers = selected
        self.configured_provider = configured_provider
        self.active_index = 0
        self.last_error: str | None = None
        self.fallback_used = self.provider_name != configured_provider

    @property
    def provider_name(self) -> str:
        """Name of the provider currently answering calls."""
        return self.providers[self.active_index].provider_name

    def _call_model(self, prompt: str, schema: type[BaseModel]) -> str:
        """Not used: complete_json delegates to the concrete providers."""
        raise NotImplementedError("FailoverProvider delegates to concrete providers.")

    def _sync_model(self) -> None:
        self.model = self.providers[self.active_index].model

    def complete_json(self, prompt: str, schema: type[SchemaT]) -> SchemaT:
        """Run the call on the active provider, switching once a fallback succeeds."""
        self.call_count += 1
        attempts = len(self.providers)
        errors: list[str] = []

        for offset in range(attempts):
            index = (self.active_index + offset) % attempts
            provider = self.providers[index]
            try:
                result = provider.complete_json(prompt, schema)
            except LLMUnavailableError as exc:
                errors.append(f"{provider.provider_name}: {exc}")
                self.last_error = errors[-1]
                continue

            if index != self.active_index:
                self.active_index = index
                self.fallback_used = True
            self._sync_model()
            self.network_call_count = sum(p.network_call_count for p in self.providers)
            return result

        self.network_call_count = sum(p.network_call_count for p in self.providers)
        raise LLMUnavailableError(
            "All configured LLM providers failed: " + "; ".join(errors)
        )


def _build_provider(
    settings: Settings,
    name: str,
    cache: DiskLLMCache,
) -> LLMProvider | None:
    """Instantiate one named provider when its key is available, else return None."""
    llm_cfg = settings.engine.llm
    if name == "gemini":
        key = settings.gemini_api_key or (
            settings.llm_api_key if settings.llm_provider == "gemini" else ""
        )
        if not key:
            return None
        return GeminiProvider(
            api_key=key,
            model=settings.resolved_model()
            if settings.llm_provider == "gemini"
            else llm_cfg.default_models["gemini"],
            base_url=llm_cfg.provider_urls["gemini_base"],
            cache=cache,
            timeout_seconds=llm_cfg.timeout_seconds,
            temperature=llm_cfg.temperature,
            max_retries=llm_cfg.max_retries,
            offline_mode=bool(settings.offline_mode),
        )
    if name == "openai":
        key = settings.openai_api_key or (
            settings.llm_api_key if settings.llm_provider == "openai" else ""
        )
        if not key:
            return None
        return OpenAIProvider(
            api_key=key,
            model=settings.resolved_model()
            if settings.llm_provider == "openai"
            else llm_cfg.default_models["openai"],
            endpoint_url=settings.openai_base_url or llm_cfg.provider_urls["openai_chat"],
            cache=cache,
            timeout_seconds=llm_cfg.timeout_seconds,
            temperature=llm_cfg.temperature,
            max_retries=llm_cfg.max_retries,
            offline_mode=bool(settings.offline_mode),
        )
    return None


def create_llm_provider(settings: Settings) -> LLMProvider:
    """Instantiate the configured provider with cached disk responses and keyed failover."""
    cache = DiskLLMCache(settings.cache_dir)
    configured = (settings.llm_provider or "none").strip().lower()

    # An explicit "none" means: never call a network provider, use the fallback parser.
    if configured == "none":
        return NullProvider(cache=cache)

    order = [configured]
    if configured != "gemini" and settings.gemini_api_key:
        order.append("gemini")
    if configured != "openai" and settings.openai_api_key:
        order.append("openai")

    providers = [
        provider
        for provider in (_build_provider(settings, name, cache) for name in order)
        if provider is not None
    ]
    if not providers:
        return NullProvider(cache=cache)
    if len(providers) == 1:
        return providers[0]
    return FailoverProvider(providers, configured_provider=configured)
