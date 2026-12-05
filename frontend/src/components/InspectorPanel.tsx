import { useQuery } from "@tanstack/react-query";
import { ArrowRight, FileText, GitCommitHorizontal, Scale, X } from "lucide-react";
import { motion } from "motion/react";

import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchClaimHistory,
  type Decision,
  type GraphNode,
  type MetaResponse,
} from "@/lib/api";
import { useUIStore } from "@/store/uiStore";

interface InspectorPanelProps {
  meta: MetaResponse;
  latestDecision: Decision | null;
  selectedClaim: GraphNode | null;
}

function formatScore(val: number | null | undefined): string {
  if (val === null || val === undefined) return "n/a";
  return val.toFixed(2);
}

function formatMargin(val: number | null | undefined): string {
  if (val === null || val === undefined) return "n/a";
  return `${val >= 0 ? "+" : ""}${val.toFixed(2)}`;
}

export function InspectorPanel({
  meta,
  latestDecision,
  selectedClaim,
}: InspectorPanelProps) {
  const setSelectedClaimId = useUIStore((s) => s.setSelectedClaimId);
  const focusClaimOnGraph = useUIStore((s) => s.focusClaimOnGraph);

  const historyQuery = useQuery({
    queryKey: ["claim-history", selectedClaim?.id],
    queryFn: () => fetchClaimHistory(selectedClaim!.id),
    enabled: Boolean(selectedClaim?.id),
  });

  const actionColor = latestDecision
    ? meta.action_colors[latestDecision.action] ?? "#22d3ee"
    : "#64748b";
  const actionLabel = latestDecision
    ? meta.action_labels[latestDecision.action] ?? latestDecision.action
    : "";
  const conflictLabel = latestDecision
    ? meta.conflict_labels[latestDecision.conflict_type] ??
      latestDecision.conflict_type
    : "";

  return (
    <aside
      aria-label="Decision and claim inspector"
      className="flex w-80 shrink-0 flex-col overflow-y-auto border-l border-border bg-card/80 xl:w-96"
    >
      {/* Latest Decision Card */}
      <section aria-label="Latest decision" className="border-b border-border p-3.5">
        <div className="mb-2.5 flex items-center justify-between">
          <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
            <Scale className="h-3.5 w-3.5 text-[color:var(--status-current)]" />
            Latest Decision
          </div>
          {latestDecision && (
            <span className="text-[10px] text-muted-foreground">
              {latestDecision.created_at.slice(11, 19)}Z
            </span>
          )}
        </div>

        {!latestDecision ? (
          <div className="rounded-md border border-dashed border-border bg-background/40 p-3 text-[11px] text-muted-foreground">
            No decisions logged yet. Ingest a statement or click a preset event to inspect the engine decision.
          </div>
        ) : (
          <motion.div
            key={latestDecision.id}
            initial={{ opacity: 0.4, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3 }}
            data-testid="latest-decision-card"
            style={{ borderColor: `${actionColor}66` }}
            className="space-y-2.5 rounded-md border bg-background/80 p-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span
                data-testid="latest-decision-action"
                style={{
                  color: actionColor,
                  borderColor: `${actionColor}66`,
                  backgroundColor: `${actionColor}1c`,
                }}
                className="inline-flex items-center rounded border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider"
              >
                {actionLabel}
              </span>
              <span className="rounded border border-border bg-secondary px-2 py-0.5 text-[10px] text-secondary-foreground">
                {conflictLabel}
              </span>
            </div>

            <div className="grid grid-cols-3 gap-1.5 text-center">
              <div className="rounded border border-border bg-card p-1.5">
                <div className="text-[9px] uppercase text-muted-foreground">
                  score_new
                </div>
                <div className="mt-0.5 text-xs font-semibold text-foreground">
                  {formatScore(latestDecision.score_new)}
                </div>
              </div>
              <div className="rounded border border-border bg-card p-1.5">
                <div className="text-[9px] uppercase text-muted-foreground">
                  score_old
                </div>
                <div className="mt-0.5 text-xs font-semibold text-foreground">
                  {formatScore(latestDecision.score_old)}
                </div>
              </div>
              <div className="rounded border border-border bg-card p-1.5">
                <div className="text-[9px] uppercase text-muted-foreground">
                  margin
                </div>
                <div
                  style={{ color: actionColor }}
                  className="mt-0.5 text-xs font-semibold"
                >
                  {formatMargin(latestDecision.margin)}
                </div>
              </div>
            </div>

            {/* Configured thresholds reference from GET /meta */}
            <div className="flex flex-wrap items-center justify-between gap-1 text-[9px] text-muted-foreground">
              <span>
                replace &gt;= +{meta.thresholds.replace_margin.toFixed(2)}
              </span>
              <span>
                reject &lt;= {meta.thresholds.reject_margin.toFixed(2)}
              </span>
              <span>
                recency +{meta.thresholds.recency_bonus.toFixed(2)}
              </span>
            </div>

            <div className="rounded border border-border/80 bg-card/70 p-2.5 text-[11px] leading-relaxed text-foreground">
              {latestDecision.reason}
            </div>

            {latestDecision.diff && (
              <div className="rounded border border-border bg-secondary/50 p-2 text-[10px]">
                <div className="mb-1 font-semibold uppercase text-muted-foreground">
                  Refinement Diff
                </div>
                <div className="flex items-center gap-1.5 text-foreground">
                  <span className="text-muted-foreground">
                    {String(latestDecision.diff.old ?? "")}
                  </span>
                  <ArrowRight className="h-3 w-3 text-[color:var(--status-current)]" />
                  <span className="font-semibold">
                    {String(latestDecision.diff.new ?? "")}
                  </span>
                </div>
              </div>
            )}
          </motion.div>
        )}
      </section>

      {/* Selected Claim Details, Provenance, and History Chain */}
      <section aria-label="Claim details" className="flex-1 p-3.5">
        <div className="mb-2.5 flex items-center justify-between">
          <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
            <FileText className="h-3.5 w-3.5 text-[color:var(--status-current)]" />
            Claim Inspector
          </div>
          {selectedClaim && (
            <button
              type="button"
              aria-label="Clear selected claim"
              onClick={() => setSelectedClaimId(null)}
              className="rounded p-0.5 text-muted-foreground hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        {!selectedClaim ? (
          <div className="rounded-md border border-dashed border-border bg-background/40 p-3 text-[11px] text-muted-foreground">
            Click any claim node on the canvas to inspect its provenance, validity window, and supersession history.
          </div>
        ) : (
          <div className="space-y-3">
            {/* Core claim fields */}
            <div className="space-y-2 rounded-md border border-border bg-background/70 p-3 text-[11px]">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[10px] text-muted-foreground">
                  {selectedClaim.id}
                </span>
                <span
                  style={{
                    color: meta.status_colors[selectedClaim.status] ?? "#22d3ee",
                    borderColor: `${meta.status_colors[selectedClaim.status] ?? "#22d3ee"}66`,
                    backgroundColor: `${meta.status_colors[selectedClaim.status] ?? "#22d3ee"}1c`,
                  }}
                  className="rounded border px-1.5 py-0.5 text-[9px] font-semibold uppercase"
                >
                  {meta.status_labels[selectedClaim.status] ?? selectedClaim.status}
                </span>
              </div>

              <div className="space-y-1 border-t border-border/60 pt-2">
                <div className="flex justify-between gap-2">
                  <span className="text-muted-foreground">Subject</span>
                  <span className="font-semibold text-foreground">
                    {selectedClaim.subject}
                  </span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="text-muted-foreground">Predicate</span>
                  <span className="text-foreground">{selectedClaim.predicate}</span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="text-muted-foreground">Object</span>
                  <span className="font-bold text-foreground">
                    {selectedClaim.object}
                  </span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="text-muted-foreground">Confidence</span>
                  <span className="text-foreground">
                    {selectedClaim.effective_confidence.toFixed(2)} (base{" "}
                    {selectedClaim.confidence.toFixed(2)})
                  </span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="text-muted-foreground">Valid From</span>
                  <span className="text-foreground">
                    {selectedClaim.valid_from.slice(0, 19)}
                  </span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="text-muted-foreground">Valid To</span>
                  <span className="text-foreground">
                    {selectedClaim.valid_to
                      ? selectedClaim.valid_to.slice(0, 19)
                      : "open"}
                  </span>
                </div>
                {Object.keys(selectedClaim.scope).length > 0 && (
                  <div className="flex justify-between gap-2">
                    <span className="text-muted-foreground">Scope</span>
                    <span className="text-foreground">
                      {Object.entries(selectedClaim.scope)
                        .map(([k, v]) => `${k}=${String(v)}`)
                        .join(", ")}
                    </span>
                  </div>
                )}
              </div>
            </div>

            {/* Provenance */}
            <div className="space-y-1.5 rounded-md border border-border bg-background/70 p-3 text-[11px]">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                Provenance
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-muted-foreground">Source</span>
                <span className="font-semibold text-foreground">
                  {selectedClaim.source_name} ({selectedClaim.source_type})
                </span>
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-muted-foreground">Source Trust</span>
                <span className="text-foreground">
                  {selectedClaim.source_trust.toFixed(2)}
                </span>
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-muted-foreground">Observed At</span>
                <span className="text-foreground">
                  {selectedClaim.observed_at.slice(0, 19)}
                </span>
              </div>
              <div className="mt-1 rounded border border-border/70 bg-card p-2 text-[10px] italic text-secondary-foreground">
                &ldquo;{selectedClaim.raw_text}&rdquo;
              </div>
            </div>

            {/* Supersession History Chain */}
            <div className="space-y-2 rounded-md border border-border bg-background/70 p-3 text-[11px]">
              <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                <GitCommitHorizontal className="h-3.5 w-3.5 text-[color:var(--status-current)]" />
                History Chain
              </div>

              {historyQuery.isLoading && <Skeleton className="h-16 w-full" />}

              {historyQuery.isError && (
                <p className="text-[10px] text-[color:var(--status-rejected)]">
                  Could not load supersession chain.
                </p>
              )}

              {historyQuery.data && (
                <ol className="space-y-1.5">
                  {historyQuery.data.chain.map((item) => {
                    const color = meta.status_colors[item.status] ?? "#64748b";
                    const label = meta.status_labels[item.status] ?? item.status;
                    const isCurrentSelected = item.id === selectedClaim.id;
                    return (
                      <li key={item.id}>
                        <button
                          type="button"
                          onClick={() => focusClaimOnGraph(item.id)}
                          className="flex w-full items-center justify-between gap-2 rounded border border-border bg-card/80 px-2 py-1.5 text-left text-[10px] transition-colors hover:border-[color:var(--status-current)]/50 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                          style={
                            isCurrentSelected
                              ? { borderColor: color }
                              : undefined
                          }
                        >
                          <div className="min-w-0 flex-1">
                            <span className="mr-1.5 text-muted-foreground">
                              v{item.version}
                            </span>
                            <span className="font-semibold text-foreground">
                              {item.object}
                            </span>
                            <div className="text-[9px] text-muted-foreground">
                              {item.valid_from.slice(0, 10)}
                              {item.valid_to
                                ? ` to ${item.valid_to.slice(0, 10)}`
                                : " to present"}
                            </div>
                          </div>
                          <span
                            style={{ color }}
                            className="shrink-0 text-[9px] font-semibold uppercase"
                          >
                            {label}
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ol>
              )}
            </div>
          </div>
        )}
      </section>
    </aside>
  );
}
