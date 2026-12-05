import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Check,
  GitFork,
  Inbox,
  Loader2,
  ShieldAlert,
  X,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchReviewQueue,
  resolveReviewItem,
  type GraphNode,
  type MetaResponse,
  type ReviewDetail,
} from "@/lib/api";
import { useUIStore } from "@/store/uiStore";

interface ReviewQueuePageProps {
  meta: MetaResponse;
}

function ClaimSideCard({
  heading,
  claim,
  meta,
}: {
  heading: string;
  claim: GraphNode | null | undefined;
  meta: MetaResponse;
}) {
  if (!claim) {
    return (
      <div className="rounded border border-dashed border-border bg-background/40 p-3 text-[11px] text-muted-foreground">
        {heading}: unavailable
      </div>
    );
  }
  const statusColor = meta.status_colors[claim.status] ?? "#64748b";
  const statusLabel = meta.status_labels[claim.status] ?? claim.status;

  return (
    <div
      style={{ borderColor: `${statusColor}55` }}
      className="space-y-1.5 rounded border bg-background/70 p-3 text-xs"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
          {heading}
        </span>
        <span
          style={{
            color: statusColor,
            borderColor: `${statusColor}66`,
            backgroundColor: `${statusColor}1c`,
          }}
          className="rounded border px-1.5 py-0.5 text-[9px] font-semibold uppercase"
        >
          {statusLabel}
        </span>
      </div>
      <div className="text-[10px] uppercase text-muted-foreground">
        {claim.subject}
      </div>
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-[11px] text-secondary-foreground">
          {claim.predicate}
        </span>
        <span className="text-sm font-bold text-foreground">{claim.object}</span>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-1.5 text-[10px] text-muted-foreground">
        <span>
          source: <strong className="text-foreground">{claim.source_name}</strong> (
          {claim.source_type})
        </span>
        <span>
          trust <strong className="text-foreground">{claim.source_trust.toFixed(2)}</strong>
        </span>
        <span>
          conf{" "}
          <strong className="text-foreground">
            {claim.effective_confidence.toFixed(2)}
          </strong>
        </span>
      </div>
      <p className="rounded bg-card p-1.5 text-[10px] italic text-secondary-foreground">
        &ldquo;{claim.raw_text}&rdquo;
      </p>
    </div>
  );
}

