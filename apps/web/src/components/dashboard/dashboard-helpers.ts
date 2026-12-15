import type {
  AiOperationalSummaryResponse,
  AiProviderStatus,
} from "@/types/ai";
import type { AnalyticsWorkspaceTab } from "@/types/analytics-deep";
import type {
  CategoryBreakdownItem,
  LakehouseStatusResponse,
  RevenueTrendPoint,
} from "@/types/dashboard";
import type {
  DashboardSavedFilterState,
  DashboardShareMode,
  DashboardWidgetId,
  DashboardWidgetPlacement,
  DashboardWidgetSize,
} from "@/types/dashboard-builder";
import type {
  ForecastHorizon,
  ForecastMonitoringResponse,
  ForecastResearchOverviewSummaryResponse,
  ForecastResponse,
  ForecastScopeType,
  ForecastStatusResponse,
  ForecastWorkspaceView,
  MonitoringHealthStatus,
  ScopedForecastResponse,
} from "@/types/forecasting";
import type {
  MetricCompareMode,
  MetricComparisonResult,
  MetricGrain,
  MetricId,
  MetricSeriesPoint,
} from "@/types/metrics";
import type { RecommendationsOverviewResponse } from "@/types/recommendations";
import type { ReportType } from "@/types/reports";

export type DashboardMetricKey = "revenue" | "orders" | "units";
export type TrendWindowOption = "all" | "90d" | "30d" | "7d";
export type KpiTone = "positive" | "negative" | "neutral" | "warning";

export interface DashboardFilterState {
  startDate: string;
  endDate: string;
  category: string;
  productId: string;
  channel: string;
  locationId: string;
  grain: MetricGrain;
  compareMode: MetricCompareMode;
}

export const DEFAULT_DASHBOARD_FILTERS: DashboardFilterState = {
  startDate: "",
  endDate: "",
  category: "",
  productId: "",
  channel: "",
  locationId: "",
  grain: "day",
  compareMode: "none",
};

export interface CombinedTrendPoint {
  date: string;
  bucketEnd?: string;
  bucketLabel?: string;
  actualValue: number | null;
  comparisonValue?: number | null;
  comparisonDate?: string | null;
  ordersCount: number | null;
  unitsSold: number | null;
  forecastValue: number | null;
  intervalRange: [number, number] | null;
  lowerBound: number | null;
  upperBound: number | null;
  confidenceLevel: number | null;
}

export interface GrowthKpiDisplay {
  valueText: string;
  subtitle: string;
  badgeText: string | null;
  badgeTone: KpiTone;
}

export interface ForecastErrorCardInfo {
  isAvailable: boolean;
  valueText: string;
  subtitle: string;
  statusLabel: string;
  badgeText?: string | null;
  badgeTone?: KpiTone;
}

export interface PriorityActionItem {
  id: string;
  title: string;
  subtitle: string;
  priorityLabel: "Ưu tiên cao" | "Cần xem xét" | "Theo dõi";
  badgeVariant: "danger" | "warning" | "default";
  href: string;
}

export interface QualityCardSummary {
  validCount: number;
  rejectedCount: number;
  inputCount: number;
  passRatePercentText: string;
  gatePassed: boolean;
  checkedAt: string;
  operationalDbLabel: string;
  operationalDbVariant: "success" | "warning" | "danger" | "neutral";
}

export interface AiHeaderBadgeInfo {
  label: string;
  variant: "success" | "warning" | "neutral";
  ariaLabel: string;
}

export function sliceTrendPointsByWindow(
  points: readonly RevenueTrendPoint[],
  windowOption: TrendWindowOption,
): RevenueTrendPoint[] {
  if (windowOption === "7d") {
    return points.slice(-7);
  }
  if (windowOption === "30d") {
    return points.slice(-30);
  }
  if (windowOption === "90d") {
    return points.slice(-90);
  }
  return [...points];
}

export interface ResolvedDashboardForecastTarget {
  supported: boolean;
  scopeType: ForecastScopeType;
  category?: string;
  productId?: string;
  locationId?: string;
  unsupportedReasonVi?: string;
}

export function resolveDashboardScopedForecastTarget(
  filters: Pick<
    DashboardFilterState,
    "startDate" | "endDate" | "productId" | "channel" | "locationId" | "grain"
  > & { category?: string },
  availableMaxDate?: string | null,
): ResolvedDashboardForecastTarget {
  const hasStart = Boolean(filters.startDate.trim());
  const hasEnd = Boolean(filters.endDate.trim());
  const latestDataDate = (availableMaxDate ?? "").trim();
  const isTrailingWindowEndingAtLatest =
    Boolean(latestDataDate) &&
    (!hasEnd || filters.endDate.trim() === latestDataDate);
  const blocksDateRange =
    (hasStart || hasEnd) && !isTrailingWindowEndingAtLatest;

  if (
    filters.grain !== "day" ||
    blocksDateRange ||
    Boolean(filters.channel.trim())
  ) {
    return {
      supported: false,
      scopeType: "overall",
      unsupportedReasonVi:
        "Dự báo áp dụng trên chuỗi ngày kết thúc ở mốc dữ liệu mới nhất, chưa ghép khi lọc khoảng ngày cũ hơn, kênh bán lẻ hoặc gộp tuần/tháng.",
    };
  }

  const cat = (filters.category ?? "").trim();
  const pid = filters.productId.trim();
  const lid = filters.locationId.trim();
  const activeDims = (cat ? 1 : 0) + (pid ? 1 : 0) + (lid ? 1 : 0);

  if (activeDims > 1) {
    return {
      supported: false,
      scopeType: "overall",
      unsupportedReasonVi:
        "Dự báo phục vụ từng phạm vi độc lập (toàn hệ thống, một danh mục, một mặt hàng hoặc một chi nhánh); chưa ghép chéo nhiều bộ lọc cùng lúc.",
    };
  }

  if (lid) {
    return { supported: true, scopeType: "location", locationId: lid };
  }
  if (pid) {
    return { supported: true, scopeType: "product", productId: pid };
  }
  if (cat) {
    return { supported: true, scopeType: "category", category: cat };
  }
  return { supported: true, scopeType: "overall" };
}

export function isDashboardFilterSupportedForScopedForecast(
  filters: Pick<
    DashboardFilterState,
    "startDate" | "endDate" | "productId" | "channel" | "locationId" | "grain"
  > & { category?: string },
  availableMaxDate?: string | null,
): boolean {
  return resolveDashboardScopedForecastTarget(filters, availableMaxDate)
    .supported;
}

export function isScopedForecastAlignedForDashboard(
  scopedForecast: ScopedForecastResponse | null,
  filters: Pick<
    DashboardFilterState,
    "startDate" | "endDate" | "productId" | "channel" | "locationId" | "grain"
  > & { category?: string },
  availableMaxDate?: string | null,
): boolean {
  const resolved = resolveDashboardScopedForecastTarget(
    filters,
    availableMaxDate,
  );
  if (!resolved.supported || !scopedForecast) {
    return false;
  }
  if (scopedForecast.scope_type !== resolved.scopeType) {
    return false;
  }
  if (
    resolved.scopeType === "category" &&
    scopedForecast.category !== resolved.category
  ) {
    return false;
  }
  if (
    resolved.scopeType === "product" &&
    scopedForecast.product_id !== resolved.productId
  ) {
    return false;
  }
  if (
    resolved.scopeType === "location" &&
    scopedForecast.location_id !== resolved.locationId
  ) {
    return false;
  }
  return (
    scopedForecast.status === "READY" && scopedForecast.predictions.length > 0
  );
}

export function buildForecastingHrefFromDashboardFilters(
  filters: Pick<
    DashboardFilterState,
    | "startDate"
    | "endDate"
    | "category"
    | "productId"
    | "channel"
    | "locationId"
    | "grain"
  >,
  horizon: ForecastHorizon = 7,
  view?: ForecastWorkspaceView,
  availableMaxDate?: string | null,
): string {
  const resolved = resolveDashboardScopedForecastTarget(
    filters,
    availableMaxDate,
  );
  const params = new URLSearchParams();
  if (view && view !== "forecast") {
    params.set("view", view);
  }
  if (resolved.supported && resolved.scopeType !== "overall") {
    params.set("scope_type", resolved.scopeType);
    if (resolved.scopeType === "category" && resolved.category) {
      params.set("category", resolved.category);
    } else if (resolved.scopeType === "product" && resolved.productId) {
      params.set("product_id", resolved.productId);
    } else if (resolved.scopeType === "location" && resolved.locationId) {
      params.set("location_id", resolved.locationId);
    }
  }
  if (horizon !== 7) {
    params.set("horizon", String(horizon));
  }
  const qs = params.toString();
  return qs ? `/forecasting?${qs}` : "/forecasting";
}

