import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  Clock,
  FlaskConical,
  GitBranch,
  Inbox,
  Radio,
  Scale,
  ShieldCheck,
} from "lucide-react";
import type { ComponentType } from "react";

import { ToastContainer } from "@/components/ToastContainer";
import { Skeleton } from "@/components/ui/skeleton";
import { useDecisionStream } from "@/hooks/useDecisionStream";
import { API_BASE_URL, fetchHealth, fetchMeta, fetchReviewQueue } from "@/lib/api";
import { cn } from "@/lib/utils";
import { ConfidencePage } from "@/pages/ConfidencePage";
import { DecisionLogPage } from "@/pages/DecisionLogPage";
import { LiveGraphPage } from "@/pages/LiveGraphPage";
import { BenchmarkPage } from "@/pages/BenchmarkPage";
import { PlaceholderPage } from "@/pages/PlaceholderPage";
import { PlaygroundPage } from "@/pages/PlaygroundPage";
import { ReviewQueuePage } from "@/pages/ReviewQueuePage";
import { SourcesTrustPage } from "@/pages/SourcesTrustPage";
import { TimeTravelPage } from "@/pages/TimeTravelPage";
import { useUIStore, type NavPageId } from "@/store/uiStore";

interface NavItem {
  id: NavPageId;
  code: string;
  label: string;
  description: string;
  endpoints: string[];
  icon: ComponentType<{ className?: string }>;
}

const NAV_ITEMS: NavItem[] = [
  {
    id: "live-graph",
    code: "01",
    label: "Live Graph",
    description:
      "React Flow memory canvas with dagre layout, SSE decision feed, and claim ingest box.",
    endpoints: ["POST /ingest", "GET /graph", "GET /stream"],
    icon: GitBranch,
  },
  {
    id: "time-travel",
    code: "02",
    label: "Time Travel",
    description:
      "Timeline slider rendering historical belief states as_of any selected timestamp.",
    endpoints: ["GET /graph?as_of=", "GET /query?as_of="],
    icon: Clock,
  },
  {
    id: "decision-log",
    code: "03",
    label: "Decision Log",
    description:
      "Auditable log of every memory decision with scores, margins, filters, and graph focus.",
    endpoints: ["GET /decisions", "GET /claims/{id}/history"],
    icon: Scale,
  },
  {
    id: "review-queue",
    code: "04",
    label: "Review Queue",
    description:
      "Side-by-side resolution cards for quarantined conflicts, poisoning attempts, and rechecks.",
    endpoints: ["GET /review", "POST /review/{id}/resolve"],
    icon: Inbox,
  },
  {
    id: "sources-trust",
    code: "05",
    label: "Sources & Trust",
    description:
      "Beta trust distribution and trust evolution curves for every registered provenance source.",
    endpoints: ["GET /sources", "POST /feedback"],
    icon: ShieldCheck,
  },
  {
    id: "confidence",
    code: "06",
    label: "Confidence",
    description:
      "Volatility decay curves and reconfirmation spikes for selected claims.",
    endpoints: ["GET /graph", "GET /claims/{id}/history"],
    icon: Activity,
  },
  {
    id: "benchmark",
    code: "07",
    label: "Benchmark",
    description:
      "ConflictBench-mini metrics comparing MemoryMesh, mem0 OSS, and plain vector RAG.",
    endpoints: ["POST /bench/run"],
    icon: BarChart3,
  },
  {
    id: "playground",
    code: "08",
    label: "Playground",
    description:
      "Interactive question comparison showing MemoryMesh alongside mem0 OSS and plain vector RAG.",
    endpoints: ["POST /bench/playground", "GET /bench/scenarios"],
    icon: FlaskConical,
  },
];

