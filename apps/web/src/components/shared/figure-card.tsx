import Link from "next/link";
import type { LucideIcon } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

export type Tone = "red" | "orange" | "amber" | "blue" | "violet" | "teal" | "green" | "slate";

/** One headline number: label, big figure, what changed, one short line underneath. */
export function FigureCard({
  label,
  value,
  badge,
  change,
  note,
  tone = "slate",
  strong = false,
  hero = false,
  icon: Icon,
  href,
  loading = false,
  testId,
  glowKey = 0,
  className,
}: {
  label: string;
  value: React.ReactNode;
  /** Optional inline transient badge (e.g. +325.000 ₫ live gain). */
  badge?: React.ReactNode;
  /** Usually a ChangeBadge. */
  change?: React.ReactNode;
  note?: React.ReactNode;
  tone?: Tone;
  /** Colours the figure itself, for a result that is good or bad. */
  strong?: boolean;
  /** The one card of the row that should be read first. */
  hero?: boolean;
  icon?: LucideIcon;
  href?: string;
  loading?: boolean;
  testId?: string;
  /** Incrementing key to retrigger a brief emerald ring glow without remounting children. */
  glowKey?: number;
  className?: string;
}) {
  return (
    <div
      data-testid={testId}
      className={cn(
        `tone-${tone}`,
        "relative min-w-0 overflow-hidden rounded-xl border p-3.5 sm:p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]",
        hero
          ? "border-transparent bg-[linear-gradient(120deg,#102a43,#1d44b8)] text-white"
          : "border-border bg-surface",
        href && "transition-colors hover:border-[var(--tone)]",
        className,
      )}
    >
      {glowKey > 0 ? (
        <span
          key={`glow-${glowKey}`}
          aria-hidden="true"
          className={cn(
            "pointer-events-none absolute inset-0 rounded-xl",
            hero ? "rda-live-glow-hero" : "rda-live-glow-surface border border-emerald-500",
          )}
        />
      ) : null}
      {hero ? null : (
        <span aria-hidden="true" className="absolute inset-y-0 left-0 w-1 bg-[var(--tone)]" />
      )}
      {href ? (
        <Link
          href={href}
          prefetch={false}
          aria-label={label}
          className="absolute inset-0 rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary"
        />
      ) : null}
      <div className="flex items-start justify-between gap-2">
        <p className={cn("text-[13px] font-medium", hero ? "text-white/85" : "text-text-secondary")}>
          {label}
        </p>
        {Icon ? (
          <span
            aria-hidden="true"
            className={cn(
              "-mt-1 -mr-1 hidden h-8 w-8 shrink-0 items-center justify-center rounded-lg sm:flex",
              hero ? "bg-white/15 text-white" : "bg-[var(--tone-soft)] text-[var(--tone-text)]",
            )}
          >
            <Icon className="h-4 w-4" />
          </span>
        ) : null}
      </div>
      {loading ? (
        <Skeleton className="mt-2 h-8 w-3/4 rounded-md" />
      ) : (
        <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
          <span
            className={cn(
              "text-[1.0625rem] leading-7 font-bold tracking-tight tabular-nums sm:text-2xl sm:leading-8",
              hero ? "text-white" : strong ? "text-[var(--tone-text)]" : "text-on-surface",
            )}
          >
            {value}
          </span>
          {badge}
          {change}
        </div>
      )}
      {note ? (
        <p
          className={cn(
            "mt-1 text-xs leading-5 tabular-nums",
            hero ? "text-white/85" : "text-text-secondary",
          )}
        >
          {note}
        </p>
      ) : null}
    </div>
  );
}

/** Four headline cards, or five: two by two on a phone, one row on a desktop. */
export function FigureRow({
  children,
  label,
  five = false,
}: {
  children: React.ReactNode;
  label: string;
  five?: boolean;
}) {
  return (
    <section
      aria-label={label}
      className={cn(
        "grid grid-cols-2 gap-2.5 sm:gap-3",
        five ? "max-xl:[&>:first-child]:col-span-2 xl:grid-cols-5" : "xl:grid-cols-4",
      )}
    >
      {children}
    </section>
  );
}
