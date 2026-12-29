"use client";

import { useEffect, useRef } from "react";
import { cn } from "@/lib/utils";

export interface PageTab<T extends string> {
  id: T;
  label: string;
  /** Shown instead of `label` below the xl breakpoint. */
  short?: string;
  testId?: string;
}

/** Underlined tabs at the top of a page. On a narrow screen the row scrolls instead of being cut. */
export function PageTabs<T extends string>({
  label,
  tabs,
  active,
  onSelect,
  children,
}: {
  label: string;
  tabs: readonly PageTab<T>[];
  active: T;
  onSelect: (id: T) => void;
  /** Small actions at the end of the row. */
  children?: React.ReactNode;
}) {
  const rowRef = useRef<HTMLDivElement>(null);

  // On a phone the open tab may start outside the visible part of the row.
  useEffect(() => {
    const row = rowRef.current;
    const tab = row?.querySelector<HTMLElement>('[aria-selected="true"]');
    if (!row || !tab) return;
    row.scrollLeft = tab.offsetLeft - row.offsetLeft - (row.clientWidth - tab.offsetWidth) / 2;
  }, [active]);

  return (
    <div className="flex items-end justify-between gap-3 border-b border-border">
      <div
        ref={rowRef}
        role="tablist"
        aria-label={label}
        className="-mb-px flex min-w-0 overflow-x-auto [scrollbar-width:none]"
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
              "min-h-11 shrink-0 cursor-pointer border-b-2 px-3 text-sm font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary",
              tab.id === active
                ? "border-primary text-primary"
                : "border-transparent text-text-secondary hover:text-on-surface",
            )}
          >
            {tab.short ? (
              <>
                <span className="xl:hidden">{tab.short}</span>
                <span className="hidden xl:inline">{tab.label}</span>
              </>
            ) : (
              tab.label
            )}
          </button>
        ))}
      </div>
      {children ? <div className="flex shrink-0 items-center gap-1 pb-1">{children}</div> : null}
    </div>
  );
}
