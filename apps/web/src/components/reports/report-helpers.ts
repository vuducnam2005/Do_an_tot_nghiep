import {
  formatDateVi,
  formatForecastDateRangeVi,
  formatReportSnapshotLabelVi,
} from "@/lib/formatters/retail";

export { formatReportSnapshotLabelVi };
import type { MetricCompareMode } from "@/types/metrics";
import type {
  ReportDeliveryAttemptStatus,
  ReportDeliveryProviderStatus,
  ReportFilterState,
  ReportInventoryStatusCode,
  ReportMarginBandCode,
  ReportMarginBandFilter,
  ReportPeriodGrain,
  ReportProductStatusFilter,
  ReportStockLevelFilter,
  ReportType,
} from "@/types/reports";

export interface ReportTypeMeta {
  type: ReportType;
  label: string;
  shortDescription: string;
}

export const REPORT_TYPE_DEFINITIONS: readonly ReportTypeMeta[] = [
  {
    type: "executive_overview",
    label: "Tổng quan quản trị (Excel nhiều trang)",
    shortDescription:
      "Báo cáo quản trị đầy đủ gồm Tổng quan kèm biểu đồ, Xu hướng, Sản phẩm, Nhóm hàng, Chi nhánh, Tồn kho & hạn dùng và Việc ưu tiên.",
  },
  {
    type: "multi_branch_consolidated",
    label: "Tổng hợp đa chi nhánh",
    shortDescription:
      "Đối chiếu doanh thu, giá vốn, lợi nhuận gộp, tỷ trọng và chốt sổ giữa các chi nhánh.",
  },
  {
    type: "branch_profitability",
    label: "Lợi nhuận theo chi nhánh",
    shortDescription:
      "Phân tích giá bán, giá gốc, lợi nhuận gộp và dải biên lợi nhuận từng mặt hàng theo chi nhánh.",
  },
  {
    type: "daily_revenue",
    label: "Doanh thu theo ngày",
    shortDescription:
      "Doanh thu, số đơn hàng duy nhất và sản lượng bán theo từng ngày.",
  },
  {
    type: "period_revenue",
    label: "Doanh thu tuần và tháng",
    shortDescription:
      "Tổng hợp theo tuần hoặc tháng kèm so sánh kỳ và kiểm soát kỳ chưa trọn lịch.",
  },
  {
    type: "product_performance",
    label: "Hiệu quả sản phẩm",
    shortDescription:
      "Xếp hạng mặt hàng theo doanh thu, sản lượng bán và số đơn phát sinh.",
  },
  {
    type: "store_performance",
    label: "Hiệu suất chi nhánh",
    shortDescription:
      "Đối chiếu doanh thu từng chi nhánh và kênh bán chưa gắn đơn vị.",
  },
  {
    type: "variance_comparison",
    label: "Đối chiếu biến động kỳ",
    shortDescription:
      "Phân rã số học chênh lệch doanh thu giữa hai kỳ theo sản lượng, giá và mặt hàng.",
  },
  {
    type: "data_quality_governance",
    label: "Chất lượng dữ liệu",
    shortDescription:
      "Kiểm tra độ đầy đủ, hợp đồng bảng dữ liệu và độ mới phiên dữ liệu hiện hành.",
  },
  {
    type: "current_inventory",
    label: "Tồn kho hiện tại",
    shortDescription:
      "Số tồn thực tế mới nhất theo từng kho, cửa hàng và ngưỡng cảnh báo.",
  },
  {
    type: "revenue_forecast_7d",
    label: "Dự báo doanh thu 7 ngày",
    shortDescription:
      "Tổng doanh thu dự kiến cho chu kỳ 7 ngày sau mốc chốt dữ liệu trên toàn hệ thống.",
  },
] as const;

export const REPORT_PERIOD_GRAIN_OPTIONS: readonly {
  value: ReportPeriodGrain;
  label: string;
}[] = [
  { value: "month", label: "Theo tháng" },
  { value: "week", label: "Theo tuần" },
] as const;

