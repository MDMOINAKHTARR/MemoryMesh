import type { MetaResponse } from "@/lib/schemas";

interface EdgeLegendProps {
  meta: MetaResponse;
  hasDimmedLane: boolean;
}

export function EdgeLegend({ meta, hasDimmedLane }: EdgeLegendProps) {
  return (
    <div
      aria-label="Graph edge legend"
      className="pointer-events-auto flex flex-wrap items-center gap-3 rounded-md border border-border bg-card/90 px-3 py-2 text-[10px] backdrop-blur-sm"
    >
      {meta.link_kinds.map((kind) => {
        const style = meta.edge_styles[kind];
        if (!style) return null;
        return (
          <div key={kind} className="flex items-center gap-1.5">
            <svg width="24" height="8" aria-hidden="true" className="shrink-0">
              <line
                x1="0"
                y1="4"
                x2="24"
                y2="4"
                stroke={style.stroke}
                strokeWidth="2"
                strokeDasharray={style.dasharray ?? undefined}
              />
            </svg>
            <span className="text-secondary-foreground">{style.label}</span>
          </div>
        );
      })}
      {hasDimmedLane && (
        <span className="border-l border-border pl-3 text-muted-foreground">
          Lower lane: archived / dimmed claims
        </span>
      )}
    </div>
  );
}
