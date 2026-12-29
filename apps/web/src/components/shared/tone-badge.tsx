import type { Tone } from "@/components/shared/figure-card";
import { cn } from "@/lib/utils";

/** A small coloured word for the state or the kind of a row. */
export function ToneBadge({
  tone,
  children,
  className,
}: {
  tone: Tone;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <span
      className={cn(
        `tone-${tone}`,
        "inline-flex shrink-0 items-center gap-1 rounded-full bg-[var(--tone-soft)] px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap text-[var(--tone-text)]",
        className,
      )}
    >
      {children}
    </span>
  );
}
