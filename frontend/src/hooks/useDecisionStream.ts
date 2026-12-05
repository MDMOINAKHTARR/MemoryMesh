import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";

import { API_BASE_URL } from "@/lib/api";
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
    setSSEStatus("connecting");
    const source = new EventSource(`${API_BASE_URL}/stream`);

    source.onopen = () => {
      setSSEStatus("live");
    };

    const handleDecision = (event: MessageEvent<string>) => {
      try {
        const raw: unknown = JSON.parse(event.data);
        const decision = DecisionSchema.parse(raw);
        pushLiveDecision(decision);
        void queryClient.invalidateQueries({ queryKey: ["graph"] });
        void queryClient.invalidateQueries({ queryKey: ["decisions"] });
        void queryClient.invalidateQueries({ queryKey: ["sources"] });
        void queryClient.invalidateQueries({ queryKey: ["claim-history"] });
        void queryClient.invalidateQueries({ queryKey: ["meta"] });
      } catch (err) {
        pushToast({
          kind: "error",
          title: "Invalid SSE decision payload",
          description: err instanceof Error ? err.message : String(err),
        });
      }
    };

    source.addEventListener("decision", handleDecision as EventListener);

    source.onerror = () => {
      setSSEStatus("reconnecting");
    };

    return () => {
      source.removeEventListener("decision", handleDecision as EventListener);
      source.close();
    };
  }, [pushLiveDecision, pushToast, queryClient, setSSEStatus]);
}
