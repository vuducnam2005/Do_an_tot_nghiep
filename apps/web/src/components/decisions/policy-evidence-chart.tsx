"use client";

import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatDateVi, formatShortDateVi } from "@/lib/formatters/retail";
import { formatQuantity } from "@/components/decisions/policy-helpers";
import type { PolicyEvidenceDay } from "@/types/policy-board";

const AXIS_TICK = { fontSize: 11, fill: "var(--color-text-muted)" };

function DayTooltip({
  active,
  payload,
  unit,
}: {
  active?: boolean;
  payload?: readonly { payload?: PolicyEvidenceDay }[];
  unit: string;
}) {
  const day = active ? payload?.[0]?.payload : undefined;
  if (!day) return null;
  const rows: [string, number | null][] = [
    ["Đã bán", day.sold_units],
    ["Dự báo bán", day.forecast_units],
    ["Tồn dự kiến", day.projected_stock_units],
  ];
  return (
    <div className="rounded-lg border border-border bg-surface px-3 py-2 text-xs shadow-md">
      <p className="font-semibold text-on-surface">{formatDateVi(day.date)}</p>
      {rows.map(([label, value]) =>
        value === null ? null : (
          <p key={label} className="mt-0.5 text-text-secondary tabular-nums">
            {label}: <strong className="text-on-surface">{formatQuantity(value, unit)}</strong>
          </p>
        ),
      )}
    </div>
  );
}

function LegendItem({ mark, label }: { mark: string; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span aria-hidden="true" className={mark} />
      {label}
    </span>
  );
}

/** Sales and stock have different scales, so they get two aligned charts instead of two axes on one. */
export function PolicyEvidenceChart({
  days,
  unit,
  minimumStock,
}: {
  days: PolicyEvidenceDay[];
  unit: string;
  minimumStock: number | null;
}) {
  const hasStock = days.some((day) => day.projected_stock_units !== null);
  const future = days.filter((day) => day.projected_stock_units !== null);
  const firstForecast = days.find((day) => day.forecast_units !== null)?.date;

  return (
    <div className="space-y-4">
      <figure>
        <figcaption className="flex flex-wrap items-center justify-between gap-2 text-xs text-text-secondary">
          <span className="font-semibold text-on-surface">Bán mỗi ngày ({unit})</span>
          <span className="flex gap-3">
            <LegendItem mark="h-2.5 w-2.5 rounded-sm bg-chart-primary" label="Đã bán" />
            <LegendItem
              mark="w-4 border-t-2 border-dashed border-chart-secondary"
              label="Dự báo"
            />
          </span>
        </figcaption>
        <div className="mt-2 h-44 w-full">
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <ComposedChart data={days} margin={{ top: 6, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid stroke="var(--color-border)" vertical={false} />
              <XAxis
                dataKey="date"
                tickFormatter={formatShortDateVi}
                tick={AXIS_TICK}
                axisLine={{ stroke: "var(--color-border)" }}
                tickLine={false}
                minTickGap={28}
              />
              <YAxis tick={AXIS_TICK} axisLine={false} tickLine={false} width={34} allowDecimals={false} />
              <Tooltip
                cursor={{ fill: "var(--color-surface-subtle)" }}
                content={<DayTooltip unit={unit} />}
              />
              {firstForecast ? (
                <ReferenceLine x={firstForecast} stroke="var(--color-border-strong)" strokeDasharray="3 3" />
              ) : null}
              <Bar
                dataKey="sold_units"
                fill="var(--color-chart-primary)"
                radius={[4, 4, 0, 0]}
                maxBarSize={14}
                isAnimationActive={false}
              />
              <Line
                dataKey="forecast_units"
                stroke="var(--color-chart-secondary)"
                strokeWidth={2}
                strokeDasharray="5 4"
                dot={false}
                isAnimationActive={false}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </figure>

      {hasStock ? (
        <figure>
          <figcaption className="flex flex-wrap items-center justify-between gap-2 text-xs text-text-secondary">
            <span className="font-semibold text-on-surface">
              Tồn dự kiến nếu không bổ sung ({unit})
            </span>
            {minimumStock !== null ? (
              <LegendItem
                mark="w-4 border-t-2 border-dashed border-danger-text"
                label={`Mức tối thiểu ${formatQuantity(minimumStock)}`}
              />
            ) : null}
          </figcaption>
          <div className="mt-2 h-32 w-full">
            <ResponsiveContainer width="100%" height="100%" minWidth={0}>
              <ComposedChart data={future} margin={{ top: 6, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="var(--color-border)" vertical={false} />
                <XAxis
                  dataKey="date"
                  tickFormatter={formatShortDateVi}
                  tick={AXIS_TICK}
                  axisLine={{ stroke: "var(--color-border)" }}
                  tickLine={false}
                  minTickGap={20}
                />
                <YAxis
                  tick={AXIS_TICK}
                  axisLine={false}
                  tickLine={false}
                  width={34}
                  allowDecimals={false}
                  tickCount={3}
                  domain={[0, (max: number) => Math.ceil(Math.max(max, minimumStock ?? 0, 1))]}
                />
                <Tooltip
                  cursor={{ stroke: "var(--color-border-strong)" }}
                  content={<DayTooltip unit={unit} />}
                />
                {minimumStock !== null ? (
                  <ReferenceLine
                    y={minimumStock}
                    stroke="var(--color-danger-text)"
                    strokeDasharray="4 4"
                  />
                ) : null}
                <Line
                  dataKey="projected_stock_units"
                  stroke="var(--color-chart-primary)"
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </figure>
      ) : null}
    </div>
  );
}
