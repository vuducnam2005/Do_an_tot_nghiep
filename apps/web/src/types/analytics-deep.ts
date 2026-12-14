import type { DataMode, DateRange } from "@/types/dashboard";
import type { MetricCompareMode, MetricGrain } from "@/types/metrics";

export type AbcClass = "A" | "B" | "C";
export type XyzClass = "X" | "Y" | "Z" | "INSUFFICIENT_WINDOW";
export type AssortmentSignal =
  | "CORE_DRIVER"
  | "STEADY_CONTRIBUTOR"
  | "INTERMITTENT_DEMAND"
  | "SLOW_MOVING_REVIEW"
  | "ZERO_SALES_IN_SCOPE";

export type BucketCompletenessStatus = "COMPLETE_BUCKET" | "PARTIAL_BUCKET";
export type BucketComparisonStatus =
  | "NOT_REQUESTED"
  | "COMPARABLE"
  | "INCOMPLETE_CURRENT_BUCKET"
  | "PARTIAL_COMPARISON_BUCKET"
  | "ZERO_DENOMINATOR"
  | "NO_COMPARISON_DATA";

export type TargetPeriodType = "MONTH" | "QUARTER" | "YEAR" | "CUSTOM";
export type TargetRecordStatus = "ACTIVE" | "ARCHIVED";
export type TargetPacingStatus =
  | "ACHIEVED"
  | "ON_TRACK"
  | "SLIGHTLY_BEHIND"
  | "AT_RISK"
  | "NOT_STARTED"
  | "UNMAPPED_LOCATION";

export type AnalyticsWorkspaceTab =
  | "advisor"
  | "health"
  | "overview"
  | "abc_xyz"
  | "decomposition"
  | "seasonality"
  | "targets";

export interface DeepAnalyticsFiltersEcho {
  start_date: string | null;
  end_date: string | null;
  category: string | null;
  product_id: string | null;
  channel: string | null;
  location_id: string | null;
  grain: MetricGrain;
  compare_mode: MetricCompareMode;
}

export interface AbcXyzThresholds {
  policy_version: "abc-xyz-v1.0";
  abc_a_cumulative_pct: number;
  abc_b_cumulative_pct: number;
  xyz_min_calendar_days: number;
  xyz_x_max_cv: number;
  xyz_x_min_active_day_ratio: number;
  xyz_y_max_cv: number;
  sales_absence_caveat: string;
}

export interface GrainBucketPoint {
  bucket_start: string;
  bucket_end: string;
  label: string;
  expected_calendar_days: number;
  in_scope_days: number;
  observed_sales_days: number;
  completeness_status: BucketCompletenessStatus;
  revenue: number;
  orders_count: number;
  units_sold: number;
  average_order_value: number | null;
  comparison_revenue: number | null;
  comparison_orders_count: number | null;
  comparison_units_sold: number | null;
  comparison_delta_vnd: number | null;
  comparison_pct_change: number | null;
  bucket_comparison_status: BucketComparisonStatus;
}

export interface DimensionPerformanceItem {
  dimension_key: string;
  display_name: string;
  secondary_code: string | null;
  revenue: number;
  units_sold: number;
  orders_count: number;
  share_pct: number;
  previous_revenue: number | null;
  delta_revenue_vnd: number | null;
  pct_change: number | null;
  contribution_to_total_change_pct: number | null;
  drilldown_sales_query: Record<string, string>;
}

export interface ProductAbcXyzItem {
  rank: number;
  product_id: string;
  product_name: string;
  category: string;
  revenue: number;
  units_sold: number;
  orders_count: number;
  realized_avg_price_vnd: number;
  share_pct: number;
  cumulative_share_pct: number;
  abc_class: AbcClass;
  xyz_class: XyzClass;
  combined_class: string;
  cv_daily_units: number | null;
  active_sales_days: number;
  calendar_days_in_window: number;
  daily_velocity_units: number;
  current_on_hand_units: number | null;
  assortment_signal: AssortmentSignal;
  signal_label_vi: string;
  previous_revenue: number | null;
  delta_revenue_vnd: number | null;
  drilldown_sales_query: Record<string, string>;
}

export interface ParetoSummary {
  thresholds: AbcXyzThresholds;
  total_products_in_scope: number;
  class_a_count: number;
  class_a_revenue_vnd: number;
  class_a_revenue_share_pct: number;
  class_b_count: number;
  class_b_revenue_vnd: number;
  class_b_revenue_share_pct: number;
  class_c_count: number;
  class_c_revenue_vnd: number;
  class_c_revenue_share_pct: number;
  slow_moving_review_count: number;
  items: ProductAbcXyzItem[];
}

