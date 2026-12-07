import type { DataMode } from "@/types/dashboard";

export type AnomalyScopeType = "overall" | "category" | "product" | "location";
export type AnomalyMetricId = "revenue" | "order_count" | "quantity";
export type AnomalyUnitCode = "VND" | "ORDERS" | "UNITS";
export type AnomalyDirection = "SPIKE" | "DROP" | "MISMATCH";
export type AnomalySeverity = "HIGH" | "MEDIUM" | "LOW";
export type AnomalyKind =
  | "SEASONAL_SPIKE"
  | "SEASONAL_DROP"
  | "REGIME_SHIFT_UP"
  | "REGIME_SHIFT_DOWN"
  | "MULTIVARIATE_MISMATCH";
export type AnomalyDetectorMethod =
  | "seasonal_mad_baseline"
  | "cusum_regime_shift"
  | "iforest_multivariate_ml"
  | "hybrid_calibrated_champion";
export type AnomalyFeedbackVerdict =
  | "CONFIRMED_ANOMALY"
  | "FALSE_ALARM"
  | "KNOWN_BUSINESS_EVENT"
  | "DATA_QUALITY_ISSUE";
export type AnomalySensitivityMode = "CONSERVATIVE" | "BALANCED" | "SENSITIVE";
export type PipelineGateStatus =
  | "HEALTHY"
  | "WARNING_DEGRADED"
  | "OUTAGE_OR_HALTED";
export type AnomalyWorkspaceView = "events" | "evaluation";

export interface AnomalyEvidenceItem {
  label_vi: string;
  value_vi: string;
  detail_vi: string;
}

export interface AnomalyContextPoint {
  date: string;
  observed_value: number | null;
  expected_value: number;
  expected_lower: number;
  expected_upper: number;
  anomaly_score: number;
  is_episode_day: boolean;
  is_calendar_closed: boolean;
  is_missing_observation: boolean;
}

export interface AnomalyFeedbackSummary {
  feedback_id: string;
  verdict: AnomalyFeedbackVerdict;
  verdict_label_vi: string;
  note: string | null;
  actor_username: string | null;
  updated_at: string;
}

export interface AnomalyEventItem {
  event_id: string;
  episode_fingerprint: string;
  detector_run_id: string;
  snapshot_id: string;
  scope_type: AnomalyScopeType;
  segment_key: string;
  segment_label_vi: string;
  category: string | null;
  product_id: string | null;
  location_id: string | null;
  metric_id: AnomalyMetricId;
  metric_label_vi: string;
  unit_code: AnomalyUnitCode;
  anomaly_kind: AnomalyKind;
  anomaly_kind_label_vi: string;
  direction: AnomalyDirection;
  direction_label_vi: string;
  severity: AnomalySeverity;
  severity_label_vi: string;
  detector_method: AnomalyDetectorMethod;
  detector_method_label_vi: string;
  start_date: string;
  end_date: string;
  peak_date: string;
  duration_days: number;
  observed_value: number;
  expected_value: number;
  expected_lower: number;
  expected_upper: number;
  impact_delta: number;
  cumulative_impact_delta: number;
  impact_pct: number | null;
  anomaly_score: number;
  calibrated_threshold: number;
  headline_vi: string;
  summary_vi: string;
  guardrail_note_vi: string;
  evidence_items: AnomalyEvidenceItem[];
  inspection_suggestions: string[];
  feedback: AnomalyFeedbackSummary | null;
}

export interface AnomalyEventDetailResponse extends AnomalyEventItem {
  currency: string;
  data_classification: DataMode;
  is_demo: boolean;
  protocol_version: string;
  detector_version: string;
  context_series: AnomalyContextPoint[];
}

export interface AnomalyTrendMarker {
  event_id: string;
  date: string;
  start_date: string;
  end_date: string;
  metric_id: AnomalyMetricId;
  direction: AnomalyDirection;
  severity: AnomalySeverity;
  observed_value: number;
  expected_value: number;
  impact_delta: number;
  impact_pct: number | null;
  headline_vi: string;
}

export interface SuppressedGateDiagnosticItem {
  gate_type:
    | "MISSING_OBSERVATION_DAY"
    | "CALENDAR_CLOSED_DAY"
    | "PIPELINE_HEALTH_GATE";
  scope_type: AnomalyScopeType;
  segment_label_vi: string;
  affected_date: string;
  reason_vi: string;
}

export interface AnomalyPipelineGateSummary {
  gate_status: PipelineGateStatus;
  gate_label_vi: string;
  summary_vi: string;
  suppressed_missing_days_count: number;
  suppressed_calendar_closed_days_count: number;
  suppressed_pipeline_drop_count: number;
  quality_gate_passed: boolean;
  freshness_sla_status: string;
  suppressed_samples: SuppressedGateDiagnosticItem[];
}