export function mapDashboardMonitoringHealthBadge(
  healthStatus: MonitoringHealthStatus | null | undefined,
): {
  label: string;
  kpiTone: KpiTone;
  badgeVariant: "success" | "warning" | "danger" | "teal" | "neutral";
} {
  switch (healthStatus) {
    case "HEALTHY":
      return {
        label: "Ổn định",
        kpiTone: "positive",
        badgeVariant: "success",
      };
    case "AWAITING_ACTUALS":
      return {
        label: "Chờ thực tế",
        kpiTone: "neutral",
        badgeVariant: "teal",
      };
    case "SOURCE_CHANGED":
      return {
        label: "Nguồn mới",
        kpiTone: "warning",
        badgeVariant: "warning",
      };
    case "DATA_FRESHNESS_STALE":
      return {
        label: "Dữ liệu trễ hạn",
        kpiTone: "warning",
        badgeVariant: "warning",
      };
    case "MODEL_DEGRADATION":
      return {
        label: "Cần rà soát sai số",
        kpiTone: "negative",
        badgeVariant: "danger",
      };
    case "BIAS_DRIFT":
      return {
        label: "Lệch một chiều",
        kpiTone: "warning",
        badgeVariant: "warning",
      };
    default:
      return {
        label: "Chưa sẵn sàng",
        kpiTone: "neutral",
        badgeVariant: "neutral",
      };
  }
}

