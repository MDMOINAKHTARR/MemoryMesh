import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { DatabaseZap, Loader2, Play, RotateCcw, Send } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchDemoEvents,
  ingestText,
  resetDemoWorld,
  seedDemoWorld,
  type DemoEvent,
  type MetaResponse,
} from "@/lib/api";
import { useUIStore } from "@/store/uiStore";

interface IngestPanelProps {
  meta: MetaResponse;
}

function parseContextInput(raw: string): Record<string, string> {
  const ctx: Record<string, string> = {};
  for (const part of raw.split(",")) {
    const trimmed = part.trim();
    if (!trimmed) continue;
    const eqIdx = trimmed.indexOf("=");
    if (eqIdx > 0) {
      const key = trimmed.slice(0, eqIdx).trim();
      const val = trimmed.slice(eqIdx + 1).trim();
      if (key && val) ctx[key] = val;
    }
  }
  return ctx;
}

export function IngestPanel({ meta }: IngestPanelProps) {
  const queryClient = useQueryClient();
  const pushToast = useUIStore((s) => s.pushToast);
  const clearLiveState = useUIStore((s) => s.clearLiveState);

  const [text, setText] = useState("");
  const [sourceId, setSourceId] = useState("manual-operator");
  const [sourceType, setSourceType] = useState(meta.source_types[0] ?? "");
  const [observedAt, setObservedAt] = useState("");
  const [contextInput, setContextInput] = useState("");
  const [activePresetIndex, setActivePresetIndex] = useState<number | null>(null);

  const demoEventsQuery = useQuery({
    queryKey: ["demo-events"],
    queryFn: fetchDemoEvents,
  });

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ["graph"] });
    void queryClient.invalidateQueries({ queryKey: ["decisions"] });
    void queryClient.invalidateQueries({ queryKey: ["sources"] });
    void queryClient.invalidateQueries({ queryKey: ["claim-history"] });
    void queryClient.invalidateQueries({ queryKey: ["meta"] });
  };

  const ingestMutation = useMutation({
    mutationFn: ingestText,
    onSuccess: (res) => {
      if (res.warnings.length > 0 && res.decisions.length === 0) {
        pushToast({
          kind: "error",
          title: "No claims extracted",
          description: res.warnings[0],
        });
      }
      invalidateAll();
    },
    onError: (err) => {
      pushToast({
        kind: "error",
        title: "Ingest failed",
        description: err instanceof Error ? err.message : String(err),
      });
    },
    onSettled: () => {
      setActivePresetIndex(null);
    },
  });

  const seedMutation = useMutation({
    mutationFn: seedDemoWorld,
    onSuccess: (res) => {
      pushToast({
        kind: "info",
        title: "Demo world seeded",
        description: `Processed ${res.events_processed} events through /ingest.`,
      });
      invalidateAll();
    },
    onError: (err) => {
      pushToast({
        kind: "error",
        title: "Seed demo failed",
        description: err instanceof Error ? err.message : String(err),
      });
    },
  });

  const resetMutation = useMutation({
    mutationFn: resetDemoWorld,
    onSuccess: () => {
      clearLiveState();
      pushToast({
        kind: "info",
        title: "Memory reset",
        description: "Cleared claims, decisions, queue, and source trust.",
      });
      invalidateAll();
    },
    onError: (err) => {
      pushToast({
        kind: "error",
        title: "Reset failed",
        description: err instanceof Error ? err.message : String(err),
      });
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!text.trim() || !sourceId.trim()) return;
    const context = parseContextInput(contextInput);
    ingestMutation.mutate({
      text: text.trim(),
      source_id: sourceId.trim(),
      source_type: sourceType || meta.source_types[0] || "",
      observed_at: observedAt.trim() || undefined,
      context: Object.keys(context).length > 0 ? context : undefined,
    });
    setText("");
  };

  const handlePresetClick = (ev: DemoEvent) => {
    setActivePresetIndex(ev.index);
    ingestMutation.mutate({
      text: ev.text,
      source_id: ev.source,
      source_type: ev.source_type,
      observed_at: ev.observed_at,
    });
  };

  const priorByType = new Map(
    meta.source_type_priors.map((p) => [p.type, p.prior])
  );
  const busy =
    ingestMutation.isPending || seedMutation.isPending || resetMutation.isPending;

  return (
    <aside
      aria-label="Ingest controls"
      className="flex w-72 shrink-0 flex-col border-r border-border bg-card/80 xl:w-80"
    >
      {/* Demo actions bar */}
      <div className="border-b border-border p-3">
        <div className="mb-2 flex items-center justify-between">
          <span className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
            World Controls
          </span>
          {meta.offline_mode && (
            <span className="rounded border border-border bg-secondary px-1.5 py-0.5 text-[9px] text-muted-foreground">
              FALLBACK MODE
            </span>
          )}
        </div>
        <div className="grid grid-cols-2 gap-2">
          <Button
            type="button"
            size="sm"
            disabled={busy}
            onClick={() => seedMutation.mutate()}
            className="w-full"
          >
            {seedMutation.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <DatabaseZap className="h-3.5 w-3.5" />
            )}
            Seed Demo
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={busy}
            onClick={() => resetMutation.mutate()}
            className="w-full"
          >
            {resetMutation.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <RotateCcw className="h-3.5 w-3.5" />
            )}
            Reset
          </Button>
        </div>
      </div>

      {/* Manual Ingest Form */}
      <form onSubmit={handleSubmit} className="space-y-2.5 border-b border-border p-3">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
          Ingest Claim
        </div>

        <div>
          <label
            htmlFor="ingest-text"
            className="mb-1 block text-[10px] text-muted-foreground"
          >
            Statement
          </label>
          <textarea
            id="ingest-text"
            rows={2}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Enter a factual statement to ingest..."
            className="w-full resize-none rounded border border-input bg-background px-2.5 py-1.5 text-xs text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
          />
        </div>

        <div className="grid grid-cols-2 gap-2">
          <div>
            <label
              htmlFor="ingest-source-id"
              className="mb-1 block text-[10px] text-muted-foreground"
            >
              Source ID
            </label>
            <input
              id="ingest-source-id"
              type="text"
              value={sourceId}
              onChange={(e) => setSourceId(e.target.value)}
              className="w-full rounded border border-input bg-background px-2 py-1 text-xs text-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            />
          </div>
          <div>
            <label
              htmlFor="ingest-source-type"
              className="mb-1 block text-[10px] text-muted-foreground"
            >
              Source Type
            </label>
            <select
              id="ingest-source-type"
              value={sourceType}
              onChange={(e) => setSourceType(e.target.value)}
              className="w-full rounded border border-input bg-background px-2 py-1 text-xs text-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            >
              {meta.source_types.map((st) => {
                const prior = priorByType.get(st);
                return (
                  <option key={st} value={st}>
                    {prior !== undefined ? `${st} (${prior.toFixed(1)})` : st}
                  </option>
                );
              })}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2">
          <div>
            <label
              htmlFor="ingest-observed-at"
              className="mb-1 block text-[10px] text-muted-foreground"
            >
              Observed At (ISO)
            </label>
            <input
              id="ingest-observed-at"
              type="text"
              value={observedAt}
              onChange={(e) => setObservedAt(e.target.value)}
              placeholder="Optional ISO date"
              className="w-full rounded border border-input bg-background px-2 py-1 text-[11px] text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            />
          </div>
          <div>
            <label
              htmlFor="ingest-context"
              className="mb-1 block text-[10px] text-muted-foreground"
            >
              Scope (k=v)
            </label>
            <input
              id="ingest-context"
              type="text"
              value={contextInput}
              onChange={(e) => setContextInput(e.target.value)}
              placeholder="key=value"
              className="w-full rounded border border-input bg-background px-2 py-1 text-[11px] text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            />
          </div>
        </div>

        <Button
          type="submit"
          size="sm"
          disabled={busy || !text.trim() || !sourceId.trim()}
          className="w-full"
        >
          {ingestMutation.isPending && activePresetIndex === null ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Send className="h-3.5 w-3.5" />
          )}
          Ingest via POST /ingest
        </Button>
      </form>

      {/* Preset buttons loaded dynamically from GET /demo/events */}
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden p-3">
        <div className="mb-2 flex items-center justify-between">
          <span className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
            One-Click Event Presets
          </span>
          {demoEventsQuery.data && (
            <span className="text-[10px] text-muted-foreground">
              {demoEventsQuery.data.length} events
            </span>
          )}
        </div>

        <div className="flex-1 space-y-1.5 overflow-y-auto pr-1">
          {demoEventsQuery.isLoading && (
            <>
              <Skeleton className="h-14 w-full" />
              <Skeleton className="h-14 w-full" />
              <Skeleton className="h-14 w-full" />
            </>
          )}

          {demoEventsQuery.isError && (
            <p className="rounded border border-[color:var(--status-rejected)]/40 bg-[color:var(--status-rejected-bg)] p-2 text-[11px] text-[color:var(--status-rejected)]">
              Could not load presets from /demo/events.
            </p>
          )}

          {demoEventsQuery.data?.map((ev) => {
            const isRunning =
              ingestMutation.isPending && activePresetIndex === ev.index;
            return (
              <button
                key={ev.index}
                type="button"
                disabled={busy}
                onClick={() => handlePresetClick(ev)}
                className="group flex w-full flex-col gap-1 rounded-md border border-border bg-background/70 p-2 text-left transition-colors hover:border-[color:var(--status-current)]/60 hover:bg-accent/70 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:opacity-50"
              >
                <div className="flex w-full items-center justify-between gap-1 text-[10px]">
                  <span className="font-semibold text-[color:var(--status-current)]">
                    #{ev.index} {ev.source}
                  </span>
                  <span className="flex items-center gap-1 text-muted-foreground">
                    <span>{ev.observed_at.slice(0, 10)}</span>
                    {isRunning ? (
                      <Loader2 className="h-3 w-3 animate-spin text-[color:var(--status-current)]" />
                    ) : (
                      <Play className="h-3 w-3 opacity-60 group-hover:text-[color:var(--status-current)] group-hover:opacity-100" />
                    )}
                  </span>
                </div>
                <p className="line-clamp-2 text-[11px] leading-snug text-foreground">
                  {ev.text}
                </p>
              </button>
            );
          })}
        </div>
      </div>
    </aside>
  );
}