export interface WaterfallStepItem {
  step_id: string;
  label: string;
  step_type:
    | "START_TOTAL"
    | "POSITIVE_DRIVER"
    | "NEGATIVE_DRIVER"
    | "NEUTRAL_DRIVER"
    | "END_TOTAL";
  amount_vnd: number;
  running_total_vnd: number;
  share_of_change_pct: number | null;
}

export interface VarianceDecompositionSummary {
  status:
    | "NOT_REQUESTED"
    | "COMPUTED"
    | "PARTIAL_COMPARISON_WARNING"
    | "INSUFFICIENT_HISTORY";
  interpretation_type: "ARITHMETIC_ACCOUNTING_BRIDGE";
  non_causal_disclaimer: string;
  compare_mode: MetricCompareMode;
  current_period: DateRange | null;
  comparison_period: DateRange | null;
  comparison_coverage_ratio: number;
  previous_revenue_vnd: number | null;
  current_revenue_vnd: number;
  total_delta_vnd: number | null;
  total_pct_change: number | null;
  volume_effect_vnd: number | null;
  price_effect_vnd: number | null;
  new_items_effect_vnd: number | null;
  dropped_items_effect_vnd: number | null;
  reconciles_exact: boolean;
  price_volume_waterfall: WaterfallStepItem[];
  category_bridge: WaterfallStepItem[];
  top_positive_drivers: DimensionPerformanceItem[];
  top_negative_drivers: DimensionPerformanceItem[];
}

export interface WeekdaySeasonalityPoint {
  weekday_index: number;
  weekday_label: string;
  observed_days: number;
  avg_revenue_vnd: number;
  avg_orders: number;
  avg_units: number;
  seasonal_index: number;
}

export interface DailyDecompositionPoint {
  date: string;
  actual_revenue_vnd: number;
  trend_7d_vnd: number;
  seasonal_dow_vnd: number;
  residual_vnd: number;
}

export interface AnalyticsBenchmarkSummary {
  daily_mean_revenue_vnd: number;
  daily_median_revenue_vnd: number;
  daily_p75_revenue_vnd: number;
  product_median_revenue_vnd: number;
  product_top_quartile_revenue_vnd: number;
  branch_mean_revenue_vnd: number | null;
  benchmark_basis_note: string;
}

export interface SeasonalityAndBenchmarkSummary {
  status: "COMPUTED" | "INSUFFICIENT_HISTORY";
  min_days_required: number;
  calendar_days_analyzed: number;
  peak_weekday_label: string | null;
  low_weekday_label: string | null;
  weekday_profile: WeekdaySeasonalityPoint[];
  decomposition_series: DailyDecompositionPoint[];
  benchmarks: AnalyticsBenchmarkSummary | null;
}

export interface StoreDrilldownSummary {
  status: "APPLICABLE" | "NOT_APPLICABLE_UNMAPPED" | "NO_ORG_SCHEMA";
  coverage_pct: number;
  mapped_revenue_vnd: number;
  unmapped_revenue_vnd: number;
  reconciles_with_scope_total: boolean;
  note: string;
  items: DimensionPerformanceItem[];
}

export interface DeepAnalyticsScopeTotals {
  total_revenue: number;
  distinct_orders: number;
  total_units_sold: number;
  total_records: number;
  average_order_value: number | null;
  reconciliation_verified: boolean;
}

export interface DeepAnalyticsResponse {
  source_namespace: string;
  data_mode: DataMode;
  is_demo: boolean;
  source_layer: "csv" | "gold_parquet";
  snapshot_id: string | null;
  source_fingerprint: string | null;
  updated_at: string | null;
  currency: string;
  metric_registry_version: string;
  available_date_range: DateRange | null;
  effective_period: DateRange | null;
  available_categories: string[];
  available_channels: string[];
  applied_filters: DeepAnalyticsFiltersEcho;
  totals: DeepAnalyticsScopeTotals;
  grain_series: GrainBucketPoint[];
  category_breakdown: DimensionPerformanceItem[];
  channel_breakdown: DimensionPerformanceItem[];
  store_drilldown: StoreDrilldownSummary;
  pareto_abc_xyz: ParetoSummary;
  variance_decomposition: VarianceDecompositionSummary;
  seasonality: SeasonalityAndBenchmarkSummary;
}

