import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-[999px] font-mono text-m-2 font-semibold uppercase tracking-[0.04em] leading-snug px-2 py-1",
  {
    variants: {
      variant: {
        default: "border border-rule bg-surface-alt text-ink-2",
        current: "border border-status-current/40 text-status-current bg-status-current-soft",
        historical:
          "border border-status-historical/60 text-status-historical-ink line-through bg-transparent",
        quarantined: "bg-status-quarantined text-ink border border-spine/20",
        rejected: "border border-status-rejected/40 text-status-rejected bg-status-rejected-soft",
        scoped: "border border-status-scoped/35 text-status-scoped-ink bg-status-scoped-soft",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}
