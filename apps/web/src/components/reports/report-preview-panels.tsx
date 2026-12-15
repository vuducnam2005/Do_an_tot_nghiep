"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  buildFilterSummaryText,
  formatReportSnapshotLabelVi,
  getInventoryStatusBadgeVariant,
  getMarginBandDisplay,
} from "@/components/reports/report-helpers";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import {
  formatCurrency,
  formatDateTimeVi,
  formatDateVi,
  formatForecastDateRangeVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { AiInsightResponse, ReportTrendAiResponse } from "@/types/ai";
import type {
  ReportBranchProfitabilityRow,
  ReportBrandProfilePublic,
  ReportDailyRevenueRow,
  ReportDataQualityRow,
  ReportForecastRow,
  ReportInventoryRow,
  ReportMultiBranchRow,
  ReportPeriodRevenueRow,
  ReportPreviewResponse,
  ReportProductPerformanceRow,
  ReportRowItem,
  ReportStorePerformanceRow,
  ReportVarianceComparisonRow,
} from "@/types/reports";

function formatSignedPctVi(value: number | null): string {
  if (value === null || !Number.isFinite(value)) {
    return "—";
  }
  const abs = Math.abs(value).toLocaleString("vi-VN", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
  if (value > 0) return `+${abs}%`;
  if (value < 0) return `-${abs}%`;
  return "0,0%";
}

function formatPctVi(value: number | null): string {
  if (value === null || !Number.isFinite(value)) {
    return "—";
  }
  return `${value.toLocaleString("vi-VN", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })}%`;
}

function formatSignedCurrencyVi(value: number | null, currency: string): string {
  if (value === null || !Number.isFinite(value)) {
    return "—";
  }
  if (value > 0) return `+${formatCurrency(value, currency)}`;
  if (value < 0) return `-${formatCurrency(Math.abs(value), currency)}`;
  return formatCurrency(0, currency);
}

export function SummaryCard({
  label,
  value,
  hint,
}: {
  label: string;
  value: string;
  hint?: string;
}) {
  return (
    <Card className="border-border bg-surface shadow-xs print:shadow-none">
      <CardContent className="p-4">
        <p className="text-xs font-medium text-text-muted">{label}</p>
        <p className="mt-1.5 text-lg font-bold text-on-surface whitespace-nowrap tabular-nums xl:text-xl">
          {value}
        </p>
        {hint ? <p className="mt-1 text-xs text-text-secondary">{hint}</p> : null}
      </CardContent>
    </Card>
  );
}

export function ReportSummaryStrip({
  report,
}: {
  report: ReportPreviewResponse;
}) {
  const s = report.summary;
  const c = report.currency;

  if (report.report_type === "multi_branch_consolidated") {
    const canShowCost = s.cost_visibility !== "RESTRICTED";
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          label="Tổng doanh thu phạm vi"
          value={formatCurrency(s.total_revenue ?? 0, c)}
          hint={
            s.pct_change !== null
              ? `So kỳ trước: ${formatSignedPctVi(s.pct_change)}`
              : `${formatNumberVi(s.total_distinct_orders ?? 0)} đơn hàng duy nhất`
          }
        />
        {canShowCost ? (
          <SummaryCard
            label="Tổng lợi nhuận gộp"
            value={
              s.total_gross_profit !== null && s.total_gross_profit !== undefined
                ? formatCurrency(s.total_gross_profit, c)
                : "Chưa có dữ liệu"
            }
            hint={
              s.total_cogs !== null && s.total_cogs !== undefined
                ? `Giá vốn: ${formatCurrency(s.total_cogs, c)}`
                : "Chưa có dữ liệu giá vốn"
            }
          />
        ) : (
          <SummaryCard
            label="Tổng sản lượng bán"
            value={formatNumberVi(s.total_units_sold ?? 0)}
            hint={`${formatNumberVi(s.total_distinct_orders ?? 0)} đơn hàng`}
          />
        )}
        {canShowCost ? (
          <SummaryCard
            label="Biên lợi nhuận gộp"
            value={formatPctVi(s.gross_margin_pct ?? null)}
            hint={
              s.cost_coverage_pct !== null && s.cost_coverage_pct !== undefined
                ? `Độ phủ giá vốn: ${formatPctVi(s.cost_coverage_pct)}`
                : undefined
            }
          />
        ) : (
          <SummaryCard
            label="Giá trị đơn trung bình"
            value={formatCurrency(s.average_order_value ?? 0, c)}
            hint="Tính trên tổng doanh thu và số đơn"
          />
        )}
        <SummaryCard
          label="Số chi nhánh đối chiếu"
          value={formatNumberVi(s.total_locations ?? s.total_rows)}
          hint={
            s.reconciliation_delta_vnd === 0
              ? "Khớp tổng toàn chuỗi (chênh lệch 0 ₫)"
              : `Chênh lệch đối soát: ${formatSignedCurrencyVi(s.reconciliation_delta_vnd ?? null, c)}`
          }
        />
      </div>
    );
  }

  if (report.report_type === "branch_profitability") {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          label="Tổng doanh thu"
          value={formatCurrency(s.total_revenue ?? 0, c)}
          hint={`${formatNumberVi(s.total_units_sold ?? 0)} sản phẩm bán ra`}
        />
        <SummaryCard
          label="Tổng giá vốn"
          value={
            s.total_cogs !== null && s.total_cogs !== undefined
              ? formatCurrency(s.total_cogs, c)
              : "Chưa có dữ liệu"
          }
          hint={
            s.cost_coverage_pct !== null && s.cost_coverage_pct !== undefined
              ? `Độ phủ giá gốc: ${formatPctVi(s.cost_coverage_pct)}`
              : undefined
          }
        />
        <SummaryCard
          label="Tổng lợi nhuận gộp"
          value={
            s.total_gross_profit !== null && s.total_gross_profit !== undefined
              ? formatCurrency(s.total_gross_profit, c)
              : "Chưa có dữ liệu"
          }
          hint={`Biên lợi nhuận bình quân: ${formatPctVi(s.gross_margin_pct ?? null)}`}
        />
        <SummaryCard
          label="Số dòng sản phẩm × chi nhánh"
          value={formatNumberVi(s.total_rows)}
          hint={`${formatNumberVi(s.total_products ?? 0)} mặt hàng tại ${formatNumberVi(s.total_locations ?? 0)} chi nhánh`}
        />
      </div>
    );
  }

  if (report.report_type === "executive_overview") {
    const showProfit = report.summary.cost_visibility !== "RESTRICTED";
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          label="Doanh thu thuần"
          value={formatCurrency(s.total_revenue ?? 0, c)}
          hint={
            s.pct_change !== null && s.pct_change !== undefined
              ? `So kỳ đối chiếu: ${formatSignedPctVi(s.pct_change)}`
              : "Khớp theo phạm vi đã lọc"
          }
        />
        <SummaryCard
          label="Số đơn hàng hợp lệ"
          value={formatNumberVi(s.total_distinct_orders ?? 0)}
          hint={
            s.average_order_value !== null && s.average_order_value !== undefined
              ? `Giá trị đơn TB: ${formatCurrency(s.average_order_value, c)}`
              : undefined
          }
        />
        <SummaryCard
          label="Số lượng bán"
          value={formatNumberVi(s.total_units_sold ?? 0)}
          hint="Tổng sản phẩm bán ra trong kỳ"
        />
        {showProfit ? (
          <SummaryCard
            label="Lãi gộp & Biên lãi"
            value={
              s.total_gross_profit !== null && s.total_gross_profit !== undefined
                ? formatCurrency(s.total_gross_profit, c)
                : "Chưa đủ giá vốn"
            }
            hint={
              s.gross_margin_pct !== null && s.gross_margin_pct !== undefined
                ? `Biên lãi gộp: ${formatPctVi(s.gross_margin_pct)}`
                : "Không thay dữ liệu thiếu bằng 0"
            }
          />
        ) : (
          <SummaryCard
            label="Sổ tính quản trị Excel"
            value="Nhiều trang + biểu đồ"
            hint="Tải Excel (.xlsx) để xem đầy đủ các sheet chi tiết"
          />
        )}
      </div>
    );
  }

  if (report.report_type === "daily_revenue") {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          label="Tổng doanh thu"
          value={formatCurrency(s.total_revenue ?? 0, c)}
        />
        <SummaryCard
          label="Tổng đơn hàng"
          value={formatNumberVi(s.total_distinct_orders ?? 0)}
          hint="Tính theo đơn hàng duy nhất"
        />
        <SummaryCard
          label="Tổng số lượng bán"
          value={formatNumberVi(s.total_units_sold ?? 0)}
        />
        <SummaryCard
          label="Số ngày có giao dịch"
          value={formatNumberVi(s.total_rows)}
          hint="Không chèn 0 vào ngày trống"
        />
      </div>
    );
  }

  if (report.report_type === "period_revenue") {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          label="Tổng doanh thu các kỳ"
          value={formatCurrency(s.total_revenue ?? 0, c)}
          hint={
            s.previous_revenue !== null
              ? `Kỳ đối chiếu: ${formatCurrency(s.previous_revenue, c)}`
              : "Chưa bật so sánh kỳ"
          }
        />
        <SummaryCard
          label="Chênh lệch so kỳ"
          value={
            s.delta_revenue_vnd !== null
              ? formatSignedCurrencyVi(s.delta_revenue_vnd, c)
              : "Chưa bật"
          }
          hint={
            s.pct_change !== null
              ? `Tỷ lệ biến động: ${formatSignedPctVi(s.pct_change)}`
              : "Ẩn % khi kỳ chưa trọn lịch"
          }
        />
        <SummaryCard
          label="Tổng đơn hàng duy nhất"
          value={formatNumberVi(s.total_distinct_orders ?? 0)}
          hint={
            s.average_order_value !== null
              ? `Đơn bình quân: ${formatCurrency(s.average_order_value, c)}`
              : undefined
          }
        />
        <SummaryCard
          label="Số kỳ thời gian"
          value={formatNumberVi(s.total_rows)}
          hint={
            report.applied_filters.grain === "week"
              ? "Gộp theo tuần bán lẻ"
              : "Gộp theo tháng lịch"
          }
        />
      </div>
    );
  }

  if (report.report_type === "product_performance") {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          label="Tổng doanh thu"
          value={formatCurrency(s.total_revenue ?? 0, c)}
        />
        <SummaryCard
          label="Số mặt hàng"
          value={formatNumberVi(s.total_products ?? 0)}
          hint="Xuất đủ toàn bộ sau lọc khi tải tệp"
        />
        <SummaryCard
          label="Tổng số lượng bán"
          value={formatNumberVi(s.total_units_sold ?? 0)}
        />
        <SummaryCard
          label="Tổng đơn hàng duy nhất"
          value={formatNumberVi(s.total_distinct_orders ?? 0)}
          hint="Không cộng trùng đơn nhiều mặt hàng"
        />
      </div>
    );
  }

  if (report.report_type === "store_performance") {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          label="Tổng doanh thu phạm vi"
          value={formatCurrency(s.total_revenue ?? 0, c)}
          hint="Đối chiếu 100% giữa gắn chi nhánh và chưa gắn"
        />
        <SummaryCard
          label="Đã gắn chi nhánh"
          value={formatCurrency(s.mapped_revenue_vnd ?? 0, c)}
          hint={`Độ phủ ánh xạ: ${formatPctVi(s.coverage_pct)}`}
        />
        <SummaryCard
          label="Chưa gắn chi nhánh"
          value={formatCurrency(s.unmapped_revenue_vnd ?? 0, c)}
          hint="Giữ riêng phần kênh chưa định danh cửa hàng"
        />
        <SummaryCard
          label="Số dòng chi nhánh & kênh"
          value={formatNumberVi(s.total_rows)}
          hint={`${formatNumberVi(s.total_distinct_orders ?? 0)} đơn duy nhất`}
        />
      </div>
    );
  }

  if (report.report_type === "variance_comparison") {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          label="Doanh thu kỳ hiện tại"
          value={formatCurrency(s.total_revenue ?? 0, c)}
        />
        <SummaryCard
          label="Doanh thu kỳ đối chiếu"
          value={formatCurrency(s.previous_revenue ?? 0, c)}
        />
        <SummaryCard
          label="Chênh lệch ròng"
          value={formatSignedCurrencyVi(s.delta_revenue_vnd, c)}
          hint={
            s.pct_change !== null
              ? `Tỷ lệ: ${formatSignedPctVi(s.pct_change)}`
              : "Cầu nối kế toán thuần túy"
          }
        />
        <SummaryCard
          label="Số hạng mục phân rã"
          value={formatNumberVi(s.total_rows)}
          hint="Không tự suy diễn nhân quả kinh doanh"
        />
      </div>
    );
  }

  if (report.report_type === "data_quality_governance") {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          label="Điểm chất lượng tổng hợp"
          value={formatPctVi(s.quality_overall_score_pct)}
          hint="Tính trên 4 tiêu chí kiểm định"
        />
        <SummaryCard
          label="Tuân thủ hợp đồng dữ liệu"
          value={`${formatNumberVi(s.contracts_compliant_count ?? 0)} / ${formatNumberVi(s.contracts_total_count ?? 0)}`}
          hint="Bảng đạt chuẩn cấu trúc & ngưỡng lỗi"
        />
        <SummaryCard
          label="Trạng thái độ mới"
          value={s.freshness_sla_status ?? "Chưa xác định"}
        />
        <SummaryCard
          label="Số mục kiểm tra"
          value={formatNumberVi(s.total_rows)}
          hint={formatReportSnapshotLabelVi(report.snapshot_label)}
        />
      </div>
    );
  }

  if (report.report_type === "current_inventory") {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          label="Tổng tồn kho hiện tại"
          value={formatNumberVi(s.total_quantity_on_hand ?? 0)}
          hint={formatReportSnapshotLabelVi(report.snapshot_label)}
        />
        <SummaryCard
          label="Số sản phẩm"
          value={formatNumberVi(s.total_products ?? 0)}
          hint={`Trên ${formatNumberVi(s.total_locations ?? 0)} địa điểm`}
        />
        <SummaryCard
          label="Số dòng chi tiết theo kho"
          value={formatNumberVi(s.total_location_rows ?? 0)}
        />
        <SummaryCard
          label="Mục cần chú ý"
          value={`${formatNumberVi(s.out_of_stock_rows ?? 0)} hết / ${formatNumberVi(s.low_stock_rows ?? 0)} sắp hết`}
          hint={
            (s.missing_threshold_rows ?? 0) > 0
              ? `${formatNumberVi(s.missing_threshold_rows ?? 0)} dòng chưa đặt ngưỡng`
              : "Đã khai báo đủ ngưỡng cảnh báo"
          }
        />
      </div>
    );
  }

  const forecastRangeVi = formatForecastDateRangeVi(
    s.forecast_start_date,
    s.forecast_end_date,
  );
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <SummaryCard
        label={
          forecastRangeVi
            ? `Dự báo cho ${forecastRangeVi}`
            : "Tổng doanh thu dự kiến 7 ngày"
        }
        value={formatCurrency(s.total_forecast_revenue ?? 0, c)}
      />
      <SummaryCard
        label="Khoảng thời gian dự báo"
        value={forecastRangeVi || "7 ngày sau mốc chốt"}
      />
      <SummaryCard
        label="Khoảng tham khảo"
        value={
          s.interval_status === "CALIBRATED" && s.confidence_level
            ? `Mức tin cậy ${Math.round(s.confidence_level * 100)}%`
            : "Chưa có khoảng tham khảo"
        }
      />
      <SummaryCard
        label="Phạm vi dự báo"
        value="Toàn hệ thống"
        hint="Không chia theo từng mặt hàng hoặc kho"
      />
    </div>
  );
}

