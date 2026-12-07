export type IntervalStatus = "CALIBRATED" | "UNAVAILABLE" | "LEGACY_UNVERIFIED";

export interface ForecastPoint {
  step: number;
  date: string;
  predicted_revenue: number;
  lower_bound: number | null;
  upper_bound: number | null;
  confidence_level: number | null;
}

export interface HistoricalContextPoint {
  date: string;
  actual_revenue: number;
}

export interface ForecastMetricsSummary {
  protocol_version?: string | null;
  mae: number;
  rmse: number;
  wape: number | null;
  mape: number | null;
  test_days: number;
  test_origins?: number;
  nominal_confidence_level?: number | null;
  empirical_coverage?: number | null;
  calibration_samples?: number | null;
}

export interface ForecastResponse {
  forecast_id: string;
  model_id: string;
  model_type: string;
  model_display_name: string;
  generated_at: string;
  cutoff_date: string;
  forecast_start_date: string;
  forecast_end_date: string;
  forecast_horizon: number;
  total_forecast_revenue: number;
  currency: string;
  source_identity?: Record<string, string | number | null> | null;
  interval_status: IntervalStatus;
  interval_method: string | null;
  predictions: ForecastPoint[];
  historical_context: HistoricalContextPoint[];
  metrics_summary: ForecastMetricsSummary;
  data_classification: string;
  is_demo: boolean;
  disclaimer: string;
}

export interface ForecastStatusResponse {
  status: string;
  model_status:
    | "NOT_TRAINED"
    | "INSUFFICIENT_DATA"
    | "TRAINED"
    | "VALIDATED"
    | "RELEASED"
    | "FAILED";
  data_readiness: "NOT_READY" | "INSUFFICIENT_DATA" | "READY";
  active_model_id: string | null;
  active_model_type: string | null;
  active_model_name: string | null;
  protocol_version?: string | null;
  last_trained_at: string | null;
  training_data_days: number | null;
  observed_data_days?: number | null;
  missing_days_count?: number;
  calendar_policy?: string;
  forecast_horizon: number;
  active_mae: number | null;
  active_wape: number | null;
  data_classification: string;
  message: string;
}

export interface BaselineComparison {
  model_type: string;
  display_name: string;
  mae: number;
  rmse: number;
  wape: number | null;
  mae_improvement_pct: number | null;
  is_champion: boolean;
  model_family?: string;
  selection_role?: string | null;
}

export interface StepMetric {
  step: number;
  mae: number;
  rmse: number;
  wape: number | null;
}

export interface StepCoverageMetric {
  step: number;
  sample_count: number;
  covered_count: number;
  empirical_coverage: number | null;
  half_width: number | null;
}

export interface IntervalCalibrationReport {
  status: IntervalStatus;
  method: string | null;
  nominal_level: number | null;
  calibration_sample_count: number;
  test_sample_count: number;
  empirical_coverage: number | null;
  step_coverage: StepCoverageMetric[];
  notes: string | null;
}

export interface EvaluationWindow {
  start: string;
  end: string;
  points: number;
  train_points?: number;
  val_points?: number;
  cal_points?: number;
  protocol_version?: string | null;
  selection_mode?: string;
  validation_champion_id?: string;
  horizon?: number;
  warmup_days?: number;
  embargo_days?: number;
  dropped_boundary_origins?: number;
  train_origins?: number;
  val_origins?: number;
  cal_origins?: number;
  test_origins?: number;
  test_target_cells?: number;
  test_target_start?: string;
  test_target_end?: string;
}

export interface ResidualAnalysis {
  mean_residual: number;
  residuals_definition?: string;
  method: string;
  leakage_guard: string;
  selection_mode?: string;
  validation_champion_id?: string;
}

export interface EvaluationDetailResponse {
  model_id: string;
  model_type: string;
  display_name: string;
  comparison_table: BaselineComparison[];
  step_metrics: StepMetric[];
  evaluation_window: EvaluationWindow;
  residual_analysis: ResidualAnalysis;
  interval_calibration?: IntervalCalibrationReport | null;
  limitations: string[];
  disclaimer: string;
}

export type ForecastScopeType = "overall" | "category" | "product" | "location";
export type ForecastTargetMetric = "revenue" | "quantity" | "order_count";
export type ForecastUnitCode = "VND" | "UNITS" | "ORDERS";
export type ForecastHorizon = 7 | 14 | 30;
export type BacktestWindowStrategy = "expanding" | "rolling";
export type DataReadinessLevel = "NOT_READY" | "INSUFFICIENT_DATA" | "READY";

export type DemandRegime =
  | "smooth"
  | "erratic"
  | "intermittent"
  | "lumpy"
  | "low_count_sparse"
  | "cold_start";

export type ForecastPolicyMode =
  | "full_competition"
  | "intermittent_and_ml_competition"
  | "baseline_only_sparse"
  | "abstain_cold_start"
  | "abstain_ultra_sparse"
  | "abstain_unmapped";

