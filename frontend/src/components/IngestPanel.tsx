import { useRef, useState, type FormEvent, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ChevronDown,
  CalendarClock,
  Fingerprint,
  Layers,
  PenLine,
  Plus,
  RotateCcw,
  Sparkles,
  X,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  IS_HOSTED_DEMO,
  fetchDemoEvents,
  ingestText,
  resetDemoWorld,
  seedDemoWorld,
  type MetaResponse,
} from "@/lib/api";
import { useUIStore } from "@/store/uiStore";
import { decisionCopy } from "@/lib/decisionCopy";

interface IngestPanelProps {
  meta: MetaResponse;
  toolbarStart: ReactNode;
  renderCanvas: (addClaimAction: ReactNode) => ReactNode;
}

const SOURCE_TYPES: Record<string, { label: string; description: string }> = {
  official: { label: "Official record", description: "A published record, approved policy, or authoritative system." },
  human: { label: "Person", description: "A person’s observation, note, or report." },
  agent: { label: "Automated agent", description: "An AI agent, bot, or automated process." },
  unverified: { label: "Unverified source", description: "A source whose accuracy or origin hasn’t been verified." },
};

function parseContextInput(raw: string): Record<string, string> | null {
  const result: Record<string, string> = {};
  for (const part of raw.split(",")) {
    const trimmed = part.trim();
    if (!trimmed) continue;
    const eqIndex = trimmed.indexOf("=");
    if (eqIndex <= 0) return null;
    const key = trimmed.slice(0, eqIndex).trim();
    const value = trimmed.slice(eqIndex + 1).trim();
    if (!key || !value) return null;
    result[key] = value;
  }
  return result;
}