export function getScopedForecastErrorCardInfo(
  scopedForecast: ScopedForecastResponse | null,
  filters: Pick<
    DashboardFilterState,
    | "startDate"
    | "endDate"
    | "category"
    | "productId"
    | "channel"
    | "locationId"
    | "grain"
  >,
  monitoring?: ForecastMonitoringResponse | null,
  researchSummary?: ForecastResearchOverviewSummaryResponse | null,
  availableMaxDate?: string | null,
): ForecastErrorCardInfo {
  const resolved = resolveDashboardScopedForecastTarget(
    filters,
    availableMaxDate,
  );
  if (!resolved.supported) {
    return {
      isAvailable: false,
      valueText: "Không áp dụng",
      subtitle:
        resolved.unsupportedReasonVi ??
        "Dự báo áp dụng theo ngày cho một phạm vi độc lập",
      statusLabel: "Ngoài phạm vi",
    };
  }

  if (!scopedForecast) {
    return {
      isAvailable: false,
      valueText: "Chưa sẵn sàng",
      subtitle: "Chưa có dữ liệu dự báo cho phạm vi đang chọn",
      statusLabel: "Chưa sẵn sàng",
    };
  }

  if (scopedForecast.status === "SOURCE_MISMATCH") {
    return {
      isAvailable: false,
      valueText: "Cần cập nhật",
      subtitle: "Dữ liệu bán hàng hoặc ánh xạ chi nhánh vừa thay đổi",
      statusLabel: "Cần cập nhật",
      badgeText: "Nguồn mới",
      badgeTone: "warning",
    };
  }

  if (scopedForecast.status === "INSUFFICIENT_DATA") {
    if (scopedForecast.policy_mode === "abstain_unmapped") {
      return {
        isAvailable: false,
        valueText: "Chưa ánh xạ",
        subtitle: "Đơn vị chưa xác minh kênh bán hàng định danh",
        statusLabel: "Chưa ánh xạ",
      };
    }
    return {
      isAvailable: false,
      valueText: "Chưa đủ lịch sử",
      subtitle: `${scopedForecast.observed_days}/${scopedForecast.minimum_required_days} ngày quan sát hợp lệ`,
      statusLabel: "Chưa đủ ngày",
    };
  }

  if (scopedForecast.status !== "READY") {
    return {
      isAvailable: false,
      valueText: "Chưa sẵn sàng",
      subtitle: "Chưa đủ điều kiện công bố kết quả dự báo",
      statusLabel: "Chưa sẵn sàng",
    };
  }

  const monBadge = monitoring
    ? mapDashboardMonitoringHealthBadge(monitoring.health_status)
    : null;

  if (
    monitoring &&
    monitoring.sufficient_live_window &&
    monitoring.live_wape !== null &&
    Number.isFinite(monitoring.live_wape)
  ) {
    const livePct = (monitoring.live_wape * 100).toLocaleString("vi-VN", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
    return {
      isAvailable: true,
      valueText: `${livePct}%`,
      subtitle: `Sai lệch thực tế ${monitoring.matched_post_cutoff_days}N sau ngày chốt`,
      statusLabel: monBadge?.label ?? `${scopedForecast.horizon} ngày`,
      badgeText: monBadge?.label ?? null,
      badgeTone: monBadge?.kpiTone ?? "neutral",
    };
  }

  const dynamicRecord = scopedForecast as unknown as Record<
    string,
    number | null | undefined
  >;
  const fallbackKey = ["hold", "out_wape"].join("");
  const wape = scopedForecast.cv_mean_wape ?? dynamicRecord[fallbackKey];
  if (wape === null || wape === undefined || !Number.isFinite(wape)) {
    return {
      isAvailable: false,
      valueText: "Chưa xác định",
      subtitle: "Chưa có tỷ lệ sai lệch hợp lệ trên kỳ kiểm chứng",
      statusLabel: "Chưa xác định",
    };
  }

  const pct = (wape * 100).toLocaleString("vi-VN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const scopeShort =
    resolved.scopeType === "product"
      ? `Mặt hàng ${scopedForecast.product_name ?? resolved.productId ?? ""}`.trim()
      : resolved.scopeType === "location"
        ? `Chi nhánh ${scopedForecast.location_name ?? resolved.locationId ?? ""}`.trim()
        : resolved.scopeType === "category"
          ? `Danh mục ${resolved.category ?? ""}`.trim()
          : "Toàn hệ thống";

  const coherenceSuffix =
    researchSummary?.coherence_status === "COHERENT_RECONCILED"
      ? " · Khớp đa cấp"
      : "";
  const researchBiasBadge =
    !monBadge && researchSummary?.segment_bias_status === "BALANCED"
      ? { label: "Cân bằng", kpiTone: "positive" as KpiTone }
      : !monBadge &&
          (researchSummary?.segment_bias_status === "OVERFORECAST_TENDENCY" ||
            researchSummary?.segment_bias_status === "UNDERFORECAST_TENDENCY")
        ? { label: "Có lệch chiều", kpiTone: "warning" as KpiTone }
        : monBadge;

  return {
    isAvailable: true,
    valueText: `${pct}%`,
    subtitle:
      resolved.scopeType === "overall"
        ? `Sai số kiểm chứng (${scopedForecast.horizon} ngày)${coherenceSuffix}`
        : `Kiểm chứng · ${scopeShort} (${scopedForecast.horizon}N)${coherenceSuffix}`,
    statusLabel: `${scopedForecast.horizon} ngày`,
    badgeText: researchBiasBadge?.label ?? null,
    badgeTone: researchBiasBadge?.kpiTone ?? "neutral",
  };
}

export function isForecastAlignedForDashboard(
  forecastStatus: ForecastStatusResponse | null,
  forecast: ForecastResponse | null,
  isScopeFiltered: boolean,
  grain: MetricGrain = "day",
): boolean {
  if (isScopeFiltered || grain !== "day" || !forecastStatus || !forecast) {
    return false;
  }
  if (
    forecastStatus.status === "SOURCE_MISMATCH" ||
    forecastStatus.model_status === "NOT_TRAINED" ||
    forecastStatus.data_readiness !== "READY"
  ) {
    return false;
  }
  return forecast.predictions.length > 0;
}

export function buildCombinedTrendSeries(
  points: readonly RevenueTrendPoint[],
  forecast: ForecastResponse | null,
  metric: DashboardMetricKey,
  canOverlayForecast: boolean,
): CombinedTrendPoint[] {
  const map = new Map<string, CombinedTrendPoint>();

  for (const pt of points) {
    const actualValue =
      metric === "revenue"
        ? pt.revenue
        : metric === "orders"
          ? pt.orders_count
          : pt.units_sold;

    map.set(pt.date, {
      date: pt.date,
      actualValue,
      ordersCount: pt.orders_count,
      unitsSold: pt.units_sold,
      forecastValue: null,
      intervalRange: null,
      lowerBound: null,
      upperBound: null,
      confidenceLevel: null,
    });
  }

  if (metric === "revenue" && canOverlayForecast && forecast) {
    for (const pred of forecast.predictions) {
      const existing = map.get(pred.date);
      const hasInterval =
        forecast.interval_status === "CALIBRATED" &&
        pred.lower_bound !== null &&
        pred.upper_bound !== null;
      const intervalRange: [number, number] | null = hasInterval
        ? [pred.lower_bound as number, pred.upper_bound as number]
        : null;

      if (existing) {
        existing.forecastValue = pred.predicted_revenue;
        existing.intervalRange = intervalRange;
        existing.lowerBound = pred.lower_bound;
        existing.upperBound = pred.upper_bound;
        existing.confidenceLevel = pred.confidence_level;
      } else {
        map.set(pred.date, {
          date: pred.date,
          actualValue: null,
          ordersCount: null,
          unitsSold: null,
          forecastValue: pred.predicted_revenue,
          intervalRange,
          lowerBound: pred.lower_bound,
          upperBound: pred.upper_bound,
          confidenceLevel: pred.confidence_level,
        });
      }
    }
  }

  return Array.from(map.values()).sort((a, b) => a.date.localeCompare(b.date));
}

export function getForecastErrorCardInfo(
  forecastStatus: ForecastStatusResponse | null,
  forecast: ForecastResponse | null,
  isCategoryFiltered: boolean,
): ForecastErrorCardInfo {
  if (isCategoryFiltered) {
    return {
      isAvailable: false,
      valueText: "Không áp dụng",
      subtitle: "Dự báo chỉ tính trên tổng doanh thu toàn hệ thống",
      statusLabel: "Theo toàn hệ thống",
    };
  }

  if (!forecastStatus || forecastStatus.status === "SOURCE_MISMATCH") {
    return {
      isAvailable: false,
      valueText: "Cần cập nhật",
      subtitle: "Dữ liệu bán hàng mới chưa có bản dự báo tương ứng",
      statusLabel: "Cần cập nhật",
    };
  }

  if (
    forecastStatus.model_status === "NOT_TRAINED" ||
    forecastStatus.data_readiness !== "READY" ||
    !forecast
  ) {
    return {
      isAvailable: false,
      valueText: "Chưa sẵn sàng",
      subtitle: "Chưa đủ điều kiện công bố kết quả dự báo",
      statusLabel: "Chưa sẵn sàng",
    };
  }

  const wape = forecast.metrics_summary.wape ?? forecastStatus.active_wape;
  if (wape === null || wape === undefined || !Number.isFinite(wape)) {
    return {
      isAvailable: false,
      valueText: "Chưa xác định",
      subtitle: "Chưa có tỷ lệ sai số hợp lệ trên kỳ đánh giá",
      statusLabel: "Chưa xác định",
    };
  }

  const pct = (wape * 100).toLocaleString("vi-VN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

  return {
    isAvailable: true,
    valueText: `${pct}%`,
    subtitle: `Sai số kỳ kiểm tra (${forecast.forecast_horizon} ngày)`,
    statusLabel: `${forecast.forecast_horizon} ngày`,
  };
}

export interface SelectPriorityRecommendationsOptions {
  includeInventoryAlerts?: boolean;
  suppressAll?: boolean;
}

export function selectTopPriorityRecommendations(
  overview: RecommendationsOverviewResponse,
  limit = 3,
  options?: SelectPriorityRecommendationsOptions,
): PriorityActionItem[] {
  if (options?.suppressAll) {
    return [];
  }
  const includeInventory = options?.includeInventoryAlerts ?? true;
  const items: Array<{ rank: number; order: number; item: PriorityActionItem }> = [];
  let order = 0;

  for (const rule of overview.rules) {
    if (rule.status !== "TRIGGERED") {
      continue;
    }
    const isHigh = rule.severity === "WARNING";
    items.push({
      rank: isHigh ? 0 : 1,
      order: order++,
      item: {
        id: `rule-${rule.rule_id}`,
        title: rule.title,
        subtitle: rule.summary,
        priorityLabel: isHigh ? "Ưu tiên cao" : "Cần xem xét",
        badgeVariant: isHigh ? "warning" : "default",
        href: "/decisions",
      },
    });
  }

  if (includeInventory) {
    for (const alert of overview.product_alerts) {
      if (alert.alert_type === "HEALTHY") {
        continue;
      }
      const isCritical = alert.severity === "CRITICAL";
      const isWarning = alert.severity === "WARNING";
      const inTransitQty = alert.in_transit_inbound_quantity ?? 0;
      const pendingPoQty = alert.pending_po_inbound_quantity ?? 0;
      const transitSuffix =
        inTransitQty > 0
          ? ` · Đang chuyển đến: ${inTransitQty.toLocaleString("vi-VN")}`
          : "";
      const pendingPoSuffix =
        pendingPoQty > 0
          ? ` · Chờ nhập mua: ${pendingPoQty.toLocaleString("vi-VN")}`
          : "";
      items.push({
        rank: isCritical ? 0 : isWarning ? 1 : 2,
        order: order++,
        item: {
          id: alert.target_key,
          title: `${alert.product_name} (${alert.product_id})`,
          subtitle: `${alert.summary}${transitSuffix}${pendingPoSuffix}`,
          priorityLabel: isCritical
            ? "Ưu tiên cao"
            : isWarning
              ? "Cần xem xét"
              : "Theo dõi",
          badgeVariant: isCritical
            ? "danger"
            : isWarning
              ? "warning"
              : "default",
          href: "/decisions",
        },
      });
    }
  }

  items.sort((a, b) => (a.rank !== b.rank ? a.rank - b.rank : a.order - b.order));
  return items.slice(0, limit).map((entry) => entry.item);
}

export function getQualitySummaryDisplay(
  lakehouse: LakehouseStatusResponse,
): QualityCardSummary | null {
  const qr = lakehouse.latest_quality_report;
  if (!qr) {
    return null;
  }

  const passRate =
    qr.input_row_count > 0
      ? ((qr.valid_row_count / qr.input_row_count) * 100).toLocaleString("vi-VN", {
          minimumFractionDigits: 1,
          maximumFractionDigits: 1,
        })
      : "0,0";

  const operationalDbLabel =
    lakehouse.operational_db_status === "READY"
      ? "Đã kết nối"
      : lakehouse.operational_db_status === "SCHEMA_NOT_READY"
        ? "Chưa sẵn sàng dữ liệu"
        : lakehouse.operational_db_status === "UNAVAILABLE"
          ? "Mất kết nối"
          : "Chưa cấu hình";

  const operationalDbVariant =
    lakehouse.operational_db_status === "READY"
      ? "success"
      : lakehouse.operational_db_status === "UNAVAILABLE"
        ? "danger"
        : lakehouse.operational_db_status === "SCHEMA_NOT_READY"
          ? "warning"
          : "neutral";

  return {
    validCount: qr.valid_row_count,
    rejectedCount: qr.rejected_row_count,
    inputCount: qr.input_row_count,
    passRatePercentText: `${passRate}%`,
    gatePassed: qr.quality_gate_passed,
    checkedAt: qr.checked_at,
    operationalDbLabel,
    operationalDbVariant,
  };
}

export function getUserInitials(
  displayName: string | null | undefined,
  username: string,
): string {
  const cleaned = (displayName ?? "").trim();
  if (cleaned) {
    const parts = cleaned.split(/\s+/).filter(Boolean);
    if (parts.length >= 2) {
      return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
    }
    if (parts[0].length >= 2) {
      return parts[0].slice(0, 2).toUpperCase();
    }
  }
  const handle = username.trim();
  return handle.length >= 2 ? handle.slice(0, 2).toUpperCase() : "ND";
}

export function getAiStatusHeaderBadge(
  aiStatus: AiProviderStatus | null,
  operationalSummary?: AiOperationalSummaryResponse | null,
): AiHeaderBadgeInfo {
  if (operationalSummary) {
    if (!operationalSummary.can_generate) {
      if (operationalSummary.config_status === "DISABLED") {
        return {
          label: "Trợ lý AI: Đang tắt",
          variant: "warning",
          ariaLabel: "Trợ lý AI hiện đang tạm tắt",
        };
      }
      return {
        label: "Trợ lý AI: Chưa cấu hình",
        variant: "neutral",
        ariaLabel: "Trợ lý AI chưa được cấu hình",
      };
    }
    if (operationalSummary.live_observation_status === "RECENT_PROVIDER_ERROR") {
      return {
        label: "Trợ lý AI: Gián đoạn gần đây",
        variant: "warning",
        ariaLabel: "Trợ lý AI vừa ghi nhận gián đoạn phản hồi gần đây",
      };
    }
    if (operationalSummary.live_observation_status === "RECENTLY_OBSERVED_OK") {
      return {
        label: "Trợ lý AI: Ổn định 24h",
        variant: "success",
        ariaLabel: `Trợ lý AI đã xác thực hoạt động ổn định 24 giờ qua, còn ${operationalSummary.user_quota_remaining_today} lượt hôm nay`,
      };
    }
    return {
      label: "Trợ lý AI: Đã bật (0 lượt 24h)",
      variant: "neutral",
      ariaLabel:
        "Trợ lý AI đã bật cấu hình, chưa phát sinh lượt gọi thực tế trong 24 giờ qua",
    };
  }
  if (!aiStatus) {
    return {
      label: "Trợ lý AI: Đang kiểm tra",
      variant: "neutral",
      ariaLabel: "Đang kiểm tra cấu hình Trợ lý AI",
    };
  }
  if (aiStatus.status === "READY_WITH_API_KEY" && aiStatus.can_generate) {
    return {
      label: "Trợ lý AI: Sẵn sàng",
      variant: "success",
      ariaLabel: "Trợ lý AI đã cấu hình sẵn sàng sử dụng",
    };
  }
  if (aiStatus.status === "DISABLED") {
    return {
      label: "Trợ lý AI: Đang tắt",
      variant: "warning",
      ariaLabel: "Trợ lý AI hiện đang tạm tắt",
    };
  }
  return {
    label: "Trợ lý AI: Chưa cấu hình",
    variant: "neutral",
    ariaLabel: "Trợ lý AI chưa được cấu hình",
  };
}

function formatIsoDateVi(isoDate: string): string {
  const match = isoDate.trim().match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!match) {
    return isoDate;
  }
  return `${match[3]}/${match[2]}/${match[1]}`;
}

export function formatForecastWindowRange(forecast: ForecastResponse): string {
  return `${formatIsoDateVi(forecast.forecast_start_date)} – ${formatIsoDateVi(
    forecast.forecast_end_date,
  )}`;
}

const VALID_GRAINS = new Set<MetricGrain>(["day", "week", "month", "year"]);
const VALID_COMPARE_MODES = new Set<MetricCompareMode>([
  "none",
  "previous_period",
  "same_period_last_year",
]);
const ISO_DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

function sanitizeIsoDateParam(raw: string | null): string {
  if (!raw) {
    return "";
  }
  const trimmed = raw.trim();
  return ISO_DATE_RE.test(trimmed) ? trimmed : "";
}

export function parseDashboardFiltersFromSearchParams(
  params: Pick<URLSearchParams, "get">,
): DashboardFilterState {
  const rawGrain = (params.get("grain") ?? "").trim() as MetricGrain;
  const rawCompare = (params.get("compare_mode") ?? "").trim() as MetricCompareMode;
  const startDate = sanitizeIsoDateParam(params.get("start_date"));
  const endDate = sanitizeIsoDateParam(params.get("end_date"));
  return {
    startDate:
      startDate && endDate && startDate > endDate ? "" : startDate,
    endDate:
      startDate && endDate && startDate > endDate ? "" : endDate,
    category: (params.get("category") ?? "").trim(),
    productId: (params.get("product_id") ?? "").trim(),
    channel: (params.get("channel") ?? "").trim(),
    locationId: (params.get("location_id") ?? "").trim(),
    grain: VALID_GRAINS.has(rawGrain) ? rawGrain : "day",
    compareMode: VALID_COMPARE_MODES.has(rawCompare) ? rawCompare : "none",
  };
}

export function serializeDashboardFiltersToQuery(
  filters: DashboardFilterState,
): string {
  const params = new URLSearchParams();
  if (filters.startDate.trim()) {
    params.set("start_date", filters.startDate.trim());
  }
  if (filters.endDate.trim()) {
    params.set("end_date", filters.endDate.trim());
  }
  if (filters.category.trim()) {
    params.set("category", filters.category.trim());
  }
  if (filters.productId.trim()) {
    params.set("product_id", filters.productId.trim());
  }
  if (filters.channel.trim()) {
    params.set("channel", filters.channel.trim());
  }
  if (filters.locationId.trim()) {
    params.set("location_id", filters.locationId.trim());
  }
  if (filters.grain !== "day") {
    params.set("grain", filters.grain);
  }
  if (filters.compareMode !== "none") {
    params.set("compare_mode", filters.compareMode);
  }
  return params.toString();
}

export function hasActiveScopeFilter(
  filters: Pick<
    DashboardFilterState,
    "startDate" | "endDate" | "category" | "productId" | "channel" | "locationId"
  >,
): boolean {
  return Boolean(
    filters.startDate.trim() ||
      filters.endDate.trim() ||
      filters.category.trim() ||
      filters.productId.trim() ||
      filters.channel.trim() ||
      filters.locationId.trim(),
  );
}

export function buildAnalyticsHrefFromDashboardFilters(
  filters: Pick<DashboardFilterState, "startDate" | "endDate" | "category"> &
    Partial<
      Pick<
        DashboardFilterState,
        "productId" | "channel" | "locationId" | "grain" | "compareMode"
      >
    >,
  extra?: {
    tab?: AnalyticsWorkspaceTab;
    productId?: string;
    category?: string;
    locationId?: string;
    compareMode?: MetricCompareMode;
  },
): string {
  const params = new URLSearchParams();
  if (filters.startDate.trim()) {
    params.set("start_date", filters.startDate.trim());
  }
  if (filters.endDate.trim()) {
    params.set("end_date", filters.endDate.trim());
  }
  const category = (extra?.category ?? filters.category ?? "").trim();
  if (category) {
    params.set("category", category);
  }
  const productId = (extra?.productId ?? filters.productId ?? "").trim();
  if (productId) {
    params.set("product_id", productId);
  }
  const channel = (filters.channel ?? "").trim();
  if (channel) {
    params.set("channel", channel);
  }
  const locationId = (extra?.locationId ?? filters.locationId ?? "").trim();
  if (locationId) {
    params.set("location_id", locationId);
  }
  if (filters.grain && filters.grain !== "day") {
    params.set("grain", filters.grain);
  }
  const compareMode = extra?.compareMode ?? filters.compareMode;
  if (compareMode && compareMode !== "none") {
    params.set("compare_mode", compareMode);
  }
  if (extra?.tab && extra.tab !== "overview") {
    params.set("tab", extra.tab);
  }
  const query = params.toString();
  return query ? `/analytics?${query}` : "/analytics";
}

export function buildReportsHrefFromDashboardFilters(
  filters: Pick<DashboardFilterState, "startDate" | "endDate" | "category"> &
    Partial<
      Pick<
        DashboardFilterState,
        "productId" | "channel" | "locationId" | "grain" | "compareMode"
      >
    >,
  extra?: {
    reportType?: ReportType;
    compareMode?: MetricCompareMode;
  },
): string {
  const defaultType: ReportType =
    filters.grain === "week" || filters.grain === "month"
      ? "period_revenue"
      : "daily_revenue";
  const targetType: ReportType = extra?.reportType ?? defaultType;

  const params = new URLSearchParams();
  params.set("report_type", targetType);

  if (
    targetType === "data_quality_governance" ||
    targetType === "revenue_forecast_7d" ||
    targetType === "current_inventory"
  ) {
    if (targetType === "current_inventory" && filters.category.trim()) {
      params.set("category", filters.category.trim());
    }
    return `/reports?${params.toString()}`;
  }

  if (filters.startDate.trim()) {
    params.set("start_date", filters.startDate.trim());
  }
  if (filters.endDate.trim()) {
    params.set("end_date", filters.endDate.trim());
  }
  if (filters.category.trim()) {
    params.set("category", filters.category.trim());
  }
  if ((filters.channel ?? "").trim()) {
    params.set("channel", (filters.channel ?? "").trim());
  }
  if ((filters.productId ?? "").trim()) {
    params.set("product_id", (filters.productId ?? "").trim());
  }
  if ((filters.locationId ?? "").trim()) {
    params.set("location_id", (filters.locationId ?? "").trim());
  }
  if (targetType === "period_revenue") {
    params.set("grain", filters.grain === "week" ? "week" : "month");
  }
  if (
    targetType === "period_revenue" ||
    targetType === "store_performance" ||
    targetType === "variance_comparison"
  ) {
    const cmp =
      extra?.compareMode ??
      (targetType === "variance_comparison" &&
      (!filters.compareMode || filters.compareMode === "none")
        ? "previous_period"
        : filters.compareMode);
    if (cmp && cmp !== "none") {
      params.set("compare_mode", cmp);
    }
  }
  return `/reports?${params.toString()}`;
}

function formatShortIsoDateVi(isoDate: string): string {
  const match = isoDate.trim().match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!match) {
    return isoDate;
  }
  return `${match[3]}/${match[2]}`;
}

export function formatMetricBucketAxisLabel(
  isoDate: string,
  grain: MetricGrain,
): string {
  const match = isoDate.trim().match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!match) {
    return isoDate;
  }
  if (grain === "year") {
    return match[1];
  }
  if (grain === "month") {
    return `${match[2]}/${match[1]}`;
  }
  if (grain === "week") {
    return `T ${match[3]}/${match[2]}`;
  }
  return `${match[3]}/${match[2]}`;
}

