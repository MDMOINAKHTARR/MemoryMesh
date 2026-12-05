import "@xyflow/react/dist/style.css";

import { useEffect, useMemo } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Background,
  Controls,
  MiniMap,
  Panel,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type NodeTypes,
} from "@xyflow/react";
import { DatabaseZap, GitBranch, Loader2 } from "lucide-react";

import { IngestPanel } from "@/components/IngestPanel";
import { InspectorPanel } from "@/components/InspectorPanel";
import { TimeTravelBar } from "@/components/TimeTravelBar";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ClaimNode } from "@/graph/ClaimNode";
import { EdgeLegend } from "@/graph/EdgeLegend";
import { buildDagreGraphLayout, type ClaimNodeData } from "@/graph/layout";
import {
  fetchDecisions,
  fetchGraph,
  seedDemoWorld,
  type MetaResponse,
} from "@/lib/api";
import { useUIStore } from "@/store/uiStore";

const NODE_TYPES: NodeTypes = {
  claimNode: ClaimNode,
};

interface GraphCanvasProps {
  meta: MetaResponse;
}

function GraphCanvasInner({ meta }: GraphCanvasProps) {
  const queryClient = useQueryClient();
  const { fitView } = useReactFlow();

  const asOf = useUIStore((s) => s.asOf);
  const selectedClaimId = useUIStore((s) => s.selectedClaimId);
  const focusClaimId = useUIStore((s) => s.focusClaimId);
  const highlightedNewClaimId = useUIStore((s) => s.highlightedNewClaimId);
  const highlightedOldClaimId = useUIStore((s) => s.highlightedOldClaimId);
  const lastEventSeq = useUIStore((s) => s.lastEventSeq);
  const setSelectedClaimId = useUIStore((s) => s.setSelectedClaimId);
  const openReviewItem = useUIStore((s) => s.openReviewItem);
  const clearFocusClaim = useUIStore((s) => s.clearFocusClaim);
  const pushToast = useUIStore((s) => s.pushToast);

  const graphQuery = useQuery({
    queryKey: ["graph", asOf],
    queryFn: () => fetchGraph(asOf),
  });

  const seedMutation = useMutation({
    mutationFn: seedDemoWorld,
    onSuccess: (res) => {
      pushToast({
        kind: "info",
        title: "Demo world seeded",
        description: `Processed ${res.events_processed} events through /ingest.`,
      });
      void queryClient.invalidateQueries({ queryKey: ["graph"] });
      void queryClient.invalidateQueries({ queryKey: ["decisions"] });
      void queryClient.invalidateQueries({ queryKey: ["sources"] });
      void queryClient.invalidateQueries({ queryKey: ["meta"] });
    },
    onError: (err) => {
      pushToast({
        kind: "error",
        title: "Seed demo failed",
        description: err instanceof Error ? err.message : String(err),
      });
    },
  });

  const layout = useMemo(() => {
    const data = graphQuery.data;
    if (!data) {
      return { nodes: [], edges: [], hasDimmedLane: false, dimmedLaneY: 0 };
    }
    return buildDagreGraphLayout({
      claims: data.nodes,
      links: data.edges,
      meta,
      selectedClaimId,
      highlightedNewClaimId,
      highlightedOldClaimId,
      eventSeq: lastEventSeq,
      onSelectClaim: setSelectedClaimId,
      onOpenRecheck: openReviewItem,
    });
  }, [
    graphQuery.data,
    meta,
    selectedClaimId,
    highlightedNewClaimId,
    highlightedOldClaimId,
    lastEventSeq,
    setSelectedClaimId,
    openReviewItem,
  ]);

  // Smoothly focus a specific node when navigated from Decision Log or History Chain.
  useEffect(() => {
    if (!focusClaimId) return;
    const exists = layout.nodes.some((n) => n.id === focusClaimId);
    if (!exists) return;
    void fitView({
      nodes: [{ id: focusClaimId }],
      duration: 420,
      padding: 0.4,
      maxZoom: 1.1,
    });
    clearFocusClaim();
  }, [focusClaimId, layout.nodes, fitView, clearFocusClaim]);

  // Auto-fit canvas gently when node count changes (and no explicit node focus is pending).
  const nodeCount = layout.nodes.length;
  useEffect(() => {
    if (nodeCount === 0 || focusClaimId) return;
    void fitView({ duration: 380, padding: 0.22, maxZoom: 1.05 });
  }, [nodeCount, focusClaimId, fitView]);

  if (graphQuery.isLoading) {
    return (
      <div className="flex flex-1 flex-col gap-4 p-6">
        <Skeleton className="h-8 w-56" />
        <div className="grid grid-cols-3 gap-4">
          <Skeleton className="h-36 w-full" />
          <Skeleton className="h-36 w-full" />
          <Skeleton className="h-36 w-full" />
        </div>
      </div>
    );
  }

  if (graphQuery.isError) {
    return (
      <div className="flex flex-1 items-center justify-center p-6">
        <div className="max-w-md rounded-md border border-[color:var(--status-rejected)]/50 bg-card p-5 text-center">
          <p className="text-xs font-semibold text-[color:var(--status-rejected)]">
            Unable to load memory graph from GET /graph
          </p>
          <p className="mt-1 text-[11px] text-muted-foreground">
            {graphQuery.error instanceof Error
              ? graphQuery.error.message
              : "Check that the FastAPI backend is running."}
          </p>
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="mt-3"
            onClick={() => void graphQuery.refetch()}
          >
            Retry
          </Button>
        </div>
      </div>
    );
  }

  if (layout.nodes.length === 0) {
    return (
      <div className="flex flex-1 items-center justify-center p-6">
        <div className="max-w-md rounded-md border border-border bg-card/90 p-6 text-center">
          <GitBranch className="mx-auto h-7 w-7 text-[color:var(--status-current)]" />
          <h2 className="mt-3 text-sm font-semibold text-foreground">
            Memory Graph Empty
          </h2>
          <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
            No claims are stored yet. Use the preset event buttons on the left to watch live conflict decisions, or seed the entire demo world in one click.
          </p>
          <Button
            type="button"
            size="sm"
            disabled={seedMutation.isPending}
            onClick={() => seedMutation.mutate()}
            className="mt-4"
          >
            {seedMutation.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <DatabaseZap className="h-3.5 w-3.5" />
            )}
            Seed Demo World
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="relative h-full min-h-0 flex-1">
      <ReactFlow
        nodes={layout.nodes}
        edges={layout.edges}
        nodeTypes={NODE_TYPES}
        onPaneClick={() => setSelectedClaimId(null)}
        fitView
        minZoom={0.35}
        maxZoom={1.6}
        proOptions={{ hideAttribution: true }}
      >
        <Background color="#1f2735" gap={28} size={1} />
        <Controls showInteractive={false} />
        <MiniMap
          pannable
          zoomable
          nodeColor={(node) => {
            const d = node.data as ClaimNodeData | undefined;
            return d?.statusColor ?? "#64748b";
          }}
          maskColor="rgba(9, 11, 15, 0.72)"
          className="!border !border-border !bg-card"
        />
        <Panel position="top-left">
          <div className="flex items-center gap-2 rounded-md border border-border bg-card/90 px-2.5 py-1 text-[10px] text-muted-foreground backdrop-blur-sm">
            <span>
              Nodes: <strong className="text-foreground">{layout.nodes.length}</strong>
            </span>
            <span>|</span>
            <span>
              Edges: <strong className="text-foreground">{layout.edges.length}</strong>
            </span>
          </div>
        </Panel>
        <Panel position="bottom-left">
          <EdgeLegend meta={meta} hasDimmedLane={layout.hasDimmedLane} />
        </Panel>
      </ReactFlow>
    </div>
  );
}

