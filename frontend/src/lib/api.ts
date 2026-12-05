import { z } from "zod";

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, "") || "http://localhost:8000";

export const HealthResponseSchema = z.object({
  status: z.string(),
  service: z.string(),
  version: z.string(),
  llm_provider: z.string(),
  llm_model: z.string(),
  embedding_model: z.string(),
  db_ready: z.boolean(),
  tables: z.array(z.string()),
  predicates_count: z.number(),
  source_priors_count: z.number(),
  timestamp: z.string(),
});

export type HealthResponse = z.infer<typeof HealthResponseSchema>;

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
    throw new Error(`API ${response.status} ${response.statusText} for ${path}`);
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
