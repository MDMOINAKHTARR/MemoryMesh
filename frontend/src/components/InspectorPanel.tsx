import { useEffect, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, ChevronDown, FileText, X } from "lucide-react";

import { ScoreMarginBar } from "@/components/ScoreMarginBar";
import { Badge } from "@/components/ui/badge";
import { ApiError, fetchClaimHistory, type Decision, type GraphNode, type MetaResponse } from "@/lib/api";
import { decisionCopy } from "@/lib/decisionCopy";
import { formatAbsDate, getActionLabel, getConflictLabel, getStatusLabel } from "@/lib/format";
import { useUIStore } from "@/store/uiStore";

interface InspectorPanelProps {
  meta: MetaResponse;
  latestDecision: Decision | null;
  decisions?: Decision[];
  claims?: readonly GraphNode[];
  selectedClaim: GraphNode | null;
  relatedAction?: ReactNode;
}

function statusVariant(status: string) {
  switch (status) {
    case "CURRENT": return "current";
    case "HISTORICAL": return "historical";
    case "QUARANTINED": return "quarantined";
    case "REJECTED": return "rejected";
    case "SCOPED": return "scoped";
    default: return "default";
  }
}

export function InspectorDetails({ label, children }: { label: string; children: ReactNode }) {
  return (
    <details className="inspector-disclosure">
      <summary>{label}<ChevronDown aria-hidden="true" className="h-4 w-4" /></summary>
      <div className="inspector-disclosure-content">{children}</div>
    </details>
  );
}

export function DecisionSummary({
  decision, meta, incoming, previous, onOpenClaim,
}: {
  decision: Decision;
  meta: MetaResponse;
  incoming?: GraphNode | null;
  previous?: GraphNode | null;
  onOpenClaim?: () => void;
}) {
  const outcome = decisionCopy(decision, incoming, previous);
  return (
    <div className="inspector-decision" data-action={decision.action}>
      <div className="inspector-decision-summary">
        <p className="inspector-decision-title">{outcome.title}</p>
        <p>{outcome.description}</p>
        <time dateTime={decision.created_at}>{formatAbsDate(decision.created_at)}</time>
        {onOpenClaim && (
          <button type="button" className="inspector-link" onClick={onOpenClaim}>
            View affected claim <ArrowRight aria-hidden="true" className="h-3.5 w-3.5" />
          </button>
        )}
      </div>
      <InspectorDetails label="Decision rules and scores">
        <p>{getActionLabel(meta, decision.action)} · {getConflictLabel(meta, decision.conflict_type)}</p>
        <p>{decision.reason}</p>
        <ScoreMarginBar margin={decision.margin} scoreNew={decision.score_new} scoreOld={decision.score_old} meta={meta} />
        <p className="break-words font-mono text-m-2 text-ink-3">{decision.id} · {decision.resolved_by}</p>
      </InspectorDetails>
    </div>
  );
}

