import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  Clock,
  FlaskConical,
  GitBranch,
  Inbox,
  Scale,
  ShieldCheck,
} from "lucide-react";
import type { ComponentType } from "react";

import { Badge } from "@/components/ui/badge";
import { API_BASE_URL, fetchHealth } from "@/lib/api";
import { cn } from "@/lib/utils";
import { PlaceholderPage } from "@/pages/PlaceholderPage";
import { PlaygroundPage } from "@/pages/PlaygroundPage";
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
      "Auditable log of every REPLACE, MODIFY, COEXIST, REJECT, REINFORCE, and QUARANTINE decision.",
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
  const { activePage, setActivePage } = useUIStore();
  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    refetchInterval: 10_000,
    retry: 1,
  });

  const currentNav =
    NAV_ITEMS.find((item) => item.id === activePage) ?? NAV_ITEMS[0];

  const isHealthy = healthQuery.data?.status === "ok";

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-background text-foreground">
      <aside className="flex w-64 shrink-0 flex-col border-r border-border bg-card">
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
                  "flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-xs transition-colors",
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
                <span className="text-[10px] text-muted-foreground">
                  {item.code}
                </span>
              </button>
            );
          })}
        </nav>

        <div className="border-t border-border p-3">
          <p className="mb-2 text-[10px] uppercase tracking-wider text-muted-foreground">
            Status Legend
          </p>
          <div className="flex flex-wrap gap-1.5">
            <Badge variant="current">CURRENT</Badge>
            <Badge variant="historical">HISTORICAL</Badge>
            <Badge variant="quarantined">QUARANTINED</Badge>
            <Badge variant="rejected">REJECTED</Badge>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center justify-between border-b border-border bg-card/60 px-6">
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <span className="uppercase tracking-wider text-foreground">
              {currentNav.label}
            </span>
            <span>/</span>
            <span>SNH-AI-03 DOSSIER</span>
          </div>
          <div className="text-[11px] text-muted-foreground">
            API: <span className="text-foreground">{API_BASE_URL}</span>
          </div>
        </header>

        <main className="dossier-grid min-h-0 flex-1 overflow-auto">
          {activePage === "playground" ? (
            <PlaygroundPage />
          ) : (
            <PlaceholderPage
              title={currentNav.label}
              code={currentNav.code}
              description={currentNav.description}
              endpoints={currentNav.endpoints}
              health={healthQuery.data}
            />
          )}
        </main>

        <footer className="flex h-9 shrink-0 items-center justify-between border-t border-border bg-card px-6 text-[11px]">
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
    </div>
  );
}
