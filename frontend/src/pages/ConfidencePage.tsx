import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, TrendingDown } from "lucide-react";

import { Skeleton } from "@/components/ui/skeleton";
import { fetchConfidenceCurve, fetchGraph, type MetaResponse } from "@/lib/api";
import { formatAbsDate, getStatusLabel } from "@/lib/format";
import { cn, revealDetailOnMobile } from "@/lib/utils";
import { useUIStore } from "@/store/uiStore";

interface ConfidencePageProps {
  meta: MetaResponse;
}

export function ConfidencePage({ meta }: ConfidencePageProps) {
  const selectedClaimId = useUIStore((s) => s.selectedClaimId);
  const setSelectedClaimId = useUIStore((s) => s.setSelectedClaimId);

  const graphQuery = useQuery({
    queryKey: ["graph"],
    queryFn: () => fetchGraph(),
  });

  const claims = graphQuery.data?.nodes ?? [];
  const activeClaim =
    claims.find((c) => c.id === selectedClaimId) ?? claims[0] ?? null;

  const curveQuery = useQuery({
    queryKey: ["confidence-curve", activeClaim?.id],
    queryFn: () => fetchConfidenceCurve(activeClaim!.id),
    enabled: Boolean(activeClaim?.id),
  });

  const chart = useMemo(() => {
    const data = curveQuery.data;
    if (!data || data.points.length === 0) return null;

    const W = 720;
    const H = 260;
    const PAD_L = 44;
    const PAD_R = 24;
    const PAD_T = 24;
    const PAD_B = 36;

    const maxDay = Math.max(
      1,
      ...data.points.map((p) => p.day_offset)
    );
    const minDay = Math.min(0, ...data.points.map((p) => p.day_offset));
    const spanDay = Math.max(1, maxDay - minDay);

    const toX = (day: number) =>
      PAD_L + ((day - minDay) / spanDay) * (W - PAD_L - PAD_R);
    const toY = (conf: number) =>
      H - PAD_B - Math.max(0, Math.min(1, conf)) * (H - PAD_T - PAD_B);

    const pathD = data.points
      .map(
        (p, idx) =>
          `${idx === 0 ? "M" : "L"} ${toX(p.day_offset).toFixed(1)} ${toY(p.confidence).toFixed(1)}`
      )
      .join(" ");

    const areaD =
      `${pathD} L ${toX(maxDay).toFixed(1)} ${toY(0).toFixed(1)} ` +
      `L ${toX(minDay).toFixed(1)} ${toY(0).toFixed(1)} Z`;

    const halfLife = data.half_life_days;
    const halfLifeTicks: { day: number; label: string; x: number }[] = [];
    if (halfLife && halfLife > 0) {
      for (let k = 1; k <= 4; k++) {
        const d = k * halfLife;
        if (d <= maxDay) {
          halfLifeTicks.push({
            day: d,
            label: k === 1 ? "t½" : `${k}t½`,
            x: toX(d),
          });
        }
      }
    }

    const reconfirmations = data.points.filter(
      (p) =>
        p.event_kind !== "decay" &&
        p.event_kind !== "sample" &&
        p.event_kind !== "initial"
    );

    return {
      W,
      H,
      PAD_L,
      PAD_R,
      PAD_T,
      PAD_B,
      pathD,
      areaD,
      toX,
      toY,
      halfLifeTicks,
      reconfirmations,
      maxDay,
    };
  }, [curveQuery.data]);

  return (
    <div className="workbench-split workbench-confidence grid min-h-0 flex-1 grid-cols-12 overflow-hidden max-lg:overflow-y-auto">
      {/* Left 4-col Claim Selector */}
      <aside className="workbench-panel workbench-directory col-span-12 flex min-h-0 flex-col lg:col-span-4">
        <div className="analysis-heading analysis-heading-confidence border-b border-rule px-4 py-3.5">
          <div className="flex items-center justify-between gap-3">
            <div className="flex min-w-0 items-center gap-2.5">
              <span className="flex h-9 w-9 items-center justify-center rounded-[6px] border border-status-rejected/25 bg-status-rejected-soft text-status-rejected">
                <TrendingDown className="h-4 w-4" />
              </span>
              <div className="min-w-0">
                <p className="section-purpose">Evidence over time</p>
                <h1 className="page-title">Claim confidence</h1>
                <p className="page-subtitle mt-0.5 text-m-2">
                  See how age and new evidence affect each claim’s score.
                </p>
              </div>
            </div>
          </div>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto">
          {graphQuery.isLoading ? (
            <div className="space-y-2 p-4">
              <Skeleton className="h-12 w-full" />
              <Skeleton className="h-12 w-full" />
            </div>
          ) : claims.length === 0 ? (
            <div className="grain-soft p-6">
              <div className="card-paper p-5 text-center">
                <Activity className="mx-auto h-6 w-6 text-ink-3" />
                <p className="mt-2 font-serif text-m0 font-semibold text-ink">
                  No claims yet
                </p>
                <p className="mt-1 text-m-1 leading-snug text-ink-2">
                  Seed the demo ledger to inspect confidence decay curves.
                </p>
              </div>
            </div>
          ) : (
            claims.map((c) => {
              const selected = activeClaim?.id === c.id;
              const confidenceTone =
                c.effective_confidence < 0.08
                  ? "text-ink-3"
                  : c.effective_confidence < 0.3
                    ? "text-ink-2"
                    : "text-status-current";
              return (
                <button
                  key={c.id}
                  type="button"
                   onClick={() => {
                     setSelectedClaimId(c.id);
                     revealDetailOnMobile("confidence-detail");
                   }}
                  className={cn(
                    "flex w-full cursor-pointer items-center justify-between gap-2 border-l-2 px-4 py-2.5 text-left transition-colors duration-150",
                    selected
                      ? "border-l-status-current bg-status-current-soft/40"
                      : "border-l-transparent hover:bg-ground/60"
                  )}
                >
                  <div className="min-w-0 pr-2">
                    <div className="font-mono text-m-2 text-ink-3">
                      {c.subject} · {c.predicate}
                    </div>
                    <div
                      className={cn(
                        "truncate font-serif text-m-1 font-semibold text-ink",
                        c.status === "HISTORICAL" &&
                          "text-status-historical-ink line-through"
                      )}
                    >
                      {c.object}
                    </div>
                  </div>
                  <div className="shrink-0 text-right font-mono tabular-nums">
                    <div className={cn("text-m1 font-semibold", confidenceTone)}>
                      {c.effective_confidence.toFixed(2)}
                    </div>
                    <div className="text-m-2 text-ink-3">
                      {getStatusLabel(meta, c.status)}
                    </div>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </aside>

      {/* Right 8-col Decay Curve */}
      <section id="confidence-detail" tabIndex={-1} aria-label="Claim confidence details" className="workbench-panel workbench-detail col-span-12 min-h-0 overflow-y-auto p-4 sm:p-6 lg:col-span-8">
        {!activeClaim ? (
          <div className="grain-soft flex h-full items-center justify-center">
            <div className="card-paper max-w-sm p-6 text-center">
              <TrendingDown className="mx-auto h-6 w-6 text-ink-3" />
              <p className="mt-2 font-serif text-m0 font-semibold text-ink">
                Select a claim
              </p>
              <p className="mt-1 text-m-1 text-ink-2">
                Select a claim to see how its confidence changed over time.
              </p>
            </div>
          </div>
        ) : curveQuery.isLoading || !curveQuery.data || !chart ? (
          <div className="card-paper space-y-3 p-5">
            <Skeleton className="h-8 w-64" />
            <Skeleton className="h-64 w-full" />
          </div>
        ) : (
          <div className="space-y-6">
            <div className="card-paper overflow-hidden">
              <div className="flex flex-wrap items-start justify-between gap-4 border-b border-rule/70 p-5">
                <div>
                  <div className="font-mono text-m-2 uppercase tracking-[0.08em] text-ink-3">
                    {curveQuery.data.subject} · {curveQuery.data.predicate}
                  </div>
                  <h2 className="mt-0.5 font-serif text-m2 font-semibold text-ink">
                    {curveQuery.data.object}
                  </h2>
                </div>
                <div className="flex items-center gap-2">
                  <div className="rounded-[6px] border border-status-current/25 bg-status-current-soft px-3 py-1.5 text-center">
                    <div className="font-mono text-m1 font-bold leading-none tabular-nums text-status-current">
                      {curveQuery.data.effective_confidence.toFixed(2)}
                    </div>
                    <div className="mt-1 font-mono text-[0.6875rem] uppercase tracking-[0.04em] text-ink-3">
                      effective
                    </div>
                  </div>
                  <div className="rounded-[6px] border border-rule bg-surface-alt px-3 py-1.5 text-center">
                    <div className="font-mono text-m1 font-bold leading-none tabular-nums text-ink-2">
                      {curveQuery.data.base_confidence.toFixed(2)}
                    </div>
                    <div className="mt-1 font-mono text-[0.6875rem] uppercase tracking-[0.04em] text-ink-3">
                      base
                    </div>
                  </div>
                  <div className="rounded-[6px] border border-status-scoped/30 bg-status-scoped-soft px-3 py-1.5 text-center">
                    <div className="font-mono text-m1 font-bold leading-none tabular-nums text-status-scoped-ink">
                      {curveQuery.data.half_life_days
                        ? `${curveQuery.data.half_life_days}d`
                        : "∞"}
                    </div>
                    <div className="mt-1 font-mono text-[0.6875rem] uppercase tracking-[0.04em] text-ink-3">
                      half-life
                    </div>
                  </div>
                </div>
              </div>

              <div className="p-5">
                <div className="mb-2 flex items-center justify-between">
                  <span className="eyebrow text-ink-2">Confidence over time</span>
                  <span className="font-mono text-[10px] text-ink-3">
                    {curveQuery.data.half_life_days
                      ? "reconfirmation restores confidence"
                      : "persistent predicate · no decay"}
                  </span>
                </div>
                <svg
                  viewBox={`0 0 ${chart.W} ${chart.H}`}
                  className="w-full max-w-4xl rounded-[6px] border border-rule bg-ground"
                  role="img"
                  aria-label="Confidence decay curve with half-life ticks"
                >
                <defs>
                  <linearGradient id="confidence-fill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="var(--status-current)" stopOpacity={0.16} />
                    <stop offset="100%" stopColor="var(--status-current)" stopOpacity={0.01} />
                  </linearGradient>
                </defs>

                {/* Y-axis gridlines */}
                {[0, 0.25, 0.5, 0.75, 1.0].map((v) => (
                  <g key={v}>
                    <line
                      x1={chart.PAD_L}
                      y1={chart.toY(v)}
                      x2={chart.W - chart.PAD_R}
                      y2={chart.toY(v)}
                      stroke="var(--rule)"
                      strokeWidth={v === 0 ? 1.2 : 0.7}
                      strokeDasharray={v === 0 ? undefined : "2 3"}
                    />
                    <text
                      x={chart.PAD_L - 8}
                      y={chart.toY(v) + 4}
                      textAnchor="end"
                      className="fill-ink-2 font-mono text-[10px]"
                    >
                      {v.toFixed(2)}
                    </text>
                  </g>
                ))}

                {/* Half-life ticks */}
                {chart.halfLifeTicks.map((t) => (
                  <g key={t.label}>
                    <line
                      x1={t.x}
                      y1={chart.PAD_T}
                      x2={t.x}
                      y2={chart.H - chart.PAD_B}
                      stroke="var(--status-scoped)"
                      strokeDasharray="3 3"
                      strokeWidth={1.1}
                    />
                    <text
                      x={t.x}
                      y={chart.PAD_T - 6}
                      textAnchor="middle"
                      className="fill-status-scoped-ink font-mono text-[10px]"
                    >
                      {t.label} ({Math.round(t.day)}d)
                    </text>
                  </g>
                ))}

                {/* Soft fill under the decay path */}
                <path d={chart.areaD} fill="url(#confidence-fill)" />

                {/* Decay path */}
                <path
                  d={chart.pathD}
                  fill="none"
                  stroke="var(--status-current)"
                  strokeWidth={2}
                />

                {/* Reconfirmation marks */}
                {chart.reconfirmations.map((pt, idx) => (
                  <g key={idx}>
                    <line
                      x1={chart.toX(pt.day_offset)}
                      y1={chart.toY(pt.confidence)}
                      x2={chart.toX(pt.day_offset)}
                      y2={chart.H - chart.PAD_B}
                      stroke="var(--status-rejected)"
                      strokeWidth={1}
                      strokeDasharray="2 2"
                    />
                    <circle
                      cx={chart.toX(pt.day_offset)}
                      cy={chart.toY(pt.confidence)}
                      r={4}
                      fill="var(--surface)"
                      stroke="var(--status-rejected)"
                      strokeWidth={1.8}
                    />
                  </g>
                ))}

                {/* X-axis day ticks */}
                {[0, 0.25, 0.5, 0.75, 1].map((frac) => {
                  const d = Math.round(frac * chart.maxDay);
                  return (
                    <text
                      key={frac}
                      x={chart.toX(d)}
                      y={chart.H - chart.PAD_B + 18}
                      textAnchor="middle"
                      className="fill-ink-2 font-mono text-[10px]"
                    >
                      +{d}d
                    </text>
                  );
                })}
              </svg>

                <div className="mt-2 flex flex-wrap items-center gap-4 font-mono text-m-2 text-ink-3">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2 w-4 rounded-full bg-status-current" />
                    Confidence path
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-0.5 w-4 border-t border-dashed border-status-scoped" />
                    Half-life ticks
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2 w-2 rounded-full border border-status-rejected bg-surface-raised" />
                    Reconfirmation
                  </span>
                </div>

                <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 border-t border-rule/60 pt-3 font-mono text-m-2 text-ink-2">
                  <span>
                    Observed: <strong>{formatAbsDate(curveQuery.data.observed_at)}</strong>
                  </span>
                  <span>
                    Last confirmed:{" "}
                    <strong>{formatAbsDate(curveQuery.data.last_confirmed_at)}</strong>
                  </span>
                  <span>
                    Reconfirmations:{" "}
                    <strong className="text-status-rejected">
                      {chart.reconfirmations.length}
                    </strong>
                  </span>
                </div>
              </div>
            </div>

            {/* Plain-language explanation */}
            <div className="card-paper card-tint-scoped flex items-start gap-3 p-4">
              <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-status-scoped-soft text-status-scoped-ink">
                <Activity className="h-3.5 w-3.5" />
              </span>
              <p className="font-serif text-m-1 leading-relaxed text-ink-2">
                <strong className="text-ink">How to read this:</strong>{" "}
                {curveQuery.data.half_life_days
                  ? `This predicate class decays over a ${curveQuery.data.half_life_days}-day half-life. Each reconfirmation pushes confidence back up; without it, the belief fades and eventually yields to fresher evidence.`
                  : "This predicate is treated as persistent — it does not decay with time. It only changes when a conflicting ruling supersedes or modifies it."}
              </p>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
