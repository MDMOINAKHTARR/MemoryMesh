"""NetworkX derived graph view over SQLite for /graph and /claims/{id}/history."""

from __future__ import annotations

import threading
from datetime import datetime
from typing import Any

import networkx as nx
from pydantic import BaseModel, Field

from app.engine.scoring import (
    effective_confidence,
    parse_as_of_timestamp,
    parse_iso_timestamp,
)
from app.engine.temporal import is_claim_valid_as_of
from app.engine.trust import beta_trust
from app.store.models import (
    Claim,
    ClaimLink,
    LinkKind,
    ReviewKind,
    ReviewStatus,
    Source,
    SourceType,
    Status,
    utc_now_iso,
)
from app.store.repositories import Store

# Precision rounding constant for graph node confidence and trust display.
_GRAPH_DECIMAL_PLACES = 4


class GraphNode(BaseModel):
    """Single claim node returned by GET /graph and GET /claims/{id}/history."""

    id: str
    subject: str
    predicate: str
    object: str
    scope: dict[str, Any] = Field(default_factory=dict)
    status: Status
    stored_status: Status
    confidence: float
    effective_confidence: float
    source_id: str
    source_name: str
    source_type: SourceType
    source_trust: float
    valid_from: str
    valid_to: str | None = None
    observed_at: str
    last_confirmed_at: str
    supersedes_id: str | None = None
    version: int
    raw_text: str
    needs_recheck: bool = False
    recheck_review_id: str | None = None


class GraphEdge(BaseModel):
    """Directed edge between two claim nodes."""

    from_id: str
    to_id: str
    kind: LinkKind


class GraphResponse(BaseModel):
    """Graph payload returned by GET /graph?as_of=."""

    as_of: str | None = None
    node_count: int
    edge_count: int
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)


class ClaimHistoryResponse(BaseModel):
    """Full ordered supersession chain returned by GET /claims/{id}/history."""

    claim_id: str
    chain: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)


def _to_graph_node(
    claim: Claim,
    source: Source | None,
    ref_dt: datetime,
    *,
    as_of_active: bool = False,
    recheck_review_id: str | None = None,
) -> GraphNode:
    eff_conf = effective_confidence(claim, now=ref_dt)
    if as_of_active:
        display_status = Status.SCOPED if claim.scope else Status.CURRENT
    else:
        display_status = claim.status

    src_name = source.name if source is not None else claim.source_id
    src_type = source.type if source is not None else SourceType.AGENT
    src_trust = beta_trust(source) if source is not None else 0.5

    return GraphNode(
        id=claim.id,
        subject=claim.subject,
        predicate=claim.predicate,
        object=claim.object,
        scope=claim.scope,
        status=display_status,
        stored_status=claim.status,
        confidence=round(claim.confidence, _GRAPH_DECIMAL_PLACES),
        effective_confidence=round(eff_conf, _GRAPH_DECIMAL_PLACES),
        source_id=claim.source_id,
        source_name=src_name,
        source_type=src_type,
        source_trust=round(src_trust, _GRAPH_DECIMAL_PLACES),
        valid_from=claim.valid_from,
        valid_to=claim.valid_to,
        observed_at=claim.observed_at,
        last_confirmed_at=claim.last_confirmed_at,
        supersedes_id=claim.supersedes_id,
        version=claim.version,
        raw_text=claim.raw_text,
        needs_recheck=claim.needs_recheck,
        recheck_review_id=recheck_review_id,
    )