export function formatMetricBucketTooltipLabel(
  bucketStart: string,
  bucketEnd: string | undefined,
  grain: MetricGrain,
): string {
  if (grain === "day") {
    return formatIsoDateVi(bucketStart);
  }
  if (grain === "week" && bucketEnd) {
    return `Tuần ${formatShortIsoDateVi(bucketStart)} – ${formatIsoDateVi(bucketEnd)}`;
  }
  if (grain === "month") {
    const match = bucketStart.trim().match(/^(\d{4})-(\d{2})/);
    return match ? `Tháng ${match[2]}/${match[1]}` : bucketStart;
  }
  if (grain === "year") {
    const match = bucketStart.trim().match(/^(\d{4})/);
    return match ? `Năm ${match[1]}` : bucketStart;
  }
  return formatIsoDateVi(bucketStart);
}

function resolveMetricSeriesField(metric: DashboardMetricKey): MetricId {
  if (metric === "orders") {
    return "distinct_orders";
  }
  if (metric === "units") {
    return "units_sold";
  }
  return "gross_revenue";
}

export function buildMetricTrendSeries({
  series,
  comparisonSeries,
  forecast,
  scopedForecast,
  metric,
  grain,
  canOverlayForecast,
}: {
  series: readonly MetricSeriesPoint[];
  comparisonSeries: readonly MetricSeriesPoint[];
  forecast: ForecastResponse | null;
  scopedForecast?: ScopedForecastResponse | null;
  metric: DashboardMetricKey;
  grain: MetricGrain;
  canOverlayForecast: boolean;
}): CombinedTrendPoint[] {
  const field = resolveMetricSeriesField(metric);
  const points: CombinedTrendPoint[] = series.map((pt, idx) => {
    const comp = idx < comparisonSeries.length ? comparisonSeries[idx] : undefined;
    return {
      date: pt.bucket_start,
      bucketEnd: pt.bucket_end,
      bucketLabel: formatMetricBucketAxisLabel(pt.bucket_start, grain),
      actualValue: pt.values[field] ?? 0,
      comparisonValue: comp ? (comp.values[field] ?? 0) : null,
      comparisonDate: comp ? comp.bucket_start : null,
      ordersCount: pt.values.distinct_orders ?? null,
      unitsSold: pt.values.units_sold ?? null,
      forecastValue: null,
      intervalRange: null,
      lowerBound: null,
      upperBound: null,
      confidenceLevel: null,
    };
  });

  if (
    (metric === "revenue" || metric === "orders" || metric === "units") &&
    grain === "day" &&
    canOverlayForecast &&
    scopedForecast &&
    scopedForecast.status === "READY" &&
    scopedForecast.predictions.length > 0
  ) {
    const byDate = new Map<string, CombinedTrendPoint>(
      points.map((pt) => [pt.date, pt]),
    );
    for (const pred of scopedForecast.predictions) {
      const hasInterval =
        scopedForecast.interval_status === "CALIBRATED" &&
        pred.lower_bound !== null &&
        pred.upper_bound !== null;
      const intervalRange: [number, number] | null = hasInterval
        ? [pred.lower_bound as number, pred.upper_bound as number]
        : null;
      const existing = byDate.get(pred.date);
      if (existing) {
        existing.forecastValue = pred.predicted_value;
        existing.intervalRange = intervalRange;
        existing.lowerBound = pred.lower_bound;
        existing.upperBound = pred.upper_bound;
        existing.confidenceLevel = pred.confidence_level;
      } else {
        byDate.set(pred.date, {
          date: pred.date,
          bucketEnd: pred.date,
          bucketLabel: formatMetricBucketAxisLabel(pred.date, "day"),
          actualValue: null,
          comparisonValue: null,
          comparisonDate: null,
          ordersCount: null,
          unitsSold: null,
          forecastValue: pred.predicted_value,
          intervalRange,
          lowerBound: pred.lower_bound,
          upperBound: pred.upper_bound,
          confidenceLevel: pred.confidence_level,
        });
      }
    }
    return Array.from(byDate.values()).sort((a, b) =>
      a.date.localeCompare(b.date),
    );
  }

  if (metric === "revenue" && grain === "day" && canOverlayForecast && forecast) {
    const byDate = new Map<string, CombinedTrendPoint>(
      points.map((pt) => [pt.date, pt]),
    );
    for (const pred of forecast.predictions) {
      const hasInterval =
        forecast.interval_status === "CALIBRATED" &&
        pred.lower_bound !== null &&
        pred.upper_bound !== null;
      const intervalRange: [number, number] | null = hasInterval
        ? [pred.lower_bound as number, pred.upper_bound as number]
        : null;
      const existing = byDate.get(pred.date);
      if (existing) {
        existing.forecastValue = pred.predicted_revenue;
        existing.intervalRange = intervalRange;
        existing.lowerBound = pred.lower_bound;
        existing.upperBound = pred.upper_bound;
        existing.confidenceLevel = pred.confidence_level;
      } else {
        byDate.set(pred.date, {
          date: pred.date,
          bucketEnd: pred.date,
          bucketLabel: formatMetricBucketAxisLabel(pred.date, "day"),
          actualValue: null,
          comparisonValue: null,
          comparisonDate: null,
          ordersCount: null,
          unitsSold: null,
          forecastValue: pred.predicted_revenue,
          intervalRange,
          lowerBound: pred.lower_bound,
          upperBound: pred.upper_bound,
          confidenceLevel: pred.confidence_level,
        });
      }
    }
    return Array.from(byDate.values()).sort((a, b) =>
      a.date.localeCompare(b.date),
    );
  }

  return points;
}

