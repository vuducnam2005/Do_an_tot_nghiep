import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex max-w-full items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-normal break-words transition-colors duration-150",
  {
    variants: {
      variant: {
        default: "border-[#C7D7FE] bg-primary-soft text-primary",
        teal: "border-[#99F6E4] bg-secondary-soft text-secondary",
        warning: "border-warning-border bg-warning-bg text-warning-text",
        success: "border-success-border bg-success-bg text-success-text",
        danger: "border-danger-border bg-danger-bg text-danger-text",
        neutral: "border-border bg-surface-subtle text-text-secondary",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  },
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ variant }), className)} {...props} />
  );
}
