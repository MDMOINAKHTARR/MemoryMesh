import { useId, useRef, useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { ArrowRight, GitBranch, ScanText, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { ApiError, searchActiveMemory } from "@/lib/api";
import type { GraphNode } from "@/lib/schemas";

export function MemorySearch({ selectedClaim, onSelect, onShowResults, searchSelectedOnOpen = false }: {
  selectedClaim: GraphNode | null;
  onSelect: (id: string) => void;
  onShowResults: (ids: string[], label: string) => void;
  searchSelectedOnOpen?: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [phrase, setPhrase] = useState("");
  const search = useMutation({ mutationFn: searchActiveMemory });
  const titleId = useId();

  function submit(event: FormEvent) {
    event.preventDefault();
    if (phrase.trim() && !search.isPending) search.mutate({ q: phrase.trim() });
  }

  return (
    <>
      <button
        type="button"
        className="timeline-date-trigger"
        aria-haspopup="dialog"
        aria-label={searchSelectedOnOpen ? "Find claims like this one" : "Find related claims"}
        title="Find related claims with Mem0"
        onClick={() => {
          dialog.current?.showModal();
          input.current?.focus();
          if (searchSelectedOnOpen && selectedClaim && !search.isPending) search.mutate({ related_to: selectedClaim.id });
        }}
      >
        <ScanText aria-hidden="true" className="h-4 w-4" />
        <span className={searchSelectedOnOpen ? "inline" : "hidden lg:inline"}>{searchSelectedOnOpen ? "Find similar claims" : "Related claims"}</span>
      </button>
      <dialog ref={dialog} className="claim-dialog memory-search-dialog" aria-labelledby={titleId}>
        <div className="claim-dialog-layout">
          <header className="claim-dialog-header">
            <div className="claim-dialog-icon"><ScanText aria-hidden="true" className="h-5 w-5" /></div>
            <div>
              <h2 id={titleId}>Find related claims</h2>
              <p>Search current and scoped claims by meaning with Mem0.</p>
            </div>
            <Button type="button" variant="ghost" size="icon" aria-label="Close related claims" onClick={() => dialog.current?.close()}>
              <X aria-hidden="true" className="h-4 w-4" />
            </Button>
          </header>
          <div className="claim-dialog-body">
            <form className="flex gap-2" onSubmit={submit}>
              <input ref={input} type="search" className="field min-w-0" aria-label="Search by meaning"
                placeholder="e.g. database used in production" maxLength={500} required
                value={phrase} onChange={(event) => setPhrase(event.target.value)} />
              <Button type="submit" disabled={search.isPending || !phrase.trim()}>Search</Button>
            </form>
            {selectedClaim && (
              <Button type="button" size="sm" variant="outline" className="justify-self-start"
                disabled={search.isPending} onClick={() => search.mutate({ related_to: selectedClaim.id })}>
                <GitBranch aria-hidden="true" className="h-3.5 w-3.5" /> Find claims like this one
              </Button>
            )}
            {search.isPending && <p role="status" className="text-m-1 text-ink-2">Searching… The first search may take longer while Mem0 loads.</p>}
            {search.isError && (
              <p role="alert" className="text-m-1 text-status-rejected">
                {search.error instanceof ApiError && search.error.status === 503
                  ? "Mem0 search is unavailable. You can still use the timeline’s text filter."
                  : "Search failed. Try again."}
              </p>
            )}
            {search.data && (
              <>
                <p role="status" className="text-m-2 text-ink-2">
                  {search.data.matches.length
                    ? `${search.data.matches.length} related ${search.data.matches.length === 1 ? "claim" : "claims"} · ${search.data.engine === "mem0_oss_local" ? "Local Mem0 checkout" : "Mem0 OSS"}`
                    : search.data.engine ? "No related claims found." : "There are no active claims to search yet."}
                </p>
                <ul className="memory-search-results">
                  {search.data.matches.map((match) => (
                    <li key={match.id}>
                      <button type="button" onClick={() => {
                        dialog.current?.close();
                        onSelect(match.id);
                      }}>
                        <span className="min-w-0 break-words">
                          <span className="block font-semibold">{match.subject} · {match.predicate.replaceAll("_", " ")}</span>
                          <span className="block font-serif">{match.object}</span>
                          <small className="text-ink-2">{match.source} · {match.status.toLowerCase()}</small>
                        </span>
                        <ArrowRight aria-hidden="true" className="h-4 w-4 shrink-0 text-status-current" />
                      </button>
                    </li>
                  ))}
                </ul>
                {search.data.matches.length > 0 && (
                  <Button type="button" className="justify-self-start" onClick={() => {
                    const label = search.variables && "q" in search.variables ? search.variables.q : "Selected claim";
                    dialog.current?.close();
                    onShowResults(search.data.matches.map((match) => match.id), label);
                  }}>
                    <GitBranch aria-hidden="true" className="h-4 w-4" /> Highlight on graph
                  </Button>
                )}
              </>
            )}
          </div>
        </div>
      </dialog>
    </>
  );
}