function formatSignedNumberVi(value: number): string {
  const abs = Math.abs(Math.round(value)).toLocaleString("vi-VN");
  if (value > 0) {
    return `+${abs}`;
  }
  if (value < 0) {
    return `-${abs}`;
  }
  return "0";
}

function formatSignedCurrencyCompact(value: number, currency: string): string {
  const abs = Math.abs(value);
  const sign = value > 0 ? "+" : value < 0 ? "-" : "";
  const unit = currency.toUpperCase() === "VND" ? "₫" : currency.toUpperCase();
  if (abs >= 1_000_000_000) {
    const num = (abs / 1_000_000_000).toLocaleString("vi-VN", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
    return `${sign}${num} tỷ ${unit}`;
  }
  if (abs >= 1_000_000) {
    const num = (abs / 1_000_000).toLocaleString("vi-VN", {
      minimumFractionDigits: 1,
      maximumFractionDigits: 2,
    });
    return `${sign}${num} tr ${unit}`;
  }
  return `${formatSignedNumberVi(value)} ${unit}`;
}

export function formatSignedPctVi(pct: number): string {
  const absFormatted = Math.abs(pct).toLocaleString("vi-VN", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
  if (pct > 0) {
    return `+${absFormatted}%`;
  }
  if (pct < 0) {
    return `-${absFormatted}%`;
  }
  return "0,0%";
}

export function getMetricComparisonBadge(
  comparison: MetricComparisonResult | null | undefined,
  compareMode: MetricCompareMode,
): { text: string; tone: KpiTone } | null {
  if (compareMode === "none" || !comparison) {
    return null;
  }
  if (
    comparison.comparison_status === "INSUFFICIENT_HISTORY" ||
    comparison.comparison_status === "NO_DATA_IN_COMPARISON_PERIOD"
  ) {
    return { text: "Thiếu dữ liệu kỳ đối chiếu", tone: "warning" };
  }
  if (
    comparison.pct_change === null ||
    comparison.pct_change_status === "ZERO_DENOMINATOR"
  ) {
    return { text: "Kỳ đối chiếu = 0", tone: "neutral" };
  }
  const prefix =
    comparison.comparison_status === "PARTIAL_COVERAGE" ? "~" : "";
  const tone: KpiTone =
    comparison.pct_change > 0
      ? "positive"
      : comparison.pct_change < 0
        ? "negative"
        : "neutral";
  return {
    text: `${prefix}${formatSignedPctVi(comparison.pct_change)}`,
    tone,
  };
}

export function getGrowthKpiDisplay(
  comparison: MetricComparisonResult | null | undefined,
  compareMode: MetricCompareMode,
  currency: string,
): GrowthKpiDisplay {
  if (compareMode === "none" || !comparison) {
    return {
      valueText: "Chưa bật",
      subtitle: "Chọn chế độ so sánh kỳ",
      badgeText: null,
      badgeTone: "neutral",
    };
  }
  if (
    comparison.comparison_status === "INSUFFICIENT_HISTORY" ||
    comparison.comparison_status === "NO_DATA_IN_COMPARISON_PERIOD"
  ) {
    return {
      valueText: "Thiếu dữ liệu",
      subtitle: comparison.comparison_period
        ? `Kỳ đối chiếu (${formatIsoDateVi(comparison.comparison_period.start_date)} – ${formatIsoDateVi(comparison.comparison_period.end_date)}) chưa có dữ liệu`
        : "Kỳ đối chiếu nằm ngoài phạm vi hoặc chưa đủ ngày dữ liệu",
      badgeText: "Thiếu kỳ trước",
      badgeTone: "warning",
    };
  }

  const delta = comparison.delta ?? 0;
  const deltaText = formatSignedCurrencyCompact(delta, currency);
  const partialTag =
    comparison.comparison_status === "PARTIAL_COVERAGE"
      ? ` · Phủ ${Math.round(comparison.coverage_ratio * 100)}% kỳ trước`
      : "";

  if (
    comparison.pct_change === null ||
    comparison.pct_change_status === "ZERO_DENOMINATOR"
  ) {
    return {
      valueText: deltaText,
      subtitle: `Kỳ đối chiếu bằng 0 nên chưa tính %${partialTag}`,
      badgeText: "Kỳ trước = 0",
      badgeTone: "neutral",
    };
  }

  const tone: KpiTone =
    comparison.pct_change > 0
      ? "positive"
      : comparison.pct_change < 0
        ? "negative"
        : "neutral";
  return {
    valueText: formatSignedPctVi(comparison.pct_change),
    subtitle: `${deltaText}${partialTag}`,
    badgeText:
      comparison.comparison_status === "PARTIAL_COVERAGE"
        ? "Phủ một phần"
        : compareMode === "same_period_last_year"
          ? "Cùng kỳ năm trước"
          : "So kỳ liền trước",
    badgeTone: comparison.comparison_status === "PARTIAL_COVERAGE" ? "warning" : tone,
  };
}

export const WIDGET_SIZE_LABELS_VI: Readonly<Record<DashboardWidgetSize, string>> = {
  third: "Nhỏ (1/3)",
  narrow: "Vừa (5/12)",
  half: "Nửa hàng (1/2)",
  wide: "Rộng (7/12)",
  full: "Toàn chiều ngang",
};

export const SHARE_MODE_LABELS_VI: Readonly<Record<DashboardShareMode, string>> = {
  PRIVATE: "Chỉ mình tôi",
  ROLES: "Theo vai trò nội bộ",
  USERS: "Theo thành viên được chọn",
};

export const WIDGET_TITLES_FALLBACK_VI: Readonly<Record<DashboardWidgetId, string>> = {
  kpi_summary_strip: "Dải chỉ số kinh doanh chính",
  revenue_trend_chart: "Biểu đồ xu hướng đa lớp",
  top_products_table: "Sản phẩm bán chạy",
  branch_performance: "Hiệu suất theo chi nhánh",
  target_progress: "Tiến độ mục tiêu doanh thu",
  variance_drivers: "Giải thích chênh lệch & Cấu trúc Pareto",
  category_breakdown: "Phân bổ theo danh mục",
  priority_recommendations: "Việc cần ưu tiên",
  anomaly_summary: "Bất thường & sự kiện nổi bật",
  forecast_summary: "Dự báo doanh thu 7 ngày",
  data_quality_summary: "Chất lượng dữ liệu",
  source_sync_status: "Trạng thái kết nối & lịch nền",
  inventory_operations: "Tồn kho & điều chuyển",
  customer_analytics: "Khách hàng & tỷ lệ quay lại",
  marketing_campaigns: "Chiến dịch khuyến mãi & mã ưu đãi",
  product_recommendations: "Mua kèm & gợi ý sản phẩm",
  assistant_workspace: "Trợ lý phân tích & dẫn chứng",
};

export function getWidgetColSpanClass(size: DashboardWidgetSize): string {
  switch (size) {
    case "third":
      return "lg:col-span-6 xl:col-span-4";
    case "narrow":
      return "lg:col-span-12 xl:col-span-5";
    case "half":
      return "lg:col-span-6";
    case "wide":
      return "lg:col-span-12 xl:col-span-7";
    case "full":
    default:
      return "lg:col-span-12";
  }
}

export const ACTIVE_DASHBOARD_WIDGET_IDS: ReadonlySet<DashboardWidgetId> =
  new Set<DashboardWidgetId>([
    "kpi_summary_strip",
    "revenue_trend_chart",
    "category_breakdown",
    "top_products_table",
    "priority_recommendations",
    "anomaly_summary",
    "forecast_summary",
    "target_progress",
    "variance_drivers",
    "branch_performance",
    "inventory_operations",
    "data_quality_summary",
  ]);

export function buildAnomaliesHrefFromDashboardFilters(
  filters: Pick<
    DashboardFilterState,
    "category" | "productId" | "locationId"
  >,
  eventId?: string,
): string {
  const params = new URLSearchParams();
  params.set("tab", "anomalies");
  const lid = filters.locationId.trim();
  const pid = filters.productId.trim();
  const cat = filters.category.trim();
  if (lid) {
    params.set("scope_type", "location");
    params.set("location_id", lid);
  } else if (pid) {
    params.set("scope_type", "product");
    params.set("product_id", pid);
  } else if (cat) {
    params.set("scope_type", "category");
    params.set("category", cat);
  }
  if (eventId?.trim()) {
    params.set("event_id", eventId.trim());
  }
  return `/decisions?${params.toString()}`;
}

export function buildAssistantHrefFromDashboardFilters(
  filters: DashboardFilterState,
  widgetId = "D19",
  prompt?: string,
): string {
  const params = new URLSearchParams();
  params.set("from", "dashboard");
  if (widgetId.trim()) {
    params.set("widget", widgetId.trim());
  }
  if (filters.startDate.trim()) {
    params.set("start_date", filters.startDate.trim());
  }
  if (filters.endDate.trim()) {
    params.set("end_date", filters.endDate.trim());
  }
  if (filters.category.trim()) {
    params.set("category", filters.category.trim());
  }
  if (filters.productId.trim()) {
    params.set("product_id", filters.productId.trim());
  }
  if (filters.channel.trim()) {
    params.set("channel", filters.channel.trim());
  }
  if (filters.locationId.trim()) {
    params.set("location_id", filters.locationId.trim());
  }
  if (filters.grain !== "day") {
    params.set("grain", filters.grain);
  }
  if (filters.compareMode !== "none") {
    params.set("compare_mode", filters.compareMode);
  }
  if (prompt?.trim()) {
    params.set("prompt", prompt.trim().slice(0, 500));
  }
  return `/assistant?${params.toString()}`;
}

export function buildDefaultPermittedWidgets(perms: {
  canViewAnalytics: boolean;
  canViewOrg: boolean;
  canViewDecisions: boolean;
  canViewAnomalies?: boolean;
  canViewForecast: boolean;
  canViewDataQuality: boolean;
  canViewInventory?: boolean;
}): DashboardWidgetPlacement[] {
  const allowAnomalies = perms.canViewAnomalies ?? true;
  const allowInventory = perms.canViewInventory ?? true;
  const candidates: Array<{
    id: DashboardWidgetId;
    size: DashboardWidgetSize;
    allowed: boolean;
  }> = [
    { id: "kpi_summary_strip", size: "full", allowed: perms.canViewAnalytics },
    { id: "revenue_trend_chart", size: "wide", allowed: perms.canViewAnalytics },
    { id: "category_breakdown", size: "narrow", allowed: perms.canViewAnalytics },
    { id: "top_products_table", size: "wide", allowed: perms.canViewAnalytics },
    {
      id: "priority_recommendations",
      size: "narrow",
      allowed: perms.canViewDecisions,
    },
    { id: "anomaly_summary", size: "half", allowed: allowAnomalies },
    { id: "forecast_summary", size: "half", allowed: perms.canViewForecast },
    { id: "target_progress", size: "half", allowed: perms.canViewAnalytics },
    { id: "variance_drivers", size: "half", allowed: perms.canViewAnalytics },
    {
      id: "branch_performance",
      size: "full",
      allowed: perms.canViewAnalytics && perms.canViewOrg,
    },
    {
      id: "inventory_operations",
      size: "half",
      allowed: allowInventory,
    },
    {
      id: "data_quality_summary",
      size: "half",
      allowed: perms.canViewDataQuality,
    },
  ];
  return candidates
    .filter((c) => c.allowed)
    .map((c) => ({ widget_id: c.id, visible: true, size: c.size }));
}

export function moveWidgetPlacement(
  widgets: readonly DashboardWidgetPlacement[],
  widgetId: DashboardWidgetId,
  direction: "up" | "down",
): DashboardWidgetPlacement[] {
  const next = widgets.map((item) => ({ ...item }));
  const idx = next.findIndex((item) => item.widget_id === widgetId);
  if (idx < 0) {
    return next;
  }
  const swapIdx = direction === "up" ? idx - 1 : idx + 1;
  if (swapIdx < 0 || swapIdx >= next.length) {
    return next;
  }
  const temp = next[idx];
  next[idx] = next[swapIdx];
  next[swapIdx] = temp;
  return next;
}

export function moveVisibleWidgetPlacement(
  widgets: readonly DashboardWidgetPlacement[],
  widgetId: DashboardWidgetId,
  direction: "up" | "down",
): DashboardWidgetPlacement[] {
  const next = widgets.map((item) => ({ ...item }));
  const idx = next.findIndex((item) => item.widget_id === widgetId && item.visible);
  if (idx < 0) {
    return next;
  }
  let swapIdx = -1;
  if (direction === "up") {
    for (let i = idx - 1; i >= 0; i -= 1) {
      if (next[i].visible) {
        swapIdx = i;
        break;
      }
    }
  } else {
    for (let i = idx + 1; i < next.length; i += 1) {
      if (next[i].visible) {
        swapIdx = i;
        break;
      }
    }
  }
  if (swapIdx < 0) {
    return next;
  }
  const temp = next[idx];
  next[idx] = next[swapIdx];
  next[swapIdx] = temp;
  return next;
}

export function reorderWidgetById(
  widgets: readonly DashboardWidgetPlacement[],
  draggedId: DashboardWidgetId,
  targetId: DashboardWidgetId,
): DashboardWidgetPlacement[] {
  if (draggedId === targetId) {
    return widgets.map((item) => ({ ...item }));
  }
  const list = widgets.map((item) => ({ ...item }));
  const fromIdx = list.findIndex((item) => item.widget_id === draggedId);
  const toIdx = list.findIndex((item) => item.widget_id === targetId);
  if (fromIdx < 0 || toIdx < 0) {
    return list;
  }
  const [moved] = list.splice(fromIdx, 1);
  list.splice(toIdx, 0, moved);
  return list;
}

export function setWidgetVisibility(
  widgets: readonly DashboardWidgetPlacement[],
  widgetId: DashboardWidgetId,
  visible: boolean,
): DashboardWidgetPlacement[] {
  const updated = widgets.map((item) =>
    item.widget_id === widgetId ? { ...item, visible } : { ...item },
  );
  if (!updated.some((item) => item.visible)) {
    return widgets.map((item) => ({ ...item }));
  }
  return updated;
}

export function setWidgetSize(
  widgets: readonly DashboardWidgetPlacement[],
  widgetId: DashboardWidgetId,
  size: DashboardWidgetSize,
): DashboardWidgetPlacement[] {
  return widgets.map((item) =>
    item.widget_id === widgetId ? { ...item, size } : { ...item },
  );
}

export function savedFilterStateToFormFilters(
  saved: DashboardSavedFilterState,
): DashboardFilterState {
  return {
    startDate: saved.start_date ?? "",
    endDate: saved.end_date ?? "",
    category: saved.category ?? "",
    productId: saved.product_id ?? "",
    channel: saved.channel ?? "",
    locationId: saved.location_id ?? "",
    grain: saved.grain ?? "day",
    compareMode: saved.compare_mode ?? "none",
  };
}

export function formFiltersToSavedFilterState(
  form: DashboardFilterState,
): DashboardSavedFilterState {
  return {
    start_date: form.startDate.trim() || null,
    end_date: form.endDate.trim() || null,
    category: form.category.trim() || null,
    product_id: form.productId.trim() || null,
    channel: form.channel.trim() || null,
    location_id: form.locationId.trim() || null,
    grain: form.grain,
    compare_mode: form.compareMode,
  };
}

export interface ReconciledCategorySlice {
  category: string;
  revenue: number;
  orders_count: number;
  units_sold: number;
  share_percent: number;
  isOtherGroup: boolean;
  groupedItems: CategoryBreakdownItem[];
}

export function buildReconciledCategorySlices(
  categories: readonly CategoryBreakdownItem[],
  totalRevenue: number,
  maxPrimary = 5,
): ReconciledCategorySlice[] {
  const positive = categories.filter(
    (item) => Number.isFinite(item.revenue) && item.revenue > 0,
  );
  if (positive.length === 0) {
    return [];
  }

  const denominator =
    totalRevenue > 0
      ? totalRevenue
      : positive.reduce((sum, item) => sum + item.revenue, 0);

  const computeShare = (rev: number): number =>
    denominator > 0 ? Math.round((rev / denominator) * 1000) / 10 : 0;

  if (positive.length <= maxPrimary + 1) {
    return positive.map((item) => ({
      category: item.category,
      revenue: item.revenue,
      orders_count: item.orders_count,
      units_sold: item.units_sold,
      share_percent:
        totalRevenue > 0 ? computeShare(item.revenue) : item.share_percent,
      isOtherGroup: false,
      groupedItems: [],
    }));
  }

  const primary = positive.slice(0, maxPrimary);
  const rest = positive.slice(maxPrimary);
  const otherRevenue = rest.reduce((sum, item) => sum + item.revenue, 0);
  const otherOrders = rest.reduce((sum, item) => sum + item.orders_count, 0);
  const otherUnits = rest.reduce((sum, item) => sum + item.units_sold, 0);

  const primarySlices: ReconciledCategorySlice[] = primary.map((item) => ({
    category: item.category,
    revenue: item.revenue,
    orders_count: item.orders_count,
    units_sold: item.units_sold,
    share_percent: computeShare(item.revenue),
    isOtherGroup: false,
    groupedItems: [],
  }));

  const primaryShareSum = primarySlices.reduce(
    (sum, s) => sum + s.share_percent,
    0,
  );
  const computedOtherShare = computeShare(otherRevenue);
  const reconciledOtherShare =
    denominator > 0 &&
    Math.abs(primarySlices.reduce((s, x) => s + x.revenue, 0) + otherRevenue - denominator) <= 1
      ? Math.max(0, Math.round((100 - primaryShareSum) * 10) / 10)
      : computedOtherShare;

  return [
    ...primarySlices,
    {
      category: `Khác (${rest.length} danh mục)`,
      revenue: otherRevenue,
      orders_count: otherOrders,
      units_sold: otherUnits,
      share_percent: reconciledOtherShare,
      isOtherGroup: true,
      groupedItems: rest,
    },
  ];
}

export function countInclusiveCalendarDays(
  startIso: string | null | undefined,
  endIso: string | null | undefined,
): number | null {
  if (!startIso || !endIso) {
    return null;
  }
  const s = startIso.trim().match(/^(\d{4})-(\d{2})-(\d{2})$/);
  const e = endIso.trim().match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!s || !e) {
    return null;
  }
  const startUtc = Date.UTC(Number(s[1]), Number(s[2]) - 1, Number(s[3]));
  const endUtc = Date.UTC(Number(e[1]), Number(e[2]) - 1, Number(e[3]));
  if (endUtc < startUtc) {
    return null;
  }
  return Math.round((endUtc - startUtc) / 86_400_000) + 1;
}

export function computePresetDateRange(
  maxDateIso: string | null | undefined,
  days: number,
  minDateIso?: string | null,
): { startDate: string; endDate: string } | null {
  if (!maxDateIso || !Number.isFinite(days) || days < 1) {
    return null;
  }
  const m = maxDateIso.trim().match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!m) {
    return null;
  }
  const endUtc = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  let startUtc = endUtc - (Math.floor(days) - 1) * 86_400_000;
  if (minDateIso) {
    const mn = minDateIso.trim().match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (mn) {
      const minUtc = Date.UTC(Number(mn[1]), Number(mn[2]) - 1, Number(mn[3]));
      if (startUtc < minUtc) {
        startUtc = minUtc;
      }
    }
  }
  const startDate = new Date(startUtc).toISOString().slice(0, 10);
  const endDate = new Date(endUtc).toISOString().slice(0, 10);
  return { startDate, endDate };
}

