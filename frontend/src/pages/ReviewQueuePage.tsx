import { useCallback, useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GitCompareArrows, Inbox, Keyboard, Lightbulb } from "lucide-react";

import { ScoreMarginBar } from "@/components/ScoreMarginBar";
import { InspectorDetails } from "@/components/InspectorPanel";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  IS_HOSTED_DEMO,
  fetchReviewQueue,
  resolveReviewItem,
  type MetaResponse,
  type ResolveReviewResponse,
  type ReviewDetail,
} from "@/lib/api";
import { formatAbsDate } from "@/lib/format";
import { cn, revealDetailOnMobile } from "@/lib/utils";
import { decisionCopy, reviewCopy, trustChangeCopy } from "@/lib/decisionCopy";
import { useUIStore } from "@/store/uiStore";

interface ReviewQueuePageProps {
  meta: MetaResponse;
}

/** Compute word-level diff tokens between oldText and newText. */
function diffWords(oldText: string, newText: string): {
  oldTokens: { text: string; changed: boolean }[];
  newTokens: { text: string; changed: boolean }[];
} {
  const oldArr = oldText.split(/\s+/).filter(Boolean);
  const newArr = newText.split(/\s+/).filter(Boolean);
  const oldSet = new Set(oldArr.map((w) => w.toLowerCase()));
  const newSet = new Set(newArr.map((w) => w.toLowerCase()));

  return {
    oldTokens: oldArr.map((w) => ({
      text: w,
      changed: !newSet.has(w.toLowerCase()),
    })),
    newTokens: newArr.map((w) => ({
      text: w,
      changed: !oldSet.has(w.toLowerCase()),
    })),
  };
}

