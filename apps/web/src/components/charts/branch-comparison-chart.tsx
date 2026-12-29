"use client";

import { Bar, BarChart, CartesianGrid, Cell, LabelList, Tooltip, XAxis, YAxis } from "recharts";
import {
  AXIS_TICK,
  BAR_RADIUS,
  ChartFrame,
  ChartLegend,
  ChartTip,
  GRID,
  HOVER_FILL,
  type LegendEntry,
} from "@/components/charts/chart-parts";
import {
  formatCompactVnd,
  formatCurrencyVnd,
  formatPercentVi,
  shortStoreName,
} from "@/lib/formatters/retail";
import type { ProfitBranch } from "@/types/profit";

const REVENUE = "var(--chart-revenue)";
const PROFIT = "var(--chart-profit)";

function BranchTip({
  active,
  payload,
  showProfit,
}: {
  active?: boolean;
  payload?: readonly { payload?: ProfitBranch }[];
  showProfit: boolean;
}) {
  const branch = active ? payload?.[0]?.payload : undefined;
  if (!branch) return null;
  return (
    <ChartTip
      title={branch.location_name}
      rows={[
        {
          label: "Doanh thu thuần",
          value: formatCurrencyVnd(branch.net_revenue),
          color: REVENUE,
          strong: true,
        },
        ...(showProfit && branch.gross_profit !== null
          ? [
              {
                label: branch.gross_profit < 0 ? "Lỗ gộp" : "Lãi gộp",
                value: formatCurrencyVnd(branch.gross_profit),
                color: PROFIT,
                strong: true,
              },
              { label: "Biên lãi", value: formatPercentVi(branch.gross_margin_pct) },
            ]
          : []),
        { label: "Tỷ trọng doanh thu", value: formatPercentVi(branch.revenue_share_pct) },
      ]}
    />
  );
}

