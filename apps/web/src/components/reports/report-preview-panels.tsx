"use client";

import {
  buildFilterSummaryText,
  formatReportSnapshotLabelVi,
  getInventoryStatusBadgeVariant,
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
import type { AiInsightResponse } from "@/types/ai";
import type {
  ReportBrandProfilePublic,
  ReportDailyRevenueRow,
  ReportDataQualityRow,
  ReportForecastRow,
  ReportInventoryRow,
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
  locationNameById,
  brandProfile,
}: {
  printSource: ReportPreviewResponse;
  aiResult: AiInsightResponse | null;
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

      {aiResult ? (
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
