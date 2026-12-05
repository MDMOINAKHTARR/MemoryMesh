import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import type { HealthResponse } from "@/lib/api";

interface PlaceholderPageProps {
  title: string;
  code: string;
  description: string;
  endpoints: string[];
  health: HealthResponse | undefined;
}

export function PlaceholderPage({
  title,
  code,
  description,
  endpoints,
  health,
}: PlaceholderPageProps) {
  return (
    <div className="flex h-full flex-col gap-4 p-6">
      <div className="flex items-center justify-between border-b border-border pb-3">
        <div>
          <p className="text-[11px] uppercase tracking-widest text-muted-foreground">
            MODULE // {code}
          </p>
          <h1 className="mt-1 text-lg font-semibold text-foreground">{title}</h1>
        </div>
        <Badge variant="current">PHASE 0 SHELL</Badge>
      </div>

      <Card className="max-w-2xl">
        <CardHeader>
          <CardTitle>Module Ready for Integration</CardTitle>
          <CardDescription>{description}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 text-xs">
          <div>
            <p className="mb-1.5 text-[11px] uppercase tracking-wider text-muted-foreground">
              Planned API Surface
            </p>
            <div className="flex flex-wrap gap-2">
              {endpoints.map((ep) => (
                <code
                  key={ep}
                  className="rounded border border-border bg-secondary px-2 py-1 text-[11px] text-foreground"
                >
                  {ep}
                </code>
              ))}
            </div>
          </div>

          {health && (
            <div className="rounded border border-border bg-background/70 p-3">
              <p className="mb-2 text-[11px] uppercase tracking-wider text-muted-foreground">
                Live Backend Snapshot (/health)
              </p>
              <dl className="grid grid-cols-2 gap-y-1.5 text-[11px]">
                <dt className="text-muted-foreground">SQLite Ready</dt>
                <dd className="text-foreground">{health.db_ready ? "YES" : "NO"}</dd>
                <dt className="text-muted-foreground">LLM Provider</dt>
                <dd className="text-foreground">
                  {health.llm_provider} ({health.llm_model})
                </dd>
                <dt className="text-muted-foreground">Embedding Model</dt>
                <dd className="text-foreground">{health.embedding_model}</dd>
                <dt className="text-muted-foreground">Seeded Predicates</dt>
                <dd className="text-foreground">{health.predicates_count}</dd>
                <dt className="text-muted-foreground">Source Type Priors</dt>
                <dd className="text-foreground">{health.source_priors_count}</dd>
              </dl>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