export function ReviewQueuePage({ meta }: ReviewQueuePageProps) {
  const queryClient = useQueryClient();
  const pushToast = useUIStore((s) => s.pushToast);
  const focusedReviewId = useUIStore((s) => s.focusedReviewId);

  const [statusTab, setStatusTab] = useState<"OPEN" | "RESOLVED">("OPEN");
  const [selectedId, setSelectedId] = useState<string | null>(focusedReviewId);
  const [lastTrustDelta, setLastTrustDelta] =
    useState<ResolveReviewResponse | null>(null);

  const reviewQuery = useQuery({
    queryKey: ["review"],
    queryFn: fetchReviewQueue,
  });

  const items: ReviewDetail[] = useMemo(
    () => (reviewQuery.data ?? []).filter((it) => it.status === statusTab),
    [reviewQuery.data, statusTab]
  );

  const effectiveSelectedId = selectedId ?? focusedReviewId;

  const activeIndex = useMemo(() => {
    if (items.length === 0) return -1;
    const idx = items.findIndex((it) => it.id === effectiveSelectedId);
    return idx >= 0 ? idx : 0;
  }, [effectiveSelectedId, items]);

  const activeItem = activeIndex >= 0 ? items[activeIndex] : null;

  const resolveMutation = useMutation({
    mutationFn: ({
      reviewId,
      resolution,
    }: {
      reviewId: string;
      resolution: string;
    }) => resolveReviewItem(reviewId, resolution),
    onSuccess: (res) => {
      setLastTrustDelta(res);
      pushToast({
        kind: "info",
        title: `Resolved (${meta.review_resolutions[res.resolution] ?? res.resolution})`,
        description: decisionCopy(res.decision).description,
      });
      void queryClient.invalidateQueries({ queryKey: ["review"] });
      void queryClient.invalidateQueries({ queryKey: ["graph"] });
      void queryClient.invalidateQueries({ queryKey: ["decisions"] });
      void queryClient.invalidateQueries({ queryKey: ["sources"] });
    },
    onError: (err) => {
      pushToast({
        kind: "error",
        title: "Resolution failed",
        description: err instanceof Error ? err.message : String(err),
      });
    },
  });

  const triggerResolution = useCallback(
    (resolution: string) => {
      if (IS_HOSTED_DEMO || !activeItem || activeItem.status !== "OPEN" || resolveMutation.isPending) {
        return;
      }
      resolveMutation.mutate({ reviewId: activeItem.id, resolution });
    },
    [activeItem, resolveMutation]
  );

  // Keyboard shortcuts: J/K move, A approve_new, X keep_old, C coexist, Z dismiss
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT")
      ) {
        return;
      }
      const key = e.key.toLowerCase();
      if (key === "j" && items.length > 0) {
        e.preventDefault();
        const next = items[Math.min(items.length - 1, activeIndex + 1)];
        if (next) setSelectedId(next.id);
      } else if (key === "k" && items.length > 0) {
        e.preventDefault();
        const prev = items[Math.max(0, activeIndex - 1)];
        if (prev) setSelectedId(prev.id);
      } else if (key === "a") {
        e.preventDefault();
        triggerResolution("approve_new");
      } else if (key === "x") {
        e.preventDefault();
        triggerResolution("keep_old");
      } else if (key === "c") {
        e.preventDefault();
        triggerResolution("coexist");
      } else if (key === "z") {
        e.preventDefault();
        triggerResolution("dismiss");
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeIndex, items, triggerResolution]);

  const wordDiff = useMemo(() => {
    if (!activeItem?.old_claim || !activeItem?.new_claim) return null;
    return diffWords(activeItem.old_claim.raw_text, activeItem.new_claim.raw_text);
  }, [activeItem]);

  return (
    <div className="workbench-split workbench-review grid min-h-0 flex-1 grid-cols-12 overflow-hidden max-lg:overflow-y-auto">
      {/* Left 4-col Queue List */}
      <aside className="workbench-panel workbench-directory col-span-12 flex min-h-0 flex-col lg:col-span-4">
        <div className="analysis-heading analysis-heading-review border-b border-rule px-4 py-3.5">
          <div className="flex flex-col items-start gap-3">
            <div className="flex items-center gap-2.5">
              <span className="flex h-9 w-9 items-center justify-center rounded-[6px] border border-status-quarantined/60 bg-status-quarantined-soft text-ink">
                <Inbox className="h-4 w-4" />
              </span>
              <div>
                <p className="section-purpose">Human review</p>
                <h1 className="page-title">Review queue</h1>
                <p className="mt-0.5 font-mono text-m-2 text-ink-3">
                  {items.length} {statusTab === "OPEN" ? "awaiting review" : "resolved"}
                </p>
              </div>
            </div>
            <div className="inline-flex items-center gap-0.5 rounded-full border border-rule bg-surface p-0.5">
              {(["OPEN", "RESOLVED"] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  aria-pressed={statusTab === tab}
                  onClick={() => setStatusTab(tab)}
                  className={cn(
                    "h-6 cursor-pointer rounded-full px-2.5 font-mono text-m-2 uppercase tracking-[0.06em] transition-colors",
                    statusTab === tab
                      ? "bg-spine font-semibold text-cream"
                      : "text-ink-2 hover:text-ink"
                  )}
                >
                  {tab}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto">
          {reviewQuery.isLoading ? (
            <div className="space-y-2 p-4">
              <Skeleton className="h-14 w-full" />
              <Skeleton className="h-14 w-full" />
            </div>
          ) : items.length === 0 ? (
            <div className="grain-soft p-6">
              <div className="card-paper p-5 text-center">
                <GitCompareArrows className="mx-auto h-6 w-6 text-ink-3" />
                <p className="mt-2 font-serif text-m0 font-semibold text-ink">
                  {statusTab === "OPEN" ? "Queue is clear" : "Nothing resolved yet"}
                </p>
                <p className="mt-1 text-m-1 leading-snug text-ink-2">
                  {statusTab === "OPEN"
                    ? "Claims held for review will appear here."
                    : "Completed reviews appear here with their decisions."}
                </p>
              </div>
            </div>
          ) : (
            items.map((item) => {
              const selected = activeItem?.id === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  aria-pressed={selected}
                  onClick={() => {
                    setSelectedId(item.id);
                    revealDetailOnMobile("review-detail");
                  }}
                  className={cn(
                    "review-list-item block cursor-pointer border-l-2 px-3 py-3 text-left transition-colors duration-150",
                    selected
                      ? "border-l-status-quarantined bg-status-quarantined-soft/50"
                      : "border-l-transparent hover:bg-ground/60"
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="rounded-full bg-status-quarantined px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-[0.06em] text-ink">
                      {meta.review_kind_labels[item.kind] ?? item.kind}
                    </span>
                  </div>
                  <div className="mt-1.5 font-serif text-m-1 font-semibold text-ink">
                    {item.new_claim
                      ? `${item.new_claim.subject} · ${item.new_claim.predicate.replaceAll("_", " ")}`
                      : item.old_claim
                         ? `${item.old_claim.subject} · ${item.old_claim.predicate.replaceAll("_", " ")}`
                        : item.conflict_type}
                  </div>
                   <p className="mt-1 text-m-2 text-ink-2">
                     {reviewCopy(item)}
                  </p>
                </button>
              );
            })
          )}
        </div>

        {/* Keyboard legend */}
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 border-t border-rule bg-surface-raised/80 px-4 py-2 font-mono text-m-2 text-ink-3">
          <Keyboard className="h-3 w-3" />
          <span className="flex items-center gap-1"><kbd>J</kbd><kbd>K</kbd> move</span>
          <span className="flex items-center gap-1"><kbd>A</kbd> approve</span>
          <span className="flex items-center gap-1"><kbd>X</kbd> keep old</span>
          <span className="flex items-center gap-1"><kbd>C</kbd> coexist</span>
          <span className="flex items-center gap-1"><kbd>Z</kbd> dismiss</span>
        </div>
      </aside>

      {/* Right 8-col Exhibits & Resolution Pane */}
      <section id="review-detail" tabIndex={-1} aria-label="Review details" className="workbench-panel workbench-detail col-span-12 min-h-0 overflow-y-auto p-4 sm:p-6 lg:col-span-8">
        {!activeItem ? (
          <div className="grain-soft flex h-full items-center justify-center">
            <div className="card-paper max-w-sm p-7 text-center">
              <GitCompareArrows className="mx-auto h-7 w-7 text-ink-3" />
              <p className="mt-3 font-serif text-m1 font-semibold text-ink">
                Choose a claim to review
              </p>
              <p className="mt-1 text-m-1 leading-relaxed text-ink-2">
                 Select an item from the queue to compare the claims and record a decision.
              </p>
            </div>
          </div>
        ) : (
          <div className="space-y-5">
            {/* Header + Margin Note */}
            <div className="card-paper p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="rounded-full bg-status-quarantined px-2 py-1 font-mono text-[9px] font-bold uppercase tracking-[0.08em] text-ink">
                    {meta.review_kind_labels[activeItem.kind] ?? activeItem.kind}
                  </span>
                </div>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-status-quarantined/50 bg-status-quarantined-soft px-2.5 py-1 font-mono text-m-2 text-ink-2">
                  <Lightbulb className="h-3 w-3 text-ink-2" />
                  Suggested ·{" "}
                  <strong className="text-ink">
                    {meta.review_resolutions[activeItem.suggested_action] ??
                      activeItem.suggested_action}
                  </strong>
                </span>
              </div>
               <p className="mt-3 text-m0 leading-relaxed text-ink">
                 {reviewCopy(activeItem)}
               </p>
               <div className="mt-3 rounded-lg border border-rule">
                 <InspectorDetails label="Technical review details">
                   <p>{activeItem.reason}</p>
                 <ScoreMarginBar
                  margin={activeItem.margin}
                  scoreNew={activeItem.score_new}
                  scoreOld={activeItem.score_old}
                  meta={meta}
                 />
                   <p className="break-words font-mono text-m-2">{activeItem.id} · {activeItem.decision_id}</p>
                 </InspectorDetails>
              </div>
            </div>

            {/* Exhibit A (Old) vs Exhibit B (New) with Word-Level Diff */}
            <div className="grid grid-cols-12 gap-4">
              <div className="card-paper col-span-12 p-4 md:col-span-6">
                <div className="flex items-center justify-between gap-2 border-b border-rule/70 pb-2">
                  <span className="flex items-center gap-1.5 font-mono text-m-2 uppercase tracking-[0.08em] text-ink-2">
                    <span className="flex h-4 w-4 items-center justify-center rounded-[3px] border border-rule bg-surface-alt text-[9px] font-bold">
                      A
                    </span>
                    Existing belief
                  </span>
                  {activeItem.old_claim && (
                    <span className="font-mono text-m-2 text-ink-3">
                      since {formatAbsDate(activeItem.old_claim.valid_from)}
                    </span>
                  )}
                </div>
                {activeItem.old_claim ? (
                  <div className="mt-3 space-y-2">
                    <div className="font-mono text-m-2 text-ink-3">
                      {activeItem.old_claim.subject} · {activeItem.old_claim.predicate}
                    </div>
                    <div className="font-serif text-m1 font-semibold text-ink">
                      {activeItem.old_claim.object}
                    </div>
                    <p className="font-serif text-m-1 leading-relaxed text-ink-2">
                      {wordDiff
                        ? wordDiff.oldTokens.map((tok, i) => (
                            <span
                              key={i}
                              className={cn(
                                "mr-1 inline-block",
                                tok.changed &&
                                  "rounded-[2px] border-b border-status-rejected bg-status-rejected-soft px-0.5 text-status-rejected"
                              )}
                            >
                              {tok.text}
                            </span>
                          ))
                        : activeItem.old_claim.raw_text}
                    </p>
                    <div className="flex items-center justify-between border-t border-rule/60 pt-2 font-mono text-m-2 tabular-nums text-ink-3">
                      <span>
                        {activeItem.old_claim.source_name} · {activeItem.old_claim.source_type}
                      </span>
                      <span className="text-ink-2">
                        trust {activeItem.old_claim.source_trust.toFixed(2)}
                      </span>
                    </div>
                  </div>
                ) : (
                  <p className="mt-3 font-serif text-m-1 italic text-ink-2">
                    No competing existing claim.
                  </p>
                )}
              </div>

              <div className="card-paper card-tint-quarantine col-span-12 p-4 md:col-span-6">
                <div className="flex items-center justify-between gap-2 border-b border-spine/15 pb-2">
                  <span className="flex items-center gap-1.5 font-mono text-m-2 uppercase tracking-[0.08em] text-ink-2">
                    <span className="flex h-4 w-4 items-center justify-center rounded-[3px] bg-status-quarantined text-[9px] font-bold text-ink">
                      B
                    </span>
                    Incoming claim
                  </span>
                  {activeItem.new_claim && (
                    <span className="font-mono text-m-2 text-ink-3">
                      observed {formatAbsDate(activeItem.new_claim.observed_at)}
                    </span>
                  )}
                </div>
                {activeItem.new_claim ? (
                  <div className="mt-3 space-y-2">
                    <div className="font-mono text-m-2 text-ink-3">
                      {activeItem.new_claim.subject} · {activeItem.new_claim.predicate}
                    </div>
                    <div className="quarantine-highlight inline-block font-serif text-m1 font-semibold text-ink">
                      {activeItem.new_claim.object}
                    </div>
                    <p className="font-serif text-m-1 leading-relaxed text-ink-2">
                      {wordDiff
                        ? wordDiff.newTokens.map((tok, i) => (
                            <span
                              key={i}
                              className={cn(
                                "mr-1 inline-block",
                                tok.changed &&
                                  "rounded-[2px] bg-status-quarantined px-0.5 text-ink"
                              )}
                            >
                              {tok.text}
                            </span>
                          ))
                        : activeItem.new_claim.raw_text}
                    </p>
                    <div className="flex items-center justify-between border-t border-spine/15 pt-2 font-mono text-m-2 tabular-nums text-ink-3">
                      <span>
                        {activeItem.new_claim.source_name} · {activeItem.new_claim.source_type}
                      </span>
                      <span className="text-ink-2">
                        trust {activeItem.new_claim.source_trust.toFixed(2)}
                      </span>
                    </div>
                  </div>
                ) : (
                  <p className="mt-3 font-serif text-m-1 italic text-ink-2">
                    No incoming claim attached.
                  </p>
                )}
              </div>
            </div>

            {/* Resolution Actions */}
            {activeItem.status === "OPEN" ? (
              <div className="card-paper p-4">
                <div className="mb-2.5 flex items-center justify-between">
                  <span className="eyebrow text-ink-2">Record a decision</span>
                  <span className="font-mono text-m-2 text-ink-3">
                    {IS_HOSTED_DEMO ? "Read-only sample" : resolveMutation.isPending ? "Applying…" : "Click or press a key"}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    variant="lime"
                    disabled={IS_HOSTED_DEMO || resolveMutation.isPending}
                    onClick={() => triggerResolution("approve_new")}
                  >
                    <kbd className="border-spine/25 bg-white/25 text-spine">A</kbd>
                    Approve New
                  </Button>
                  <Button
                    variant="destructive"
                    disabled={IS_HOSTED_DEMO || resolveMutation.isPending}
                    onClick={() => triggerResolution("keep_old")}
                  >
                    <kbd className="border-white/25 bg-white/15 text-surface-raised">X</kbd>
                    Keep Old
                  </Button>
                  <Button
                    variant="secondary"
                    disabled={IS_HOSTED_DEMO || resolveMutation.isPending}
                    onClick={() => triggerResolution("coexist")}
                  >
                    <kbd>C</kbd>
                    Coexist
                  </Button>
                  <Button
                    variant="outline"
                    disabled={IS_HOSTED_DEMO || resolveMutation.isPending}
                    onClick={() => triggerResolution("dismiss")}
                  >
                    <kbd>Z</kbd>
                    Dismiss
                  </Button>
                </div>
              </div>
            ) : (
              <div className="card-paper card-tint-current p-4 font-mono text-m-1 text-ink-2">
                Resolved as{" "}
                <strong className="text-ink">
                  {activeItem.resolution ?? "resolved"}
                </strong>
                {activeItem.resolved_at
                  ? ` on ${formatAbsDate(activeItem.resolved_at)}`
                  : ""}
              </div>
            )}

            <p className="flex items-center gap-1.5 px-1 font-mono text-m-2 text-ink-3">
              <span className="h-1 w-1 rounded-full bg-status-current" />
              Decisions stay in the log and update the source’s trust score.
            </p>

            {/* Post-Resolution Trust Delta */}
            {lastTrustDelta?.trust_event && (
              <div className="card-paper card-tint-current p-4">
                <div className="eyebrow text-status-current">
                   Source trust updated
                </div>
                 <p className="mt-1.5 text-m-1 text-ink">
                   {trustChangeCopy(lastTrustDelta.trust_event.source_id, lastTrustDelta.trust_event.trust_before, lastTrustDelta.trust_event.trust_after)}
                 </p>
                 <div className="mt-2 rounded-md border border-rule">
                   <InspectorDetails label="Trust calculation">
                     <p className="font-mono text-m-2 tabular-nums">
                       Trust {lastTrustDelta.trust_event.trust_before.toFixed(3)} → {lastTrustDelta.trust_event.trust_after.toFixed(3)}
                       {" · α "}{lastTrustDelta.trust_event.alpha_before.toFixed(1)} → {lastTrustDelta.trust_event.alpha_after.toFixed(1)}
                       {" · β "}{lastTrustDelta.trust_event.beta_before.toFixed(1)} → {lastTrustDelta.trust_event.beta_after.toFixed(1)}
                     </p>
                   </InspectorDetails>
                </div>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