export interface CausalFeatureSpecItem {
  name: string;
  label_vi: string;
  source_kind: "calendar_at_cutoff" | "target_history_up_to_cutoff";
  min_offset_from_cutoff: number;
  max_offset_from_cutoff: number;
  required_warmup_days: number;
}

export interface CovariateAvailabilityItem {
  covariate_group: string;
  label_vi: string;
  available_for_horizon: boolean;
  availability_basis:
    | "known_at_cutoff"
    | "deterministic_calendar"
    | "unavailable_future_input";
  note_vi: string;
}

export interface BacktestCandidateFoldMetric {
  model_type: string;
  model_family: "baseline" | "ml";
  mae: number;
  rmse: number;
  wape: number | null;
  step_metrics: StepMetric[];
}

export interface BacktestFoldResult {
  fold_index: number;
  strategy: BacktestWindowStrategy;
  train_origin_start: string;
  train_origin_end: string;
  train_target_end: string;
  train_origins: number;
  embargo_days: number;
  eval_origin_start: string;
  eval_origin_end: string;
  eval_target_start: string;
  eval_target_end: string;
  origin_count: number;
  evaluated_cells: number;
  distinct_target_dates: number;
  overlapping_target_cells: number;
  candidates: BacktestCandidateFoldMetric[];
}

export interface BacktestAggregateCandidateSummary {
  model_type: string;
  model_family: "baseline" | "ml";
  mean_mae: number;
  std_mae: number;
  mean_rmse: number;
  std_rmse: number;
  mean_wape: number | null;
  std_wape: number | null;
  fold_wins: number;
  improvement_vs_naive_pct: number | null;
  is_cv_champion: boolean;
  mean_step_metrics: StepMetric[];
}

export interface MultiWindowBacktestSuiteResult {
  strategy: BacktestWindowStrategy;
  n_folds: number;
  rolling_window_origins: number | null;
  embargo_days: number;
  total_evaluated_origins: number;
  total_evaluated_cells: number;
  total_overlapping_cells: number;
  selected_champion_type: string;
  champion_is_ml: boolean;
  ml_beats_best_baseline: boolean;
  best_ml_wape: number | null;
  best_baseline_wape: number | null;
  folds: BacktestFoldResult[];
  aggregated_candidates: BacktestAggregateCandidateSummary[];
}

export interface CategorySeriesReadinessItem {
  category: string;
  first_active_date: string | null;
  last_active_date: string | null;
  pre_introduction_days: number;
  observed_in_life_days: number;
  active_sales_days: number;
  in_life_zero_days: number;
  nonzero_ratio: number;
  adi?: number | null;
  cv2?: number | null;
  demand_regime?: DemandRegime;
  policy_mode?: ForecastPolicyMode;
  total_revenue_vnd: number;
  total_quantity_sold: number;
  total_orders_count?: number;
  readiness_h7: DataReadinessLevel;
  readiness_h14: DataReadinessLevel;
  readiness_h30: DataReadinessLevel;
  trained_h7_revenue: boolean;
  trained_h7_quantity: boolean;
  trained_h7_order_count?: boolean;
  trained_h14_revenue: boolean;
  trained_h14_quantity: boolean;
  trained_h14_order_count?: boolean;
  trained_h30_revenue?: boolean;
  trained_h30_quantity?: boolean;
  trained_h30_order_count?: boolean;
  status_note_vi: string;
}

export interface ProductSeriesReadinessItem {
  product_id: string;
  product_name: string;
  category: string;
  catalog_status: "ACTIVE" | "INACTIVE" | "UNLISTED";
  first_active_date: string | null;
  last_active_date: string | null;
  pre_introduction_days: number;
  observed_in_life_days: number;
  active_sales_days: number;
  in_life_zero_days: number;
  nonzero_ratio: number;
  adi: number | null;
  cv2: number | null;
  demand_regime: DemandRegime;
  policy_mode: ForecastPolicyMode;
  total_revenue_vnd: number;
  total_quantity_sold: number;
  total_orders_count: number;
  readiness_h7: DataReadinessLevel;
  readiness_h14: DataReadinessLevel;
  readiness_h30: DataReadinessLevel;
  trained_h7_revenue: boolean;
  trained_h7_quantity: boolean;
  trained_h7_order_count: boolean;
  trained_h14_revenue: boolean;
  trained_h14_quantity: boolean;
  trained_h14_order_count: boolean;
  trained_h30_revenue: boolean;
  trained_h30_quantity: boolean;
  trained_h30_order_count: boolean;
  status_note_vi: string;
}

export interface LocationSeriesReadinessItem {
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: string;
  mapping_verified: boolean;
  mapped_channels: string[];
  calendar_closed_zero_days: number;
  first_active_date: string | null;
  last_active_date: string | null;
  pre_introduction_days: number;
  observed_in_life_days: number;
  active_sales_days: number;
  in_life_zero_days: number;
  nonzero_ratio: number;
  adi: number | null;
  cv2: number | null;
  demand_regime: DemandRegime;
  policy_mode: ForecastPolicyMode;
  total_revenue_vnd: number;
  total_quantity_sold: number;
  total_orders_count: number;
  readiness_h7: DataReadinessLevel;
  readiness_h14: DataReadinessLevel;
  readiness_h30: DataReadinessLevel;
  trained_h7_revenue: boolean;
  trained_h7_quantity: boolean;
  trained_h7_order_count: boolean;
  trained_h14_revenue: boolean;
  trained_h14_quantity: boolean;
  trained_h14_order_count: boolean;
  trained_h30_revenue: boolean;
  trained_h30_quantity: boolean;
  trained_h30_order_count: boolean;
  status_note_vi: string;
}

