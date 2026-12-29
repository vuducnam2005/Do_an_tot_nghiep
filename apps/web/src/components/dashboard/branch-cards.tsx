"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { LiveGainBadge, RollingNumber } from "@/components/dashboard/live-figures";
import { ChangeBadge } from "@/components/shared/change-badge";
import type { Tone } from "@/components/shared/figure-card";
import {
  formatCompactVnd,
  formatCurrencyVnd,
  formatPercentVi,
  shortStoreName,
} from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { PolicyBoardLocation } from "@/types/policy-board";
import type { ProfitBranch } from "@/types/profit";

const FALLING_PCT = -10;

function readStatus(
  branch: ProfitBranch,
  decisions: PolicyBoardLocation | undefined,
): { text: string; tone: Tone } {
  if (decisions && decisions.urgent_count > 0) {
    return { text: `${decisions.urgent_count} mặt hàng cần xử lý gấp`, tone: "red" };
  }
  if ((branch.previous?.net_revenue_growth_pct ?? 0) <= FALLING_PCT) {
    return { text: "Doanh thu giảm, cần kiểm tra", tone: "amber" };
  }
  if (decisions && decisions.undecided_count > 0) {
    return { text: `${decisions.undecided_count} việc cần quyết định`, tone: "amber" };
  }
  return { text: "Ổn định", tone: "green" };
}

function formatBranchRevenue(amount: number, liveToday: boolean): string {
  if (liveToday && Math.abs(amount) < 100_000_000) {
    return formatCurrencyVnd(amount);
  }
  return formatCompactVnd(amount);
}

/** One card per store: what it sold, what it earned and whether something needs a decision. */
export function BranchCards({
  branches,
  locations,
  showProfit,
  liveToday = false,
  scopeKey = "default",
  pulseKey = 0,
  branchDeltas = {},
  onSelect,
}: {
  branches: readonly ProfitBranch[];
  locations: readonly PolicyBoardLocation[];
  showProfit: boolean;
  liveToday?: boolean;
  scopeKey?: string;
  pulseKey?: number;
  branchDeltas?: Record<string, number>;
  onSelect: (locationId: string) => void;
}) {
  return (
    <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5" data-testid="branch-cards">
      {branches.map((branch) => {
        const decisions = locations.find((place) => place.location_id === branch.location_id);
        const status = readStatus(branch, decisions);
        const id = branch.location_id;
        const gainDelta = id ? (branchDeltas[id] ?? 0) : 0;
        const isGlowing = liveToday && gainDelta > 0 && pulseKey > 0;
        return (
          <li
            key={branch.location_code}
            data-testid={id ? `branch-card-${branch.location_code}` : undefined}
            className="relative flex min-w-0 flex-col rounded-xl border border-border bg-surface p-3.5 transition-colors hover:border-primary"
          >
            {isGlowing ? (
              <span
                key={`glow-${pulseKey}`}
                aria-hidden="true"
                className="rda-live-glow-surface pointer-events-none absolute inset-0 rounded-xl border border-emerald-500"
              />
            ) : null}
            <button
              type="button"
              disabled={id === null}
              onClick={() => id && onSelect(id)}
              className="cursor-pointer rounded-md text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span className="flex items-center justify-between gap-2">
                <span className="truncate text-sm font-semibold text-on-surface">
                  {shortStoreName(branch.location_name)}
                </span>
                <ChangeBadge value={branch.previous?.net_revenue_growth_pct} />
              </span>
              <span className="mt-1 flex flex-wrap items-center gap-1.5 text-lg leading-7 font-bold text-on-surface tabular-nums">
                {liveToday ? (
                  <RollingNumber
                    value={branch.net_revenue}
                    scopeKey={`${scopeKey}|${branch.location_code}`}
                    format={(amount) => formatBranchRevenue(amount, true)}
                  />
                ) : (
                  formatCompactVnd(branch.net_revenue)
                )}
                {liveToday ? (
                  <LiveGainBadge
                    delta={gainDelta}
                    pulseKey={pulseKey}
                    variant="card"
                    testId={`branch-live-gain-${branch.location_code}`}
                  />
                ) : null}
              </span>
              <span
                aria-hidden="true"
                className="mt-1 block h-1.5 overflow-hidden rounded-full bg-surface-subtle"
              >
                <span
                  className="block h-full rounded-full bg-[var(--chart-revenue)] transition-[width] duration-500 ease-out"
                  style={{ width: `${Math.max(branch.revenue_share_pct, branch.net_revenue > 0 ? 2 : 0)}%` }}
                />
              </span>
              <span className="mt-1.5 flex justify-between gap-2 text-xs text-text-secondary tabular-nums">
                <span>Tỷ trọng</span>
                <span className="font-semibold text-on-surface">
                  {formatPercentVi(branch.revenue_share_pct)}
                </span>
              </span>
              {showProfit && branch.gross_profit !== null ? (
                <span className="mt-0.5 flex justify-between gap-2 text-xs text-text-secondary tabular-nums">
                  <span>{branch.gross_profit < 0 ? "Lỗ gộp" : "Lãi gộp"}</span>
                  <span
                    className={cn(
                      "font-semibold",
                      branch.gross_profit < 0 ? "text-danger-text" : "text-success-text",
                    )}
                  >
                    {formatBranchRevenue(Math.abs(branch.gross_profit), liveToday)} ·{" "}
                    {formatPercentVi(branch.gross_margin_pct)}
                  </span>
                </span>
              ) : null}
            </button>
            {id ? (
              <Link
                href={`/decisions?location_id=${encodeURIComponent(id)}`}
                className={cn(
                  `tone-${status.tone}`,
                  "mt-3 flex items-center justify-between gap-2 rounded-lg bg-[var(--tone-soft)] px-2.5 py-1.5 text-xs font-semibold text-[var(--tone-text)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                )}
              >
                {status.text}
                <ArrowRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              </Link>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}
