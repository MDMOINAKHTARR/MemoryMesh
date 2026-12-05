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

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, "") || "http://localhost:8000";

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

async function requestJson<T>(
  path: string,
  schema: z.ZodType<T, z.ZodTypeDef, unknown>,
  init?: RequestInit
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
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
    throw new Error(`API error (${detail}) on ${path}`);
  }

  const raw: unknown = await response.json();
  return schema.parse(raw);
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
  text: string;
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