export function AppShell() {
  useDecisionStream();

  const activePage = useUIStore((s) => s.activePage);
  const setActivePage = useUIStore((s) => s.setActivePage);
  const sseStatus = useUIStore((s) => s.sseStatus);

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    refetchInterval: 10_000,
    retry: 1,
  });

  const metaQuery = useQuery({
    queryKey: ["meta"],
    queryFn: fetchMeta,
    staleTime: 60_000,
    retry: 2,
  });

  const reviewQuery = useQuery({
    queryKey: ["review"],
    queryFn: fetchReviewQueue,
    retry: 1,
  });

  const openReviewCount = reviewQuery.data?.length ?? 0;

  const currentNav =
    NAV_ITEMS.find((item) => item.id === activePage) ?? NAV_ITEMS[0];

  const isHealthy = healthQuery.data?.status === "ok";

  const metaDrivenPages = new Set<NavPageId>([
    "live-graph",
    "time-travel",
    "decision-log",
    "review-queue",
    "sources-trust",
    "confidence",
  ]);

  const renderMainContent = () => {
    if (metaDrivenPages.has(activePage)) {
      if (metaQuery.isLoading) {
        return (
          <div className="flex h-full flex-col gap-4 p-6">
            <Skeleton className="h-8 w-64" />
            <Skeleton className="h-full w-full" />
          </div>
        );
      }
      if (metaQuery.isError || !metaQuery.data) {
        return (
          <div className="flex h-full items-center justify-center p-6">
            <div className="max-w-md rounded-md border border-[color:var(--status-rejected)]/50 bg-card p-5 text-center text-xs">
              <p className="font-semibold text-[color:var(--status-rejected)]">
                Could not load metadata from GET /meta
              </p>
              <p className="mt-1 text-[11px] text-muted-foreground">
                Ensure the MemoryMesh backend is running at {API_BASE_URL}.
              </p>
            </div>
          </div>
        );
      }
      if (activePage === "live-graph") {
        return <LiveGraphPage meta={metaQuery.data} />;
      }
      if (activePage === "time-travel") {
        return <TimeTravelPage meta={metaQuery.data} />;
      }
      if (activePage === "decision-log") {
        return <DecisionLogPage meta={metaQuery.data} />;
      }
      if (activePage === "review-queue") {
        return <ReviewQueuePage meta={metaQuery.data} />;
      }
      if (activePage === "sources-trust") {
        return <SourcesTrustPage meta={metaQuery.data} />;
      }
      return <ConfidencePage meta={metaQuery.data} />;
    }

    if (activePage === "playground") {
      return <PlaygroundPage />;
    }

    if (activePage === "benchmark") {
      return (
        <div className="h-full overflow-y-auto">
          <BenchmarkPage />
        </div>
      );
    }

    return (
      <PlaceholderPage
        title={currentNav.label}
        code={currentNav.code}
        description={currentNav.description}
        endpoints={currentNav.endpoints}
        health={healthQuery.data}
      />
    );
  };

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-background text-foreground">
      <aside className="flex w-52 shrink-0 flex-col border-r border-border bg-card lg:w-60">
        <div className="border-b border-border px-4 py-4">
          <div className="flex items-center justify-between">
            <span className="text-sm font-bold tracking-wider text-foreground">
              MEMORYMESH
            </span>
            <span className="rounded border border-[color:var(--status-current)]/40 bg-[color:var(--status-current-bg)] px-1.5 py-0.5 text-[10px] font-semibold text-[color:var(--status-current)]">
              v0.1
            </span>
          </div>
          <p className="mt-1 text-[11px] text-muted-foreground">
            Conflict-aware agent memory
          </p>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto p-3" aria-label="Main">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = item.id === activePage;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActivePage(item.id)}
                className={cn(
                  "flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-xs transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring",
                  isActive
                    ? "border border-[color:var(--status-current)]/40 bg-[color:var(--status-current-bg)] text-foreground"
                    : "border border-transparent text-muted-foreground hover:bg-accent hover:text-foreground"
                )}
              >
                <Icon
                  className={cn(
                    "h-3.5 w-3.5 shrink-0",
                    isActive
                      ? "text-[color:var(--status-current)]"
                      : "text-muted-foreground"
                  )}
                />
                <span className="flex-1 truncate">{item.label}</span>
                {item.id === "review-queue" && openReviewCount > 0 ? (
                  <span className="rounded bg-[color:var(--status-quarantined)] px-1.5 py-0.5 text-[9px] font-bold text-background">
                    {openReviewCount}
                  </span>
                ) : (
                  <span className="text-[10px] text-muted-foreground">
                    {item.code}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        {/* Dynamic Status Legend loaded strictly from GET /meta */}
        <div className="border-t border-border p-3">
          <p className="mb-2 text-[10px] uppercase tracking-wider text-muted-foreground">
            Status Legend
          </p>
          {metaQuery.data ? (
            <div className="flex flex-wrap gap-1.5">
              {metaQuery.data.statuses.map((st) => {
                const color = metaQuery.data.status_colors[st] ?? "#64748b";
                const label = metaQuery.data.status_labels[st] ?? st;
                return (
                  <span
                    key={st}
                    style={{
                      color,
                      borderColor: `${color}66`,
                      backgroundColor: `${color}1c`,
                    }}
                    className="inline-flex items-center rounded border px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wider"
                  >
                    {label}
                  </span>
                );
              })}
            </div>
          ) : (
            <Skeleton className="h-8 w-full" />
          )}
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center justify-between border-b border-border bg-card/60 px-5">
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <span className="uppercase tracking-wider text-foreground">
              {currentNav.label}
            </span>
            <span>/</span>
            <span>SNH-AI-03 DOSSIER</span>
          </div>
          <div className="flex items-center gap-3 text-[11px] text-muted-foreground">
            <span className="inline-flex items-center gap-1.5">
              <Radio
                className={cn(
                  "h-3 w-3",
                  sseStatus === "live"
                    ? "text-[color:var(--status-current)]"
                    : "text-[color:var(--status-quarantined)]"
                )}
              />
              <span>SSE: {sseStatus.toUpperCase()}</span>
            </span>
            <span>|</span>
            <span>
              API: <span className="text-foreground">{API_BASE_URL}</span>
            </span>
          </div>
        </header>

        <main
          className={cn(
            "dossier-grid min-h-0 flex-1",
            activePage === "playground" ? "overflow-auto" : "overflow-hidden"
          )}
        >
          {renderMainContent()}
        </main>

        <footer className="flex h-9 shrink-0 items-center justify-between border-t border-border bg-card px-5 text-[11px]">
          <div className="flex items-center gap-2">
            <span
              className={cn(
                "inline-block h-2 w-2 rounded-full",
                healthQuery.isLoading
                  ? "bg-[color:var(--status-quarantined)]"
                  : isHealthy
                    ? "bg-[color:var(--status-current)]"
                    : "bg-[color:var(--status-rejected)]"
              )}
            />
            <span className="text-muted-foreground">Backend:</span>
            <span
              data-testid="backend-status"
              className={cn(
                "font-semibold",
                healthQuery.isLoading
                  ? "text-[color:var(--status-quarantined)]"
                  : isHealthy
                    ? "text-[color:var(--status-current)]"
                    : "text-[color:var(--status-rejected)]"
              )}
            >
              {healthQuery.isLoading
                ? "CHECKING"
                : isHealthy
                  ? "OK"
                  : "UNREACHABLE"}
            </span>
            {healthQuery.data && (
              <span className="text-muted-foreground">
                | db:{healthQuery.data.db_ready ? "ready" : "err"} | predicates:
                {healthQuery.data.predicates_count} | llm:
                {healthQuery.data.llm_provider}
              </span>
            )}
          </div>
          <div className="text-muted-foreground">
            {healthQuery.data?.timestamp ?? "waiting for /health"}
          </div>
        </footer>
      </div>

      <ToastContainer />
    </div>
  );
}
