"use client";

import { useEffect, useRef } from "react";
import type { PageTab } from "@/components/ui/page-tabs";
import { cn } from "@/lib/utils";

/** Second-level tabs, below PageTabs. The row scrolls on a narrow screen. */
export function PillTabs<T extends string>({
  label,
  tabs,
  active,
  onSelect,
}: {
  label: string;
  tabs: readonly PageTab<T>[];
  active: T;
  onSelect: (id: T) => void;
}) {
  const rowRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const row = rowRef.current;
    const tab = row?.querySelector<HTMLElement>('[aria-selected="true"]');
    if (!row || !tab) return;
    row.scrollLeft = tab.offsetLeft - row.offsetLeft - (row.clientWidth - tab.offsetWidth) / 2;
  }, [active]);
  return (
    <div
      ref={rowRef}
      role="tablist"
      aria-label={label}
      className="flex min-w-0 gap-1.5 overflow-x-auto p-0.5 pr-3 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
    >
      {tabs.map((tab) => (
        <button
          key={tab.id}
          type="button"
          role="tab"
          aria-selected={tab.id === active}
          data-testid={tab.testId}
          onClick={() => onSelect(tab.id)}
          className={cn(
            "h-9 shrink-0 cursor-pointer rounded-full px-4 text-sm font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
            tab.id === active
              ? "bg-primary text-on-primary"
              : "bg-surface-subtle text-text-secondary hover:text-on-surface",
          )}
        >
          {tab.label}
        </button>
      ))}
    </div>
  );
}
