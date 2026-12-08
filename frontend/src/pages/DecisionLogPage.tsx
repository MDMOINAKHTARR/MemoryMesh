import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Gavel, PanelRight, Scale } from "lucide-react";

import { BeliefTimeline } from "@/components/BeliefTimeline";
import { InspectorDock } from "@/components/InspectorDock";
import { DecisionSummary, InspectorDetails } from "@/components/InspectorPanel";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchDecisions, fetchGraph, type Decision, type MetaResponse } from "@/lib/api";
import { decisionCopy } from "@/lib/decisionCopy";
import {
  formatAbsDateTime,
  getActionLabel,
} from "@/lib/format";
import { cn } from "@/lib/utils";
import { useUIStore } from "@/store/uiStore";

interface DecisionLogPageProps {
  meta: MetaResponse;
}

const DETAILS_ID = "decision-inspector";
const DETAILS_TOGGLE_ID = "decision-inspector-toggle";

export function DecisionLogPage({ meta }: DecisionLogPageProps) {
  const actionFilter = useUIStore((s) => s.decisionActionFilter);
  const sourceFilter = useUIStore((s) => s.decisionSourceFilter);
  const setActionFilter = useUIStore((s) => s.setDecisionActionFilter);
  const setSourceFilter = useUIStore((s) => s.setDecisionSourceFilter);
  const focusClaimOnGraph = useUIStore((s) => s.focusClaimOnGraph);

  const [hoveredDecision, setHoveredDecision] = useState<Decision | null>(null);
  const [selectedDecisionId, setSelectedDecisionId] = useState<string | null>(null);
  const [detailsOpen, setDetailsOpen] = useState(() => window.matchMedia("(min-width: 1024px)").matches);

  const decisionsQuery = useQuery({
    queryKey: ["decisions", actionFilter, sourceFilter],
    queryFn: () =>
      fetchDecisions({
        action: actionFilter || undefined,
        source: sourceFilter || undefined,
      }),
  });

  const graphQuery = useQuery({
    queryKey: ["graph"],
    queryFn: () => fetchGraph(),
  });
  const claimsById = useMemo(
    () => new Map((graphQuery.data?.nodes ?? []).map((claim) => [claim.id, claim])),
    [graphQuery.data?.nodes]
  );

  const decisions = useMemo(
    () => decisionsQuery.data ?? [],
    [decisionsQuery.data]
  );
  const activeDecision =
    hoveredDecision ??
    decisions.find((d) => d.id === selectedDecisionId) ??
    decisions[0] ??
    null;

  const highlightedClaimId =
    activeDecision?.new_claim_id ?? activeDecision?.old_claim_id ?? null;

  const actionClass = (action: string) => {
    switch (action) {
      case "REJECT":
        return "text-status-rejected";
      case "QUARANTINE":
        return "bg-status-quarantined px-1 text-ink";
      case "COEXIST":
        return "text-status-scoped-ink";
      case "REPLACE":
      case "INSERT":
        return "text-status-current";
      default:
        return "text-ink-2";
    }
  };

  const uniqueSources = useMemo(() => {
    const s = new Set<string>();
    for (const d of decisions) {
      if (d.source_id) s.add(d.source_id);
    }
    return Array.from(s).sort();
  }, [decisions]);

  const actionCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const d of decisions) counts[d.action] = (counts[d.action] ?? 0) + 1;
    return counts;
  }, [decisions]);

  return (
    <div className="inspector-workspace decision-workspace">
      {/* Left 8-col Ruled Docket Table */}
      <div className="workbench-panel inspector-workspace-main flex min-h-0 flex-col overflow-hidden">
        {/* Header + Filters */}
        <div className="analysis-heading analysis-heading-decisions border-b border-rule px-4 py-3.5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
                <span className="section-emblem">
                <Gavel className="h-4 w-4" />
              </span>
              <div>
                <p className="section-purpose">Audit trail</p>
                <h1 className="page-title">Decision log</h1>
                <p className="page-subtitle mt-0.5 text-m-2">
                  See what changed, which claim it affected, and why.
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button id={DETAILS_TOGGLE_ID} type="button" size="sm" variant="outline"
                aria-expanded={detailsOpen} aria-controls={DETAILS_ID} onClick={() => setDetailsOpen((value) => !value)}>
                <PanelRight aria-hidden="true" className="h-4 w-4" /> {detailsOpen ? "Hide details" : "Show details"}
              </Button>
              <div className="w-40">
                <select
                  aria-label="Filter by action"
                  value={actionFilter}
                  onChange={(e) => setActionFilter(e.target.value)}
                  className="field field-mono h-8"
                >
                  <option value="">All actions</option>
                  {meta.actions.map((act) => (
                    <option key={act} value={act}>
                      {getActionLabel(meta, act)}
                    </option>
                  ))}
                </select>
              </div>

              <div className="w-44">
                <select
                  aria-label="Filter by source"
                  value={sourceFilter}
                  onChange={(e) => setSourceFilter(e.target.value)}
                  className="field field-mono h-8"
                >
                  <option value="">All sources</option>
                  {uniqueSources.map((src) => (
                    <option key={src} value={src}>
                      {src}
                    </option>
                  ))}
                </select>
              </div>

              {(actionFilter || sourceFilter) && (
                <button
                  type="button"
                  onClick={() => {
                    setActionFilter("");
                    setSourceFilter("");
                  }}
                  className="cursor-pointer rounded-full border border-rule px-2.5 py-1 font-mono text-m-2 uppercase tracking-[0.06em] text-ink-3 transition-colors hover:border-ink hover:text-ink"
                >
                  Clear
                </button>
              )}

              <span className="rounded-full border border-rule bg-surface-alt px-2.5 py-1 font-mono text-m-2 tabular-nums text-ink-2">
                {decisions.length} decisions
              </span>
            </div>
          </div>

          {/* Action summary ribbon */}
          <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
            {meta.actions.map((act) => {
              const count = actionCounts[act] ?? 0;
              const active = actionFilter === act;
              return (
                <button
                  key={act}
                  type="button"
                  onClick={() => setActionFilter(active ? "" : act)}
                  disabled={count === 0 && !active}
                  className={cn(
                    "inline-flex cursor-pointer items-center gap-1.5 rounded-full border px-2 py-0.5 font-mono text-m-2 uppercase tracking-[0.06em] transition-colors disabled:cursor-default disabled:opacity-40",
                    act === "QUARANTINE" ? "" : "bg-surface-raised",
                    actionClass(act),
                    active
                      ? "border-ink ring-1 ring-ink/15"
                      : "border-rule hover:border-rule-strong"
                  )}
                >
                  {getActionLabel(meta, act)}
                  <span className="text-[9px] font-bold tabular-nums opacity-70">{count}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Docket Table */}
        <div className="min-h-0 flex-1 overflow-auto bg-surface-raised/40">
          {decisionsQuery.isLoading ? (
            <div className="space-y-2 p-4">
              <Skeleton className="h-8 w-full" />
              <Skeleton className="h-8 w-full" />
              <Skeleton className="h-8 w-full" />
            </div>
          ) : decisions.length === 0 ? (
            <div className="grain-soft flex h-full items-center justify-center p-8">
              <div className="card-paper max-w-sm p-6 text-center">
                <Scale className="mx-auto h-6 w-6 text-ink-3" />
                <p className="mt-2 font-serif text-m0 font-semibold text-ink">
                  No decisions match this filter
                </p>
                <p className="mt-1 text-m-1 text-ink-2">
                  Clear the filters or load example claims from the Timeline.
                </p>
              </div>
            </div>
          ) : (
            <table className="ledger-table decision-table w-full min-w-[19rem] table-fixed border-collapse text-left">
              <thead className="sticky top-0 z-10 border-b border-rule bg-ground/95 font-mono text-m-2 uppercase tracking-[0.1em] text-ink-3 backdrop-blur-sm">
                <tr>
                  <th className="w-[21%] px-3 py-2 font-medium">When</th>
                  <th className="w-[26%] px-3 py-2 font-medium sm:w-32">Action</th>
                  <th className="px-3 py-2 font-medium">What happened</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rule/70">
                {decisions.map((d) => {
                  const isSelected = selectedDecisionId === d.id;
                  const copy = decisionCopy(
                    d, claimsById.get(d.new_claim_id ?? ""), claimsById.get(d.old_claim_id ?? "")
                  );
                  return (
                    <tr
                      key={d.id}
                      data-selected={isSelected}
                      onMouseEnter={() => setHoveredDecision(d)}
                      onMouseLeave={() => setHoveredDecision(null)}
                      onClick={() => {
                        setSelectedDecisionId(d.id);
                        setDetailsOpen(true);
                      }}
                      className={cn(
                        "cursor-pointer border-l-2 transition-colors duration-150",
                        isSelected
                          ? "border-l-status-current bg-status-current-soft"
                          : "border-l-transparent hover:bg-ground/70"
                      )}
                    >
                      <td
                        className="px-3 py-2 text-m-2 tabular-nums text-ink-3"
                      >
                        <time dateTime={d.created_at}>{formatAbsDateTime(d.created_at)}</time>
                      </td>
                      <td className="px-3 py-2">
                        <button
                          type="button"
                          aria-pressed={isSelected}
                          className={cn(
                            "max-w-full cursor-pointer break-words rounded-sm text-left text-m-2 font-semibold underline-offset-3 hover:underline",
                            actionClass(d.action)
                          )}
                        >
                          {getActionLabel(meta, d.action)}
                        </button>
                      </td>
                      <td className="break-words px-3 py-2 text-m-1 text-ink">
                        <p>{copy.description}</p>
                        {d.source_id && <p className="mt-1 text-m-2 text-ink-3">Source: {d.source_id}</p>}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </div>

      <InspectorDock id={DETAILS_ID} toggleId={DETAILS_TOGGLE_ID} title="Decision details"
        expanded={detailsOpen} onExpandedChange={setDetailsOpen}>
        <div className="inspector-reading">
          {activeDecision ? (
            <>
              <DecisionSummary key={activeDecision.id} decision={activeDecision} meta={meta}
                incoming={claimsById.get(activeDecision.new_claim_id ?? "")} previous={claimsById.get(activeDecision.old_claim_id ?? "")}
                onOpenClaim={highlightedClaimId ? () => focusClaimOnGraph(highlightedClaimId) : undefined} />
              <InspectorDetails label="Timeline preview">
                <div className="flex h-72 overflow-hidden rounded-md border border-rule">
                  <BeliefTimeline nodes={graphQuery.data?.nodes ?? []} edges={graphQuery.data?.edges ?? []}
                    meta={meta} selectedClaimId={highlightedClaimId} highlightedClaimId={highlightedClaimId}
                    onSelectClaim={focusClaimOnGraph} />
                </div>
              </InspectorDetails>
            </>
          ) : <p className="text-m-1 text-ink-2">Select a decision to see what changed and why.</p>}
        </div>
      </InspectorDock>
    </div>
  );
}
