import { create } from "zustand";

import type { Decision } from "@/lib/schemas";

export type NavPageId =
  | "live-graph"
  | "time-travel"
  | "decision-log"
  | "review-queue"
  | "sources-trust"
  | "confidence"
  | "benchmark"
  | "playground";

export type SSEStatus = "connecting" | "live" | "reconnecting";

export interface ToastMessage {
  id: string;
  kind: "error" | "info";
  title: string;
  description?: string;
}

interface UIState {
  activePage: NavPageId;
  selectedClaimId: string | null;
  inspectorOpen: boolean;
  focusClaimId: string | null;
  focusedReviewId: string | null;
  asOf: string | null;
  decisionActionFilter: string;
  decisionSourceFilter: string;
  sseStatus: SSEStatus;
  latestDecision: Decision | null;
  lastEventSeq: number;
  highlightedNewClaimId: string | null;
  highlightedOldClaimId: string | null;
  toasts: ToastMessage[];

  setActivePage: (page: NavPageId) => void;
  setSelectedClaimId: (claimId: string | null) => void;
  setInspectorOpen: (open: boolean) => void;
  focusClaimOnGraph: (claimId: string) => void;
  openReviewItem: (reviewId: string | null) => void;
  clearFocusClaim: () => void;
  setAsOf: (asOf: string | null) => void;
  setDecisionActionFilter: (action: string) => void;
  setDecisionSourceFilter: (source: string) => void;
  setSSEStatus: (status: SSEStatus) => void;
  pushLiveDecision: (decision: Decision) => void;
  clearLiveState: () => void;
  pushToast: (toast: Omit<ToastMessage, "id">) => void;
  dismissToast: (id: string) => void;
}

let toastCounter = 0;

export const useUIStore = create<UIState>((set) => ({
  activePage: "live-graph",
  selectedClaimId: null,
  inspectorOpen: false,
  focusClaimId: null,
  focusedReviewId: null,
  asOf: null,
  decisionActionFilter: "",
  decisionSourceFilter: "",
  sseStatus: "connecting",
  latestDecision: null,
  lastEventSeq: 0,
  highlightedNewClaimId: null,
  highlightedOldClaimId: null,
  toasts: [],

  setActivePage: (page) => set({ activePage: page }),
  setSelectedClaimId: (claimId) =>
    set((state) => ({ selectedClaimId: claimId, inspectorOpen: claimId ? true : state.inspectorOpen })),
  setInspectorOpen: (open) => set({ inspectorOpen: open }),
  focusClaimOnGraph: (claimId) =>
    set({
      activePage: "live-graph",
      selectedClaimId: claimId,
      inspectorOpen: true,
      focusClaimId: claimId,
    }),
  openReviewItem: (reviewId) =>
    set({
      activePage: "review-queue",
      focusedReviewId: reviewId,
    }),
  clearFocusClaim: () => set({ focusClaimId: null }),
  setAsOf: (asOf) => set({ asOf }),
  setDecisionActionFilter: (action) => set({ decisionActionFilter: action }),
  setDecisionSourceFilter: (source) => set({ decisionSourceFilter: source }),
  setSSEStatus: (status) => set({ sseStatus: status }),
  pushLiveDecision: (decision) =>
    set((state) => ({
      latestDecision: decision,
      lastEventSeq: state.lastEventSeq + 1,
      highlightedNewClaimId: decision.new_claim_id ?? null,
      highlightedOldClaimId: decision.old_claim_id ?? null,
      selectedClaimId:
        decision.new_claim_id ?? decision.old_claim_id ?? state.selectedClaimId,
    })),
  clearLiveState: () =>
    set({
      selectedClaimId: null,
      focusClaimId: null,
      latestDecision: null,
      highlightedNewClaimId: null,
      highlightedOldClaimId: null,
    }),
  pushToast: (toast) =>
    set((state) => {
      toastCounter += 1;
      const id = `toast_${toastCounter}`;
      return {
        toasts: [...state.toasts.slice(-3), { ...toast, id }],
      };
    }),
  dismissToast: (id) =>
    set((state) => ({
      toasts: state.toasts.filter((t) => t.id !== id),
    })),
}));