export interface ScopedForecastCapabilitiesResponse {
  status: "READY" | "NOT_TRAINED" | "SOURCE_MISMATCH" | "NOT_READY";
  location_access_mode: "ALL_LOCATIONS" | "SCOPED";
  suite_run_id: string | null;
  trained_at: string | null;
  snapshot_id: string | null;
  data_fingerprint: string | null;
  source_namespace: string | null;
  data_classification: string;
  is_demo: boolean;
  currency: string;
  store_period_start: string | null;
  store_period_end: string | null;
  store_observed_days: number;
  calendar_closed_zero_days: number;
  minimum_days_h7: number;
  minimum_days_h14: number;
  minimum_days_h30: number;
  overall_readiness_h7: DataReadinessLevel;
  overall_readiness_h14: DataReadinessLevel;
  overall_readiness_h30: DataReadinessLevel;
  supported_scopes: ForecastScopeType[];
  supported_targets: ForecastTargetMetric[];
  supported_horizons: ForecastHorizon[];
  unsupported_horizons: number[];
  sku_scope_supported: boolean;
  location_scope_supported: boolean;
  scope_boundary_note_vi: string;
  categories: CategorySeriesReadinessItem[];
  products: ProductSeriesReadinessItem[];
  locations: LocationSeriesReadinessItem[];
  covariate_availability_by_horizon: Record<string, CovariateAvailabilityItem[]>;
}

export interface ScopedHistoricalPoint {
  date: string;
  actual_value: number;
}

export interface ScopedForecastPoint {
  step: number;
  date: string;
  predicted_value: number;
  lower_bound: number | null;
  upper_bound: number | null;
  confidence_level: number | null;
}

export interface ScopedForecastResponse {
  status: "READY" | "INSUFFICIENT_DATA" | "NOT_TRAINED" | "SOURCE_MISMATCH";
  scope_type: ForecastScopeType;
  segment_key: string;
  category: string | null;
  product_id?: string | null;
  product_name?: string | null;
  location_id?: string | null;
  location_name?: string | null;
  target_metric: ForecastTargetMetric;
  unit_code: ForecastUnitCode;
  currency: string;
  horizon: ForecastHorizon;
  protocol_version: string;
  demand_regime?: DemandRegime;
  policy_mode?: ForecastPolicyMode;
  adi?: number | null;
  cv2?: number | null;
  suite_run_id: string | null;
  model_id: string | null;
  model_type: string | null;
  model_status:
    | "NOT_TRAINED"
    | "INSUFFICIENT_DATA"
    | "TRAINED"
    | "VALIDATED"
    | "RELEASED"
    | "FAILED";
  champion_is_ml: boolean | null;
  ml_beats_best_baseline_cv: boolean | null;
  ml_beats_best_baseline_holdout: boolean | null;
  data_readiness: DataReadinessLevel;
  observed_days: number;
  active_sales_days: number;
  in_life_zero_days: number;
  calendar_closed_zero_days?: number;
  pre_introduction_days: number;
  minimum_required_days: number;
  readiness_message_vi: string;
  generated_at: string | null;
  cutoff_date: string | null;
  forecast_start_date: string | null;
  forecast_end_date: string | null;
  total_predicted_value: number | null;
  average_daily_predicted: number | null;
  holdout_mae: number | null;
  holdout_rmse: number | null;
  holdout_wape: number | null;
  cv_mean_wape: number | null;
  interval_status: IntervalStatus;
  interval_method: string | null;
  nominal_coverage: number | null;
  empirical_coverage: number | null;
  snapshot_id: string | null;
  data_fingerprint: string | null;
  data_classification: string;
  is_demo: boolean;
  historical_context: ScopedHistoricalPoint[];
  predictions: ScopedForecastPoint[];
}

export interface HoldoutEvaluationWindowSummary {
  protocol_version: string;
  warmup_days: number;
  embargo_days: number;
  dev_origins: number;
  cal_origins: number;
  test_origins: number;
  test_origin_start: string;
  test_origin_end: string;
  test_target_start: string;
  test_target_end: string;
  evaluated_cells: number;
  distinct_target_dates: number;
  overlapping_target_cells: number;
  calibration_method: string | null;
  nominal_coverage: number | null;
  empirical_coverage_overall: number | null;
}

