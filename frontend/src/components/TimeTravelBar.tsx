import { useMemo, useState, type FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Clock, Loader2, RotateCcw, Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  fetchGraph,
  queryMemory,
  type MetaResponse,
  type QueryResponse,
} from "@/lib/api";
import { useUIStore } from "@/store/uiStore";

interface TimeTravelBarProps {
  meta: MetaResponse;
}

export function TimeTravelBar({ meta }: TimeTravelBarProps) {
  const asOf = useUIStore((s) => s.asOf);
  const setAsOf = useUIStore((s) => s.setAsOf);
  const pushToast = useUIStore((s) => s.pushToast);

  const [question, setQuestion] = useState("");
  const [queryResult, setQueryResult] = useState<QueryResponse | null>(null);

  // Full unfiltered graph provides the true min..max observed_at span dynamically.
  const fullGraphQuery = useQuery({
    queryKey: ["graph", null],
    queryFn: () => fetchGraph(null),
  });

  const timelineRange = useMemo(() => {
    const nodes = fullGraphQuery.data?.nodes ?? [];
    if (nodes.length === 0) return null;
    const timestamps = nodes
      .map((n) => Date.parse(n.observed_at))
      .filter((ms) => !Number.isNaN(ms))
      .sort((a, b) => a - b);
    if (timestamps.length === 0) return null;
    const minMs = timestamps[0];
    const maxMs = Math.max(timestamps[timestamps.length - 1], minMs + 86_400_000);
    return { minMs, maxMs };
  }, [fullGraphQuery.data?.nodes]);

  const askMutation = useMutation({
    mutationFn: queryMemory,
    onSuccess: (res) => {
      setQueryResult(res);
    },
    onError: (err) => {
      pushToast({
        kind: "error",
        title: "Query failed",
        description: err instanceof Error ? err.message : String(err),
      });
    },
  });

  const currentSliderMs = useMemo(() => {
    if (!timelineRange) return 0;
    if (!asOf) return timelineRange.maxMs;
    const parsed = Date.parse(asOf);
    if (Number.isNaN(parsed)) return timelineRange.maxMs;
    return Math.max(timelineRange.minMs, Math.min(timelineRange.maxMs, parsed));
  }, [asOf, timelineRange]);

  const handleSliderChange = (rawMs: number) => {
    if (!timelineRange) return;
    if (rawMs >= timelineRange.maxMs) {
      setAsOf(null);
      return;
    }
    const isoDate = new Date(rawMs).toISOString().slice(0, 10);
    setAsOf(isoDate);
  };

  const handleAsk = (e: FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    askMutation.mutate({
      q: question.trim(),
      as_of: asOf,
    });
  };

  const formatDate = (ms: number) => new Date(ms).toISOString().slice(0, 10);

  return (
    <section
      aria-label="Time travel slider and quick ask"
      className="shrink-0 border-t border-border bg-card/90 px-4 py-2.5"
    >
      <div className="flex flex-wrap items-center gap-3">
        {/* Slider section */}
        <div className="flex min-w-[260px] flex-1 items-center gap-2.5">
          <Clock className="h-4 w-4 shrink-0 text-[color:var(--status-current)]" />
          <div className="min-w-0 flex-1">
            <div className="mb-1 flex items-center justify-between text-[10px]">
              <span className="font-semibold uppercase tracking-wider text-muted-foreground">
                Time Travel
              </span>
              <span
                data-testid="time-travel-date"
                className="rounded border border-border bg-background px-1.5 py-0.5 font-semibold text-foreground"
              >
                {asOf ? `as_of ${asOf}` : "NOW (Live)"}
              </span>
            </div>
            {timelineRange ? (
              <div className="flex items-center gap-2">
                <span className="text-[9px] text-muted-foreground">
                  {formatDate(timelineRange.minMs)}
                </span>
                <input
                  type="range"
                  aria-label="Time travel date slider"
                  min={timelineRange.minMs}
                  max={timelineRange.maxMs}
                  step={86_400_000}
                  value={currentSliderMs}
                  onChange={(e) => handleSliderChange(Number(e.target.value))}
                  className="h-1.5 flex-1 cursor-pointer accent-[color:var(--status-current)]"
                />
                <span className="text-[9px] text-muted-foreground">
                  {formatDate(timelineRange.maxMs)}
                </span>
              </div>
            ) : (
              <p className="text-[10px] text-muted-foreground">
                Ingest or seed claims to enable timeline scrubbing.
              </p>
            )}
          </div>
          {asOf && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => setAsOf(null)}
            >
              <RotateCcw className="h-3 w-3" />
              Back to now
            </Button>
          )}
        </div>

        {/* Quick Ask box sharing the exact same as_of */}
        <form
          onSubmit={handleAsk}
          className="flex min-w-[260px] flex-1 items-center gap-2"
        >
          <input
            type="text"
            aria-label="Quick ask memory query"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder={
              asOf
                ? `Ask memory as of ${asOf}...`
                : "Quick ask memory (runs GET /query)..."
            }
            className="h-8 flex-1 rounded border border-input bg-background px-2.5 text-xs text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
          />
          <Button
            type="submit"
            size="sm"
            disabled={askMutation.isPending || !question.trim()}
          >
            {askMutation.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Search className="h-3.5 w-3.5" />
            )}
            Ask
          </Button>
        </form>
      </div>

      {/* Inline grounded query answer */}
      {queryResult && (
        <div
          data-testid="time-travel-answer"
          className="mt-2 flex flex-wrap items-start justify-between gap-2 rounded border border-border bg-background/80 px-3 py-2 text-[11px]"
        >
          <div className="min-w-0 flex-1 space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[9px] font-semibold uppercase tracking-wider text-[color:var(--status-current)]">
                Answer ({queryResult.as_of ? `as_of ${queryResult.as_of}` : "now"})
              </span>
              <span className="text-[9px] text-muted-foreground">
                {queryResult.supporting_claims.length} supporting claims
              </span>
              {queryResult.open_conflicts.length > 0 && (
                <span className="rounded border border-[color:var(--status-quarantined)]/50 bg-[color:var(--status-quarantined-bg)] px-1.5 py-0.5 text-[9px] text-[color:var(--status-quarantined)]">
                  {queryResult.open_conflicts.length} open conflict(s)
                </span>
              )}
            </div>
            <p className="text-foreground">{queryResult.answer}</p>
            {queryResult.supporting_claims.length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-0.5">
                {queryResult.supporting_claims.slice(0, 4).map((c) => {
                  const color = meta.status_colors[c.status] ?? "#64748b";
                  return (
                    <span
                      key={c.id}
                      style={{ borderColor: `${color}55` }}
                      className="rounded border bg-card px-1.5 py-0.5 text-[9px] text-secondary-foreground"
                    >
                      {c.subject} {c.predicate}={c.object} (
                      {Math.round(c.effective_confidence * 100)}%)
                    </span>
                  );
                })}
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={() => setQueryResult(null)}
            className="text-[10px] text-muted-foreground hover:text-foreground"
          >
            Dismiss
          </button>
        </div>
      )}
    </section>
  );
}