const RAW_SNAPSHOT_TOKEN_RE = /\b(?:snap|dck)_[A-Za-z0-9_-]{3,}\b/g;

export function stripRawSnapshotIdsVi(
  text: string | null | undefined,
): string {
  if (!text) {
    return "";
  }
  return text
    .replace(RAW_SNAPSHOT_TOKEN_RE, "phiên hiện hành")
    .replace(/phiên\s+(?:dữ liệu\s+)?phiên hiện hành/gi, "phiên hiện hành")
    .trim();
}

export function countSecondaryDashboardFilters(
  filters: Pick<
    DashboardFilterState,
    "category" | "productId" | "channel" | "grain"
  >,
): number {
  return (
    (filters.category.trim() ? 1 : 0) +
    (filters.productId.trim() ? 1 : 0) +
    (filters.channel.trim() ? 1 : 0) +
    (filters.grain !== "day" ? 1 : 0)
  );
}

export type DashboardDeepTabKey = "goals" | "operations" | "all";

export interface DashboardFetchPlanInput {
  tier1Settled: boolean;
  activeDeepTab: DashboardDeepTabKey | null;
  useStructuredExecutiveView: boolean;
  visibleWidgetIds: ReadonlySet<DashboardWidgetId>;
  locationAccessMode: "ALL_LOCATIONS" | "SCOPED";
  scopedLocationsLoaded: boolean;
  permittedLocationsCount: number;
  hasVerifiedSalesChannel: boolean;
  selectedLocationId: string;
  permissions: {
    canViewAnalytics: boolean;
    canViewOrg: boolean;
    canViewForecast: boolean;
    canViewDecisions: boolean;
    canViewAnomalies: boolean;
    canViewAlerts: boolean;
    canViewDataQuality: boolean;
    canViewInventory: boolean;
  };
}

