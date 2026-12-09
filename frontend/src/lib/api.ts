import { z } from "zod";

import {
  ClaimHistoryResponseSchema,
  ConfidenceCurveResponseSchema,
  DecisionSchema,
  DemoEventSchema,
  DemoResetResponseSchema,
  DemoSeedResponseSchema,
  FeedbackResultSchema,
  GraphResponseSchema,
  HealthResponseSchema,
  IngestResponseSchema,
  MetaResponseSchema,
  MemorySearchSchema,
  QueryResponseSchema,
  ResolveReviewResponseSchema,
  ReviewDetailSchema,
  SourceSummarySchema,
  type ClaimHistoryResponse,
  type ConfidenceCurveResponse,
  type Decision,
  type DemoEvent,
  type DemoResetResponse,
  type DemoSeedResponse,
  type FeedbackResult,
  type GraphResponse,
  type HealthResponse,
  type IngestResponse,
  type MetaResponse,
  type QueryResponse,
  type ResolveReviewResponse,
  type ReviewDetail,
  type SourceSummary,
} from "@/lib/schemas";

export type {
  ClaimHistoryResponse,
  ConfidenceCurvePoint,
  ConfidenceCurveResponse,
  Decision,
  DemoEvent,
  DemoResetResponse,
  DemoSeedResponse,
  FeedbackResult,
  GraphEdge,
  GraphNode,
  GraphResponse,
  HealthResponse,
  IngestResponse,
  MetaResponse,
  QueryResponse,
  ResolveReviewResponse,
  ReviewDetail,
  SourceSummary,
  TrustEvent,
} from "@/lib/schemas";

export const IS_HOSTED_DEMO = import.meta.env.MODE === "vercel";

// Vercel routes browser calls to the public gateway; only the gateway reads the service binding.
const rawApiBaseUrl = IS_HOSTED_DEMO
  ? "/api"
  : import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, "");
if (!rawApiBaseUrl) {
  throw new Error(
    "VITE_API_BASE_URL is required (set it in frontend/.env or environment)."
  );
}
export const API_BASE_URL = rawApiBaseUrl;

const sandboxId = IS_HOSTED_DEMO ? browserSandboxId() : undefined;

function browserSandboxId(): string {
  const key = "memorymesh-sandbox-v1";
  const newId = Array.from(crypto.getRandomValues(new Uint8Array(32)), (byte) =>
    byte.toString(16).padStart(2, "0")
  ).join("");
  try {
    const saved = localStorage.getItem(key);
    if (saved && /^[0-9a-f]{64}$/.test(saved)) return saved;
    localStorage.setItem(key, newId);
  } catch {
    // A browser that blocks storage can still use a sandbox until the page reloads.
  }
  return newId;
}

export const BenchmarkFactSchema = z.object({
  text: z.string(),
  source: z.string(),
  source_type: z.string(),
  observed_at: z.string(),
  scope: z.record(z.string()).default({}),
});

export const AsOfPresetSchema = z.object({
  label: z.string(),
  as_of: z.string().nullable(),
  expected: z.string(),
});

export const PlaygroundScenarioSchema = z.object({
  id: z.string(),
  title: z.string(),
  category: z.string(),
  description: z.string(),
  default_question: z.string(),
  expected_current: z.string(),
  stale_values: z.array(z.string()),
  superseded_by: z.string(),
  as_of_presets: z.array(AsOfPresetSchema).default([]),
  facts: z.array(BenchmarkFactSchema),
});

export type PlaygroundScenario = z.infer<typeof PlaygroundScenarioSchema>;

export const PlaygroundColumnSchema = z.object({
  system: z.enum(["memorymesh", "mem0", "vector_rag"]),
  display_name: z.string(),
  mode: z.string(),
  answer: z.string(),
  latency_ms: z.number(),
  confidence: z.number().nullable().optional(),
  is_stale: z.boolean(),
  is_correct: z.boolean().nullable().optional(),
  stale_value: z.string().nullable().optional(),
  superseded_by: z.string().nullable().optional(),
  stale_reason: z.string().nullable().optional(),
  retrieved_items: z.array(z.record(z.unknown())).default([]),
  open_conflicts: z.array(z.record(z.unknown())).default([]),
  decisions: z.array(z.record(z.unknown())).default([]),
});

