import { useEffect, useRef, useState, type CSSProperties } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  BarChart3,
  Clock3,
  ChevronDown,
  Command,
  Database,
  FlaskConical,
  GitBranch,
  History,
  Inbox,
  PanelLeft,
  PanelRight,
  ScrollText,
  Search,
  ShieldCheck,
  TrendingDown,
  type LucideIcon,
} from "lucide-react";

import { CommandPalette } from "@/components/CommandPalette";
import { AskMemory } from "@/components/AskMemory";
import { INSPECTOR_ID, INSPECTOR_TOGGLE_ID } from "@/components/InspectorDock";
import { SidebarResizeHandle, useSidebarWidth } from "@/components/SidebarResizeHandle";
import { ToastContainer } from "@/components/ToastContainer";
import { Skeleton } from "@/components/ui/skeleton";
import { useDecisionStream } from "@/hooks/useDecisionStream";
import {
  API_BASE_URL,
  IS_HOSTED_DEMO,
  fetchHealth,
  fetchMeta,
  fetchReviewQueue,
  resetDemoWorld,
  seedDemoWorld,
} from "@/lib/api";
import { cn } from "@/lib/utils";
import { BenchmarkPage } from "@/pages/BenchmarkPage";
import { ConfidencePage } from "@/pages/ConfidencePage";
import { DecisionLogPage } from "@/pages/DecisionLogPage";
import { LiveGraphPage } from "@/pages/LiveGraphPage";
import { PlaygroundPage } from "@/pages/PlaygroundPage";
import { ReviewQueuePage } from "@/pages/ReviewQueuePage";
import { SourcesTrustPage } from "@/pages/SourcesTrustPage";
import { TimeTravelPage } from "@/pages/TimeTravelPage";
import { useUIStore, type NavPageId } from "@/store/uiStore";

interface NavItem {
  id: NavPageId;
  label: string;
  icon: LucideIcon;
  description: string;
  group: "Memory" | "Evidence" | "Evaluation";
}

const NAV_ITEMS = ([
  { id: "live-graph", label: "Timeline", icon: GitBranch, description: "Explore claims and their links", group: "Memory" },
  { id: "time-travel", label: "Time Travel", icon: History, description: "See what was known on a past date", group: "Memory" },
  { id: "decision-log", label: "Decisions", icon: ScrollText, description: "See why claims changed", group: "Memory" },
  { id: "review-queue", label: "Review", icon: Inbox, description: "Resolve claims flagged for review", group: "Evidence" },
  { id: "sources-trust", label: "Sources", icon: ShieldCheck, description: "See how much weight each source carries", group: "Evidence" },
  { id: "confidence", label: "Confidence", icon: TrendingDown, description: "See how confidence changes over time", group: "Evidence" },
  { id: "benchmark", label: "Benchmarks", icon: BarChart3, description: "Check how each system performed in tests", group: "Evaluation" },
  { id: "playground", label: "Playground", icon: FlaskConical, description: "Compare answers from three systems", group: "Evaluation" },
] satisfies NavItem[]).filter(({ id }) => !IS_HOSTED_DEMO || id !== "playground");

const NAV_GROUPS = ["Memory", "Evidence", "Evaluation"] as const;
const NAV_WIDTH = 214;
const NAV_MIN = 168;
const NAV_MAX = 310;

/** Small self-contained clock so the shell does not re-render every second. */
function LedgerClock() {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const date = new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  })
    .format(now)
    .toUpperCase();
  const time = new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
    timeZone: "UTC",
  }).format(now);

  return (
    <span className="flex items-center gap-1.5 tabular-nums" title="Current UTC time">
      <Clock3 className="h-3 w-3 text-status-current" />
      {date}
      <span className="text-rule-strong">·</span>
      {time} UTC
    </span>
  );
}

