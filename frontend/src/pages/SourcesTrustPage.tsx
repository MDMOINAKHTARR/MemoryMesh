import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchSources, type MetaResponse, type SourceSummary } from "@/lib/api";
import { useUIStore } from "@/store/uiStore";

interface SourcesTrustPageProps {
  meta: MetaResponse;
}

interface TrustChartPoint {
  step: string;
  trust: number;
  label: string;
}

function buildTrustSeries(
  source: SourceSummary,
  priorByType: Map<string, number>
): TrustChartPoint[] {
  const initialPrior = priorByType.get(source.type) ?? source.trust;
  const points: TrustChartPoint[] = [
    {
      step: "Prior",
      trust: Number(initialPrior.toFixed(3)),
      label: `Initial ${source.type} prior`,
    },
  ];
  source.trust_history.forEach((ev, idx) => {
    points.push({
      step: `#${idx + 1} (${ev.outcome})`,
      trust: Number(ev.trust_after.toFixed(3)),
      label: ev.note ?? `${ev.outcome} (${ev.created_at.slice(0, 19)})`,
    });
  });
  return points;
}

export function SourcesTrustPage({ meta }: SourcesTrustPageProps) {
  const setActivePage = useUIStore((s) => s.setActivePage);
  const [selectedSourceId, setSelectedSourceId] = useState<string | null>(null);

  const sourcesQuery = useQuery({
    queryKey: ["sources"],
    queryFn: fetchSources,
  });

  const priorByType = useMemo(
    () => new Map(meta.source_type_priors.map((p) => [p.type, p.prior])),
    [meta.source_type_priors]
  );

  const sources = sourcesQuery.data ?? [];
  const activeSource =
    sources.find((s) => s.id === selectedSourceId) ?? sources[0] ?? null;

  const chartData = useMemo(() => {
    if (!activeSource) return [];
    return buildTrustSeries(activeSource, priorByType);
  }, [activeSource, priorByType]);

  return (
    <div className="flex h-full flex-col gap-4 overflow-y-auto p-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border bg-card/90 p-3.5">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
            <ShieldCheck className="h-4 w-4 text-[color:var(--status-current)]" />
            <span>Sources &amp; Learned Beta Trust</span>
            <span className="rounded bg-secondary px-1.5 py-0.5 text-[10px] text-muted-foreground">
              {sources.length} sources
            </span>
          </div>
          <p className="mt-1 text-[11px] text-muted-foreground">
            Trust = alpha / (alpha + beta). Quarantine cutoff: {meta.thresholds.quarantine_trust_cutoff.toFixed(2)}.
          </p>
        </div>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => setActivePage("live-graph")}
        >
          Back to Live Graph
        </Button>
      </div>

      {sourcesQuery.isLoading ? (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-32 w-full" />
        </div>
      ) : sources.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center rounded-md border border-border bg-card/70 p-10 text-center">
          <ShieldCheck className="h-7 w-7 text-muted-foreground" />
          <p className="mt-2 text-xs font-semibold text-foreground">
            No provenance sources recorded yet
          </p>
          <p className="mt-1 text-[11px] text-muted-foreground">
            Seed the demo world or ingest claims to inspect Beta trust distributions.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          {/* Per-source cards */}
          <div className="space-y-2.5 lg:col-span-5">
            {sources.map((src) => {
              const pct = Math.round(src.trust * 100);
              const isSelected = activeSource?.id === src.id;
              const isLow = src.trust < meta.thresholds.quarantine_trust_cutoff;
              const barColor = isLow
                ? "var(--status-rejected)"
                : src.trust < 0.5
                  ? "var(--status-quarantined)"
                  : "var(--status-current)";

              return (
                <button
                  key={src.id}
                  type="button"
                  onClick={() => setSelectedSourceId(src.id)}
                  className="w-full space-y-2 rounded-md border bg-card/90 p-3.5 text-left transition-colors hover:border-[color:var(--status-current)]/60 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                  style={{
                    borderColor: isSelected
                      ? "var(--status-current)"
                      : "var(--border)",
                  }}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-xs font-semibold text-foreground">
                      {src.name}
                    </span>
                    <span className="rounded border border-border bg-secondary px-1.5 py-0.5 text-[9px] uppercase text-secondary-foreground">
                      {src.type}
                    </span>
                  </div>

                  <div>
                    <div className="mb-1 flex items-center justify-between text-[10px]">
                      <span className="text-muted-foreground">Beta Trust</span>
                      <span className="font-bold text-foreground">
                        {src.trust.toFixed(2)} ({pct}%)
                      </span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
                      <div
                        style={{
                          width: `${pct}%`,
                          backgroundColor: barColor,
                        }}
                        className="h-full rounded-full transition-all duration-300"
                      />
                    </div>
                  </div>

                  <div className="flex items-center justify-between text-[10px] text-muted-foreground">
                    <span>
                      alpha <strong className="text-foreground">{src.alpha.toFixed(2)}</strong>
                    </span>
                    <span>
                      beta <strong className="text-foreground">{src.beta.toFixed(2)}</strong>
                    </span>
                    <span>
                      claims <strong className="text-foreground">{src.claim_count}</strong>
                    </span>
                    <span>
                      updates <strong className="text-foreground">{src.trust_history.length}</strong>
                    </span>
                  </div>
                </button>
              );
            })}
          </div>

          {/* Trust Evolution Recharts LineChart */}
          <div className="flex flex-col gap-3 rounded-md border border-border bg-card/90 p-4 lg:col-span-7">
            {activeSource && (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-xs font-semibold text-foreground">
                      Trust History: {activeSource.name}
                    </h2>
                    <p className="text-[11px] text-muted-foreground">
                      Type: {activeSource.type} | Beta({activeSource.alpha.toFixed(2)},{" "}
                      {activeSource.beta.toFixed(2)}) | Current trust{" "}
                      {activeSource.trust.toFixed(3)}
                    </p>
                  </div>
                </div>

                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart
                      data={chartData}
                      margin={{ top: 12, right: 16, left: 0, bottom: 8 }}
                    >
                      <CartesianGrid stroke="#1f2735" strokeDasharray="3 3" />
                      <XAxis
                        dataKey="step"
                        stroke="#7c8799"
                        tick={{ fontSize: 10 }}
                      />
                      <YAxis
                        domain={[0, 1]}
                        stroke="#7c8799"
                        tick={{ fontSize: 10 }}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#10141c",
                          borderColor: "#1f2735",
                          fontSize: 11,
                        }}
                      />
                      <ReferenceLine
                        y={meta.thresholds.quarantine_trust_cutoff}
                        stroke="#ef4444"
                        strokeDasharray="4 4"
                        label={{
                          value: `Quarantine (${meta.thresholds.quarantine_trust_cutoff.toFixed(2)})`,
                          fill: "#ef4444",
                          fontSize: 10,
                          position: "insideTopRight",
                        }}
                      />
                      <Line
                        type="monotone"
                        dataKey="trust"
                        stroke="#22d3ee"
                        strokeWidth={2.5}
                        dot={{ r: 4, fill: "#22d3ee" }}
                        activeDot={{ r: 6 }}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>

                {/* Trust update audit log */}
                <div className="space-y-1.5 border-t border-border pt-3">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                    Recorded Trust Updates
                  </div>
                  {activeSource.trust_history.length === 0 ? (
                    <p className="text-[11px] text-muted-foreground">
                      No feedback or review trust updates yet for this source. Resolve a review item or submit /feedback to watch trust evolve.
                    </p>
                  ) : (
                    <ul className="space-y-1 text-[11px]">
                      {activeSource.trust_history.map((ev) => (
                        <li
                          key={ev.id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded border border-border/70 bg-background/70 px-2.5 py-1.5"
                        >
                          <span className="font-semibold uppercase text-foreground">
                            {ev.outcome}
                          </span>
                          <span className="text-muted-foreground">
                            {ev.trust_before.toFixed(2)} -&gt;{" "}
                            <strong className="text-foreground">
                              {ev.trust_after.toFixed(2)}
                            </strong>
                          </span>
                          <span className="text-[10px] text-muted-foreground">
                            {ev.created_at.slice(0, 19)}Z
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
