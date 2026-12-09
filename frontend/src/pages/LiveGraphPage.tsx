import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Database,
  Flame,
  GitBranch,
  GitCompareArrows,
  Inbox,
  Layers,
  MousePointer2,
  PanelBottom,
  ScrollText,
} from "lucide-react";
import {
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  useNodesInitialized,
  useReactFlow,
  type Edge,
  type EdgeTypes,
  type Node,
  type NodeTypes,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import { BeliefTimeline } from "@/components/BeliefTimeline";
import { IngestPanel } from "@/components/IngestPanel";
import { InspectorDock } from "@/components/InspectorDock";
import { InspectorPanel } from "@/components/InspectorPanel";
import { MemorySearch } from "@/components/MemorySearch";
import { Skeleton } from "@/components/ui/skeleton";
import { ClaimNode } from "@/graph/ClaimNode";
import { EdgeLegend } from "@/graph/EdgeLegend";
import { buildDagreGraphLayout, layoutClaimPositions, type ClaimNodeData } from "@/graph/layout";
import { fetchDecisions, fetchGraph, fetchReviewQueue, type MetaResponse } from "@/lib/api";
import { formatAbsDate, getActionLabel } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useUIStore } from "@/store/uiStore";

const NODE_TYPES: NodeTypes = {
  claimNode: ClaimNode,
};
const EDGE_TYPES: EdgeTypes = {};

interface MemorySpotlight {
  ids: string[];
  label: string;
}

interface RelationsGraphCanvasProps {
  meta: MetaResponse;
  toolbarAction: ReactNode;
  spotlight: MemorySpotlight | null;
  onClearSpotlight: () => void;
}