export interface ScopedEvaluationResponse {
  scope_type: ForecastScopeType;
  segment_key: string;
  category: string | null;
  product_id?: string | null;
  product_name?: string | null;
  location_id?: string | null;
  location_name?: string | null;
  target_metric: ForecastTargetMetric;
  unit_code: ForecastUnitCode;
  currency: string;
  horizon: ForecastHorizon;
  protocol_version: string;
  demand_regime?: DemandRegime;
  policy_mode?: ForecastPolicyMode;
  suite_run_id: string;
  model_id: string;
  champion_model_type: string;
  champion_is_ml: boolean;
  ml_beats_best_baseline_cv: boolean;
  ml_beats_best_baseline_holdout: boolean;
  honest_assessment_vi: string;
  snapshot_id: string | null;
  data_fingerprint: string | null;
  data_classification: string;
  is_demo: boolean;
  holdout_window: HoldoutEvaluationWindowSummary;
  holdout_candidates: BaselineComparison[];
  holdout_step_metrics: StepMetric[];
  step_coverage: StepCoverageMetric[];
  expanding_backtest: MultiWindowBacktestSuiteResult;
  rolling_backtest: MultiWindowBacktestSuiteResult;
  causal_features: CausalFeatureSpecItem[];
  covariate_availability?: CovariateAvailabilityItem[];
  limitations: string[];
}

export interface TriggerScopedForecastTrainPayload {
  scopes?: ForecastScopeType[];
  horizons?: ForecastHorizon[];
  targets?: ForecastTargetMetric[];
  categories?: string[] | null;
  product_ids?: string[] | null;
  location_ids?: string[] | null;
  stage_as_candidate?: boolean;
}

export interface TriggerScopedForecastTrainResponse {
  job_id: string;
  status: string;
  staged_as_candidate?: boolean;
  message_vi: string;
}

export type ForecastWorkspaceView =
  | "forecast"
  | "research"
  | "registry"
  | "monitoring"
  | "schedules";

export type RunLifecycleStatus =
  | "CANDIDATE"
  | "ACTIVE_CHAMPION"
  | "SUPERSEDED"
  | "ROLLED_BACK"
  | "REJECTED";

export type RunApprovalStatus =
  | "PENDING_REVIEW"
  | "APPROVED"
  | "REJECTED"
  | "AUTO_INITIAL";

export type RunTriggerType = "MANUAL" | "SCHEDULED" | "DISK_SYNC";
export type SourceAlignmentStatus =
  | "ALIGNED"
  | "SOURCE_MISMATCH"
  | "SNAPSHOT_UNAVAILABLE";
export type ChecksumStatus = "VERIFIED" | "MISMATCH_OR_MISSING";

export type MonitoringHealthStatus =
  | "HEALTHY"
  | "AWAITING_ACTUALS"
  | "SOURCE_CHANGED"
  | "DATA_FRESHNESS_STALE"
  | "MODEL_DEGRADATION"
  | "BIAS_DRIFT"
  | "NOT_READY";

export type DriftSeverityLevel = "LOW" | "MODERATE" | "HIGH";

export type PromotionDecisionStatus =
  | "ELIGIBLE_FOR_HUMAN_PROMOTION"
  | "NOT_RECOMMENDED_CV_REGRESSION"
  | "BLOCKED_SOURCE_MISMATCH"
  | "BLOCKED_CHECKSUM_INVALID"
  | "BLOCKED_INCOMPATIBLE_PROTOCOL"
  | "ALREADY_ACTIVE";

export interface MlRunSummaryMetrics {
  overall_revenue_h7_cv_wape: number | null;
  overall_revenue_h7_holdout_wape: number | null;
  overall_revenue_h14_cv_wape: number | null;
  overall_revenue_h30_cv_wape: number | null;
  overall_revenue_h30_holdout_wape: number | null;
  median_slot_cv_wape: number | null;
  median_slot_holdout_wape: number | null;
  ml_champion_slots: number;
  baseline_champion_slots: number;
  champion_counts: Record<string, number>;
}

export interface MlSuiteRunItem {
  registry_id: string;
  suite_run_id: string;
  run_kind: "SCOPED_SUITE" | "LEGACY_OVERALL";
  lifecycle_status: RunLifecycleStatus;
  approval_status: RunApprovalStatus;
  trigger_type: RunTriggerType;
  snapshot_id: string;
  gold_run_id: string | null;
  data_fingerprint: string;
  daily_parquet_sha256: string | null;
  silver_parquet_sha256: string | null;
  data_classification: string;
  is_demo: boolean;
  currency: string;
  store_period_start: string | null;
  store_period_end: string | null;
  store_observed_days: number;
  manifest_sha256: string;
  checksum_status: ChecksumStatus;
  source_alignment: SourceAlignmentStatus;
  ready_slots_count: number;
  insufficient_slots_count: number;
  summary_metrics: MlRunSummaryMetrics;
  created_by_username: string | null;
  reviewed_by_username: string | null;
  review_note: string | null;
  trained_at: string;
  reviewed_at: string | null;
  activated_at: string | null;
  deactivated_at: string | null;
}

export interface LegacyRootModelSummary {
  model_id: string;
  model_type: string;
  protocol_version: string;
  trained_at: string | null;
  snapshot_id: string | null;
  dataset_checksum: string | null;
  artifact_checksum: string;
  checksum_verified: boolean;
  validation_mae: number | null;
  holdout_wape: number | null;
}

