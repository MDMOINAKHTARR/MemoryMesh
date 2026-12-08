import { AlertCircle, Check, X } from "lucide-react";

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
      className="pointer-events-none fixed right-4 bottom-9 z-50 flex w-[min(22rem,calc(100vw-2rem))] flex-col gap-2"
    >
      {toasts.map((toast) => {
        const isError = toast.kind === "error";
        return (
          <div
            key={toast.id}
            role={isError ? "alert" : "status"}
            className={cn(
              "rise-in glass relative flex items-start gap-3 overflow-hidden rounded-[6px] border-l-[3px] p-3 text-m-1 text-ink shadow-[var(--shadow-float)]",
              isError
                ? "border-l-status-rejected"
                : "border-l-status-current"
            )}
          >
            <span
              className={cn(
                "mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full",
                isError
                  ? "bg-status-rejected-soft text-status-rejected"
                  : "bg-status-current-soft text-status-current"
              )}
            >
              {isError ? (
                <AlertCircle className="h-3.5 w-3.5" />
              ) : (
                <Check className="h-3.5 w-3.5" />
              )}
            </span>
            <div className="min-w-0 flex-1">
              <p className="font-sans font-semibold leading-snug text-ink">
                {toast.title}
              </p>
              {toast.description && (
                <p className="mt-0.5 break-words font-serif text-m-1 leading-snug text-ink-2">
                  {toast.description}
                </p>
              )}
            </div>
            <button
              type="button"
              aria-label="Dismiss notification"
              onClick={() => dismissToast(toast.id)}
              className="pointer-events-auto shrink-0 cursor-pointer rounded-[3px] p-0.5 text-ink-3 transition-colors hover:bg-surface-alt hover:text-ink"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
