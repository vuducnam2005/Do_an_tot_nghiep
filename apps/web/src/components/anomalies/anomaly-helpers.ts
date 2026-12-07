import type {
  AnomalyDirection,
  AnomalyEvaluationResponse,
  AnomalyFeedbackVerdict,
  AnomalyMetricId,
  AnomalyScopeType,
  AnomalySensitivityMode,
  AnomalySeverity,
  AnomalyTrendMarker,
  AnomalyUnitCode,
  AnomalyWorkspaceView,
  EmpiricalFeedbackEvaluationSummary,
  PipelineGateStatus,
} from "@/types/anomalies";

export interface AnomalyFilterState {
  view: AnomalyWorkspaceView;
  scopeType: AnomalyScopeType | "ALL";
  category: string;
  productId: string;
  locationId: string;
  metricId: AnomalyMetricId | "ALL";
  severity: AnomalySeverity | "ALL";
  direction: AnomalyDirection | "ALL";
  feedbackFilter: "ALL" | "UNREVIEWED" | AnomalyFeedbackVerdict;
  eventId: string;
}

export const DEFAULT_ANOMALY_FILTERS: AnomalyFilterState = {
  view: "events",
  scopeType: "ALL",
  category: "",
  productId: "",
  locationId: "",
  metricId: "ALL",
  severity: "ALL",
  direction: "ALL",
  feedbackFilter: "ALL",
  eventId: "",
};

const VALID_SCOPES = new Set<string>([
  "overall",
  "category",
  "product",
  "location",
]);
const VALID_METRICS = new Set<string>(["revenue", "order_count", "quantity"]);
const VALID_SEVERITIES = new Set<string>(["HIGH", "MEDIUM", "LOW"]);
const VALID_DIRECTIONS = new Set<string>(["SPIKE", "DROP", "MISMATCH"]);
const VALID_FEEDBACK = new Set<string>([
  "ALL",
  "UNREVIEWED",
  "CONFIRMED_ANOMALY",
  "FALSE_ALARM",
  "KNOWN_BUSINESS_EVENT",
  "DATA_QUALITY_ISSUE",
]);

export function parseAnomalyFiltersFromSearchParams(
  params: URLSearchParams,
): AnomalyFilterState {
  const rawView = (params.get("view") ?? "").trim();
  const view: AnomalyWorkspaceView =
    rawView === "evaluation" ? "evaluation" : "events";

  const rawScope = (params.get("scope_type") ?? "").trim();
  const scopeType: AnomalyFilterState["scopeType"] = VALID_SCOPES.has(rawScope)
    ? (rawScope as AnomalyScopeType)
    : "ALL";

  const rawMetric = (params.get("metric_id") ?? "").trim();
  const metricId: AnomalyFilterState["metricId"] = VALID_METRICS.has(rawMetric)
    ? (rawMetric as AnomalyMetricId)
    : "ALL";

  const rawSev = (params.get("severity") ?? "").trim().toUpperCase();
  const severity: AnomalyFilterState["severity"] = VALID_SEVERITIES.has(rawSev)
    ? (rawSev as AnomalySeverity)
    : "ALL";

  const rawDir = (params.get("direction") ?? "").trim().toUpperCase();
  const direction: AnomalyFilterState["direction"] = VALID_DIRECTIONS.has(
    rawDir,
  )
    ? (rawDir as AnomalyDirection)
    : "ALL";

  const rawFb = (params.get("feedback") ?? "").trim().toUpperCase();
  const feedbackFilter: AnomalyFilterState["feedbackFilter"] =
    VALID_FEEDBACK.has(rawFb)
      ? (rawFb as AnomalyFilterState["feedbackFilter"])
      : "ALL";

  return {
    view,
    scopeType,
    category: (params.get("category") ?? "").trim(),
    productId: (params.get("product_id") ?? "").trim(),
    locationId: (params.get("location_id") ?? "").trim(),
    metricId,
    severity,
    direction,
    feedbackFilter,
    eventId: (params.get("event_id") ?? "").trim(),
  };
}

export function serializeAnomalyFiltersToQuery(
  filters: AnomalyFilterState,
): string {
  const params = new URLSearchParams();
  if (filters.view !== "events") {
    params.set("view", filters.view);
  }
  if (filters.scopeType !== "ALL") {
    params.set("scope_type", filters.scopeType);
  }
  if (filters.category.trim()) {
    params.set("category", filters.category.trim());
  }
  if (filters.productId.trim()) {
    params.set("product_id", filters.productId.trim());
  }
  if (filters.locationId.trim()) {
    params.set("location_id", filters.locationId.trim());
  }
  if (filters.metricId !== "ALL") {
    params.set("metric_id", filters.metricId);
  }
  if (filters.severity !== "ALL") {
    params.set("severity", filters.severity);
  }
  if (filters.direction !== "ALL") {
    params.set("direction", filters.direction);
  }
  if (filters.feedbackFilter !== "ALL") {
    params.set("feedback", filters.feedbackFilter);
  }
  if (filters.eventId.trim()) {
    params.set("event_id", filters.eventId.trim());
  }
  return params.toString();
}

