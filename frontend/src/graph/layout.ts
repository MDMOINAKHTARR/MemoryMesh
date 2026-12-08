import dagre from "dagre";
import { MarkerType, type Edge, type Node } from "@xyflow/react";

import type { GraphEdge, GraphNode, MetaResponse } from "@/lib/schemas";

export const CLAIM_NODE_WIDTH = 288;
export const CLAIM_NODE_HEIGHT = 160;

const MINIMAP_STATUS_COLORS: Readonly<Record<string, string>> = {
  CURRENT: "var(--status-current)",
  SCOPED: "var(--status-scoped)",
  HISTORICAL: "var(--status-historical)",
  QUARANTINED: "var(--status-quarantined)",
  REJECTED: "var(--status-rejected)",
  NEEDS_RECHECK: "var(--status-recheck)",
};

/** Gap between packed families of claims. */
const COMPONENT_GAP_X = 56;
const COMPONENT_GAP_Y = 60;
/** Families are packed into shelves no wider than this, keeping the graph dense. */
const MAX_ROW_WIDTH = 1120;
/** Spacing inside a single connected family. */
const INTRA_NODE_SEP = 26;
const INTRA_RANK_SEP = 108;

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
  vertical: boolean;
  relatedRank?: number;
  onSelect: (claimId: string) => void;
  onOpenRecheck: (reviewId: string | null) => void;
}

export interface LayoutResult {
  nodes: Node<ClaimNodeData>[];
  edges: Edge[];
}