export interface CreateBusinessTargetPayload {
  title: string;
  period_type: TargetPeriodType;
  period_start: string;
  period_end: string;
  location_id?: string | null;
  category?: string | null;
  target_revenue_vnd: number;
  target_orders?: number | null;
  target_units?: number | null;
  notes?: string | null;
}

export interface UpdateBusinessTargetPayload {
  title?: string;
  target_revenue_vnd?: number;
  target_orders?: number;
  target_units?: number;
  status?: TargetRecordStatus;
  notes?: string | null;
}

export interface BusinessTargetProgressItem {
  target_id: string;
  source_namespace: string;
  title: string;
  period_type: TargetPeriodType;
  period_start: string;
  period_end: string;
  location_id: string | null;
  location_name: string;
  category: string | null;
  status: TargetRecordStatus;
  target_revenue_vnd: number;
  target_orders: number | null;
  target_units: number | null;
  achieved_revenue_vnd: number;
  achieved_orders: number;
  achieved_units: number;
  remaining_revenue_vnd: number;
  attainment_pct: number;
  elapsed_days: number;
  total_period_days: number;
  elapsed_pct: number;
  projected_run_rate_vnd: number | null;
  pacing_status: TargetPacingStatus;
  pacing_label_vi: string;
  notes: string | null;
  created_by_username: string | null;
  updated_at: string;
}

export interface BusinessTargetListResponse {
  source_namespace: string;
  currency: string;
  reference_cutoff_date: string | null;
  items: BusinessTargetProgressItem[];
}

export interface AnalyticsSavedViewConfig {
  start_date?: string | null;
  end_date?: string | null;
  category?: string | null;
  product_id?: string | null;
  channel?: string | null;
  location_id?: string | null;
  grain: MetricGrain;
  compare_mode: MetricCompareMode;
  active_tab: AnalyticsWorkspaceTab;
}

export interface CreateAnalyticsSavedViewPayload {
  view_name: string;
  is_shared: boolean;
  config: AnalyticsSavedViewConfig;
}

export interface AnalyticsSavedViewItem {
  view_id: string;
  source_namespace: string;
  view_name: string;
  is_shared: boolean;
  is_owner: boolean;
  owner_username: string | null;
  config: AnalyticsSavedViewConfig;
  created_at: string;
  updated_at: string;
}

export interface AnalyticsSavedViewListResponse {
  source_namespace: string;
  items: AnalyticsSavedViewItem[];
}

export function buildSalesDrilldownHref(
  query: Readonly<Record<string, string | undefined>>,
): string {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v && v.trim()) {
      params.set(k, v.trim());
    }
  }
  const qs = params.toString();
  return qs ? `/sales?${qs}` : "/sales";
}

export function getPacingBadgeVariant(
  status: TargetPacingStatus,
): "success" | "teal" | "warning" | "danger" | "neutral" {
  switch (status) {
    case "ACHIEVED":
      return "success";
    case "ON_TRACK":
      return "teal";
    case "SLIGHTLY_BEHIND":
      return "warning";
    case "AT_RISK":
      return "danger";
    default:
      return "neutral";
  }
}

export function getBucketComparisonDisplay(point: GrainBucketPoint): {
  text: string;
  variant: "success" | "danger" | "warning" | "neutral";
} {
  if (point.bucket_comparison_status === "INCOMPLETE_CURRENT_BUCKET") {
    return {
      text: `Kỳ chưa trọn (${point.in_scope_days}/${point.expected_calendar_days} ngày) — không so %`,
      variant: "warning",
    };
  }
  if (point.bucket_comparison_status === "PARTIAL_COMPARISON_BUCKET") {
    return {
      text: "Kỳ đối chiếu thiếu ngày — không so %",
      variant: "warning",
    };
  }
  if (point.bucket_comparison_status === "NO_COMPARISON_DATA") {
    return { text: "Chưa có kỳ đối chiếu", variant: "neutral" };
  }
  if (point.bucket_comparison_status === "ZERO_DENOMINATOR") {
    return { text: "Kỳ đối chiếu = 0", variant: "neutral" };
  }
  if (
    point.bucket_comparison_status === "COMPARABLE" &&
    point.comparison_pct_change !== null
  ) {
    const p = point.comparison_pct_change;
    const absStr = Math.abs(p).toLocaleString("vi-VN", {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    });
    if (p > 0) return { text: `+${absStr}%`, variant: "success" };
    if (p < 0) return { text: `-${absStr}%`, variant: "danger" };
    return { text: "0,0%", variant: "neutral" };
  }
  return { text: "—", variant: "neutral" };
}