class MemoryGraphManager:
    """In-memory NetworkX MultiDiGraph derived from SQLite for traversals and graph views."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._graph: nx.MultiDiGraph = nx.MultiDiGraph()

    def rebuild(self, store: Store) -> nx.MultiDiGraph:
        """Rebuild the NetworkX graph completely from SQLite claims and claim_links."""
        claims = store.claims.list_all()
        links = store.links.list_all()
        graph = nx.MultiDiGraph()
        for claim in claims:
            graph.add_node(claim.id, claim=claim)
        for link in links:
            if link.from_id in graph and link.to_id in graph:
                graph.add_edge(link.from_id, link.to_id, key=link.kind.value, kind=link.kind)
        with self._lock:
            self._graph = graph
        return graph

    def snapshot(self, store: Store) -> nx.MultiDiGraph:
        """Return a synchronized NetworkX MultiDiGraph built from SQLite."""
        return self.rebuild(store)

    def get_graph_view(
        self,
        store: Store,
        *,
        as_of: str | None = None,
        now: str | datetime | None = None,
    ) -> GraphResponse:
        """Return graph nodes and edges, optionally filtered to a point-in-time as_of date."""
        graph = self.rebuild(store)
        sources_by_id = {s.id: s for s in store.sources.list_all()}
        open_recheck_by_claim: dict[str, str] = {}
        for rev in store.reviews.list_all(status=ReviewStatus.OPEN):
            if rev.kind == ReviewKind.RECHECK and rev.target_claim_id:
                open_recheck_by_claim[rev.target_claim_id] = rev.id

        if as_of is not None and as_of.strip():
            as_of_clean = as_of.strip()
            ref_dt = parse_as_of_timestamp(as_of_clean)
            as_of_mode = True
        else:
            as_of_clean = None
            ref_dt = parse_iso_timestamp(now if now is not None else utc_now_iso())
            as_of_mode = False

        included_ids: set[str] = set()
        nodes: list[GraphNode] = []
        for node_id, data in graph.nodes(data=True):
            claim: Claim = data["claim"]
            if as_of_mode and not is_claim_valid_as_of(claim, ref_dt):
                continue
            included_ids.add(node_id)
            nodes.append(
                _to_graph_node(
                    claim,
                    sources_by_id.get(claim.source_id),
                    ref_dt,
                    as_of_active=as_of_mode,
                    recheck_review_id=open_recheck_by_claim.get(claim.id),
                )
            )

        nodes.sort(key=lambda n: (n.observed_at, n.id))

        edges: list[GraphEdge] = []
        for u, v, data in graph.edges(data=True):
            if u in included_ids and v in included_ids:
                edges.append(GraphEdge(from_id=str(u), to_id=str(v), kind=data["kind"]))
        edges.sort(key=lambda e: (e.kind.value, e.from_id, e.to_id))

        return GraphResponse(
            as_of=as_of_clean,
            node_count=len(nodes),
            edge_count=len(edges),
            nodes=nodes,
            edges=edges,
        )

    def get_claim_history(
        self,
        claim_id: str,
        store: Store,
        *,
        now: str | datetime | None = None,
    ) -> ClaimHistoryResponse:
        """Traverse SUPERSEDES edges in NetworkX to return the full chain oldest-to-newest."""
        graph = self.rebuild(store)
        if claim_id not in graph:
            raise KeyError(f"Claim not found: {claim_id}")

        # Build the directed SUPERSEDES subgraph (new_claim -> old_claim).
        supersedes_sub = nx.DiGraph()
        for node_id, data in graph.nodes(data=True):
            claim: Claim = data["claim"]
            supersedes_sub.add_node(node_id, claim=claim)
            if claim.supersedes_id and claim.supersedes_id in graph:
                supersedes_sub.add_edge(node_id, claim.supersedes_id)
        for u, v, data in graph.edges(data=True):
            if data["kind"] == LinkKind.SUPERSEDES:
                supersedes_sub.add_edge(u, v)

        # Collect connected supersession component (both ancestors=newer and descendants=older).
        connected_ids = (
            {claim_id}
            | nx.ancestors(supersedes_sub, claim_id)
            | nx.descendants(supersedes_sub, claim_id)
        )

        ref_dt = parse_iso_timestamp(now if now is not None else utc_now_iso())
        sources_by_id = {s.id: s for s in store.sources.list_all()}

        chain_claims = [supersedes_sub.nodes[cid]["claim"] for cid in connected_ids]
        chain_claims.sort(key=lambda c: (c.version, c.valid_from, c.observed_at, c.id))

        chain_nodes = [
            _to_graph_node(claim, sources_by_id.get(claim.source_id), ref_dt)
            for claim in chain_claims
        ]
        chain_edges = [
            GraphEdge(from_id=str(u), to_id=str(v), kind=LinkKind.SUPERSEDES)
            for u, v in supersedes_sub.edges()
            if u in connected_ids and v in connected_ids
        ]
        chain_edges.sort(key=lambda e: (e.from_id, e.to_id))

        return ClaimHistoryResponse(
            claim_id=claim_id,
            chain=chain_nodes,
            edges=chain_edges,
        )