export interface MlRegistryEventItem {
  event_id: string;
  event_type: string;
  suite_run_id: string | null;
  previous_active_run_id: string | null;
  new_active_run_id: string | null;
  snapshot_id: string | null;
  data_fingerprint: string | null;
  manifest_sha256: string | null;
  reason: string | null;
  actor_username: string | null;
  created_at: string;
}

export interface MlMonitoringPolicyPublic {
  policy_id: string;
  min_live_sample_days: number;
  degradation_wape_ratio_threshold: number;
  degradation_wape_delta_threshold: number;
  bias_alert_pct_threshold: number;
  freshness_max_age_days: number;
  require_human_review_on_retrain: boolean;
  updated_at: string;
}

export interface UpdateMlMonitoringPolicyPayload {
  min_live_sample_days: number;
  degradation_wape_ratio_threshold: number;
  degradation_wape_delta_threshold: number;
  bias_alert_pct_threshold: number;
  freshness_max_age_days: number;
}

export interface MlRetrainScheduleItem {
  schedule_id: string;
  name: string;
  description: string | null;
  interval_minutes: number;
  is_enabled: boolean;
  require_review: boolean;
  scopes: ForecastScopeType[];
  horizons: ForecastHorizon[];
  targets: ForecastTargetMetric[];
  next_run_at: string | null;
  last_run_at: string | null;
  last_status: string;
  updated_at: string;
}

export interface UpsertMlRetrainSchedulePayload {
  name: string;
  description?: string | null;
  interval_minutes: number;
  is_enabled: boolean;
  scopes: ForecastScopeType[];
  horizons: ForecastHorizon[];
  targets: ForecastTargetMetric[];
}

export interface MlRegistryWorkspaceResponse {
  source_namespace: string;
  active_snapshot_id: string | null;
  active_data_fingerprint: string | null;
  data_classification: string;
  is_demo: boolean;
  active_suite_run: MlSuiteRunItem | null;
  rollback_target_run_id: string | null;
  pending_candidate_count: number;
  legacy_root_model: LegacyRootModelSummary | null;
  runs: MlSuiteRunItem[];
  governance_events: MlRegistryEventItem[];
  retrain_schedules: MlRetrainScheduleItem[];
  monitoring_policy: MlMonitoringPolicyPublic;
}

export interface SlotComparisonDetail {
  scope_type: ForecastScopeType;
  segment_key: string;
  segment_label_vi: string;
  target_metric: ForecastTargetMetric;
  unit_code: ForecastUnitCode;
  horizon: ForecastHorizon;
  protocol_compatible: boolean;
  same_snapshot: boolean;
  same_eval_window: boolean;
  base_protocol_version: string | null;
  candidate_protocol_version: string | null;
  base_model_type: string | null;
  candidate_model_type: string | null;
  base_cv_mean_wape: number | null;
  candidate_cv_mean_wape: number | null;
  cv_wape_delta: number | null;
  cv_improved_or_equal: boolean | null;
  base_holdout_wape: number | null;
  candidate_holdout_wape: number | null;
  holdout_wape_delta: number | null;
  base_empirical_coverage: number | null;
  candidate_empirical_coverage: number | null;
}

export interface MlRunComparisonResponse {
  base_run: MlSuiteRunItem;
  candidate_run: MlSuiteRunItem;
  comparison_basis:
    | "SAME_SNAPSHOT_FAIR_PROTOCOL"
    | "CROSS_SNAPSHOT_SHIFTED_WINDOW"
    | "INCOMPATIBLE_PROTOCOL";
  selection_criterion_note_vi: string;
  promotion_decision: PromotionDecisionStatus;
  promotion_reason_vi: string;
  comparable_ready_slots: number;
  candidate_cv_better_or_equal_slots: number;
  candidate_cv_worse_slots: number;
  focused_slot: SlotComparisonDetail | null;
  sample_slot_comparisons: SlotComparisonDetail[];
}

export interface PromoteMlSuiteRunPayload {
  reason: string;
  acknowledge_cv_regression?: boolean;
}

export interface RejectMlSuiteRunPayload {
  reason: string;
}

export interface RollbackMlSuiteRunPayload {
  target_suite_run_id?: string | null;
  reason: string;
}

export interface MlRegistryActionResponse {
  action: "PROMOTED" | "REJECTED" | "ROLLED_BACK";
  active_suite_run_id: string | null;
  affected_suite_run_id: string;
  previous_active_run_id: string | null;
  manifest_sha256: string;
  snapshot_id: string;
  message_vi: string;
}

export interface HistoricalForecastPointJoin {
  target_date: string;
  step: number;
  predicted_value: number;
  lower_bound: number | null;
  upper_bound: number | null;
  actual_value: number | null;
  signed_error: number | null;
  abs_error: number | null;
  within_interval: boolean | null;
}