export const REPORT_COMPARE_MODE_OPTIONS: readonly {
  value: MetricCompareMode;
  label: string;
}[] = [
  { value: "none", label: "Không so sánh" },
  { value: "previous_period", label: "Kỳ liền trước" },
  { value: "same_period_last_year", label: "Cùng kỳ năm trước" },
] as const;

export const INVENTORY_STOCK_FILTER_OPTIONS: readonly {
  value: ReportStockLevelFilter;
  label: string;
}[] = [
  { value: "ALL", label: "Tất cả mức tồn" },
  { value: "OUT_OF_STOCK", label: "Hết hàng" },
  { value: "LOW_STOCK", label: "Sắp hết" },
  { value: "IN_STOCK", label: "Còn hàng" },
] as const;

export const INVENTORY_PRODUCT_STATUS_OPTIONS: readonly {
  value: ReportProductStatusFilter;
  label: string;
}[] = [
  { value: "ALL", label: "Tất cả trạng thái bán" },
  { value: "ACTIVE", label: "Đang kinh doanh" },
  { value: "INACTIVE", label: "Ngừng kinh doanh" },
] as const;

export const REPORT_MARGIN_BAND_OPTIONS: readonly {
  value: ReportMarginBandFilter;
  label: string;
}[] = [
  { value: "ALL", label: "Tất cả dải biên lợi nhuận" },
  { value: "HIGH_MARGIN", label: "Biên cao (≥ 30%)" },
  { value: "HEALTHY_MARGIN", label: "Biên ổn định (10% – < 30%)" },
  { value: "LOW_MARGIN", label: "Biên mỏng (0% – < 10%)" },
  { value: "LOSS", label: "Bán dưới giá vốn (< 0%)" },
  { value: "MISSING_COST", label: "Chưa có giá gốc" },
] as const;

export function getMarginBandDisplay(band: ReportMarginBandCode): {
  label: string;
  variant: "success" | "teal" | "warning" | "danger" | "neutral";
} {
  switch (band) {
    case "HIGH_MARGIN":
      return { label: "Biên cao", variant: "success" };
    case "HEALTHY_MARGIN":
      return { label: "Biên ổn định", variant: "teal" };
    case "LOW_MARGIN":
      return { label: "Biên mỏng", variant: "warning" };
    case "LOSS":
      return { label: "Dưới giá vốn", variant: "danger" };
    case "MISSING_COST":
    default:
      return { label: "Chưa có giá gốc", variant: "neutral" };
  }
}

export function getInventoryStatusBadgeVariant(
  code: ReportInventoryStatusCode,
): "danger" | "warning" | "teal" | "neutral" {
  switch (code) {
    case "OUT_OF_STOCK":
      return "danger";
    case "LOW_STOCK":
      return "warning";
    case "IN_STOCK":
      return "teal";
    case "THRESHOLD_NOT_SET":
    default:
      return "neutral";
  }
}

export function isSalesScopedReportType(reportType: ReportType): boolean {
  return (
    reportType === "executive_overview" ||
    reportType === "multi_branch_consolidated" ||
    reportType === "branch_profitability" ||
    reportType === "daily_revenue" ||
    reportType === "period_revenue" ||
    reportType === "product_performance" ||
    reportType === "store_performance" ||
    reportType === "variance_comparison"
  );
}