export function AppShell() {
  useDecisionStream();

  const queryClient = useQueryClient();
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [compactRail, setCompactRail] = useState(false);
  const [savedNavWidth, setNavWidth] = useSidebarWidth("memorymesh-navigation-width", NAV_WIDTH);
  const navWidth = Math.min(NAV_MAX, Math.max(NAV_MIN, savedNavWidth));
  const [resizingRail, setResizingRail] = useState(false);
  const pagesRef = useRef<HTMLDetailsElement>(null);
  const pagesTrigger = useRef<HTMLElement>(null);

  const activePage = useUIStore((s) => s.activePage);
  const setActivePage = useUIStore((s) => s.setActivePage);
  const sseStatus = useUIStore((s) => s.sseStatus);
  const clearLiveState = useUIStore((s) => s.clearLiveState);
  const pushToast = useUIStore((s) => s.pushToast);

  const metaQuery = useQuery({
    queryKey: ["meta"],
    queryFn: fetchMeta,
    staleTime: 60_000,
    retry: 2,
  });

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    refetchInterval: 10_000,
    retry: 1,
  });

  const reviewCountQuery = useQuery({
    queryKey: ["review"],
    queryFn: fetchReviewQueue,
    staleTime: 5_000,
  });

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ["graph"] });
    void queryClient.invalidateQueries({ queryKey: ["decisions"] });
    void queryClient.invalidateQueries({ queryKey: ["sources"] });
    void queryClient.invalidateQueries({ queryKey: ["review"] });
    void queryClient.invalidateQueries({ queryKey: ["claim-history"] });
    void queryClient.invalidateQueries({ queryKey: ["confidence-curve"] });
    void queryClient.invalidateQueries({ queryKey: ["query"] });
    void queryClient.invalidateQueries({ queryKey: ["meta"] });
  };

  const seedMutation = useMutation({
    mutationFn: seedDemoWorld,
    onSuccess: (res) => {
      pushToast({
        kind: "info",
        title: "Demo ledger seeded",
        description: `Processed ${res.events_processed} events through /ingest.`,
      });
      invalidateAll();
    },
    onError: (err) => {
      pushToast({
        kind: "error",
        title: "Seed demo failed",
        description: err instanceof Error ? err.message : String(err),
      });
    },
  });

  const resetMutation = useMutation({
    mutationFn: resetDemoWorld,
    onSuccess: () => {
      clearLiveState();
      queryClient.removeQueries({ queryKey: ["claim-history"] });
      pushToast({
        kind: "info",
        title: "Ledger cleared",
        description: "Cleared claims, decisions, queue, and source trust.",
      });
      invalidateAll();
    },
    onError: (err) => {
      pushToast({
        kind: "error",
        title: "Reset failed",
        description: err instanceof Error ? err.message : String(err),
      });
    },
  });

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    const pages = pagesRef.current;
    if (!pages) return;
    const dismissOutside = (event: PointerEvent) => {
      if (!pages.contains(event.target as Node)) pages.open = false;
    };
    const dismissOnEscape = (event: KeyboardEvent) => {
      if (!pages.open || event.key !== "Escape") return;
      pages.open = false;
      pagesTrigger.current?.focus();
    };
    document.addEventListener("pointerdown", dismissOutside);
    pages.addEventListener("keydown", dismissOnEscape);
    return () => {
      document.removeEventListener("pointerdown", dismissOutside);
      pages.removeEventListener("keydown", dismissOnEscape);
    };
  }, []);

  const openReviewCount = (reviewCountQuery.data ?? []).filter(
    (item) => item.status === "OPEN"
  ).length;
  const backendReachable = healthQuery.isSuccess && !healthQuery.isError;
  const health = healthQuery.data;
  const activeProvider =
    health?.llm_active_provider ?? health?.llm_provider ?? "none";
  const llmOffline = activeProvider === "none";
  const llmFallback = Boolean(health?.llm_fallback_used) && !llmOffline;
  const llmTitle =
    health?.llm_last_error ??
    (llmFallback
      ? "The configured provider failed; a keyed fallback provider is answering."
      : `LLM provider: ${activeProvider}`);
  const meta = metaQuery.data;
  const currentPage = NAV_ITEMS.find((item) => item.id === activePage);
  const inspectorOpen = useUIStore((state) => state.inspectorOpen);
  const setInspectorOpen = useUIStore((state) => state.setInspectorOpen);
  const hasInspector = activePage === "live-graph" || activePage === "time-travel";

  return (
    <div className="mesh-shell relative h-dvh w-full overflow-hidden text-ink" data-rail={compactRail ? "compact" : "expanded"}
      data-resizing={resizingRail} data-page={activePage} data-section={currentPage?.group}
      style={{ "--navigation-width": `${navWidth}px` } as CSSProperties}>
      <aside id="workspace-sidebar" className="workspace-rail">
        <button className="rail-brand" type="button" onClick={() => setActivePage("live-graph")} aria-label="MemoryMesh home">
          <img src="/mesh-mascot.svg" width={36} height={36} alt="" className="mascot-tile" />
          <span><strong>MemoryMesh</strong><small>Memory workspace</small></span>
        </button>
        <button type="button" className="rail-search" aria-label="Open command palette" title="Quick search" onClick={() => setPaletteOpen(true)}>
          <Search aria-hidden="true" className="h-4 w-4 shrink-0" />
          <span>Quick search</span>
          <kbd>K</kbd>
        </button>
        <nav aria-label="Workspace navigation" className="rail-nav">
          {NAV_GROUPS.map((group) => (
            <div key={group} className="rail-group" data-group={group}>
              <p>{group}</p>
              {NAV_ITEMS.filter((item) => item.group === group).map(({ id, icon: Icon, label }) => (
                <button key={id} type="button" onClick={() => setActivePage(id)} aria-label={label} title={compactRail ? label : undefined}
                  className="rail-link" aria-current={activePage === id ? "page" : undefined}>
                  <Icon aria-hidden="true" className="h-4 w-4" />
                  <span>{label}</span>
                  {id === "review-queue" && openReviewCount > 0 && <small aria-label={`${openReviewCount} waiting for review`}>{openReviewCount}</small>}
                </button>
              ))}
            </div>
          ))}
        </nav>
        <div className="rail-note"><span aria-hidden="true" /> Memory ledger</div>
        {!compactRail && <SidebarResizeHandle label="Resize navigation sidebar" controls="workspace-sidebar" side="left"
          width={navWidth} min={NAV_MIN} max={NAV_MAX} defaultWidth={NAV_WIDTH}
          onResize={setNavWidth} onDragChange={setResizingRail} />}
      </aside>

      <header className="mesh-header relative z-30 shrink-0" aria-label="MemoryMesh">
        <div className="relative flex min-h-12 items-center gap-2 px-2 sm:px-3 lg:min-h-14 lg:gap-3 lg:px-4">
          <button type="button" className="mesh-jump hidden h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded-lg lg:inline-flex"
            aria-label={compactRail ? "Expand sidebar" : "Collapse sidebar"} aria-expanded={!compactRail}
            aria-controls="workspace-sidebar" onClick={() => setCompactRail((value) => !value)}>
            <PanelLeft aria-hidden="true" className="h-4 w-4" />
          </button>
          <button type="button" aria-label="MemoryMesh home" onClick={() => setActivePage("live-graph")} className="flex shrink-0 cursor-pointer items-center gap-2 rounded-lg lg:hidden">
            <img src="/mesh-mascot.svg" width={36} height={36} alt="" className="mascot-tile shrink-0" />
            <span className="font-sans text-m-1 font-semibold leading-none tracking-tight max-[369px]:hidden sm:text-m0">MemoryMesh</span>
          </button>

          {currentPage && (
            <div className="workspace-location" aria-label="Current page">
              <span>{currentPage.group}</span>
              <strong>{currentPage.label}</strong>
              <p>{currentPage.description}</p>
            </div>
          )}

          <nav
            aria-label="Pages"
            className="ml-auto flex items-center gap-1 lg:hidden"
          >
            <details ref={pagesRef} className="pages-disclosure">
              <summary ref={pagesTrigger} className="nav-pill pages-trigger">
                <span>Pages</span>
                <ChevronDown aria-hidden="true" className="h-3.5 w-3.5" />
              </summary>
              <div className="pages-panel">
                {NAV_ITEMS.map(({ id, label, icon: Icon, description, group }) => (
                  <button
                    key={id}
                    type="button"
                    className="pages-item"
                    data-group={group}
                    aria-current={activePage === id ? "page" : undefined}
                    onClick={() => {
                      setActivePage(id);
                      if (pagesRef.current) pagesRef.current.open = false;
                      pagesTrigger.current?.focus();
                    }}
                  >
                    <Icon aria-hidden="true" className="h-4 w-4 shrink-0" />
                    <span><strong>{label}</strong><small>{description}</small></span>
                    {id === "review-queue" && openReviewCount > 0 && (
                      <span className="rail-count ml-auto rounded-full px-1.5 text-m-2 font-semibold">{openReviewCount}</span>
                    )}
                  </button>
                ))}
              </div>
            </details>
          </nav>

          {/* Right rail */}
          <div className="flex shrink-0 items-center gap-1 border-l border-rule/65 pl-1.5 lg:ml-auto lg:border-l-0">
            {hasInspector && meta && <AskMemory />}
            {hasInspector && meta && (
              <button
                id={INSPECTOR_TOGGLE_ID}
                type="button"
                aria-label={inspectorOpen ? "Hide claim details" : "Show claim details"}
                title={inspectorOpen ? "Hide claim details" : "Show claim details"}
                aria-expanded={inspectorOpen}
                aria-controls={INSPECTOR_ID}
                onClick={() => setInspectorOpen(!inspectorOpen)}
                className="inspector-toggle"
              >
                <PanelRight aria-hidden="true" className="h-4 w-4 shrink-0" />
                <span className="hidden xl:inline">Details</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => setPaletteOpen(true)}
              aria-label="Open command palette"
              className="mesh-jump flex min-h-9 cursor-pointer items-center gap-2 rounded-full px-2 text-m-2 font-semibold text-ink-2 sm:px-3 lg:hidden"
            >
              <Command className="h-3 w-3" />
            </button>
          </div>
        </div>
      </header>

      {/* ── Main Workspace ───────────────────────────────────────── */}
      <main className="mesh-main relative z-10 flex min-h-0 flex-1 flex-col overflow-hidden">
        {!backendReachable && healthQuery.isError && (
          <div
            role="alert"
            className="flex items-center gap-2 border-b border-status-rejected/40 bg-status-rejected-soft px-5 py-2 font-mono text-m-2 text-status-rejected"
          >
            <span className="h-1.5 w-1.5 rounded-full bg-status-rejected" />
            {IS_HOSTED_DEMO
              ? "The hosted sample API is temporarily unreachable."
              : <>Backend unreachable at {API_BASE_URL}. Start the FastAPI server (<span className="font-semibold">make dev-backend</span>) to inspect live claims.</>}
          </div>
        )}

        {IS_HOSTED_DEMO && (
          <div role="status" className="flex items-center gap-2 border-b border-rule bg-surface-raised px-5 py-2 text-m-2 text-ink-2">
            <Database className="h-3.5 w-3.5 shrink-0 text-status-current" />
            {meta?.sandbox_available
              ? "Browser sandbox. Your claims and resets only affect this workspace. Changes expire after 7 days without edits."
              : "Read-only sample workspace. Run MemoryMesh locally to add claims, resolve reviews, or run benchmarks."}
          </div>
        )}
        {!IS_HOSTED_DEMO && health && (llmOffline || llmFallback) && (
          <div
            role="status"
            className={cn(
              "flex min-w-0 items-center gap-2 border-b px-5 py-2 text-m-2 text-ink-2",
              llmOffline ? "border-rule bg-surface-raised" : "border-status-quarantined/40 bg-status-quarantined-soft"
            )}
            title={llmTitle}
          >
            {llmOffline
              ? <Database className="h-3.5 w-3.5 shrink-0 text-status-current" />
              : <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-status-quarantined" />}
            <span className="min-w-0">
              {llmOffline
                ? "Local mode: use claim fields for exact entry. Ask memory shows matching records."
                : `Primary LLM unavailable — using ${activeProvider}.`}
            </span>
            {health.llm_last_error && (
              <span className="hidden min-w-0 truncate text-ink-3 md:inline">
                {health.llm_last_error}
              </span>
            )}
          </div>
        )}

        {metaQuery.isLoading || !meta ? (
          <div className="grid flex-1 grid-cols-12 gap-5 p-6">
            <div className="col-span-12 space-y-3 lg:col-span-8">
              <Skeleton className="h-8 w-64" />
              <Skeleton className="h-80 w-full" />
            </div>
            <div className="col-span-12 space-y-3 lg:col-span-4">
              <Skeleton className="h-8 w-40" />
              <Skeleton className="h-80 w-full" />
            </div>
          </div>
        ) : (
          <div key={activePage} className="page-enter flex min-h-0 flex-1 flex-col">
            {activePage === "live-graph" ? (
              <LiveGraphPage meta={meta} />
            ) : activePage === "time-travel" ? (
              <TimeTravelPage meta={meta} />
            ) : activePage === "decision-log" ? (
              <DecisionLogPage meta={meta} />
            ) : activePage === "review-queue" ? (
              <ReviewQueuePage meta={meta} />
            ) : activePage === "sources-trust" ? (
              <SourcesTrustPage meta={meta} />
            ) : activePage === "confidence" ? (
              <ConfidencePage meta={meta} />
            ) : activePage === "benchmark" ? (
              <BenchmarkPage meta={meta} />
            ) : (
              <PlaygroundPage meta={meta} />
            )}
          </div>
        )}
      </main>

      {/* ── Ledger footer ────────────────────────────────────────── */}
      <footer className="workspace-status relative z-20 flex min-h-8 shrink-0 flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-1 font-mono text-[0.6875rem] tracking-[0.025em] text-ink-3">
        <div className="flex items-center gap-3">
          <span className="flex items-center gap-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-status-current" />
            Decision engine
          </span>
          <span className="hidden h-2.5 w-px bg-rule sm:block" />
          <span className="hidden items-center gap-1.5 sm:flex" title={llmTitle}>
            <span
              className={cn(
                "h-1.5 w-1.5 rounded-full",
                llmOffline ? "bg-status-quarantined" : "bg-status-current"
              )}
            />
            {llmOffline ? "llm fallback" : `llm ${activeProvider}`}
          </span>
          <span className="hidden h-2.5 w-px bg-rule sm:block" />
          <span className="hidden lg:inline-flex"><LedgerClock /></span>
        </div>
        <div className="flex items-center gap-3">
          {!IS_HOSTED_DEMO && <span
            className="hidden items-center gap-1.5 sm:flex"
            title={`Event stream: ${sseStatus}`}
          >
            <span
              className={cn(
                "h-1.5 w-1.5 rounded-full",
                sseStatus === "live"
                  ? "bg-status-current"
                  : sseStatus === "reconnecting"
                    ? "bg-status-quarantined"
                    : "bg-ink-3"
              )}
            />
            {sseStatus === "live" ? "stream live" : sseStatus}
          </span>}
          <span className="hidden h-2.5 w-px bg-rule sm:block" />
           <span className="hidden md:inline">Quick search: Ctrl/⌘ K</span>
          <span className="hidden h-2.5 w-px bg-rule md:block" />
          <span>MemoryMesh</span>
        </div>
      </footer>

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onNavigate={setActivePage}
        canEdit={!IS_HOSTED_DEMO || Boolean(meta?.sandbox_available)}
        onSeedDemo={() => seedMutation.mutate()}
        onResetWorld={() => {
          if (window.confirm("Clear all claims, decisions, and source trust from this workspace?")) resetMutation.mutate();
        }}
      />
      <ToastContainer />
    </div>
  );
}
