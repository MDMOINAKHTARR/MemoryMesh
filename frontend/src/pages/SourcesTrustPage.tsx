import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck, Sigma, ThumbsDown, ThumbsUp } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  IS_HOSTED_DEMO,
  fetchGraph,
  fetchSources,
  submitFeedback,
  type MetaResponse,
  type SourceSummary,
} from "@/lib/api";
import { formatAbsDate } from "@/lib/format";
import { cn, revealDetailOnMobile } from "@/lib/utils";
import { trustChangeCopy } from "@/lib/decisionCopy";
import { useUIStore } from "@/store/uiStore";

interface SourcesTrustPageProps {
  meta: MetaResponse;
}

/** Log-gamma via Lanczos approximation for Beta PDF evaluation. */
function logGamma(z: number): number {
  const g = 7;
  const p = [
    0.99999999999980993, 676.5203681218851, -1259.1392167224028,
    771.32342877765313, -176.61502916214059, 12.507343278686905,
    -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7,
  ];
  if (z < 0.5) {
    return Math.log(Math.PI) - Math.log(Math.sin(Math.PI * z)) - logGamma(1 - z);
  }
  const zm1 = z - 1;
  let x = p[0];
  for (let i = 1; i < g + 2; i++) {
    x += p[i] / (zm1 + i);
  }
  const t = zm1 + g + 0.5;
  return (
    0.5 * Math.log(2 * Math.PI) +
    (zm1 + 0.5) * Math.log(t) -
    t +
    Math.log(x)
  );
}

function betaPdf(x: number, alpha: number, beta: number): number {
  if (x <= 0.001 || x >= 0.999) return 0;
  const logB = logGamma(alpha) + logGamma(beta) - logGamma(alpha + beta);
  return Math.exp(
    (alpha - 1) * Math.log(x) + (beta - 1) * Math.log(1 - x) - logB
  );
}

/** Approximate 5th and 95th percentile of Beta(alpha, beta) via numerical CDF. */
function betaCredible90(alpha: number, beta: number): [number, number] {
  const steps = 200;
  const dx = 1 / steps;
  const vals: number[] = [];
  let sum = 0;
  for (let i = 0; i <= steps; i++) {
    const x = Math.min(0.998, Math.max(0.002, i * dx));
    const y = betaPdf(x, alpha, beta);
    vals.push(y);
    sum += y;
  }
  let cum = 0;
  let q05 = 0;
  let q95 = 1;
  let got05 = false;
  for (let i = 0; i <= steps; i++) {
    cum += vals[i] / (sum || 1);
    if (!got05 && cum >= 0.05) {
      q05 = i * dx;
      got05 = true;
    }
    if (cum >= 0.95) {
      q95 = i * dx;
      break;
    }
  }
  return [q05, q95];
}

