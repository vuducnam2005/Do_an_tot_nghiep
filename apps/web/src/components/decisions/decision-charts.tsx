"use client";

import { useMemo, useState, useSyncExternalStore } from "react";
import { BarChart3 } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  formatCompactVnd,
  formatCurrency,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { DecisionOutcomeEvaluationItem } from "@/types/decisions-governance";

function emptySubscribe(): () => void {
  return () => {};
}

function useIsMounted(): boolean {
  return useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );
}

// =============================================================================
// Chart A: Tồn kho và mức cần bổ sung (Horizontal Bar Chart — tách theo đơn vị)
// =============================================================================

// =============================================================================
// Chart B: Diễn biến bán hàng (So sánh 2 kỳ tương đương, giữ nguyên ngày thiếu)
// =============================================================================

// =============================================================================
// Chart C: Kết quả sau xử lý (So sánh trước – sau cho quyết định đã duyệt)
// =============================================================================

export function OutcomeBeforeAfterChartCard({
  outcome,
  approvedAt,
}: {
  outcome: DecisionOutcomeEvaluationItem;
  approvedAt: string | null;
}) {
  const isMounted = useIsMounted();
  const [metric, setMetric] = useState<"revenue" | "orders" | "units">("revenue");

  const chartData = useMemo(() => {
    if (metric === "revenue") {
      return [
        {
          period: "Kỳ trước",
          value: outcome.metrics_before.revenue_vnd,
          range: `${formatDateVi(outcome.metrics_before.start_date)} – ${formatDateVi(outcome.metrics_before.end_date)}`,
        },
        {
          period: "Kỳ sau",
          value: outcome.metrics_after.revenue_vnd,
          range: `${formatDateVi(outcome.metrics_after.start_date)} – ${formatDateVi(outcome.metrics_after.end_date)}`,
        },
      ];
    }
    if (metric === "orders") {
      return [
        {
          period: "Kỳ trước",
          value: outcome.metrics_before.orders_count,
          range: `${formatDateVi(outcome.metrics_before.start_date)} – ${formatDateVi(outcome.metrics_before.end_date)}`,
        },
        {
          period: "Kỳ sau",
          value: outcome.metrics_after.orders_count,
          range: `${formatDateVi(outcome.metrics_after.start_date)} – ${formatDateVi(outcome.metrics_after.end_date)}`,
        },
      ];
    }
    return [
      {
        period: "Kỳ trước",
        value: outcome.metrics_before.units_sold,
        range: `${formatDateVi(outcome.metrics_before.start_date)} – ${formatDateVi(outcome.metrics_before.end_date)}`,
      },
      {
        period: "Kỳ sau",
        value: outcome.metrics_after.units_sold,
        range: `${formatDateVi(outcome.metrics_after.start_date)} – ${formatDateVi(outcome.metrics_after.end_date)}`,
      },
    ];
  }, [metric, outcome]);

  const formatMetricVal = (val: number) => {
    if (metric === "revenue") return formatCurrency(val, "VND");
    if (metric === "orders") return `${formatNumberVi(val)} đơn`;
    return `${formatNumberVi(val)} sản phẩm`;
  };

  return (
    <div
      data-testid="chart-outcome-before-after"
      className="space-y-3 rounded-xl border border-border bg-surface p-3.5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="flex items-center gap-1.5 text-sm font-semibold text-on-surface">
            <BarChart3 className="h-4 w-4 text-secondary" aria-hidden="true" />
            <span>Biểu đồ so sánh trước và sau áp dụng</span>
          </p>
          <p className="text-xs text-text-muted">
            {approvedAt
              ? `Ngày duyệt: ${formatDateVi(approvedAt.slice(0, 10))} · `
              : ""}
            Thời gian đánh giá: {outcome.window_days} ngày mỗi kỳ · Tuân thủ{" "}
            {outcome.adherence_pct}%
          </p>
        </div>

        <div
          className="inline-flex rounded-lg border border-border bg-neutral p-0.5 text-xs"
          role="group"
          aria-label="Chọn chỉ số so sánh trước và sau"
        >
          {(
            [
              { id: "revenue", label: "Doanh thu (₫)" },
              { id: "orders", label: "Số đơn" },
              { id: "units", label: "Số lượng" },
            ] as const
          ).map((opt) => (
            <button
              key={opt.id}
              type="button"
              aria-pressed={metric === opt.id}
              onClick={() => setMetric(opt.id)}
              className={cn(
                "cursor-pointer rounded-md px-2.5 py-1 font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                metric === opt.id
                  ? "bg-surface text-primary shadow-xs"
                  : "text-text-secondary hover:text-on-surface",
              )}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      <div className="h-44 w-full">
        {isMounted ? (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={chartData}
              margin={{ top: 8, right: 20, left: 8, bottom: 4 }}
              barSize={48}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#DCE5EF" vertical={false} />
              <XAxis
                dataKey="period"
                tick={{ fontSize: 12, fill: "#132238", fontWeight: 500 }}
                axisLine={{ stroke: "#DCE5EF" }}
                tickLine={false}
              />
              <YAxis
                tick={{ fontSize: 11, fill: "#526177" }}
                axisLine={false}
                tickLine={false}
                width={62}
                tickFormatter={(v: number) =>
                  metric === "revenue" ? formatCompactVnd(v) : formatNumberVi(v)
                }
              />
              <Tooltip
                cursor={{ fill: "#F4F7FB" }}
                content={({ active, payload }) => {
                  if (!active || !payload?.length) return null;
                  const row = payload[0]?.payload as (typeof chartData)[number] | undefined;
                  if (!row) return null;
                  return (
                    <div className="rounded-lg border border-border bg-surface p-2.5 text-xs shadow-md tabular-nums">
                      <p className="font-semibold text-on-surface">{row.period}</p>
                      <p className="text-text-muted">{row.range}</p>
                      <p className="mt-1 font-semibold text-primary">
                        {formatMetricVal(row.value)}
                      </p>
                    </div>
                  );
                }}
              />
              <Bar dataKey="value" radius={[6, 6, 0, 0]} isAnimationActive={false}>
                <Cell fill="#94A3B8" />
                <Cell fill="#0F766E" />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <div className="h-full w-full rounded-lg bg-neutral" />
        )}
      </div>

      <p className="text-xs text-text-muted">
        Lưu ý: Biểu đồ chỉ phản ánh biến động thực tế quan sát được trước và sau khi triển khai, chưa đủ căn cứ khẳng định hành động là nguyên nhân trực tiếp gây ra thay đổi.
      </p>
    </div>
  );
}