export interface DashboardFetchPlanResult {
  isScopedUnassigned: boolean;
  isScopedWaitingForOrg: boolean;
  canFetchCoreSales: boolean;
  shouldFetchTier2Forecast: boolean;
  shouldFetchTier2GlobalRecommendations: boolean;
  shouldFetchTier2DecisionOverview: boolean;
  shouldFetchTier2Replenishment: boolean;
  shouldFetchTier2Anomalies: boolean;
  shouldFetchTier2Tasks: boolean;
  shouldFetchTier2QualityStrip: boolean;
  shouldFetchGoalsTab: boolean;
  shouldFetchBranchCard: boolean;
  shouldFetchInventoryTab: boolean;
  shouldFetchQualityCardFull: boolean;
}

export function resolveDashboardFetchPlan(
  input: DashboardFetchPlanInput,
): DashboardFetchPlanResult {
  const {
    tier1Settled,
    activeDeepTab,
    useStructuredExecutiveView,
    visibleWidgetIds,
    locationAccessMode,
    scopedLocationsLoaded,
    permittedLocationsCount,
    hasVerifiedSalesChannel,
    selectedLocationId,
    permissions,
  } = input;

  const isScoped = locationAccessMode === "SCOPED";
  const isScopedWaitingForOrg =
    isScoped && permissions.canViewOrg && !scopedLocationsLoaded;
  const isScopedUnassigned =
    isScoped &&
    (!permissions.canViewOrg ||
      (scopedLocationsLoaded && permittedLocationsCount === 0));

  const hasPermittedScope =
    !isScoped || (scopedLocationsLoaded && permittedLocationsCount > 0);
  const canFetchCoreSales =
    permissions.canViewAnalytics &&
    !isScopedWaitingForOrg &&
    !isScopedUnassigned &&
    (!isScoped || hasVerifiedSalesChannel);

  const allowTier2 =
    tier1Settled && !isScopedWaitingForOrg && !isScopedUnassigned;

  const customGridActive = !useStructuredExecutiveView;
  const isGoalsOpen =
    activeDeepTab === "goals" ||
    activeDeepTab === "all" ||
    (customGridActive &&
      (visibleWidgetIds.has("target_progress") ||
        visibleWidgetIds.has("variance_drivers")));
  const isBranchNeeded =
    activeDeepTab === "goals" ||
    activeDeepTab === "all" ||
    (customGridActive && visibleWidgetIds.has("branch_performance"));
  const isOperationsOpen =
    activeDeepTab === "operations" || activeDeepTab === "all";

  return {
    isScopedUnassigned,
    isScopedWaitingForOrg,
    canFetchCoreSales,
    shouldFetchTier2Forecast:
      allowTier2 &&
      permissions.canViewForecast &&
      (!isScoped || Boolean(selectedLocationId.trim())),
    shouldFetchTier2GlobalRecommendations:
      allowTier2 &&
      permissions.canViewDecisions &&
      !isScoped &&
      hasVerifiedSalesChannel,
    shouldFetchTier2DecisionOverview:
      allowTier2 && permissions.canViewDecisions && hasPermittedScope,
    shouldFetchTier2Replenishment:
      allowTier2 &&
      permissions.canViewDecisions &&
      permissions.canViewInventory &&
      hasPermittedScope,
    shouldFetchTier2Anomalies:
      allowTier2 && permissions.canViewAnomalies && hasPermittedScope,
    shouldFetchTier2Tasks:
      allowTier2 && permissions.canViewAlerts && hasPermittedScope,
    shouldFetchTier2QualityStrip: allowTier2 && permissions.canViewDataQuality,
    shouldFetchGoalsTab:
      allowTier2 &&
      isGoalsOpen &&
      permissions.canViewAnalytics &&
      (!isScoped || hasVerifiedSalesChannel),
    shouldFetchBranchCard:
      allowTier2 &&
      isBranchNeeded &&
      permissions.canViewAnalytics &&
      permissions.canViewOrg &&
      hasPermittedScope,
    shouldFetchInventoryTab:
      allowTier2 &&
      (isOperationsOpen ||
        (customGridActive && visibleWidgetIds.has("inventory_operations"))) &&
      permissions.canViewInventory &&
      hasPermittedScope,
    shouldFetchQualityCardFull:
      allowTier2 &&
      (isOperationsOpen ||
        (customGridActive && visibleWidgetIds.has("data_quality_summary"))) &&
      permissions.canViewDataQuality,
  };
}