export function formatAnomalyValueByUnitVi(
  value: number,
  unitCode: AnomalyUnitCode,
): string {
  const rounded = Math.round(value);
  const absFormatted = new Intl.NumberFormat("vi-VN").format(Math.abs(rounded));
  const sign = rounded < 0 ? "-" : "";
  if (unitCode === "VND") {
    return `${sign}${absFormatted} ₫`;
  }
  if (unitCode === "ORDERS") {
    return `${sign}${absFormatted} đơn`;
  }
  return `${sign}${absFormatted} đơn vị`;
}

export function formatSignedAnomalyDeltaVi(
  delta: number,
  unitCode: AnomalyUnitCode,
  impactPct?: number | null,
): string {
  const rounded = Math.round(delta);
  const absFormatted = new Intl.NumberFormat("vi-VN").format(Math.abs(rounded));
  const sign = rounded > 0 ? "+" : rounded < 0 ? "-" : "";
  const unitSuffix =
    unitCode === "VND" ? "₫" : unitCode === "ORDERS" ? "đơn" : "đơn vị";
  const pctPart =
    typeof impactPct === "number" && Number.isFinite(impactPct)
      ? ` (${impactPct > 0 ? "+" : ""}${impactPct.toFixed(1).replace(".", ",")}%)`
      : "";
  return `${sign}${absFormatted} ${unitSuffix}${pctPart}`;
}

export function formatRatePercentVi(rate: number | null | undefined): string {
  if (rate === null || rate === undefined || !Number.isFinite(rate)) {
    return "Chưa có mẫu";
  }
  return `${(rate * 100).toFixed(1).replace(".", ",")}%`;
}

export function formatDelayDaysVi(days: number | null | undefined): string {
  if (days === null || days === undefined || !Number.isFinite(days)) {
    return "0,0 ngày";
  }
  return `${days.toFixed(2).replace(".", ",")} ngày`;
}

export function mapSeverityBadgeVariant(
  severity: AnomalySeverity,
): "danger" | "warning" | "neutral" {
  if (severity === "HIGH") {
    return "danger";
  }
  if (severity === "MEDIUM") {
    return "warning";
  }
  return "neutral";
}

export function mapGateBadgeVariant(
  status: PipelineGateStatus,
): "success" | "warning" | "danger" {
  if (status === "HEALTHY") {
    return "success";
  }
  if (status === "WARNING_DEGRADED") {
    return "warning";
  }
  return "danger";
}

export function mapDashboardMetricToAnomalyMetric(
  metric: "revenue" | "orders" | "units",
): AnomalyMetricId {
  if (metric === "orders") {
    return "order_count";
  }
  if (metric === "units") {
    return "quantity";
  }
  return "revenue";
}

export function buildAnomalyMarkerMapForTrend(
  markers: readonly AnomalyTrendMarker[],
  dashboardMetric: "revenue" | "orders" | "units",
  visibleDates: ReadonlySet<string>,
): Map<string, AnomalyTrendMarker> {
  const targetMetric = mapDashboardMetricToAnomalyMetric(dashboardMetric);
  const map = new Map<string, AnomalyTrendMarker>();
  const sevRank: Record<AnomalySeverity, number> = {
    HIGH: 3,
    MEDIUM: 2,
    LOW: 1,
  };

  for (const marker of markers) {
    if (marker.metric_id !== targetMetric) {
      continue;
    }
    if (!visibleDates.has(marker.date)) {
      continue;
    }
    const existing = map.get(marker.date);
    if (!existing || sevRank[marker.severity] > sevRank[existing.severity]) {
      map.set(marker.date, marker);
    }
  }
  return map;
}

export interface UiMethodComparisonRow {
  detectorMethod: string;
  labelVi: string;
  isBaselineReference: boolean;
  isSelectedChampion: boolean;
  calibratedThreshold: number;
  calibrationPrecision: number;
  calibrationF1: number;
  calibrationFalseAlertRate: number;
  independentPrecision: number;
  independentRecall: number;
  independentF1: number;
  independentFalseAlertRate: number;
  independentDelayDays: number;
  outageFalseDropRate: number;
}

export interface UiScenarioResultRow {
  scenarioCode: string;
  scenarioLabelVi: string;
  isIndependentSplit: boolean;
  splitLabelVi: string;
  injectedEpisodes: number;
  detectedEpisodes: number;
  falseBusinessDropAlerts: number;
  meanDelayDays: number;
  noteVi: string;
}

