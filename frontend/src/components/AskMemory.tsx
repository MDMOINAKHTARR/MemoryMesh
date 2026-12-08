import { useRef, useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { ArrowRight, MessageCircle, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { queryMemory } from "@/lib/api";
import { useUIStore } from "@/store/uiStore";

export function AskMemory() {
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [question, setQuestion] = useState("");
  const [scope, setScope] = useState("");
  const focusClaimOnGraph = useUIStore((state) => state.focusClaimOnGraph);
  const lookup = useMutation({ mutationFn: queryMemory });
  const answerIds = lookup.data?.answer_claim_ids;
  const claims = lookup.data?.supporting_claims.filter((claim) => answerIds
    ? answerIds.includes(claim.id)
    : claim.status === "CURRENT" || claim.status === "SCOPED") ?? [];

  function ask(event: FormEvent) {
    event.preventDefault();
    if (question.trim() && !lookup.isPending) lookup.mutate({ q: question.trim(), scope: scope.trim() || undefined });
  }

  return (
    <>
      <Button type="button" size="sm" variant="outline" aria-haspopup="dialog" aria-label="Ask memory" title="Ask memory"
        className="max-lg:w-9 max-lg:px-0" onClick={() => {
          dialog.current?.showModal();
          input.current?.focus();
        }}>
        <MessageCircle aria-hidden="true" className="h-4 w-4" />
        <span className="hidden lg:inline">Ask memory</span>
      </Button>
      <dialog ref={dialog} className="claim-dialog" aria-labelledby="ask-memory-title">
        <div className="claim-dialog-layout">
          <header className="claim-dialog-header">
            <div className="claim-dialog-icon"><MessageCircle aria-hidden="true" className="h-5 w-5" /></div>
            <div>
              <h2 id="ask-memory-title">Ask memory</h2>
              <p>Ask what’s current in your saved claims. To check an earlier date, use Time Travel.</p>
            </div>
            <Button type="button" variant="ghost" size="icon" aria-label="Close Ask memory" onClick={() => dialog.current?.close()}>
              <X aria-hidden="true" className="h-4 w-4" />
            </Button>
          </header>
          <div className="claim-dialog-body">
            <form onSubmit={ask} className="grid gap-2">
              <label htmlFor="ask-memory-question">Question</label>
              <div className="flex items-center gap-2">
                <input ref={input} id="ask-memory-question" className="field min-w-0" required
                  placeholder="What version does Meridian run?" value={question} onChange={(event) => setQuestion(event.target.value)} />
                <Button type="submit" disabled={!question.trim() || lookup.isPending}>Ask</Button>
              </div>
              <details className="claim-form-context">
                <summary>Limit by scope (optional)</summary>
                <div className="px-3 pb-3">
                  <label htmlFor="ask-memory-scope">Scope</label>
                  <input id="ask-memory-scope" className="field" placeholder="env=staging" value={scope} onChange={(event) => setScope(event.target.value)} />
                </div>
              </details>
            </form>
            {lookup.isPending && <p role="status" className="text-m-1 text-ink-2">Looking up saved claims…</p>}
            {lookup.isError && <p role="alert" className="text-m-1 text-status-rejected">Could not query the workspace. Try again.</p>}
            {lookup.data && (
              <section aria-label="Memory answer" className="grid gap-2">
                {!claims.length ? (
                  <p role="status" className="text-m-1 text-ink-2">No matching current claims. Add a fact, change the scope, or try a more specific question.</p>
                ) : (
                  <>
                    {lookup.data.answer_source === "llm" && <p className="text-m-1">{lookup.data.answer}</p>}
                    <h3 className="text-m-1 font-semibold">{lookup.data.answer_source === "llm" ? "Supporting claims" : "Closest saved claims"}</h3>
                    <ul className="memory-search-results">
                      {claims.map((claim) => (
                        <li key={claim.id}>
                          <button type="button" onClick={() => {
                            dialog.current?.close();
                            focusClaimOnGraph(claim.id);
                          }}>
                            <span className="min-w-0 break-words">
                              <strong className="block">{claim.subject} · {claim.predicate.replaceAll("_", " ")}</strong>
                              <span className="block">{claim.object}</span>
                              <small className="text-ink-2">Source: {claim.source_id}{Object.entries(claim.scope).map(([key, value]) => ` · ${key}=${String(value)}`)}</small>
                            </span>
                            <ArrowRight aria-hidden="true" className="h-4 w-4 shrink-0 text-status-current" />
                          </button>
                        </li>
                      ))}
                    </ul>
                    {lookup.data.open_conflicts.length > 0 && <p className="text-m-2 text-ink-2">Some conflicting evidence is waiting in the Review Queue.</p>}
                  </>
                )}
              </section>
            )}
          </div>
        </div>
      </dialog>
    </>
  );
}
