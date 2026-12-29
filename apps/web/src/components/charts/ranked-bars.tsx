"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";

export interface RankedBar {
  id: string;
  label: string;
  value: number;
  /** The figure in words: "12,4 triệu". */
  valueText: string;
  /** What stands behind it, small: "Biên lãi 21,4%". */
  note?: string;
}

/** Named amounts, largest first; a negative amount turns red. Long names stay readable at any width. */
export function RankedBars({
  bars,
  color = "var(--chart-revenue)",
  limit = 8,
  selectedId = null,
  onSelect,
  label,
}: {
  bars: readonly RankedBar[];
  color?: string;
  limit?: number;
  selectedId?: string | null;
  onSelect?: (id: string) => void;
  label: string;
}) {
  const [showAll, setShowAll] = useState(false);
  const largest = Math.max(1, ...bars.map((bar) => Math.abs(bar.value)));
  const shown = showAll ? bars : bars.slice(0, limit);
  return (
    <div>
      <ul aria-label={label} className="space-y-1">
        {shown.map((bar) => {
          const faded = selectedId !== null && selectedId !== bar.id;
          const content = (
            <>
              <span className="flex items-baseline justify-between gap-3 text-sm">
                <span
                  className={cn(
                    "min-w-0 truncate text-on-surface",
                    selectedId === bar.id ? "font-bold" : "font-medium",
                  )}
                >
                  {bar.label}
                </span>
                <span className="shrink-0 tabular-nums">
                  {bar.note ? (
                    <span className="mr-2 text-xs text-text-secondary">{bar.note}</span>
                  ) : null}
                  <span
                    className={cn(
                      "font-bold",
                      bar.value < 0 ? "text-danger-text" : "text-on-surface",
                    )}
                  >
                    {bar.valueText}
                  </span>
                </span>
              </span>
              <span className="mt-1 block h-2 rounded-full bg-surface-subtle" aria-hidden="true">
                <span
                  className={cn("block h-full rounded-full", faded && "opacity-40")}
                  style={{
                    width: `${Math.max((Math.abs(bar.value) / largest) * 100, bar.value === 0 ? 0 : 1)}%`,
                    backgroundColor: bar.value < 0 ? "var(--chart-loss)" : color,
                  }}
                />
              </span>
            </>
          );
          return (
            <li key={bar.id}>
              {onSelect ? (
                <button
                  type="button"
                  aria-pressed={selectedId === bar.id}
                  onClick={() => onSelect(bar.id)}
                  className="block w-full cursor-pointer rounded-lg px-2 py-1.5 text-left hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  {content}
                </button>
              ) : (
                <div className="px-2 py-1.5">{content}</div>
              )}
            </li>
          );
        })}
      </ul>
      {bars.length > limit ? (
        <button
          type="button"
          onClick={() => setShowAll((value) => !value)}
          className="mt-1 cursor-pointer rounded-lg px-2 py-1.5 text-sm font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          {showAll ? "Thu gọn" : `Xem cả ${bars.length} nhóm`}
        </button>
      ) : null}
    </div>
  );
}