export function ReviewQueuePage({ meta }: ReviewQueuePageProps) {
  const queryClient = useQueryClient();
  const focusedReviewId = useUIStore((s) => s.focusedReviewId);
  const pushToast = useUIStore((s) => s.pushToast);
  const setActivePage = useUIStore((s) => s.setActivePage);

  const [pendingKey, setPendingKey] = useState<string | null>(null);

  const reviewQuery = useQuery({
    queryKey: ["review"],
    queryFn: fetchReviewQueue,
  });

  const resolveMutation = useMutation({
    mutationFn: ({ id, resolution }: { id: string; resolution: string }) =>
      resolveReviewItem(id, resolution),
    onSuccess: (res) => {
      const trustDesc = res.trust_event
        ? `${res.trust_event.source_id} trust: ${res.trust_event.trust_before.toFixed(2)} -> ${res.trust_event.trust_after.toFixed(2)}`
        : res.decision.reason;
      pushToast({
        kind: "info",
        title: `Resolved (${meta.review_resolutions[res.resolution] ?? res.resolution})`,
        description: trustDesc,
      });
      void queryClient.invalidateQueries({ queryKey: ["review"] });
      void queryClient.invalidateQueries({ queryKey: ["graph"] });
      void queryClient.invalidateQueries({ queryKey: ["decisions"] });
      void queryClient.invalidateQueries({ queryKey: ["sources"] });
      void queryClient.invalidateQueries({ queryKey: ["confidence-curve"] });
    },
    onError: (err) => {
      pushToast({
        kind: "error",
        title: "Resolution failed",
        description: err instanceof Error ? err.message : String(err),
      });
    },
    onSettled: () => {
      setPendingKey(null);
    },
  });

  const handleResolve = (item: ReviewDetail, resolution: string) => {
    setPendingKey(`${item.id}:${resolution}`);
    resolveMutation.mutate({ id: item.id, resolution });
  };

  const resolutionKeys = meta.review_resolution_keys;

  return (
    <div className="flex h-full flex-col gap-4 overflow-y-auto p-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border bg-card/90 p-3.5">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
            <Inbox className="h-4 w-4 text-[color:var(--status-current)]" />
            <span>Human Review Queue</span>
            {reviewQuery.data && (
              <span className="rounded bg-secondary px-1.5 py-0.5 text-[10px] text-muted-foreground">
                {reviewQuery.data.length} open
              </span>
            )}
          </div>
          <p className="mt-1 text-[11px] text-muted-foreground">
            Resolve quarantined conflicts, poison suspects, and dependency rechecks. Every decision logs human provenance and updates Beta source trust.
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

      {reviewQuery.isLoading && (
        <div className="space-y-3">
          <Skeleton className="h-52 w-full" />
          <Skeleton className="h-52 w-full" />
        </div>
      )}

      {!reviewQuery.isLoading &&
        (!reviewQuery.data || reviewQuery.data.length === 0) && (
          <div className="flex flex-1 flex-col items-center justify-center rounded-md border border-border bg-card/70 p-10 text-center">
            <ShieldAlert className="h-7 w-7 text-[color:var(--status-current)]" />
            <p className="mt-2 text-xs font-semibold text-foreground">
              Review Queue Clear
            </p>
            <p className="mt-1 max-w-md text-[11px] text-muted-foreground">
              No quarantined conflicts, poison attempts, or dependency rechecks are waiting for human review.
            </p>
          </div>
        )}

      <AnimatePresence mode="popLayout">
        {reviewQuery.data?.map((item) => {
          const kindColor = meta.review_kind_colors[item.kind] ?? "#f59e0b";
          const kindLabel = meta.review_kind_labels[item.kind] ?? item.kind;
          const isFocused = focusedReviewId === item.id;
          const isRecheck = item.kind === meta.review_kinds[1];

          return (
            <motion.article
              key={item.id}
              layout
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, x: 48, scale: 0.96 }}
              transition={{ duration: 0.3 }}
              data-testid={`review-card-${item.id}`}
              style={{
                borderColor: isFocused ? kindColor : `${kindColor}66`,
              }}
              className="space-y-3 rounded-md border bg-card/95 p-4"
            >
              {/* Card header */}
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    style={{
                      color: kindColor,
                      borderColor: `${kindColor}66`,
                      backgroundColor: `${kindColor}1c`,
                    }}
                    className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider"
                  >
                    <AlertTriangle className="h-3 w-3" />
                    {kindLabel}
                  </span>
                  <span className="rounded border border-border bg-secondary px-2 py-0.5 text-[10px] text-secondary-foreground">
                    Suggested: {meta.action_labels[item.suggested_action] ?? meta.review_resolutions[item.suggested_action] ?? item.suggested_action}
                  </span>
                  <span className="text-[10px] text-muted-foreground">
                    {item.id}
                  </span>
                </div>

                <div className="flex items-center gap-3 text-[11px] text-muted-foreground">
                  <span>
                    new:{" "}
                    <strong className="text-foreground">
                      {item.score_new !== null && item.score_new !== undefined
                        ? item.score_new.toFixed(2)
                        : "n/a"}
                    </strong>
                  </span>
                  <span>
                    old:{" "}
                    <strong className="text-foreground">
                      {item.score_old !== null && item.score_old !== undefined
                        ? item.score_old.toFixed(2)
                        : "n/a"}
                    </strong>
                  </span>
                  <span>
                    margin:{" "}
                    <strong style={{ color: kindColor }}>
                      {item.margin !== null && item.margin !== undefined
                        ? `${item.margin >= 0 ? "+" : ""}${item.margin.toFixed(2)}`
                        : "n/a"}
                    </strong>
                  </span>
                </div>
              </div>

              {/* Written engine reason */}
              <div className="rounded border border-border bg-background/70 p-2.5 text-xs leading-relaxed text-foreground">
                {item.reason}
              </div>

              {/* Side-by-side comparison */}
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <ClaimSideCard
                  heading={isRecheck ? "Dependent Claim (Flagged)" : "Existing Claim (Old)"}
                  claim={item.old_claim}
                  meta={meta}
                />
                <ClaimSideCard
                  heading={isRecheck ? "Updated Parent Claim" : "Incoming Claim (New)"}
                  claim={item.new_claim}
                  meta={meta}
                />
              </div>

              {/* Three resolution buttons */}
              <div className="flex flex-wrap items-center justify-end gap-2 border-t border-border/70 pt-3">
                {resolutionKeys.map((resKey, idx) => {
                  const isBusy = pendingKey === `${item.id}:${resKey}`;
                  const label = meta.review_resolutions[resKey] ?? resKey;
                  const variant =
                    idx === 0 ? "default" : idx === 1 ? "destructive" : "outline";
                  const Icon =
                    idx === 0 ? Check : idx === 1 ? X : GitFork;
                  return (
                    <Button
                      key={resKey}
                      type="button"
                      size="sm"
                      variant={variant}
                      disabled={resolveMutation.isPending}
                      onClick={() => handleResolve(item, resKey)}
                    >
                      {isBusy ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Icon className="h-3.5 w-3.5" />
                      )}
                      {label}
                    </Button>
                  );
                })}
              </div>
            </motion.article>
          );
        })}
      </AnimatePresence>
    </div>
  );
}
