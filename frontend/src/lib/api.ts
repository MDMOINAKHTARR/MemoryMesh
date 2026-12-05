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

async function requestJson<T>(
  path: string,
  schema: z.ZodType<T>,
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
