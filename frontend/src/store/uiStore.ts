import { create } from "zustand";

export type NavPageId =
  | "live-graph"
  | "time-travel"
  | "decision-log"
  | "review-queue"
  | "sources-trust"
  | "confidence"
  | "benchmark"
  | "playground";

interface UIState {
  activePage: NavPageId;
  setActivePage: (page: NavPageId) => void;
}

export const useUIStore = create<UIState>((set) => ({
  activePage: "live-graph",
  setActivePage: (page) => set({ activePage: page }),
}));
