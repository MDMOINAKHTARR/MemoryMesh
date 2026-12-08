import { useMemo } from "react";

import { formatAbsDate } from "@/lib/format";
import type { GraphNode } from "@/lib/schemas";

const DAY_MS = 86_400_000;
const WEEKS = 14;
const toDay = (time: number) => new Date(time).toISOString().slice(0, 10);

export function ClaimActivityCalendar({
  nodes,
  selectedDay,
  onSelect,
}: {
  nodes: GraphNode[];
  selectedDay: string;
  onSelect: (day: string) => void;
}) {
  const days = useMemo(() => {
    let latest = -Infinity;
    const counts = new Map<string, number>();
    for (const node of nodes) {
      const observed = Date.parse(node.observed_at);
      if (!Number.isFinite(observed)) continue;
      latest = Math.max(latest, observed);
      const day = toDay(observed);
      counts.set(day, (counts.get(day) ?? 0) + 1);
    }
    if (!Number.isFinite(latest)) return [];

    const lastDay = Date.parse(toDay(latest));
    const lastMonday = lastDay - ((new Date(lastDay).getUTCDay() + 6) % 7) * DAY_MS;
    const firstDay = lastMonday - (WEEKS - 1) * 7 * DAY_MS;
    return Array.from({ length: WEEKS * 7 }, (_, index) => {
      const date = toDay(firstDay + index * DAY_MS);
      return { date, count: counts.get(date) ?? 0 };
    });
  }, [nodes]);

  if (!days.length) return null;

  return (
    <section className="claim-activity" aria-label="Claim activity calendar">
      <div className="claim-activity-heading">
        <h3>Claim activity</h3>
        <span>Latest 14 recorded weeks</span>
      </div>
      <div className="claim-activity-calendar">
        <div className="claim-activity-weekdays" aria-hidden="true"><span>Mon</span><span>Wed</span><span>Fri</span></div>
        <div className="claim-activity-grid">
          {days.map(({ date, count }) => count ? (
            <button
              type="button"
              key={date}
              data-level={Math.min(count, 4)}
              aria-pressed={selectedDay === date}
              aria-label={`${formatAbsDate(date)}: ${count} ${count === 1 ? "claim" : "claims"}`}
              title={`${formatAbsDate(date)} · ${count} ${count === 1 ? "claim" : "claims"}`}
              onClick={() => onSelect(date)}
            />
          ) : <span key={date} aria-hidden="true" />)}
        </div>
      </div>
      <p>Select a colored day to show its claims.</p>
    </section>
  );
}