export interface AnomalyKpiCounts {
  total_events: number;
  high_severity_count: number;
  medium_severity_count: number;
  low_severity_count: number;
  spike_count: number;
  drop_count: number;
  mismatch_count: number;
  unreviewed_count: number;
  confirmed_count: number;
  false_alarm_count: number;
}

export interface AnomalyCalibrationPolicyPublic {
  source_namespace: string;
  sensitivity_mode: AnomalySensitivityMode;
  sensitivity_label_vi: string;
  max_validation_false_alert_rate: number;
  min_history_days: number;
  max_product_segments: number;
  suppress_on_pipeline_outage: boolean;
  updated_at: string | null;
}

export interface AnomalyOverviewResponse {
  source_namespace: string;
  snapshot_id: string | null;
  data_classification: DataMode;
  is_demo: boolean;
  currency: string;
  detector_run_id: string | null;
  protocol_version: string;
  detector_version: string;
  champion_detector: AnomalyDetectorMethod;
  champion_detector_label_vi: string;
  store_period_start: string | null;
  store_period_end: string | null;
  guardrail_banner_vi: string;
  counts: AnomalyKpiCounts;
  pipeline_gate: AnomalyPipelineGateSummary;
  policy: AnomalyCalibrationPolicyPublic;
  items: AnomalyEventItem[];
  trend_markers: AnomalyTrendMarker[];
  available_categories: string[];
  available_locations: Array<{ location_id: string; location_name: string }>;
}

export interface DetectorBenchmarkMethodRow {
  detector_method: AnomalyDetectorMethod;
  label_vi: string;
  family: "baseline" | "change_point" | "multivariate_ml" | "ensemble";
  is_baseline_reference: boolean;
  is_selected_champion: boolean;
  validation_threshold: number;
  validation_precision: number;
  validation_recall: number;
  validation_f1: number;
  validation_false_alert_rate: number;
  holdout_precision: number;
  holdout_recall: number;
  holdout_f1: number;
  holdout_false_alert_rate: number;
  holdout_detection_delay_days: number;
  outage_false_drop_rate: number;
}

export interface BenchmarkScenarioSummary {
  scenario_code: string;
  scenario_label_vi: string;
  split_role: "validation" | "holdout_test";
  injected_episodes: number;
  detected_episodes: number;
  false_business_drop_alerts: number;
  mean_delay_days: number;
  note_vi: string;
}

export interface EmpiricalFeedbackEvaluationSummary {
  reviewed_total: number;
  confirmed_anomaly_count: number;
  false_alarm_count: number;
  known_business_event_count: number;
  data_quality_issue_count: number;
  empirical_precision: number | null;
  empirical_false_alarm_rate: number | null;
  note_vi: string;
}

export interface AnomalyDetectorRunSummary {
  detector_run_id: string;
  lifecycle_status: "ACTIVE" | "SUPERSEDED" | "FAILED";
  trigger_type: string;
  protocol_version: string;
  detector_version: string;
  snapshot_id: string;
  data_fingerprint: string;
  champion_detector: AnomalyDetectorMethod;
  champion_detector_label_vi: string;
  sensitivity_mode: AnomalySensitivityMode;
  validation_threshold: number;
  holdout_precision: number;
  holdout_recall: number;
  holdout_f1: number;
  holdout_false_alert_rate: number;
  holdout_detection_delay_days: number;
  outage_false_drop_rate: number;
  detected_events_count: number;
  artifact_sha256: string | null;
  created_at: string;
}

export interface AnomalyEvaluationResponse {
  source_namespace: string;
  snapshot_id: string | null;
  data_classification: DataMode;
  is_demo: boolean;
  protocol_version: string;
  detector_version: string;
  threshold_selection_rule_vi: string;
  leakage_guard_summary_vi: string;
  split_summary: Record<string, number>;
  active_run: AnomalyDetectorRunSummary | null;
  method_comparisons: DetectorBenchmarkMethodRow[];
  scenario_results: BenchmarkScenarioSummary[];
  empirical_feedback: EmpiricalFeedbackEvaluationSummary;
  recent_runs: AnomalyDetectorRunSummary[];
  policy: AnomalyCalibrationPolicyPublic;
}

export interface SubmitAnomalyFeedbackPayload {
  verdict: AnomalyFeedbackVerdict;
  note?: string | null;
}

export interface UpdateAnomalyPolicyPayload {
  sensitivity_mode?: AnomalySensitivityMode;
  max_validation_false_alert_rate?: number;
  min_history_days?: number;
  max_product_segments?: number;
  suppress_on_pipeline_outage?: boolean;
}