interface BuildLayoutParams {
  positions: Map<string, Positioned>;
  vertical: boolean;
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

interface Positioned {
  x: number;
  y: number;
}

interface PackedFamily {
  local: Map<string, Positioned>;
  width: number;
  height: number;
  nodeCount: number;
}

/**
 * Disconnected beliefs used to collapse into one very tall column, forcing
 * fit-view to zoom out until the cards were unreadable. Instead we lay out each
 * connected family with dagre, then pack those families into a shelf grid so the
 * canvas is filled horizontally as well as vertically.
 */
export function layoutClaimPositions(claims: GraphNode[], links: GraphEdge[], vertical: boolean) {
  const claimById = new Map(claims.map((c) => [c.id, c]));
  const validLinks = links.filter(
    (l) => claimById.has(l.from_id) && claimById.has(l.to_id)
  );

  // ── Union-find to discover connected families ───────────────────
  const parent = new Map<string, string>();
  const rank = new Map<string, number>();
  for (const c of claims) {
    parent.set(c.id, c.id);
    rank.set(c.id, 0);
  }

  const find = (value: string): string => {
    let root = value;
    while (parent.get(root) !== root) root = parent.get(root)!;
    let node = value;
    while (parent.get(node) !== root) {
      const next = parent.get(node)!;
      parent.set(node, root);
      node = next;
    }
    return root;
  };

  const union = (a: string, b: string) => {
    const rootA = find(a);
    const rootB = find(b);
    if (rootA === rootB) return;
    const rankA = rank.get(rootA) ?? 0;
    const rankB = rank.get(rootB) ?? 0;
    if (rankA < rankB) {
      parent.set(rootA, rootB);
    } else if (rankA > rankB) {
      parent.set(rootB, rootA);
    } else {
      parent.set(rootB, rootA);
      rank.set(rootA, rankA + 1);
    }
  };

  for (const link of validLinks) union(link.from_id, link.to_id);

  const families = new Map<string, { nodes: GraphNode[]; links: GraphEdge[] }>();
  for (const claim of claims) {
    const root = find(claim.id);
    const family = families.get(root) ?? { nodes: [], links: [] };
    family.nodes.push(claim);
    families.set(root, family);
  }
  for (const link of validLinks) {
    families.get(find(link.from_id))?.links.push(link);
  }

  // ── Lay out each family in isolation ────────────────────────────
  const packed: PackedFamily[] = [];

  for (const family of families.values()) {
    if (family.nodes.length === 1) {
      packed.push({
        local: new Map([[family.nodes[0].id, { x: 0, y: 0 }]]),
        width: CLAIM_NODE_WIDTH,
        height: CLAIM_NODE_HEIGHT,
        nodeCount: 1,
      });
      continue;
    }

    const g = new dagre.graphlib.Graph();
    g.setDefaultEdgeLabel(() => ({}));
    g.setGraph({
      rankdir: vertical ? "TB" : "LR",
      nodesep: INTRA_NODE_SEP,
      ranksep: INTRA_RANK_SEP,
      marginx: 0,
      marginy: 0,
    });
    for (const node of family.nodes) {
      g.setNode(node.id, { width: CLAIM_NODE_WIDTH, height: CLAIM_NODE_HEIGHT });
    }
    for (const link of family.links) {
      g.setEdge(link.from_id, link.to_id);
    }

    dagre.layout(g);

    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;
    const raw = new Map<string, Positioned>();

    for (const node of family.nodes) {
      const pos = g.node(node.id);
      const x = (pos?.x ?? 0) - CLAIM_NODE_WIDTH / 2;
      const y = (pos?.y ?? 0) - CLAIM_NODE_HEIGHT / 2;
      raw.set(node.id, { x, y });
      minX = Math.min(minX, x);
      minY = Math.min(minY, y);
      maxX = Math.max(maxX, x + CLAIM_NODE_WIDTH);
      maxY = Math.max(maxY, y + CLAIM_NODE_HEIGHT);
    }

    if (!Number.isFinite(minX)) {
      minX = 0;
      minY = 0;
      maxX = CLAIM_NODE_WIDTH;
      maxY = CLAIM_NODE_HEIGHT;
    }

    const local = new Map<string, Positioned>();
    for (const [id, pos] of raw) {
      local.set(id, { x: pos.x - minX, y: pos.y - minY });
    }

    packed.push({
      local,
      width: Math.max(CLAIM_NODE_WIDTH, maxX - minX),
      height: Math.max(CLAIM_NODE_HEIGHT, maxY - minY),
      nodeCount: family.nodes.length,
    });
  }

  // ── Pack families into shelves, tallest first ───────────────────
  packed.sort(
    (a, b) =>
      b.height - a.height ||
      b.nodeCount - a.nodeCount ||
      b.width - a.width
  );

  const positions = new Map<string, Positioned>();
  let cursorX = 0;
  let cursorY = 0;
  let rowHeight = 0;

  for (const box of packed) {
    if (cursorX > 0 && (vertical || cursorX + box.width > MAX_ROW_WIDTH)) {
      cursorX = 0;
      cursorY += rowHeight + COMPONENT_GAP_Y;
      rowHeight = 0;
    }
    for (const [id, pos] of box.local) {
      positions.set(id, { x: cursorX + pos.x, y: cursorY + pos.y });
    }
    cursorX += box.width + COMPONENT_GAP_X;
    rowHeight = Math.max(rowHeight, box.height);
  }

  return positions;
}

export function relationStroke(kind: string) {
  switch (kind) {
    case "SUPERSEDES": return "var(--status-current)";
    case "CONTRADICTS": return "var(--status-rejected)";
    case "SUPPORTS": return "var(--status-scoped-ink)";
    case "DEPENDS_ON": return "oklch(47% 0.14 296)";
    case "SCOPED_TO": return "oklch(49% 0.10 192)";
    default: return "var(--ink-3)";
  }
}

export function buildDagreGraphLayout({
  positions,
  vertical,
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
  const recheckKindKey = meta.review_kinds[1] ?? "";
  const recheckColor =
    meta.review_kind_colors[recheckKindKey] ??
    Object.values(meta.review_kind_colors)[0] ??
    "#f59e0b";

  const flowNodes: Node<ClaimNodeData>[] = claims.map((claim) => {
    const pos = positions.get(claim.id) ?? { x: 0, y: 0 };
    const isDimmed = dimmedStatuses.has(claim.status);
    const statusColor = MINIMAP_STATUS_COLORS[claim.status] ?? "var(--rule-strong)";
    const statusLabel = meta.status_labels[claim.status] ?? claim.status;

    return {
      id: claim.id,
      type: "claimNode",
      position: pos,
      zIndex: selectedClaimId === claim.id ? 2 : 0,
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
        vertical,
        onSelect: onSelectClaim,
        onOpenRecheck,
      },
    };
  });

  const flowEdges: Edge[] = links.filter(
    (link) => positions.has(link.from_id) && positions.has(link.to_id)
  ).map((link) => {
    const styleMeta = meta.edge_styles[link.kind];
    const isConflict =
      link.kind === "SUPERSEDES" || link.kind === "CONTRADICTS";
    const stroke = relationStroke(link.kind);
    const dasharray = styleMeta?.dasharray ?? undefined;
    const label = styleMeta?.label ?? link.kind;
    const touchesSelection =
      Boolean(selectedClaimId) &&
      (link.from_id === selectedClaimId || link.to_id === selectedClaimId);
    const dimForSelection = Boolean(selectedClaimId) && !touchesSelection;
    const showLabel = isConflict || touchesSelection;
    const isNewHighlight =
      Boolean(highlightedNewClaimId) &&
      (link.from_id === highlightedNewClaimId ||
        link.to_id === highlightedNewClaimId);

    return {
      id: `${link.from_id}-${link.kind}-${link.to_id}`,
      source: link.from_id,
      target: link.to_id,
      type: "smoothstep",
      label: showLabel ? label : undefined,
      animated: isNewHighlight,
      labelStyle: {
        fill: stroke,
        fontSize: 12,
        fontFamily: "var(--font-mono)",
        fontWeight: 600,
        letterSpacing: "0.04em",
        opacity: dimForSelection ? 0.2 : 1,
      },
      labelBgStyle: {
        fill: "var(--surface-raised)",
        fillOpacity: dimForSelection ? 0.2 : 0.96,
        stroke: "var(--rule)",
        strokeWidth: 1,
      },
      labelBgPadding: [6, 2] as [number, number],
      labelBgBorderRadius: 3,
      style: {
        stroke,
        strokeWidth: touchesSelection ? 2.4 : 1.7,
        strokeDasharray: isNewHighlight ? undefined : dasharray,
        opacity: dimForSelection ? 0.16 : 1,
      },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: stroke,
        width: 15,
        height: 15,
      },
    };
  });

  return {
    nodes: flowNodes,
    edges: flowEdges,
  };
}
