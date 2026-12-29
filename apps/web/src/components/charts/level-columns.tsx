"use client";

import type { Tone } from "@/components/shared/figure-card";
import { formatNumberVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";

export interface LevelColumn {
  id: string;
  label: string;
  value: number;
  tone: Tone;
}

/** A few ordered levels side by side, each with its own colour, count and name. */
export function LevelColumns({
  columns,
  label,
  height = 200,
  selectedId = null,
  onSelect,
}: {
  columns: readonly LevelColumn[];
  label: string;
  height?: number;
  selectedId?: string | null;
  onSelect?: (id: string) => void;
}) {
  const largest = Math.max(1, ...columns.map((column) => column.value));
  return (
    <ul
      aria-label={label}
      className="grid gap-1.5 sm:gap-3"
      style={{ gridTemplateColumns: `repeat(${columns.length}, minmax(0, 1fr))` }}
    >
      {columns.map((column) => {
        const chosen = selectedId === column.id;
        const faded = selectedId !== null && !chosen;
        const content = (
          <>
            <span className="flex flex-col justify-end" style={{ height }}>
              <span className="pb-1 text-center text-sm font-bold text-on-surface tabular-nums sm:text-base">
                {formatNumberVi(column.value)}
              </span>
              <span
                aria-hidden="true"
                className="mx-auto block w-full max-w-14 rounded-t-md bg-[var(--tone)]"
                style={{
                  // The figure above takes 28px; a level that is not empty always shows
                  height:
                    column.value > 0 ? Math.max(4, (column.value / largest) * (height - 28)) : 1,
                  opacity: column.value === 0 || faded ? 0.35 : 1,
                }}
              />
            </span>
            <span
              className={cn(
                "block border-t border-border-strong pt-1.5 text-center text-xs leading-4",
                chosen ? "font-bold text-on-surface" : "text-text-secondary",
              )}
            >
              {column.label}
            </span>
          </>
        );
        return (
          <li key={column.id} className={cn(`tone-${column.tone}`, "min-w-0")}>
            {onSelect ? (
              <button
                type="button"
                aria-pressed={chosen}
                disabled={column.value === 0}
                onClick={() => onSelect(column.id)}
                className="block w-full cursor-pointer rounded-lg hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-default disabled:hover:bg-transparent"
              >
                {content}
              </button>
            ) : (
              content
            )}
          </li>
        );
      })}
    </ul>
  );
}
