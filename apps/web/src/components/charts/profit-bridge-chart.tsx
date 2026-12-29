"use client";

import { Bar, BarChart, CartesianGrid, Cell, LabelList, Tooltip, XAxis, YAxis } from "recharts";
import {
  AXIS_TICK,
  BAR_RADIUS,
  ChartFrame,
  ChartTip,
  GRID,
  HOVER_FILL,
} from "@/components/charts/chart-parts";
import { formatCompactVnd, formatCurrencyVnd, formatPercentVi } from "@/lib/formatters/retail";
import type { ProfitFigures } from "@/types/profit";

export interface BridgeStep {
  label: string;
  /** Signed: what this step adds or takes away; for a total, the total itself. */
  amount: number;
  /** Where the visible part of the column starts and ends. */
  range: [number, number];
  color: string;
  sharePct: number | null;
}

/** Sales, minus what came back, minus what the goods cost, down to the gross profit or loss. */
export function buildBridge(totals: ProfitFigures): BridgeStep[] {
  const {
    revenue,
    returned_revenue: returned,
    net_revenue: net,
    cogs,
    gross_profit: profit,
  } = totals;
  const share = (amount: number) => (revenue > 0 ? (amount / revenue) * 100 : null);
  const steps: BridgeStep[] = [
    {
      label: "Doanh thu bán hàng",
      amount: revenue,
      range: [0, revenue],
      color: "var(--chart-previous)",
      sharePct: share(revenue),
    },
  ];
  const givenBack = returned ?? revenue - net;
  steps.push({
    label: "Hàng trả & giảm trừ",
    amount: givenBack === 0 ? 0 : -givenBack,
    range: [net, net + givenBack],
    color: "var(--chart-loss)",
    sharePct: share(givenBack),
  });
  steps.push({
    label: "Doanh thu thuần",
    amount: net,
    range: [0, net],
    color: "var(--chart-revenue)",
    sharePct: share(net),
  });
  if (cogs === null || profit === null) return steps;
  steps.push({
    label: "Giá vốn hàng bán",
    amount: -cogs,
    range: [net - cogs, net],
    color: "var(--chart-cogs)",
    sharePct: share(cogs),
  });
  steps.push({
    label: profit < 0 ? "Lỗ gộp" : "Lãi gộp",
    amount: profit,
    range: profit < 0 ? [profit, 0] : [0, profit],
    color: profit < 0 ? "var(--chart-loss)" : "var(--chart-profit)",
    sharePct: share(profit),
  });
  return steps;
}

function BridgeTip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: readonly { payload?: BridgeStep }[];
}) {
  const step = active ? payload?.[0]?.payload : undefined;
  if (!step) return null;
  return (
    <ChartTip
      title={step.label}
      rows={[
        {
          label: "Số tiền",
          value: formatCurrencyVnd(step.amount),
          color: step.color,
          strong: true,
        },
        { label: "So với doanh thu bán", value: formatPercentVi(step.sharePct) },
      ]}
    />
  );
}

export function ProfitBridgeChart({
  totals,
  height = 300,
}: {
  totals: ProfitFigures;
  height?: number;
}) {
  const steps = buildBridge(totals);
  const maxStepVal = Math.max(1, ...steps.map((s) => Math.abs(s.amount)));
  const ariaSummary = steps.map((step) => `${step.label}: ${formatCurrencyVnd(step.amount)}`).join("; ");
  return (
    <>
      {/* Mobile (<640px) Horizontal Bridge Breakdown — zero X-axis text overlap */}
      <ul aria-label={ariaSummary} className="space-y-2.5 sm:hidden">
        {steps.map((step) => {
          const widthPct = Math.min(
            100,
            Math.max(step.amount === 0 ? 2 : 5, Math.round((Math.abs(step.amount) / maxStepVal) * 100)),
          );
          return (
            <li
              key={step.label}
              className="rounded-xl border border-border bg-surface-subtle/35 px-3 py-2.5 text-xs"
            >
              <div className="flex items-baseline justify-between gap-2">
                <span className="font-semibold text-on-surface">{step.label}</span>
                <span className="shrink-0 font-bold tabular-nums text-on-surface">
                  {formatCurrencyVnd(step.amount)}
                </span>
              </div>
              <div className="mt-1.5 flex items-center gap-2">
                <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-surface-subtle">
                  <div
                    className="h-full rounded-full"
                    style={{ width: `${widthPct}%`, backgroundColor: step.color }}
                  />
                </div>
                {step.sharePct !== null ? (
                  <span className="w-12 shrink-0 text-right text-[11px] text-text-secondary tabular-nums">
                    {formatPercentVi(step.sharePct)}
                  </span>
                ) : null}
              </div>
            </li>
          );
        })}
      </ul>

      <div className="hidden sm:block">
      <ChartFrame
        height={height}
        label={ariaSummary}
      >
      <BarChart
        data={steps}
        margin={{ top: 22, right: 4, left: 0, bottom: 0 }}
        barCategoryGap="22%"
      >
        <CartesianGrid {...GRID} />
        <XAxis
          dataKey="label"
          tick={{ ...AXIS_TICK, width: 76 }}
          interval={0}
          height={52}
          tickLine={false}
          axisLine={{ stroke: "var(--color-border-strong)" }}
        />
        <YAxis
          tick={AXIS_TICK}
          tickLine={false}
          axisLine={false}
          width={62}
          tickFormatter={formatCompactVnd}
          className="max-sm:hidden"
        />
        <Tooltip cursor={HOVER_FILL} content={<BridgeTip />} />
        <Bar
          dataKey="range"
          radius={BAR_RADIUS}
          maxBarSize={64}
          minPointSize={2}
          isAnimationActive={false}
        >
          {steps.map((step) => (
            <Cell key={step.label} fill={step.color} />
          ))}
          <LabelList
            dataKey="amount"
            position="top"
            formatter={(value) => formatCompactVnd(Number(value)).replace(" ", "\u00a0")}
            fill="var(--color-on-surface)"
            fontSize={12}
            fontWeight={700}
          />
        </Bar>
      </BarChart>
    </ChartFrame>
      </div>
    </>
  );
}
