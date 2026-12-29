"use client";

import { useId } from "react";
import { Area, CartesianGrid, ComposedChart, Line, Tooltip, XAxis, YAxis } from "recharts";
import {
  AXIS_TICK,
  ChartFrame,
  ChartLegend,
  ChartTip,
  GRID,
  type LegendEntry,
} from "@/components/charts/chart-parts";
import {
  formatCompactVnd,
  formatCurrencyVnd,
  formatNumberVi,
  formatPercentVi,
} from "@/lib/formatters/retail";
import type { IntradayHourPoint } from "@/types/profit";

const REVENUE = "var(--chart-revenue)";
const PROFIT = "var(--chart-profit)";
const PREVIOUS = "var(--chart-previous)";

interface HourlyRow {
  hour: number;
  label: string;
  revenue: number;
  profit: number | null;
  margin: number | null;
  orders: number;
  previousRevenue: number | null;
}

function selectDisplayWindow(points: readonly IntradayHourPoint[]): HourlyRow[] {
  if (points.length === 0) return [];
  const firstActiveIdx = points.findIndex(
    (p) => p.net_revenue !== 0 || p.orders_count > 0 || (p.returned_revenue ?? 0) > 0,
  );
  // Start from 06:00 when daytime is reached and no midnight transactions occurred, keeping early hours if active
  const sixIdx = points.findIndex((p) => p.hour >= 6);
  let startIdx = 0;
  if (sixIdx > 0 && points.length > sixIdx + 1) {
    startIdx = firstActiveIdx >= 0 && firstActiveIdx < sixIdx ? firstActiveIdx : sixIdx;
  }
  return points.slice(startIdx).map((point) => ({
    hour: point.hour,
    label: point.label,
    revenue: point.net_revenue,
    profit: point.gross_profit,
    margin: point.gross_margin_pct,
    orders: point.orders_count,
    previousRevenue: point.previous_net_revenue,
  }));
}

function IntradayTip({
  active,
  payload,
  showProfit,
}: {
  active?: boolean;
  payload?: readonly { payload?: HourlyRow }[];
  showProfit: boolean;
}) {
  const row = active ? payload?.[0]?.payload : undefined;
  if (!row) return null;
  const hourStr = String(row.hour).padStart(2, "0");
  return (
    <ChartTip
      title={`Khung giờ ${hourStr}:00 – ${hourStr}:59`}
      rows={[
        {
          label: "Doanh thu thuần",
          value: formatCurrencyVnd(row.revenue),
          color: REVENUE,
          strong: true,
        },
        ...(showProfit && row.profit !== null
          ? [
              {
                label: row.profit < 0 ? "Lỗ gộp" : "Lãi gộp",
                value: formatCurrencyVnd(row.profit),
                color: PROFIT,
                strong: true,
              },
              ...(row.margin !== null
                ? [{ label: "Biên lãi", value: formatPercentVi(row.margin) }]
                : []),
            ]
          : []),
        { label: "Đơn hoàn tất", value: `${formatNumberVi(row.orders)} đơn` },
        ...(row.previousRevenue !== null
          ? [
              {
                label: "Cùng giờ hôm qua",
                value: formatCurrencyVnd(row.previousRevenue),
                color: PREVIOUS,
              },
            ]
          : []),
      ]}
    />
  );
}

/** Intraday hourly revenue & gross profit chart for Today ("Hôm nay") live monitoring. */
export function IntradayHourlyChart({
  points,
  showProfit,
  height = 280,
}: {
  points: readonly IntradayHourPoint[];
  showProfit: boolean;
  height?: number;
}) {
  const id = useId().replace(/:/g, "");
  const rows = selectDisplayWindow(points);
  const hasPrevious = rows.some((r) => (r.previousRevenue ?? 0) > 0);
  const legend: LegendEntry[] = [
    { label: "Doanh thu thuần", color: REVENUE, mark: "line" },
    ...(showProfit ? [{ label: "Lãi gộp", color: PROFIT, mark: "line" as const }] : []),
    ...(hasPrevious
      ? [{ label: "Cùng giờ hôm qua", color: PREVIOUS, mark: "dashed" as const }]
      : []),
  ];
  const lonely = rows.length <= 2;

  return (
    <div className="space-y-2" data-testid="intraday-hourly-chart">
      <ChartLegend entries={legend} />
      <ChartFrame height={height} label="Diễn biến doanh thu và lãi gộp hôm nay theo khung giờ">
        <ComposedChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id={`${id}-rev`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={REVENUE} stopOpacity={0.3} />
              <stop offset="100%" stopColor={REVENUE} stopOpacity={0.02} />
            </linearGradient>
            <linearGradient id={`${id}-prof`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={PROFIT} stopOpacity={0.28} />
              <stop offset="100%" stopColor={PROFIT} stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <CartesianGrid {...GRID} />
          <XAxis
            dataKey="label"
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={{ stroke: "var(--color-border-strong)" }}
            minTickGap={24}
          />
          <YAxis
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={false}
            width={62}
            tickFormatter={formatCompactVnd}
          />
          <Tooltip
            cursor={{ stroke: "var(--color-border-strong)" }}
            content={<IntradayTip showProfit={showProfit} />}
          />
          {hasPrevious ? (
            <Line
              dataKey="previousRevenue"
              type="monotone"
              stroke={PREVIOUS}
              strokeWidth={1.5}
              strokeDasharray="4 4"
              dot={false}
              activeDot={{ r: 3, strokeWidth: 1.5, stroke: "var(--color-surface)" }}
              isAnimationActive={false}
            />
          ) : null}
          <Area
            dataKey="revenue"
            type="monotone"
            stroke={REVENUE}
            strokeWidth={2.25}
            fill={`url(#${id}-rev)`}
            dot={lonely ? { r: 3.5, fill: REVENUE } : false}
            activeDot={{ r: 4.5, strokeWidth: 2, stroke: "var(--color-surface)" }}
            isAnimationActive={false}
          />
          {showProfit ? (
            <Area
              dataKey="profit"
              type="monotone"
              stroke={PROFIT}
              strokeWidth={2}
              fill={`url(#${id}-prof)`}
              dot={lonely ? { r: 3, fill: PROFIT } : false}
              activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--color-surface)" }}
              isAnimationActive={false}
            />
          ) : null}
        </ComposedChart>
      </ChartFrame>
    </div>
  );
}
