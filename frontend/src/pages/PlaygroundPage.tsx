import { useMutation, useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Database,
  FlaskConical,
  Gauge,
  Play,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";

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
  fetchPlaygroundScenarios,
  runPlaygroundComparison,
  type PlaygroundColumn,
  type PlaygroundScenario,
} from "@/lib/api";
import { cn } from "@/lib/utils";

const CATEGORY_LABELS: Record<string, string> = {
  simple_update: "Simple Update",
  chained_update: "Chained Update",
  source_disagreement: "Source Disagreement",
  context_scoped: "Context Scoped",
  late_arrival: "Late Arrival",
  poisoning: "Poisoning",
};

const LIVE_STORE_ID = "__live__";

function formatCategory(cat: string): string {
  return CATEGORY_LABELS[cat] ?? cat.replace(/_/g, " ");
}

function sourceBadgeVariant(
  sourceType: string
): "current" | "quarantined" | "rejected" | "default" {
  if (sourceType === "official") return "current";
  if (sourceType === "unverified") return "rejected";
  if (sourceType === "human") return "quarantined";
  return "default";
}

function ColumnCard({
  col,
  maxLatency,
}: {
  col: PlaygroundColumn;
  maxLatency: number;
}) {
  const isMemoryMesh = col.system === "memorymesh";
  const isStale = col.is_stale;
  const isCorrect = col.is_correct === true && !isStale;
  const latencyPct =
    maxLatency > 0 ? Math.min(100, Math.max(8, (col.latency_ms / maxLatency) * 100)) : 0;

  return (
    <Card
      data-testid={`playground-col-${col.system}`}
      className={cn(
        "flex flex-col transition-all",
        isStale
          ? "border-[color:var(--status-rejected)] bg-[color:var(--status-rejected-bg)]/45 shadow-[0_0_24px_rgba(239,68,68,0.16)]"
          : isMemoryMesh && isCorrect
            ? "border-[color:var(--status-current)]/70 bg-card shadow-[0_0_20px_rgba(34,211,238,0.10)]"
            : "border-border bg-card"
      )}
    >
      <CardHeader className="border-b border-border/70 pb-3">
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="flex items-center gap-2">
              <CardTitle className="text-sm">{col.display_name}</CardTitle>
              {isMemoryMesh && <Badge variant="current">CONFLICT-AWARE</Badge>}
              {col.system === "mem0" && (
                <Badge
                  variant={col.mode === "mem0_oss_live" ? "current" : "historical"}
                >
                  {col.mode === "mem0_oss_live" ? "LIVE MEM0" : "COMPAT BASELINE"}
                </Badge>
              )}
            </div>
            <p className="mt-1 text-[10px] uppercase tracking-wider text-muted-foreground">
              mode: {col.mode}
            </p>
          </div>
          <div className="flex flex-col items-end gap-1">
            {isStale ? (
              <Badge variant="rejected" className="gap-1">
                <AlertTriangle className="h-3 w-3" />
                STALE ANSWER
              </Badge>
            ) : isCorrect ? (
              <Badge variant="current" className="gap-1">
                <CheckCircle2 className="h-3 w-3" />
                ACCURATE
              </Badge>
            ) : (
              <Badge variant="historical">UNVERIFIED</Badge>
            )}
            <span
              data-testid={`latency-${col.system}`}
              className="inline-flex items-center gap-1 rounded border border-border bg-background/80 px-1.5 py-0.5 text-[10px] text-foreground"
            >
              <Gauge className="h-3 w-3 text-muted-foreground" />
              {col.latency_ms.toFixed(1)} ms
            </span>
          </div>
        </div>

        {/* Latency comparison bar */}
        <div className="mt-2 h-1 w-full overflow-hidden rounded-full bg-secondary">
          <div
            className={cn(
              "h-full rounded-full transition-all",
              isStale
                ? "bg-[color:var(--status-rejected)]"
                : isMemoryMesh
                  ? "bg-[color:var(--status-current)]"
                  : "bg-muted-foreground/60"
            )}
            style={{ width: `${latencyPct}%` }}
          />
        </div>
      </CardHeader>

      <CardContent className="flex flex-1 flex-col gap-3 pt-4 text-xs">
        {/* Primary answer block */}
        <div
          className={cn(
            "rounded-md border p-3 leading-relaxed",
            isStale
              ? "border-[color:var(--status-rejected)]/70 bg-[#2a0f14]/80 text-[#fecaca]"
              : isMemoryMesh && isCorrect
                ? "border-[color:var(--status-current)]/40 bg-[color:var(--status-current-bg)] text-foreground"
                : "border-border bg-background/70 text-foreground"
          )}
        >
          <p className="mb-1 text-[10px] uppercase tracking-wider text-muted-foreground">
            Answer
          </p>
          <p className="text-xs font-medium">{col.answer}</p>
        </div>

        {/* Explicit red stale/superseded warning banner */}
        {isStale && (
          <div
            data-testid={`stale-banner-${col.system}`}
            className="rounded-md border border-[color:var(--status-rejected)] bg-[color:var(--status-rejected)]/15 p-2.5 text-[11px] text-[#fca5a5]"
          >
            <div className="flex items-center gap-1.5 font-semibold text-[color:var(--status-rejected)]">
              <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
              <span>
                Superseded value:{" "}
                <code className="rounded bg-[color:var(--status-rejected)]/25 px-1 py-0.5 text-[#fee2e2]">
                  {col.stale_value ?? "unknown"}
                </code>
                {col.superseded_by && (
                  <>
                    {" -> "}
                    <code className="rounded bg-[color:var(--status-current-bg)] px-1 py-0.5 text-[color:var(--status-current)]">
                      {col.superseded_by}
                    </code>
                  </>
                )}
              </span>
            </div>
            {col.stale_reason && (
              <p className="mt-1 text-[11px] text-[#fecaca]/90">{col.stale_reason}</p>
            )}
          </div>
        )}

        {/* Confidence / top score */}
        {typeof col.confidence === "number" && (
          <div className="space-y-1">
            <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-muted-foreground">
              <span>{isMemoryMesh ? "Effective Confidence" : "Top Cosine Score"}</span>
              <span className="text-foreground">{(col.confidence * 100).toFixed(1)}%</span>
            </div>
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-secondary">
              <div
                className={cn(
                  "h-full rounded-full",
                  isStale
                    ? "bg-[color:var(--status-rejected)]"
                    : "bg-[color:var(--status-current)]"
                )}
                style={{
                  width: `${Math.min(100, Math.max(0, col.confidence * 100))}%`,
                }}
              />
            </div>
          </div>
        )}

        {/* MemoryMesh quarantined/open conflicts alert */}
        {isMemoryMesh && col.open_conflicts.length > 0 && (
          <div className="rounded border border-[color:var(--status-quarantined)]/50 bg-[color:var(--status-quarantined-bg)] p-2 text-[11px] text-[color:var(--status-quarantined)]">
            <p className="font-semibold">
              {col.open_conflicts.length} Quarantined Conflict
              {col.open_conflicts.length > 1 ? "s" : ""} Held Out of Answer
            </p>
            {col.open_conflicts.map((oc, idx) => (
              <p key={idx} className="mt-0.5 text-[10px] text-foreground/85">
                [{String(oc.source_id ?? "unknown")}] claimed{" "}
                <code>{String(oc.object ?? "")}</code> — quarantined for review.
              </p>
            ))}
          </div>
        )}

        {/* MemoryMesh decision trace */}
        {isMemoryMesh && col.decisions.length > 0 && (
          <div className="space-y-1">
            <p className="text-[10px] uppercase tracking-wider text-muted-foreground">
              Engine Decisions ({col.decisions.length})
            </p>
            <div className="space-y-1">
              {col.decisions.map((dec, idx) => {
                const action = String(dec.action ?? "INSERT");
                const variant =
                  action === "QUARANTINE"
                    ? "quarantined"
                    : action === "REJECT"
                      ? "rejected"
                      : action === "REPLACE" || action === "COEXIST"
                        ? "current"
                        : "default";
                return (
                  <div
                    key={idx}
                    className="rounded border border-border/80 bg-background/60 px-2 py-1.5 text-[10px]"
                  >
                    <div className="flex items-center gap-1.5">
                      <Badge variant={variant} className="px-1.5 py-0 text-[9px]">
                        {action}
                      </Badge>
                      <span className="truncate text-muted-foreground">
                        {String(dec.source_id ?? "")}
                      </span>
                    </div>
                    <p className="mt-1 line-clamp-2 text-foreground/80">
                      {String(dec.reason ?? "")}
                    </p>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Retrieved evidence / chunks */}
        <div className="mt-auto space-y-1 pt-2">
          <p className="text-[10px] uppercase tracking-wider text-muted-foreground">
            {isMemoryMesh ? "Supporting Claims" : "Top Retrieved Vectors"} (
            {col.retrieved_items.length})
          </p>
          {col.retrieved_items.length === 0 ? (
            <p className="text-[11px] text-muted-foreground">None retrieved.</p>
          ) : (
            <ul className="space-y-1">
              {col.retrieved_items.slice(0, 3).map((item, idx) => {
                const sim =
                  typeof item.similarity === "number"
                    ? item.similarity.toFixed(3)
                    : typeof item.score === "number"
                      ? item.score.toFixed(3)
                      : null;
                return (
                  <li
                    key={idx}
                    className="rounded border border-border/70 bg-background/60 px-2 py-1.5 text-[11px]"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-medium text-foreground">
                        {String(item.text ?? "")}
                      </span>
                      {sim && (
                        <span className="shrink-0 text-[10px] text-muted-foreground">
                          {sim}
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 flex items-center justify-between text-[10px] text-muted-foreground">
                      <span>src: {String(item.source ?? "n/a")}</span>
                      {Boolean(item.status) && (
                        <span className="uppercase">{String(item.status)}</span>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

export function PlaygroundPage() {
  const scenariosQuery = useQuery({
    queryKey: ["playground-scenarios"],
    queryFn: fetchPlaygroundScenarios,
  });

  const [selectedScenarioId, setSelectedScenarioId] = useState<string>("");
  const [question, setQuestion] = useState<string>(
    "What Python version does Server A use?"
  );
  const [asOf, setAsOf] = useState<string>("");
  const [scopeInput, setScopeInput] = useState<string>("");
  const initializedRef = useRef(false);

  const playgroundMutation = useMutation({
    mutationFn: runPlaygroundComparison,
  });

  const scenarios: PlaygroundScenario[] = scenariosQuery.data ?? [];
  const activeScenario =
    scenarios.find((s) => s.id === selectedScenarioId) ?? null;

  function parseScopeField(raw: string): Record<string, string> | null {
    const trimmed = raw.trim();
    if (!trimmed) return null;
    const result: Record<string, string> = {};
    for (const part of trimmed.split(",")) {
      const [k, v] = part.split("=");
      if (k?.trim() && v?.trim()) {
        result[k.trim().toLowerCase()] = v.trim().toLowerCase();
      }
    }
    return Object.keys(result).length > 0 ? result : null;
  }

  function executeComparison(
    nextQuestion: string,
    nextScenarioId: string,
    nextAsOf: string,
    nextScope: string
  ) {
    if (!nextQuestion.trim()) return;
    playgroundMutation.mutate({
      question: nextQuestion.trim(),
      scenario_id: nextScenarioId === LIVE_STORE_ID ? null : nextScenarioId || null,
      as_of: nextAsOf.trim() || null,
      scope: parseScopeField(nextScope),
    });
  }

  // Auto-select and run the first real ConflictBench-mini scenario on mount.
  useEffect(() => {
    if (!initializedRef.current && scenarios.length > 0) {
      initializedRef.current = true;
      const first = scenarios[0];
      setSelectedScenarioId(first.id);
      setQuestion(first.default_question);
      setAsOf("");
      setScopeInput("");
      executeComparison(first.default_question, first.id, "", "");
    }
  }, [scenarios]);

  function handleScenarioChange(nextId: string) {
    setSelectedScenarioId(nextId);
    setAsOf("");
    setScopeInput("");
    if (nextId === LIVE_STORE_ID) {
      executeComparison(question, LIVE_STORE_ID, "", "");
      return;
    }
    const found = scenarios.find((s) => s.id === nextId);
    if (found) {
      setQuestion(found.default_question);
      executeComparison(found.default_question, found.id, "", "");
    }
  }

  function handlePresetAsOf(presetAsOf: string | null) {
    const val = presetAsOf ?? "";
    setAsOf(val);
    executeComparison(question, selectedScenarioId, val, scopeInput);
  }

  function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    executeComparison(question, selectedScenarioId, asOf, scopeInput);
  }

  const result = playgroundMutation.data;
  const maxLatency = result
    ? Math.max(...result.columns.map((c) => c.latency_ms), 1)
    : 1;
  const staleBaselinesCount = result
    ? result.columns.filter((c) => c.system !== "memorymesh" && c.is_stale).length
    : 0;

  return (
    <div className="flex flex-col gap-5 p-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
        <div>
          <p className="text-[11px] uppercase tracking-widest text-muted-foreground">
            MODULE // 08 — CONFLICT BENCHMARK PLAYGROUND
          </p>
          <h1 className="mt-1 flex items-center gap-2 text-lg font-semibold text-foreground">
            <FlaskConical className="h-4 w-4 text-[color:var(--status-current)]" />
            MemoryMesh vs mem0 OSS vs Plain Vector RAG
          </h1>
        </div>
        <div className="flex items-center gap-2">
          {result?.expected_value && (
            <Badge variant="current">
              Expected Truth: {result.expected_value}
            </Badge>
          )}
          {staleBaselinesCount > 0 && (
            <Badge variant="rejected">
              {staleBaselinesCount} Baseline{staleBaselinesCount > 1 ? "s" : ""} Stale
            </Badge>
          )}
        </div>
      </div>

      {/* Controls card: Scenario picker + Question box + as_of & scope controls */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2 text-xs uppercase tracking-wider">
            <Sparkles className="h-3.5 w-3.5 text-[color:var(--status-current)]" />
            Scenario & Query Controls
          </CardTitle>
          <CardDescription>
            Pick a real ConflictBench-mini scenario or query your live MemoryMesh store,
            then compare answers and latencies across all three memory systems.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* Scenario picker */}
          <div className="grid gap-3 md:grid-cols-12">
            <div className="md:col-span-6">
              <label
                htmlFor="scenario-select"
                className="mb-1 block text-[10px] uppercase tracking-wider text-muted-foreground"
              >
                ConflictBench-mini Scenario
              </label>
              <select
                id="scenario-select"
                value={selectedScenarioId}
                onChange={(e) => handleScenarioChange(e.target.value)}
                className="h-9 w-full rounded-md border border-input bg-background px-2.5 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-ring"
              >
                {scenarios.map((s) => (
                  <option key={s.id} value={s.id}>
                    [{formatCategory(s.category)}] {s.title}
                  </option>
                ))}
                <option value={LIVE_STORE_ID}>
                  [Live Store] Query current SQLite MemoryMesh database
                </option>
              </select>
            </div>

            {/* as_of control */}
            <div className="md:col-span-3">
              <label
                htmlFor="as-of-input"
                className="mb-1 flex items-center gap-1 text-[10px] uppercase tracking-wider text-muted-foreground"
              >
                <Clock className="h-3 w-3" />
                as_of Date (Time Travel)
              </label>
              <div className="flex gap-1.5">
                <input
                  id="as-of-input"
                  type="date"
                  value={asOf}
                  onChange={(e) => setAsOf(e.target.value)}
                  className="h-9 flex-1 rounded-md border border-input bg-background px-2 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-ring"
                />
                {asOf && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="h-9 px-2 text-[10px]"
                    onClick={() => handlePresetAsOf(null)}
                  >
                    Now
                  </Button>
                )}
              </div>
            </div>

            {/* Optional scope filter */}
            <div className="md:col-span-3">
              <label
                htmlFor="scope-input"
                className="mb-1 block text-[10px] uppercase tracking-wider text-muted-foreground"
              >
                Scope Filter (optional)
              </label>
              <input
                id="scope-input"
                type="text"
                value={scopeInput}
                onChange={(e) => setScopeInput(e.target.value)}
                placeholder="e.g. env=staging"
                className="h-9 w-full rounded-md border border-input bg-background px-2.5 text-xs text-foreground placeholder:text-muted-foreground/60 focus:outline-none focus:ring-1 focus:ring-ring"
              />
            </div>
          </div>

          {/* Scenario quick as_of presets */}
          {activeScenario && activeScenario.as_of_presets.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[10px] uppercase tracking-wider text-muted-foreground">
                Quick Time Travel:
              </span>
              {activeScenario.as_of_presets.map((preset) => {
                const isSelected = (preset.as_of ?? "") === asOf;
                return (
                  <button
                    key={preset.label}
                    type="button"
                    onClick={() => handlePresetAsOf(preset.as_of)}
                    className={cn(
                      "rounded border px-2 py-0.5 text-[11px] transition-colors",
                      isSelected
                        ? "border-[color:var(--status-current)] bg-[color:var(--status-current-bg)] text-[color:var(--status-current)]"
                        : "border-border bg-secondary text-muted-foreground hover:text-foreground"
                    )}
                  >
                    {preset.label}
                    {preset.as_of ? ` (${preset.as_of})` : ""} {"->"} {preset.expected}
                  </button>
                );
              })}
            </div>
          )}

          {/* Question form */}
          <form onSubmit={handleSubmit} className="flex flex-col gap-2 sm:flex-row">
            <input
              type="text"
              aria-label="Playground question"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask a question across all 3 memory systems..."
              className="h-10 flex-1 rounded-md border border-input bg-background px-3 text-xs text-foreground placeholder:text-muted-foreground/70 focus:outline-none focus:ring-1 focus:ring-ring"
            />
            <Button
              type="submit"
              disabled={playgroundMutation.isPending || !question.trim()}
              className="h-10 px-4"
            >
              <Play className="h-3.5 w-3.5" />
              {playgroundMutation.isPending ? "Running..." : "Compare 3 Systems"}
            </Button>
          </form>

          {/* Scenario fact timeline */}
          {activeScenario && (
            <div className="rounded-md border border-border/80 bg-background/60 p-3">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Database className="h-3.5 w-3.5 text-muted-foreground" />
                  <span className="text-[11px] font-semibold text-foreground">
                    Ingested Scenario Facts ({activeScenario.facts.length})
                  </span>
                  <Badge variant="default">
                    {formatCategory(activeScenario.category)}
                  </Badge>
                </div>
                <span className="text-[10px] text-muted-foreground">
                  Superseded / Stale values:{" "}
                  {activeScenario.stale_values.join(", ") || "none"}
                </span>
              </div>
              <p className="mb-2 text-[11px] text-muted-foreground">
                {activeScenario.description}
              </p>
              <ol className="space-y-1.5">
                {activeScenario.facts.map((fact, idx) => (
                  <li
                    key={idx}
                    className="flex flex-wrap items-center gap-2 rounded border border-border/60 bg-card/70 px-2.5 py-1.5 text-[11px]"
                  >
                    <span className="text-[10px] text-muted-foreground">
                      #{idx + 1}
                    </span>
                    <span className="text-[10px] text-muted-foreground">
                      {fact.observed_at.slice(0, 10)}
                    </span>
                    <Badge variant={sourceBadgeVariant(fact.source_type)}>
                      {fact.source} ({fact.source_type})
                    </Badge>
                    <span className="text-foreground">{fact.text}</span>
                  </li>
                ))}
              </ol>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Error banner */}
      {playgroundMutation.isError && (
        <div className="rounded-md border border-[color:var(--status-rejected)] bg-[color:var(--status-rejected-bg)] p-3 text-xs text-[#fca5a5]">
          Failed to run Playground comparison:{" "}
          {playgroundMutation.error instanceof Error
            ? playgroundMutation.error.message
            : "Unknown error"}
        </div>
      )}

      {/* Three side-by-side answer columns */}
      {result && (
        <div className="grid gap-4 lg:grid-cols-3">
          {result.columns.map((col) => (
            <ColumnCard key={col.system} col={col} maxLatency={maxLatency} />
          ))}
        </div>
      )}
    </div>
  );
}
