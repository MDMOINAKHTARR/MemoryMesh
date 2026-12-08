"""Thin synchronous HTTP client used by the MemoryMesh MCP server."""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import get_settings

DEFAULT_TIMEOUT_SECONDS = 30.0
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def _default_api_url() -> str:
    settings = get_settings()
    host = "localhost" if settings.api_host in {"0.0.0.0", "::"} else settings.api_host
    return f"http://{host}:{settings.api_port}"


def _is_loopback(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in _LOOPBACK_HOSTS


def resolve_api_url(explicit_url: str | None = None) -> str:
    """Resolve the MemoryMesh backend base URL from explicit arg or MEMORYMESH_API_URL."""
    raw = explicit_url or os.getenv("MEMORYMESH_API_URL") or _default_api_url()
    return raw.rstrip("/")


def normalize_scope(scope: dict[str, str] | str | None) -> dict[str, str]:
    """Normalize an optional scope argument from dict, JSON string, or key=value pairs."""
    if scope is None:
        return {}
    if isinstance(scope, dict):
        return {str(k).strip(): str(v).strip() for k, v in scope.items() if str(k).strip()}
    cleaned = scope.strip()
    if not cleaned:
        return {}
    if cleaned.startswith("{"):
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return {
                str(k).strip(): str(v).strip()
                for k, v in parsed.items()
                if str(k).strip()
            }
    out: dict[str, str] = {}
    for pair in cleaned.split(","):
        if "=" in pair:
            k, v = pair.split("=", 1)
            if k.strip() and v.strip():
                out[k.strip()] = v.strip()
    return out


class MemoryMeshMCPClient:
    """HTTP bridge from MCP tool handlers to a running MemoryMesh FastAPI backend."""

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self.base_url = resolve_api_url(base_url)
        self.timeout = timeout

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        with httpx.Client(
            timeout=self.timeout,
            trust_env=not _is_loopback(self.base_url),
        ) as client:
            response = client.request(
                method,
                url,
                params=params,
                json=json_body,
            )
            response.raise_for_status()
            return response.json()

    def add(
        self,
        text: str,
        source: str,
        source_type: str = "agent",
        observed_at: str | None = None,
        scope: dict[str, str] | str | None = None,
    ) -> dict[str, Any]:
        """POST /ingest to record a fact and return compact decision summary."""
        payload: dict[str, Any] = {
            "text": text,
            "source_id": source,
            "source_type": source_type,
            "context": normalize_scope(scope),
        }
        if observed_at:
            payload["observed_at"] = observed_at
        raw = self._request("POST", "/ingest", json_body=payload)
        decisions = [
            {
                "id": d.get("id"),
                "action": d.get("action"),
                "conflict_type": d.get("conflict_type"),
                "reason": d.get("reason"),
                "new_claim_id": d.get("new_claim_id"),
                "old_claim_id": d.get("old_claim_id"),
                "score_new": d.get("score_new"),
                "score_old": d.get("score_old"),
                "margin": d.get("margin"),
            }
            for d in raw.get("decisions", [])
        ]
        return {
            "source_id": raw.get("source_id", source),
            "extracted_count": raw.get("extracted_count", len(decisions)),
            "decisions": decisions,
        }

    def query(
        self,
        question: str,
        scope: dict[str, str] | str | None = None,
        as_of: str | None = None,
    ) -> dict[str, Any]:
        """GET /query to retrieve current or point-in-time believed claims."""
        params: dict[str, Any] = {"q": question}
        norm_scope = normalize_scope(scope)
        if norm_scope:
            params["scope"] = json.dumps(norm_scope, separators=(",", ":"))
        if as_of:
            params["as_of"] = as_of
        raw = self._request("GET", "/query", params=params)
        claims = [
            {
                "id": c.get("id"),
                "subject": c.get("subject"),
                "predicate": c.get("predicate"),
                "object": c.get("object"),
                "scope": c.get("scope", {}),
                "status": c.get("status"),
                "confidence": c.get("effective_confidence", c.get("confidence")),
                "valid_from": c.get("valid_from"),
                "valid_to": c.get("valid_to"),
                "source_id": c.get("source_id"),
            }
            for c in raw.get("supporting_claims", [])
        ]
        conflicts = [
            {
                "review_item_id": oc.get("review_item_id", oc.get("review_id")),
                "claim_id": oc.get("claim_id", oc.get("new_claim_id")),
                "object": oc.get("object", oc.get("new_object")),
                "source_id": oc.get("source_id", oc.get("new_source_id")),
                "reason": oc.get("reason"),
            }
            for oc in raw.get("open_conflicts", [])
        ]
        supporting = raw.get("supporting_claims", [])
        return {
            "question": raw.get("question", raw.get("query", question)),
            "answer": raw.get("answer", ""),
            "confidence": raw.get(
                "confidence",
                supporting[0].get("effective_confidence", 0.0) if supporting else 0.0,
            ),
            "as_of": raw.get("as_of"),
            "scope": raw.get("scope", {}),
            "supporting_claims": claims,
            "open_conflicts": conflicts,
        }

    def history(self, subject: str, predicate: str) -> dict[str, Any]:
        """GET /claims/history to inspect chronological supersession history."""
        raw = self._request(
            "GET",
            "/claims/history",
            params={"subject": subject, "predicate": predicate},
        )
        timeline = [
            {
                "id": c.get("id"),
                "version": c.get("version"),
                "object": c.get("object"),
                "status": c.get("status"),
                "scope": c.get("scope", {}),
                "valid_from": c.get("valid_from"),
                "valid_to": c.get("valid_to"),
                "confidence": c.get("confidence"),
                "source_id": c.get("source_id"),
                "supersedes_id": c.get("supersedes_id"),
            }
            for c in raw.get("claims", [])
        ]
        decisions = [
            {
                "id": d.get("id"),
                "action": d.get("action"),
                "conflict_type": d.get("conflict_type"),
                "reason": d.get("reason"),
                "resolved_by": d.get("resolved_by"),
            }
            for d in raw.get("decisions", [])
        ]
        return {
            "subject": raw.get("subject", subject),
            "predicate": raw.get("predicate", predicate),
            "count": raw.get("count", len(timeline)),
            "timeline": timeline,
            "decisions": decisions,
        }

    def conflicts(self) -> dict[str, Any]:
        """GET /review?status=OPEN to list open review queue conflicts."""
        raw_items = self._request("GET", "/review", params={"status": "OPEN"})
        compact_items = []
        for item in raw_items:
            new_c = item.get("new_claim")
            old_c = item.get("old_claim")
            compact_items.append(
                {
                    "item_id": item.get("id"),
                    "kind": item.get("kind"),
                    "suggested_action": item.get("suggested_action"),
                    "reason": item.get("reason"),
                    "score_new": item.get("score_new"),
                    "score_old": item.get("score_old"),
                    "margin": item.get("margin"),
                    "new_claim": (
                        {
                            "id": new_c.get("id"),
                            "subject": new_c.get("subject"),
                            "predicate": new_c.get("predicate"),
                            "object": new_c.get("object"),
                            "source_id": new_c.get("source_id"),
                        }
                        if new_c
                        else None
                    ),
                    "old_claim": (
                        {
                            "id": old_c.get("id"),
                            "subject": old_c.get("subject"),
                            "predicate": old_c.get("predicate"),
                            "object": old_c.get("object"),
                            "source_id": old_c.get("source_id"),
                        }
                        if old_c
                        else None
                    ),
                }
            )
        return {
            "open_count": len(compact_items),
            "items": compact_items,
        }

    def resolve(self, item_id: str, resolution: str) -> dict[str, Any]:
        """POST /review/{item_id}/resolve to resolve an open conflict item."""
        raw = self._request(
            "POST",
            f"/review/{item_id}/resolve",
            json_body={"resolution": resolution},
        )
        decision = raw.get("decision") or {}
        trust_updates = [
            {
                "source_id": tu.get("source_id"),
                "outcome": tu.get("outcome"),
                "trust_before": tu.get("trust_before"),
                "trust_after": tu.get("trust_after"),
            }
            for tu in raw.get("trust_updates", [])
        ]
        if not trust_updates and raw.get("trust_event"):
            trust_event = raw["trust_event"]
            trust_updates.append(
                {
                    "source_id": trust_event.get("source_id"),
                    "outcome": trust_event.get("outcome"),
                    "trust_before": trust_event.get("trust_before"),
                    "trust_after": trust_event.get("trust_after"),
                }
            )
        return {
            "item_id": (raw.get("item") or {}).get("id", raw.get("review_id", item_id)),
            "status": (raw.get("item") or {}).get("status", "RESOLVED"),
            "resolution": raw.get("resolution", resolution),
            "decision_action": decision.get("action"),
            "reason": decision.get("reason"),
            "trust_updates": trust_updates,
        }
