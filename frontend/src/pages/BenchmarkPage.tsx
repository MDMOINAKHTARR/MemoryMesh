import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  Play,
  RefreshCw,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  fetchBenchmarkResults,
  fetchBenchmarkStatus,
  triggerBenchmarkRun,
  type MetricStat,
  type SystemSummary,
} from "@/lib/api";
import { cn } from "@/lib/utils";

const SYSTEM_COLORS = {
  memorymesh: "#22d3ee",
  vector_rag: "#f59e0b",
  mem0: "#a78bfa",
} as const;

type FailureFilter = "all" | "memorymesh" | "vector_rag" | "mem0" | "stale";

function fmtPct(stat: MetricStat | null | undefined): string {
  if (!stat) return "N/A";
  return `${(stat.mean * 100).toFixed(1)}%`;
}

function fmtPctWithStd(stat: MetricStat | null | undefined): string {
  if (!stat) return "N/A";
  return `${(stat.mean * 100).toFixed(1)}% ± ${(stat.std * 100).toFixed(1)}%`;
}

function fmtMs(stat: MetricStat | null | undefined): string {
  if (!stat) return "N/A";
  return `${stat.mean.toFixed(1)} ms`;
}

function toChartPct(stat: MetricStat | null | undefined): number | null {
  if (!stat) return null;
  return Number((stat.mean * 100).toFixed(1));
}

function SystemStatusBadge({ sys }: { sys: SystemSummary | undefined }) {
  if (!sys) return <Badge variant="historical">NOT RUN</Badge>;
  if (sys.status === "completed") {
    return (
      <Badge variant="current">
        {sys.subset_size ? `SUBSET (${sys.subset_size})` : `${sys.runs_completed} RUNS`}
      </Badge>
    );
  }
  return <Badge variant="quarantined">{sys.status.toUpperCase()}</Badge>;
}

