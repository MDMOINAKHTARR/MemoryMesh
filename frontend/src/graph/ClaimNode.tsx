import { memo } from "react";
import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";
import { AlertTriangle } from "lucide-react";
import { motion } from "motion/react";

import type { ClaimNodeData } from "@/graph/layout";
import { cn } from "@/lib/utils";

type ClaimFlowNode = Node<ClaimNodeData, "claimNode">;

function ClaimNodeComponent({ data }: NodeProps<ClaimFlowNode>) {
  const {
    claim,
    statusColor,
    statusLabel,
    recheckColor,
    isDimmed,
    isSelected,
    isHighlightedNew,
    isHighlightedOld,
    eventSeq,
    onSelect,
    onOpenRecheck,
  } = data;

  const scopeEntries = Object.entries(claim.scope ?? {});
  const confPct = Math.round(Math.max(0, Math.min(1, claim.effective_confidence)) * 100);
  const trustText = claim.source_trust.toFixed(2);

  // SSE-driven Motion glow for newly arrived claims and smooth fade for replaced/dimmed claims.
  const glowShadow = isHighlightedNew
    ? [
        `0 0 0 1px ${statusColor}, 0 0 28px ${statusColor}88`,
        `0 0 0 1px ${statusColor}, 0 0 12px ${statusColor}44`,
      ]
    : isSelected
      ? `0 0 0 1.5px ${statusColor}, 0 0 16px ${statusColor}38`
      : "0 2px 10px rgba(0, 0, 0, 0.35)";

  return (
    <motion.div
      key={isHighlightedNew ? `new-${claim.id}-${eventSeq}` : claim.id}
      initial={
        isHighlightedNew
          ? { opacity: 0, scale: 0.92 }
          : { opacity: isDimmed ? 0.52 : 1, scale: 1 }
      }
      animate={{
        opacity: isDimmed ? 0.55 : 1,
        scale: isHighlightedOld ? 0.98 : 1,
        boxShadow: glowShadow,
      }}
      transition={{
        duration: 0.45,
        ease: [0.22, 1, 0.36, 1],
      }}
      role="button"
      tabIndex={0}
      aria-label={`${claim.subject} ${claim.predicate} ${claim.object}, status ${statusLabel}`}
      onClick={() => onSelect(claim.id)}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onSelect(claim.id);
        }
      }}
      style={{
        borderColor: isSelected || isHighlightedNew ? statusColor : `${statusColor}55`,
      }}
      className={cn(
        "w-[272px] cursor-pointer rounded-md border bg-card/95 p-3 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring",
        isDimmed && "bg-card/70"
      )}
    >
      <Handle
        type="target"
        position={Position.Left}
        className="!h-2 !w-2 !border-border !bg-muted-foreground"
      />
      <Handle
        type="source"
        position={Position.Right}
        className="!h-2 !w-2 !border-border !bg-muted-foreground"
      />

      {/* Top row: status chip, version, and scope tags */}
      <div className="flex flex-wrap items-center justify-between gap-1.5">
        <div className="flex items-center gap-1.5">
          <span
            style={{
              color: statusColor,
              borderColor: `${statusColor}66`,
              backgroundColor: `${statusColor}1c`,
            }}
            className="inline-flex items-center rounded border px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wider"
          >
            {statusLabel}
          </span>
          <span className="text-[10px] text-muted-foreground">v{claim.version}</span>
        </div>

        {scopeEntries.length > 0 && (
          <div className="flex flex-wrap items-center gap-1">
            {scopeEntries.map(([k, v]) => (
              <span
                key={k}
                style={{
                  color: statusColor,
                  borderColor: `${statusColor}55`,
                  backgroundColor: `${statusColor}14`,
                }}
                className="rounded border px-1.5 py-0.5 text-[9px] font-medium"
              >
                {k}={String(v)}
              </span>
            ))}
          </div>
        )}
      </div>

      {/* NEEDS_RECHECK flag badge linking directly to its open review item */}
      {claim.needs_recheck && (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            onOpenRecheck(claim.recheck_review_id ?? null);
          }}
          style={{
            color: recheckColor,
            borderColor: `${recheckColor}77`,
            backgroundColor: `${recheckColor}1a`,
          }}
          className="mt-2 flex w-full items-center justify-between gap-1.5 rounded border px-2 py-1 text-[9px] font-bold uppercase tracking-wider transition-opacity hover:opacity-90 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
        >
          <span className="inline-flex items-center gap-1">
            <AlertTriangle className="h-3 w-3 shrink-0" />
            NEEDS RECHECK
          </span>
          <span className="underline">Review</span>
        </button>
      )}

      {/* Claim triple */}
      <div className="mt-2 space-y-0.5">
        <div className="truncate text-[10px] uppercase tracking-wider text-muted-foreground">
          {claim.subject}
        </div>
        <div className="flex items-baseline justify-between gap-2">
          <span className="truncate text-[11px] text-secondary-foreground">
            {claim.predicate}
          </span>
          <span className="max-w-[130px] truncate text-xs font-bold text-foreground">
            {claim.object}
          </span>
        </div>
      </div>

      {/* Effective confidence bar */}
      <div className="mt-2.5">
        <div className="mb-1 flex items-center justify-between text-[9px] text-muted-foreground">
          <span>CONFIDENCE</span>
          <span className="text-foreground">{confPct}%</span>
        </div>
        <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
          <div
            style={{
              width: `${confPct}%`,
              backgroundColor: statusColor,
            }}
            className="h-full rounded-full transition-all duration-300"
          />
        </div>
      </div>

      {/* Footer: source badge with trust */}
      <div className="mt-2.5 flex items-center justify-between border-t border-border/70 pt-2 text-[10px]">
        <span className="max-w-[155px] truncate rounded bg-secondary px-1.5 py-0.5 text-secondary-foreground">
          {claim.source_name}
        </span>
        <span className="text-muted-foreground">
          trust <span className="font-semibold text-foreground">{trustText}</span>
        </span>
      </div>
    </motion.div>
  );
}

export const ClaimNode = memo(ClaimNodeComponent);
