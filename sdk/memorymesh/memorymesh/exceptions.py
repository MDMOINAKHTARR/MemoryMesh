"""Exceptions raised by the MemoryMesh Python SDK."""

from __future__ import annotations

from typing import Any


class MemoryMeshError(Exception):
    """Base exception for all MemoryMesh SDK errors."""


class MemoryMeshConnectionError(MemoryMeshError):
    """Raised when the SDK cannot reach the MemoryMesh backend."""


class MemoryMeshHTTPError(MemoryMeshError):
    """Raised when the MemoryMesh API returns a non-2xx HTTP response."""

    def __init__(self, status_code: int, message: str, detail: Any = None) -> None:
        super().__init__(f"HTTP {status_code}: {message}")
        self.status_code = status_code
        self.detail = detail
