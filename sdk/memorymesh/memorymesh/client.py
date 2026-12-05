"""Synchronous httpx client exposing MemoryMesh's 5-line developer SDK (PRD section 6)."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlparse

import httpx

from memorymesh.exceptions import MemoryMeshConnectionError, MemoryMeshHTTPError
from memorymesh.models import (
    ConflictItem,
    HistoryResponse,
    IngestResponse,
    QueryAnswer,
    ResolutionResult,
)

_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def _is_loopback(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in _LOOPBACK_HOSTS


class Mesh:
    """Python client for a running MemoryMesh API server.

    Example:
        >>> from memorymesh import Mesh
        >>> m = Mesh("http://localhost:8000")
        >>> m.add("Server A migrated to Python 3.12", source="deploy-bot")
        >>> ans = m.ask("What Python does Server A use?")
        >>> print(ans.answer, ans.confidence)
    """

    def __init__(
        self,
        base_url: str = "http://localhost:8000",
        *,
        timeout: float = 30.0,
        client: httpx.Client | None = None,
    ) -> None:
        """Initialize a Mesh client pointing at `base_url`.

        Args:
            base_url: Root URL of the MemoryMesh FastAPI server.
            timeout: Request timeout in seconds.
            client: Optional preconfigured httpx.Client (caller owns lifecycle).
        """
        self.base_url = base_url.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            trust_env=not _is_loopback(self.base_url),
        )

    def __enter__(self) -> Mesh:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying httpx.Client if owned by this Mesh instance."""
        if self._owns_client:
            self._client.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        url = path if self._owns_client else f"{self.base_url}{path}"
        try:
            response = self._client.request(
                method,
                url,
                params=params,
                json=json_body,
            )
        except httpx.RequestError as exc:
            raise MemoryMeshConnectionError(
                f"Failed to connect to MemoryMesh at {self.base_url}{path}: {exc}"
            ) from exc

        if response.status_code >= 400:
            detail: Any
            try:
                detail = response.json()
            except ValueError:
                detail = response.text
            raise MemoryMeshHTTPError(
                status_code=response.status_code,
                message=response.reason_phrase or "Request failed",
                detail=detail,
            )
        return response.json()

    def add(
        self,
        text: str,
        source: str = "sdk-agent",
        source_type: str = "agent",
        observed_at: str | None = None,
        scope: dict[str, str] | None = None,
    ) -> IngestResponse:
        """Ingest a free-text fact into MemoryMesh and return logged conflict decisions.

        Args:
            text: Free-text statement describing one or more claims.
            source: Provenance source identifier (e.g. 'deploy-bot').
            source_type: Source reliability tier ('official', 'human', 'agent', 'unverified').
            observed_at: Optional ISO-8601 timestamp when the fact was observed.
            scope: Optional context scope tags (e.g. {'env': 'prod'}).

        Returns:
            IngestResponse containing extracted claim count and DecisionRecord list.
        """
        payload: dict[str, Any] = {
            "text": text,
            "source_id": source,
            "source_type": source_type,
            "context": dict(scope or {}),
        }
        if observed_at is not None:
            payload["observed_at"] = observed_at
        data = self._request("POST", "/ingest", json_body=payload)
        return IngestResponse.from_dict(data)

    def ask(
        self,
        question: str,
        as_of: str | None = None,
        scope: dict[str, str] | None = None,
    ) -> QueryAnswer:
        """Query MemoryMesh for current truth or point-in-time belief (as_of).

        Args:
            question: Natural-language question to answer from stored memory.
            as_of: Optional ISO-8601 date or timestamp (e.g. '2026-03-01').
            scope: Optional scope filter dict (e.g. {'env': 'staging'}).

        Returns:
            QueryAnswer with `.answer`, `.supporting_claims`, `.confidence`, and `.open_conflicts`.
        """
        params: dict[str, Any] = {"q": question}
        if as_of is not None:
            params["as_of"] = as_of
        if scope:
            params["scope"] = json.dumps(scope, separators=(",", ":"))
        data = self._request("GET", "/query", params=params)
        return QueryAnswer.from_dict(data)

    def history(self, subject: str, predicate: str) -> HistoryResponse:
        """Fetch chronological claim evolution for a (subject, predicate) pair.

        Args:
            subject: Entity name (e.g. 'Server A' or 'server a').
            predicate: Predicate name or alias (e.g. 'python_version').

        Returns:
            HistoryResponse containing chronological claims and related decisions.
        """
        data = self._request(
            "GET",
            "/claims/history",
            params={"subject": subject, "predicate": predicate},
        )
        return HistoryResponse.from_dict(data)

    def conflicts(self) -> list[ConflictItem]:
        """List all open conflicts, poisoning attempts, and rechecks in the review queue.

        Returns:
            List of ConflictItem entries currently awaiting resolution.
        """
        data = self._request("GET", "/review", params={"status": "OPEN"})
        return [ConflictItem.from_dict(item) for item in data]

    def resolve(self, item_id: str, resolution: str) -> ResolutionResult:
        """Resolve an open review queue item and apply source Beta trust updates.

        Args:
            item_id: Review item ID returned by `conflicts()` (e.g. 'rev_...').
            resolution: Resolution verb: 'approve_new', 'keep_old', 'coexist', or 'dismiss'.

        Returns:
            ResolutionResult with the recorded human decision and trust updates.
        """
        data = self._request(
            "POST",
            f"/review/{item_id}/resolve",
            json_body={"resolution": resolution},
        )
        return ResolutionResult.from_dict(data)
