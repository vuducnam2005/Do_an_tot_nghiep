"use client";

import { useId } from "react";
import {
  Area,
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
  ChartFrame,
  ChartLegend,
  ChartTip,
  GRID,
  type LegendEntry,
} from "@/components/charts/chart-parts";
import {
  formatCompactVnd,
  formatCurrencyVnd,
  formatDateVi,
  formatForecastDateRangeVi,
  formatPercentVi,
  formatShortDateVi,
} from "@/lib/formatters/retail";
import type { ScopedForecastPoint } from "@/types/forecasting";
import type { ProfitPoint } from "@/types/profit";

const REVENUE = "var(--chart-revenue)";
const PROFIT = "var(--chart-profit)";
const FORECAST = "var(--chart-forecast)";

interface TrendRow {
  date: string;
  endDate: string;
  revenue: number | null;
  profit: number | null;
  margin: number | null;
  forecast: number | null;
  low: number | null;
  high: number | null;
}

/** Past days first; the forecast starts from the last real figure so the line does not break. */
export function buildTrendRows(
  points: readonly ProfitPoint[],
  forecast: readonly ScopedForecastPoint[],
): TrendRow[] {
  const past: TrendRow[] = points.map((point) => ({
    date: point.start_date,
    endDate: point.end_date,
    revenue: point.net_revenue,
    profit: point.gross_profit,
    margin: point.gross_margin_pct,
    forecast: null,
    low: null,
    high: null,
  }));
  const last = past.at(-1);
  if (!last || last.date !== last.endDate) return past;
  const next = forecast.filter((point) => point.date > last.date);
  if (next.length === 0) return past;
  last.forecast = last.revenue;
  return [
    ...past,
    ...next.map((point) => ({
      date: point.date,
      endDate: point.date,
      revenue: null,
      profit: null,
      margin: null,
      forecast: point.predicted_value,
      low: point.lower_bound,
      high: point.upper_bound,
    })),
  ];
}

function TrendTip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: readonly { payload?: TrendRow }[];
}) {
  const row = active ? payload?.[0]?.payload : undefined;
  if (!row) return null;
  if (row.revenue === null) {
    return (
      <ChartTip
        title={`Dự báo ${formatDateVi(row.date)}`}
        rows={[
          {
            label: "Doanh thu dự báo",
            value: formatCurrencyVnd(row.forecast ?? 0),
            color: FORECAST,
            strong: true,
          },
          ...(row.low !== null && row.high !== null
            ? [
                {
                  label: "Khoảng có thể",
                  value: `${formatCompactVnd(row.low)} – ${formatCompactVnd(row.high)}`,
                },
              ]
            : []),
        ]}
      />
    );
  }
  return (
    <ChartTip
      title={
        row.date === row.endDate
          ? formatDateVi(row.date)
          : formatForecastDateRangeVi(row.date, row.endDate)
      }
      rows={[
        {
          label: "Doanh thu thuần",
          value: formatCurrencyVnd(row.revenue),
          color: REVENUE,
          strong: true,
        },
        ...(row.profit === null
          ? []
          : [
              {
                label: row.profit < 0 ? "Lỗ gộp" : "Lãi gộp",
                value: formatCurrencyVnd(row.profit),
                color: PROFIT,
                strong: true,
              },
              { label: "Biên lãi", value: formatPercentVi(row.margin) },
            ]),
      ]}
    />
  );
}

/** Revenue and gross profit over time, continued by the forecast of the coming days. */
export function RevenueProfitTrend({
  points,
  forecast = [],
  showProfit,
  height = 300,
}: {
  points: readonly ProfitPoint[];
  forecast?: readonly ScopedForecastPoint[];
  showProfit: boolean;
  height?: number;
}) {
  const id = useId().replace(/:/g, "");
  const rows = buildTrendRows(points, forecast);
  const hasForecast = rows.length > points.length;
  const legend: LegendEntry[] = [
    { label: "Doanh thu thuần", color: REVENUE, mark: "line" },
    ...(showProfit ? [{ label: "Lãi gộp", color: PROFIT, mark: "line" as const }] : []),
    ...(hasForecast
      ? [
          {
            label: `Dự báo ${rows.length - points.length} ngày tới`,
            color: FORECAST,
            mark: "dashed" as const,
          },
        ]
      : []),
  ];
  const lonely = points.length === 1;
  return (
    <div className="space-y-2">
      <ChartLegend entries={legend} />
      <ChartFrame height={height} label="Doanh thu và lãi gộp theo thời gian">
        <ComposedChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id={`${id}-revenue`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={REVENUE} stopOpacity={0.28} />
              <stop offset="100%" stopColor={REVENUE} stopOpacity={0.02} />
            </linearGradient>
            <linearGradient id={`${id}-profit`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={PROFIT} stopOpacity={0.3} />
              <stop offset="100%" stopColor={PROFIT} stopOpacity={0.02} />
            </linearGradient>
          </defs>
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
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={false}
            width={62}
            tickFormatter={formatCompactVnd}
          />
          <Tooltip cursor={{ stroke: "var(--color-border-strong)" }} content={<TrendTip />} />
          {hasForecast ? (
            <ReferenceLine
              x={points.at(-1)?.start_date}
              stroke="var(--color-border-strong)"
              strokeDasharray="3 3"
            />
          ) : null}
          <Area
            dataKey="revenue"
            type="monotone"
            stroke={REVENUE}
            strokeWidth={2}
            fill={`url(#${id}-revenue)`}
            dot={lonely}
            activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--color-surface)" }}
            isAnimationActive={false}
          />
          {showProfit ? (
            <Area
              dataKey="profit"
              type="monotone"
              stroke={PROFIT}
              strokeWidth={2}
              fill={`url(#${id}-profit)`}
              dot={lonely}
              activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--color-surface)" }}
              isAnimationActive={false}
            />
          ) : null}
          {hasForecast ? (
            <Line
              dataKey="forecast"
              type="monotone"
              stroke={FORECAST}
              strokeWidth={2}
              strokeDasharray="6 4"
              dot={false}
              activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--color-surface)" }}
              isAnimationActive={false}
            />
          ) : null}
        </ComposedChart>
      </ChartFrame>
    </div>
  );
}
