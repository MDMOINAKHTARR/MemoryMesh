import { useState, type FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { FlaskConical, History, Play } from "lucide-react";

import { Button } from "@/components/ui/button";
import { InspectorDetails } from "@/components/InspectorPanel";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchPlaygroundScenarios,
  runPlaygroundComparison,
  type MetaResponse,
  type PlaygroundColumn,
} from "@/lib/api";
import { cn } from "@/lib/utils";
import { useUIStore } from "@/store/uiStore";

interface PlaygroundPageProps {
  meta: MetaResponse;
}

function renderAnnotatedTranscript(col: PlaygroundColumn) {
  if (!col.is_stale || !col.stale_value) {
    return <span>{col.answer}</span>;
  }

  const idx = col.answer.toLowerCase().indexOf(col.stale_value.toLowerCase());
  if (idx === -1) {
    return (
      <span>
        <span className="text-status-rejected line-through">{col.answer}</span>
        {col.superseded_by && (
          <span className="ml-2 font-mono text-m-2 text-status-current">
            [superseded by {col.superseded_by}]
          </span>
        )}
      </span>
    );
  }

  const before = col.answer.slice(0, idx);
  const match = col.answer.slice(idx, idx + col.stale_value.length);
  const after = col.answer.slice(idx + col.stale_value.length);

  return (
    <span>
      {before}
      <span className="bg-status-rejected/10 px-1 text-status-rejected line-through">
        {match}
      </span>
      {col.superseded_by && (
        <span className="mx-1 font-mono text-m-2 font-semibold text-status-current">
          [superseded by {col.superseded_by}]
        </span>
      )}
      {after}
    </span>
  );
}

