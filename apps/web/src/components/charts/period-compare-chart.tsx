"use client";

import { useId } from "react";
import { Area, CartesianGrid, ComposedChart, Line, Tooltip, XAxis, YAxis } from "recharts";
import {
  AXIS_TICK,
  ChartFrame,
  ChartLegend,
  ChartTip,
  GRID,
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

const NOW = "var(--chart-revenue)";
const BEFORE = "var(--chart-previous)";

function CompareTip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: readonly { payload?: ProfitPoint }[];
}) {
  const point = active ? payload?.[0]?.payload : undefined;
  if (!point) return null;
  const before = point.previous_net_revenue;
  const change = before ? ((point.net_revenue - before) / before) * 100 : null;
  return (
    <ChartTip
      title={
        point.start_date === point.end_date
          ? formatDateVi(point.start_date)
          : formatForecastDateRangeVi(point.start_date, point.end_date)
      }
      rows={[
        { label: "Kỳ này", value: formatCurrencyVnd(point.net_revenue), color: NOW, strong: true },
        ...(before === null
          ? []
          : [{ label: "Kỳ trước", value: formatCurrencyVnd(before), color: BEFORE }]),
        ...(change === null
          ? []
          : [{ label: "Chênh lệch", value: `${change > 0 ? "+" : ""}${formatPercentVi(change)}` }]),
      ]}
    />
  );
}

/** Revenue of this period over the same stretch of the period before. */
export function PeriodCompareChart({
  points,
  height = 280,
}: {
  points: readonly ProfitPoint[];
  height?: number;
}) {
  const fill = useId();
  const comparable = points.some((point) => point.previous_net_revenue !== null);
  return (
    <div className="space-y-2">
      <ChartLegend
        entries={[
          { label: "Kỳ này", color: NOW, mark: "line" },
          ...(comparable ? [{ label: "Kỳ trước", color: BEFORE, mark: "dashed" as const }] : []),
        ]}
      />
      <ChartFrame height={height} label="Doanh thu kỳ này so với kỳ trước">
        <ComposedChart data={[...points]} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id={fill} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={NOW} stopOpacity={0.24} />
              <stop offset="100%" stopColor={NOW} stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <CartesianGrid {...GRID} />
          <XAxis
            dataKey="start_date"
            tickFormatter={formatShortDateVi}
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={{ stroke: "var(--color-border-strong)" }}
            minTickGap={28}
          />
          <YAxis
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={false}
            width={62}
            tickFormatter={formatCompactVnd}
          />
          <Tooltip cursor={{ stroke: "var(--color-border-strong)" }} content={<CompareTip />} />
          {comparable ? (
            <Line
              dataKey="previous_net_revenue"
              type="monotone"
              stroke={BEFORE}
              strokeWidth={2}
              strokeDasharray="5 4"
              dot={false}
              activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--color-surface)" }}
              connectNulls
              isAnimationActive={false}
            />
          ) : null}
          <Area
            dataKey="net_revenue"
            type="monotone"
            stroke={NOW}
            strokeWidth={2}
            fill={`url(#${fill})`}
            dot={points.length === 1}
            activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--color-surface)" }}
            isAnimationActive={false}
          />
        </ComposedChart>
      </ChartFrame>
    </div>
  );
}