export function SourcesTrustPage({ meta }: SourcesTrustPageProps) {
  const queryClient = useQueryClient();
  const pushToast = useUIStore((s) => s.pushToast);

  const sourcesQuery = useQuery({
    queryKey: ["sources"],
    queryFn: fetchSources,
  });

  const graphQuery = useQuery({
    queryKey: ["graph"],
    queryFn: () => fetchGraph(),
  });

  const sources = useMemo(() => sourcesQuery.data ?? [], [sourcesQuery.data]);
  const [selectedSourceId, setSelectedSourceId] = useState<string | null>(null);

  const averageTrust = useMemo(() => {
    if (sources.length === 0) return 0;
    return sources.reduce((sum, s) => sum + s.trust, 0) / sources.length;
  }, [sources]);

  const activeSource: SourceSummary | null =
    sources.find((s) => s.id === selectedSourceId) ?? sources[0] ?? null;

  const feedbackMutation = useMutation({
    mutationFn: ({
      claimId,
      outcome,
    }: {
      claimId: string;
      outcome: "confirmed" | "refuted";
    }) => submitFeedback({ claim_id: claimId, outcome }),
    onSuccess: (res) => {
      pushToast({
        kind: "info",
        title: "Feedback recorded",
        description: trustChangeCopy(res.source_id, res.trust_before, res.trust_after),
      });
      void queryClient.invalidateQueries({ queryKey: ["sources"] });
      void queryClient.invalidateQueries({ queryKey: ["graph"] });
    },
    onError: (err) => {
      pushToast({
        kind: "error",
        title: "Feedback failed",
        description: err instanceof Error ? err.message : String(err),
      });
    },
  });

  const priorTrust = useMemo(() => {
    if (!activeSource) return 0.5;
    const match = meta.source_type_priors.find((p) => p.type === activeSource.type);
    return match?.prior ?? 0.5;
  }, [activeSource, meta.source_type_priors]);

  const betaCurve = useMemo(() => {
    if (!activeSource) return null;
    const { alpha, beta } = activeSource;
    const W = 640;
    const H = 220;
    const PAD = 32;
    const pts: { x: number; y: number }[] = [];
    let maxY = 0;
    for (let i = 1; i < 100; i++) {
      const px = i / 100;
      const py = betaPdf(px, alpha, beta);
      if (py > maxY) maxY = py;
      pts.push({ x: px, y: py });
    }
    const safeMax = maxY || 1;
    const toSvgX = (x: number) => PAD + x * (W - PAD * 2);
    const toSvgY = (y: number) => H - PAD - (y / safeMax) * (H - PAD * 2);

    const pathD = pts
      .map(
        (p, idx) =>
          `${idx === 0 ? "M" : "L"} ${toSvgX(p.x).toFixed(1)} ${toSvgY(p.y).toFixed(1)}`
      )
      .join(" ");

    const fillD =
      `${pathD} L ${toSvgX(1).toFixed(1)} ${toSvgY(0).toFixed(1)} ` +
      `L ${toSvgX(0).toFixed(1)} ${toSvgY(0).toFixed(1)} Z`;

    const meanY = toSvgY(
      betaPdf(Math.min(0.995, Math.max(0.005, activeSource.trust)), alpha, beta)
    );

    const [q05, q95] = betaCredible90(alpha, beta);
    const intervalPts = pts.filter((p) => p.x >= q05 && p.x <= q95);
    const areaD =
      intervalPts.length > 1
        ? `M ${toSvgX(intervalPts[0].x).toFixed(1)} ${toSvgY(0).toFixed(1)} ` +
          intervalPts
            .map((p) => `L ${toSvgX(p.x).toFixed(1)} ${toSvgY(p.y).toFixed(1)}`)
            .join(" ") +
          ` L ${toSvgX(intervalPts[intervalPts.length - 1].x).toFixed(1)} ${toSvgY(0).toFixed(1)} Z`
        : "";

    return {
      W,
      H,
      PAD,
      pathD,
      fillD,
      areaD,
      q05,
      q95,
      meanX: toSvgX(activeSource.trust),
      meanY,
      priorX: toSvgX(priorTrust),
      toSvgX,
      baseY: toSvgY(0),
    };
  }, [activeSource, priorTrust]);

  const sourceClaims = useMemo(() => {
    if (!activeSource) return [];
    return (graphQuery.data?.nodes ?? []).filter(
      (n) => n.source_id === activeSource.id
    );
  }, [activeSource, graphQuery.data]);

  return (
    <div className="workbench-split workbench-sources grid min-h-0 flex-1 grid-cols-12 overflow-hidden max-lg:overflow-y-auto">
      {/* Left 4-col Source Directory */}
      <aside className="workbench-panel workbench-directory col-span-12 flex min-h-0 flex-col lg:col-span-4">
        <div className="analysis-heading analysis-heading-sources border-b border-rule px-4 py-3.5">
          <div className="flex items-center justify-between gap-3">
            <div className="flex min-w-0 items-center gap-2.5">
              <span className="flex h-9 w-9 items-center justify-center rounded-[6px] border border-status-scoped/30 bg-status-scoped-soft text-status-scoped-ink">
                <ShieldCheck className="h-4 w-4" />
              </span>
              <div className="min-w-0">
                <p className="section-purpose">Source directory</p>
                <h1 className="page-title">Sources &amp; Trust</h1>
                <p className="page-subtitle mt-0.5 text-m-2">
                  {sources.length > 0
                    ? `${sources.length} sources · average trust ${averageTrust.toFixed(2)}`
                    : "Trust scores reflect the evidence recorded for each source."}
                </p>
              </div>
            </div>
            <span
              aria-hidden="true"
              className="hidden select-none font-serif text-m3 leading-none text-ink-3/25 sm:block"
            >
              05
            </span>
          </div>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto">
          {sourcesQuery.isLoading ? (
            <div className="space-y-2 p-4">
              <Skeleton className="h-12 w-full" />
              <Skeleton className="h-12 w-full" />
            </div>
          ) : sources.length === 0 ? (
            <div className="grain-soft p-6">
              <div className="card-paper p-5 text-center">
                <Sigma className="mx-auto h-6 w-6 text-ink-3" />
                <p className="mt-2 font-serif text-m0 font-semibold text-ink">
                  No sources yet
                </p>
                <p className="mt-1 text-m-1 leading-snug text-ink-2">
                  Seed the demo ledger to inspect Beta trust distributions.
                </p>
              </div>
            </div>
          ) : (
            sources.map((src) => {
              const selected = activeSource?.id === src.id;
              const trustPct = Math.round(src.trust * 100);
              return (
                <button
                  key={src.id}
                  type="button"
                   onClick={() => {
                     setSelectedSourceId(src.id);
                     revealDetailOnMobile("source-detail");
                   }}
                  className={cn(
                    "block w-full cursor-pointer border-l-2 px-4 py-3 text-left transition-colors duration-150",
                    selected
                      ? "border-l-status-scoped bg-status-scoped-soft/60"
                      : "border-l-transparent hover:bg-ground/60"
                  )}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="truncate font-sans text-m-1 font-semibold text-ink">
                        {src.name}
                      </div>
                      <div className="font-mono text-m-2 text-ink-3">
                        {src.type} · {src.claim_count}{" "}
                        {src.claim_count === 1 ? "claim" : "claims"}
                      </div>
                    </div>
                    <div className="shrink-0 text-right font-mono tabular-nums">
                      <div className="text-m1 font-semibold text-status-scoped-ink">
                        {src.trust.toFixed(3)}
                      </div>
                      <div className="text-m-2 text-ink-3">
                        α{src.alpha.toFixed(1)} β{src.beta.toFixed(1)}
                      </div>
                    </div>
                  </div>
                  <div className="mt-2 h-1 w-full overflow-hidden rounded-full bg-rule/40">
                    <div
                      className="h-full rounded-full bg-status-scoped"
                      style={{ width: `${trustPct}%` }}
                    />
                  </div>
                </button>
              );
            })
          )}
        </div>
      </aside>

      {/* Right 8-col Beta Curve + Feedback */}
      <section id="source-detail" tabIndex={-1} aria-label="Source details" className="workbench-panel workbench-detail col-span-12 min-h-0 overflow-y-auto p-4 sm:p-6 lg:col-span-8">
        {!activeSource || !betaCurve ? (
          <div className="border border-rule bg-surface p-6 text-m-1 text-ink-2">
             Select a source to see how much it’s trusted and what evidence changed that score.
          </div>
        ) : (
          <div className="space-y-6">
            <div className="card-paper overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-4 border-b border-rule/70 p-5">
                <div className="flex items-center gap-4">
                  <div className="flex h-14 w-14 flex-col items-center justify-center rounded-[8px] border border-status-scoped/30 bg-status-scoped-soft">
                    <span className="font-mono text-m2 font-bold leading-none tabular-nums text-status-scoped-ink">
                      {activeSource.trust.toFixed(2)}
                    </span>
                    <span className="mt-1 font-mono text-[0.6875rem] uppercase tracking-[0.04em] text-ink-3">
                      trust
                    </span>
                  </div>
                  <div>
                    <h2 className="page-title">{activeSource.name}</h2>
                    <p className="mt-0.5 font-mono text-m-2 text-ink-2">
                      Beta(α={activeSource.alpha.toFixed(1)}, β=
                      {activeSource.beta.toFixed(1)}) · prior {priorTrust.toFixed(2)}
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="chip">
                    90% interval [{betaCurve.q05.toFixed(2)}, {betaCurve.q95.toFixed(2)}]
                  </span>
                  <span className="chip">{activeSource.type}</span>
                </div>
              </div>

              <div className="p-5">
                <div className="mb-2 flex items-center justify-between">
                  <span className="eyebrow text-ink-2" title="Posterior distribution: estimated source trust after accounting for feedback">Trust estimate after feedback</span>
                  <span className="font-mono text-[10px] text-ink-3">
                    curve = probability density
                  </span>
                </div>
                <svg
                  viewBox={`0 0 ${betaCurve.W} ${betaCurve.H}`}
                  className="w-full max-w-3xl rounded-[6px] border border-rule bg-ground"
                  role="img"
                  aria-label={`Beta distribution for ${activeSource.name}`}
                >
                <defs>
                  <linearGradient id="beta-fill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="var(--status-current)" stopOpacity={0.18} />
                    <stop offset="100%" stopColor="var(--status-current)" stopOpacity={0.015} />
                  </linearGradient>
                </defs>

                {/* Quiet vertical grid */}
                {[0.25, 0.5, 0.75].map((t) => (
                  <line
                    key={t}
                    x1={betaCurve.toSvgX(t)}
                    y1={betaCurve.PAD}
                    x2={betaCurve.toSvgX(t)}
                    y2={betaCurve.baseY}
                    stroke="var(--rule)"
                    strokeDasharray="2 4"
                    strokeWidth={1}
                  />
                ))}

                {/* Full density wash */}
                <path d={betaCurve.fillD} fill="url(#beta-fill)" />

                {/* 90% credible interval shaded */}
                {betaCurve.areaD && (
                  <path
                    d={betaCurve.areaD}
                    fill="var(--status-current)"
                    fillOpacity={0.14}
                  />
                )}
                {/* Prior vertical dashed marker */}
                <line
                  x1={betaCurve.priorX}
                  y1={betaCurve.PAD}
                  x2={betaCurve.priorX}
                  y2={betaCurve.baseY}
                  stroke="var(--ink-2)"
                  strokeDasharray="3 3"
                  strokeWidth={1.2}
                />
                {/* Current posterior mean */}
                <line
                  x1={betaCurve.meanX}
                  y1={betaCurve.PAD}
                  x2={betaCurve.meanX}
                  y2={betaCurve.baseY}
                  stroke="var(--status-current)"
                  strokeWidth={1.8}
                />
                {/* Beta PDF curve */}
                <path
                  d={betaCurve.pathD}
                  fill="none"
                  stroke="var(--ink)"
                  strokeWidth={2}
                />

                {/* Posterior mean dot */}
                <circle
                  cx={betaCurve.meanX}
                  cy={betaCurve.meanY}
                  r={3.6}
                  fill="var(--status-current)"
                  stroke="var(--surface-raised)"
                  strokeWidth={1.6}
                />

                {/* X-axis */}
                <line
                  x1={betaCurve.PAD}
                  y1={betaCurve.baseY}
                  x2={betaCurve.W - betaCurve.PAD}
                  y2={betaCurve.baseY}
                  stroke="var(--rule)"
                  strokeWidth={1}
                />
                {[0, 0.25, 0.5, 0.75, 1].map((t) => (
                  <text
                    key={t}
                    x={betaCurve.toSvgX(t)}
                    y={betaCurve.baseY + 18}
                    textAnchor="middle"
                    className="fill-ink-2 font-mono text-[11px]"
                  >
                    {t.toFixed(2)}
                  </text>
                ))}
                <text
                  x={betaCurve.PAD}
                  y={betaCurve.H - 4}
                  className="fill-ink-3 font-mono text-[9px] uppercase tracking-[0.1em]"
                >
                  untrusted
                </text>
                <text
                  x={betaCurve.W - betaCurve.PAD}
                  y={betaCurve.H - 4}
                  textAnchor="end"
                  className="fill-ink-3 font-mono text-[9px] uppercase tracking-[0.1em]"
                >
                  certain
                </text>
                </svg>
                <div className="mt-2 flex flex-wrap items-center gap-4 font-mono text-m-2 text-ink-3">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2 w-2 rounded-full bg-status-current" />
                    Posterior mean
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-0.5 w-4 border-t border-dashed border-ink-2" />
                    Type prior
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2 w-3 rounded-[1px] bg-status-current/20" />
                    90% credible interval
                  </span>
                </div>
              </div>
            </div>

            {/* Claims from this source + Confirm/Refute */}
            <div className="card-paper p-5">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <span className="eyebrow text-ink-2">
                  Claims from {activeSource.name}
                </span>
                <span className="font-mono text-m-2 text-ink-3">
                  Feedback updates α / β
                </span>
              </div>
              {sourceClaims.length === 0 ? (
                <p className="font-serif text-m-1 italic text-ink-2">
                  No claims recorded from this source yet.
                </p>
              ) : (
                <div className="overflow-hidden rounded-[5px] border border-rule">
                  {sourceClaims.map((c) => (
                    <div
                      key={c.id}
                      className="flex flex-wrap items-center justify-between gap-3 border-b border-rule/60 px-3 py-2.5 last:border-b-0 hover:bg-ground/50"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="font-mono text-m-2 text-ink-3">
                          {c.subject} · {c.predicate} · since {formatAbsDate(c.valid_from)}
                        </div>
                        <div className="font-serif text-m-1 font-semibold text-ink">
                          {c.object}
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={IS_HOSTED_DEMO || feedbackMutation.isPending}
                          onClick={() =>
                            feedbackMutation.mutate({
                              claimId: c.id,
                              outcome: "confirmed",
                            })
                          }
                        >
                          <ThumbsUp className="h-3 w-3 text-status-current" />
                          Confirm (+α)
                        </Button>
                        <Button
                          size="sm"
                          variant="destructive"
                          disabled={IS_HOSTED_DEMO || feedbackMutation.isPending}
                          onClick={() =>
                            feedbackMutation.mutate({
                              claimId: c.id,
                              outcome: "refuted",
                            })
                          }
                        >
                          <ThumbsDown className="h-3 w-3" />
                          Refute (+β)
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
