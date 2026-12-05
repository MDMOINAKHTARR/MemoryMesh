import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider",
  {
    variants: {
      variant: {
        default: "border-border bg-secondary text-secondary-foreground",
        current:
          "border-[color:var(--status-current)]/40 bg-[color:var(--status-current-bg)] text-[color:var(--status-current)]",
        historical:
          "border-[color:var(--status-historical)]/40 bg-[color:var(--status-historical-bg)] text-[color:var(--status-historical)]",
        quarantined:
          "border-[color:var(--status-quarantined)]/40 bg-[color:var(--status-quarantined-bg)] text-[color:var(--status-quarantined)]",
        rejected:
          "border-[color:var(--status-rejected)]/40 bg-[color:var(--status-rejected-bg)] text-[color:var(--status-rejected)]",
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
