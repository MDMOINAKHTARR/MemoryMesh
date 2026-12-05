import { AlertCircle, CheckCircle2, X } from "lucide-react";

import { cn } from "@/lib/utils";
import { useUIStore } from "@/store/uiStore";

export function ToastContainer() {
  const toasts = useUIStore((s) => s.toasts);
  const dismissToast = useUIStore((s) => s.dismissToast);

  if (toasts.length === 0) return null;

  return (
    <div
      aria-live="polite"
      aria-label="Notifications"
      className="pointer-events-none fixed right-4 bottom-12 z-50 flex w-80 flex-col gap-2"
    >
      {toasts.map((toast) => {
        const isError = toast.kind === "error";
        return (
          <div
            key={toast.id}
            role={isError ? "alert" : "status"}
            className={cn(
              "pointer-events-auto flex items-start gap-2.5 rounded-md border bg-card/95 p-3 text-xs shadow-lg backdrop-blur-sm",
              isError
                ? "border-[color:var(--status-rejected)]/60 text-foreground"
                : "border-[color:var(--status-current)]/50 text-foreground"
            )}
          >
            {isError ? (
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[color:var(--status-rejected)]" />
            ) : (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[color:var(--status-current)]" />
            )}
            <div className="min-w-0 flex-1">
              <p className="font-semibold">{toast.title}</p>
              {toast.description && (
                <p className="mt-0.5 break-words text-[11px] text-muted-foreground">
                  {toast.description}
                </p>
              )}
            </div>
            <button
              type="button"
              aria-label="Dismiss notification"
              onClick={() => dismissToast(toast.id)}
              className="rounded p-0.5 text-muted-foreground hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
