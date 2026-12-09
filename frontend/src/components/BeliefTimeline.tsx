import {
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type FocusEvent as ReactFocusEvent,
  type MouseEvent as ReactMouseEvent,
  type ReactNode,
} from "react";
import { CalendarRange, Layers, Search, X } from "lucide-react";

import { ClaimActivityCalendar } from "@/components/ClaimActivityCalendar";
import { formatAbsDate, getStatusLabel } from "@/lib/format";
import type { GraphEdge, GraphNode, MetaResponse } from "@/lib/schemas";
import { cn } from "@/lib/utils";

interface BeliefTimelineProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  meta: MetaResponse;
  selectedClaimId: string | null;
  highlightedClaimId?: string | null;
  onSelectClaim: (claimId: string) => void;
  playheadMs?: number | null;
  onPlayheadChange?: (ms: number) => void;
  onDomainChange?: (minMs: number, maxMs: number) => void;
  allowDateFilter?: boolean;
  toolbarAction?: ReactNode;
  emptyAction?: ReactNode;
}

const DATE_PRESETS = [
  { label: "Any date", days: 0 },
  { label: "Last 7 days", days: 7 },
  { label: "Last 30 days", days: 30 },
  { label: "Last 90 days", days: 90 },
];

interface PlacedClaim {
  claim: GraphNode;
  track: number;
  leftPct: number;
  widthPct: number;
  labelWidthPct: number;
  flipsLeft: boolean;
  isOpenEnded: boolean;
  isFutureOfPlayhead: boolean;
  scopeLabel: string;
}

interface SubjectSection {
  subject: string;
  scopes: string[];
  totalEntries: number;
  trackCount: number;
  placed: PlacedClaim[];
  firstMs: number;
  lastMs: number;
  hasOpenEnd: boolean;
}

interface HoverState {
  id: string;
  x: number;
  y: number;
}

interface RulerTick {
  ms: number;
  pct: number;
  label: string;
  kind: "calendar" | "now";
}

interface MonthBand {
  key: number;
  left: number;
  width: number;
  shade: boolean;
}

interface Tone {
  card: string;
  dot: string;
  meter: string;
  object: string;
  pill: string;
  text: string;
}

const DAY_MS = 86_400_000;
const ROW_HEIGHT = 47;
const ROW_BASELINE = 22;
const LABEL_TOP = 4;
const LABEL_MAX_PX = 246;
const LANE_PAD_Y = 9;
const LANE_GRID = "clamp(10rem, 22%, 14.5rem) minmax(0, 1fr)";
const COMPACT_BREAKPOINT = 600;
const TOOLTIP_WIDTH = 292;

const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];

function parseMs(iso: string | null | undefined, fallback: number): number {
  if (!iso) return fallback;
  const t = new Date(iso).getTime();
  return Number.isNaN(t) ? fallback : t;
}

function formatScope(scope: Record<string, unknown>): string {
  const entries = Object.entries(scope);
  if (entries.length === 0) return "";
  return entries.map(([k, v]) => `${k}=${String(v)}`).join(", ");
}

function monthYear(ms: number): string {
  const d = new Date(ms);
  return `${MONTHS[d.getUTCMonth()] ?? "Jan"} ${d.getUTCFullYear()}`;
}

function clampPct(v: number): number {
  return Math.max(0, Math.min(100, v));
}

function toneFor(claim: GraphNode, isSuperseded: boolean): Tone {
  if (claim.status === "QUARANTINED") {
    return {
      card: "border-status-quarantined border-l-lime-ink bg-status-quarantined-soft",
      dot: "bg-spine",
      meter: "bg-spine",
      object: "quarantine-highlight",
      pill: "border-spine/20 bg-status-quarantined text-ink",
      text: "text-ink",
    };
  }
  if (claim.status === "REJECTED") {
    return {
      card: "border-status-rejected/40 border-l-status-rejected bg-status-rejected-soft",
      dot: "bg-status-rejected",
      meter: "bg-status-rejected",
      object: "",
      pill: "border-status-rejected/35 bg-status-rejected-soft text-status-rejected",
      text: "text-status-rejected",
    };
  }
  if (claim.status === "SCOPED") {
    return {
      card: "border-status-scoped/40 border-l-status-scoped bg-status-scoped-soft",
      dot: "bg-status-scoped",
      meter: "bg-status-scoped",
      object: "",
      pill: "border-status-scoped/35 bg-status-scoped-soft text-status-scoped-ink",
      text: "text-status-scoped-ink",
    };
  }
  if (claim.status === "HISTORICAL" || isSuperseded) {
    return {
      card: "border-status-historical/50 border-l-status-historical bg-ground/70",
      dot: "bg-status-historical",
      meter: "bg-status-historical",
      object: "line-through",
      pill: "border-status-historical/55 bg-surface-alt text-status-historical-ink",
      text: "text-status-historical-ink",
    };
  }
  if (claim.status === "NEEDS_RECHECK" || claim.needs_recheck) {
    return {
      card: "border-lime-deep/50 border-l-lime-deep bg-lime/10",
      dot: "bg-lime-deep",
      meter: "bg-lime-deep",
      object: "",
      pill: "border-lime-deep/45 bg-lime/15 text-lime-ink",
      text: "text-lime-ink",
    };
  }
  return {
    card: "border-status-current/35 border-l-status-current bg-status-current-soft",
    dot: "bg-status-current",
    meter: "bg-status-current",
    object: "",
    pill: "border-status-current/35 bg-status-current-soft text-status-current",
    text: "text-status-current",
  };
}

function activeStatusPill(status: string): string {
  switch (status) {
    case "CURRENT":
      return "border-status-current/40 bg-status-current-soft text-status-current";
    case "HISTORICAL":
      return "border-status-historical/60 bg-surface-alt text-status-historical-ink";
    case "QUARANTINED":
      return "border-spine/20 bg-status-quarantined text-ink";
    case "REJECTED":
      return "border-status-rejected/35 bg-status-rejected-soft text-status-rejected";
    case "SCOPED":
      return "border-status-scoped/35 bg-status-scoped-soft text-status-scoped-ink";
    default:
      return "border-rule-strong bg-surface-alt text-ink";
  }
}

function statusDot(status: string): string {
  switch (status) {
    case "CURRENT":
      return "bg-status-current";
    case "HISTORICAL":
      return "bg-status-historical";
    case "QUARANTINED":
      return "bg-status-quarantined";
    case "REJECTED":
      return "bg-status-rejected";
    case "SCOPED":
      return "bg-status-scoped";
    default:
      return "bg-lime-deep";
  }
}

function extendsToPresent(claim: GraphNode): boolean {
  return !claim.valid_to && ["CURRENT", "SCOPED", "NEEDS_RECHECK"].includes(claim.status);
}