export function buildFilterSummaryText(
  reportType: ReportType,
  filters: ReportFilterState,
  locationNameById?: ReadonlyMap<string, string>,
  forecastWindow?: { startDate?: string | null; endDate?: string | null },
): string {
  if (reportType === "data_quality_governance") {
    return "Toàn bộ bảng dữ liệu đang hiệu lực của không gian nguồn hiện tại";
  }
  if (reportType === "revenue_forecast_7d") {
    const rangeVi = formatForecastDateRangeVi(
      forecastWindow?.startDate,
      forecastWindow?.endDate,
    );
    return rangeVi
      ? `Tổng doanh thu toàn hệ thống · Dự báo cho ${rangeVi}`
      : "Tổng doanh thu toàn hệ thống cho chu kỳ dự báo 7 ngày sau mốc chốt";
  }

  const parts: string[] = [];
  if (isSalesScopedReportType(reportType)) {
    if (filters.start_date || filters.end_date) {
      const fromText = filters.start_date
        ? formatDateVi(filters.start_date)
        : "đầu kỳ";
      const toText = filters.end_date
        ? formatDateVi(filters.end_date)
        : "hiện tại";
      parts.push(`Từ ${fromText} đến ${toText}`);
    } else {
      parts.push("Toàn bộ khoảng thời gian");
    }
    if (reportType === "period_revenue") {
      parts.push(filters.grain === "week" ? "Gộp theo tuần" : "Gộp theo tháng");
    }
    if (
      (reportType === "executive_overview" ||
        reportType === "multi_branch_consolidated" ||
        reportType === "period_revenue" ||
        reportType === "store_performance" ||
        reportType === "variance_comparison") &&
      filters.compare_mode !== "none"
    ) {
      parts.push(
        filters.compare_mode === "same_period_last_year"
          ? "So sánh: Cùng kỳ năm trước"
          : "So sánh: Kỳ liền trước",
      );
    }
    if (
      reportType === "branch_profitability" &&
      filters.margin_band &&
      filters.margin_band !== "ALL"
    ) {
      const bandLabel =
        REPORT_MARGIN_BAND_OPTIONS.find((o) => o.value === filters.margin_band)
          ?.label ?? filters.margin_band;
      parts.push(`Biên lợi nhuận: ${bandLabel}`);
    }
    if (filters.location_id) {
      const locName =
        locationNameById?.get(filters.location_id) ?? filters.location_id;
      parts.push(`Đơn vị: ${locName}`);
    }
    if (filters.channel) {
      parts.push(`Kênh: ${filters.channel}`);
    }
    if (filters.category) {
      parts.push(`Danh mục: ${filters.category}`);
    }
    if (filters.product_id) {
      parts.push(`Mã mặt hàng: ${filters.product_id}`);
    }
    if (
      (reportType === "product_performance" ||
        reportType === "branch_profitability") &&
      filters.q
    ) {
      parts.push(`Tìm kiếm: "${filters.q}"`);
    }
    return parts.join(" • ");
  }

  if (filters.location) {
    parts.push(`Địa điểm: ${filters.location}`);
  } else {
    parts.push("Tất cả địa điểm");
  }
  if (filters.category) {
    parts.push(`Danh mục: ${filters.category}`);
  }
  if (filters.stock_level !== "ALL") {
    const stockLabel =
      INVENTORY_STOCK_FILTER_OPTIONS.find((o) => o.value === filters.stock_level)
        ?.label ?? filters.stock_level;
    parts.push(`Mức tồn: ${stockLabel}`);
  }
  if (filters.status !== "ALL") {
    const statusLabel =
      INVENTORY_PRODUCT_STATUS_OPTIONS.find((o) => o.value === filters.status)
        ?.label ?? filters.status;
    parts.push(`Sản phẩm: ${statusLabel}`);
  }
  if (filters.q) {
    parts.push(`Tìm kiếm: "${filters.q}"`);
  }
  return parts.join(" • ");
}

