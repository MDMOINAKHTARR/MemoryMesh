import { z } from "zod";

export const DecisionAction = {
  INSERT: "INSERT",
  REPLACE: "REPLACE",
  COEXIST: "COEXIST",
  QUARANTINE: "QUARANTINE",
  REJECT: "REJECT",
  NOOP: "NOOP",
  RECHECK: "RECHECK",
} as const;

export const HealthResponseSchema = z.object({
  status: z.string(),
  service: z.string(),
  version: z.string(),
  llm_provider: z.string(),
  llm_active_provider: z.string().optional(),
  llm_model: z.string(),
  llm_fallback_used: z.boolean().optional(),
  llm_last_error: z.string().nullable().optional(),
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
  review_kinds: z.array(z.string()).default([]),
  review_resolution_keys: z.array(z.string()).default([]),
  feedback_outcomes: z.array(z.string()).default([]),
  status_colors: z.record(z.string(), z.string()),
  status_labels: z.record(z.string(), z.string()),
  status_roles: z.record(z.string(), z.array(z.string())),
  action_labels: z.record(z.string(), z.string()),
  action_colors: z.record(z.string(), z.string()),
  conflict_labels: z.record(z.string(), z.string()),
  edge_styles: z.record(z.string(), EdgeStyleSchema),
  review_kind_colors: z.record(z.string(), z.string()).default({}),
  review_kind_labels: z.record(z.string(), z.string()).default({}),
  review_resolutions: z.record(z.string(), z.string()).default({}),
  thresholds: ThresholdsSchema,
  source_type_priors: z.array(SourceTypePriorSchema),
  predicates: z.array(PredicateSchema),
  llm_provider: z.string(),
  offline_mode: z.boolean(),
  sandbox_available: z.boolean().default(false),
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
  needs_recheck: z.boolean().default(false),
  recheck_review_id: z.string().nullable().optional(),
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

export const MemorySearchSchema = z.object({
  engine: z.string().nullable(),
  matches: z.array(z.object({
    id: z.string(),
    subject: z.string(),
    predicate: z.string(),
    object: z.string(),
    source: z.string(),
    status: z.string(),
  })),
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

export const ReviewDetailSchema = z.object({
  id: z.string(),
  decision_id: z.string(),
  kind: z.string(),
  status: z.string(),
  suggested_action: z.string(),
  resolution: z.string().nullable().optional(),
  resolved_at: z.string().nullable().optional(),
  reason: z.string(),
  score_new: z.number().nullable().optional(),
  score_old: z.number().nullable().optional(),
  margin: z.number().nullable().optional(),
  conflict_type: z.string(),
  new_claim: GraphNodeSchema.nullable().optional(),
  old_claim: GraphNodeSchema.nullable().optional(),
});

export const ResolveReviewResponseSchema = z.object({
  review_id: z.string(),
  kind: z.string(),
  resolution: z.string(),
  decision: DecisionSchema,
  trust_event: TrustEventSchema.nullable().optional(),
  rechecks_created: z.number(),
});

export const SupportingClaimSchema = z.object({
  id: z.string(),
  subject: z.string(),
  predicate: z.string(),
  object: z.string(),
  scope: z.record(z.string(), z.unknown()),
  status: z.string(),
  confidence: z.number(),
  effective_confidence: z.number(),
  similarity: z.number(),
  status_weight: z.number(),
  rank_score: z.number(),
  valid_from: z.string(),
  valid_to: z.string().nullable().optional(),
  source_id: z.string(),
  observed_at: z.string(),
  last_confirmed_at: z.string(),
  raw_text: z.string(),
  version: z.number(),
});

export const OpenConflictSchema = z.object({
  review_id: z.string(),
  decision_id: z.string(),
  kind: z.string(),
  suggested_action: z.string(),
  reason: z.string(),
  new_claim_id: z.string().nullable().optional(),
  new_object: z.string().nullable().optional(),
  new_source_id: z.string().nullable().optional(),
  old_claim_id: z.string().nullable().optional(),
  old_object: z.string().nullable().optional(),
});

export const QueryResponseSchema = z.object({
  query: z.string(),
  scope: z.record(z.string(), z.string()),
  as_of: z.string().nullable().optional(),
  answer: z.string(),
  answer_source: z.string(),
  supporting_claims: z.array(SupportingClaimSchema),
  answer_claim_ids: z.array(z.string()).optional(),
  open_conflicts: z.array(OpenConflictSchema),
});

export const ConfidenceCurvePointSchema = z.object({
  timestamp: z.string(),
  date_label: z.string(),
  day_offset: z.number(),
  confidence: z.number(),
  event_kind: z.string(),
});

export const ConfidenceCurveResponseSchema = z.object({
  claim_id: z.string(),
  subject: z.string(),
  predicate: z.string(),
  object: z.string(),
  status: z.string(),
  base_confidence: z.number(),
  effective_confidence: z.number(),
  half_life_days: z.number().nullable().optional(),
  observed_at: z.string(),
  last_confirmed_at: z.string(),
  points: z.array(ConfidenceCurvePointSchema),
});

export const FeedbackResultSchema = z.object({
  event: TrustEventSchema,
  claim_id: z.string(),
  source_id: z.string(),
  outcome: z.string(),
  trust_before: z.number(),
  trust_after: z.number(),
  alpha: z.number(),
  beta: z.number(),
  claim_confidence: z.number(),
  last_confirmed_at: z.string(),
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
export type TrustEvent = z.infer<typeof TrustEventSchema>;
export type SourceSummary = z.infer<typeof SourceSummarySchema>;
export type DemoSeedResponse = z.infer<typeof DemoSeedResponseSchema>;
export type DemoResetResponse = z.infer<typeof DemoResetResponseSchema>;
export type ReviewDetail = z.infer<typeof ReviewDetailSchema>;
export type ResolveReviewResponse = z.infer<typeof ResolveReviewResponseSchema>;
export type QueryResponse = z.infer<typeof QueryResponseSchema>;
export type ConfidenceCurvePoint = z.infer<typeof ConfidenceCurvePointSchema>;
export type ConfidenceCurveResponse = z.infer<typeof ConfidenceCurveResponseSchema>;
export type FeedbackResult = z.infer<typeof FeedbackResultSchema>;