function windowLabel(claim: GraphNode): string {
  const start = formatAbsDate(claim.valid_from);
  if (claim.valid_to) return `${start} → ${formatAbsDate(claim.valid_to)}`;
  return extendsToPresent(claim) ? `${start} → now` : `Recorded ${start}`;
}

function TimelineSubject({ section }: { section: SubjectSection }) {
  const initials = section.subject.trim().split(/[\s_-]+/).slice(0, 2).map((word) => word[0]).join("");
  const scopes = section.scopes.join(", ");
  const context = section.scopes.length > 1 ? `${section.scopes.length} contexts` : scopes || "Global";
  return (
    <div className="timeline-subject">
      <span className="timeline-subject-mark" aria-hidden="true">{initials || "–"}</span>
      <div className="min-w-0">
        <strong className="timeline-subject-name" title={section.subject}>{section.subject}</strong>
        <div className="timeline-subject-meta">
          <span>{section.totalEntries} {section.totalEntries === 1 ? "claim" : "claims"}</span>
          <span className="truncate" title={scopes || "Applies globally"}>{context}</span>
        </div>
      </div>
    </div>
  );
}

export function BeliefTimeline({
  nodes,
  edges,
  meta,
  selectedClaimId,
  highlightedClaimId,
  onSelectClaim,
  playheadMs,
  onPlayheadChange,
  allowDateFilter = false,
  toolbarAction,
  emptyAction,
}: BeliefTimelineProps) {
  const rootRef = useRef<HTMLDivElement | null>(null);
  const axisRef = useRef<HTMLDivElement | null>(null);
  const [compact, setCompact] = useState(false);
  const [draggingPlayhead, setDraggingPlayhead] = useState(false);
  const [hover, setHover] = useState<HoverState | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [subjectSearch, setSubjectSearch] = useState<string>("");
  const [dateFilter, setDateFilter] = useState({ from: "", to: "", days: 0 });
  const dateDisclosure = useRef<HTMLDetailsElement>(null);
  const [nowMs] = useState(() => Date.now());
  const [canvasWidth, setCanvasWidth] = useState(0);

  useEffect(() => {
    if (!allowDateFilter) return;
    const closeOnOutsideClick = (event: PointerEvent) => {
      const disclosure = dateDisclosure.current;
      if (disclosure?.open && !disclosure.contains(event.target as Node)) disclosure.open = false;
    };
    document.addEventListener("pointerdown", closeOnOutsideClick);
    return () => document.removeEventListener("pointerdown", closeOnOutsideClick);
  }, [allowDateFilter]);

  // The same component powers a full-width canvas and a narrow docket preview.
  useLayoutEffect(() => {
    const el = rootRef.current;
    if (!el) return;
    const measure = () => setCompact(el.clientWidth < COMPACT_BREAKPOINT);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [nodes.length]);

  // Label tabs are a fixed optical width, so track packing needs the real canvas width.
  useLayoutEffect(() => {
    const el = axisRef.current;
    if (!el) return;
    const measure = () => setCanvasWidth(el.clientWidth);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [compact, nodes.length]);

  const labelWidthPct =
    canvasWidth > 0
      ? Math.min(40, (LABEL_MAX_PX / canvasWidth) * 100)
      : 24;

  const filteredNodes = useMemo(() => {
    const q = subjectSearch.trim().toLowerCase();
    const today = new Date(nowMs).toISOString().slice(0, 10);
    const from = dateFilter.days
      ? new Date(Date.parse(today) - (dateFilter.days - 1) * DAY_MS).toISOString().slice(0, 10)
      : dateFilter.from;
    const to = dateFilter.days ? today : dateFilter.to;
    return nodes.filter((n) => {
      if (statusFilter && n.status !== statusFilter) return false;
      if (from || to) {
        const observed = Date.parse(n.observed_at);
        if (!Number.isFinite(observed)) return false;
        const observedDay = new Date(observed).toISOString().slice(0, 10);
        if ((from && observedDay < from) || (to && observedDay > to)) return false;
      }
      if (
        q &&
        !n.subject.toLowerCase().includes(q) &&
        !n.predicate.toLowerCase().includes(q) &&
        !n.object.toLowerCase().includes(q) &&
        !formatScope(n.scope).toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [dateFilter, nodes, nowMs, statusFilter, subjectSearch]);

  const domain = useMemo(() => {
    let min = Infinity;
    let max = nowMs;

    for (const n of filteredNodes) {
      const vf = parseMs(n.valid_from, nowMs);
      const vt = n.valid_to ? parseMs(n.valid_to, nowMs) : nowMs;
      if (vf < min) min = vf;
      if (vt > max) max = vt;
    }

    if (!Number.isFinite(min)) min = nowMs - 30 * DAY_MS;
    const span = Math.max(DAY_MS, max - min);
    const paddedMin = min - span * 0.035;
    const paddedMax = Math.max(nowMs, max) + span * 0.04;

    return {
      minMs: paddedMin,
      maxMs: paddedMax,
      totalSpan: Math.max(1, paddedMax - paddedMin),
    };
  }, [filteredNodes, nowMs]);

  const { minMs, maxMs, totalSpan } = domain;
  const pctOf = (ms: number) =>
    clampPct(((ms - minMs) / totalSpan) * 100);

  const sections = useMemo(() => {
    const bySubject = new Map<string, GraphNode[]>();
    for (const n of filteredNodes) {
      const list = bySubject.get(n.subject) ?? [];
      list.push(n);
      bySubject.set(n.subject, list);
    }

    return Array.from(bySubject.entries())
      .sort(([a], [b]) => a.localeCompare(b))
      .map<SubjectSection>(([subject, items]) => {
        const scopes = Array.from(
          new Set(items.map((item) => formatScope(item.scope)).filter(Boolean))
        ).sort();

        const sorted = [...items].sort(
          (a, b) => parseMs(a.valid_from, 0) - parseMs(b.valid_from, 0)
        );

        const trackEnds: number[] = [];
        let firstMs = Infinity;
        let lastMs = -Infinity;
        let hasOpenEnd = false;

        const placed = sorted.map<PlacedClaim>((claim) => {
          const vf = parseMs(claim.valid_from, minMs);
          const isOpenEnded = extendsToPresent(claim);
          const vt = claim.valid_to
            ? parseMs(claim.valid_to, maxMs)
            : isOpenEnded
              ? nowMs
              : vf;

          if (vf < firstMs) firstMs = vf;
          if (vt > lastMs) lastMs = vt;
          if (isOpenEnded) hasOpenEnd = true;

          const leftPct = pctOf(vf);
          const spanPct = Math.max(0, pctOf(vt) - leftPct);
          const endPct = Math.min(100, leftPct + spanPct);

          // Label tabs keep a fixed optical width; long spans do not stretch them.
          // Near the right edge the tab flips left so it never clips.
          const flipsLeft =
            leftPct + labelWidthPct > 99.5 && leftPct > 55;
          const occupancyStart = flipsLeft
            ? Math.max(0, leftPct - labelWidthPct)
            : leftPct;
          const occupancyEnd = flipsLeft
            ? Math.max(endPct, leftPct)
            : Math.min(100, Math.max(endPct, leftPct + labelWidthPct));

          let assignedTrack = trackEnds.findIndex(
            (end) => end + 1 <= occupancyStart
          );
          if (assignedTrack === -1) {
            assignedTrack = trackEnds.length;
            trackEnds.push(occupancyEnd);
          } else {
            trackEnds[assignedTrack] = occupancyEnd;
          }

          return {
            claim,
            track: assignedTrack,
            leftPct,
            widthPct: spanPct,
            labelWidthPct,
            flipsLeft,
            isOpenEnded,
            isFutureOfPlayhead:
              playheadMs !== null &&
              playheadMs !== undefined &&
              vf > playheadMs,
            scopeLabel: formatScope(claim.scope),
          };
        });

        return {
          subject,
          scopes,
          totalEntries: items.length,
          trackCount: Math.max(1, trackEnds.length),
          placed,
          firstMs: Number.isFinite(firstMs) ? firstMs : minMs,
          lastMs: Number.isFinite(lastMs) ? lastMs : maxMs,
          hasOpenEnd,
        };
      });
    // pctOf is derived from the memo inputs above.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    filteredNodes,
    labelWidthPct,
    maxMs,
    minMs,
    nowMs,
    playheadMs,
    totalSpan,
  ]);

  const { supersededIds, conflictLinks, dependencyLinks } = useMemo(() => {
    const supIds = new Set<string>();
    const conflicts: GraphEdge[] = [];
    const deps: GraphEdge[] = [];

    for (const e of edges) {
      if (e.kind === "SUPERSEDES") {
        supIds.add(e.to_id);
        conflicts.push(e);
      } else if (e.kind === "CONTRADICTS") {
        conflicts.push(e);
      } else {
        deps.push(e);
      }
    }

    return {
      supersededIds: supIds,
      conflictLinks: conflicts,
      dependencyLinks: deps,
    };
  }, [edges]);

  const coordinates = useMemo(() => {
    const map = new Map<string, { yPx: number; leftPct: number }>();
    let offsetY = 0;
    for (const section of sections) {
      for (const placed of section.placed) {
        map.set(placed.claim.id, {
          yPx:
            offsetY +
            LANE_PAD_Y +
            placed.track * ROW_HEIGHT +
            ROW_BASELINE,
          leftPct: placed.leftPct,
        });
      }
      offsetY += section.trackCount * ROW_HEIGHT + LANE_PAD_Y * 2;
    }
    return { map, totalHeightPx: Math.max(1, offsetY) };
  }, [sections]);

  const monthBands = useMemo(() => {
    const bands: MonthBand[] = [];
    const start = new Date(minMs);
    let cursor = Date.UTC(
      start.getUTCFullYear(),
      start.getUTCMonth(),
      1
    );
    let index = 0;

    while (cursor < maxMs) {
      const cursorDate = new Date(cursor);
      const next = Date.UTC(
        cursorDate.getUTCFullYear(),
        cursorDate.getUTCMonth() + 1,
        1
      );
      const left = Math.max(cursor, minMs);
      const right = Math.min(next, maxMs);
      if (right > left) {
        const leftPct = pctOf(left);
        bands.push({
          key: cursor,
          left: leftPct,
          width: pctOf(right) - leftPct,
          shade: index % 2 === 1,
        });
      }
      cursor = next;
      index += 1;
      if (index > 240) break;
    }

    return bands;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [maxMs, minMs, totalSpan]);

  const weekGrid = useMemo(() => {
    const week = 7 * DAY_MS;
    if (totalSpan / week > Math.min(60, canvasWidth / 18)) return [];
    const firstMonday = Date.UTC(1970, 0, 5);
    const start = firstMonday + Math.ceil((minMs - firstMonday) / week) * week;
    const lines: number[] = [];
    for (let ms = start; ms < maxMs; ms += week) {
      lines.push(((ms - minMs) / totalSpan) * 100);
    }
    return lines;
  }, [canvasWidth, maxMs, minMs, totalSpan]);

  const ticks = useMemo(() => {
    const list: RulerTick[] = [];
    const nowPct = pctOf(nowMs);
    const width = canvasWidth || 500;
    const target = Math.max(3, Math.floor(width / 84));
    const minGap = 6200 / width;
    const addTick = (ms: number, label: string) => {
      const pct = pctOf(ms);
      const previous = list.at(-1);
      if (pct < 2 || pct > 98 || Math.abs(nowPct - pct) < minGap ||
        (previous && pct - previous.pct < minGap)) return;
      list.push({ ms, pct, label, kind: "calendar" });
    };

    if (totalSpan <= 90 * DAY_MS) {
      const hourly = totalSpan <= 2 * DAY_MS;
      const unit = hourly ? 3_600_000 : DAY_MS;
      const step = Math.max(1, Math.ceil(totalSpan / unit / target)) * unit;
      for (let ms = Math.ceil(minMs / step) * step; ms < maxMs; ms += step) {
        const date = new Date(ms);
        addTick(ms, hourly
          ? date.toISOString().slice(11, 16)
          : `${date.getUTCDate()} ${MONTHS[date.getUTCMonth()]}`);
      }
    } else {
      const first = new Date(minMs);
      const months = Math.max(1, Math.round(totalSpan / (30.4 * DAY_MS)));
      const step = Math.max(1, Math.ceil(months / target));
      for (let offset = 1; offset <= months + 1; offset += step) {
        const ms = Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + offset, 1);
        if (ms >= maxMs) break;
        const date = new Date(ms);
        addTick(ms, list.length === 0 || date.getUTCMonth() === 0
          ? monthYear(ms)
          : MONTHS[date.getUTCMonth()]);
      }
    }

    list.push({ ms: nowMs, pct: nowPct, label: "now", kind: "now" });
    return list;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [canvasWidth, maxMs, minMs, nowMs, totalSpan]);

  const statusCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const n of nodes) counts[n.status] = (counts[n.status] ?? 0) + 1;
    return counts;
  }, [nodes]);

  const hoveredClaim =
    filteredNodes.find((n) => n.id === hover?.id) ?? null;

  const updatePlayheadFromClientX = (clientX: number) => {
    if (!axisRef.current || !onPlayheadChange) return;
    const rect = axisRef.current.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
    onPlayheadChange(Math.round(minMs + ratio * totalSpan));
  };

  const showHover = (
    event: ReactMouseEvent<HTMLElement>,
    claimId: string
  ) => {
    const rect = event.currentTarget.getBoundingClientRect();
    setHover({
      id: claimId,
      x: event.clientX,
      y: rect.bottom,
    });
  };

  const showHoverAtFocus = (
    event: ReactFocusEvent<HTMLElement>,
    claimId: string
  ) => {
    const label = event.currentTarget.querySelector(".timeline-appointment-label");
    const rect = (label ?? event.currentTarget).getBoundingClientRect();
    setHover({
      id: claimId,
      x: rect.left + rect.width / 2,
      y: rect.bottom,
    });
  };

  const playheadPct =
    playheadMs !== null && playheadMs !== undefined
      ? pctOf(playheadMs)
      : null;
  const nowPct = pctOf(nowMs);
  const activeFocusId = hover?.id ?? selectedClaimId;
  const hasDateFilter = Boolean(dateFilter.days || dateFilter.from || dateFilter.to);
  const hasFilters = Boolean(statusFilter || subjectSearch || hasDateFilter);
  const clearFilters = () => {
    setStatusFilter("");
    setSubjectSearch("");
    setDateFilter({ from: "", to: "", days: 0 });
  };
  const rangeLabel = `${monthYear(minMs)} → now`;

  if (nodes.length === 0) {
    return (
      <div
        ref={rootRef}
        className="timeline-welcome flex min-h-0 flex-1 items-center justify-center overflow-auto p-4 sm:p-8"
      >
        <section className="timeline-welcome-card w-full max-w-xl overflow-hidden rounded-2xl border border-rule">
          <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 p-4 sm:gap-6 sm:p-7">
            <div>
              <p className="inline-flex items-center gap-1.5 rounded-full bg-status-current-soft px-2.5 py-1 font-mono text-m-2 font-semibold text-status-current">
                <Layers aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
                Empty timeline
              </p>
              <h2 className="mt-3 text-pretty font-serif text-m2 font-semibold leading-tight tracking-tight text-ink sm:text-m3">
                Start with a claim
              </h2>
              <p className="mt-2 max-w-xs text-pretty text-m-1 leading-relaxed text-ink-2">
                {emptyAction
                  ? "Add a fact worth tracking. See when it was valid and how it changed."
                  : "Add a claim or load examples from the workspace to see when claims were valid and how they changed."}
              </p>
            </div>
            <div className="timeline-welcome-illustration grid size-[clamp(6.5rem,16vw,11rem)] place-items-center rounded-2xl border border-rule">
              <img src="/mesh-mascot-curious.png" width={192} height={203} alt="" className="size-full object-contain" />
            </div>
          </div>
          {(emptyAction || toolbarAction) && (
            <div className="flex flex-wrap items-center gap-2 border-t border-rule bg-surface-alt/60 px-4 py-3 sm:px-7">
              {emptyAction}
              {toolbarAction}
            </div>
          )}
        </section>
      </div>
    );
  }

  const tooltipPosition = (() => {
    if (!hover || typeof window === "undefined") return { left: 0, top: 0 };
    const pad = 12;
    let left = hover.x + 18;
    let top = hover.y + 18;
    if (left + TOOLTIP_WIDTH + pad > window.innerWidth) {
      left = hover.x - TOOLTIP_WIDTH - 18;
    }
    if (top + 230 > window.innerHeight) {
      top = hover.y - 238;
    }
    return {
      left: Math.max(pad, left),
      top: Math.max(pad, top),
    };
  })();

  return (
    <div
      ref={rootRef}
      className="belief-timeline flex min-h-0 flex-1 flex-col overflow-hidden bg-surface"
    >
      {/* Filter rail & search */}
      <div
        className={cn(
          "timeline-filters relative z-[35] shrink-0 border-b border-rule px-3",
          compact ? "space-y-2 py-2" : "flex flex-wrap items-center gap-2 py-2"
        )}
      >
        <div className="timeline-filter-options flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            aria-pressed={statusFilter === ""}
            onClick={() => setStatusFilter("")}
            className={cn(
              "inline-flex h-8 shrink-0 cursor-pointer items-center gap-1.5 rounded-full border px-2.5 font-mono text-[0.6875rem] uppercase tracking-[0.025em] transition-colors",
              statusFilter === ""
                ? "border-spine bg-spine text-cream shadow-[var(--shadow-hair)]"
                : "border-rule bg-surface-raised text-ink-2 hover:border-rule-strong hover:text-ink"
            )}
          >
            <span
              className={cn(
                "h-1.5 w-1.5 rounded-full",
                statusFilter === "" ? "bg-lime" : "bg-ink-3"
              )}
            />
            All
            <span
              className={cn(
                "rounded-full px-1 text-[0.6875rem] font-bold tabular-nums",
                statusFilter === ""
                  ? "bg-white/15 text-cream"
                  : "bg-surface-alt text-ink-2"
              )}
            >
              {nodes.length}
            </span>
          </button>

          {meta.statuses.map((status) => (
            <button
              key={status}
              type="button"
              aria-pressed={statusFilter === status}
              onClick={() =>
                setStatusFilter(status === statusFilter ? "" : status)
              }
              className={cn(
                "inline-flex h-8 shrink-0 cursor-pointer items-center gap-1.5 rounded-full border px-2.5 font-mono text-[0.6875rem] uppercase tracking-[0.025em] transition-colors",
                statusFilter === status
                  ? activeStatusPill(status)
                  : "border-rule bg-surface-raised text-ink-2 hover:border-rule-strong hover:text-ink"
              )}
            >
              <span
                className={cn("h-1.5 w-1.5 rounded-full", statusDot(status))}
              />
              {getStatusLabel(meta, status)}
              <span className="text-[0.6875rem] font-bold tabular-nums">
                {statusCounts[status] ?? 0}
              </span>
            </button>
          ))}
        </div>

        <div className={cn("flex min-w-0 items-center gap-1.5", !compact && "ml-auto")}>
        <div className={cn("relative min-w-0", compact ? "flex-1" : "w-52")}>
          <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-ink-3" />
          <input
            type="search"
            aria-label="Filter timeline entries"
            value={subjectSearch}
            onChange={(e) => setSubjectSearch(e.target.value)}
            placeholder="Find a claim…"
            className="field field-mono h-8 pr-7 pl-8 text-m-2"
          />
          {subjectSearch && (
            <button
              type="button"
              aria-label="Clear search"
              onClick={() => setSubjectSearch("")}
              className="absolute top-1/2 right-1.5 flex h-[18px] w-[18px] -translate-y-1/2 cursor-pointer items-center justify-center rounded-full text-ink-3 transition-colors hover:bg-surface-alt hover:text-ink"
            >
              <X className="h-3 w-3" />
            </button>
          )}
        </div>
        {allowDateFilter && (
          <details className="timeline-date-filter" ref={dateDisclosure} onKeyDown={(event) => {
            if (event.key !== "Escape") return;
            event.stopPropagation();
            event.currentTarget.open = false;
            event.currentTarget.querySelector("summary")?.focus();
          }}>
            <summary className="timeline-date-trigger" data-filtered={hasDateFilter}>
              <CalendarRange aria-hidden="true" className="h-4 w-4" />
              {dateFilter.days ? `${dateFilter.days} days` : hasDateFilter ? "Date range" : "Date"}
            </summary>
            <div className="timeline-date-popover">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-m-1">Filter by observed date</span>
                <button type="button" className="mesh-jump cursor-pointer rounded-lg p-1.5" aria-label="Close date filter"
                  onClick={() => {
                    if (!dateDisclosure.current) return;
                    dateDisclosure.current.open = false;
                    dateDisclosure.current.querySelector("summary")?.focus();
                  }}><X aria-hidden="true" className="h-3.5 w-3.5" /></button>
              </div>
              <p className="text-m-2 text-ink-2">When the source observed the claim, in UTC.</p>
              <ClaimActivityCalendar
                nodes={nodes}
                selectedDay={dateFilter.from === dateFilter.to ? dateFilter.from : ""}
                onSelect={(day) => setDateFilter({ from: day, to: day, days: 0 })}
              />
              <div className="timeline-date-presets">
                {DATE_PRESETS.map(({ label, days }) => (
                  <button key={days} type="button" className="timeline-date-option"
                    aria-pressed={dateFilter.days === days && !dateFilter.from && !dateFilter.to}
                    onClick={() => setDateFilter({ from: "", to: "", days })}>
                    {label}
                  </button>
                ))}
              </div>
              <div className="grid grid-cols-2 gap-2">
                <label className="min-w-0 text-m-2">From
                  <input type="date" className="field" value={dateFilter.from} max={dateFilter.to || undefined}
                    onChange={(e) => {
                      const from = e.target.value;
                      setDateFilter(({ to }) => ({ from, to: from && to < from ? "" : to, days: 0 }));
                    }} />
                </label>
                <label className="min-w-0 text-m-2">Through
                  <input type="date" className="field" value={dateFilter.to} min={dateFilter.from || undefined}
                    onChange={(e) => {
                      const to = e.target.value;
                      setDateFilter(({ from }) => ({ from: to && from > to ? "" : from, to, days: 0 }));
                    }} />
                </label>
              </div>
            </div>
          </details>
        )}
        {toolbarAction}
        </div>
      </div>

      {compact ? (
        <div className="min-h-0 flex-1 overflow-auto bg-gradient-to-b from-surface via-surface to-surface-raised/30">
          {sections.length === 0 ? (
            <TimelineEmptyState
              hasFilters={hasFilters}
              onClear={clearFilters}
            />
          ) : (
            <div className="grid gap-2 p-2.5">
              {sections.map((section) => (
                <section key={section.subject} className="timeline-section">
                   <header className="px-3 py-2.5">
                     <TimelineSubject section={section} />
                  </header>

                  <div className="space-y-2 px-2.5 pt-0.5 pb-2.5">
                    {section.placed.map((placed) => {
                      const { claim } = placed;
                      const isSelected = selectedClaimId === claim.id;
                      const isHighlighted = highlightedClaimId === claim.id;
                      const isSuperseded =
                        supersededIds.has(claim.id) ||
                        (claim.status === "HISTORICAL" &&
                          Boolean(claim.valid_to));
                      const tone = toneFor(claim, isSuperseded);
                      const confPct = Math.round(
                        Math.max(0, Math.min(1, claim.effective_confidence)) *
                          100
                      );

                      return (
                        <button
                          key={claim.id}
                          type="button"
                          data-status={claim.status}
                          aria-pressed={isSelected}
                          onClick={() => onSelectClaim(claim.id)}
                          onMouseEnter={(e) => showHover(e, claim.id)}
                          onFocus={(e) => showHoverAtFocus(e, claim.id)}
                          onMouseLeave={() => setHover(null)}
                          onBlur={() => setHover(null)}
                          className={cn(
                            "timeline-claim group relative w-full cursor-pointer overflow-hidden rounded-[0.7rem] border border-l-[3px] px-3 py-2 text-left transition-shadow",
                            tone.card,
                            isSelected
                              ? "border-ink ring-2 ring-status-current/35"
                              : "hover:border-ink hover:shadow-[var(--shadow-soft)]",
                            isHighlighted && "ring-2 ring-lime/60",
                            placed.isFutureOfPlayhead &&
                              "opacity-45 saturate-50"
                          )}
                        >
                          <div className="flex min-w-0 items-center gap-1.5">
                            <span
                              className={cn(
                                "truncate font-mono text-[0.6875rem] font-semibold uppercase tracking-[0.025em]",
                                tone.text
                              )}
                            >
                              {getStatusLabel(meta, claim.status)}
                            </span>
                            <span className="truncate font-mono text-[0.6875rem] text-ink-3">
                              {claim.predicate.replaceAll("_", " ")}
                            </span>
                            {placed.isOpenEnded && (
                              <span className="flex shrink-0 items-center gap-1 font-mono text-[0.625rem] uppercase tracking-[0.025em] text-status-current">
                                <span className="live-dot h-1 w-1 [&::after]:hidden" />
                              </span>
                            )}
                            <span className="ml-auto shrink-0 font-mono text-[0.6875rem] tabular-nums text-ink-2">
                              {confPct}%
                            </span>
                          </div>

                          <div
                            className={cn(
                              "mt-1 truncate font-serif text-m0 font-semibold leading-snug text-ink",
                              tone.object
                            )}
                          >
                            {claim.object}
                          </div>

                          <div className="mt-1.5 flex items-center gap-2">
                            <div className="relative h-[3px] min-w-0 flex-1 overflow-hidden rounded-full bg-rule/40">
                              <div
                                className={cn(
                                  "absolute inset-y-0 rounded-full",
                                  tone.meter
                                )}
                                style={{
                                  left: `${placed.leftPct}%`,
                                  width: `${placed.widthPct}%`,
                                }}
                              />
                              {playheadPct !== null && (
                                <div
                                  className="absolute inset-y-[-2px] w-px bg-status-current"
                                  style={{ left: `${playheadPct}%` }}
                                />
                              )}
                            </div>
                            <span className="shrink-0 font-mono text-[0.6875rem] tabular-nums text-ink-3">
                              {windowLabel(claim)}
                            </span>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </section>
              ))}
            </div>
          )}
        </div>
      ) : (
        <>
          <div className="relative flex min-h-0 flex-1 flex-col overflow-auto">
            {/* Calendar axis */}
            <div
              className="timeline-calendar sticky top-0 z-30 grid shrink-0 border-b border-rule/70"
              style={{ gridTemplateColumns: LANE_GRID }}
            >
               <div className="timeline-subject-heading flex flex-col justify-center gap-0.5 border-r border-rule/70 px-3.5 py-2">
                <span className="font-mono text-[0.6875rem] uppercase tracking-[0.04em] text-ink-3">
                  Subject
                </span>
                <span className="truncate font-mono text-[0.6875rem] tabular-nums text-ink-2">
                  {rangeLabel}
                </span>
              </div>

              <div
                ref={axisRef}
                className={cn(
                  "relative h-[46px] touch-none select-none",
                  onPlayheadChange ? "cursor-ew-resize" : "cursor-default"
                )}
                title={
                  onPlayheadChange ? "Drag to travel in time" : undefined
                }
                onPointerDown={(e) => {
                  if (!onPlayheadChange) return;
                  setDraggingPlayhead(true);
                  e.currentTarget.setPointerCapture(e.pointerId);
                  updatePlayheadFromClientX(e.clientX);
                }}
                onPointerMove={(e) => {
                  if (!draggingPlayhead) return;
                  updatePlayheadFromClientX(e.clientX);
                }}
                onPointerUp={() => setDraggingPlayhead(false)}
                onPointerCancel={() => setDraggingPlayhead(false)}
              >
                <div className="pointer-events-none absolute inset-x-0 bottom-0 h-px bg-rule" />

                {ticks.map((tick) => (
                  <div
                    key={`${tick.ms}-${tick.kind}`}
                    className="pointer-events-none absolute bottom-0"
                    style={{ left: `${tick.pct}%` }}
                  >
                    <span
                      className={cn(
                        "absolute bottom-0 w-px",
                        tick.kind === "now"
                          ? "h-2.5 bg-status-current"
                          : "h-1.5 bg-rule-strong"
                      )}
                    />
                    <span
                      className={cn(
                        "absolute bottom-[8px] whitespace-nowrap rounded-md px-1.5 py-0.5 font-mono text-[0.6875rem] tabular-nums",
                        tick.kind === "now"
                          ? "bg-status-current font-semibold text-surface-raised"
                          : "timeline-month-label text-ink-2",
                        tick.kind === "now" && "uppercase tracking-[0.08em]"
                      )}
                      style={{
                        transform:
                          tick.kind === "now"
                            ? "translateX(-100%) translateX(-2px)"
                            : tick.pct < 6
                              ? "translateX(4px)"
                              : "translateX(-50%)",
                      }}
                    >
                      {tick.label}
                    </span>
                  </div>
                ))}

                {playheadPct !== null && (
                  <div
                    className="pointer-events-none absolute top-1 z-30"
                    style={{
                      left: `${playheadPct}%`,
                      transform:
                        playheadPct < 12
                          ? "translateX(0)"
                          : playheadPct > 88
                            ? "translateX(-100%)"
                            : "translateX(-50%)",
                    }}
                  >
                    <span className="inline-flex items-center gap-1 rounded-[4px] border border-status-current/30 bg-status-current px-1.5 py-0.5 font-mono text-[8.5px] font-semibold uppercase tracking-[0.05em] text-surface-raised shadow-[var(--shadow-soft)]">
                      <span className="h-1 w-1 rounded-full bg-lime" />
                      as_of
                      <span className="tabular-nums opacity-75">
                        {formatAbsDate(
                          new Date(playheadMs ?? nowMs).toISOString()
                        )
                          .split(" ")
                          .slice(0, 2)
                          .join(" ")}
                      </span>
                    </span>
                  </div>
                )}
              </div>
            </div>

            {/* Lanes */}
            <div className="relative flex-1">
              {/* Month shading + grid */}
              <div
                className="pointer-events-none absolute inset-0 z-0 grid"
                style={{ gridTemplateColumns: LANE_GRID }}
              >
                <div className="border-r border-rule/50 bg-gradient-to-r from-ground/60 via-ground/25 to-transparent" />
                <div className="relative overflow-hidden">
                  {monthBands.map((band) => (
                    <div
                      key={band.key}
                      className={cn(
                        "absolute inset-y-0",
                        band.shade ? "timeline-month-band" : "bg-transparent"
                      )}
                      style={{
                        left: `${band.left}%`,
                        width: `${band.width}%`,
                      }}
                    />
                  ))}
                  {weekGrid.map((left) => (
                    <div key={left} className="timeline-week-line" style={{ left: `${left}%` }} />
                  ))}
                  {ticks
                    .filter((tick) => tick.kind !== "now")
                    .map((tick) => (
                      <div
                        key={`grid-${tick.ms}`}
                        className="absolute inset-y-0 border-l border-rule/35"
                        style={{ left: `${tick.pct}%` }}
                      />
                    ))}
                  <div
                    className="absolute inset-y-0 border-l border-dashed border-status-current/60"
                    style={{ left: `${nowPct}%` }}
                  />
                </div>
              </div>

              {sections.length === 0 ? (
                <TimelineEmptyState
                  hasFilters={hasFilters}
                  onClear={clearFilters}
                />
              ) : (
                <div className="relative z-10">
                  {sections.map((section) => {
                    const sectionHeight =
                      section.trackCount * ROW_HEIGHT + LANE_PAD_Y * 2;
                    const sectionEndLabel = section.hasOpenEnd
                      ? "now"
                      : monthYear(section.lastMs);

                    return (
                      <div
                        key={section.subject}
                        className="timeline-lane grid"
                        data-active={section.placed.some(({ claim }) => claim.id === selectedClaimId)}
                        style={{ gridTemplateColumns: LANE_GRID }}
                      >
                         <div className="timeline-lane-label border-r border-rule/50 px-3">
                           <TimelineSubject section={section} />
                           {section.trackCount > 1 && <p className="timeline-subject-range">
                             {monthYear(section.firstMs)} – {sectionEndLabel}
                           </p>}
                        </div>

                        <div
                          className="relative"
                          style={{ height: `${sectionHeight}px` }}
                        >
                          {section.placed.map((placed) => {
                            const { claim } = placed;
                            const isSelected = selectedClaimId === claim.id;
                            const isHighlighted =
                              highlightedClaimId === claim.id;
                            const isSuperseded =
                              supersededIds.has(claim.id) ||
                              (claim.status === "HISTORICAL" &&
                                Boolean(claim.valid_to));
                            const confPct = Math.round(
                              Math.max(
                                0,
                                Math.min(1, claim.effective_confidence)
                              ) * 100
                            );
                            const dimmed = placed.isFutureOfPlayhead;
                            const endPct = Math.min(
                              100,
                              placed.leftPct + placed.widthPct
                            );
                            const labelLeftPct = placed.flipsLeft
                              ? Math.max(
                                  0,
                                  placed.leftPct - placed.labelWidthPct
                                )
                              : placed.leftPct;
                            const hitLeftPct = Math.min(labelLeftPct, placed.leftPct);
                            const hitWidthPct = Math.max(endPct, labelLeftPct + placed.labelWidthPct) - hitLeftPct;
                            const asHitPercent = (value: number) => (value / hitWidthPct) * 100;
                            const predicate = claim.predicate.replaceAll("_", " ");
                            const status = getStatusLabel(meta, claim.status);

                            return (
                                <button
                                  key={claim.id}
                                  type="button"
                                  data-status={claim.status}
                                  data-highlighted={isHighlighted}
                                  aria-label={`${claim.subject}: ${predicate} ${claim.object}, ${status}, ${windowLabel(claim)}`}
                                  aria-pressed={isSelected}
                                  onClick={() => onSelectClaim(claim.id)}
                                  onMouseEnter={(e) =>
                                    showHover(e, claim.id)
                                  }
                                  onFocus={(e) =>
                                    showHoverAtFocus(e, claim.id)
                                  }
                                  onMouseLeave={() => setHover(null)}
                                  onBlur={() => setHover(null)}
                                  style={{
                                    top: `${
                                      LANE_PAD_Y +
                                      placed.track * ROW_HEIGHT +
                                      LABEL_TOP
                                    }px`,
                                    left: `${hitLeftPct}%`,
                                    width: `${hitWidthPct}%`,
                                  }}
                                  className={cn(
                                    "timeline-appointment timeline-appointment-tone absolute z-10",
                                    isSelected ? "z-30" : "hover:z-20",
                                    dimmed && "opacity-40 saturate-50"
                                  )}
                                >
                                  {placed.widthPct > 0 && (
                                    <>
                                      <span aria-hidden="true" className="timeline-duration" style={{
                                        left: `${asHitPercent(placed.leftPct - hitLeftPct)}%`,
                                        width: `${asHitPercent(placed.widthPct)}%`,
                                      }} />
                                      <span aria-hidden="true" className="timeline-duration-end" style={{ left: `${asHitPercent(endPct - hitLeftPct)}%` }} />
                                    </>
                                  )}
                                  <span className="timeline-appointment-label" style={{
                                    left: `${asHitPercent(labelLeftPct - hitLeftPct)}%`,
                                    width: `${asHitPercent(placed.labelWidthPct)}%`,
                                  }}>
                                    <span className="timeline-appointment-dot" />
                                    <strong className={cn("truncate", isSuperseded && "line-through")}>{claim.object}</strong>
                                    <span className="timeline-appointment-detail truncate">{placed.scopeLabel || predicate}</span>
                                    <span className="timeline-appointment-score" title="Effective confidence">{confPct}%</span>
                                  </span>
                                </button>
                            );
                          })}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {/* Playhead across all lanes */}
              {playheadPct !== null && (
                <div
                  className="pointer-events-none absolute inset-0 z-20 grid"
                  style={{ gridTemplateColumns: LANE_GRID }}
                >
                  <div />
                  <div className="relative">
                    <div
                      className="absolute inset-y-0 w-px bg-status-current shadow-[0_0_12px_-2px_var(--status-current)]"
                      style={{ left: `${playheadPct}%` }}
                    />
                    <div
                      className="absolute inset-y-0 right-0 border-l border-status-current/35"
                      style={{
                        left: `${playheadPct}%`,
                        backgroundImage:
                          "repeating-linear-gradient(-45deg, transparent 0 9px, color-mix(in oklab, var(--status-current) 14%, transparent) 9px 10px)",
                        maskImage:
                          "linear-gradient(to right, rgba(0,0,0,0.9), rgba(0,0,0,0.35) 60%, transparent 100%)",
                        WebkitMaskImage:
                          "linear-gradient(to right, rgba(0,0,0,0.9), rgba(0,0,0,0.35) 60%, transparent 100%)",
                      }}
                    >
                      {playheadPct < 78 && (
                        <span className="absolute top-2 right-2.5 inline-flex items-center gap-1.5 rounded-full border border-status-current/25 bg-surface-raised/90 px-2 py-0.5 font-mono text-[8px] uppercase tracking-[0.12em] text-ink-2 shadow-[var(--shadow-hair)] backdrop-blur-sm">
                          <span className="h-1 w-1 rounded-full bg-status-current" />
                          not yet known
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {/* Conflict & dependency connectors */}
              {coordinates.totalHeightPx > 0 &&
                (conflictLinks.length > 0 || dependencyLinks.length > 0) && (
                  <div
                    className="pointer-events-none absolute inset-0 z-[2] grid"
                    style={{ gridTemplateColumns: LANE_GRID }}
                  >
                    <div />
                    <svg
                      className="w-full"
                      style={{ height: coordinates.totalHeightPx }}
                      viewBox={`0 0 1000 ${coordinates.totalHeightPx}`}
                      preserveAspectRatio="none"
                    >
                      <defs>
                        <marker
                          id="timeline-arrow-conflict"
                          viewBox="0 0 10 10"
                          refX="8"
                          refY="5"
                          markerWidth="5"
                          markerHeight="5"
                          orient="auto-start-reverse"
                        >
                          <path
                            d="M 0 1 L 10 5 L 0 9 z"
                            fill="var(--status-rejected)"
                          />
                        </marker>
                        <marker
                          id="timeline-arrow-dependency"
                          viewBox="0 0 10 10"
                          refX="8"
                          refY="5"
                          markerWidth="5"
                          markerHeight="5"
                          orient="auto-start-reverse"
                        >
                          <path
                            d="M 0 1 L 10 5 L 0 9 z"
                            fill="var(--ink-3)"
                          />
                        </marker>
                      </defs>

                      {conflictLinks.map((edge, index) => {
                        const source = coordinates.map.get(edge.from_id);
                        const target = coordinates.map.get(edge.to_id);
                        if (!source || !target) return null;
                        const x1 = source.leftPct * 10;
                        const x2 = target.leftPct * 10;
                        const elbow = Math.max(4, Math.min(x1, x2) - 14);
                        const focused =
                          !activeFocusId ||
                          activeFocusId === edge.from_id ||
                          activeFocusId === edge.to_id;
                        return (
                          <path
                            key={`c-${index}-${edge.from_id}-${edge.to_id}`}
                            d={`M ${x1} ${source.yPx} L ${elbow} ${source.yPx} L ${elbow} ${target.yPx} L ${x2} ${target.yPx}`}
                            fill="none"
                            stroke="var(--status-rejected)"
                            strokeWidth={focused ? 1.6 : 1}
                            strokeDasharray={
                              edge.kind === "CONTRADICTS" ? "3 3" : undefined
                            }
                            strokeLinejoin="round"
                            markerEnd="url(#timeline-arrow-conflict)"
                            opacity={focused ? 0.9 : 0.16}
                          />
                        );
                      })}

                      {dependencyLinks.map((edge, index) => {
                        const source = coordinates.map.get(edge.from_id);
                        const target = coordinates.map.get(edge.to_id);
                        if (!source || !target) return null;
                        const x1 = source.leftPct * 10;
                        const x2 = target.leftPct * 10;
                        const elbow = Math.max(4, Math.min(x1, x2) - 22);
                        const focused =
                          !activeFocusId ||
                          activeFocusId === edge.from_id ||
                          activeFocusId === edge.to_id;
                        return (
                          <path
                            key={`d-${index}-${edge.from_id}-${edge.to_id}`}
                            d={`M ${x1} ${source.yPx} L ${elbow} ${source.yPx} L ${elbow} ${target.yPx} L ${x2} ${target.yPx}`}
                            fill="none"
                            stroke="var(--ink-3)"
                            strokeWidth={1}
                            strokeDasharray="2 3"
                            strokeLinejoin="round"
                            markerEnd="url(#timeline-arrow-dependency)"
                            opacity={focused ? 0.65 : 0.12}
                          />
                        );
                      })}
                    </svg>
                  </div>
                )}
            </div>
          </div>

          <footer className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-1 border-t border-rule bg-surface-raised/75 px-4 py-2 font-mono text-[0.6875rem] text-ink-2">
            <span className="inline-flex items-center gap-1.5">
              <span className="timeline-appointment-tone timeline-appointment-dot" data-status="CURRENT" />
              Current
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="timeline-appointment-tone timeline-appointment-dot" data-status="HISTORICAL" />
              <span title="This claim was valid in the past">Historical</span>
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="timeline-appointment-tone timeline-appointment-dot" data-status="QUARANTINED" />
              <span title="Held for review">Quarantined</span>
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="timeline-appointment-tone timeline-appointment-dot" data-status="SCOPED" />
              <span title="Applies only in a specific context">Scoped</span>
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-1.5 w-1.5 rounded-full bg-status-rejected" />
              Conflict
            </span>
            <span className="inline-flex items-center gap-1.5">
               <span className="h-1.5 w-1.5 rounded-full bg-status-current" />
              Now
            </span>
            <span className="ml-auto italic text-ink-3">
              Bars show when each claim was valid · Select a claim to inspect it
            </span>
          </footer>
        </>
      )}

      {/* Hover dossier */}
      {hoveredClaim && hover && (
        <div
          role="tooltip"
          className="pointer-events-none fixed z-[70] w-[292px] rounded-[10px] border border-rule bg-surface-raised/95 p-3 shadow-[var(--shadow-float)] backdrop-blur-md"
          style={{ left: tooltipPosition.left, top: tooltipPosition.top }}
        >
          <div className="flex items-center justify-between gap-2">
            <span
              className={cn(
                "inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 font-mono text-[0.6875rem] uppercase tracking-[0.025em]",
                toneFor(
                  hoveredClaim,
                  supersededIds.has(hoveredClaim.id) ||
                    (hoveredClaim.status === "HISTORICAL" &&
                      Boolean(hoveredClaim.valid_to))
                ).pill
              )}
            >
              <span
                className={cn(
                  "h-1.5 w-1.5 rounded-full",
                  toneFor(
                    hoveredClaim,
                    supersededIds.has(hoveredClaim.id) ||
                      (hoveredClaim.status === "HISTORICAL" &&
                        Boolean(hoveredClaim.valid_to))
                  ).dot
                )}
              />
              {getStatusLabel(meta, hoveredClaim.status)}
            </span>
            <span className="font-mono text-[0.6875rem] tabular-nums text-ink-2">
              conf {hoveredClaim.effective_confidence.toFixed(2)}
            </span>
          </div>

          <div className="mt-2 truncate font-mono text-[0.6875rem] tracking-[0.025em] text-ink-3">
            {hoveredClaim.subject} · {hoveredClaim.predicate}
          </div>
          <div className="mt-0.5 font-serif text-[15px] leading-snug font-semibold text-ink">
            {hoveredClaim.object}
          </div>

          <div className="mt-2 grid grid-cols-2 gap-2 border-t border-rule/60 pt-2">
            <div>
              <div className="font-mono text-[0.6875rem] uppercase tracking-[0.025em] text-ink-3">
                Valid from
              </div>
              <div className="font-mono text-m-2 tabular-nums text-ink">
                {formatAbsDate(hoveredClaim.valid_from)}
              </div>
            </div>
            <div>
              <div className="font-mono text-[0.6875rem] uppercase tracking-[0.025em] text-ink-3">
                Valid to
              </div>
              <div className="font-mono text-m-2 tabular-nums text-ink">
                {hoveredClaim.valid_to
                  ? formatAbsDate(hoveredClaim.valid_to)
                  : "open → now"}
              </div>
            </div>
          </div>

          <div className="mt-2 flex items-center justify-between gap-2 border-t border-rule/60 pt-1.5 font-mono text-[0.6875rem] text-ink-3">
            <span className="truncate">{hoveredClaim.source_name}</span>
            <span className="shrink-0">
              {hoveredClaim.scope &&
              Object.keys(hoveredClaim.scope).length > 0
                ? formatScope(hoveredClaim.scope)
                : "global"}
            </span>
            <span className="shrink-0">v{hoveredClaim.version}</span>
          </div>
        </div>
      )}
    </div>
  );
}

function TimelineEmptyState({
  hasFilters,
  onClear,
}: {
  hasFilters: boolean;
  onClear: () => void;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 p-10 text-center">
      <Layers className="h-5 w-5 text-ink-3" />
      <p className="font-serif text-m0 font-semibold text-ink">
        {hasFilters ? "No claims match this filter" : "No claims in view"}
      </p>
      <p className="max-w-xs text-m-1 text-ink-2">
        {hasFilters
          ? "Clear the status chips or search to see every belief again."
          : "Adjust the filters above to bring beliefs back into view."}
      </p>
      {hasFilters && (
        <button
          type="button"
          onClick={onClear}
          className="chip mt-1 cursor-pointer transition-colors hover:border-ink hover:text-ink"
        >
          Clear filters
        </button>
      )}
    </div>
  );
}