export function getDefaultReportSummaryQuestion(reportType: ReportType): string {
  switch (reportType) {
    case "executive_overview":
      return "Hãy tóm tắt tình hình kinh doanh tổng quan, nhóm hàng đóng góp chính, rủi ro tồn kho và các việc nên ưu tiên xử lý trước.";
    case "multi_branch_consolidated":
      return "Hãy phân tích xu hướng doanh thu, lợi nhuận gộp và mức đóng góp giữa các chi nhánh trong báo cáo.";
    case "branch_profitability":
      return "Hãy phân tích nhóm sản phẩm có biên lợi nhuận cao nhất và các mặt hàng biên mỏng cần lưu ý theo chi nhánh.";
    case "daily_revenue":
      return "Hãy tóm tắt xu hướng doanh thu theo ngày và các điểm nổi bật trong kỳ báo cáo.";
    case "period_revenue":
      return "Hãy tóm tắt diễn biến doanh thu theo tuần hoặc tháng và lưu ý các kỳ chưa trọn lịch.";
    case "product_performance":
      return "Hãy tóm tắt nhóm sản phẩm đóng góp doanh thu và sản lượng nổi bật nhất trong báo cáo.";
    case "store_performance":
      return "Hãy tóm tắt hiệu suất giữa các chi nhánh và tỷ trọng doanh thu chưa gắn đơn vị.";
    case "variance_comparison":
      return "Hãy tóm tắt các yếu tố số học đóng góp vào chênh lệch doanh thu giữa hai kỳ.";
    case "data_quality_governance":
      return "Hãy tóm tắt mức độ tuân thủ hợp đồng dữ liệu, độ đầy đủ và độ mới hiện tại.";
    case "current_inventory":
      return "Hãy tóm tắt tình hình tồn kho hiện tại giữa các địa điểm và các mặt hàng cần chú ý.";
    case "revenue_forecast_7d":
      return "Hãy tóm tắt mức doanh thu dự kiến trong chu kỳ dự báo 7 ngày và khoảng tham khảo nếu có.";
  }
}

export function formatExportStatusLabel(
  status: "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED",
): string {
  switch (status) {
    case "QUEUED":
      return "Đang chờ xử lý";
    case "RUNNING":
      return "Đang tạo tệp";
    case "SUCCEEDED":
      return "Hoàn tất";
    case "FAILED":
      return "Không thành công";
  }
}

export function getExportStatusVariant(
  status: "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED",
): "success" | "warning" | "danger" | "neutral" {
  switch (status) {
    case "SUCCEEDED":
      return "success";
    case "QUEUED":
    case "RUNNING":
      return "warning";
    case "FAILED":
      return "danger";
  }
}

export function formatTriggerTypeLabel(
  trigger: "INTERACTIVE" | "QUEUED_JOB" | "SCHEDULED_JOB",
): string {
  switch (trigger) {
    case "INTERACTIVE":
      return "Tải trực tiếp";
    case "QUEUED_JOB":
      return "Tác vụ nền";
    case "SCHEDULED_JOB":
      return "Lịch định kỳ";
  }
}

export function formatProviderReadinessLabel(
  status: ReportDeliveryProviderStatus,
): { label: string; variant: "success" | "warning" | "neutral" } {
  switch (status) {
    case "READY":
      return { label: "Sẵn sàng gửi thư", variant: "success" };
    case "DISABLED":
      return { label: "Đang tắt gửi thư", variant: "warning" };
    case "NOT_CONFIGURED":
      return { label: "Chưa cấu hình máy chủ thư", variant: "neutral" };
  }
}

export function formatDeliveryStatusLabel(
  status: ReportDeliveryAttemptStatus,
): { label: string; variant: "success" | "warning" | "danger" | "neutral" } {
  switch (status) {
    case "DELIVERED":
      return { label: "Đã gửi thành công", variant: "success" };
    case "PENDING":
      return { label: "Đang chờ gửi", variant: "warning" };
    case "BLOCKED_SERVICE_DISABLED":
      return { label: "Chặn — chưa bật dịch vụ thư", variant: "neutral" };
    case "BLOCKED_POLICY_DISABLED":
      return { label: "Chặn — chính sách đang tắt", variant: "warning" };
    case "BLOCKED_RECIPIENT_NOT_AUTHORIZED":
      return { label: "Chặn — người nhận chưa ủy quyền", variant: "danger" };
    case "FAILED_PROVIDER":
      return { label: "Lỗi máy chủ thư (chưa gửi)", variant: "danger" };
    case "NOT_REQUESTED":
    default:
      return { label: "Chưa gửi thư", variant: "neutral" };
  }
}

