import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, BarChart3, Trophy } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  IS_HOSTED_DEMO,
  fetchBenchmarkResults,
  fetchBenchmarkStatus,
  triggerBenchmarkRun,
  type MetaResponse,
  type MetricStat,
} from "@/lib/api";
import { formatAbsDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useUIStore } from "@/store/uiStore";

interface BenchmarkPageProps {
  meta: MetaResponse;
}

function DotPlotRow({
  label,
  stat,
  colorVar,
}: {
  label: string;
  stat: MetricStat | null | undefined;
  colorVar: string;
}) {
  if (!stat) {
    return (
      <div
        className="grid grid-cols-12 items-center gap-2 py-1"
        title="No result for this metric in this run"
      >
        <span className="col-span-4 truncate font-mono text-m-2 text-ink-3">
          {label}
        </span>
        <span className="col-span-6 flex items-center gap-2">
          <span className="h-px flex-1 border-t border-dashed border-rule-strong/50" />
          <span className="shrink-0 font-mono text-[0.6875rem] uppercase tracking-[0.04em] text-ink-3">
            n/a
          </span>
        </span>
        <span className="col-span-2 text-right font-mono text-m-2 tabular-nums text-ink-3">
          —
        </span>
      </div>
    );
  }

  const low = Math.max(0, stat.mean - stat.std) * 100;
  const high = Math.min(1, stat.mean + stat.std) * 100;
  const meanPct = Math.max(0, Math.min(100, stat.mean * 100));

  return (
    <div className="grid grid-cols-12 items-center gap-2 py-1">
      <span className="col-span-4 truncate font-mono text-m-2 text-ink">
        {label}
      </span>
      <div className="relative col-span-6 h-4 border-b border-rule/60">
        {/* Shared 0-100% grid ticks */}
        {[0, 25, 50, 75, 100].map((t) => (
          <div
            key={t}
            className="absolute top-0 bottom-0 w-px bg-rule/40"
            style={{ left: `${t}%` }}
          />
        ))}
        {/* 3-run range bar */}
        <div
          className="absolute top-1/2 h-0.5 -translate-y-1/2"
          style={{
            left: `${low}%`,
            width: `${Math.max(1, high - low)}%`,
            backgroundColor: colorVar,
          }}
        />
        {/* Mean dot */}
        <div
          className="absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-[2px]"
          style={{ left: `${meanPct}%`, backgroundColor: colorVar }}
        />
      </div>
      <span className="col-span-2 text-right font-mono text-m-2 tabular-nums text-ink">
        {(stat.mean * 100).toFixed(1)}%
      </span>
    </div>
  );
}

