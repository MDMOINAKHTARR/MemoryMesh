import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, FilterX, Scale } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchDecisions,
  fetchSources,
  type Decision,
  type MetaResponse,
} from "@/lib/api";
import { useUIStore } from "@/store/uiStore";

interface DecisionLogPageProps {
  meta: MetaResponse;
}

function formatNumber(val: number | null | undefined, signed = false): string {
  if (val === null || val === undefined) return "n/a";
  return `${signed && val >= 0 ? "+" : ""}${val.toFixed(2)}`;
}

export function DecisionLogPage({ meta }: DecisionLogPageProps) {
  const actionFilter = useUIStore((s) => s.decisionActionFilter);
  const sourceFilter = useUIStore((s) => s.decisionSourceFilter);
  const setActionFilter = useUIStore((s) => s.setDecisionActionFilter);
  const setSourceFilter = useUIStore((s) => s.setDecisionSourceFilter);
  const focusClaimOnGraph = useUIStore((s) => s.focusClaimOnGraph);
  const setActivePage = useUIStore((s) => s.setActivePage);

  const decisionsQuery = useQuery({
    queryKey: ["decisions", actionFilter, sourceFilter],
    queryFn: () =>
      fetchDecisions({
        action: actionFilter || undefined,
        source: sourceFilter || undefined,
      }),
  });

  const sourcesQuery = useQuery({
    queryKey: ["sources"],
    queryFn: fetchSources,
  });

  const handleRowSelect = (dec: Decision) => {
    const targetClaimId = dec.new_claim_id ?? dec.old_claim_id;
    if (targetClaimId) {
      focusClaimOnGraph(targetClaimId);
    } else {
      setActivePage("live-graph");
    }
  };

  const hasFilters = Boolean(actionFilter || sourceFilter);

  return (
    <div className="flex h-full flex-col gap-4 p-5">
      {/* Header & Filters */}
      <div className="flex flex-wrap items-end justify-between gap-3 rounded-md border border-border bg-card/90 p-3.5">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
            <Scale className="h-4 w-4 text-[color:var(--status-current)]" />
            <span>Decision Audit Log</span>
            {decisionsQuery.data && (
              <span className="rounded bg-secondary px-1.5 py-0.5 text-[10px] text-muted-foreground">
                {decisionsQuery.data.length} rows
              </span>
            )}
          </div>
          <p className="mt-1 text-[11px] text-muted-foreground">
            Click any row to focus its claim node on the Live Graph.
          </p>
        </div>

        <div className="flex flex-wrap items-end gap-2.5">
          <div>
            <label
              htmlFor="decision-filter-action"
              className="mb-1 block text-[10px] uppercase tracking-wider text-muted-foreground"
            >
              Action
            </label>
            <select
              id="decision-filter-action"
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
              className="h-8 rounded border border-input bg-background px-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            >
              <option value="">All actions</option>
              {meta.actions.map((act) => (
                <option key={act} value={act}>
                  {meta.action_labels[act] ?? act}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="decision-filter-source"
              className="mb-1 block text-[10px] uppercase tracking-wider text-muted-foreground"
            >
              Source
            </label>
            <select
              id="decision-filter-source"
              value={sourceFilter}
              onChange={(e) => setSourceFilter(e.target.value)}
              className="h-8 rounded border border-input bg-background px-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            >
              <option value="">All sources</option>
              {sourcesQuery.data?.map((src) => (
                <option key={src.id} value={src.id}>
                  {src.name} ({src.trust.toFixed(2)})
                </option>
              ))}
            </select>
          </div>

          {hasFilters && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => {
                setActionFilter("");
                setSourceFilter("");
              }}
            >
              <FilterX className="h-3.5 w-3.5" />
              Clear
            </Button>
          )}
        </div>
      </div>

      {/* Table container */}
      <div className="min-h-0 flex-1 overflow-auto rounded-md border border-border bg-card/90">
        {decisionsQuery.isLoading ? (
          <div className="space-y-2 p-4">
            <Skeleton className="h-9 w-full" />
            <Skeleton className="h-9 w-full" />
            <Skeleton className="h-9 w-full" />
            <Skeleton className="h-9 w-full" />
          </div>
        ) : decisionsQuery.isError ? (
          <div className="p-6 text-center text-xs text-[color:var(--status-rejected)]">
            Failed to load decisions from GET /decisions.
          </div>
        ) : !decisionsQuery.data || decisionsQuery.data.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center p-8 text-center">
            <Scale className="h-6 w-6 text-muted-foreground" />
            <p className="mt-2 text-xs font-semibold text-foreground">
              {hasFilters
                ? "No decisions match the active filters"
                : "No decisions recorded yet"}
            </p>
            <p className="mt-1 text-[11px] text-muted-foreground">
              {hasFilters
                ? "Clear the action or source filter to view all logged decisions."
                : "Open the Live Graph and seed the demo world or ingest a statement."}
            </p>
            {!hasFilters && (
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="mt-3"
                onClick={() => setActivePage("live-graph")}
              >
                Go to Live Graph
              </Button>
            )}
          </div>
        ) : (
          <table className="w-full border-collapse text-left text-xs">
            <thead className="sticky top-0 z-10 border-b border-border bg-card text-[10px] uppercase tracking-wider text-muted-foreground">
              <tr>
                <th className="px-3 py-2.5">Time</th>
                <th className="px-3 py-2.5">Action</th>
                <th className="px-3 py-2.5">Conflict Type</th>
                <th className="px-3 py-2.5">Source</th>
                <th className="px-3 py-2.5 text-right">New</th>
                <th className="px-3 py-2.5 text-right">Old</th>
                <th className="px-3 py-2.5 text-right">Margin</th>
                <th className="px-3 py-2.5">Reason</th>
                <th className="px-3 py-2.5 text-right">Focus</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/70">
              {decisionsQuery.data.map((dec) => {
                const actionColor = meta.action_colors[dec.action] ?? "#22d3ee";
                const actionLabel = meta.action_labels[dec.action] ?? dec.action;
                const conflictLabel =
                  meta.conflict_labels[dec.conflict_type] ?? dec.conflict_type;
                return (
                  <tr
                    key={dec.id}
                    tabIndex={0}
                    role="button"
                    aria-label={`Focus graph node for ${actionLabel} decision ${dec.id}`}
                    onClick={() => handleRowSelect(dec)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        handleRowSelect(dec);
                      }
                    }}
                    className="cursor-pointer transition-colors hover:bg-accent/60 focus-visible:bg-accent/70 focus-visible:outline-none"
                  >
                    <td className="whitespace-nowrap px-3 py-2.5 text-[11px] text-muted-foreground">
                      {dec.created_at.slice(11, 19)}Z
                    </td>
                    <td className="whitespace-nowrap px-3 py-2.5">
                      <span
                        style={{
                          color: actionColor,
                          borderColor: `${actionColor}66`,
                          backgroundColor: `${actionColor}1c`,
                        }}
                        className="inline-flex rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider"
                      >
                        {actionLabel}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-3 py-2.5 text-[11px] text-secondary-foreground">
                      {conflictLabel}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2.5 text-[11px] text-foreground">
                      {dec.source_id ?? "n/a"}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2.5 text-right text-[11px] text-foreground">
                      {formatNumber(dec.score_new)}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2.5 text-right text-[11px] text-muted-foreground">
                      {formatNumber(dec.score_old)}
                    </td>
                    <td
                      style={{ color: actionColor }}
                      className="whitespace-nowrap px-3 py-2.5 text-right text-[11px] font-semibold"
                    >
                      {formatNumber(dec.margin, true)}
                    </td>
                    <td className="max-w-md px-3 py-2.5 text-[11px] leading-snug text-foreground">
                      {dec.reason}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2.5 text-right">
                      <ArrowUpRight className="ml-auto h-3.5 w-3.5 text-muted-foreground" />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
