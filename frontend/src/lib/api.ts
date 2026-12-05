import { z } from "zod";

import {
  ClaimHistoryResponseSchema,
  DecisionSchema,
  DemoEventSchema,
  DemoResetResponseSchema,
  DemoSeedResponseSchema,
  GraphResponseSchema,
  HealthResponseSchema,
  IngestResponseSchema,
  MetaResponseSchema,
  SourceSummarySchema,
  type ClaimHistoryResponse,
  type Decision,
  type DemoEvent,
  type DemoResetResponse,
  type DemoSeedResponse,
  type GraphResponse,
  type HealthResponse,
  type IngestResponse,
  type MetaResponse,
  type SourceSummary,
} from "@/lib/schemas";

export type {
  ClaimHistoryResponse,
  Decision,
  DemoEvent,
  DemoResetResponse,
  DemoSeedResponse,
  GraphEdge,
  GraphNode,
  GraphResponse,
  HealthResponse,
  IngestResponse,
  MetaResponse,
  SourceSummary,
} from "@/lib/schemas";

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, "") || "http://localhost:8000";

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
}

export function ingestText(payload: IngestPayload): Promise<IngestResponse> {
  return requestJson("/ingest", IngestResponseSchema, {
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
