import type { DataMode, DateRange, SourceLayer } from "@/types/dashboard";

export type MetricId =
  | "gross_revenue"
  | "distinct_orders"
  | "units_sold"
  | "average_order_value";

export type MetricGrain = "day" | "week" | "month" | "year";
export type MetricCompareMode = "none" | "previous_period" | "same_period_last_year";
export type MetricNullPolicy = "ZERO_WHEN_EMPTY" | "NULL_WHEN_ZERO_DENOMINATOR";
export type ComparisonStatus =
  | "READY"
  | "PARTIAL_COVERAGE"
  | "INSUFFICIENT_HISTORY"
  | "NO_DATA_IN_COMPARISON_PERIOD"
  | "ZERO_DENOMINATOR";
export type PctChangeStatus = "COMPUTED" | "ZERO_DENOMINATOR" | "UNAVAILABLE";

export interface MetricDefinition {
  metric_id: MetricId;
  version: string;
  display_name: string;
  description: string;
  formula_summary: string;
  unit: string;
  currency: string | null;
  supported_grains: MetricGrain[];
  supported_dimensions: string[];
  null_policy: MetricNullPolicy;
  missing_day_policy: string;
  scope_note: string;
  owner: string;
  effective_date: string;
  required_permission: string;
}

export interface MetricDefinitionsResponse {
  registry_version: string;
  data_mode: DataMode;
  source_layer: SourceLayer;
  snapshot_id: string | null;
  currency_default: string;
  available_date_range: DateRange | null;
  available_categories: string[];
  available_channels: string[];
  definitions: MetricDefinition[];
}

export interface MetricQueryFilters {
  start_date?: string | null;
  end_date?: string | null;
  category?: string | null;
  product_id?: string | null;
  channel?: string | null;
  location_id?: string | null;
}

export interface MetricQueryRequestPayload {
  metric_ids?: MetricId[];
  grain?: MetricGrain;
  filters?: MetricQueryFilters;
  compare_mode?: MetricCompareMode;
  fill_missing_days?: boolean;
}

export interface MetricComparisonResult {
  compare_mode: MetricCompareMode;
  comparison_period: DateRange | null;
  comparison_status: ComparisonStatus;
  previous_value: number | null;
  delta: number | null;
  pct_change: number | null;
  pct_change_status: PctChangeStatus;
  expected_days: number;
  observed_days: number;
  coverage_ratio: number;
}

export interface MetricValueSummary {
  metric_id: MetricId;
  metric_version: string;
  display_name: string;
  unit: string;
  currency: string | null;
  value: number | null;
  null_reason: "ZERO_DENOMINATOR" | null;
  comparison: MetricComparisonResult | null;
}

export interface MetricReference {
  ref_id: string;
  metric_id: MetricId;
  metric_version: string;
  display_name: string;
  value: number | null;
  unit: string;
  currency: string | null;
  period_start: string | null;
  period_end: string | null;
  scope: string;
}

export interface MetricSeriesPoint {
  bucket_start: string;
  bucket_end: string;
  label: string;
  values: Partial<Record<MetricId, number | null>>;
  is_missing_day: boolean;
}

export interface MetricQueryResponse {
  registry_version: string;
  data_mode: DataMode;
  is_demo: boolean;
  source_label: string;
  source_name: string;
  source_layer: SourceLayer;
  snapshot_id: string | null;
  source_fingerprint: string | null;
  updated_at: string | null;
  currency: string;
  grain: MetricGrain;
  compare_mode: MetricCompareMode;
  applied_filters: MetricQueryFilters;
  resolved_period: DateRange | null;
  expected_days: number;
  observed_days: number;
  missing_days_count: number;
  total_records: number;
  metrics: Partial<Record<MetricId, MetricValueSummary>>;
  metric_references: MetricReference[];
  series: MetricSeriesPoint[];
  comparison_series?: MetricSeriesPoint[];
}
