"use client";

import { ArrowRightLeft, PackageMinus, PackagePlus, Tags, type LucideIcon } from "lucide-react";
import { formatQuantity, LANES } from "@/components/decisions/policy-helpers";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import type { PolicyBoardResponse, PolicyLane } from "@/types/policy-board";

const ICONS: Record<PolicyLane, LucideIcon> = {
  RESTOCK: PackagePlus,
  TRANSFER: ArrowRightLeft,
  CLEAR_STOCK: PackageMinus,
  REVIEW_PRICE: Tags,
};

/** Four coloured piles of work. Pressing one shows only that pile; pressing it again shows all. */
export function PolicyLanes({
  board,
  active,
  onSelect,
}: {
  board: PolicyBoardResponse | null;
  active: PolicyLane | null;
  onSelect: (lane: PolicyLane | null) => void;
}) {
  return (
    <section
      aria-label="Nhóm quyết định"
      data-testid="policy-lanes"
      className="grid grid-cols-2 gap-2.5 sm:gap-3 xl:grid-cols-4"
    >
      {LANES.map((lane) => {
        const Icon = ICONS[lane.value];
        const selected = active === lane.value;
        return (
          <button
            key={lane.value}
            type="button"
            data-testid={`lane-${lane.value}`}
            aria-pressed={selected}
            onClick={() => onSelect(selected ? null : lane.value)}
            className={cn(
              `tone-${lane.tone}`,
              "flex min-w-0 cursor-pointer items-center gap-3 rounded-xl border border-l-4 p-3.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              selected
                ? "border-[var(--tone)] bg-[var(--tone-soft)]"
                : "border-border bg-surface hover:border-[var(--tone)] hover:bg-[var(--tone-soft)]",
              "border-l-[var(--tone)]",
            )}
          >
            <span className="hidden h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-[var(--tone-soft)] text-[var(--tone-text)] sm:flex">
              <Icon className="h-5 w-5" aria-hidden="true" />
            </span>
            <span className="min-w-0">
              {board ? (
                <span className="block text-2xl leading-7 font-bold text-[var(--tone-text)] tabular-nums">
                  {formatQuantity(board.lane_counts[lane.value] ?? 0)}
                </span>
              ) : (
                <Skeleton className="h-7 w-12 rounded-md" />
              )}
              <span className="block text-sm leading-5 font-semibold text-on-surface">
                {lane.label}
              </span>
              <span className="block text-xs leading-4 text-text-secondary">{lane.hint}</span>
            </span>
          </button>
        );
      })}
    </section>
  );
}
