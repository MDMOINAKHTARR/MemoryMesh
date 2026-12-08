import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { AppShell } from "@/components/AppShell";
import { ApiError } from "@/lib/api";
import { useUIStore } from "@/store/uiStore";

const queryClient = new QueryClient({
  queryCache: new QueryCache({
    onError: (error, query) => {
      if (query.queryKey[0] === "health") return;
      if (
        query.queryKey[0] === "claim-history" &&
        error instanceof ApiError &&
        error.status === 404
      ) {
        return;
      }
      useUIStore.getState().pushToast({
        kind: "error",
        title: "API request failed",
        description: error instanceof Error ? error.message : String(error),
      });
    },
  }),
  defaultOptions: {
    queries: {
      staleTime: 5_000,
      refetchOnWindowFocus: false,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AppShell />
    </QueryClientProvider>
  );
}

export default App;