export function BenchmarkPage({ meta: _meta }: BenchmarkPageProps) {
  const queryClient = useQueryClient();
  const pushToast = useUIStore((s) => s.pushToast);
  const [categoryFilter, setCategoryFilter] = useState<string>("");

  const resultsQuery = useQuery({
    queryKey: ["benchmark-results"],
    queryFn: fetchBenchmarkResults,
  });

  const statusQuery = useQuery({
    queryKey: ["benchmark-status"],
    queryFn: fetchBenchmarkStatus,
    refetchInterval: (q) =>
      q.state.data?.status === "running" || q.state.data?.status === "queued"
        ? 2500
        : false,
  });

  const runMutation = useMutation({
    mutationFn: () => triggerBenchmarkRun({ runs: 3 }),
    onSuccess: () => {
      pushToast({
        kind: "info",
        title: "Benchmark started",
        description: "Running ConflictBench-mini across systems.",
      });
      void queryClient.invalidateQueries({ queryKey: ["benchmark-status"] });
    },
    onError: (err) => {
      pushToast({
        kind: "error",
        title: "Benchmark trigger failed",
        description: err instanceof Error ? err.message : String(err),
      });
    },
  });

  const data = resultsQuery.data;
  const rows = (data?.failures.comparison_rows ?? []).filter(
    (r) => !categoryFilter || r.category === categoryFilter
  );

  const systemDefs = [
    { key: "memorymesh", label: "MemoryMesh", color: "var(--status-current)" },
    { key: "vector_rag", label: "Vector RAG", color: "var(--ledger-iris)" },
    { key: "mem0", label: "mem0 OSS", color: "var(--ledger-moss)" },
  ];

  const unavailableSystems = systemDefs.flatMap((sys) => {
    const summary = data?.systems[sys.key];
    return summary?.status === "unavailable"
      ? [{ label: sys.label, reason: summary.reason ?? "" }]
      : [];
  });

  return (
    <div className="report-page min-h-0 flex-1 overflow-y-auto">
      <div className="report-content mx-auto max-w-6xl space-y-4">

        {/* Header + Dataset Integrity & Caveat */}
        <section className="card-paper report-intro overflow-hidden">
          <div className="analysis-heading analysis-heading-benchmarks report-heading flex flex-wrap items-start justify-between gap-4 border-b border-rule/70">
            <div className="flex items-start gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[6px] border border-status-current/25 bg-status-current-soft text-status-current">
                <BarChart3 className="h-5 w-5" />
              </span>
              <div className="space-y-1">
                <p className="section-purpose">ConflictBench-mini</p>
                <h1 className="page-title">Benchmark results</h1>
                <p className="page-subtitle max-w-xl">
                  Compare how each system handles changed facts, past dates, and conflicting sources in our small test set.
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              {statusQuery.data?.status && statusQuery.data.status !== "idle" && (
                <span className="chip">
                  Run: {statusQuery.data.status}
                </span>
              )}
              <Button
                size="sm"
                disabled={
                  IS_HOSTED_DEMO ||
                  runMutation.isPending ||
                  statusQuery.data?.status === "running" ||
                  statusQuery.data?.status === "queued"
                }
                onClick={() => runMutation.mutate()}
              >
                Run benchmark (3 repeats)
              </Button>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 border-b border-rule/60 px-5 py-2.5">
            {data && (
              <>
                <span className="chip">
                  {data.dataset.scenario_count} scenarios
                </span>
                <span className="chip">
                  {data.dataset.total_questions} questions
                </span>
                <span className="chip">
                  {data.dataset.as_of_questions} as_of · {data.dataset.scoped_questions} scoped
                </span>
                <span className="chip">{data.runs_per_system} runs / system</span>
                <span className="chip">generated {formatAbsDateTime(data.generated_at)}</span>
              </>
            )}
            <div className="ml-auto flex flex-wrap items-center gap-3 font-mono text-m-2">
              {systemDefs.map((sys) => {
                const unavailable =
                  data?.systems[sys.key]?.status === "unavailable";
                return (
                  <span
                    key={sys.key}
                    className={cn(
                      "inline-flex items-center gap-1.5",
                      unavailable ? "text-ink-3" : "text-ink-2"
                    )}
                  >
                    <span
                      className="h-2 w-2 rounded-full"
                      style={{ backgroundColor: sys.color }}
                    />
                    {sys.label}
                    {unavailable && <span className="text-ink-3">n/a</span>}
                  </span>
                );
              })}
            </div>
          </div>

          {data && (
            <details className="report-method">
              <summary>Run configuration and dataset hash</summary>
            <div className="flex flex-wrap items-center gap-2 px-5 py-2.5">
              <span className="font-mono text-m-2 uppercase tracking-[0.04em] text-ink-3">
                Dataset SHA-256
              </span>
              <code className="truncate font-mono text-m-2 text-ink-2">
                {data.dataset.sha256.slice(0, 40)}…
              </code>
            </div>

            <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-rule/50 px-5 py-3 font-mono text-m-2 text-ink-3">
              <span className="uppercase tracking-[0.12em]">Measured config</span>
              <span>
                llm{" "}
                <span className="text-ink-2">
                  {data.environment.llm_provider} / {data.environment.llm_model}
                </span>
              </span>
              <span>
                embed <span className="text-ink-2">{data.environment.embedding_model}</span>
              </span>
              {(() => {
                const mem0 = data.systems.mem0;
                if (mem0?.status !== "completed") return null;
                const infer = mem0.metadata.infer;
                const answerWithLlm = mem0.metadata.answer_with_llm;
                const version = mem0.metadata.mem0_version;
                return (
                  <span title="mem0 baseline configuration used for this run">
                    mem0{" "}
                    <span className="text-ink-2">
                      {typeof version === "string" ? `v${version}` : "oss"}
                      {" · "}
                      infer={String(infer ?? "?")}
                      {" · "}
                      answer={answerWithLlm === false ? "retrieval" : "llm"}
                    </span>
                  </span>
                );
              })()}
            </div>
            </details>
          )}

          {data?.dataset.caveat && (
            <div className="flex items-start gap-2.5 border-t border-status-quarantined/50 bg-status-quarantined-soft/50 px-5 py-3">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ink-2" />
              <p className="font-serif text-m-1 italic leading-relaxed text-ink-2">
                {data.dataset.caveat}
              </p>
            </div>
          )}
        </section>

        {resultsQuery.isLoading || !data ? (
          <div className="space-y-4">
            <Skeleton className="h-44 w-full" />
            <Skeleton className="h-64 w-full" />
          </div>
        ) : (
          <>
            {/* Shared-axis Dot Plots for Key Metrics */}
            <section className="grid grid-cols-12 gap-4">
              {(
                [
                  ["Current Truth Accuracy (higher better)", "current_truth_accuracy"],
                  ["as_of Accuracy (higher better)", "as_of_accuracy"],
                  ["Poison Resistance (higher better)", "poison_resistance"],
                  ["Stale Answer Rate (lower better)", "stale_answer_rate"],
                ] as const
              ).map(([title, metricKey]) => (
                <div
                  key={metricKey}
                  className="card-paper col-span-12 p-4 md:col-span-6"
                >
                  <div className="mb-2 flex items-baseline justify-between border-b border-rule/70 pb-1.5">
                    <h2 className="flex items-center gap-1.5 font-sans text-m-1 font-semibold text-ink">
                      {metricKey === "current_truth_accuracy" && (
                        <Trophy className="h-3.5 w-3.5 text-status-current" />
                      )}
                      {title}
                    </h2>
                    <span className="font-mono text-m-2 text-ink-3">0% — 100%</span>
                  </div>
                  <div className="divide-y divide-rule/40">
                    {systemDefs.map((sys) => {
                      const summary = data.systems[sys.key];
                      const stat = summary?.metrics?.[metricKey] ?? null;
                      return (
                        <DotPlotRow
                          key={sys.key}
                          label={sys.label}
                          stat={stat}
                          colorVar={sys.color}
                        />
                      );
                    })}
                  </div>
                </div>
              ))}
            </section>

            {unavailableSystems.length > 0 && (
              <section className="card-flat flex items-start gap-2.5 px-4 py-3">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ink-2" />
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2 font-mono text-m-2 uppercase tracking-[0.08em]">
                    <span className="font-semibold text-ink">
                       No results for {unavailableSystems.map((s) => s.label).join(", ")}
                    </span>
                     <span className="text-ink-3">in this benchmark run</span>
                  </div>
                  <details className="mt-1">
                    <summary className="cursor-pointer font-mono text-m-2 text-ink-3 transition-colors hover:text-ink">
                       See run diagnostics
                    </summary>
                     {unavailableSystems.map(({ label, reason }) => <p key={label} className="mt-2 whitespace-pre-wrap break-words font-mono text-m-2 leading-relaxed text-ink-2">
                       {label}: {reason || "No diagnostic was recorded."}
                     </p>)}
                  </details>
                </div>
              </section>
            )}

            {/* Small Multiples per Category */}
            <section className="card-paper p-5">
              <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
                <h2 className="font-sans text-m1 font-semibold text-ink">
                  Results by category
                </h2>
                <span className="font-mono text-m-2 text-ink-3">
                  Overall accuracy · 0–100%
                </span>
              </div>
              <div className="grid grid-cols-12 gap-4">
                {data.per_category_comparison.map((cat) => (
                  <div
                    key={cat.category}
                    className="card-flat col-span-12 bg-ground/60 p-3 md:col-span-6 xl:col-span-4"
                  >
                    <div className="mb-2 flex items-center gap-2 font-mono text-m-2 font-semibold uppercase tracking-[0.06em] text-ink">
                      <span className="h-1.5 w-1.5 rounded-full bg-status-current" />
                      {cat.label}
                    </div>
                    <DotPlotRow
                      label="MemoryMesh"
                      stat={cat.memorymesh?.overall_accuracy}
                      colorVar="var(--status-current)"
                    />
                    <DotPlotRow
                      label="Vector RAG"
                      stat={cat.vector_rag?.overall_accuracy}
                       colorVar="var(--ledger-iris)"
                    />
                    <DotPlotRow
                      label="mem0 OSS"
                      stat={cat.mem0?.overall_accuracy}
                       colorVar="var(--ledger-moss)"
                    />
                  </div>
                ))}
              </div>
            </section>

            {/* Failing Examples Table (Main Content) */}
            <section className="card-paper overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rule px-5 py-3">
                <div>
                  <h2 className="font-sans text-m1 font-semibold text-ink">
                    Examples the systems missed
                    <span className="ml-2 rounded-full bg-status-rejected-soft px-2 py-0.5 font-mono text-m-2 text-status-rejected">
                      {rows.length}
                    </span>
                  </h2>
                  <p className="text-m-2 text-ink-2">
                    Stale answers are struck through in correction red.
                  </p>
                </div>
                <select
                  aria-label="Filter failures by category"
                  value={categoryFilter}
                  onChange={(e) => setCategoryFilter(e.target.value)}
                  className="field field-mono h-8 w-auto"
                >
                  <option value="">All categories</option>
                  {data.dataset.categories.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>

              <div className="max-h-[32rem] overflow-x-auto overflow-y-auto">
                <table className="ledger-table w-full min-w-[48rem] border-collapse text-left">
                  <thead className="sticky top-0 z-10 border-b border-rule bg-ground/95 font-mono text-m-2 uppercase tracking-[0.08em] text-ink-3 backdrop-blur-sm">
                    <tr>
                      <th className="px-4 py-2 font-medium">Category</th>
                      <th className="px-4 py-2 font-medium">Question</th>
                      <th className="px-4 py-2 font-medium">Expected</th>
                      <th className="px-4 py-2 font-medium">MemoryMesh</th>
                      <th className="px-4 py-2 font-medium">Vector RAG</th>
                      <th className="px-4 py-2 font-medium">mem0 OSS</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-rule/70 text-m-1">
                    {rows.slice(0, 40).map((row) => {
                      const renderAns = (
                        ans:
                          | {
                              answer: string;
                              is_correct: boolean;
                              is_stale: boolean;
                            }
                          | null
                          | undefined
                      ) => {
                        if (!ans) {
                          return <span className="font-mono text-m-2 text-ink-2">—</span>;
                        }
                        return (
                          <span
                            className={cn(
                              "font-serif",
                              ans.is_stale
                                ? "text-status-rejected line-through"
                                : ans.is_correct
                                  ? "text-status-current"
                                  : "text-ink-2"
                            )}
                          >
                            {ans.answer}
                          </span>
                        );
                      };

                      return (
                        <tr
                          key={row.question_id}
                          className="odd:bg-surface-raised/50 even:bg-ground/30 hover:bg-status-current-soft/40"
                        >
                          <td className="px-4 py-2 font-mono text-m-2 text-ink-2">
                            {row.category}
                          </td>
                          <td className="px-4 py-2 font-serif text-ink">
                            {row.question}
                          </td>
                          <td className="px-4 py-2 font-mono text-m-2 font-semibold text-ink">
                            {row.expected_answer}
                          </td>
                          <td className="px-4 py-2">{renderAns(row.answers.memorymesh)}</td>
                          <td className="px-4 py-2">{renderAns(row.answers.vector_rag)}</td>
                          <td className="px-4 py-2">{renderAns(row.answers.mem0)}</td>
                        </tr>
                      );
                    })}
                    {rows.length === 0 && (
                      <tr>
                        <td
                          colSpan={6}
                          className="px-4 py-8 text-center font-serif text-m-1 italic text-ink-2"
                        >
                          No failing examples recorded for this category.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        )}
      </div>
    </div>
  );
}