export type PlaygroundColumn = z.infer<typeof PlaygroundColumnSchema>;

export const PlaygroundResponseSchema = z.object({
  question: z.string(),
  as_of: z.string().nullable().optional(),
  scope: z.record(z.string()).default({}),
  scenario: PlaygroundScenarioSchema.nullable().optional(),
  expected_value: z.string().nullable().optional(),
  stale_values: z.array(z.string()).default([]),
  columns: z.array(PlaygroundColumnSchema),
});

export type PlaygroundResponse = z.infer<typeof PlaygroundResponseSchema>;

export interface PlaygroundRequestPayload {
  question: string;
  scenario_id?: string | null;
  as_of?: string | null;
  scope?: Record<string, string> | null;
}

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function requestJson<T>(
  path: string,
  schema: { parse: (input: unknown) => T },
  init?: RequestInit
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(sandboxId && { "X-MemoryMesh-Sandbox": sandboxId }),
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const errBody: unknown = await response.json();
      if (
        typeof errBody === "object" &&
        errBody !== null &&
        "detail" in errBody &&
        typeof (errBody as { detail: unknown }).detail === "string"
      ) {
        detail = (errBody as { detail: string }).detail;
      }
    } catch {
      // Ignore non-JSON error payloads.
    }
    throw new ApiError(response.status, `API error (${detail}) on ${path}`);
  }

  const raw: unknown = await response.json();
  return schema.parse(raw);
}

export function searchActiveMemory(criteria: { q: string } | { related_to: string }) {
  return requestJson(`/memory/search?${new URLSearchParams(criteria)}`, MemorySearchSchema);
}

export function fetchHealth(): Promise<HealthResponse> {
  return requestJson("/health", HealthResponseSchema);
}

export function fetchPlaygroundScenarios(): Promise<PlaygroundScenario[]> {
  return requestJson("/bench/scenarios", z.array(PlaygroundScenarioSchema));
}

