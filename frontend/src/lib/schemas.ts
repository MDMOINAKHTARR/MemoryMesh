import { z } from "zod";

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

export const EdgeStyleSchema = z.object({
  label: z.string(),
  stroke: z.string(),
  dasharray: z.string().nullable().optional(),
});

export const ThresholdsSchema = z.object({
  candidate_similarity: z.number(),
  entity_alias_similarity: z.number(),
  predicate_similarity: z.number(),
  replace_margin: z.number(),
  reject_margin: z.number(),
  recency_bonus: z.number(),
  quarantine_trust_cutoff: z.number(),
  poison_score_cutoff: z.number(),
});

export const SourceTypePriorSchema = z.object({
  type: z.string(),
  prior: z.number(),
  alpha: z.number(),
  beta: z.number(),
});

export const PredicateSchema = z.object({
  name: z.string(),
  cardinality: z.string(),
  half_life_days: z.number().nullable().optional(),
  volatility: z.string(),
  auto_added: z.boolean(),
});

export const MetaResponseSchema = z.object({
  statuses: z.array(z.string()),
  actions: z.array(z.string()),
  conflict_types: z.array(z.string()),
  link_kinds: z.array(z.string()),
  source_types: z.array(z.string()),
  cardinalities: z.array(z.string()),
  volatilities: z.array(z.string()),
  status_colors: z.record(z.string(), z.string()),
  status_labels: z.record(z.string(), z.string()),
  status_roles: z.record(z.string(), z.array(z.string())),
  action_labels: z.record(z.string(), z.string()),
  action_colors: z.record(z.string(), z.string()),
  conflict_labels: z.record(z.string(), z.string()),
  edge_styles: z.record(z.string(), EdgeStyleSchema),
  thresholds: ThresholdsSchema,
  source_type_priors: z.array(SourceTypePriorSchema),
  predicates: z.array(PredicateSchema),
  llm_provider: z.string(),
  offline_mode: z.boolean(),
});

export const DemoEventSchema = z.object({
  index: z.number(),
  source: z.string(),
  source_type: z.string(),
  observed_at: z.string(),
  text: z.string(),
});

export const DecisionSchema = z.object({
  id: z.string(),
  created_at: z.string(),
  action: z.string(),
  conflict_type: z.string(),
  new_claim_id: z.string().nullable().optional(),
  old_claim_id: z.string().nullable().optional(),
  source_id: z.string().nullable().optional(),
  score_new: z.number().nullable().optional(),
  score_old: z.number().nullable().optional(),
  margin: z.number().nullable().optional(),
  reason: z.string(),
  diff: z.record(z.string(), z.unknown()).nullable().optional(),
  resolved_by: z.string(),
});

export const IngestResponseSchema = z.object({
  source_id: z.string(),
  extractor: z.string(),
  extracted_count: z.number(),
  decisions: z.array(DecisionSchema),
  warnings: z.array(z.string()),
});

export const GraphNodeSchema = z.object({
  id: z.string(),
  subject: z.string(),
  predicate: z.string(),
  object: z.string(),
  scope: z.record(z.string(), z.unknown()),
  status: z.string(),
  stored_status: z.string(),
  confidence: z.number(),
  effective_confidence: z.number(),
  source_id: z.string(),
  source_name: z.string(),
  source_type: z.string(),
  source_trust: z.number(),
  valid_from: z.string(),
  valid_to: z.string().nullable().optional(),
  observed_at: z.string(),
  last_confirmed_at: z.string(),
  supersedes_id: z.string().nullable().optional(),
  version: z.number(),
  raw_text: z.string(),
});

export const GraphEdgeSchema = z.object({
  from_id: z.string(),
  to_id: z.string(),
  kind: z.string(),
});

export const GraphResponseSchema = z.object({
  as_of: z.string().nullable().optional(),
  node_count: z.number(),
  edge_count: z.number(),
  nodes: z.array(GraphNodeSchema),
  edges: z.array(GraphEdgeSchema),
});

export const ClaimHistoryResponseSchema = z.object({
  claim_id: z.string(),
  chain: z.array(GraphNodeSchema),
  edges: z.array(GraphEdgeSchema),
});

export const TrustEventSchema = z.object({
  id: z.string(),
  source_id: z.string(),
  claim_id: z.string().nullable().optional(),
  outcome: z.string(),
  alpha_before: z.number(),
  alpha_after: z.number(),
  beta_before: z.number(),
  beta_after: z.number(),
  trust_before: z.number(),
  trust_after: z.number(),
  note: z.string().nullable().optional(),
  created_at: z.string(),
});

export const SourceSummarySchema = z.object({
  id: z.string(),
  name: z.string(),
  type: z.string(),
  trust: z.number(),
  alpha: z.number(),
  beta: z.number(),
  claim_count: z.number(),
  created_at: z.string(),
  trust_history: z.array(TrustEventSchema),
});

export const DemoSeedResponseSchema = z.object({
  status: z.string(),
  events_processed: z.number(),
  decisions: z.array(DecisionSchema),
});

export const DemoResetResponseSchema = z.object({
  status: z.string(),
  claims_count: z.number(),
  decisions_count: z.number(),
  sources_count: z.number(),
});

export type HealthResponse = z.infer<typeof HealthResponseSchema>;
export type EdgeStyle = z.infer<typeof EdgeStyleSchema>;
export type MetaResponse = z.infer<typeof MetaResponseSchema>;
export type DemoEvent = z.infer<typeof DemoEventSchema>;
export type Decision = z.infer<typeof DecisionSchema>;
export type IngestResponse = z.infer<typeof IngestResponseSchema>;
export type GraphNode = z.infer<typeof GraphNodeSchema>;
export type GraphEdge = z.infer<typeof GraphEdgeSchema>;
export type GraphResponse = z.infer<typeof GraphResponseSchema>;
export type ClaimHistoryResponse = z.infer<typeof ClaimHistoryResponseSchema>;
export type SourceSummary = z.infer<typeof SourceSummarySchema>;
export type DemoSeedResponse = z.infer<typeof DemoSeedResponseSchema>;
export type DemoResetResponse = z.infer<typeof DemoResetResponseSchema>;