export function InspectorPanel({ meta, latestDecision, decisions = [], claims = [], selectedClaim, relatedAction }: InspectorPanelProps) {
  const queryClient = useQueryClient();
  const setSelectedClaimId = useUIStore((state) => state.setSelectedClaimId);
  const focusClaimOnGraph = useUIStore((state) => state.focusClaimOnGraph);
  const claimId = selectedClaim?.id;
  const findClaim = (id: string | null | undefined) => id ? claims.find((claim) => claim.id === id) : undefined;
  const historyQuery = useQuery({
    queryKey: ["claim-history", claimId],
    queryFn: () => fetchClaimHistory(claimId!),
    enabled: Boolean(claimId),
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 3,
  });

  useEffect(() => {
    if (historyQuery.error instanceof ApiError && historyQuery.error.status === 404) {
      setSelectedClaimId(null);
      void queryClient.invalidateQueries({ queryKey: ["graph"] });
    }
  }, [historyQuery.error, queryClient, setSelectedClaimId]);

  if (!selectedClaim) {
    const affected = latestDecision?.new_claim_id ?? latestDecision?.old_claim_id;
    return (
      <div className="inspector-reading">
        <div className="inspector-empty">
          <FileText aria-hidden="true" className="h-4 w-4" />
          <div><strong>No claim selected</strong><p>Select a claim in the timeline or graph to see its source and history.</p></div>
        </div>
        <section aria-label="Latest decision" className="inspector-section">
          <h3>Latest workspace decision</h3>
          {latestDecision ? (
            <DecisionSummary decision={latestDecision} meta={meta}
              incoming={findClaim(latestDecision.new_claim_id)} previous={findClaim(latestDecision.old_claim_id)}
              onOpenClaim={affected ? () => focusClaimOnGraph(affected) : undefined} />
          ) : <p className="text-m-1 text-ink-2">No decisions yet. Add a claim to see how MemoryMesh handles it.</p>}
        </section>
      </div>
    );
  }

  const relatedDecision = [latestDecision, ...decisions].find(
    (decision) => decision && (decision.new_claim_id === claimId || decision.old_claim_id === claimId)
  );
  const scope = Object.entries(selectedClaim.scope).map(([key, value]) => `${key}=${String(value)}`).join(", ");
  const validity = selectedClaim.valid_to
    ? `${formatAbsDate(selectedClaim.valid_from)} – ${formatAbsDate(selectedClaim.valid_to)}`
    : ["CURRENT", "SCOPED", "NEEDS_RECHECK"].includes(selectedClaim.status)
      ? `Since ${formatAbsDate(selectedClaim.valid_from)}`
      : `Observed ${formatAbsDate(selectedClaim.observed_at)}`;

  return (
    <div className="inspector-reading" key={claimId}>
      <section aria-label="Selected claim" className="inspector-section">
        <div className="flex items-center justify-between gap-2">
          <Badge variant={statusVariant(selectedClaim.status)}>{getStatusLabel(meta, selectedClaim.status)}</Badge>
          <button type="button" aria-label="Clear selected claim" title="Clear selected claim" onClick={() => setSelectedClaimId(null)} className="cursor-pointer rounded-md p-1.5 text-ink-3 hover:bg-surface-alt">
            <X aria-hidden="true" className="h-4 w-4" />
          </button>
        </div>
        <p className="inspector-subject">{selectedClaim.subject} <span>· {selectedClaim.predicate.replaceAll("_", " ")}</span></p>
        <h3 className="inspector-claim-value">{selectedClaim.object}</h3>
        <dl className="inspector-facts">
          <div><dt>Source</dt><dd>{selectedClaim.source_name}</dd></div>
          <div><dt>Date</dt><dd>{validity}</dd></div>
          {scope && <div><dt>Applies to</dt><dd>{scope}</dd></div>}
        </dl>
        {relatedAction && <div className="flex">{relatedAction}</div>}
      </section>

      {relatedDecision && (
        <section aria-label="Decision for this claim" className="inspector-section">
          <h3>Decision about this claim</h3>
          <DecisionSummary decision={relatedDecision} meta={meta}
            incoming={relatedDecision.new_claim_id === claimId ? selectedClaim : findClaim(relatedDecision.new_claim_id)}
            previous={relatedDecision.old_claim_id === claimId ? selectedClaim : findClaim(relatedDecision.old_claim_id)} />
        </section>
      )}

      <div className="inspector-extra">
        <InspectorDetails label="Original source statement">
          <blockquote>{selectedClaim.raw_text || "No original source text was saved."}</blockquote>
        </InspectorDetails>
        <InspectorDetails label="Claim history">
          {historyQuery.isLoading ? <p role="status">Loading history…</p> : historyQuery.data && historyQuery.data.chain.length > 1 ? (
            <ol className="inspector-history">
              {historyQuery.data.chain.map((entry) => (
                <li key={entry.id}>
                  <button type="button" aria-current={entry.id === claimId ? "true" : undefined} onClick={() => setSelectedClaimId(entry.id)}>
                    <strong>{entry.object}</strong><span>{formatAbsDate(entry.valid_from)} · {getStatusLabel(meta, entry.status)}</span>
                  </button>
                </li>
              ))}
            </ol>
          ) : <p>{historyQuery.isError ? "History could not be loaded." : "No other versions of this claim."}</p>}
        </InspectorDetails>
        <InspectorDetails label="Technical claim details">
          <p>Effective confidence is the current score after adjustments such as age. Base confidence is the score stored with the claim.</p>
          <dl className="inspector-facts">
            <div><dt>Effective</dt><dd>{selectedClaim.effective_confidence.toFixed(2)}</dd></div>
            <div><dt>Base</dt><dd>{selectedClaim.confidence.toFixed(2)}</dd></div>
            <div><dt>Source trust</dt><dd>{selectedClaim.source_trust.toFixed(2)} · {selectedClaim.source_type}</dd></div>
            <div><dt>Claim ID</dt><dd><code>{claimId}</code></dd></div>
            <div><dt>Version</dt><dd>{selectedClaim.version}</dd></div>
          </dl>
        </InspectorDetails>
      </div>
    </div>
  );
}
