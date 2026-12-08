import { CalendarDays, Globe, Layers } from "lucide-react";
import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";

import type { ClaimNodeData } from "@/graph/layout";
import { formatAbsDate } from "@/lib/format";
import { cn } from "@/lib/utils";

export type ClaimFlowNode = Node<ClaimNodeData>;

export function ClaimNode({ data }: NodeProps<ClaimFlowNode>) {
  const {
    claim,
    statusLabel,
    isSelected,
    isHighlightedNew,
    isHighlightedOld,
    isDimmed,
    vertical,
    relatedRank,
    onSelect,
  } = data;

  const scopeEntries = Object.entries(claim.scope ?? {});
  const isHistorical = claim.status === "HISTORICAL";
  const isQuarantined = claim.status === "QUARANTINED";
  const isRejected = claim.status === "REJECTED";
  const isScoped = claim.status === "SCOPED";
  const isRecheck = claim.status === "NEEDS_RECHECK" || claim.needs_recheck;
  const confPct = Math.round(
    Math.max(0, Math.min(1, claim.effective_confidence)) * 100
  );

  const dot = isRejected
    ? "bg-status-rejected"
    : isScoped
      ? "bg-status-scoped"
      : isHistorical
        ? "bg-status-historical"
        : isQuarantined
          ? "bg-spine"
          : "bg-status-current";

  const statusText = isRejected
    ? "text-status-rejected"
    : isScoped
      ? "text-status-scoped-ink"
      : isHistorical
        ? "text-status-historical-ink"
        : isQuarantined
          ? "text-ink"
          : "text-status-current";

  const bar = isRejected
    ? "bg-status-rejected"
    : isScoped
      ? "bg-status-scoped"
      : isHistorical
        ? "bg-status-historical"
        : "bg-status-current";

  return (
    <button
      type="button"
      aria-pressed={isSelected}
      aria-label={`${claim.subject}: ${claim.predicate} = ${claim.object}${relatedRank ? `, Mem0 match ${relatedRank}` : ""}`}
      data-mem0-match={relatedRank}
      onClick={() => onSelect(claim.id)}
      className={cn(
        "graph-claim-card group relative w-[288px] cursor-pointer rounded-xl border border-l-[3px] bg-surface-raised text-left shadow-[var(--shadow-soft)] transition-shadow hover:shadow-[var(--shadow-float)]",
        isSelected
          ? "border-ink ring-2 ring-status-current/40 shadow-[var(--shadow-float)]"
          : "border-rule hover:border-ink",
        isHighlightedNew && "ring-2 ring-status-rejected/45",
        isHighlightedOld && "ring-2 ring-status-historical/60",
        isQuarantined
          ? "border-spine/40 border-l-spine bg-gradient-to-br from-status-quarantined/55 to-surface-raised"
          : isRejected
            ? "border-status-rejected/50 border-l-status-rejected bg-gradient-to-br from-status-rejected-soft to-surface-raised"
            : isScoped
              ? "border-status-scoped/40 border-l-status-scoped bg-gradient-to-br from-status-scoped-soft to-surface-raised"
              : isHistorical
                ? "border-status-historical/60 border-l-status-historical bg-ground/70"
                : "border-status-current/30 border-l-status-current bg-gradient-to-br from-status-current-soft to-surface-raised",
        isDimmed && !isSelected && "opacity-85"
      )}
    >
      <Handle
        type="target"
        position={vertical ? Position.Top : Position.Left}
        className="!h-2 !w-2 !rounded-full !border !border-surface !bg-ink-2"
      />
      <Handle
        type="source"
        position={vertical ? Position.Bottom : Position.Right}
        className="!h-2 !w-2 !rounded-full !border !border-surface !bg-ink-2"
      />

      <div className="px-3.5 pt-3 pb-2.5">
        <div className="flex items-center justify-between gap-2">
          <span
            className={cn(
              "graph-status-label inline-flex min-w-0 items-center gap-1.5 font-mono text-m-2 font-semibold uppercase tracking-[0.04em]",
              statusText,
              isHistorical && "line-through"
            )}
          >
            <span className={cn("h-1.5 w-1.5 shrink-0 rounded-full", dot)} />
            <span className="truncate">{statusLabel}</span>
            {isRecheck && !isHistorical && (
              <span className="rounded-full bg-status-rejected-soft px-1 text-[8px] font-bold text-status-rejected">
                RECHECK
              </span>
            )}
          </span>
          {relatedRank ? <span className="graph-match-rank">Match {relatedRank}</span> : (
            <span className="shrink-0 rounded-full border border-rule bg-surface px-2 py-0.5 font-mono text-m-2 tabular-nums text-ink-2" title="Effective confidence">
              {confPct}%
            </span>
          )}
        </div>

        <div className="mt-1 truncate text-m-1 font-medium text-ink-2" title={`${claim.subject} · ${claim.predicate}`}>
          {claim.subject} <span className="text-ink-3">· {claim.predicate.replaceAll("_", " ")}</span>
        </div>

        <div
          className={cn(
            "mt-0.5 max-w-full truncate font-serif text-m1 font-semibold leading-snug text-ink",
            isHistorical && "text-status-historical-ink line-through",
            isQuarantined && "quarantine-highlight inline-block"
          )}
        >
          {claim.object}
        </div>

        <div className="mt-1 flex items-center gap-1 font-mono text-m-2">
          {scopeEntries.length > 0 ? (
            <>
              <Layers className="h-2.5 w-2.5 shrink-0 text-status-scoped" />
              <span className="truncate text-status-scoped-ink">
                {scopeEntries
                  .map(([k, v]) => `${k}=${String(v)}`)
                  .join(", ")}
              </span>
            </>
          ) : (
            <>
              <Globe className="h-2.5 w-2.5 shrink-0 text-ink-3" />
              <span className="text-ink-3">global</span>
            </>
          )}
          <span className="ml-auto shrink-0 text-ink-3">v{claim.version}</span>
        </div>

        {/* Certainty meter */}
        <div className="mt-1.5 h-1 w-full overflow-hidden rounded-full bg-rule/40">
          <div
            className={cn("h-full rounded-full", bar)}
            style={{ width: `${confPct}%` }}
          />
        </div>
      </div>

      <div className="flex items-center justify-between gap-2 rounded-b-xl border-t border-rule/60 bg-surface/70 px-3.5 py-1.5 text-m-2 text-ink-3">
        <span className="truncate">{claim.source_name}</span>
        <span className="flex shrink-0 items-center gap-1"><CalendarDays aria-hidden="true" className="h-3 w-3" />{formatAbsDate(claim.valid_from)}</span>
      </div>
    </button>
  );
}
