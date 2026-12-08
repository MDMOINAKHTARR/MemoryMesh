import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";

import { API_BASE_URL, IS_HOSTED_DEMO } from "@/lib/api";
import { DecisionSchema } from "@/lib/schemas";
import { useUIStore } from "@/store/uiStore";

/**
 * Subscribe to GET /stream (SSE) for real-time decisions.
 * Validates each incoming payload with Zod, pushes it into Zustand,
 * and invalidates graph, decision, source, history, and meta queries.
 */
export function useDecisionStream(): void {
  const queryClient = useQueryClient();
  const pushLiveDecision = useUIStore((s) => s.pushLiveDecision);
  const setSSEStatus = useUIStore((s) => s.setSSEStatus);
  const pushToast = useUIStore((s) => s.pushToast);

  useEffect(() => {
    if (IS_HOSTED_DEMO) return;
    setSSEStatus("connecting");
    const source = new EventSource(`${API_BASE_URL}/stream`);

    source.onopen = () => {
      setSSEStatus("live");
    };

    const invalidateLiveQueries = () => {
      void queryClient.invalidateQueries({ queryKey: ["graph"] });
      void queryClient.invalidateQueries({ queryKey: ["decisions"] });
      void queryClient.invalidateQueries({ queryKey: ["sources"] });
      void queryClient.invalidateQueries({ queryKey: ["review"] });
      void queryClient.invalidateQueries({ queryKey: ["claim-history"] });
      void queryClient.invalidateQueries({ queryKey: ["confidence-curve"] });
      void queryClient.invalidateQueries({ queryKey: ["meta"] });
    };

    const handleDecision = (event: MessageEvent<string>) => {
      try {
        const raw: unknown = JSON.parse(event.data);
        const decision = DecisionSchema.parse(raw);
        pushLiveDecision(decision);
        invalidateLiveQueries();
      } catch (err) {
        pushToast({
          kind: "error",
          title: "Invalid SSE decision payload",
          description: err instanceof Error ? err.message : String(err),
        });
      }
    };

    const handleRecheck = () => {
      invalidateLiveQueries();
    };

    source.addEventListener("decision", handleDecision as EventListener);
    source.addEventListener("recheck", handleRecheck as EventListener);

    source.onerror = () => {
      setSSEStatus("reconnecting");
    };

    return () => {
      source.removeEventListener("decision", handleDecision as EventListener);
      source.removeEventListener("recheck", handleRecheck as EventListener);
      source.close();
    };
  }, [pushLiveDecision, pushToast, queryClient, setSSEStatus]);
}