function RelationsGraphCanvas({ meta, toolbarAction, spotlight, onClearSpotlight }: RelationsGraphCanvasProps) {
  const { fitView } = useReactFlow<Node<ClaimNodeData>, Edge>();
  const initialized = useNodesInitialized();
  const selectedClaimId = useUIStore((s) => s.selectedClaimId);
  const focusClaimId = useUIStore((s) => s.focusClaimId);
  const highlightedNewClaimId = useUIStore((s) => s.highlightedNewClaimId);
  const highlightedOldClaimId = useUIStore((s) => s.highlightedOldClaimId);
  const eventSeq = useUIStore((s) => s.lastEventSeq);
  const setSelectedClaimId = useUIStore((s) => s.setSelectedClaimId);
  const openReviewItem = useUIStore((s) => s.openReviewItem);
  const clearFocusClaim = useUIStore((s) => s.clearFocusClaim);

  const graphQuery = useQuery({
    queryKey: ["graph"],
    queryFn: () => fetchGraph(),
  });

  const [nodes, setNodes, onNodesChange] = useNodesState<Node<ClaimNodeData>>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [vertical, setVertical] = useState(() => window.matchMedia("(max-width: 639px)").matches);
  useEffect(() => {
    const query = window.matchMedia("(max-width: 639px)");
    const update = () => setVertical(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  const positions = useMemo(
    () => layoutClaimPositions(graphQuery.data?.nodes ?? [], graphQuery.data?.edges ?? [], vertical),
    [graphQuery.data?.nodes, graphQuery.data?.edges, vertical]
  );
  const appliedPositions = useRef<typeof positions | null>(null);
  const relatedNodes = useMemo(
    () => (spotlight?.ids ?? []).filter((id) => positions.has(id)).map((id) => ({ id })),
    [positions, spotlight]
  );

  const layouted = useMemo(() => {
    if (!graphQuery.data) return { nodes: [], edges: [] };
    const layout = buildDagreGraphLayout({
      positions,
      vertical,
      claims: graphQuery.data.nodes,
      links: graphQuery.data.edges,
      meta,
      selectedClaimId,
      highlightedNewClaimId,
      highlightedOldClaimId,
      eventSeq,
      onSelectClaim: setSelectedClaimId,
      onOpenRecheck: openReviewItem,
    });
    if (!relatedNodes.length) return layout;
    const ranks = new Map(relatedNodes.map(({ id }, index) => [id, index + 1]));
    return {
      ...layout,
      nodes: layout.nodes.map((node) => ({
        ...node,
        data: { ...node.data, relatedRank: ranks.get(node.id) },
      })),
    };
  }, [
    eventSeq,
    graphQuery.data,
    highlightedNewClaimId,
    highlightedOldClaimId,
    meta,
    openReviewItem,
    positions,
    relatedNodes,
    selectedClaimId,
    setSelectedClaimId,
    vertical,
  ]);

  useEffect(() => {
    if (!initialized || !relatedNodes.length) return;
    const frame = requestAnimationFrame(() => {
      void fitView({
        nodes: relatedNodes, padding: 0.24, maxZoom: 1,
        duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 240,
      });
    });
    return () => cancelAnimationFrame(frame);
  }, [fitView, initialized, relatedNodes]);

  useEffect(() => {
    const keepPositions = appliedPositions.current === positions;
    appliedPositions.current = positions;
    setNodes((previous) => {
      if (!keepPositions) return layouted.nodes;
      const previousById = new Map(previous.map((node) => [node.id, node]));
      return layouted.nodes.map((node) => ({
        ...previousById.get(node.id),
        ...node,
        position: previousById.get(node.id)?.position ?? node.position,
      }));
    });
    setEdges(layouted.edges);
  }, [layouted.edges, layouted.nodes, positions, setEdges, setNodes]);

  useEffect(() => {
    if (!focusClaimId || nodes.length === 0) return;
    const target = nodes.find((n) => n.id === focusClaimId);
    if (!target) return;
    const timer = setTimeout(() => {
      void fitView({ nodes: [{ id: target.id }], padding: 0.6, duration: 220 });
      clearFocusClaim();
    }, 50);
    return () => clearTimeout(timer);
  }, [clearFocusClaim, fitView, focusClaimId, nodes]);

  const nodeCount = graphQuery.data?.nodes.length ?? 0;
  const edgeCount = graphQuery.data?.edges.length ?? 0;
  const mobileOverview = useMemo(
    () => vertical
      ? [...positions].sort(([, a], [, b]) => a.y - b.y).slice(0, 3).map(([id]) => ({ id }))
      : undefined,
    [positions, vertical]
  );

  return (
    <div className="graph-canvas relative flex min-h-0 flex-1 flex-col overflow-hidden">
      {nodeCount > 0 && (
        <div className="graph-legend-bar relative z-10 flex shrink-0 flex-wrap items-center gap-x-4 gap-y-2 border-b border-rule px-3 py-2">
          {edgeCount > 0 && (
            <EdgeLegend meta={meta} kinds={graphQuery.data?.edges.map((edge) => edge.kind) ?? []} />
          )}
          <div className="ml-auto hidden items-center gap-1.5 font-mono text-m-2 tabular-nums text-ink-2 sm:flex">
            <Layers aria-hidden="true" className="h-3.5 w-3.5 text-status-current" />
            <span>{nodeCount} claims · {edgeCount} links</span>
          </div>
          {toolbarAction}
        </div>
      )}

      {spotlight && (
        <div className="graph-spotlight">
          <div className="min-w-0">
            <strong>{relatedNodes.length ? `${relatedNodes.length} Mem0 ${relatedNodes.length === 1 ? "match" : "matches"}` : "No matches in this view"}</strong>
            <p className="truncate" title={spotlight.label}>{spotlight.label} · Similar claims, not verified links</p>
          </div>
          <button type="button" onClick={onClearSpotlight}>Clear matches</button>
        </div>
      )}

      {nodeCount === 0 ? (
        <div className="relative z-10 flex flex-1 items-center justify-center p-8">
          <div className="card-paper max-w-md overflow-hidden p-8 text-center">
            <div className="mx-auto mb-4 flex h-11 w-11 items-center justify-center rounded-[9px] border border-status-current/25 bg-status-current-soft text-status-current">
              <GitBranch className="h-5 w-5" />
            </div>
            <p className="eyebrow text-status-current">Knowledge graph</p>
            <h2 className="mt-2 font-serif text-m2 font-semibold text-ink">
              No relationships to plot yet
            </h2>
            <p className="mt-2 font-serif text-m0 leading-relaxed text-ink-2">
              Record beliefs and MemoryMesh will draw the support, contradiction,
              and supersession links between them — a living map of what it knows.
            </p>
            <div className="mt-3 flex justify-center">{toolbarAction}</div>
          </div>
        </div>
      ) : (
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={NODE_TYPES}
          edgeTypes={EDGE_TYPES}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onPaneClick={() => setSelectedClaimId(null)}
          fitView
          fitViewOptions={{ padding: 0.1, maxZoom: 1, nodes: mobileOverview }}
          minZoom={0.2}
          maxZoom={1.75}
          proOptions={{ hideAttribution: true }}
          className="min-h-0 flex-1 [&_.react-flow__pane]:cursor-grab [&_.react-flow__pane:active]:cursor-grabbing"
        >
          <Background
            variant={BackgroundVariant.Dots}
            color="var(--rule)"
            gap={19}
            size={1}
          />
          <Controls showInteractive={false} position="bottom-left" />
          <MiniMap
            pannable
            zoomable
            position="bottom-right"
            nodeColor={(n) => (n.data as ClaimNodeData).statusColor}
            nodeStrokeWidth={0}
            nodeBorderRadius={2}
            maskColor="oklch(24% 0.03 258 / 0.06)"
            className="graph-minimap !m-3 !h-20 !w-32 overflow-hidden rounded-xl !border !border-rule !bg-surface-raised/90 !shadow-[var(--shadow-soft)]"
          />
        </ReactFlow>
      )}

      {/* Floating chrome — never blocks the canvas */}
      <div className="pointer-events-none absolute inset-0 z-10">
        <div className="absolute bottom-3 left-1/2 hidden -translate-x-1/2 items-center gap-2 rounded-full border border-rule bg-surface-raised/80 px-3 py-1 font-mono text-m-2 text-ink-3 shadow-[var(--shadow-hair)] backdrop-blur-sm md:flex">
          <MousePointer2 className="h-3 w-3" />
          Drag to pan
          <span className="text-rule-strong">·</span>
          Scroll to zoom
          <span className="text-rule-strong">·</span>
          Click a card to inspect
        </div>
      </div>
    </div>
  );
}

interface LiveGraphPageProps {
  meta: MetaResponse;
}

export function LiveGraphPage({ meta }: LiveGraphPageProps) {
  const [viewMode, setViewMode] = useState<"timeline" | "relations">("timeline");
  const [showOverview, setShowOverview] = useState(true);
  const [spotlight, setSpotlight] = useState<MemorySpotlight | null>(null);

  const selectedClaimId = useUIStore((s) => s.selectedClaimId);
  const setSelectedClaimId = useUIStore((s) => s.setSelectedClaimId);
  const setActivePage = useUIStore((s) => s.setActivePage);
  const setInspectorOpen = useUIStore((s) => s.setInspectorOpen);
  const latestDecisionFromStream = useUIStore((s) => s.latestDecision);
  const highlightedNewClaimId = useUIStore((s) => s.highlightedNewClaimId);

  const graphQuery = useQuery({
    queryKey: ["graph"],
    queryFn: () => fetchGraph(),
  });

  const decisionsQuery = useQuery({
    queryKey: ["decisions", "latest"],
    queryFn: () => fetchDecisions(),
  });
  const reviewsQuery = useQuery({
    queryKey: ["review"],
    queryFn: fetchReviewQueue,
    staleTime: 5_000,
  });

  const latestDecision =
    latestDecisionFromStream ?? decisionsQuery.data?.[0] ?? null;
  const latestClaimId = latestDecision?.new_claim_id ?? latestDecision?.old_claim_id;
  const latestClaim = graphQuery.data?.nodes.find(({ id }) => id === latestClaimId);
  const openReviews = reviewsQuery.data?.filter(({ status }) => status === "OPEN").length;

  const selectedClaim =
    graphQuery.data?.nodes.find((n) => n.id === selectedClaimId) ?? null;
  function showMemoryMatches(ids: string[], label: string) {
    setSpotlight({ ids, label });
    setViewMode("relations");
    setInspectorOpen(false);
  }
  const relatedSearch = <MemorySearch selectedClaim={selectedClaim} onSelect={setSelectedClaimId}
    onShowResults={showMemoryMatches} />;

  const telemetry = useMemo(() => {
    const nodes = graphQuery.data?.nodes ?? [];
    const edges = graphQuery.data?.edges ?? [];
    const current = nodes.filter((n) => n.status === "CURRENT").length;
    const conflicts = edges.filter(
      (e) => e.kind === "SUPERSEDES" || e.kind === "CONTRADICTS"
    ).length;
    const sources = new Set(nodes.map((n) => n.source_id)).size;
    return {
      claims: nodes.length,
      current,
      conflicts,
      sources,
    };
  }, [graphQuery.data]);

  const stats = [
    {
      label: "claims",
      value: telemetry.claims,
      icon: Layers,
      tone: "text-ink",
    },
    {
      label: "current",
      value: telemetry.current,
      icon: Flame,
      tone: "text-status-current",
    },
    {
      label: "conflicts",
      value: telemetry.conflicts,
      icon: GitCompareArrows,
      tone: "text-status-rejected",
    },
    {
      label: "sources",
      value: telemetry.sources,
      icon: Database,
      tone: "text-status-scoped-ink",
    },
  ];

  return (
    <div className="inspector-workspace visualization-workspace">
      <div className="inspector-workspace-main flex min-h-0 min-w-0 flex-col overflow-auto">
        <IngestPanel
          meta={meta}
          toolbarStart={
            <>
              <h1 className="sr-only">{viewMode === "timeline" ? "Belief timeline" : "Relations graph"}</h1>
              <div className="ledger-segments" role="tablist" aria-label="Ledger view">
                <button type="button" role="tab" aria-label="Belief Timeline" aria-selected={viewMode === "timeline"} onClick={() => setViewMode("timeline")}>
                  <Layers aria-hidden="true" className="h-3.5 w-3.5" />
                  <span><span className="hidden sm:inline">Belief </span>Timeline</span>
                </button>
                <button type="button" role="tab" aria-label="Relations Graph" aria-selected={viewMode === "relations"} onClick={() => setViewMode("relations")}>
                  <GitBranch aria-hidden="true" className="h-3.5 w-3.5" />
                  <span><span className="hidden sm:inline">Relations </span>Graph</span>
                </button>
              </div>
              <dl className="ledger-metrics">
                {stats.map(({ label, value, icon: Icon, tone }) => (
                  <div key={label} className="ledger-metric">
                    <dt><Icon aria-hidden="true" className={cn("h-3.5 w-3.5", tone)} />{label}</dt>
                    <dd className={cn("tabular-nums", tone)}>{value}</dd>
                  </div>
                ))}
              </dl>
              <button
                type="button"
                className="brief-toggle mesh-jump"
                aria-label={showOverview ? "Hide workspace overview" : "Show workspace overview"}
                aria-expanded={showOverview && !graphQuery.isLoading}
                aria-controls="workspace-overview"
                title={showOverview ? "Hide workspace overview" : "Show workspace overview"}
                disabled={graphQuery.isLoading}
                onClick={() => setShowOverview((visible) => !visible)}
              >
                <PanelBottom aria-hidden="true" className="h-4 w-4" />
              </button>
            </>
          }
          renderCanvas={(addClaimAction) => (
            <div className="workspace-canvas flex min-h-72 flex-1 flex-col overflow-hidden">
              {graphQuery.isLoading ? (
                <div className="flex-1 space-y-3 p-6">
                  <Skeleton className="h-10 w-full" />
                  <Skeleton className="h-14 w-full" />
                  <Skeleton className="h-14 w-full" />
                </div>
              ) : viewMode === "timeline" ? (
                <BeliefTimeline
                  nodes={graphQuery.data?.nodes ?? []}
                  edges={graphQuery.data?.edges ?? []}
                  meta={meta}
                  selectedClaimId={selectedClaimId}
                  highlightedClaimId={highlightedNewClaimId}
                  onSelectClaim={setSelectedClaimId}
                  allowDateFilter
                  toolbarAction={relatedSearch}
                  emptyAction={addClaimAction}
                />
              ) : (
                <ReactFlowProvider>
                  <RelationsGraphCanvas meta={meta} toolbarAction={relatedSearch} spotlight={spotlight}
                    onClearSpotlight={() => setSpotlight(null)} />
                </ReactFlowProvider>
              )}
            </div>
          )}
        />

        <section id="workspace-overview" className="workspace-brief" aria-label="Workspace overview" hidden={!showOverview || graphQuery.isLoading}>
            <article className="brief-card brief-card-decision">
              <div className="brief-label">
                <ScrollText aria-hidden="true" />
                <h2>Latest decision</h2>
                {latestDecision && <span>{formatAbsDate(latestDecision.created_at)}</span>}
              </div>
              <p className="brief-value">
                {latestDecision ? getActionLabel(meta, latestDecision.action) : "No decisions yet"}
                {latestClaim && <span className="truncate font-normal text-ink-2"> · {latestClaim.subject}</span>}
              </p>
              <button
                type="button"
                className="brief-action"
                onClick={() => latestClaim ? setSelectedClaimId(latestClaim.id) : setActivePage("decision-log")}
              >
                {latestClaim ? "View affected claim" : "Open decision log"} <ArrowRight aria-hidden="true" />
              </button>
            </article>

            <article className="brief-card brief-card-review">
              <div className="brief-label">
                <Inbox aria-hidden="true" />
                <h2>Review queue</h2>
              </div>
              <p className="brief-value">
                {openReviews === undefined
                  ? reviewsQuery.isError ? "Count unavailable" : "Checking queue…"
                  : openReviews === 0 ? "No claims waiting" : `${openReviews} awaiting review`}
              </p>
              <button type="button" className="brief-action" onClick={() => setActivePage("review-queue")}>
                Open review queue <ArrowRight aria-hidden="true" />
              </button>
            </article>

            <article className="brief-card brief-card-guide">
               <img src="/mesh-mascot.svg" width={48} height={48} alt="" className="mascot-tile" />
              <div className="min-w-0">
                <h2>{viewMode === "timeline" ? "Read the timeline" : "Explore connections"}</h2>
                <p>{viewMode === "timeline"
                  ? "Each bar shows when a claim was valid. Select anywhere on it to see the evidence."
                  : "Follow the arrows to see how claims are linked. Select a card for its source and decision history."}</p>
              </div>
            </article>
        </section>
      </div>

      <InspectorDock floating>
        <InspectorPanel
          meta={meta}
          latestDecision={latestDecision}
          decisions={decisionsQuery.data}
          claims={graphQuery.data?.nodes}
          relatedAction={selectedClaim && <MemorySearch selectedClaim={selectedClaim} onSelect={setSelectedClaimId}
            onShowResults={showMemoryMatches} searchSelectedOnOpen />}
          selectedClaim={selectedClaim}
        />
      </InspectorDock>
    </div>
  );
}
