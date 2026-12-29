"use client";

import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AXIS_TICK,
  BAR_RADIUS,
  ChartFrame,
  ChartLegend,
  ChartTip,
  GRID,
  HOVER_FILL,
} from "@/components/charts/chart-parts";
import {
  formatCompactVnd,
  formatCurrencyVnd,
  formatDateVi,
  formatForecastDateRangeVi,
  formatPercentVi,
  formatShortDateVi,
} from "@/lib/formatters/retail";
import type { ProfitPoint } from "@/types/profit";

const REVENUE = "var(--chart-revenue)";
const COGS = "var(--chart-cogs)";
const PROFIT = "var(--chart-profit)";
const LOSS = "var(--chart-loss)";
const MARGIN = "var(--chart-margin)";

interface BreakdownRow {
  point: ProfitPoint;
  date: string;
  /** The part of revenue that pays for the goods; never taller than revenue itself. */
  paidCost: number | null;
  profit: number | null;
  loss: number | null;
  revenue: number;
  margin: number | null;
}

/** A column is as tall as net revenue; a loss hangs below the zero line instead of hiding inside it. */
export function buildBreakdownRows(points: readonly ProfitPoint[]): BreakdownRow[] {
  return points.map((point) => {
    const profit = point.gross_profit;
    return {
      point,
      date: point.start_date,
      paidCost: point.cogs === null ? null : Math.min(point.cogs, Math.max(point.net_revenue, 0)),
      profit: profit !== null && profit > 0 ? profit : null,
      loss: profit !== null && profit < 0 ? profit : null,
      revenue: point.net_revenue,
      margin: point.gross_margin_pct,
    };
  });
}

function BreakdownTip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: readonly { payload?: BreakdownRow }[];
}) {
  const point = active ? payload?.[0]?.payload?.point : undefined;
  if (!point) return null;
  const loss = point.gross_profit !== null && point.gross_profit < 0;
  return (
    <ChartTip
      title={
        point.start_date === point.end_date
          ? formatDateVi(point.start_date)
          : formatForecastDateRangeVi(point.start_date, point.end_date)
      }
      rows={[
        {
          label: "Doanh thu thuần",
          value: formatCurrencyVnd(point.net_revenue),
          color: REVENUE,
          strong: true,
        },
        {
          label: "Giá vốn",
          value: point.cogs === null ? "Chưa rõ" : formatCurrencyVnd(point.cogs),
          color: COGS,
        },
        ...(point.gross_profit === null
          ? []
          : [
              {
                label: loss ? "Lỗ gộp" : "Lãi gộp",
                value: formatCurrencyVnd(Math.abs(point.gross_profit)),
                color: loss ? LOSS : PROFIT,
                strong: true,
              },
              {
                label: "Biên lãi",
                value: formatPercentVi(point.gross_margin_pct),
                color: MARGIN,
              },
            ]),
        { label: "Đơn hàng", value: String(point.orders_count) },
      ]}
    />
  );
}

/** Where each day's revenue goes: the cost of the goods, then what is left as gross profit. */
export function ProfitBreakdownChart({
  points,
  height = 320,
}: {
  points: readonly ProfitPoint[];
  height?: number;
}) {
  const rows = buildBreakdownRows(points);
  const margins = rows.flatMap((row) => (row.margin === null ? [] : [row.margin]));
  const hasLoss = rows.some((row) => row.loss !== null);
  return (
    <div className="space-y-2">
      <ChartLegend
        entries={[
          { label: "Doanh thu thuần", color: REVENUE, mark: "line" },
          { label: "Giá vốn", color: COGS },
          { label: "Lãi gộp", color: PROFIT },
          ...(hasLoss ? [{ label: "Lỗ gộp", color: LOSS }] : []),
          { label: "Biên lãi % (trục phải)", color: MARGIN, mark: "dashed" },
        ]}
      />
      <ChartFrame
        height={height}
        label="Doanh thu thuần, giá vốn, lãi gộp và biên lãi theo thời gian"
      >
        <ComposedChart
          data={rows}
          stackOffset="sign"
          margin={{ top: 8, right: 0, left: 0, bottom: 0 }}
          barCategoryGap="24%"
        >
          <CartesianGrid {...GRID} />
          <XAxis
            dataKey="date"
            tickFormatter={formatShortDateVi}
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={{ stroke: "var(--color-border-strong)" }}
            minTickGap={28}
          />
          <YAxis
            yAxisId="money"
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={false}
            width={62}
            tickFormatter={formatCompactVnd}
          />
          <YAxis
            yAxisId="margin"
            orientation="right"
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={false}
            width={44}
            domain={[Math.min(0, ...margins), Math.max(40, ...margins)]}
            tickFormatter={(value: number) => `${Math.round(value)}%`}
          />
          <Tooltip cursor={HOVER_FILL} content={<BreakdownTip />} />
          {hasLoss ? (
            <ReferenceLine yAxisId="money" y={0} stroke="var(--color-border-strong)" />
          ) : null}
          <Bar
            yAxisId="money"
            dataKey="paidCost"
            stackId="revenue"
            fill={COGS}
            fillOpacity={0.85}
            maxBarSize={24}
            isAnimationActive={false}
          />
          <Bar
            yAxisId="money"
            dataKey="profit"
            stackId="revenue"
            fill={PROFIT}
            radius={BAR_RADIUS}
            maxBarSize={24}
            stroke="var(--color-surface)"
            strokeWidth={1}
            isAnimationActive={false}
          />
          <Bar
            yAxisId="money"
            dataKey="loss"
            stackId="revenue"
            fill={LOSS}
            maxBarSize={24}
            isAnimationActive={false}
          />
          <Line
            yAxisId="money"
            dataKey="revenue"
            type="monotone"
            stroke={REVENUE}
            strokeWidth={2}
            dot={points.length === 1}
            activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--color-surface)" }}
            isAnimationActive={false}
          />
          <Line
            yAxisId="margin"
            dataKey="margin"
            type="monotone"
            stroke={MARGIN}
            strokeWidth={2}
            strokeDasharray="5 4"
            dot={points.length === 1}
            activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--color-surface)" }}
            connectNulls
            isAnimationActive={false}
          />
        </ComposedChart>
      </ChartFrame>
    </div>
  );
}