export interface HistoricalForecastIssueBatchItem {
  issue_id: string;
  suite_run_id: string;
  lifecycle_status: string | null;
  scope_type: ForecastScopeType;
  segment_key: string;
  target_metric: ForecastTargetMetric;
  unit_code: ForecastUnitCode;
  currency: string;
  horizon: ForecastHorizon;
  protocol_version: string;
  model_id: string;
  model_type: string;
  champion_is_ml: boolean;
  snapshot_id: string;
  cutoff_date: string;
  forecast_start_date: string;
  forecast_end_date: string;
  issued_at: string;
  total_predicted_value: number;
  realized_days_count: number;
  realized_wape: number | null;
  realized_mae: number | null;
  realized_signed_bias: number | null;
  realized_coverage: number | null;
  points: HistoricalForecastPointJoin[];
}

export interface HistoricalForecastLedgerResponse {
  scope_type: ForecastScopeType;
  segment_key: string;
  target_metric: ForecastTargetMetric;
  unit_code: ForecastUnitCode;
  currency: string;
  horizon: ForecastHorizon;
  active_snapshot_max_date: string | null;
  strict_cutoff_join_rule_vi: string;
  batches: HistoricalForecastIssueBatchItem[];
}

export interface LivePostCutoffPoint {
  target_date: string;
  cutoff_date: string;
  step: number;
  suite_run_id: string;
  predicted_value: number;
  lower_bound: number | null;
  upper_bound: number | null;
  actual_value: number;
  signed_error: number;
  abs_error: number;
  within_interval: boolean | null;
}

export interface DataDriftSummary {
  window_days: number;
  reference_mean: number;
  reference_std: number;
  reference_zero_ratio: number;
  recent_mean: number;
  recent_std: number;
  recent_zero_ratio: number;
  mean_shift_pct: number | null;
  mean_shift_zscore: number;
  zero_ratio_delta: number;
  drift_level: DriftSeverityLevel;
  summary_vi: string;
}

export interface DqErrorStratumSummary {
  stratum_code: string;
  stratum_label_vi: string;
  slot_count: number;
  median_cv_wape: number | null;
  median_holdout_wape: number | null;
  median_empirical_coverage: number | null;
}

export interface DqSensitivityScenarioItem {
  scenario_code: string;
  scenario_label_vi: string;
  perturbation_rule_vi: string;
  evaluated_origins: number;
  mae: number;
  wape: number | null;
  signed_bias_pct: number | null;
  wape_delta_vs_clean: number | null;
}

export interface DqForecastSensitivityReport {
  protocol_note_vi: string;
  same_batch_quality_score_pct: number | null;
  same_batch_rejected_rows: number;
  halted_batch_detected: boolean;
  strata: DqErrorStratumSummary[];
  perturbation_scenarios: DqSensitivityScenarioItem[];
}

export interface ForecastMonitoringResponse {
  health_status: MonitoringHealthStatus;
  health_headline_vi: string;
  health_detail_vi: string;
  recommended_action_vi: string;
  scope_type: ForecastScopeType;
  segment_key: string;
  segment_label_vi: string;
  target_metric: ForecastTargetMetric;
  unit_code: ForecastUnitCode;
  currency: string;
  horizon: ForecastHorizon;
  active_suite_run_id: string | null;
  active_model_id: string | null;
  active_model_type: string | null;
  protocol_version: string | null;
  model_cutoff_date: string | null;
  trained_at: string | null;
  active_snapshot_id: string | null;
  active_snapshot_max_date: string | null;
  source_aligned: boolean;
  freshness_status: "FRESH" | "STALE" | "HALTED_BATCH" | "UNKNOWN";
  freshness_lag_days: number;
  pending_candidate_count: number;
  min_required_live_days: number;
  matched_post_cutoff_days: number;
  sufficient_live_window: boolean;
  reference_cv_wape: number | null;
  reference_holdout_wape: number | null;
  reference_holdout_mae: number | null;
  reference_coverage: number | null;
  live_wape: number | null;
  live_mae: number | null;
  live_rmse: number | null;
  live_signed_bias: number | null;
  live_bias_pct: number | null;
  live_empirical_coverage: number | null;
  wape_degradation_ratio: number | null;
  live_comparison_points: LivePostCutoffPoint[];
  data_drift: DataDriftSummary | null;
  dq_sensitivity: DqForecastSensitivityReport | null;
  policy: MlMonitoringPolicyPublic;
  data_classification: string;
  is_demo: boolean;
}

export type HierarchyReconciliationMethod =
  | "BOTTOM_UP"
  | "TOP_DOWN_PROPORTIONS"
  | "MINT_WLS_VARIANCE"
  | "UNRECONCILED_BASE"
  | "NOT_APPLICABLE";

export type HierarchyKind =
  | "CATALOG_TOTAL_CATEGORY_PRODUCT"
  | "STORE_TOTAL_LOCATION"
  | "FULL_TOTAL_CATEGORY_STORE_PRODUCT";

export type HierarchyLevelCode =
  | "TOTAL"
  | "CATEGORY"
  | "STORE"
  | "PRODUCT"
  | "CATEGORY_STORE"
  | "STORE_PRODUCT";

export type ValidationBadgeStatus = "VALIDATED" | "NOT_VALIDATED";