function formatCompactVndAxis(value: number): string {
  const abs = Math.abs(value);
  if (abs >= 1_000_000_000) {
    return `${(value / 1_000_000_000).toFixed(1)} tỷ`;
  }
  if (abs >= 1_000_000) {
    return `${(value / 1_000_000).toFixed(0)} tr`;
  }
  if (abs >= 1_000) {
    return `${(value / 1_000).toFixed(0)} k`;
  }
  return String(value);
}

export function MultiBranchReportChart({
  report,
}: {
  report: ReportPreviewResponse;
}) {
  if (report.report_type !== "multi_branch_consolidated") {
    return null;
  }
  const branchRows = report.rows.filter(
    (r): r is ReportMultiBranchRow => r.row_kind === "multi_branch_consolidated",
  );
  if (branchRows.length === 0) {
    return null;
  }
  const canShowProfit = report.summary.cost_visibility !== "RESTRICTED";
  const chartData = branchRows.map((row) => ({
    name:
      row.location_name.length > 22
        ? `${row.location_name.slice(0, 20)}…`
        : row.location_name,
    fullName: row.location_name,
    revenue: row.revenue,
    grossProfit: canShowProfit ? (row.gross_profit ?? 0) : undefined,
  }));

  return (
    <Card
      data-testid="multi-branch-report-chart"
      className="border-border bg-surface shadow-xs print:hidden"
    >
      <CardContent className="p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="text-sm font-semibold text-on-surface">
              So sánh doanh thu{canShowProfit ? " & lợi nhuận gộp" : ""} theo chi
              nhánh
            </p>
            <p className="text-xs text-text-secondary">
              Trực quan hóa nhanh mức đóng góp doanh thu
              {canShowProfit ? " và biên sinh lời thực tế" : ""} giữa các chi
              nhánh trong kỳ lọc.
            </p>
          </div>
          <span className="text-xs text-text-muted">Đơn vị: VND</span>
        </div>

        <div className="h-[260px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={chartData}
              margin={{ top: 8, right: 16, left: 8, bottom: 8 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
              <XAxis
                dataKey="name"
                tick={{ fontSize: 12, fill: "#475569" }}
                axisLine={{ stroke: "#CBD5E1" }}
                tickLine={false}
              />
              <YAxis
                tickFormatter={formatCompactVndAxis}
                tick={{ fontSize: 11, fill: "#64748B" }}
                axisLine={false}
                tickLine={false}
                width={66}
              />
              <Tooltip
                formatter={(val, name) => [
                  formatCurrency(Number(val ?? 0), report.currency),
                  name === "revenue" ? "Doanh thu" : "Lợi nhuận gộp",
                ]}
                labelFormatter={(_label, payload) => {
                  const first = payload?.[0]?.payload as
                    | { fullName?: string }
                    | undefined;
                  return first?.fullName ?? String(_label ?? "");
                }}
                contentStyle={{
                  borderRadius: "8px",
                  borderColor: "#CBD5E1",
                  fontSize: "12px",
                }}
              />
              <Legend
                formatter={(val) =>
                  val === "revenue" ? "Doanh thu" : "Lợi nhuận gộp"
                }
                wrapperStyle={{ fontSize: "12px" }}
              />
              <Bar
                dataKey="revenue"
                name="revenue"
                fill="#2457D6"
                radius={[4, 4, 0, 0]}
                maxBarSize={44}
              />
              {canShowProfit ? (
                <Bar
                  dataKey="grossProfit"
                  name="grossProfit"
                  fill="#0F766E"
                  radius={[4, 4, 0, 0]}
                  maxBarSize={44}
                />
              ) : null}
            </BarChart>
          </ResponsiveContainer>
        </div>
      </CardContent>
    </Card>
  );
}

export function ReportDataTable({
  report,
  rows,
  isPrintMode = false,
}: {
  report: ReportPreviewResponse;
  rows: readonly ReportRowItem[];
  isPrintMode?: boolean;
}) {
  return (
    <div className={cn("overflow-x-auto", isPrintMode ? "overflow-visible" : "")}>
      <table className="w-full min-w-[680px] border-collapse text-left text-sm">
        <thead>
          <tr className="border-b border-border bg-surface-subtle/70 text-xs font-semibold uppercase tracking-wide text-text-muted print:bg-white print:text-black">
            {report.columns.map((col) => (
              <th
                key={col.key}
                className={cn(
                  "px-3.5 py-2.5 whitespace-nowrap",
                  col.align === "right" && "text-right",
                  col.align === "center" && "text-center",
                )}
              >
                {col.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border/70">
          {rows.map((row, index) => {
            if (row.row_kind === "executive_overview") {
              return (
                <tr
                  key={`${row.section_vi}-${row.metric_label_vi}-${index}`}
                  className="hover:bg-surface-subtle/40"
                >
                  <td className="px-3.5 py-2.5 font-medium text-text-secondary">
                    {row.section_vi}
                  </td>
                  <td className="px-3.5 py-2.5 font-semibold text-on-surface">
                    {row.metric_label_vi}
                  </td>
                  <td className="px-3.5 py-2.5 text-right font-semibold text-navy-900 tabular-nums whitespace-nowrap">
                    {row.value_display}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {row.comparison_display ?? "—"}
                  </td>
                  <td className="px-3.5 py-2.5 text-xs text-text-secondary">
                    {row.note_vi ?? "—"}
                  </td>
                </tr>
              );
            }
            if (row.row_kind === "multi_branch_consolidated") {
              const r = row as ReportMultiBranchRow;
              const canShowCost = report.summary.cost_visibility !== "RESTRICTED";
              return (
                <tr
                  key={`${r.location_id}-${index}`}
                  className="hover:bg-surface-subtle/40"
                >
                  <td className="px-3.5 py-2.5 text-center font-medium text-text-muted tabular-nums">
                    {r.rank}
                  </td>
                  <td className="px-3.5 py-2.5">
                    <p className="font-medium text-on-surface">
                      {r.location_name}
                    </p>
                    <p className="font-mono text-[11px] text-text-muted">
                      {r.location_code}
                    </p>
                  </td>
                  <td className="px-3.5 py-2.5 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                    {formatCurrency(r.revenue, report.currency)}
                  </td>
                  {canShowCost ? (
                    <>
                      <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                        {r.cogs !== null
                          ? formatCurrency(r.cogs, report.currency)
                          : "—"}
                      </td>
                      <td className="px-3.5 py-2.5 text-right font-semibold text-teal-700 tabular-nums whitespace-nowrap">
                        {r.gross_profit !== null
                          ? formatCurrency(r.gross_profit, report.currency)
                          : "—"}
                      </td>
                      <td className="px-3.5 py-2.5 text-right font-medium text-on-surface tabular-nums whitespace-nowrap">
                        {formatPctVi(r.gross_margin_pct)}
                      </td>
                    </>
                  ) : null}
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatNumberVi(r.orders_count)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {r.aov !== null
                      ? formatCurrency(r.aov, report.currency)
                      : "—"}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatPctVi(r.revenue_share_pct)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right font-medium text-on-surface tabular-nums whitespace-nowrap">
                    {formatSignedPctVi(r.revenue_growth_pct)}
                  </td>
                  <td className="px-3.5 py-2.5 text-xs text-text-secondary whitespace-nowrap">
                    <span>{r.latest_closing_status}</span>
                    {r.latest_closing_date ? (
                      <span className="ml-1 text-text-muted">
                        ({formatDateVi(r.latest_closing_date)})
                      </span>
                    ) : null}
                  </td>
                </tr>
              );
            }

            if (row.row_kind === "branch_profitability") {
              const r = row as ReportBranchProfitabilityRow;
              const bandMeta = getMarginBandDisplay(r.margin_band);
              return (
                <tr
                  key={`${r.location_id}-${r.product_id}-${index}`}
                  className="hover:bg-surface-subtle/40"
                >
                  <td className="px-3.5 py-2.5 text-center font-medium text-text-muted tabular-nums">
                    {r.rank}
                  </td>
                  <td className="px-3.5 py-2.5 text-text-secondary whitespace-nowrap">
                    {r.location_name}
                  </td>
                  <td className="px-3.5 py-2.5">
                    <p className="font-medium text-on-surface">
                      {r.product_name}
                    </p>
                    <p className="font-mono text-[11px] text-text-muted">
                      {r.product_id}
                    </p>
                  </td>
                  <td className="px-3.5 py-2.5 text-text-secondary whitespace-nowrap">
                    {r.category}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {r.avg_cost_price !== null
                      ? formatCurrency(r.avg_cost_price, report.currency)
                      : "—"}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {r.avg_selling_price !== null
                      ? formatCurrency(r.avg_selling_price, report.currency)
                      : "—"}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatNumberVi(r.quantity_sold)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                    {formatCurrency(r.revenue, report.currency)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {r.cogs !== null
                      ? formatCurrency(r.cogs, report.currency)
                      : "—"}
                  </td>
                  <td className="px-3.5 py-2.5 text-right font-semibold text-teal-700 tabular-nums whitespace-nowrap">
                    {r.gross_profit !== null
                      ? formatCurrency(r.gross_profit, report.currency)
                      : "—"}
                  </td>
                  <td className="px-3.5 py-2.5 text-right font-medium text-on-surface tabular-nums whitespace-nowrap">
                    {formatPctVi(r.gross_margin_pct)}
                  </td>
                  <td className="px-3.5 py-2.5 text-center whitespace-nowrap">
                    {isPrintMode ? (
                      <span className="text-xs font-medium">
                        {bandMeta.label}
                      </span>
                    ) : (
                      <Badge variant={bandMeta.variant}>{bandMeta.label}</Badge>
                    )}
                  </td>
                </tr>
              );
            }

            if (row.row_kind === "daily_revenue") {
              const r = row as ReportDailyRevenueRow;
              return (
                <tr key={`${r.date}-${index}`} className="hover:bg-surface-subtle/40">
                  <td className="px-3.5 py-2.5 font-medium text-on-surface tabular-nums whitespace-nowrap">
                    {formatDateVi(r.date)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                    {formatCurrency(r.revenue, report.currency)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatNumberVi(r.distinct_orders)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatNumberVi(r.units_sold)}
                  </td>
                </tr>
              );
            }

            if (row.row_kind === "period_revenue") {
              const r = row as ReportPeriodRevenueRow;
              return (
                <tr key={`${r.bucket_start}-${index}`} className="hover:bg-surface-subtle/40">
                  <td className="px-3.5 py-2.5 font-medium text-on-surface whitespace-nowrap">
                    {r.period_label}
                  </td>
                  <td className="px-3.5 py-2.5 text-xs text-text-secondary tabular-nums whitespace-nowrap">
                    {formatDateVi(r.bucket_start)} – {formatDateVi(r.bucket_end)}
                  </td>
                  <td className="px-3.5 py-2.5 text-center text-xs text-text-secondary whitespace-nowrap">
                    {r.completeness_label}
                  </td>
                  <td className="px-3.5 py-2.5 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                    {formatCurrency(r.revenue, report.currency)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatNumberVi(r.distinct_orders)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatNumberVi(r.units_sold)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {r.average_order_value !== null
                      ? formatCurrency(r.average_order_value, report.currency)
                      : "—"}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {r.comparison_revenue !== null
                      ? formatCurrency(r.comparison_revenue, report.currency)
                      : "—"}
                  </td>
                  <td className="px-3.5 py-2.5 text-right font-medium text-on-surface tabular-nums whitespace-nowrap">
                    {formatSignedCurrencyVi(r.delta_revenue_vnd, report.currency)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right font-medium text-on-surface tabular-nums whitespace-nowrap">
                    {formatSignedPctVi(r.pct_change)}
                  </td>
                  <td className="px-3.5 py-2.5 text-xs text-text-secondary whitespace-nowrap">
                    {r.comparison_status_label}
                  </td>
                </tr>
              );
            }

            if (row.row_kind === "product_performance") {
              const r = row as ReportProductPerformanceRow;
              return (
                <tr key={`${r.product_id}-${index}`} className="hover:bg-surface-subtle/40">
                  <td className="px-3.5 py-2.5 text-center font-medium text-text-muted tabular-nums">
                    {r.rank}
                  </td>
                  <td className="px-3.5 py-2.5 font-mono text-xs text-text-secondary whitespace-nowrap">
                    {r.product_id}
                  </td>
                  <td className="px-3.5 py-2.5 font-medium text-on-surface">
                    {r.product_name}
                  </td>
                  <td className="px-3.5 py-2.5 text-text-secondary whitespace-nowrap">
                    {r.category}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatNumberVi(r.units_sold)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                    {formatCurrency(r.revenue, report.currency)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatNumberVi(r.distinct_orders)}
                  </td>
                </tr>
              );
            }

            if (row.row_kind === "store_performance") {
              const r = row as ReportStorePerformanceRow;
              return (
                <tr key={`${r.store_code}-${index}`} className="hover:bg-surface-subtle/40">
                  <td className="px-3.5 py-2.5 font-medium text-on-surface">
                    {r.store_name}
                  </td>
                  <td className="px-3.5 py-2.5 font-mono text-xs text-text-secondary whitespace-nowrap">
                    {r.store_code}
                  </td>
                  <td className="px-3.5 py-2.5 text-xs text-text-secondary whitespace-nowrap">
                    {r.mapping_label}
                  </td>
                  <td className="px-3.5 py-2.5 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                    {formatCurrency(r.revenue, report.currency)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatPctVi(r.share_pct)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatNumberVi(r.distinct_orders)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatNumberVi(r.units_sold)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {r.previous_revenue !== null
                      ? formatCurrency(r.previous_revenue, report.currency)
                      : "—"}
                  </td>
                  <td className="px-3.5 py-2.5 text-right font-medium text-on-surface tabular-nums whitespace-nowrap">
                    {formatSignedCurrencyVi(r.delta_revenue_vnd, report.currency)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right font-medium text-on-surface tabular-nums whitespace-nowrap">
                    {formatSignedPctVi(r.pct_change)}
                  </td>
                </tr>
              );
            }

            if (row.row_kind === "variance_comparison") {
              const r = row as ReportVarianceComparisonRow;
              return (
                <tr key={`${r.bridge_group}-${r.item_label}-${index}`} className="hover:bg-surface-subtle/40">
                  <td className="px-3.5 py-2.5 text-xs font-medium text-text-secondary whitespace-nowrap">
                    {r.bridge_group}
                  </td>
                  <td className="px-3.5 py-2.5 font-medium text-on-surface">
                    {r.item_label}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {r.previous_revenue_vnd !== null
                      ? formatCurrency(r.previous_revenue_vnd, report.currency)
                      : "—"}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {r.current_revenue_vnd !== null
                      ? formatCurrency(r.current_revenue_vnd, report.currency)
                      : "—"}
                  </td>
                  <td className="px-3.5 py-2.5 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                    {formatSignedCurrencyVi(r.delta_revenue_vnd, report.currency)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatSignedPctVi(r.pct_change)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatPctVi(r.share_of_change_pct)}
                  </td>
                  <td className="px-3.5 py-2.5 text-xs text-text-secondary">
                    {r.interpretation_note}
                  </td>
                </tr>
              );
            }

            if (row.row_kind === "data_quality_governance") {
              const r = row as ReportDataQualityRow;
              return (
                <tr key={`${r.dataset_key}-${index}`} className="hover:bg-surface-subtle/40">
                  <td className="px-3.5 py-2.5 font-medium text-on-surface">
                    {r.dataset_label}
                  </td>
                  <td className="px-3.5 py-2.5 text-center font-mono text-xs text-text-secondary whitespace-nowrap">
                    {r.contract_version}
                  </td>
                  <td className="px-3.5 py-2.5 text-xs font-medium text-on-surface whitespace-nowrap">
                    {r.compliance_label}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatNumberVi(r.row_count)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatPctVi(r.max_null_pct)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {formatNumberVi(r.duplicate_key_rows)}
                  </td>
                  <td className="px-3.5 py-2.5 text-xs text-text-secondary whitespace-nowrap">
                    {r.freshness_label}
                  </td>
                  <td className="px-3.5 py-2.5 text-xs text-text-secondary">
                    {r.detail_note}
                  </td>
                </tr>
              );
            }

            if (row.row_kind === "current_inventory") {
              const r = row as ReportInventoryRow;
              return (
                <tr
                  key={`${r.product_id}-${r.location}-${index}`}
                  className="hover:bg-surface-subtle/40"
                >
                  <td className="px-3.5 py-2.5 text-text-secondary tabular-nums whitespace-nowrap">
                    {r.snapshot_date ? formatDateVi(r.snapshot_date) : "—"}
                  </td>
                  <td className="px-3.5 py-2.5 font-mono text-xs text-text-secondary whitespace-nowrap">
                    {r.product_id}
                  </td>
                  <td className="px-3.5 py-2.5 font-medium text-on-surface">
                    {r.product_name}
                  </td>
                  <td className="px-3.5 py-2.5 text-text-secondary whitespace-nowrap">
                    {r.category}
                  </td>
                  <td className="px-3.5 py-2.5 text-text-secondary whitespace-nowrap">
                    {r.location}
                  </td>
                  <td className="px-3.5 py-2.5 text-center text-text-secondary whitespace-nowrap">
                    {r.unit || "—"}
                  </td>
                  <td className="px-3.5 py-2.5 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                    {formatNumberVi(r.quantity_on_hand)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                    {r.reorder_level !== null ? formatNumberVi(r.reorder_level) : "—"}
                  </td>
                  <td className="px-3.5 py-2.5 whitespace-nowrap">
                    {isPrintMode ? (
                      <span className="text-xs font-medium">{r.stock_status_label}</span>
                    ) : (
                      <Badge variant={getInventoryStatusBadgeVariant(r.stock_status)}>
                        {r.stock_status_label}
                      </Badge>
                    )}
                  </td>
                </tr>
              );
            }

            const r = row as ReportForecastRow;
            return (
              <tr key={`${r.forecast_date}-${r.step}`} className="hover:bg-surface-subtle/40">
                <td className="px-3.5 py-2.5 text-center font-medium text-text-muted tabular-nums">
                  {r.step}
                </td>
                <td className="px-3.5 py-2.5 font-medium text-on-surface tabular-nums whitespace-nowrap">
                  {formatDateVi(r.forecast_date)}
                </td>
                <td className="px-3.5 py-2.5 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                  {formatCurrency(r.predicted_revenue, report.currency)}
                </td>
                <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                  {r.lower_bound !== null
                    ? formatCurrency(r.lower_bound, report.currency)
                    : "Chưa có"}
                </td>
                <td className="px-3.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                  {r.upper_bound !== null
                    ? formatCurrency(r.upper_bound, report.currency)
                    : "Chưa có"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function PrintableReportDocument({
  printSource,
  aiResult,
  trendAiResult,
  includeTrendAiInPrint = false,
  locationNameById,
  brandProfile,
}: {
  printSource: ReportPreviewResponse;
  aiResult: AiInsightResponse | null;
  trendAiResult?: ReportTrendAiResponse | null;
  includeTrendAiInPrint?: boolean;
  locationNameById?: ReadonlyMap<string, string>;
  brandProfile?: ReportBrandProfilePublic | null;
}) {
  if (!printSource || printSource.rows.length === 0) {
    return null;
  }
  const activeBrand = brandProfile?.enforce_brand_on_reports ? brandProfile : null;

  return (
    <section
      id="report-print-document"
      aria-label="Bản in báo cáo"
      className="hidden space-y-4 bg-white text-black print:block"
    >
      <div
        className="border-b-2 border-black pb-3"
        style={activeBrand ? { borderBottomColor: activeBrand.primary_color_hex } : undefined}
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <p
              className="text-xs font-semibold uppercase tracking-wide text-neutral-700"
              style={activeBrand ? { color: activeBrand.primary_color_hex } : undefined}
            >
              {activeBrand ? activeBrand.brand_display_name : "Bán Lẻ Thông Minh"}
            </p>
            {activeBrand?.brand_tagline_vi ? (
              <p className="text-[11px] text-neutral-600">{activeBrand.brand_tagline_vi}</p>
            ) : null}
            <h2 className="mt-0.5 text-xl font-bold text-black">
              {printSource.report_title}
            </h2>
            <p className="mt-1 text-xs text-neutral-700">
              Phạm vi lọc:{" "}
              {buildFilterSummaryText(
                printSource.report_type,
                printSource.applied_filters,
                locationNameById,
                {
                  startDate: printSource.summary.forecast_start_date,
                  endDate: printSource.summary.forecast_end_date,
                },
              )}
            </p>
          </div>
          <div className="text-right text-xs text-neutral-700">
            <p>{formatReportSnapshotLabelVi(printSource.snapshot_label)}</p>
            <p>Phiên bản bộ chỉ số: v{printSource.metric_registry_version}</p>
            <p>Số dòng: {formatNumberVi(printSource.summary.total_rows)}</p>
            {printSource.updated_at ? (
              <p>Cập nhật: {formatDateTimeVi(printSource.updated_at)}</p>
            ) : null}
          </div>
        </div>
      </div>

      <ReportSummaryStrip report={printSource} />

      {includeTrendAiInPrint &&
      trendAiResult &&
      trendAiResult.status === "OK" &&
      trendAiResult.verification_status === "VERIFIED_GROUNDED" ? (
        <div className="space-y-2 rounded border border-neutral-400 p-3 text-xs leading-relaxed">
          <div className="flex items-center justify-between gap-2 border-b border-neutral-300 pb-1.5">
            <p className="font-bold text-black">
              Nhận định xu hướng AI (đã đối chiếu số liệu nguồn)
            </p>
            <p className="text-[11px] text-neutral-600">
              {trendAiResult.scope_label_vi} ·{" "}
              {formatDateTimeVi(trendAiResult.generated_at)}
            </p>
          </div>
          <p className="font-semibold text-black">{trendAiResult.headline_vi}</p>
          {trendAiResult.key_trends.length > 0 ? (
            <div>
              <p className="font-semibold">Xu hướng chính:</p>
              <ul className="list-disc pl-4">
                {trendAiResult.key_trends.map((t, i) => (
                  <li key={`pt-${i}`}>{t}</li>
                ))}
              </ul>
            </div>
          ) : null}
          {trendAiResult.branch_highlights.length > 0 ? (
            <div>
              <p className="font-semibold">Điểm sáng & cảnh báo chi nhánh:</p>
              <ul className="list-disc pl-4">
                {trendAiResult.branch_highlights.map((t, i) => (
                  <li key={`pb-${i}`}>{t}</li>
                ))}
              </ul>
            </div>
          ) : null}
          {trendAiResult.margin_and_risk_notes.length > 0 ? (
            <div>
              <p className="font-semibold">Biên lợi nhuận & lưu ý rủi ro:</p>
              <ul className="list-disc pl-4">
                {trendAiResult.margin_and_risk_notes.map((t, i) => (
                  <li key={`pm-${i}`}>{t}</li>
                ))}
              </ul>
            </div>
          ) : null}
          {trendAiResult.recommended_actions.length > 0 ? (
            <div>
              <p className="font-semibold">Hành động đề xuất:</p>
              <ul className="list-disc pl-4">
                {trendAiResult.recommended_actions.map((t, i) => (
                  <li key={`pa-${i}`}>{t}</li>
                ))}
              </ul>
            </div>
          ) : null}
          <p className="text-[10px] text-neutral-600">
            {trendAiResult.disclaimer}
          </p>
        </div>
      ) : aiResult ? (
        <div className="rounded border border-neutral-300 p-3 text-xs leading-relaxed">
          <p className="font-semibold">Tóm tắt diễn giải số liệu:</p>
          <p className="mt-1 whitespace-pre-line">{aiResult.answer_text}</p>
        </div>
      ) : null}

      <ReportDataTable report={printSource} rows={printSource.rows} isPrintMode />

      {activeBrand?.report_header_footer_vi ? (
        <p className="border-t border-neutral-300 pt-2 text-right text-[11px] text-neutral-600">
          {activeBrand.report_header_footer_vi}
        </p>
      ) : null}
    </section>
  );
}
