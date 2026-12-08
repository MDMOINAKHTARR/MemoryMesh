import type { MetaResponse } from "@/lib/api";
import { relationStroke } from "@/graph/layout";

interface EdgeLegendProps {
  meta: MetaResponse;
  kinds: string[];
}

export function EdgeLegend({ meta, kinds }: EdgeLegendProps) {
  const entries = [...new Set(kinds)].map((kind) => [kind, meta.edge_styles[kind]] as const);

  return (
    <div
      aria-label="Edge legend"
      className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-m-2 text-ink-2"
    >
      {entries.map(([kind, style]) => (
        <div key={kind} className="graph-legend-key flex items-center gap-1.5">
          <svg width="20" height="8" aria-hidden="true">
            <line
              x1="0"
              y1="4"
              x2="20"
              y2="4"
              stroke={relationStroke(kind)}
              strokeWidth={2}
              strokeDasharray={style?.dasharray ?? undefined}
            />
          </svg>
          <span>{style?.label ?? kind}</span>
        </div>
      ))}
    </div>
  );
}