export type ExperimentTrackCode =
  | "QUANTILE_PROBABILISTIC"
  | "INTERMITTENT_SPARSE"
  | "COLD_START_SHORT_HISTORY"
  | "VALIDATION_WEIGHTED_ENSEMBLE";

export type SegmentDimensionCode =
  | "category"
  | "location"
  | "demand_regime"
  | "day_type"
  | "horizon_step";

export type SegmentBiasStatus =
  | "BALANCED"
  | "OVERFORECAST_TENDENCY"
  | "UNDERFORECAST_TENDENCY"
  | "NOT_VALIDATED";

export interface HierarchyMethodBenchmarkItem {
  method_code: HierarchyReconciliationMethod;
  label_vi: string;
  val_weighted_wape: number | null;
  test_weighted_wape: number | null;
  max_coherence_gap: number;
  is_selected: boolean;
}

export interface HierarchyStepComparisonPoint {
  step: number;
  date: string;
  base_total: number;
  sum_categories_base: number | null;
  sum_stores_base: number | null;
  sum_products_base: number | null;
  reconciled_total: number;
  post_reconciliation_gap: number;
}

export interface HierarchyNodeItem {
  hierarchy_level: HierarchyLevelCode;
  hierarchy_level_label_vi: string;
  node_key: string;
  parent_node_key: string | null;
  display_label_vi: string;
  category: string | null;
  location_id: string | null;
  product_id: string | null;
  readiness_status: string;
  readiness_label_vi: string;
  base_method: string;
  base_method_label_vi: string;
  historical_share: number;
  base_forecast_total: number;
  reconciled_forecast_total: number;
  adjustment_delta: number;
  val_base_mae: number | null;
  val_reconciled_mae: number | null;
  step_reconciled_values: number[];
}

export interface HierarchyReconciliationBundle {
  run_code: string;
  hierarchy_kind: HierarchyKind;
  hierarchy_kind_label_vi: string;
  target_metric: ForecastTargetMetric;
  unit_code: ForecastUnitCode;
  currency: string;
  horizon: ForecastHorizon;
  cutoff_date: string;
  forecast_start_date: string;
  forecast_end_date: string;
  validation_status: ValidationBadgeStatus;
  additivity_status:
    | "COHERENT_EXACT"
    | "NON_ADDITIVE_DISTINCT_ORDERS"
    | "INSUFFICIENT_DATA";
  selected_method: HierarchyReconciliationMethod;
  selected_method_label_vi: string;
  total_nodes_count: number;
  ready_nodes_count: number;
  cold_start_nodes_count: number;
  unmapped_channel_share: number;
  pre_reconciliation_max_gap: number;
  post_reconciliation_max_gap: number;
  non_negative_verified: boolean;
  val_base_wape: number | null;
  val_reconciled_wape: number | null;
  test_base_wape: number | null;
  test_reconciled_wape: number | null;
  notes_vi: string;
  method_benchmarks: HierarchyMethodBenchmarkItem[];
  step_series: HierarchyStepComparisonPoint[];
  nodes: HierarchyNodeItem[];
}

export interface QuantileForecastSamplePoint {
  step: number;
  date: string;
  q10: number;
  q50: number;
  q90: number;
  conformal_lower_80: number | null;
  conformal_upper_80: number | null;
  crossing_fixed: boolean;
}

export interface AdvancedExperimentCandidateItem {
  candidate_code: string;
  display_label_vi: string;
  candidate_family:
    | "baseline"
    | "intermittent_specialized"
    | "probabilistic_ml"
    | "ml"
    | "ensemble"
    | "cold_start_prior";
  candidate_family_label_vi: string;
  is_validation_champion: boolean;
  val_primary_loss: number | null;
  test_primary_loss: number | null;
  val_mae: number | null;
  test_mae: number | null;
  test_rmse: number | null;
  test_wape: number | null;
  pinball_q10: number | null;
  pinball_q50: number | null;
  pinball_q90: number | null;
  interval_width_mean: number | null;
  empirical_coverage: number | null;
  ensemble_weight: number | null;
  sample_points: QuantileForecastSamplePoint[];
}

export interface AdvancedExperimentTrackResult {
  experiment_code: string;
  track_code: ExperimentTrackCode;
  track_title_vi: string;
  scope_type: ForecastScopeType;
  segment_key: string;
  target_metric: ForecastTargetMetric;
  unit_code: ForecastUnitCode;
  horizon: ForecastHorizon;
  validation_status: ValidationBadgeStatus;
  availability_policy_code: string;
  availability_policy_vi: string;
  evaluated_series_count: number;
  abstained_series_count: number;
  primary_loss_name: string;
  primary_loss_label_vi: string;
  selected_champion_model: string | null;
  selected_champion_label_vi: string | null;
  champion_is_baseline: boolean;
  quantile_crossing_before_count: number;
  quantile_crossing_after_count: number;
  nominal_coverage: number | null;
  empirical_coverage: number | null;
  summary_note_vi: string;
  candidates: AdvancedExperimentCandidateItem[];
}

