import type { MetaResponse } from "@/lib/schemas";
import { cn } from "@/lib/utils";

interface ScoreMarginBarProps {
  margin: number | null | undefined;
  scoreNew?: number | null;
  scoreOld?: number | null;
  meta: MetaResponse;
}

/**
 * Zero-centered diverging bar showing score margin against replace/reject thresholds from /meta.
 */
export function ScoreMarginBar({
  margin,
  scoreNew,
  scoreOld,
  meta,
}: ScoreMarginBarProps) {
  const replaceThr = meta.thresholds.replace_margin;
  const rejectThr = Math.abs(meta.thresholds.reject_margin);
  const maxSpan = 1.0;

  const hasMargin = margin !== null && margin !== undefined;
  const clamped = hasMargin
    ? Math.max(-maxSpan, Math.min(maxSpan, margin))
    : 0;

  // Map [-1, +1] -> [0%, 100%]
  const toPct = (val: number) => ((val + maxSpan) / (2 * maxSpan)) * 100;
  const zeroPct = 50;
  const valPct = toPct(clamped);
  const replacePct = toPct(replaceThr);
  const rejectPct = toPct(-rejectThr);

  const barLeft = Math.min(zeroPct, valPct);
  const barWidth = Math.abs(valPct - zeroPct);

  const barColorClass = !hasMargin
    ? "bg-ink-3/40"
    : clamped >= replaceThr
      ? "bg-status-current"
      : clamped <= -rejectThr
        ? "bg-status-rejected"
        : "bg-ink-2";

  const marginTone = !hasMargin
    ? "text-ink-2"
    : clamped >= replaceThr
      ? "text-status-current"
      : clamped <= -rejectThr
        ? "text-status-rejected"
        : "text-ink";

  return (
    <div className="space-y-1.5">
      <div className="grid grid-cols-3 items-baseline font-mono text-m-2 tabular-nums text-ink-3">
        <span>
          New{" "}
          <strong className="text-ink">
            {scoreNew !== null && scoreNew !== undefined ? scoreNew.toFixed(2) : "—"}
          </strong>
        </span>
        <span className="text-center">
          Margin{" "}
          <strong className={marginTone}>
            {hasMargin ? `${margin >= 0 ? "+" : ""}${margin.toFixed(2)}` : "n/a"}
          </strong>
        </span>
        <span className="text-right">
          Old{" "}
          <strong className="text-ink">
            {scoreOld !== null && scoreOld !== undefined ? scoreOld.toFixed(2) : "—"}
          </strong>
        </span>
      </div>

      {/* Diverging bar track */}
      <div
        className="relative h-5 w-full overflow-hidden rounded-[4px] border border-rule bg-surface-sunken/70"
        role="img"
        aria-label={`Score margin ${hasMargin ? margin.toFixed(2) : "not applicable"}`}
      >
        {/* Soft diverging tint */}
        <div className="absolute inset-0 bg-gradient-to-r from-status-rejected/10 via-transparent to-status-current/10" />

        {/* Reject threshold marker */}
        <div
          className="absolute inset-y-0 z-10 w-px border-l border-dashed border-status-rejected/70"
          style={{ left: `${rejectPct}%` }}
          title={`Reject threshold (-${rejectThr.toFixed(2)})`}
        />
        {/* Zero center rule */}
        <div
          className="absolute inset-y-0 z-10 w-px bg-ink/40"
          style={{ left: `${zeroPct}%` }}
        />
        {/* Replace threshold marker */}
        <div
          className="absolute inset-y-0 z-10 w-px border-l border-dashed border-status-current/70"
          style={{ left: `${replacePct}%` }}
          title={`Replace threshold (+${replaceThr.toFixed(2)})`}
        />

        {/* Diverging fill */}
        {hasMargin && barWidth > 0 && (
          <div
            className={cn(
              "absolute top-1 bottom-1 z-20 rounded-[2px] transition-all duration-150",
              barColorClass
            )}
            style={{
              left: `${barLeft}%`,
              width: `${Math.max(1, barWidth)}%`,
            }}
          />
        )}

        {/* Value cap */}
        {hasMargin && (
          <div
            className={cn(
              "absolute top-0.5 bottom-0.5 z-30 w-[3px] -translate-x-1/2 rounded-full",
              barColorClass
            )}
            style={{ left: `${valPct}%` }}
          />
        )}
      </div>

      <div className="flex justify-between font-mono text-m-2 tabular-nums text-ink-3">
        <span className="text-status-rejected">−{rejectThr.toFixed(2)} reject</span>
        <span>0.00</span>
        <span className="text-status-current">+{replaceThr.toFixed(2)} replace</span>
      </div>
    </div>
  );
}
