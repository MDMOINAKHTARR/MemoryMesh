import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "press-feedback inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-[5px] font-sans text-m-1 font-medium transition-all duration-150 ease-out disabled:pointer-events-none disabled:opacity-40 cursor-pointer select-none [@media(pointer:coarse)]:min-h-11",
  {
    variants: {
      variant: {
        default:
          "border border-status-current bg-status-current text-surface-raised shadow-[0_1px_0_oklch(100%_0_0/0.18)_inset,0_6px_14px_-8px_var(--status-current)] hover:brightness-110",
        secondary:
          "border border-rule-strong/70 bg-surface-raised text-ink shadow-[var(--shadow-hair)] hover:bg-surface-alt",
        outline:
          "border border-rule bg-transparent text-ink hover:border-rule-strong hover:bg-surface-raised",
        ghost:
          "border border-transparent bg-transparent text-ink-2 hover:bg-surface-alt hover:text-ink",
        destructive:
          "border border-status-rejected bg-status-rejected text-surface-raised shadow-[0_1px_0_oklch(100%_0_0/0.16)_inset,0_6px_14px_-8px_var(--status-rejected)] hover:brightness-110",
        lime:
          "border border-lime-deep bg-lime text-spine shadow-[0_1px_0_oklch(100%_0_0/0.4)_inset,0_6px_16px_-8px_var(--lime-deep)] hover:brightness-[1.03]",
      },
      size: {
        default: "h-9 px-3.5 py-1.5",
        sm: "h-8 px-3 text-m-2",
        lg: "h-11 px-5 text-m0",
        icon: "h-9 w-9",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : "button";
    return (
      <Comp
        className={cn(buttonVariants({ variant, size, className }))}
        ref={ref}
        {...props}
      />
    );
  }
);
Button.displayName = "Button";
