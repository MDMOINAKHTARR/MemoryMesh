"""Typed errors raised by the LLM provider layer."""

from __future__ import annotations


class LLMError(Exception):
    """Base error for LLM client operations."""


class LLMUnavailableError(LLMError):
    """Raised when no LLM provider is configured, API key is missing, or call fails."""


class LLMValidationError(LLMError):
    """Raised when an LLM returns invalid JSON or fails schema validation after retry."""
