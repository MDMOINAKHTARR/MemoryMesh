import dagre from "dagre";
import { MarkerType, type Edge, type Node } from "@xyflow/react";

import type { GraphEdge, GraphNode, MetaResponse } from "@/lib/schemas";

export const CLAIM_NODE_WIDTH = 272;
export const CLAIM_NODE_HEIGHT = 148;
const PRIMARY_RANK_SEP = 92;
const PRIMARY_NODE_SEP = 44;
const DIMMED_LANE_GAP_Y = 96;
const DIMMED_NODE_GAP_X = 304;

export interface ClaimNodeData extends Record<string, unknown> {
  claim: GraphNode;
  statusColor: string;
  statusLabel: string;
  recheckColor: string;
  isDimmed: boolean;
  isSelected: boolean;
  isHighlightedNew: boolean;
  isHighlightedOld: boolean;
  eventSeq: number;
  onSelect: (claimId: string) => void;
  onOpenRecheck: (reviewId: string | null) => void;
}

export interface LayoutResult {
  nodes: Node<ClaimNodeData>[];
  edges: Edge[];
  hasDimmedLane: boolean;
  dimmedLaneY: number;
}

interface BuildLayoutParams {
  claims: GraphNode[];
  links: GraphEdge[];
  meta: MetaResponse;
  selectedClaimId: string | null;
  highlightedNewClaimId: string | null;
  highlightedOldClaimId: string | null;
  eventSeq: number;
  onSelectClaim: (claimId: string) => void;
  onOpenRecheck: (reviewId: string | null) => void;
}

export function buildDagreGraphLayout({
  claims,
  links,
  meta,
  selectedClaimId,
  highlightedNewClaimId,
  highlightedOldClaimId,
  eventSeq,
  onSelectClaim,
  onOpenRecheck,
}: BuildLayoutParams): LayoutResult {
  const dimmedStatuses = new Set(meta.status_roles.dimmed ?? []);

  const primaryClaims: GraphNode[] = [];
  const dimmedClaims: GraphNode[] = [];
  for (const claim of claims) {
    if (dimmedStatuses.has(claim.status)) {
      dimmedClaims.push(claim);
    } else {
      primaryClaims.push(claim);
    }
  }

  // Run left-to-right dagre layout over primary (active/review) claims.
  const g = new dagre.graphlib.Graph();
  g.setDefaultEdgeLabel(() => ({}));
  g.setGraph({
    rankdir: "LR",
    nodesep: PRIMARY_NODE_SEP,
    ranksep: PRIMARY_RANK_SEP,
    marginx: 32,
    marginy: 32,
  });

  const primaryIds = new Set(primaryClaims.map((c) => c.id));
  for (const claim of primaryClaims) {
    g.setNode(claim.id, { width: CLAIM_NODE_WIDTH, height: CLAIM_NODE_HEIGHT });
  }
  for (const link of links) {
    if (primaryIds.has(link.from_id) && primaryIds.has(link.to_id)) {
      g.setEdge(link.from_id, link.to_id);
    }
  }

  dagre.layout(g);

  const positions = new Map<string, { x: number; y: number }>();
  let maxPrimaryBottomY = 0;

  for (const claim of primaryClaims) {
    const pos = g.node(claim.id);
    const x = Math.round((pos?.x ?? 0) - CLAIM_NODE_WIDTH / 2);
    const y = Math.round((pos?.y ?? 0) - CLAIM_NODE_HEIGHT / 2);
    positions.set(claim.id, { x, y });
    maxPrimaryBottomY = Math.max(maxPrimaryBottomY, y + CLAIM_NODE_HEIGHT);
  }

  // Place dimmed (HISTORICAL / REJECTED) claims in a distinct lower lane.
  const dimmedLaneY =
    primaryClaims.length > 0 ? maxPrimaryBottomY + DIMMED_LANE_GAP_Y : 40;

  // Prefer horizontal alignment beneath the primary node referencing this dimmed node.
  const anchorXByDimmedId = new Map<string, number>();
  for (const link of links) {
    if (primaryIds.has(link.from_id) && !primaryIds.has(link.to_id)) {
      const parentPos = positions.get(link.from_id);
      if (parentPos && !anchorXByDimmedId.has(link.to_id)) {
        anchorXByDimmedId.set(link.to_id, parentPos.x);
      }
    }
  }

  const sortedDimmed = [...dimmedClaims].sort((a, b) => {
    const ax = anchorXByDimmedId.get(a.id) ?? Number.MAX_SAFE_INTEGER;
    const bx = anchorXByDimmedId.get(b.id) ?? Number.MAX_SAFE_INTEGER;
    if (ax !== bx) return ax - bx;
    return a.observed_at.localeCompare(b.observed_at);
  });

  let nextDimmedX = 32;
  for (const claim of sortedDimmed) {
    const preferredX = anchorXByDimmedId.get(claim.id);
    const x =
      preferredX !== undefined ? Math.max(preferredX, nextDimmedX) : nextDimmedX;
    positions.set(claim.id, { x, y: dimmedLaneY });
    nextDimmedX = x + DIMMED_NODE_GAP_X;
  }

  const defaultColor = Object.values(meta.status_colors)[0] ?? "#22d3ee";
  const recheckKindKey = meta.review_kinds[1] ?? "";
  const recheckColor =
    meta.review_kind_colors[recheckKindKey] ??
    Object.values(meta.review_kind_colors)[0] ??
    "#f59e0b";

  const flowNodes: Node<ClaimNodeData>[] = claims.map((claim) => {
    const pos = positions.get(claim.id) ?? { x: 0, y: 0 };
    const isDimmed = dimmedStatuses.has(claim.status);
    const statusColor = meta.status_colors[claim.status] ?? defaultColor;
    const statusLabel = meta.status_labels[claim.status] ?? claim.status;

    return {
      id: claim.id,
      type: "claimNode",
      position: pos,
      data: {
        claim,
        statusColor,
        statusLabel,
        recheckColor,
        isDimmed,
        isSelected: selectedClaimId === claim.id,
        isHighlightedNew: highlightedNewClaimId === claim.id,
        isHighlightedOld: highlightedOldClaimId === claim.id,
        eventSeq,
        onSelect: onSelectClaim,
        onOpenRecheck,
      },
    };
  });

  const flowEdges: Edge[] = links.map((link) => {
    const styleMeta = meta.edge_styles[link.kind];
    const stroke = styleMeta?.stroke ?? "#64748b";
    const dasharray = styleMeta?.dasharray ?? undefined;
    const label = styleMeta?.label ?? link.kind;
    const isDimmedEdge =
      !primaryIds.has(link.from_id) || !primaryIds.has(link.to_id);

    return {
      id: `${link.from_id}-${link.kind}-${link.to_id}`,
      source: link.from_id,
      target: link.to_id,
      type: "smoothstep",
      label,
      labelStyle: {
        fill: stroke,
        fontSize: 9,
        fontFamily: "var(--font-mono)",
        fontWeight: 600,
      },
      labelBgStyle: {
        fill: "#090b0f",
        fillOpacity: 0.88,
      },
      labelBgPadding: [4, 2] as [number, number],
      style: {
        stroke,
        strokeWidth: isDimmedEdge ? 1.5 : 2,
        strokeDasharray: dasharray,
        opacity: isDimmedEdge ? 0.72 : 0.95,
      },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: stroke,
        width: 14,
        height: 14,
      },
    };
  });

  return {
    nodes: flowNodes,
    edges: flowEdges,
    hasDimmedLane: dimmedClaims.length > 0,
    dimmedLaneY,
  };
}
