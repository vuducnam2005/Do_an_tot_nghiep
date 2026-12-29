"use client";

import { useId } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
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
} from "@/components/charts/chart-parts";
import {
  buildDays,
  describeDay,
  showFigure,
  showShort,
  type ForecastDay,
} from "@/components/forecasting/forecast-look";
import { formatPercentVi, formatShortDateVi } from "@/lib/formatters/retail";
import type { ForecastTargetMetric, ScopedForecastResponse } from "@/types/forecasting";

const SOLD = "var(--chart-revenue)";
const AHEAD = "var(--chart-forecast)";

function DayTip({
  active,
  payload,
  metric,
  cutoff,
}: {
  active?: boolean;
  payload?: readonly { payload?: ForecastDay }[];
  metric: ForecastTargetMetric;
  cutoff: string | null;
}) {
  const day = active ? payload?.[0]?.payload : undefined;
  if (!day) return null;
  const ahead = cutoff === null || day.date > cutoff;
  return (
    <ChartTip
      title={describeDay(day.date)}
      rows={[
        ...(day.actual === null
          ? []
          : [
              { label: "Đã bán", value: showFigure(day.actual, metric), color: SOLD, strong: true },
            ]),
        ...(ahead && day.predicted !== null
          ? [
              {
                label: "Dự báo",
                value: showFigure(day.predicted, metric),
                color: AHEAD,
                strong: true,
              },
            ]
          : []),
        ...(ahead && day.band
          ? [
              {
                label: "Có thể từ",
                value: `${showShort(day.band[0], metric)} đến ${showShort(day.band[1], metric)}`,
              },
            ]
          : []),
        ...(day.actual === null && day.predicted === null
          ? [{ label: "Chưa ghi nhận đơn", value: "" }]
          : []),
      ]}
    />
  );
}

/** What was sold, where the records end, and what the coming days are expected to bring. */
export function ForecastHeroChart({ forecast }: { forecast: ScopedForecastResponse }) {
  const fill = useId();
  const days = buildDays(forecast);
  const metric = forecast.target_metric;
  const cutoff = forecast.cutoff_date ?? forecast.historical_context.at(-1)?.date ?? null;
  const last = days.at(-1)?.date;
  const ahead = forecast.predictions.length > 0;
  const hasBand = days.some((day) => day.band && day.band[0] !== day.band[1]);
  return (
    <div className="space-y-2">
      <ChartLegend
        entries={[
          { label: "Đã bán", color: SOLD, mark: "line" },
          ...(ahead ? [{ label: "Dự báo", color: AHEAD, mark: "line" as const }] : []),
          ...(hasBand
            ? [
                {
                  label: `Khoảng tin cậy ${formatPercentVi((forecast.nominal_coverage ?? 0.8) * 100).replace(",0%", "%")}`,
                  color: AHEAD,
                  mark: "band" as const,
                },
              ]
            : []),
        ]}
      />
      <ChartFrame height={320} label="Số đã bán và dự báo theo từng ngày">
        <ComposedChart data={days} margin={{ top: 22, right: 12, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id={fill} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={SOLD} stopOpacity={0.28} />
              <stop offset="100%" stopColor={SOLD} stopOpacity={0.02} />
            </linearGradient>
          </defs>
          {ahead && cutoff && last ? (
            <ReferenceArea
              x1={cutoff}
              x2={last}
              fill={AHEAD}
              fillOpacity={0.05}
              strokeOpacity={0}
              ifOverflow="visible"
            />
          ) : null}
          <CartesianGrid {...GRID} />
          <XAxis
            dataKey="date"
            tickFormatter={formatShortDateVi}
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
            tickFormatter={(value: number) => showShort(value, metric)}
          />
          <Tooltip
            cursor={{ stroke: "var(--color-border-strong)" }}
            content={<DayTip metric={metric} cutoff={cutoff} />}
          />
          <Area
            dataKey="band"
            type="monotone"
            stroke="none"
            fill={AHEAD}
            fillOpacity={0.18}
            activeDot={false}
            isAnimationActive={false}
          />
          <Area
            dataKey="actual"
            type="monotone"
            stroke={SOLD}
            strokeWidth={2.5}
            fill={`url(#${fill})`}
            dot={false}
            activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--color-surface)" }}
            isAnimationActive={false}
          />
          <Line
            dataKey="predicted"
            type="monotone"
            stroke={AHEAD}
            strokeWidth={2.5}
            dot={(dot: { cx?: number; cy?: number; payload?: ForecastDay }) =>
              dot.payload && dot.payload.predicted !== null && dot.payload.date !== cutoff ? (
                <circle
                  key={dot.payload.date}
                  cx={dot.cx}
                  cy={dot.cy}
                  r={4}
                  fill={AHEAD}
                  stroke="var(--color-surface)"
                  strokeWidth={2}
                />
              ) : (
                <g key={dot.payload?.date} />
              )
            }
            activeDot={{ r: 5, strokeWidth: 2, stroke: "var(--color-surface)" }}
            isAnimationActive={false}
          />
          {ahead && cutoff ? (
            <ReferenceLine
              x={cutoff}
              stroke="var(--color-text-secondary)"
              strokeDasharray="4 4"
              label={{
                value: "Mốc chốt dữ liệu",
                position: "top",
                fontSize: 12,
                fontWeight: 600,
                fill: "var(--color-text-secondary)",
              }}
            />
          ) : null}
        </ComposedChart>
      </ChartFrame>
    </div>
  );
}
