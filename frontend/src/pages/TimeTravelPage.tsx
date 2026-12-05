import "@xyflow/react/dist/style.css";

import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Background,
  Controls,
  Panel,
  ReactFlow,
  ReactFlowProvider,
  type NodeTypes,
} from "@xyflow/react";
import { Clock } from "lucide-react";

import { TimeTravelBar } from "@/components/TimeTravelBar";
import { Skeleton } from "@/components/ui/skeleton";
import { ClaimNode } from "@/graph/ClaimNode";
import { EdgeLegend } from "@/graph/EdgeLegend";
import { buildDagreGraphLayout } from "@/graph/layout";
import { fetchGraph, type MetaResponse } from "@/lib/api";
import { useUIStore } from "@/store/uiStore";

const NODE_TYPES: NodeTypes = {
  claimNode: ClaimNode,
};

interface TimeTravelPageProps {
  meta: MetaResponse;
}

export function TimeTravelPage({ meta }: TimeTravelPageProps) {
  const asOf = useUIStore((s) => s.asOf);
  const selectedClaimId = useUIStore((s) => s.selectedClaimId);
  const setSelectedClaimId = useUIStore((s) => s.setSelectedClaimId);
  const openReviewItem = useUIStore((s) => s.openReviewItem);

  const graphQuery = useQuery({
    queryKey: ["graph", asOf],
    queryFn: () => fetchGraph(asOf),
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
      highlightedNewClaimId: null,
      highlightedOldClaimId: null,
      eventSeq: 0,
      onSelectClaim: setSelectedClaimId,
      onOpenRecheck: openReviewItem,
    });
  }, [graphQuery.data, meta, selectedClaimId, setSelectedClaimId, openReviewItem]);

  return (
    <div className="flex h-full min-h-0 flex-col overflow-hidden">
      <div className="relative min-h-0 flex-1">
        {graphQuery.isLoading ? (
          <div className="space-y-3 p-6">
            <Skeleton className="h-8 w-56" />
            <Skeleton className="h-64 w-full" />
          </div>
        ) : layout.nodes.length === 0 ? (
          <div className="flex h-full items-center justify-center p-6 text-center">
            <div className="max-w-md rounded-md border border-border bg-card/90 p-6">
              <Clock className="mx-auto h-7 w-7 text-[color:var(--status-current)]" />
              <p className="mt-2 text-xs font-semibold text-foreground">
                No claims believed valid {asOf ? `as of ${asOf}` : "yet"}
              </p>
              <p className="mt-1 text-[11px] text-muted-foreground">
                Scrub the timeline slider below or seed the demo world on the Live Graph page.
              </p>
            </div>
          </div>
        ) : (
          <ReactFlowProvider>
            <ReactFlow
              nodes={layout.nodes}
              edges={layout.edges}
              nodeTypes={NODE_TYPES}
              fitView
              minZoom={0.35}
              maxZoom={1.6}
              proOptions={{ hideAttribution: true }}
            >
              <Background color="#1f2735" gap={28} size={1} />
              <Controls showInteractive={false} />
              <Panel position="top-left">
                <div className="rounded-md border border-border bg-card/90 px-3 py-1.5 text-[11px] text-foreground backdrop-blur-sm">
                  Belief state:{" "}
                  <strong className="text-[color:var(--status-current)]">
                    {asOf ? `as_of ${asOf}` : "NOW (Live)"}
                  </strong>{" "}
                  ({layout.nodes.length} claims)
                </div>
              </Panel>
              <Panel position="bottom-left">
                <EdgeLegend meta={meta} hasDimmedLane={layout.hasDimmedLane} />
              </Panel>
            </ReactFlow>
          </ReactFlowProvider>
        )}
      </div>

      <TimeTravelBar meta={meta} />
    </div>
  );
}
