"use client";

import { ResponsiveContainer } from "recharts";
import { Skeleton } from "@/components/ui/skeleton";
import { useHydrated } from "@/lib/use-hydrated";
import { cn } from "@/lib/utils";

export const AXIS_TICK = { fontSize: 12, fill: "var(--color-text-secondary)" } as const;
export const GRID = { stroke: "var(--color-border)", vertical: false } as const;
export const BAR_RADIUS: [number, number, number, number] = [4, 4, 0, 0];
export const HOVER_FILL = { fill: "var(--color-surface-subtle)", opacity: 0.7 } as const;

/** Gives a chart its size once the page is running, and a placeholder of the same height before that. */
export function ChartFrame({
  height,
  label,
  children,
  className,
}: {
  height: number;
  /** Read out in place of the picture. */
  label: string;
  children: React.ReactElement;
  className?: string;
}) {
  const ready = useHydrated();
  return (
    <div
      role="img"
      aria-label={label}
      className={cn("w-full min-w-0", className)}
      style={{ height }}
    >
      {ready ? (
        <ResponsiveContainer width="100%" height="100%" minWidth={0}>
          {children}
        </ResponsiveContainer>
      ) : (
        <Skeleton className="h-full w-full rounded-lg" />
      )}
    </div>
  );
}

export interface LegendEntry {
  label: string;
  color: string;
  mark?: "bar" | "line" | "dashed" | "band";
}

export function ChartLegend({ entries }: { entries: readonly LegendEntry[] }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-text-secondary">
      {entries.map((entry) => (
        <li key={entry.label} className="flex items-center gap-1.5">
          <span
            aria-hidden="true"
            className={cn(
              "shrink-0",
              entry.mark === "line" && "h-0.5 w-4 rounded-full",
              entry.mark === "dashed" && "w-4 border-t-2 border-dashed",
              entry.mark === "band" && "h-3 w-4 rounded-sm opacity-25",
              (entry.mark ?? "bar") === "bar" && "h-2.5 w-2.5 rounded-sm",
            )}
            style={
              entry.mark === "dashed"
                ? { borderColor: entry.color }
                : { backgroundColor: entry.color }
            }
          />
          {entry.label}
        </li>
      ))}
    </ul>
  );
}

export interface TipRow {
  label: string;
  value: string;
  color?: string;
  strong?: boolean;
}

/** The box that follows the pointer: a title and the exact figures. */
export function ChartTip({ title, rows }: { title: string; rows: readonly TipRow[] }) {
  return (
    <div className="min-w-44 rounded-lg border border-border-strong bg-surface px-3 py-2 text-xs shadow-lg">
      <p className="font-semibold text-on-surface">{title}</p>
      <dl className="mt-1 space-y-0.5">
        {rows.map((row) => (
          <div key={row.label} className="flex items-center justify-between gap-4">
            <dt className="flex items-center gap-1.5 text-text-secondary">
              {row.color ? (
                <span
                  aria-hidden="true"
                  className="h-2 w-2 rounded-sm"
                  style={{ backgroundColor: row.color }}
                />
              ) : null}
              {row.label}
            </dt>
            <dd
              className={cn(
                "text-right tabular-nums text-on-surface",
                row.strong ? "font-bold" : "font-medium",
              )}
            >
              {row.value}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

export function Panel({
  title,
  note,
  actions,
  children,
  className,
  testId,
}: {
  title: string;
  note?: React.ReactNode;
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  testId?: string;
}) {
  return (
    <section
      data-testid={testId}
      className={cn(
        "min-w-0 rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)] sm:p-5",
        className,
      )}
    >
      <div className="mb-3 flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          <h2 className="text-base font-semibold tracking-tight text-on-surface">{title}</h2>
          {note ? <p className="mt-0.5 text-[13px] text-text-secondary">{note}</p> : null}
        </div>
        {actions}
      </div>
      {children}
    </section>
  );
}