export function IngestPanel({
  meta,
  toolbarStart,
  renderCanvas,
}: IngestPanelProps) {
  const queryClient = useQueryClient();
  const pushToast = useUIStore((s) => s.pushToast);
  const clearLiveState = useUIStore((s) => s.clearLiveState);

  const [open, setOpen] = useState(false);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const statementRef = useRef<HTMLTextAreaElement>(null);
  const subjectRef = useRef<HTMLInputElement>(null);
  const [mode, setMode] = useState<"sentence" | "fields">("sentence");
  const [claimFields, setClaimFields] = useState({ subject: "", predicate: "", object: "" });
  const [text, setText] = useState("");
  const [sourceId, setSourceId] = useState("");
  const [sourceType, setSourceType] = useState("");
  const [observedAt, setObservedAt] = useState("");
  const [observedTime, setObservedTime] = useState("");
  const [contextInput, setContextInput] = useState("");
  const [formError, setFormError] = useState("");
  const selectedSource = SOURCE_TYPES[sourceType];
  const startingTrust = meta.source_type_priors.find((entry) => entry.type === sourceType)?.prior;
  const readOnly = IS_HOSTED_DEMO && !meta.sandbox_available;

  const demoEventsQuery = useQuery({
    queryKey: ["demo-events"],
    queryFn: fetchDemoEvents,
    staleTime: 60_000,
    enabled: open,
  });

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ["graph"] });
    void queryClient.invalidateQueries({ queryKey: ["decisions"] });
    void queryClient.invalidateQueries({ queryKey: ["sources"] });
    void queryClient.invalidateQueries({ queryKey: ["review"] });
    void queryClient.invalidateQueries({ queryKey: ["claim-history"] });
    void queryClient.invalidateQueries({ queryKey: ["confidence-curve"] });
    void queryClient.invalidateQueries({ queryKey: ["query"] });
    void queryClient.invalidateQueries({ queryKey: ["meta"] });
  };

  const ingestMutation = useMutation({
    mutationFn: ingestText,
    onSuccess: (res) => {
      const firstDecision = res.decisions[0];
      const outcome = firstDecision ? decisionCopy(firstDecision) : null;
      pushToast({
        kind: "info",
        title: outcome
          ? outcome.title
          : res.extracted_count > 0 ? "Claim processed" : "No claim found",
        description:
          outcome?.description ?? (res.extracted_count > 0 ? `Found ${res.extracted_count} ${res.extracted_count === 1 ? "claim" : "claims"}.` : "Try writing one specific fact in a sentence."),
      });
      invalidateAll();
    },
    onError: (err) => {
      pushToast({
        kind: "error",
        title: "Could not save claim",
        description: err instanceof Error ? err.message : String(err),
      });
    },
  });

  const seedMutation = useMutation({
    mutationFn: seedDemoWorld,
    onSuccess: (res) => {
      pushToast({
        kind: "info",
        title: "Demo ledger seeded",
        description: `Processed ${res.events_processed} events through /ingest.`,
      });
      invalidateAll();
    },
    onError: (err) => {
      pushToast({
        kind: "error",
        title: "Seed demo failed",
        description: err instanceof Error ? err.message : String(err),
      });
    },
  });

  const resetMutation = useMutation({
    mutationFn: resetDemoWorld,
    onSuccess: () => {
      clearLiveState();
      queryClient.removeQueries({ queryKey: ["claim-history"] });
      pushToast({
        kind: "info",
        title: "Ledger cleared",
        description: "Cleared claims, decisions, queue, and source trust.",
      });
      invalidateAll();
    },
    onError: (err) => {
      pushToast({
        kind: "error",
        title: "Reset failed",
        description: err instanceof Error ? err.message : String(err),
      });
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (anyBusy) return;
    const claim = mode === "fields" ? {
      subject: claimFields.subject.trim(),
      predicate: claimFields.predicate.trim(),
      object: claimFields.object.trim(),
    } : undefined;
    if ((!claim && !text.trim()) || (claim && Object.values(claim).some((value) => !value)) || !sourceId.trim() || !sourceType) {
      setFormError("Enter the claim, its source ID, and its source type.");
      return;
    }
    const context = parseContextInput(contextInput);
    if (!context) {
      setFormError("Use key=value for scope, for example env=staging. Separate multiple values with commas.");
      return;
    }
    setFormError("");
    ingestMutation.mutate({
      text: text.trim() || undefined,
      claim,
      source_id: sourceId.trim(),
      source_type: sourceType,
      observed_at: observedAt && observedTime ? `${observedAt}T${observedTime}Z` : observedAt || undefined,
      context: Object.keys(context).length > 0 ? context : undefined,
    }, {
      onSuccess: (result) => {
        if (result.extracted_count === 0) {
          setFormError("No claim was found. Try a more specific sentence or switch to Subject, property, value.");
          return;
        }
        setText("");
        setClaimFields({ subject: "", predicate: "", object: "" });
        setObservedAt("");
        setObservedTime("");
        setContextInput("");
        dialogRef.current?.close();
      },
      onError: (error) => setFormError(error instanceof Error ? error.message : "Could not save claim. Try again."),
    });
  };

  const anyBusy =
    ingestMutation.isPending || seedMutation.isPending || resetMutation.isPending;

  const addClaimButton = (compact: boolean) => (
    <Button
      type="button"
      size={compact ? "sm" : "default"}
      className={compact ? "max-[389px]:w-8 max-[389px]:px-0 min-[390px]:max-sm:px-2" : undefined}
      onClick={() => {
        dialogRef.current?.showModal();
        setOpen(true);
        (mode === "fields" ? subjectRef.current : statementRef.current)?.focus();
      }}
      aria-haspopup="dialog"
      aria-controls="add-claim-dialog"
      aria-expanded={open}
      aria-label="Add claim"
      disabled={readOnly || anyBusy}
    >
      <Plus aria-hidden="true" className="h-4 w-4" />
      <span className={compact ? "hidden min-[390px]:inline" : undefined}>Add claim</span>
    </Button>
  );

  return (
    <>
    <section
      aria-label="Ingest entry and demo controls"
      className="relative shrink-0 border-b border-rule bg-surface-raised"
    >
      <div
        className="ledger-toolbar"
      >
        {toolbarStart}

        <div className="ledger-toolbar-actions ml-auto flex shrink-0 items-center gap-1">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            className="max-sm:w-8 max-sm:px-0"
            aria-label="Load examples"
            title="Load examples"
            disabled={readOnly || anyBusy}
            onClick={() => seedMutation.mutate()}
          >
            <Sparkles className="h-3.5 w-3.5 text-status-current" />
            <span className="hidden sm:inline">Load examples</span>
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="max-sm:w-8 max-sm:px-0"
            aria-label="Reset ledger"
            title="Reset ledger"
            disabled={readOnly || anyBusy}
            onClick={() => {
              if (window.confirm("Clear all claims, decisions, and source trust from this workspace?")) resetMutation.mutate();
            }}
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Reset</span>
          </Button>
          {addClaimButton(true)}
        </div>
      </div>

      <dialog
        id="add-claim-dialog"
        ref={dialogRef}
        className="claim-dialog"
        aria-labelledby="claim-dialog-title"
        aria-describedby="claim-dialog-description"
        onClose={() => setOpen(false)}
      >
        <form onSubmit={handleSubmit} className="claim-dialog-layout" aria-busy={ingestMutation.isPending}>
          <header className="claim-dialog-header">
            <div className="claim-dialog-icon"><PenLine aria-hidden="true" className="h-5 w-5" /></div>
            <div>
              <h2 id="claim-dialog-title">Add a claim</h2>
              <p id="claim-dialog-description">Record a fact and the source that reported it.</p>
            </div>
            <Button type="button" size="icon" variant="ghost" aria-label="Close claim form" onClick={() => dialogRef.current?.close()}>
              <X aria-hidden="true" className="h-4 w-4" />
            </Button>
          </header>

          <div className="claim-dialog-body">
            <fieldset className="claim-form-section claim-form-statement" disabled={anyBusy}>
              <legend>01 <span>The claim</span></legend>
              <div role="group" aria-label="Claim entry method" className="mb-3 flex flex-wrap gap-1.5">
                {(["sentence", "fields"] as const).map((entry) => (
                  <button key={entry} type="button" className="timeline-date-option" aria-pressed={mode === entry}
                    onClick={() => { setMode(entry); setFormError(""); }}>
                    {entry === "sentence" ? "Write a sentence" : "Subject, property, value"}
                  </button>
                ))}
              </div>
              {mode === "fields" && (
                <>
                  <p className="mb-2 text-m-2 text-ink-2">Works without a model. Reuse the same subject, property, and scope when recording an update.</p>
                  <div className="mb-3 grid gap-2 sm:grid-cols-3">
                    {([
                      ["subject", "Subject", "Meridian worker"],
                      ["predicate", "Property", "Python version"],
                      ["object", "Value", "3.12"],
                    ] as const).map(([key, label, placeholder]) => (
                      <div className="min-w-0" key={key}>
                        <label htmlFor={`claim-field-${key}`}>{label}</label>
                        <input ref={key === "subject" ? subjectRef : undefined} id={`claim-field-${key}`} className="field" required
                          placeholder={placeholder} value={claimFields[key]}
                          onChange={(event) => setClaimFields((fields) => ({ ...fields, [key]: event.target.value }))} />
                      </div>
                    ))}
                  </div>
                </>
              )}
              <label htmlFor="ingest-statement">{mode === "sentence" ? "What did you learn?" : "Source quote (optional)"}</label>
              <textarea ref={statementRef} id="ingest-statement" className="field claim-textarea" required={mode === "sentence"} rows={2}
                aria-describedby="claim-text-help" placeholder="Example: Server A now runs Python 3.12."
                value={text} onChange={(e) => setText(e.target.value)} />
              <p id="claim-text-help" className="claim-form-help">{mode === "sentence"
                ? "Write one specific fact or update in a full sentence."
                : "Add a line from the original report for your records."}</p>
            </fieldset>

            <fieldset className="claim-form-section claim-form-source" disabled={anyBusy}>
              <legend>02 <span>Where did it come from?</span></legend>
              <div className="claim-source-row">
                <div>
                  <label htmlFor="ingest-source"><Fingerprint aria-hidden="true" /> Source ID</label>
                  <p id="claim-source-help" className="claim-form-help">Reuse the same ID for reports from the same person, bot, or system.</p>
                </div>
                <input id="ingest-source" type="text" className="field field-mono" required
                  aria-describedby="claim-source-help" placeholder="e.g. deploy-bot"
                  value={sourceId} onChange={(e) => setSourceId(e.target.value)} />
              </div>
              <div className="claim-source-row">
                <div>
                  <label htmlFor="ingest-type"><Layers aria-hidden="true" /> Source type</label>
                  <p id="claim-type-help" className="claim-form-help">The category sets the starting trust score for a new source.</p>
                </div>
                <div>
                  <select id="ingest-type" className="field" required aria-describedby="claim-type-help claim-type-detail"
                    value={sourceType} onChange={(e) => setSourceType(e.target.value)}>
                    <option value="">Choose a source type</option>
                    {meta.source_types.map((type) => <option key={type} value={type}>{SOURCE_TYPES[type]?.label ?? type}</option>)}
                  </select>
                  <p id="claim-type-detail" className="claim-type-note">
                    {selectedSource?.description}
                    {startingTrust !== undefined && <strong> Starting trust: {startingTrust.toFixed(2)}</strong>}
                  </p>
                </div>
              </div>
            </fieldset>

            <details className="claim-form-context">
              <summary><CalendarClock aria-hidden="true" className="h-4 w-4" /> Date and scope <span>Optional</span><ChevronDown aria-hidden="true" className="ml-auto h-4 w-4" /></summary>
              <fieldset className="claim-context-fields" disabled={anyBusy}>
                <div>
                  <label htmlFor="ingest-observed">Date observed</label>
                  <input id="ingest-observed" type="date" className="field" aria-describedby="claim-date-help"
                    value={observedAt} onChange={(e) => {
                      setObservedAt(e.target.value);
                      if (!e.target.value) setObservedTime("");
                    }} />
                  <div className="claim-date-shortcuts">
                    {[0, 1].map((days) => (
                      <button key={days} type="button" className="timeline-date-option" onClick={() => {
                        setObservedAt(new Date(Date.now() - days * 86_400_000).toISOString().slice(0, 10));
                        setObservedTime("");
                      }}>{days === 0 ? "Today" : "Yesterday"}</button>
                    ))}
                  </div>
                  <p id="claim-date-help" className="claim-form-help">Dates use UTC. Leave blank to use the current time.</p>
                </div>
                <div>
                  <label htmlFor="ingest-observed-time">Time (UTC, optional)</label>
                  <input id="ingest-observed-time" type="time" step={1} className="field"
                    disabled={!observedAt} value={observedTime} onChange={(e) => setObservedTime(e.target.value)} />
                </div>
                <div className="sm:col-span-2">
                  <label htmlFor="ingest-scope">Scope</label>
                  <input id="ingest-scope" type="text" className="field field-mono" aria-describedby="claim-scope-help"
                    placeholder="env=staging" value={contextInput} onChange={(e) => setContextInput(e.target.value)} />
                  <p id="claim-scope-help" className="claim-form-help">Limit this claim to a context. Use comma-separated key=value pairs.</p>
                </div>
              </fieldset>
            </details>

            {!!demoEventsQuery.data?.length && (
              <details className="claim-form-context">
                <summary><Sparkles aria-hidden="true" className="h-4 w-4" /> Replay an example <ChevronDown aria-hidden="true" className="ml-auto h-4 w-4" /></summary>
                <div className="flex flex-wrap gap-1.5 px-3 pb-3">
                  {(demoEventsQuery.data ?? []).slice(0, 4).map((ev) => (
                    <button key={ev.index} type="button" disabled={anyBusy} className="chip cursor-pointer hover:border-ink"
                      title={ev.text} onClick={() => ingestMutation.mutate({
                        text: ev.text, source_id: ev.source, source_type: ev.source_type, observed_at: ev.observed_at,
                      })}>
                      Replay #{ev.index} · {ev.source}
                    </button>
                  ))}
                </div>
              </details>
            )}
          </div>

          <footer className="claim-dialog-footer">
            {formError && <p role="alert" className="w-full text-m-1 text-status-rejected">{formError}</p>}
            <Button type="button" variant="outline" onClick={() => dialogRef.current?.close()}>Close</Button>
            <Button type="submit" disabled={anyBusy}><PenLine aria-hidden="true" className="h-4 w-4" />{ingestMutation.isPending ? "Saving…" : "Save claim"}</Button>
          </footer>
        </form>
      </dialog>
    </section>
    {renderCanvas(addClaimButton(false))}
    </>
  );
}