export interface UiDetectorRunRow {
  detectorRunId: string;
  lifecycleStatus: "ACTIVE" | "SUPERSEDED" | "FAILED";
  protocolVersion: string;
  detectorVersion: string;
  snapshotId: string;
  championLabelVi: string;
  sensitivityMode: AnomalySensitivityMode;
  calibratedThreshold: number;
  independentPrecision: number;
  independentF1: number;
  independentFalseAlertRate: number;
  independentDelayDays: number;
  outageFalseDropRate: number;
  detectedEventsCount: number;
  checksumShort: string | null;
  createdAt: string;
}

export interface UiAnomalyEvaluationProjection {
  protocolVersion: string;
  detectorVersion: string;
  thresholdSelectionRuleVi: string;
  leakageGuardSummaryVi: string;
  warmupDays: number;
  trainDays: number;
  calibrationDays: number;
  independentTestDays: number;
  activeRun: UiDetectorRunRow | null;
  methods: UiMethodComparisonRow[];
  scenarios: UiScenarioResultRow[];
  empiricalFeedback: EmpiricalFeedbackEvaluationSummary;
  recentRuns: UiDetectorRunRow[];
  sensitivityMode: AnomalySensitivityMode;
  sensitivityLabelVi: string;
  maxCalibrationFalseAlertRate: number;
  minHistoryDays: number;
  maxProductSegments: number;
  suppressOnOutage: boolean;
}

export function projectAnomalyEvaluationForUi(
  raw: AnomalyEvaluationResponse,
): UiAnomalyEvaluationProjection {
  const mapRun = (
    r: NonNullable<AnomalyEvaluationResponse["active_run"]>,
  ): UiDetectorRunRow => ({
    detectorRunId: r.detector_run_id,
    lifecycleStatus: r.lifecycle_status,
    protocolVersion: r.protocol_version,
    detectorVersion: r.detector_version,
    snapshotId: r.snapshot_id,
    championLabelVi: r.champion_detector_label_vi,
    sensitivityMode: r.sensitivity_mode,
    calibratedThreshold: r.validation_threshold,
    independentPrecision: r.holdout_precision,
    independentF1: r.holdout_f1,
    independentFalseAlertRate: r.holdout_false_alert_rate,
    independentDelayDays: r.holdout_detection_delay_days,
    outageFalseDropRate: r.outage_false_drop_rate,
    detectedEventsCount: r.detected_events_count,
    checksumShort: r.artifact_sha256 ? r.artifact_sha256.slice(0, 12) : null,
    createdAt: r.created_at,
  });

  return {
    protocolVersion: raw.protocol_version,
    detectorVersion: raw.detector_version,
    thresholdSelectionRuleVi: raw.threshold_selection_rule_vi,
    leakageGuardSummaryVi: raw.leakage_guard_summary_vi,
    warmupDays: raw.split_summary.warmup_open_days ?? 0,
    trainDays: raw.split_summary.train_open_days ?? 0,
    calibrationDays: raw.split_summary.validation_open_days ?? 0,
    independentTestDays: raw.split_summary.holdout_test_open_days ?? 0,
    activeRun: raw.active_run ? mapRun(raw.active_run) : null,
    methods: raw.method_comparisons.map((m) => ({
      detectorMethod: m.detector_method,
      labelVi: m.label_vi,
      isBaselineReference: m.is_baseline_reference,
      isSelectedChampion: m.is_selected_champion,
      calibratedThreshold: m.validation_threshold,
      calibrationPrecision: m.validation_precision,
      calibrationF1: m.validation_f1,
      calibrationFalseAlertRate: m.validation_false_alert_rate,
      independentPrecision: m.holdout_precision,
      independentRecall: m.holdout_recall,
      independentF1: m.holdout_f1,
      independentFalseAlertRate: m.holdout_false_alert_rate,
      independentDelayDays: m.holdout_detection_delay_days,
      outageFalseDropRate: m.outage_false_drop_rate,
    })),
    scenarios: raw.scenario_results.map((s) => ({
      scenarioCode: s.scenario_code,
      scenarioLabelVi: s.scenario_label_vi,
      isIndependentSplit: s.split_role === "holdout_test",
      splitLabelVi:
        s.split_role === "holdout_test"
          ? "Tập kiểm tra độc lập"
          : "Tập hiệu chuẩn ngưỡng",
      injectedEpisodes: s.injected_episodes,
      detectedEpisodes: s.detected_episodes,
      falseBusinessDropAlerts: s.false_business_drop_alerts,
      meanDelayDays: s.mean_delay_days,
      noteVi: s.note_vi,
    })),
    empiricalFeedback: raw.empirical_feedback,
    recentRuns: raw.recent_runs.map(mapRun),
    sensitivityMode: raw.policy.sensitivity_mode,
    sensitivityLabelVi: raw.policy.sensitivity_label_vi,
    maxCalibrationFalseAlertRate: raw.policy.max_validation_false_alert_rate,
    minHistoryDays: raw.policy.min_history_days,
    maxProductSegments: raw.policy.max_product_segments,
    suppressOnOutage: raw.policy.suppress_on_pipeline_outage,
  };
}
