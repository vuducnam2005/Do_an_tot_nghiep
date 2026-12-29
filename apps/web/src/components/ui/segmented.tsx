import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** Same height and border as every other control in a filter row (16px on mobile to prevent iOS Safari zoom). */
export const FILTER_CONTROL =
  "h-10 rounded-lg border border-border-strong bg-surface px-3 text-base sm:text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary";

export interface SegmentOption<T extends string | number> {
  value: T;
  label: ReactNode;
  ariaLabel?: string;
  testId?: string;
}

/** Two to five choices that fit on one line; anything longer belongs in a select. */
export function Segmented<T extends string | number>({
  label,
  options,
  value,
  onChange,
  className,
}: {
  label: string;
  options: readonly SegmentOption<T>[];
  value: T;
  onChange: (next: T) => void;
  className?: string;
}) {
  return (
    <div
      role="group"
      aria-label={label}
      className={cn(
        "inline-flex h-10 max-w-full min-w-0 shrink-0 items-stretch overflow-x-auto rounded-lg border border-border-strong bg-surface p-0.5 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden",
        className,
      )}
    >
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          aria-label={option.ariaLabel}
          data-testid={option.testId}
          onClick={() => onChange(option.value)}
          className={cn(
            "inline-flex flex-1 shrink-0 cursor-pointer items-center justify-center gap-1.5 rounded-md px-2.5 text-xs font-medium whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
            option.value === value
              ? "bg-primary-soft text-primary font-semibold"
              : "text-text-secondary hover:text-on-surface",
          )}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