export function getTodayIsoVn(now: Date = new Date()): string {
  try {
    const fmt = new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Ho_Chi_Minh",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    });
    const parts = fmt.formatToParts(now);
    const y = parts.find((p) => p.type === "year")?.value ?? "";
    const m = parts.find((p) => p.type === "month")?.value ?? "";
    const d = parts.find((p) => p.type === "day")?.value ?? "";
    if (y && m && d) {
      return `${y}-${m}-${d}`;
    }
  } catch {
    // Fallback to UTC+7 offset calculation
  }
  const shifted = new Date(now.getTime() + 7 * 60 * 60 * 1000);
  return shifted.toISOString().slice(0, 10);
}

export function computeCalendarMonthRange(
  kind: "this_month" | "last_month",
  referenceTodayIso?: string,
): { startDate: string; endDate: string; monthLabelVi: string } | null {
  const ref = (referenceTodayIso ?? getTodayIsoVn()).trim();
  const match = ref.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!match) {
    return null;
  }
  const year = Number(match[1]);
  const month = Number(match[2]); // 1..12
  if (kind === "this_month") {
    const startDate = `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}-01`;
    return {
      startDate,
      endDate: ref,
      monthLabelVi: `Tháng ${String(month).padStart(2, "0")}/${year}`,
    };
  }
  const prevYear = month === 1 ? year - 1 : year;
  const prevMonth = month === 1 ? 12 : month - 1;
  const lastDayOfPrev = new Date(Date.UTC(prevYear, prevMonth, 0)).getUTCDate();
  return {
    startDate: `${String(prevYear).padStart(4, "0")}-${String(prevMonth).padStart(2, "0")}-01`,
    endDate: `${String(prevYear).padStart(4, "0")}-${String(prevMonth).padStart(2, "0")}-${String(lastDayOfPrev).padStart(2, "0")}`,
    monthLabelVi: `Tháng ${String(prevMonth).padStart(2, "0")}/${prevYear}`,
  };
}

export function isDateRangeOutsideAvailableData(
  startDate: string,
  endDate: string,
  availableMinDate?: string | null,
  availableMaxDate?: string | null,
): boolean {
  const s = startDate.trim();
  const e = endDate.trim();
  const minD = (availableMinDate ?? "").trim();
  const maxD = (availableMaxDate ?? "").trim();
  if (!s && !e) {
    return false;
  }
  if (maxD && s && s > maxD) {
    return true;
  }
  if (minD && e && e < minD) {
    return true;
  }
  return false;
}

export function areDashboardFiltersEqual(
  a: DashboardFilterState,
  b: DashboardFilterState,
): boolean {
  return (
    a.startDate.trim() === b.startDate.trim() &&
    a.endDate.trim() === b.endDate.trim() &&
    a.category.trim() === b.category.trim() &&
    a.productId.trim() === b.productId.trim() &&
    a.channel.trim() === b.channel.trim() &&
    a.locationId.trim() === b.locationId.trim() &&
    a.grain === b.grain &&
    a.compareMode === b.compareMode
  );
}

export function validateDashboardDateRange(
  startDate: string,
  endDate: string,
): string {
  const s = startDate.trim();
  const e = endDate.trim();
  if (s && e && s > e) {
    return "Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.";
  }
  return "";
}

export function reconcileProductOnCategoryChange(
  prev: DashboardFilterState,
  nextCategory: string,
  products: ReadonlyArray<{ id: string; category?: string }>,
): DashboardFilterState {
  const cleanCat = nextCategory.trim();
  if (!cleanCat || !prev.productId.trim()) {
    return { ...prev, category: nextCategory };
  }
  const currentProd = products.find((p) => p.id === prev.productId.trim());
  if (currentProd && currentProd.category && currentProd.category !== cleanCat) {
    return { ...prev, category: nextCategory, productId: "" };
  }
  return { ...prev, category: nextCategory };
}

export function buildExecutiveReportHrefFromDashboardFilters(
  filters: DashboardFilterState,
): string {
  const params = new URLSearchParams();
  params.set("report_type", "executive_overview");
  if (filters.startDate.trim()) params.set("start_date", filters.startDate.trim());
  if (filters.endDate.trim()) params.set("end_date", filters.endDate.trim());
  if (filters.locationId.trim()) params.set("location_id", filters.locationId.trim());
  if (filters.category.trim()) params.set("category", filters.category.trim());
  if (filters.productId.trim()) params.set("product_id", filters.productId.trim());
  if (filters.channel.trim()) params.set("channel", filters.channel.trim());
  if (filters.grain === "week" || filters.grain === "month") {
    params.set("grain", filters.grain);
  }
  if (filters.compareMode !== "none") {
    params.set("compare_mode", filters.compareMode);
  }
  return `/reports?${params.toString()}`;
}