/** Revenue and gross profit of each store side by side, in the same money scale. */
export function BranchComparisonChart({
  branches,
  showProfit,
  showMargin = false,
  selectedId = null,
  onSelect,
  height = 280,
}: {
  branches: readonly ProfitBranch[];
  showProfit: boolean;
  /** Writes each store's margin above its profit column. */
  showMargin?: boolean;
  selectedId?: string | null;
  onSelect?: (locationId: string) => void;
  height?: number;
}) {
  const legend: LegendEntry[] = [
    { label: "Doanh thu thuần", color: REVENUE },
    ...(showProfit
      ? [{ label: showMargin ? "Lãi gộp (kèm biên lãi %)" : "Lãi gộp", color: PROFIT }]
      : []),
  ];
  const faded = (branch: ProfitBranch) =>
    selectedId !== null && branch.location_id !== selectedId ? 0.35 : 1;
  const maxVal = Math.max(
    1,
    ...branches.map((branch) =>
      Math.max(branch.net_revenue ?? 0, showProfit ? Math.abs(branch.gross_profit ?? 0) : 0),
    ),
  );
  const summary = branches
    .map((branch) => `${branch.location_name}: ${formatCompactVnd(branch.net_revenue)}`)
    .join("; ");
  return (
    <div className="space-y-2">
      <ChartLegend entries={legend} />

      {/* Mobile (<640px) Horizontal Paired Progress Bars — zero X-axis label collision */}
      <ul
        aria-label={`Doanh thu theo cơ sở. ${summary}`}
        className="space-y-2.5 pt-1 sm:hidden"
      >
        {branches.map((branch) => {
          const isFaded = selectedId !== null && branch.location_id !== selectedId;
          const revPct = Math.min(100, Math.max(3, Math.round(((branch.net_revenue ?? 0) / maxVal) * 100)));
          const profitVal = branch.gross_profit ?? 0;
          const profPct = Math.min(100, Math.max(3, Math.round((Math.abs(profitVal) / maxVal) * 100)));
          const content = (
            <div className="space-y-1.5">
              <div className="flex items-baseline justify-between gap-2 text-xs">
                <span className="truncate font-semibold text-on-surface">
                  {shortStoreName(branch.location_name)}
                </span>
                <span className="shrink-0 text-[11px] text-text-secondary tabular-nums">
                  {showMargin && branch.gross_margin_pct !== null
                    ? `Biên lãi ${formatPercentVi(branch.gross_margin_pct)} · `
                    : ""}
                  Tỷ trọng {formatPercentVi(branch.revenue_share_pct)}
                </span>
              </div>
              <div className="flex items-center gap-2 text-xs tabular-nums">
                <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-surface-subtle">
                  <div
                    className="h-full rounded-full"
                    style={{ width: `${revPct}%`, backgroundColor: REVENUE }}
                  />
                </div>
                <span className="w-20 shrink-0 text-right font-bold text-on-surface">
                  {formatCompactVnd(branch.net_revenue)}
                </span>
              </div>
              {showProfit && branch.gross_profit !== null ? (
                <div className="flex items-center gap-2 text-xs tabular-nums">
                  <div className="h-2 flex-1 overflow-hidden rounded-full bg-surface-subtle">
                    <div
                      className="h-full rounded-full"
                      style={{
                        width: `${profPct}%`,
                        backgroundColor: profitVal < 0 ? "var(--chart-loss)" : PROFIT,
                      }}
                    />
                  </div>
                  <span
                    className={`w-20 shrink-0 text-right text-[11.5px] font-semibold ${
                      profitVal < 0 ? "text-danger-text" : "text-emerald-700"
                    }`}
                  >
                    {formatCompactVnd(profitVal)}
                  </span>
                </div>
              ) : null}
            </div>
          );

          const branchLocationId = branch.location_id;

          return (
            <li
              key={branch.location_code}
              className={`rounded-xl border border-border bg-surface-subtle/35 px-3 py-2.5 transition-opacity ${
                isFaded ? "opacity-45" : "opacity-100"
              }`}
            >
              {onSelect && branchLocationId ? (
                <button
                  type="button"
                  onClick={() => onSelect(branchLocationId)}
                  className="block w-full cursor-pointer text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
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

      <div className="hidden sm:block">
      <ChartFrame height={height} label={`Doanh thu theo cơ sở. ${summary}`}>
        <BarChart
          data={[...branches]}
          margin={{ top: showMargin ? 20 : 8, right: 4, left: 0, bottom: 0 }}
          barGap={2}
          barCategoryGap="28%"
          onClick={(event) => {
            const index = Number(event?.activeTooltipIndex);
            const id = Number.isInteger(index) ? branches[index]?.location_id : null;
            if (id) onSelect?.(id);
          }}
          className={onSelect ? "cursor-pointer" : undefined}
        >
          <CartesianGrid {...GRID} />
          <XAxis
            dataKey={(branch: ProfitBranch) => shortStoreName(branch.location_name)}
            tick={{ ...AXIS_TICK, width: 84 }}
            interval={0}
            height={50}
            tickLine={false}
            axisLine={{ stroke: "var(--color-border-strong)" }}
          />
          <YAxis
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={false}
            width={62}
            tickFormatter={formatCompactVnd}
          />
          <Tooltip cursor={HOVER_FILL} content={<BranchTip showProfit={showProfit} />} />
          <Bar
            dataKey="net_revenue"
            fill={REVENUE}
            radius={BAR_RADIUS}
            maxBarSize={24}
            isAnimationActive={false}
          >
            {branches.map((branch) => (
              <Cell key={branch.location_code} fillOpacity={faded(branch)} />
            ))}
          </Bar>
          {showProfit ? (
            <Bar
              dataKey="gross_profit"
              fill={PROFIT}
              radius={BAR_RADIUS}
              maxBarSize={24}
              isAnimationActive={false}
            >
              {branches.map((branch) => (
                <Cell key={branch.location_code} fillOpacity={faded(branch)} />
              ))}
              {showMargin ? (
                <LabelList
                  dataKey="gross_margin_pct"
                  position="top"
                  formatter={(value) =>
                    value === null || value === undefined ? "" : formatPercentVi(Number(value))
                  }
                  fill="var(--color-on-surface)"
                  fontSize={12}
                  fontWeight={700}
                />
              ) : null}
            </Bar>
          ) : null}
        </BarChart>
      </ChartFrame>
      </div>
    </div>
  );
}
