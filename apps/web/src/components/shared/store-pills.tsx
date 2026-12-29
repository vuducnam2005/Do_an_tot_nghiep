"use client";

import { useEffect, useRef } from "react";
import { MapPin } from "lucide-react";
import { shortStoreName } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";

export interface StoreOption {
  id: string;
  code: string;
  name: string;
  /** Shown as a badge: how many decisions wait at this store. */
  count?: number;
  urgent?: boolean;
}

function CountMark({ count, urgent }: { count: number; urgent: boolean }) {
  return (
    <span
      className={cn(
        urgent ? "tone-red" : count > 0 ? "tone-amber" : "tone-green",
        "inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-[var(--tone-soft)] px-1.5 text-[11px] font-bold text-[var(--tone-text)] tabular-nums",
      )}
    >
      {count}
    </span>
  );
}

/** Whole chain or one store. An account of a single store sees that store's name instead of a choice. */
export function StorePills({
  stores,
  value,
  onChange,
  allLabel = "Toàn chuỗi",
  allCount,
  locked = false,
  compact = false,
  label = "Phạm vi cơ sở",
  testId,
}: {
  stores: readonly StoreOption[];
  value: string | null;
  onChange: (storeId: string | null) => void;
  /** Null when one store must be chosen. */
  allLabel?: string | null;
  allCount?: number;
  /** The account belongs to one store. */
  locked?: boolean;
  /** Leaves out the store codes, for a row shared with other controls. */
  compact?: boolean;
  label?: string;
  testId?: string;
}) {
  const rowRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const row = rowRef.current;
    const chosen = row?.querySelector<HTMLElement>('[aria-pressed="true"]');
    if (!row || !chosen) return;
    row.scrollLeft = chosen.offsetLeft - row.offsetLeft - (row.clientWidth - chosen.offsetWidth) / 2;
  }, [value, stores.length]);

  if (locked) {
    const own = stores[0];
    if (!own) return null;
    return (
      <span
        data-testid={testId}
        className="tone-blue inline-flex h-10 items-center gap-2 rounded-lg border border-[var(--tone)] bg-[var(--tone-soft)] px-3 text-sm font-semibold text-[var(--tone-text)]"
      >
        <MapPin className="h-4 w-4" aria-hidden="true" />
        {own.name}
        {own.count === undefined ? null : (
          <CountMark count={own.count} urgent={own.urgent ?? false} />
        )}
      </span>
    );
  }
  const options: { id: string | null; text: string; code?: string; count?: number; urgent: boolean }[] = [
    ...(allLabel === null
      ? []
      : [
          {
            id: null,
            text: allLabel,
            count: allCount,
            urgent: stores.some((store) => store.urgent),
          },
        ]),
    ...stores.map((store) => ({
      id: store.id,
      text: shortStoreName(store.name),
      code: store.code,
      count: store.count,
      urgent: store.urgent ?? false,
    })),
  ];
  return (
    <div
      ref={rowRef}
      role="group"
      aria-label={label}
      data-testid={testId}
      className="flex min-w-0 gap-1.5 overflow-x-auto p-0.5 pr-3 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
    >
      {options.map((option) => (
        <button
          key={option.id ?? "all"}
          type="button"
          aria-pressed={option.id === value}
          onClick={() => onChange(option.id)}
          className={cn(
            compact ? "px-2.5 text-[13px]" : "px-3 text-sm",
            "inline-flex h-10 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg border font-medium whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
            option.id === value
              ? "border-primary bg-primary-soft font-semibold text-primary"
              : "border-border-strong bg-surface text-on-surface hover:border-primary",
          )}
        >
          {option.code && !compact ? (
            <span className="text-xs font-semibold text-text-secondary lg:max-[1380px]:hidden">{option.code}</span>
          ) : null}
          {option.text}
          {option.count === undefined ? null : (
            <CountMark count={option.count} urgent={option.urgent} />
          )}
        </button>
      ))}
    </div>
  );
}
