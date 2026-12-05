import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, CheckCircle2, Loader2 } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ReferenceDot,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchConfidenceCurve,
  fetchGraph,
  submitFeedback,
  type MetaResponse,
} from "@/lib/api";
import { useUIStore } from "@/store/uiStore";

interface ConfidencePageProps {
  meta: MetaResponse;
}

export function ConfidencePage({ meta }: ConfidencePageProps) {
  const queryClient = useQueryClient();
  const selectedClaimId = useUIStore((s) => s.selectedClaimId);
  const setSelectedClaimId = useUIStore((s) => s.setSelectedClaimId);
  const pushToast = useUIStore((s) => s.pushToast);

  const graphQuery = useQuery({
    queryKey: ["graph", null],
    queryFn: () => fetchGraph(null),
  });

  const claims = graphQuery.data?.nodes ?? [];
  const activeClaim =
    claims.find((c) => c.id === selectedClaimId) ?? claims[0] ?? null;

  const curveQuery = useQuery({
    queryKey: ["confidence-curve", activeClaim?.id],
    queryFn: () => fetchConfidenceCurve(activeClaim!.id),
    enabled: Boolean(activeClaim?.id),
  });

  const confirmOutcome = meta.feedback_outcomes[0] ?? "";

  const reconfirmMutation = useMutation({
    mutationFn: (claimId: string) =>
      submitFeedback({
        claim_id: claimId,
        outcome: confirmOutcome,
        note: "Reconfirmed from Confidence view",
      }),
    onSuccess: (res) => {
      pushToast({
        kind: "info",
        title: "Claim reconfirmed",
        description: `Confidence updated to ${res.claim_confidence.toFixed(2)}; decay clock reset.`,
      });
      void queryClient.invalidateQueries({ queryKey: ["confidence-curve"] });
      void queryClient.invalidateQueries({ queryKey: ["graph"] });
      void queryClient.invalidateQueries({ queryKey: ["sources"] });
    },
    onError: (err) => {
      pushToast({
        kind: "error",
        title: "Reconfirmation failed",
        description: err instanceof Error ? err.message : String(err),
      });
    },
  });

  const curve = curveQuery.data;
  const reconfirmPoints =
    curve?.points.filter((p) => p.event_kind === "reconfirmed") ?? [];

  return (
    <div className="flex h-full flex-col gap-4 overflow-y-auto p-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border bg-card/90 p-3.5">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
            <Activity className="h-4 w-4 text-[color:var(--status-current)]" />
            <span>Confidence Decay Curve</span>
          </div>
          <p className="mt-1 text-[11px] text-muted-foreground">
            Effective confidence decays by predicate volatility half-life unless reconfirmed.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {claims.length > 0 && (
            <select
              aria-label="Select claim for confidence curve"
              value={activeClaim?.id ?? ""}
              onChange={(e) => setSelectedClaimId(e.target.value)}
              className="h-8 max-w-xs rounded border border-input bg-background px-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            >
              {claims.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.subject} | {c.predicate} = {c.object} (
                  {meta.status_labels[c.status] ?? c.status})
                </option>
              ))}
            </select>
          )}

          {activeClaim && confirmOutcome && (
            <Button
              type="button"
              size="sm"
              disabled={reconfirmMutation.isPending}
              onClick={() => reconfirmMutation.mutate(activeClaim.id)}
            >
              {reconfirmMutation.isPending ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <CheckCircle2 className="h-3.5 w-3.5" />
              )}
              Reconfirm Claim
            </Button>
          )}
        </div>
      </div>

      {graphQuery.isLoading || curveQuery.isLoading ? (
        <Skeleton className="h-80 w-full" />
      ) : !curve ? (
        <div className="flex flex-1 flex-col items-center justify-center rounded-md border border-border bg-card/70 p-10 text-center">
          <Activity className="h-7 w-7 text-muted-foreground" />
          <p className="mt-2 text-xs font-semibold text-foreground">
            No claims available for confidence analysis
          </p>
          <p className="mt-1 text-[11px] text-muted-foreground">
            Seed the demo world or ingest a claim on the Live Graph page first.
          </p>
        </div>
      ) : (
        <div className="space-y-4 rounded-md border border-border bg-card/90 p-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <div className="rounded border border-border bg-background/70 p-3">
              <div className="text-[10px] uppercase text-muted-foreground">
                Claim
              </div>
              <div className="mt-1 truncate text-xs font-bold text-foreground">
                {curve.subject} / {curve.object}
              </div>
              <div className="text-[10px] text-muted-foreground">
                {curve.predicate}
              </div>
            </div>
            <div className="rounded border border-border bg-background/70 p-3">
              <div className="text-[10px] uppercase text-muted-foreground">
                Base Confidence
              </div>
              <div className="mt-1 text-sm font-bold text-foreground">
                {(curve.base_confidence * 100).toFixed(1)}%
              </div>
            </div>
            <div className="rounded border border-border bg-background/70 p-3">
              <div className="text-[10px] uppercase text-muted-foreground">
                Effective Now
              </div>
              <div className="mt-1 text-sm font-bold text-[color:var(--status-current)]">
                {(curve.effective_confidence * 100).toFixed(1)}%
              </div>
            </div>
            <div className="rounded border border-border bg-background/70 p-3">
              <div className="text-[10px] uppercase text-muted-foreground">
                Half-Life
              </div>
              <div className="mt-1 text-sm font-bold text-foreground">
                {curve.half_life_days ? `${curve.half_life_days} days` : "No decay"}
              </div>
            </div>
          </div>

          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart
                data={curve.points}
                margin={{ top: 12, right: 20, left: 0, bottom: 8 }}
              >
                <defs>
                  <linearGradient id="confFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#22d3ee" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#22d3ee" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#1f2735" strokeDasharray="3 3" />
                <XAxis
                  dataKey="date_label"
                  stroke="#7c8799"
                  tick={{ fontSize: 10 }}
                />
                <YAxis
                  domain={[0, 1]}
                  stroke="#7c8799"
                  tick={{ fontSize: 10 }}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#10141c",
                    borderColor: "#1f2735",
                    fontSize: 11,
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="confidence"
                  stroke="#22d3ee"
                  strokeWidth={2}
                  fill="url(#confFill)"
                />
                {reconfirmPoints.map((pt, idx) => (
                  <ReferenceDot
                    key={`${pt.timestamp}-${idx}`}
                    x={pt.date_label}
                    y={pt.confidence}
                    r={5}
                    fill="#14b8a6"
                    stroke="#e5ebf5"
                  />
                ))}
              </AreaChart>
            </ResponsiveContainer>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-muted-foreground">
            <span>Observed: {curve.observed_at.slice(0, 19)}Z</span>
            <span>Last confirmed: {curve.last_confirmed_at.slice(0, 19)}Z</span>
            <span>Reconfirmation spikes: {reconfirmPoints.length}</span>
          </div>
        </div>
      )}
    </div>
  );
}
