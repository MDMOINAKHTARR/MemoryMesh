import { useMemo, useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { CalendarDays, Clock3, History, Search } from "lucide-react";

import { BeliefTimeline } from "@/components/BeliefTimeline";
import { InspectorPanel } from "@/components/InspectorPanel";
import { InspectorDock } from "@/components/InspectorDock";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchDecisions, fetchGraph, queryMemory, type MetaResponse } from "@/lib/api";
import { formatAbsDate, formatAbsDateTime } from "@/lib/format";
import { useUIStore } from "@/store/uiStore";

interface TimeTravelPageProps {
  meta: MetaResponse;
}

export function TimeTravelPage({ meta }: TimeTravelPageProps) {
  const selectedClaimId = useUIStore((s) => s.selectedClaimId);
  const setSelectedClaimId = useUIStore((s) => s.setSelectedClaimId);

  const [fallbackNowMs] = useState<number>(() => Date.now());
  const [playheadOverrideMs, setPlayheadOverrideMs] = useState<number | null>(null);
  const [question, setQuestion] = useState("");
  const [request, setRequest] = useState<{ question: string; asOf: string } | null>(null);

  // Full unfiltered graph so the timeline shows the entire span + playhead
  const fullGraphQuery = useQuery({
    queryKey: ["graph", "all"],
    queryFn: () => fetchGraph(),
  });

  // Compute default playhead to latest valid_from if nodes exist
  const timestamps = useMemo(() => {
    const list = (fullGraphQuery.data?.nodes ?? [])
      .map((n) => new Date(n.valid_from).getTime())
      .filter((t) => !Number.isNaN(t))
      .sort((a, b) => a - b);
    return [...new Set(list)];
  }, [fullGraphQuery.data]);

  const playheadMs =
    playheadOverrideMs ??
    (timestamps.length > 0 ? timestamps[timestamps.length - 1] : fallbackNowMs);

  const asOfIso = useMemo(() => new Date(playheadMs).toISOString(), [playheadMs]);

  const asOfGraphQuery = useQuery({
    queryKey: ["graph", "as_of", asOfIso],
    queryFn: () => fetchGraph(asOfIso),
    enabled: Boolean(selectedClaimId),
  });

  const asOfAnswerQuery = useQuery({
    queryKey: ["query", "as_of", request?.question, request?.asOf],
    queryFn: () =>
      queryMemory({
        q: request!.question,
        as_of: request!.asOf,
      }),
    enabled: request !== null,
  });

  const decisionsQuery = useQuery({
    queryKey: ["decisions", "latest"],
    queryFn: () => fetchDecisions(),
  });

  const selectedClaim =
    asOfGraphQuery.data?.nodes.find((n) => n.id === selectedClaimId) ??
    fullGraphQuery.data?.nodes.find((n) => n.id === selectedClaimId) ??
    null;

  const handleAsk = (e: FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    setRequest({ question: question.trim(), asOf: asOfIso });
  };

  return (
    <div className="inspector-workspace history-workspace">
      <div className="inspector-workspace-main flex min-h-0 min-w-0 flex-col overflow-hidden max-lg:min-h-[600px]">
        {/* Top Time Travel Header + Query Box */}
        <section className="analysis-heading analysis-heading-history border-b border-rule px-4 py-3.5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <span className="section-emblem">
                <History className="h-4 w-4" />
              </span>
              <div>
                <p className="section-purpose">Explore a past date</p>
                <h1 className="page-title">Time Travel</h1>
                <p className="page-subtitle mt-0.5 text-m-2">
                  Move the date marker to see what MemoryMesh knew at that time.
                </p>
              </div>
            </div>
            <div className="history-snapshot">
              <CalendarDays aria-hidden="true" className="h-4 w-4" />
              <label htmlFor="history-date">Snapshot date <span>UTC</span></label>
              <input id="history-date" type="date" className="field" value={asOfIso.slice(0, 10)}
                onChange={(event) => {
                  const endOfDay = Date.parse(`${event.target.value}T23:59:59.999Z`);
                  if (Number.isFinite(endOfDay)) setPlayheadOverrideMs(endOfDay);
                }} />
              <small title="The answer includes facts known by this time"><Clock3 aria-hidden="true" className="h-3 w-3" />{formatAbsDateTime(asOfIso)}</small>
            </div>
          </div>

          <form
            onSubmit={handleAsk}
            className="history-question mt-3 rounded-xl border border-rule bg-surface-raised p-2.5"
          >
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative min-w-[min(100%,240px)] flex-1">
                <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-ink-3" />
                <input
                  type="text"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  aria-label="Question about the selected date"
                  placeholder="Ask a question about the selected date…"
                  className="field border-rule/70 bg-surface pl-8 font-serif"
                />
              </div>
              <Button type="submit" size="sm" className="history-query shrink-0" disabled={!question.trim() || asOfAnswerQuery.isFetching}>
                <Search aria-hidden="true" className="h-3.5 w-3.5" />
                {asOfAnswerQuery.isFetching ? "Looking up…" : "Ask at this date"}
              </Button>
            </div>
            {timestamps.length > 0 && (
              <div className="mt-2 flex flex-wrap items-center gap-1 border-t border-rule/60 px-1 pt-2">
                <span className="mr-1 flex items-center gap-1 font-mono text-m-2 uppercase tracking-[0.1em] text-ink-3">
                  <History className="h-3 w-3" />
                  Jump to
                </span>
                {timestamps.slice(0, 4).map((ts, idx) => (
                  <button
                    key={ts}
                    type="button"
                    onClick={() => setPlayheadOverrideMs(ts + 1000)}
                    title={formatAbsDate(new Date(ts).toISOString())}
                    className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-rule bg-surface-raised px-2 py-1 font-mono text-m-2 tabular-nums text-ink-2 transition-colors hover:border-ink hover:text-ink"
                  >
                    T{idx + 1}
                    <span className="hidden text-ink-3 sm:inline">
                      {formatAbsDate(new Date(ts).toISOString())}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </form>

          {/* Answer as of playhead */}
           {asOfAnswerQuery.data && request && (
            <div className="history-answer mt-3 rounded-lg border border-rule border-l-2 border-l-status-current bg-surface-raised px-3.5 py-2.5">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <span className="eyebrow text-status-current">
                  Answer as of {formatAbsDateTime(request.asOf)}
                </span>
                <span className="font-mono text-m-2 tabular-nums text-ink-3">
                  {asOfAnswerQuery.data.supporting_claims[0]
                    ? `confidence ${asOfAnswerQuery.data.supporting_claims[0].effective_confidence.toFixed(2)} · `
                    : ""}
                  {asOfAnswerQuery.data.supporting_claims.length} supporting
                </span>
              </div>
              <p className="claim-prose mt-1 text-m1 font-semibold text-ink">
                {asOfAnswerQuery.data.answer}
              </p>
            </div>
          )}
        </section>

        {/* Timeline with Draggable Playhead */}
        {fullGraphQuery.isLoading ? (
          <div className="flex-1 space-y-3 p-6">
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-24 w-full" />
          </div>
        ) : (
          <BeliefTimeline
            nodes={fullGraphQuery.data?.nodes ?? []}
            edges={fullGraphQuery.data?.edges ?? []}
            meta={meta}
            selectedClaimId={selectedClaimId}
            onSelectClaim={setSelectedClaimId}
            playheadMs={playheadMs}
            onPlayheadChange={setPlayheadOverrideMs}
          />
        )}
      </div>

      <InspectorDock>
        <InspectorPanel
          meta={meta}
          latestDecision={decisionsQuery.data?.[0] ?? null}
          decisions={decisionsQuery.data}
          claims={fullGraphQuery.data?.nodes}
          selectedClaim={selectedClaim}
        />
      </InspectorDock>
    </div>
  );
}