export interface FeatureAttributionRow {
  rank_order: number;
  feature_name: string;
  feature_label_vi: string;
  feature_group: string;
  feature_group_label_vi: string;
  mean_mae_impact: number;
  std_mae_impact: number;
  standardized_linear_effect: number | null;
  importance_share_pct: number;
  direction_hint:
    | "POSITIVE"
    | "NEGATIVE"
    | "NON_MONOTONIC"
    | "DETERMINISTIC_LAG"
    | "NEUTRAL";
  direction_label_vi: string;
}

export interface FeatureAttributionBundle {
  attribution_code: string;
  scope_type: ForecastScopeType;
  segment_key: string;
  target_metric: ForecastTargetMetric;
  horizon: ForecastHorizon;
  evaluated_model_type: string;
  evaluated_model_label_vi: string;
  attribution_method: string;
  attribution_method_label_vi: string;
  shap_toolchain_status: string;
  shap_status_note_vi: string;
  validation_status: ValidationBadgeStatus;
  is_causal_claim: false;
  disclaimer_vi: string;
  items: FeatureAttributionRow[];
}

export interface SegmentBiasMonitorRow {
  segment_dimension: SegmentDimensionCode;
  segment_dimension_label_vi: string;
  segment_key: string;
  segment_label_vi: string;
  location_id: string | null;
  sample_cells: number;
  validation_status: ValidationBadgeStatus;
  champion_method: string | null;
  champion_method_label_vi: string | null;
  mae: number | null;
  rmse: number | null;
  wape: number | null;
  mean_signed_error: number | null;
  signed_bias_pct: number | null;
  overforecast_ratio: number | null;
  empirical_coverage: number | null;
  bias_status: SegmentBiasStatus;
  bias_status_label_vi: string;
}

export interface SegmentBiasMonitorBundle {
  monitor_code: string;
  target_metric: ForecastTargetMetric;
  unit_code: ForecastUnitCode;
  horizon: ForecastHorizon;
  bias_alert_threshold_pct: number;
  flagged_segments_count: number;
  signed_error_convention_vi: string;
  rows: SegmentBiasMonitorRow[];
}

export interface ForecastResearchWorkspaceResponse {
  status: "READY" | "INSUFFICIENT_DATA" | "NOT_READY";
  persistence_state: "PERSISTED_SNAPSHOT" | "COMPUTED_LIVE_READONLY";
  generated_at: string;
  location_access_mode: "ALL_LOCATIONS" | "SCOPED";
  source_namespace: string;
  snapshot_id: string | null;
  data_fingerprint: string | null;
  data_classification: string;
  is_demo: boolean;
  currency: string;
  scope_type: ForecastScopeType;
  segment_key: string;
  segment_label_vi: string;
  target_metric: ForecastTargetMetric;
  unit_code: ForecastUnitCode;
  horizon: ForecastHorizon;
  reconciliation_scope_note_vi: string | null;
  reconciliation: HierarchyReconciliationBundle | null;
  experiments: AdvancedExperimentTrackResult[];
  feature_attribution: FeatureAttributionBundle;
  segment_bias: SegmentBiasMonitorBundle;
}

export interface RunForecastResearchPayload {
  scope_type?: ForecastScopeType;
  category?: string | null;
  product_id?: string | null;
  location_id?: string | null;
  target_metric?: ForecastTargetMetric;
  horizon?: ForecastHorizon;
}

export interface RunForecastResearchResponse {
  status: "PERSISTED";
  persisted_reconciliation_code: string | null;
  persisted_experiment_codes: string[];
  persisted_attribution_code: string;
  persisted_bias_code: string;
  message_vi: string;
  workspace: ForecastResearchWorkspaceResponse;
}

export interface ForecastResearchOverviewSummaryResponse {
  status: "READY" | "INSUFFICIENT_DATA" | "NOT_READY";
  scope_type: ForecastScopeType;
  segment_key: string;
  segment_label_vi: string;
  target_metric: ForecastTargetMetric;
  unit_code: ForecastUnitCode;
  horizon: ForecastHorizon;
  series_validation_status: ValidationBadgeStatus;
  coherence_status:
    | "COHERENT_RECONCILED"
    | "BRANCH_SCOPED_SINGLE_NODE"
    | "NON_ADDITIVE_ORDERS"
    | "NOT_VALIDATED";
  coherence_label_vi: string;
  reconciliation_method_label_vi: string | null;
  post_reconciliation_max_gap: number | null;
  probabilistic_status:
    | "QUANTILE_MONOTONE_VALIDATED"
    | "CONFORMAL_CALIBRATED"
    | "NOT_VALIDATED";
  probabilistic_label_vi: string;
  nominal_coverage_pct: number | null;
  empirical_coverage_pct: number | null;
  quantile_crossing_after_count: number;
  segment_bias_status: SegmentBiasStatus;
  segment_bias_label_vi: string;
  signed_bias_pct: number | null;
  top_predictive_driver_label_vi: string | null;
  is_causal_claim: false;
  non_causal_note_vi: string;
  research_href_view: "research";
}