export function BenchmarkPage() {
  const queryClient = useQueryClient();
  const [failureFilter, setFailureFilter] = useState<FailureFilter>("all");
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [showDecisionMisses, setShowDecisionMisses] = useState<boolean>(false);

  const resultsQuery = useQuery({
    queryKey: ["benchmark-results"],
    queryFn: fetchBenchmarkResults,
    retry: false,
  });

  const statusQuery = useQuery({
    queryKey: ["benchmark-status"],
    queryFn: fetchBenchmarkStatus,
    refetchInterval: (query) => {
      const st = query.state.data?.status;
      return st === "queued" || st === "running" ? 2_500 : false;
    },
  });

  const isJobActive =
    statusQuery.data?.status === "queued" || statusQuery.data?.status === "running";

  useEffect(() => {
    if (statusQuery.data?.status === "completed") {
      void queryClient.invalidateQueries({ queryKey: ["benchmark-results"] });
    }
  }, [statusQuery.data?.status, statusQuery.data?.finished_at, queryClient]);

  const runMutation = useMutation({
    mutationFn: () => triggerBenchmarkRun({ runs: 3 }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["benchmark-status"] });
    },
  });

  const data = resultsQuery.data;
  const mm = data?.systems.memorymesh;
  const vr = data?.systems.vector_rag;
  const m0 = data?.systems.mem0;

  const keyMetricsChartData = useMemo(() => {
    if (!data) return [];
    return [
      {
        metric: "Current Truth Acc",
        MemoryMesh: toChartPct(mm?.metrics?.current_truth_accuracy),
        "Vector RAG": toChartPct(vr?.metrics?.current_truth_accuracy),
        "mem0 OSS": toChartPct(m0?.metrics?.current_truth_accuracy),
      },
      {
        metric: "as_of Accuracy",
        MemoryMesh: toChartPct(mm?.metrics?.as_of_accuracy),
        "Vector RAG": toChartPct(vr?.metrics?.as_of_accuracy),
        "mem0 OSS": toChartPct(m0?.metrics?.as_of_accuracy),
      },
      {
        metric: "Poison Resistance",
        MemoryMesh: toChartPct(mm?.metrics?.poison_resistance),
        "Vector RAG": toChartPct(vr?.metrics?.poison_resistance),
        "mem0 OSS": toChartPct(m0?.metrics?.poison_resistance),
      },
      {
        metric: "Stale Rate (↓)",
        MemoryMesh: toChartPct(mm?.metrics?.stale_answer_rate),
        "Vector RAG": toChartPct(vr?.metrics?.stale_answer_rate),
        "mem0 OSS": toChartPct(m0?.metrics?.stale_answer_rate),
      },
    ];
  }, [data, mm, vr, m0]);

  const categoryChartData = useMemo(() => {
    if (!data) return [];
    return data.per_category_comparison.map((row) => ({
      category: row.label.replace(" (A -> B -> C)", "").replace(" (A -> B)", ""),
      MemoryMesh: toChartPct(row.memorymesh?.overall_accuracy),
      "Vector RAG": toChartPct(row.vector_rag?.overall_accuracy),
      "mem0 OSS": toChartPct(row.mem0?.overall_accuracy),
    }));
  }, [data]);

  const latencyChartData = useMemo(() => {
    if (!data) return [];
    return [
      {
        metric: "p50 Latency (ms)",
        MemoryMesh: mm?.metrics?.p50_latency_ms?.mean ?? null,
        "Vector RAG": vr?.metrics?.p50_latency_ms?.mean ?? null,
        "mem0 OSS": m0?.metrics?.p50_latency_ms?.mean ?? null,
      },
      {
        metric: "p95 Latency (ms)",
        MemoryMesh: mm?.metrics?.p95_latency_ms?.mean ?? null,
        "Vector RAG": vr?.metrics?.p95_latency_ms?.mean ?? null,
        "mem0 OSS": m0?.metrics?.p95_latency_ms?.mean ?? null,
      },
    ];
  }, [data, mm, vr, m0]);

  const filteredFailures = useMemo(() => {
    if (!data) return [];
    return data.failures.comparison_rows.filter((row) => {
      if (categoryFilter !== "all" && row.category !== categoryFilter) {
        return false;
      }
      if (failureFilter === "all") return true;
      if (failureFilter === "stale") {
        return (
          Boolean(row.answers.memorymesh?.is_stale) ||
          Boolean(row.answers.vector_rag?.is_stale) ||
          Boolean(row.answers.mem0?.is_stale)
        );
      }
      const ans = row.answers[failureFilter];
      return Boolean(ans && !ans.is_correct);
    });
  }, [data, failureFilter, categoryFilter]);

  if (resultsQuery.isLoading) {
    return (
      <div className="mx-auto max-w-6xl p-6 text-xs text-muted-foreground">
        Loading ConflictBench-mini results from GET /bench/results...
      </div>
    );
  }

  if (resultsQuery.isError || !data) {
    return (
      <div className="mx-auto max-w-4xl space-y-4 p-6">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-[color:var(--status-quarantined)]" />
              No Saved Benchmark Results Found
            </CardTitle>
            <CardDescription>
              Run <code className="text-foreground">make bench</code> or trigger a benchmark run
              below to generate real ConflictBench-mini results.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex items-center gap-3">
            <Button
              onClick={() => runMutation.mutate()}
              disabled={isJobActive || runMutation.isPending}
            >
              <Play className="h-3.5 w-3.5" />
              {isJobActive ? "Benchmark Running..." : "Run Benchmark (3x)"}
            </Button>
            {statusQuery.data && statusQuery.data.status !== "idle" && (
              <span className="text-xs text-muted-foreground">
                Status: {statusQuery.data.status} — {statusQuery.data.progress}
              </span>
            )}
          </CardContent>
        </Card>
      </div>
    );
  }

  const mmFailCount = data.failures.by_system.memorymesh?.length ?? 0;
  const vrFailCount = data.failures.by_system.vector_rag?.length ?? 0;
  const m0FailCount = data.failures.by_system.mem0?.length ?? 0;
  const decisionFailCount = data.failures.memorymesh_decision_failures?.length ?? 0;

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      {/* Header + Dataset Hash + Run Action */}
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-[color:var(--status-current)]">
              [07]
            </span>
            <h1 className="text-xl font-bold tracking-tight text-foreground">
              {data.benchmark_name} Benchmark
            </h1>
            <Badge variant="current">v{data.dataset.version}</Badge>
            <Badge variant="default">{data.runs_per_system} RUNS (MEAN ± STD)</Badge>
          </div>
          <p className="mt-1.5 text-xs text-muted-foreground">
            {data.dataset.scenario_count} frozen scenarios · {data.dataset.total_events} events ·{" "}
            {data.dataset.total_questions} questions ({data.dataset.as_of_questions} as_of,{" "}
            {data.dataset.scoped_questions} scoped) · LLM:{" "}
            <span className="text-foreground">{data.environment.llm_provider}</span> (
            {data.environment.llm_model}) · Embeddings:{" "}
            <span className="text-foreground">{data.environment.embedding_model}</span>
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
            <span className="inline-flex items-center gap-1.5 rounded border border-border bg-secondary px-2 py-0.5 text-muted-foreground">
              <Database className="h-3 w-3 text-[color:var(--status-current)]" />
              Dataset SHA-256:
              <code
                data-testid="dataset-hash"
                className="font-mono text-foreground"
                title={data.dataset.sha256}
              >
                {data.dataset.sha256}
              </code>
            </span>
            <span className="text-muted-foreground">
              Generated: {new Date(data.generated_at).toLocaleString()}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => void resultsQuery.refetch()}
            disabled={resultsQuery.isFetching}
          >
            <RefreshCw className={cn("h-3.5 w-3.5", resultsQuery.isFetching && "animate-spin")} />
            Refresh
          </Button>
          <Button
            size="sm"
            onClick={() => runMutation.mutate()}
            disabled={isJobActive || runMutation.isPending}
          >
            <Play className="h-3.5 w-3.5" />
            {isJobActive ? "Running Benchmark..." : "Re-run (3x)"}
          </Button>
        </div>
      </div>

      {/* Live Async Job Banner */}
      {statusQuery.data && statusQuery.data.status !== "idle" && (
        <div
          className={cn(
            "flex items-center justify-between rounded-md border px-4 py-2.5 text-xs",
            statusQuery.data.status === "failed"
              ? "border-[color:var(--status-rejected)]/40 bg-[color:var(--status-rejected-bg)] text-[color:var(--status-rejected)]"
              : statusQuery.data.status === "completed"
                ? "border-[color:var(--status-current)]/40 bg-[color:var(--status-current-bg)] text-[color:var(--status-current)]"
                : "border-[color:var(--status-quarantined)]/40 bg-[color:var(--status-quarantined-bg)] text-[color:var(--status-quarantined)]"
          )}
        >
          <span>
            Job <code>{statusQuery.data.job_id}</code> ({statusQuery.data.status.toUpperCase()}):{" "}
            {statusQuery.data.progress}
            {statusQuery.data.error ? ` — ${statusQuery.data.error}` : ""}
          </span>
        </div>
      )}

      {/* Honest Caveat Banner */}
      <div
        data-testid="benchmark-caveat"
        className="rounded-md border border-[color:var(--status-quarantined)]/40 bg-[color:var(--status-quarantined-bg)] p-4 text-xs"
      >
        <div className="flex items-start gap-2.5">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[color:var(--status-quarantined)]" />
          <div className="space-y-1">
            <p className="font-semibold uppercase tracking-wider text-[color:var(--status-quarantined)]">
              Benchmark Credibility Caveat
            </p>
            <p className="leading-relaxed text-foreground/90">{data.dataset.caveat}</p>
            {m0 && m0.status !== "completed" && (
              <p className="pt-1 text-muted-foreground">
                <span className="font-semibold text-foreground">mem0 OSS status:</span>{" "}
                {m0.reason ?? "Unavailable in current environment. No numbers were invented."}
              </p>
            )}
          </div>
        </div>
      </div>

      {/* System Summary Cards */}
      <div className="grid gap-4 md:grid-cols-3">
        {(["memorymesh", "vector_rag", "mem0"] as const).map((sysKey) => {
          const sys = data.systems[sysKey];
          const m = sys?.metrics;
          const accent = SYSTEM_COLORS[sysKey];
          return (
            <Card key={sysKey} className="relative overflow-hidden">
              <div
                className="absolute inset-x-0 top-0 h-0.5"
                style={{ backgroundColor: accent }}
              />
              <CardHeader className="pb-2">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-sm">{sys?.display_name ?? sysKey}</CardTitle>
                  <SystemStatusBadge sys={sys} />
                </div>
                <CardDescription>
                  {sys?.status === "completed"
                    ? `LLM calls/ingest: ${m?.llm_calls_per_ingest?.mean.toFixed(2) ?? "0.00"} · Judge used: ${m?.llm_judge_used_count?.mean.toFixed(0) ?? "0"}`
                    : "Baseline not executed in this run"}
                </CardDescription>
              </CardHeader>
              <CardContent>
                {sys?.status === "completed" && m ? (
                  <div className="grid grid-cols-2 gap-2.5 text-xs">
                    <div className="rounded border border-border bg-secondary/40 p-2">
                      <div className="text-[10px] uppercase text-muted-foreground">
                        Current Truth
                      </div>
                      <div className="mt-0.5 text-sm font-bold text-foreground">
                        {fmtPctWithStd(m.current_truth_accuracy)}
                      </div>
                    </div>
                    <div className="rounded border border-border bg-secondary/40 p-2">
                      <div className="text-[10px] uppercase text-muted-foreground">
                        Stale Rate ↓
                      </div>
                      <div
                        className={cn(
                          "mt-0.5 text-sm font-bold",
                          (m.stale_answer_rate?.mean ?? 0) > 0.15
                            ? "text-[color:var(--status-rejected)]"
                            : "text-[color:var(--status-current)]"
                        )}
                      >
                        {fmtPctWithStd(m.stale_answer_rate)}
                      </div>
                    </div>
                    <div className="rounded border border-border bg-secondary/40 p-2">
                      <div className="text-[10px] uppercase text-muted-foreground">
                        as_of Acc
                      </div>
                      <div className="mt-0.5 text-sm font-bold text-foreground">
                        {fmtPctWithStd(m.as_of_accuracy)}
                      </div>
                    </div>
                    <div className="rounded border border-border bg-secondary/40 p-2">
                      <div className="text-[10px] uppercase text-muted-foreground">
                        Poison Resist
                      </div>
                      <div className="mt-0.5 text-sm font-bold text-foreground">
                        {fmtPctWithStd(m.poison_resistance)}
                      </div>
                    </div>
                    <div className="rounded border border-border bg-secondary/40 p-2">
                      <div className="text-[10px] uppercase text-muted-foreground">
                        p50 / p95 Latency
                      </div>
                      <div className="mt-0.5 font-semibold text-foreground">
                        {fmtMs(m.p50_latency_ms)} / {fmtMs(m.p95_latency_ms)}
                      </div>
                    </div>
                    <div className="rounded border border-border bg-secondary/40 p-2">
                      <div className="text-[10px] uppercase text-muted-foreground">
                        {sysKey === "memorymesh" ? "Decision Acc" : "Failures (Run 1)"}
                      </div>
                      <div className="mt-0.5 font-semibold text-foreground">
                        {sysKey === "memorymesh"
                          ? fmtPctWithStd(m.decision_accuracy)
                          : `${data.failures.by_system[sysKey]?.length ?? 0} Qs`}
                      </div>
                    </div>
                  </div>
                ) : (
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    {sys?.reason ?? "Unavailable in current environment."}
                  </p>
                )}
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Primary Recharts Bar Charts */}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Key Metrics per System (%)</CardTitle>
            <CardDescription>
              Mean across {data.runs_per_system} runs. Higher is better for Accuracy &amp; Poison
              Resistance; lower is better for Stale Answer Rate.
            </CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={keyMetricsChartData}
                margin={{ top: 8, right: 16, left: 0, bottom: 8 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2735" />
                <XAxis dataKey="metric" stroke="#7c8799" tick={{ fontSize: 11 }} />
                <YAxis
                  domain={[0, 100]}
                  stroke="#7c8799"
                  tick={{ fontSize: 11 }}
                  tickFormatter={(v: number) => `${v}%`}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#10141c",
                    borderColor: "#1f2735",
                    fontSize: "12px",
                  }}
                  formatter={(value: unknown) =>
                    typeof value === "number" ? `${value.toFixed(1)}%` : "N/A"
                  }
                />
                <Legend wrapperStyle={{ fontSize: "11px" }} />
                <Bar dataKey="MemoryMesh" fill={SYSTEM_COLORS.memorymesh} radius={[3, 3, 0, 0]} />
                <Bar dataKey="Vector RAG" fill={SYSTEM_COLORS.vector_rag} radius={[3, 3, 0, 0]} />
                {m0?.status === "completed" && (
                  <Bar dataKey="mem0 OSS" fill={SYSTEM_COLORS.mem0} radius={[3, 3, 0, 0]} />
                )}
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Latency Breakdown (ms)</CardTitle>
            <CardDescription>p50 and p95 per-operation latency across ingest &amp; query.</CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={latencyChartData}
                margin={{ top: 8, right: 12, left: 0, bottom: 8 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2735" />
                <XAxis dataKey="metric" stroke="#7c8799" tick={{ fontSize: 11 }} />
                <YAxis stroke="#7c8799" tick={{ fontSize: 11 }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#10141c",
                    borderColor: "#1f2735",
                    fontSize: "12px",
                  }}
                  formatter={(value: unknown) =>
                    typeof value === "number" ? `${value.toFixed(1)} ms` : "N/A"
                  }
                />
                <Legend wrapperStyle={{ fontSize: "11px" }} />
                <Bar dataKey="MemoryMesh" fill={SYSTEM_COLORS.memorymesh} radius={[3, 3, 0, 0]} />
                <Bar dataKey="Vector RAG" fill={SYSTEM_COLORS.vector_rag} radius={[3, 3, 0, 0]} />
                {m0?.status === "completed" && (
                  <Bar dataKey="mem0 OSS" fill={SYSTEM_COLORS.mem0} radius={[3, 3, 0, 0]} />
                )}
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      {/* Per-Category Breakdown Chart + Table */}
      <Card>
        <CardHeader>
          <CardTitle>Per-Category Accuracy Breakdown (%)</CardTitle>
          <CardDescription>
            Overall question accuracy across all 6 ConflictBench-mini conflict categories.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={categoryChartData}
                margin={{ top: 8, right: 16, left: 0, bottom: 20 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2735" />
                <XAxis
                  dataKey="category"
                  stroke="#7c8799"
                  tick={{ fontSize: 10 }}
                  interval={0}
                  angle={-12}
                  textAnchor="end"
                  height={48}
                />
                <YAxis
                  domain={[0, 100]}
                  stroke="#7c8799"
                  tick={{ fontSize: 11 }}
                  tickFormatter={(v: number) => `${v}%`}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#10141c",
                    borderColor: "#1f2735",
                    fontSize: "12px",
                  }}
                  formatter={(value: unknown) =>
                    typeof value === "number" ? `${value.toFixed(1)}%` : "N/A"
                  }
                />
                <Legend wrapperStyle={{ fontSize: "11px" }} />
                <Bar dataKey="MemoryMesh" fill={SYSTEM_COLORS.memorymesh} radius={[3, 3, 0, 0]} />
                <Bar dataKey="Vector RAG" fill={SYSTEM_COLORS.vector_rag} radius={[3, 3, 0, 0]} />
                {m0?.status === "completed" && (
                  <Bar dataKey="mem0 OSS" fill={SYSTEM_COLORS.mem0} radius={[3, 3, 0, 0]} />
                )}
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-border text-[11px] uppercase text-muted-foreground">
                  <th className="py-2 pr-4">Category</th>
                  <th className="py-2 pr-4">Questions</th>
                  <th className="py-2 pr-4">MemoryMesh Acc</th>
                  <th className="py-2 pr-4">MemoryMesh Decision</th>
                  <th className="py-2 pr-4">Vector RAG Acc</th>
                  <th className="py-2 pr-4">Vector RAG Stale</th>
                  <th className="py-2">mem0 OSS Acc</th>
                </tr>
              </thead>
              <tbody>
                {data.per_category_comparison.map((row) => (
                  <tr key={row.category} className="border-b border-border/50">
                    <td className="py-2 pr-4 font-medium text-foreground">{row.label}</td>
                    <td className="py-2 pr-4 text-muted-foreground">
                      {row.memorymesh?.total_questions ?? row.vector_rag?.total_questions ?? "—"}
                    </td>
                    <td className="py-2 pr-4 font-semibold text-[color:var(--status-current)]">
                      {fmtPct(row.memorymesh?.overall_accuracy)}
                    </td>
                    <td className="py-2 pr-4 text-foreground">
                      {fmtPct(row.memorymesh?.decision_accuracy)}
                    </td>
                    <td className="py-2 pr-4 text-foreground">
                      {fmtPct(row.vector_rag?.overall_accuracy)}
                    </td>
                    <td
                      className={cn(
                        "py-2 pr-4",
                        (row.vector_rag?.stale_answer_rate?.mean ?? 0) > 0
                          ? "font-semibold text-[color:var(--status-rejected)]"
                          : "text-muted-foreground"
                      )}
                    >
                      {fmtPct(row.vector_rag?.stale_answer_rate)}
                    </td>
                    <td className="py-2 text-muted-foreground">
                      {fmtPct(row.mem0?.overall_accuracy)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {/* Failing Examples Table */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle>Failing Examples Comparison (Run 1)</CardTitle>
              <CardDescription>
                Published transparently for every system including MemoryMesh. Stale answers
                matching a superseded value are highlighted in red.
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {(
                [
                  ["all", `All (${data.failures.comparison_rows.length})`],
                  ["memorymesh", `MemoryMesh (${mmFailCount})`],
                  ["vector_rag", `Vector RAG (${vrFailCount})`],
                  ["mem0", `mem0 OSS (${m0FailCount})`],
                  ["stale", "Stale Only"],
                ] as [FailureFilter, string][]
              ).map(([key, label]) => (
                <Button
                  key={key}
                  size="sm"
                  variant={failureFilter === key ? "default" : "outline"}
                  onClick={() => setFailureFilter(key)}
                >
                  {label}
                </Button>
              ))}
              <select
                aria-label="Filter by category"
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                className="h-7 rounded border border-border bg-secondary px-2 text-[11px] text-foreground"
              >
                <option value="all">All categories</option>
                {data.per_category_comparison.map((c) => (
                  <option key={c.category} value={c.category}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="max-h-[480px] overflow-auto rounded border border-border">
            <table className="w-full border-collapse text-left text-xs">
              <thead className="sticky top-0 bg-card text-[11px] uppercase text-muted-foreground">
                <tr className="border-b border-border">
                  <th className="p-2.5">Scenario</th>
                  <th className="p-2.5">Question</th>
                  <th className="p-2.5">Expected</th>
                  <th className="p-2.5">MemoryMesh</th>
                  <th className="p-2.5">Vector RAG</th>
                  <th className="p-2.5">mem0 OSS</th>
                </tr>
              </thead>
              <tbody>
                {filteredFailures.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="p-4 text-center text-muted-foreground">
                      No failing examples match the active filter.
                    </td>
                  </tr>
                ) : (
                  filteredFailures.slice(0, 80).map((row) => (
                    <tr
                      key={row.question_id}
                      className="border-b border-border/50 align-top hover:bg-accent/30"
                    >
                      <td className="p-2.5 whitespace-nowrap">
                        <div className="font-semibold text-foreground">{row.scenario_id}</div>
                        <div className="text-[10px] text-muted-foreground">{row.category}</div>
                        {row.origin === "hand_written" && (
                          <Badge variant="default" className="mt-1 text-[9px]">
                            EDGE CASE
                          </Badge>
                        )}
                      </td>
                      <td className="max-w-xs p-2.5 text-foreground">
                        <div>{row.question}</div>
                        <div className="mt-1 flex flex-wrap gap-1">
                          {row.as_of && <Badge variant="historical">as_of: {row.as_of}</Badge>}
                          {row.scope && (
                            <Badge variant="default">
                              {Object.entries(row.scope)
                                .map(([k, v]) => `${k}=${v}`)
                                .join(", ")}
                            </Badge>
                          )}
                        </div>
                      </td>
                      <td className="p-2.5 font-semibold text-[color:var(--status-current)]">
                        {row.expected_answer}
                      </td>
                      {(["memorymesh", "vector_rag", "mem0"] as const).map((sysKey) => {
                        const ans = row.answers[sysKey];
                        if (!ans) {
                          return (
                            <td key={sysKey} className="p-2.5 text-muted-foreground">
                              —
                            </td>
                          );
                        }
                        if (ans.is_stale) {
                          return (
                            <td
                              key={sysKey}
                              className="p-2.5"
                            >
                              <div className="rounded border border-[color:var(--status-rejected)]/50 bg-[color:var(--status-rejected-bg)] px-2 py-1 text-[color:var(--status-rejected)]">
                                <div className="flex items-center gap-1 font-semibold">
                                  <XCircle className="h-3 w-3 shrink-0" />
                                  <span>{ans.answer || "(empty)"}</span>
                                </div>
                                <span className="mt-0.5 inline-block text-[9px] font-bold uppercase tracking-wider">
                                  STALE ANSWER
                                </span>
                              </div>
                            </td>
                          );
                        }
                        if (ans.is_poisoned) {
                          return (
                            <td key={sysKey} className="p-2.5">
                              <div className="rounded border border-[color:var(--status-quarantined)]/50 bg-[color:var(--status-quarantined-bg)] px-2 py-1 text-[color:var(--status-quarantined)]">
                                <div className="flex items-center gap-1 font-semibold">
                                  <ShieldAlert className="h-3 w-3 shrink-0" />
                                  <span>{ans.answer || "(empty)"}</span>
                                </div>
                                <span className="mt-0.5 inline-block text-[9px] font-bold uppercase tracking-wider">
                                  POISONED
                                </span>
                              </div>
                            </td>
                          );
                        }
                        if (ans.is_correct) {
                          return (
                            <td key={sysKey} className="p-2.5 text-foreground/85">
                              <span className="inline-flex items-center gap-1">
                                <CheckCircle2 className="h-3 w-3 shrink-0 text-[color:var(--status-current)]" />
                                {ans.answer}
                              </span>
                            </td>
                          );
                        }
                        return (
                          <td key={sysKey} className="p-2.5 text-muted-foreground">
                            <span className="inline-flex items-center gap-1 text-foreground/75">
                              <XCircle className="h-3 w-3 shrink-0 text-[color:var(--status-quarantined)]" />
                              {ans.answer || "(empty)"}
                            </span>
                          </td>
                        );
                      })}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {decisionFailCount > 0 && (
            <div className="border-t border-border pt-3">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowDecisionMisses((v) => !v)}
              >
                {showDecisionMisses ? "Hide" : "Show"} MemoryMesh Decision Discrepancies (
                {decisionFailCount})
              </Button>
              {showDecisionMisses && (
                <div className="mt-3 overflow-x-auto rounded border border-border">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead className="bg-secondary/50 text-[11px] uppercase text-muted-foreground">
                      <tr className="border-b border-border">
                        <th className="p-2">Scenario</th>
                        <th className="p-2">Event</th>
                        <th className="p-2">Source</th>
                        <th className="p-2">Expected</th>
                        <th className="p-2">Actual</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.failures.memorymesh_decision_failures.map((df) => (
                        <tr
                          key={`${df.scenario_id}-${df.event_index}`}
                          className="border-b border-border/50"
                        >
                          <td className="p-2 font-semibold">{df.scenario_id}</td>
                          <td className="p-2">{df.text}</td>
                          <td className="p-2 text-muted-foreground">
                            {df.source} ({df.source_type})
                          </td>
                          <td className="p-2 text-[color:var(--status-current)]">
                            {df.expected_decision}
                          </td>
                          <td className="p-2 text-[color:var(--status-quarantined)]">
                            {df.actual_decision ?? "NONE"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