export function PlaygroundPage({ meta: _meta }: PlaygroundPageProps) {
  const pushToast = useUIStore((s) => s.pushToast);

  const scenariosQuery = useQuery({
    queryKey: ["playground-scenarios"],
    queryFn: fetchPlaygroundScenarios,
  });

  const scenarios = scenariosQuery.data ?? [];
  const [selectedScenarioId, setSelectedScenarioId] = useState<string>("");
  const [questionOverride, setQuestionOverride] = useState<string | null>(null);
  const [asOf, setAsOf] = useState<string>("");

  const activeScenario =
    scenarios.find((s) => s.id === selectedScenarioId) ?? null;

  const question = questionOverride ?? activeScenario?.default_question ?? "";

  const compareMutation = useMutation({
    mutationFn: runPlaygroundComparison,
    onError: (err) => {
      pushToast({
        kind: "error",
        title: "Comparison failed",
        description: err instanceof Error ? err.message : String(err),
      });
    },
  });

  const handleRun = (e: FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    compareMutation.mutate({
      question: question.trim(),
      scenario_id: activeScenario?.id ?? null,
      as_of: asOf.trim() || null,
    });
  };

  return (
    <div className="report-page playground-page min-h-0 flex-1 overflow-y-auto">
      <div className="report-content mx-auto max-w-6xl space-y-4">

        {/* Top Controls */}
        <section className="card-paper report-intro overflow-hidden">
          <div className="analysis-heading analysis-heading-playground report-heading flex flex-wrap items-start justify-between gap-3 border-b border-rule/70">
            <div className="flex items-start gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[6px] border border-status-scoped/30 bg-status-scoped-soft text-status-scoped-ink">
                <FlaskConical className="h-5 w-5" />
              </span>
              <div>
                <p className="section-purpose">Three systems · one question</p>
                <h1 className="page-title">Compare answers</h1>
                <p className="page-subtitle max-w-xl">
                  Ask MemoryMesh, mem0 OSS, and plain vector RAG the same question. A crossed-out answer uses information that was already outdated.
                </p>
              </div>
            </div>
            <span className="chip">
              {scenarios.length} scenarios loaded
            </span>
          </div>

          <form onSubmit={handleRun} className="comparison-form grid grid-cols-12 gap-3 p-4 sm:p-5">
            <div className="col-span-12 xl:col-span-4">
              <label
                htmlFor="pg-scenario"
                className="mb-1 block font-mono text-m-2 uppercase tracking-[0.1em] text-ink-3"
              >
                Data to compare
              </label>
              <select
                id="pg-scenario"
                value={activeScenario?.id ?? ""}
                disabled={compareMutation.isPending}
                onChange={(e) => {
                  const sc = scenarios.find((s) => s.id === e.target.value);
                  setSelectedScenarioId(e.target.value);
                  setQuestionOverride(sc?.default_question ?? "");
                  setAsOf("");
                  compareMutation.reset();
                }}
                className="field"
              >
                <option value="">My saved claims</option>
                {scenarios.map((sc) => (
                  <option key={sc.id} value={sc.id}>
                    {sc.title} ({sc.category})
                  </option>
                ))}
              </select>
            </div>

            <div className="col-span-12 xl:col-span-4">
              <label
                htmlFor="pg-question"
                className="mb-1 block font-mono text-m-2 uppercase tracking-[0.1em] text-ink-3"
              >
                Question
              </label>
              <input
                id="pg-question"
                type="text"
                value={question}
                placeholder="Ask about a fact you saved"
                onChange={(e) => setQuestionOverride(e.target.value)}
                className="field font-serif"
              />
            </div>

            <div className="col-span-7 xl:col-span-2">
              <label
                htmlFor="pg-asof"
                className="mb-1 block font-mono text-m-2 uppercase tracking-[0.1em] text-ink-3"
              >
                Answer as of (optional)
              </label>
              <input
                id="pg-asof"
                type="text"
                value={asOf}
                onChange={(e) => setAsOf(e.target.value)}
                placeholder="current"
                className="field field-mono"
              />
            </div>

            <div className="col-span-5 flex items-end xl:col-span-2">
              <Button
                type="submit"
                className="comparison-submit h-9 w-full"
                disabled={compareMutation.isPending || !question.trim()}
              >
                <Play aria-hidden="true" className="h-3.5 w-3.5" />
                {compareMutation.isPending ? "Comparing…" : "Compare"}
              </Button>
            </div>
          </form>

          {activeScenario && activeScenario.as_of_presets.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 border-t border-rule/60 bg-surface-alt/40 px-5 py-2.5">
              <span className="flex items-center gap-1 font-mono text-m-2 uppercase tracking-[0.1em] text-ink-3">
                <History className="h-3 w-3" />
                Presets
              </span>
              {activeScenario.as_of_presets.map((p) => (
                <button
                  key={p.label}
                  type="button"
                  aria-pressed={asOf === (p.as_of ?? "")}
                  onClick={() => setAsOf(p.as_of ?? "")}
                  className={cn(
                    "chip cursor-pointer transition-colors hover:border-ink hover:text-ink",
                    asOf === (p.as_of ?? "") &&
                      "border-status-current/40 bg-status-current-soft text-status-current"
                  )}
                >
                  {p.label}
                </button>
              ))}
            </div>
          )}
        </section>

        <div className="comparison-results-heading">
          <h2>Answers</h2>
          <span>{compareMutation.isPending ? "Waiting for responses" : compareMutation.data ? "Review the answers and their sources" : "Run a comparison to see results"}</span>
        </div>
        {compareMutation.isPending ? (
          <div className="grid grid-cols-12 gap-4">
            {[0, 1, 2].map((i) => (
              <div key={i} className="col-span-12 md:col-span-4">
                <Skeleton className="h-56 w-full" />
              </div>
            ))}
          </div>
        ) : compareMutation.data ? (
          <>
            <div className="grid grid-cols-12 gap-4">
              {compareMutation.data.columns.map((col) => (
               <article
                 key={col.system}
                 data-system={col.system}
                 className="card-paper comparison-result rise-in col-span-12 flex flex-col overflow-hidden md:col-span-4"
               >
                 <div className="flex flex-col p-5">
                  <div className="flex items-baseline justify-between gap-2 border-b border-rule/70 pb-2.5">
                    <div>
                       <h2 className="comparison-system-name font-sans text-m1 font-semibold">
                        {col.display_name}
                      </h2>
                      <span className="font-mono text-m-2 text-ink-3">
                        {col.mode === "mem0_oss_local"
                          ? "Local mem0 clone"
                          : col.mode === "mem0_oss_live"
                            ? "Installed mem0 OSS"
                            : col.mode === "mem0_oss_vector_compat"
                              ? "Vector fallback · mem0 unavailable"
                              : col.mode.replaceAll("_", " ")}
                      </span>
                    </div>
                    <span className="rounded-full border border-rule bg-surface-raised px-2 py-0.5 font-mono text-m-2 tabular-nums text-ink-2">
                      {col.latency_ms.toFixed(0)} ms
                    </span>
                  </div>

                  <div className="mt-3 flex items-center gap-2 font-mono text-m-2 uppercase tracking-[0.08em]">
                    {col.is_stale ? (
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-status-rejected-soft px-2 py-0.5 font-semibold text-status-rejected">
                        <span className="h-1.5 w-1.5 rounded-full bg-status-rejected" />
                         Outdated answer
                      </span>
                    ) : col.is_correct ? (
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-status-current-soft px-2 py-0.5 font-semibold text-status-current">
                        <span className="h-1.5 w-1.5 rounded-full bg-status-current" />
                         Matches expected answer
                      </span>
                    ) : (
                      <span className="rounded-full border border-rule px-2 py-0.5 text-ink-2">
                        Unverified
                      </span>
                    )}
                  </div>

                  <div className="claim-prose mt-3 flex-1 text-m0 leading-relaxed text-ink">
                    {renderAnnotatedTranscript(col)}
                  </div>

                   {col.is_stale && (
                     <p className="mt-3 text-m-2 text-ink-2">
                       {col.stale_value ? `This answer uses the older value, ${col.stale_value}.` : "This answer uses outdated information."}
                       {col.superseded_by && ` The expected answer is ${col.superseded_by}.`}
                     </p>
                   )}
                   {(col.stale_reason || col.confidence != null) && (
                     <div className="mt-3 rounded-md border border-rule">
                       <InspectorDetails label="Answer details">
                         {col.confidence != null && <p>Confidence score: {col.confidence.toFixed(2)}</p>}
                         {col.stale_reason && <p>{col.stale_reason}</p>}
                       </InspectorDetails>
                     </div>
                  )}
                </div>
              </article>
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-x-5 gap-y-2 px-1 pt-1 font-mono text-m-2 text-ink-3">
              <span className="inline-flex items-center gap-1.5">
                <span className="inline-block h-2 w-3 rounded-[1px] bg-status-rejected/20" />
                stale value
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="inline-block h-2 w-3 rounded-[1px] bg-status-current-soft" />
                 matches expected answer
              </span>
              <span className="ml-auto uppercase tracking-[0.08em]">
                as_of {compareMutation.variables?.as_of || "current"}
              </span>
            </div>
          </>
        ) : (
          <div className="card-paper overflow-hidden">
            <div className="flex flex-col items-center justify-center gap-2 border-b border-rule/60 px-6 py-8 text-center">
              <span className="flex h-10 w-10 items-center justify-center rounded-[8px] border border-rule bg-surface-alt/60 text-ink-2">
                <FlaskConical className="h-5 w-5" />
              </span>
              <p className="mt-1 font-serif text-m1 font-semibold text-ink">
                Nothing compared yet
              </p>
              <p className="max-w-md text-m-1 leading-relaxed text-ink-2">
                Choose your saved claims or a sample, then press <strong>Compare</strong> to send the same
                question through three memory systems. Stale values are struck
                through and annotated.
              </p>
              <span className="mt-1 font-mono text-m-2 uppercase tracking-[0.1em] text-ink-3">
                Press Enter to compare
              </span>
            </div>
            <div className="grid grid-cols-1 divide-y divide-rule/60 sm:grid-cols-3 sm:divide-x sm:divide-y-0">
              {[
                {
                  name: "MemoryMesh",
                  mode: "conflict-aware",
                   key: "memorymesh",
                },
                {
                  name: "mem0 OSS",
                  mode: "memory layer",
                   key: "mem0",
                },
                {
                  name: "Vector RAG",
                  mode: "plain retrieval",
                   key: "vector_rag",
                },
              ].map((sys) => (
                 <div key={sys.key} className="comparison-system-preview px-4 py-4" data-system={sys.key}>
                  <div className="flex items-center gap-2">
                     <span className="comparison-system-dot h-1.5 w-1.5 rounded-full" />
                    <span className="font-sans text-m-1 font-semibold text-ink">
                      {sys.name}
                    </span>
                    <span className="ml-auto font-mono text-[9px] uppercase tracking-[0.1em] text-ink-3">
                      ready
                    </span>
                  </div>
                  <p className="mt-0.5 font-mono text-m-2 text-ink-3">{sys.mode}</p>
                  <div className="mt-3 space-y-1.5 opacity-60">
                    <div className="h-1.5 w-4/5 rounded-full bg-rule/60" />
                    <div className="h-1.5 w-3/5 rounded-full bg-rule/60" />
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
