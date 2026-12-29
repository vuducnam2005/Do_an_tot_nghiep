"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { ChartLegend } from "@/components/charts/chart-parts";
import { buildDecisionsHref } from "@/components/decisions/policy-helpers";
import { showShort } from "@/components/forecasting/forecast-look";
import { ChangeBadge } from "@/components/shared/change-badge";
import { shortStoreName } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { BranchForecastItem, ForecastTargetMetric } from "@/types/forecasting";

const BEFORE = "var(--chart-previous)";
const AHEAD = "var(--chart-forecast)";
const HEIGHT = 170;

function Column({
  value,
  top,
  color,
  text,
  strong,
}: {
  value: number;
  top: number;
  color: string;
  text: string;
  strong?: boolean;
}) {
  return (
    <span className="flex w-1/2 max-w-11 min-w-0 flex-col items-center justify-end">
      <span
        className={cn(
          "mb-1 text-[11px] whitespace-nowrap tabular-nums sm:text-xs",
          strong ? "font-bold text-on-surface" : "max-sm:hidden text-text-secondary",
        )}
      >
        {text}
      </span>
      <span
        aria-hidden="true"
        className="block w-full max-w-6 rounded-t"
        style={{ height: Math.max(2, (value / top) * HEIGHT), backgroundColor: color }}
      />
    </span>
  );
}

/** Each store's coming days beside the same number of days just sold; one press opens its restocking. */
export function BranchForecastChart({
  branches,
  metric,
  horizon,
  canDecide,
}: {
  branches: readonly BranchForecastItem[];
  metric: ForecastTargetMetric;
  horizon: number;
  canDecide: boolean;
}) {
  const top = Math.max(
    1,
    ...branches.map((item) =>
      Math.max(item.total_predicted_value ?? 0, item.previous_total_value ?? 0),
    ),
  );
  const rising = branches.filter((item) => (item.change_pct ?? 0) > 0);
  const first = rising.sort((a, b) => (b.change_pct ?? 0) - (a.change_pct ?? 0))[0];
  const desktopGridCols =
    branches.length === 6
      ? "sm:grid-cols-3 xl:grid-cols-6"
      : branches.length === 4
        ? "sm:grid-cols-4"
        : "sm:grid-cols-5";
  return (
    <div className="space-y-3">
      <ChartLegend
        entries={[
          { label: `${horizon} ngày vừa qua`, color: BEFORE },
          { label: `Dự báo ${horizon} ngày tới`, color: AHEAD },
        ]}
      />

      {/* Mobile (<640px) Horizontal Forecast Comparison List — fits all 5 or 6 locations cleanly */}
      <ul className="space-y-2.5 sm:hidden">
        {branches.map((item) => {
          const leads = item.location_id === first?.location_id;
          const prevPct = Math.min(
            100,
            Math.max(3, Math.round(((item.previous_total_value ?? 0) / top) * 100)),
          );
          const nextPct = Math.min(
            100,
            Math.max(3, Math.round(((item.total_predicted_value ?? 0) / top) * 100)),
          );
          return (
            <li
              key={`mob-${item.location_id}`}
              className={cn(
                "space-y-2 rounded-xl border border-border px-3 py-2.5 text-xs",
                leads ? "tone-teal border-[var(--tone)] bg-[var(--tone-soft)]" : "bg-surface-subtle/35",
              )}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-on-surface">
                  {shortStoreName(item.location_name)}
                </span>
                <div className="flex items-center gap-1.5">
                  <ChangeBadge value={item.change_pct} />
                  {canDecide ? (
                    <Link
                      href={buildDecisionsHref({ locationId: item.location_id, group: "STOCKOUT" })}
                      aria-label={`Chuẩn bị hàng cho ${item.location_name}`}
                      className="inline-flex h-7 items-center gap-0.5 rounded-md border border-border-strong bg-surface px-2 text-[11px] font-semibold text-primary"
                    >
                      <span>Chuẩn bị</span>
                      <ArrowRight className="h-3 w-3" aria-hidden="true" />
                    </Link>
                  ) : null}
                </div>
              </div>
              {item.total_predicted_value === null ? (
                <p className="text-text-secondary">Chưa có dự báo</p>
              ) : (
                <div className="space-y-1 tabular-nums">
                  {item.previous_total_value !== null ? (
                    <div className="flex items-center gap-2">
                      <div className="h-2 flex-1 overflow-hidden rounded-full bg-surface-subtle">
                        <div
                          className="h-full rounded-full"
                          style={{ width: `${prevPct}%`, backgroundColor: BEFORE }}
                        />
                      </div>
                      <span className="w-20 shrink-0 text-right text-[11px] text-text-secondary">
                        {showShort(item.previous_total_value, metric)}
                      </span>
                    </div>
                  ) : null}
                  <div className="flex items-center gap-2">
                    <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-surface-subtle">
                      <div
                        className="h-full rounded-full"
                        style={{ width: `${nextPct}%`, backgroundColor: AHEAD }}
                      />
                    </div>
                    <span className="w-20 shrink-0 text-right font-bold text-on-surface">
                      {showShort(item.total_predicted_value, metric)}
                    </span>
                  </div>
                </div>
              )}
            </li>
          );
        })}
      </ul>

      <ul className={cn("hidden gap-3 sm:grid", desktopGridCols)}>
        {branches.map((item) => {
          const leads = item.location_id === first?.location_id;
          return (
            <li
              key={item.location_id}
              data-testid="branch-forecast"
              className={cn(
                "flex min-w-0 flex-col items-center rounded-lg px-0.5 pt-2 pb-2.5 sm:px-2",
                leads && "tone-teal bg-[var(--tone-soft)]",
              )}
            >
              <span
                className="flex w-full items-end justify-center gap-0.5 border-b border-border-strong sm:gap-1.5"
                style={{ height: HEIGHT + 24 }}
              >
                {item.total_predicted_value === null ? (
                  <span className="pb-3 text-center text-xs text-text-secondary">
                    Chưa có dự báo
                  </span>
                ) : (
                  <>
                    {item.previous_total_value === null ? null : (
                      <Column
                        value={item.previous_total_value}
                        top={top}
                        color={BEFORE}
                        text={showShort(item.previous_total_value, metric)}
                      />
                    )}
                    <Column
                      strong
                      value={item.total_predicted_value}
                      top={top}
                      color={AHEAD}
                      text={showShort(item.total_predicted_value, metric)}
                    />
                  </>
                )}
              </span>
              <span className="mt-2 text-center text-xs leading-4 font-semibold text-on-surface sm:text-sm">
                {shortStoreName(item.location_name)}
              </span>
              <span className="mt-1.5">
                <ChangeBadge value={item.change_pct} />
              </span>
              {canDecide ? (
                <Link
                  href={buildDecisionsHref({ locationId: item.location_id, group: "STOCKOUT" })}
                  aria-label={`Chuẩn bị hàng cho ${item.location_name}`}
                  className="mt-2 inline-flex h-8 items-center gap-1 rounded-lg border border-border-strong bg-surface px-2 text-xs font-semibold text-primary hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <span className="whitespace-nowrap max-lg:hidden">Chuẩn bị</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              ) : null}
            </li>
          );
        })}
      </ul>
      {first ? (
        <p className="text-sm text-text-secondary">
          <strong className="text-on-surface">{first.location_name}</strong> sắp tăng nhu cầu mạnh
          nhất, nên chuẩn bị nguồn hàng trước.
        </p>
      ) : null}
    </div>
  );
}