interface LiveGraphPageProps {
  meta: MetaResponse;
}

export function LiveGraphPage({ meta }: LiveGraphPageProps) {
  const asOf = useUIStore((s) => s.asOf);
  const selectedClaimId = useUIStore((s) => s.selectedClaimId);
  const liveLatestDecision = useUIStore((s) => s.latestDecision);

  const graphQuery = useQuery({
    queryKey: ["graph", asOf],
    queryFn: () => fetchGraph(asOf),
  });

  const decisionsQuery = useQuery({
    queryKey: ["decisions", "", ""],
    queryFn: () => fetchDecisions(),
  });

  const latestDecision =
    liveLatestDecision ?? decisionsQuery.data?.[0] ?? null;

  const selectedClaim =
    graphQuery.data?.nodes.find((n) => n.id === selectedClaimId) ?? null;

  return (
    <div className="flex h-full min-h-0 w-full overflow-hidden">
      <IngestPanel meta={meta} />
      <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
        <ReactFlowProvider>
          <GraphCanvasInner meta={meta} />
        </ReactFlowProvider>
        <TimeTravelBar meta={meta} />
      </div>
      <InspectorPanel
        meta={meta}
        latestDecision={latestDecision}
        selectedClaim={selectedClaim}
      />
    </div>
  );
}
