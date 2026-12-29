"use client";

import { useState } from "react";
import { SlidersHorizontal, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Popover } from "@/components/ui/popover";
import { SideDrawer } from "@/components/ui/side-drawer";

export interface FilterChip {
  key: string;
  label: string;
  onClear: () => void;
}

/**
 * Filters on exactly one row. On a phone they move into a drawer; the rarely used ones always
 * wait behind "Bộ lọc nâng cao" and show up as chips once set.
 */
export function FilterBar({
  lead,
  main,
  advanced,
  chips = [],
  activeCount = 0,
  onReset,
  onDone,
  trailing,
  testId,
}: {
  /** Usually the search box. Stays visible on a phone. */
  lead?: React.ReactNode;
  /** The everyday filters; `stacked` is true inside the phone drawer. */
  main: (stacked: boolean) => React.ReactNode;
  advanced?: React.ReactNode;
  /** Filters set in `advanced`: each one can be removed on its own. */
  chips?: readonly FilterChip[];
  /** Everyday filters in use, for the number on the phone button. */
  activeCount?: number;
  onReset?: () => void;
  /** Runs when the phone drawer is closed with its main button. */
  onDone?: () => void;
  trailing?: React.ReactNode;
  testId?: string;
}) {
  const [open, setOpen] = useState(false);
  const total = activeCount + chips.length;
  return (
    <div data-testid={testId} className="space-y-2">
      <div className="flex items-center gap-2">
        {lead ? <div className="min-w-0 flex-[1.6]">{lead}</div> : null}
        <div className="hidden min-w-0 flex-[3] items-center gap-2 lg:flex">
          {main(false)}
          {advanced ? (
            <Popover
              label="Bộ lọc nâng cao"
              testId={testId ? `${testId}-advanced` : undefined}
              trigger={
                <>
                  <SlidersHorizontal className="h-4 w-4" aria-hidden="true" />
                  <span>Bộ lọc nâng cao{chips.length ? ` (${chips.length})` : ""}</span>
                </>
              }
              triggerClassName="h-10 whitespace-nowrap border border-border-strong bg-surface px-3 text-sm font-medium text-on-surface hover:bg-surface-subtle"
              panelClassName="w-72"
            >
              {advanced}
            </Popover>
          ) : null}
          {trailing}
        </div>
        <Button
          variant="outline"
          data-testid={testId ? `${testId}-mobile` : undefined}
          className={lead ? "h-10 shrink-0 lg:hidden" : "h-10 w-full lg:hidden"}
          onClick={() => setOpen(true)}
        >
          <SlidersHorizontal className="h-4 w-4" aria-hidden="true" />
          Bộ lọc{total ? ` (${total})` : ""}
        </Button>
      </div>
      {chips.length > 0 ? (
        <div className="flex flex-wrap items-center gap-1.5">
          {chips.map((chip) => (
            <button
              key={chip.key}
              type="button"
              onClick={chip.onClear}
              className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-primary-soft px-2.5 py-1 text-xs font-medium text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              {chip.label}
              <X className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="sr-only">Bỏ lọc</span>
            </button>
          ))}
          {onReset && total > 1 ? (
            <button
              type="button"
              onClick={onReset}
              className="cursor-pointer rounded px-1.5 py-1 text-xs font-medium text-text-secondary hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              Xóa tất cả
            </button>
          ) : null}
        </div>
      ) : null}
      <SideDrawer
        open={open}
        title="Bộ lọc"
        onClose={() => setOpen(false)}
        footer={
          <div className="flex w-full gap-2">
            {onReset ? (
              <Button variant="outline" className="h-11 flex-1" onClick={onReset}>
                Xóa bộ lọc
              </Button>
            ) : null}
            <Button
              className="h-11 flex-1"
              onClick={() => {
                setOpen(false);
                onDone?.();
              }}
            >
              Xem kết quả
            </Button>
          </div>
        }
      >
        <div className="space-y-4">
          {main(true)}
          {advanced}
        </div>
      </SideDrawer>
    </div>
  );
}
