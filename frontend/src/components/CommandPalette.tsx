import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowRight,
  BarChart3,
  FlaskConical,
  GitBranch,
  History,
  Inbox,
  RotateCcw,
  ScrollText,
  Search,
  ShieldCheck,
  Sparkles,
  TrendingDown,
  X,
  type LucideIcon,
} from "lucide-react";

import type { NavPageId } from "@/store/uiStore";
import { IS_HOSTED_DEMO } from "@/lib/api";
import { cn } from "@/lib/utils";

export interface CommandItem {
  id: string;
  group: "Navigate" | "Actions";
  label: string;
  hint: string;
  shortcut?: string;
  icon: LucideIcon;
  onSelect: () => void;
}

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  onNavigate: (page: NavPageId) => void;
  canEdit: boolean;
  onSeedDemo: () => void;
  onResetWorld: () => void;
}

export function CommandPalette(props: CommandPaletteProps) {
  if (!props.open) return null;
  return <CommandPaletteInner {...props} />;
}

function CommandPaletteInner({
  onClose,
  onNavigate,
  canEdit,
  onSeedDemo,
  onResetWorld,
}: CommandPaletteProps) {
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const items: CommandItem[] = useMemo(
    () => ([
      {
        id: "nav-live-graph",
        group: "Navigate",
        label: "Belief Timeline",
        hint: "Browse claims by date or see how they are linked",
        shortcut: "1",
        icon: GitBranch,
        onSelect: () => onNavigate("live-graph"),
      },
      {
        id: "nav-time-travel",
        group: "Navigate",
        label: "Time Travel",
        hint: "Ask what MemoryMesh knew on a past date",
        shortcut: "2",
        icon: History,
        onSelect: () => onNavigate("time-travel"),
      },
      {
        id: "nav-decision-log",
        group: "Navigate",
        label: "Decision log",
        hint: "See why a claim was added, replaced, or held for review",
        shortcut: "3",
        icon: ScrollText,
        onSelect: () => onNavigate("decision-log"),
      },
      {
        id: "nav-review-queue",
        group: "Navigate",
        label: "Review Queue",
        hint: "Resolve claims held for review",
        shortcut: "4",
        icon: Inbox,
        onSelect: () => onNavigate("review-queue"),
      },
      {
        id: "nav-sources-trust",
        group: "Navigate",
        label: "Sources & Trust",
        hint: "See trust scores and how feedback changes them",
        shortcut: "5",
        icon: ShieldCheck,
        onSelect: () => onNavigate("sources-trust"),
      },
      {
        id: "nav-confidence",
        group: "Navigate",
        label: "Claim confidence",
        hint: "See how claim confidence changes as evidence ages",
        shortcut: "6",
        icon: TrendingDown,
        onSelect: () => onNavigate("confidence"),
      },
      {
        id: "nav-benchmark",
        group: "Navigate",
        label: "Benchmark results",
        hint: "Compare test results in ConflictBench-mini",
        shortcut: "7",
        icon: BarChart3,
        onSelect: () => onNavigate("benchmark"),
      },
      {
        id: "nav-playground",
        group: "Navigate",
        label: "Playground",
        hint: "Ask three systems the same question and compare answers",
        shortcut: "8",
        icon: FlaskConical,
        onSelect: () => onNavigate("playground"),
      },
      {
        id: "act-seed",
        group: "Actions",
        label: "Load examples",
        hint: "Add sample claims to the workspace",
        icon: Sparkles,
        onSelect: onSeedDemo,
      },
      {
        id: "act-reset",
        group: "Actions",
        label: "Reset workspace",
        hint: "Clear all claims, decisions, review queue, and trust",
        icon: RotateCcw,
        onSelect: onResetWorld,
      },
    ] satisfies CommandItem[]).filter(({ id, group }) =>
      (canEdit || group !== "Actions") && (!IS_HOSTED_DEMO || id !== "nav-playground")
    ),
    [canEdit, onNavigate, onResetWorld, onSeedDemo]
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (it) =>
        it.label.toLowerCase().includes(q) ||
        it.hint.toLowerCase().includes(q) ||
        it.group.toLowerCase().includes(q)
    );
  }, [items, query]);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        setActiveIndex((i) => Math.min(filtered.length - 1, i + 1));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setActiveIndex((i) => Math.max(0, i - 1));
      } else if (e.key === "Enter" && filtered[activeIndex]) {
        e.preventDefault();
        filtered[activeIndex].onSelect();
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeIndex, filtered, onClose]);

  const groups: CommandItem["group"][] = ["Navigate", "Actions"];

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Command palette"
      className="fixed inset-0 z-50 flex items-start justify-center bg-spine/50 p-4 pt-[12vh] backdrop-blur-[3px]"
      onClick={onClose}
    >
      <div
        className="glass-heavy w-full max-w-xl overflow-hidden rounded-[10px] text-ink"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 border-b border-rule/80 px-4 py-3">
          <Search className="h-4 w-4 shrink-0 text-status-current" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActiveIndex(0);
            }}
            placeholder="Jump to a ledger view or run an action…"
            className="w-full bg-transparent font-sans text-m0 text-ink placeholder:text-ink-3 focus:outline-none"
          />
          <button
            type="button"
            aria-label="Close command palette"
            onClick={onClose}
            className="rounded-[4px] p-1 text-ink-3 transition-colors hover:bg-surface-alt hover:text-ink"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-[52vh] overflow-y-auto px-2 py-2">
          {filtered.length === 0 ? (
            <div className="px-4 py-8 text-center">
              <p className="font-serif text-m0 italic text-ink-2">
                No command matches “{query}”.
              </p>
              <p className="mt-1 font-mono text-m-2 uppercase tracking-[0.1em] text-ink-3">
                Try “timeline”, “trust”, or “seed”
              </p>
            </div>
          ) : (
            groups.map((group) => {
              const groupItems = filtered.filter((it) => it.group === group);
              if (groupItems.length === 0) return null;
              return (
                <div key={group} className="mb-1">
                  <div className="px-2 pb-1 pt-2 font-mono text-[9.5px] uppercase tracking-[0.18em] text-ink-3">
                    {group}
                  </div>
                  {groupItems.map((item) => {
                    const idx = filtered.indexOf(item);
                    const selected = idx === activeIndex;
                    const Icon = item.icon;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onMouseEnter={() => setActiveIndex(idx)}
                        onClick={() => {
                          item.onSelect();
                          onClose();
                        }}
                        className={cn(
                          "group flex w-full items-center gap-3 rounded-[5px] px-2.5 py-2 text-left transition-colors duration-100",
                          selected ? "bg-spine text-cream" : "text-ink hover:bg-surface-alt"
                        )}
                      >
                        <span
                          className={cn(
                            "flex h-7 w-7 shrink-0 items-center justify-center rounded-[4px] border",
                            selected
                              ? "border-cream/20 bg-white/10 text-lime"
                              : "border-rule bg-surface-raised text-ink-2"
                          )}
                        >
                          <Icon className="h-3.5 w-3.5" />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block text-m-1 font-semibold">
                            {item.label}
                          </span>
                          <span
                            className={cn(
                              "mt-0.5 block truncate text-m-2",
                              selected ? "text-cream-dim" : "text-ink-2"
                            )}
                          >
                            {item.hint}
                          </span>
                        </span>
                        {item.shortcut ? (
                          <kbd
                            className={cn(
                              selected && "border-cream/25 bg-white/10 text-cream-dim"
                            )}
                          >
                            {item.shortcut}
                          </kbd>
                        ) : (
                          <ArrowRight
                            className={cn(
                              "h-3.5 w-3.5 shrink-0 transition-transform group-hover:translate-x-0.5",
                              selected ? "text-lime" : "text-ink-3"
                            )}
                          />
                        )}
                      </button>
                    );
                  })}
                </div>
              );
            })
          )}
        </div>

        <div className="flex items-center justify-between gap-3 border-t border-rule/80 bg-surface-alt/60 px-4 py-2 font-mono text-[9.5px] uppercase tracking-[0.12em] text-ink-3">
          <div className="flex items-center gap-3">
            <span className="flex items-center gap-1">
              <kbd>↑</kbd>
              <kbd>↓</kbd> navigate
            </span>
            <span className="flex items-center gap-1">
              <kbd>↵</kbd> select
            </span>
          </div>
          <span className="flex items-center gap-1">
            <kbd>esc</kbd> close
          </span>
        </div>
      </div>
    </div>
  );
}
