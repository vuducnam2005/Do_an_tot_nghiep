import assert from "node:assert/strict";
import test from "node:test";
import {
  buildAnomalyMarkerMapForTrend,
  formatAnomalyValueByUnitVi,
  formatDelayDaysVi,
  formatRatePercentVi,
  formatSignedAnomalyDeltaVi,
  parseAnomalyFiltersFromSearchParams,
  projectAnomalyEvaluationForUi,
  serializeAnomalyFiltersToQuery,
} from "../../src/components/anomalies/anomaly-helpers.ts";
import { buildAnomaliesHrefFromDashboardFilters } from "../../src/components/dashboard/dashboard-helpers.ts";

test("parseAnomalyFiltersFromSearchParams and serializeAnomalyFiltersToQuery roundtrip cleanly", () => {
  const parsed = parseAnomalyFiltersFromSearchParams(
    new URLSearchParams(
      "view=evaluation&scope_type=location&location_id=loc_1234&metric_id=revenue&severity=high&direction=drop&feedback=confirmed_anomaly",
    ),
  );
  assert.equal(parsed.view, "evaluation");
  assert.equal(parsed.scopeType, "location");
  assert.equal(parsed.locationId, "loc_1234");
  assert.equal(parsed.metricId, "revenue");
  assert.equal(parsed.severity, "HIGH");
  assert.equal(parsed.direction, "DROP");
  assert.equal(parsed.feedbackFilter, "CONFIRMED_ANOMALY");

  const qs = serializeAnomalyFiltersToQuery(parsed);
  assert.match(qs, /view=evaluation/);
  assert.match(qs, /scope_type=location/);
  assert.match(qs, /feedback=CONFIRMED_ANOMALY/);
});

test("formatAnomalyValueByUnitVi, formatSignedAnomalyDeltaVi, and rate/delay formatters output plain Vietnamese", () => {
  assert.equal(formatAnomalyValueByUnitVi(1_250_000, "VND"), "1.250.000 ₫");
  assert.equal(formatAnomalyValueByUnitVi(42, "ORDERS"), "42 đơn");
  assert.equal(formatAnomalyValueByUnitVi(115, "UNITS"), "115 đơn vị");

  assert.equal(
    formatSignedAnomalyDeltaVi(-450_000, "VND", -36.5),
    "-450.000 ₫ (-36,5%)",
  );
  assert.equal(formatRatePercentVi(0.925), "92,5%");
  assert.equal(formatRatePercentVi(null), "Chưa có mẫu");
  assert.equal(formatDelayDaysVi(0.333), "0,33 ngày");
});

test("buildAnomalyMarkerMapForTrend matches metric and prioritizes HIGH severity on visible dates", () => {
  const markers = [
    {
      event_id: "aevt_low",
      date: "2026-03-18",
      start_date: "2026-03-18",
      end_date: "2026-03-18",
      metric_id: "revenue",
      direction: "SPIKE",
      severity: "LOW",
      observed_value: 2000000,
      expected_value: 1500000,
      impact_delta: 500000,
      impact_pct: 33.3,
      headline_vi: "Tăng nhẹ",
    },
    {
      event_id: "aevt_high",
      date: "2026-03-18",
      start_date: "2026-03-18",
      end_date: "2026-03-18",
      metric_id: "revenue",
      direction: "SPIKE",
      severity: "HIGH",
      observed_value: 3500000,
      expected_value: 1500000,
      impact_delta: 2000000,
      impact_pct: 133.3,
      headline_vi: "Tăng mạnh",
    },
    {
      event_id: "aevt_orders",
      date: "2026-03-19",
      start_date: "2026-03-19",
      end_date: "2026-03-19",
      metric_id: "order_count",
      direction: "DROP",
      severity: "HIGH",
      observed_value: 8,
      expected_value: 24,
      impact_delta: -16,
      impact_pct: -66.7,
      headline_vi: "Giảm đơn",
    },
  ];

  const revMap = buildAnomalyMarkerMapForTrend(
    markers,
    "revenue",
    new Set(["2026-03-18", "2026-03-19"]),
  );
  assert.equal(revMap.size, 1);
  assert.equal(revMap.get("2026-03-18")?.event_id, "aevt_high");

  const ordMap = buildAnomalyMarkerMapForTrend(
    markers,
    "orders",
    new Set(["2026-03-18", "2026-03-19"]),
  );
  assert.equal(ordMap.size, 1);
  assert.equal(ordMap.get("2026-03-19")?.event_id, "aevt_orders");
});

test("projectAnomalyEvaluationForUi and buildAnomaliesHrefFromDashboardFilters map backend payload cleanly", () => {
  assert.equal(
    buildAnomaliesHrefFromDashboardFilters({
      category: "",
      productId: "",
      locationId: "loc_abc",
    }),
    "/decisions?tab=anomalies&scope_type=location&location_id=loc_abc",
  );

  const projected = projectAnomalyEvaluationForUi({
    source_namespace: "student_retail_v2_1",
    snapshot_id: "snap_01",
    data_classification: "DEMO_SYNTHETIC_DATA",
    is_demo: true,
    protocol_version: "causal-anomaly-eval-v1",
    detector_version: "anomaly-ensemble-v1.0",
    threshold_selection_rule_vi: "Chọn ngưỡng trên tập hiệu chuẩn.",
    leakage_guard_summary_vi: "Không đọc dữ liệu tương lai.",
    split_summary: {
      warmup_open_days: 14,
      train_open_days: 45,
      validation_open_days: 18,
      holdout_test_open_days: 18,
    },
    active_run: {
      detector_run_id: "arun_20261125_001",
      lifecycle_status: "ACTIVE",
      trigger_type: "AUTO_SNAPSHOT_SYNC",
      protocol_version: "causal-anomaly-eval-v1",
      detector_version: "anomaly-ensemble-v1.0",
      snapshot_id: "snap_01",
      data_fingerprint: "fp1234",
      champion_detector: "hybrid_calibrated_champion",
      champion_detector_label_vi: "Tổ hợp đa tầng",
      sensitivity_mode: "BALANCED",
      validation_threshold: 3.1,
      holdout_precision: 0.92,
      holdout_recall: 0.88,
      holdout_f1: 0.9,
      holdout_false_alert_rate: 0.02,
      holdout_detection_delay_days: 0.25,
      outage_false_drop_rate: 0.0,
      detected_events_count: 6,
      artifact_sha256: "abcdef0123456789abcdef0123456789",
      created_at: "2026-11-25T05:00:00Z",
    },
    method_comparisons: [],
    scenario_results: [],
    empirical_feedback: {
      reviewed_total: 2,
      confirmed_anomaly_count: 1,
      false_alarm_count: 0,
      known_business_event_count: 1,
      data_quality_issue_count: 0,
      empirical_precision: 1.0,
      empirical_false_alarm_rate: 0.0,
      note_vi: "Đã duyệt 2 sự kiện.",
    },
    recent_runs: [],
    policy: {
      source_namespace: "student_retail_v2_1",
      sensitivity_mode: "BALANCED",
      sensitivity_label_vi: "Cân bằng",
      max_validation_false_alert_rate: 0.05,
      min_history_days: 42,
      max_product_segments: 30,
      suppress_on_pipeline_outage: true,
      updated_at: null,
    },
  });

  assert.equal(projected.independentTestDays, 18);
  assert.equal(projected.activeRun?.checksumShort, "abcdef012345");
  assert.equal(projected.activeRun?.outageFalseDropRate, 0.0);
});