export function runPlaygroundComparison(
  payload: PlaygroundRequestPayload
): Promise<PlaygroundResponse> {
  return requestJson("/bench/playground", PlaygroundResponseSchema, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchMeta(): Promise<MetaResponse> {
  return requestJson("/meta", MetaResponseSchema);
}

export function fetchDemoEvents(): Promise<DemoEvent[]> {
  return requestJson("/demo/events", z.array(DemoEventSchema));
}

export function fetchGraph(asOf?: string | null): Promise<GraphResponse> {
  const params = new URLSearchParams();
  if (asOf) {
    params.set("as_of", asOf);
  }
  const qs = params.toString();
  return requestJson(`/graph${qs ? `?${qs}` : ""}`, GraphResponseSchema);
}

export function fetchDecisions(filters?: {
  action?: string | null;
  source?: string | null;
}): Promise<Decision[]> {
  const params = new URLSearchParams();
  if (filters?.action) {
    params.set("action", filters.action);
  }
  if (filters?.source) {
    params.set("source", filters.source);
  }
  const qs = params.toString();
  return requestJson(
    `/decisions${qs ? `?${qs}` : ""}`,
    z.array(DecisionSchema)
  );
}

export function fetchSources(): Promise<SourceSummary[]> {
  return requestJson("/sources", z.array(SourceSummarySchema));
}

export function fetchClaimHistory(claimId: string): Promise<ClaimHistoryResponse> {
  return requestJson(
    `/claims/${encodeURIComponent(claimId)}/history`,
    ClaimHistoryResponseSchema
  );
}

export interface IngestPayload {
  text?: string;
  claim?: { subject: string; predicate: string; object: string };
  source_id: string;
  source_type: string;
  observed_at?: string;
  context?: Record<string, string>;
  depends_on?: string[];
}

export function ingestText(payload: IngestPayload): Promise<IngestResponse> {
  return requestJson("/ingest", IngestResponseSchema, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchReviewQueue(): Promise<ReviewDetail[]> {
  return requestJson("/review", z.array(ReviewDetailSchema));
}

export function resolveReviewItem(
  reviewId: string,
  resolution: string
): Promise<ResolveReviewResponse> {
  return requestJson(
    `/review/${encodeURIComponent(reviewId)}/resolve`,
    ResolveReviewResponseSchema,
    {
      method: "POST",
      body: JSON.stringify({ resolution }),
    }
  );
}

export function queryMemory(params: {
  q: string;
  scope?: string | null;
  as_of?: string | null;
}): Promise<QueryResponse> {
  const qs = new URLSearchParams({ q: params.q });
  if (params.scope) qs.set("scope", params.scope);
  if (params.as_of) qs.set("as_of", params.as_of);
  return requestJson(`/query?${qs.toString()}`, QueryResponseSchema);
}

export function fetchConfidenceCurve(
  claimId: string
): Promise<ConfidenceCurveResponse> {
  return requestJson(
    `/claims/${encodeURIComponent(claimId)}/confidence-curve`,
    ConfidenceCurveResponseSchema
  );
}

export function submitFeedback(payload: {
  claim_id: string;
  outcome: string;
  note?: string;
}): Promise<FeedbackResult> {
  return requestJson("/feedback", FeedbackResultSchema, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function seedDemoWorld(): Promise<DemoSeedResponse> {
  return requestJson("/demo/seed", DemoSeedResponseSchema, {
    method: "POST",
  });
}

export function resetDemoWorld(): Promise<DemoResetResponse> {
  return requestJson("/demo/reset", DemoResetResponseSchema, {
    method: "POST",
  });
}

export const MetricStatSchema = z.object({
  mean: z.number(),
  std: z.number(),
});

export type MetricStat = z.infer<typeof MetricStatSchema>;

export const CategoryMetricsSchema = z.object({
  total_questions: z.number(),
  overall_accuracy: MetricStatSchema.nullable().optional(),
  current_truth_accuracy: MetricStatSchema.nullable().optional(),
  as_of_accuracy: MetricStatSchema.nullable().optional(),
  stale_answer_rate: MetricStatSchema.nullable().optional(),
  decision_accuracy: MetricStatSchema.nullable().optional(),
});

export const SystemMetricsSchema = z.object({
  current_truth_accuracy: MetricStatSchema.nullable().optional(),
  stale_answer_rate: MetricStatSchema.nullable().optional(),
  as_of_accuracy: MetricStatSchema.nullable().optional(),
  decision_accuracy: MetricStatSchema.nullable().optional(),
  poison_resistance: MetricStatSchema.nullable().optional(),
  poison_adoption_rate: MetricStatSchema.nullable().optional(),
  p50_latency_ms: MetricStatSchema.nullable().optional(),
  p95_latency_ms: MetricStatSchema.nullable().optional(),
  ingest_p50_ms: MetricStatSchema.nullable().optional(),
  ingest_p95_ms: MetricStatSchema.nullable().optional(),
  answer_p50_ms: MetricStatSchema.nullable().optional(),
  answer_p95_ms: MetricStatSchema.nullable().optional(),
  llm_calls_per_ingest: MetricStatSchema.nullable().optional(),
  llm_judge_used_count: MetricStatSchema.nullable().optional(),
  llm_judge_used_rate: MetricStatSchema.nullable().optional(),
  per_category: z.record(z.string(), CategoryMetricsSchema).optional(),
  counts: z.record(z.string(), z.number()).optional(),
});

export const SystemSummarySchema = z.object({
  name: z.string(),
  display_name: z.string(),
  status: z.string(),
  reason: z.string().nullable().optional(),
  runs_completed: z.number(),
  subset_size: z.number().nullable().optional(),
  metadata: z.record(z.string(), z.unknown()).default({}),
  metrics: SystemMetricsSchema.nullable().optional(),
});

export type SystemSummary = z.infer<typeof SystemSummarySchema>;

export const PerCategoryComparisonRowSchema = z.object({
  category: z.string(),
  label: z.string(),
  memorymesh: CategoryMetricsSchema.nullable().optional(),
  vector_rag: CategoryMetricsSchema.nullable().optional(),
  mem0: CategoryMetricsSchema.nullable().optional(),
});

export const ComparisonAnswerSchema = z.object({
  answer: z.string(),
  is_correct: z.boolean(),
  is_stale: z.boolean(),
  is_poisoned: z.boolean(),
});

export const FailureComparisonRowSchema = z.object({
  scenario_id: z.string(),
  question_id: z.string(),
  category: z.string(),
  origin: z.string(),
  question: z.string(),
  as_of: z.string().nullable().optional(),
  scope: z.record(z.string(), z.string()).nullable().optional(),
  expected_answer: z.string(),
  answers: z.object({
    memorymesh: ComparisonAnswerSchema.nullable().optional(),
    vector_rag: ComparisonAnswerSchema.nullable().optional(),
    mem0: ComparisonAnswerSchema.nullable().optional(),
  }),
});

export const DecisionFailureSchema = z.object({
  scenario_id: z.string(),
  category: z.string(),
  event_index: z.number(),
  text: z.string(),
  source: z.string(),
  source_type: z.string(),
  expected_decision: z.string(),
  actual_decision: z.string().nullable().optional(),
});

export const BenchJobStatusSchema = z.object({
  job_id: z.string(),
  status: z.string(),
  runs: z.number().default(3),
  systems: z.array(z.string()).default([]),
  limit: z.number().nullable().optional(),
  started_at: z.string().nullable().optional(),
  finished_at: z.string().nullable().optional(),
  progress: z.string().default(""),
  error: z.string().nullable().optional(),
  already_running: z.boolean().default(false),
});

export type BenchJobStatus = z.infer<typeof BenchJobStatusSchema>;

export const BenchmarkResultsSchema = z.object({
  benchmark_name: z.string(),
  generated_at: z.string(),
  runs_per_system: z.number(),
  dataset: z.object({
    name: z.string(),
    version: z.string(),
    path: z.string(),
    sha256: z.string(),
    scenario_count: z.number(),
    total_events: z.number(),
    total_questions: z.number(),
    as_of_questions: z.number(),
    scoped_questions: z.number(),
    categories: z.array(z.string()),
    caveat: z.string(),
  }),
  environment: z.object({
    llm_provider: z.string(),
    llm_model: z.string(),
    embedding_model: z.string(),
    python_version: z.string(),
  }),
  systems: z.record(z.string(), SystemSummarySchema),
  per_category_comparison: z.array(PerCategoryComparisonRowSchema),
  failures: z.object({
    by_system: z.record(z.string(), z.array(z.record(z.string(), z.unknown()))),
    memorymesh_decision_failures: z.array(DecisionFailureSchema).default([]),
    comparison_rows: z.array(FailureComparisonRowSchema),
  }),
  job: BenchJobStatusSchema.optional(),
});

export type BenchmarkResults = z.infer<typeof BenchmarkResultsSchema>;

export function fetchBenchmarkResults(): Promise<BenchmarkResults> {
  return requestJson("/bench/results", BenchmarkResultsSchema);
}

export function fetchBenchmarkStatus(): Promise<BenchJobStatus> {
  return requestJson("/bench/status", BenchJobStatusSchema);
}

export function triggerBenchmarkRun(payload?: {
  runs?: number;
  systems?: string[];
  limit?: number;
}): Promise<BenchJobStatus> {
  return requestJson("/bench/run", BenchJobStatusSchema, {
    method: "POST",
    body: JSON.stringify(payload ?? { runs: 3 }),
  });
}
