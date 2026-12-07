import assert from "node:assert/strict";
import test from "node:test";
import {
  formatCoveragePercent,
  formatForecastLimitation,
  formatForecastValueVi,
  formatShortSuiteCode,
  formatSignedBiasPctVi,
  formatSignedImprovementPct,
  formatSignedPointsDeltaVi,
  formatWapePercent,
  getCandidateRoleLabel,
  isProtocolVerified,
  isScopedProtocolVerified,
  mapAvailabilityBasisLabelVi,
  mapDemandRegimeLabelVi,
  mapForecastMethodLabelVi,
  mapGovernanceEventTypeVi,
  mapLifecycleStatusDisplayVi,
  mapMonitoringHealthDisplayVi,
  mapPolicyModeLabelVi,
  mapPromotionDecisionDisplayVi,
  mapSegmentBiasBadgeDisplayVi,
  mapValidationBadgeDisplayVi,
  formatForecastMinusActualBiasPctVi,
  parseForecastWorkspaceView,
} from "../../src/components/forecasting/forecast-helpers.ts";

test("formatWapePercent handles null, zero, and ratio-to-percent conversion once", () => {
  assert.equal(formatWapePercent(null), "Không xác định");
  assert.equal(formatWapePercent(undefined), "Không xác định");
  assert.equal(formatWapePercent(0), "0,0%");
  assert.equal(formatWapePercent(0.2809), "28,1%");
});

test("formatSignedImprovementPct renders zero and negative values honestly", () => {
  assert.equal(formatSignedImprovementPct(null), "Không xác định");
  assert.equal(formatSignedImprovementPct(0), "0,0%");
  assert.equal(formatSignedImprovementPct(-8.17), "-8,2%");
  assert.equal(formatSignedImprovementPct(42.46), "+42,5%");
});

test("formatCoveragePercent formats empirical coverage or unavailable", () => {
  assert.equal(formatCoveragePercent(null), "Không xác định");
  assert.equal(formatCoveragePercent(0.8878), "88,8%");
});

test("getCandidateRoleLabel distinguishes baselines, ML candidates, and champions", () => {
  assert.equal(
    getCandidateRoleLabel({
      model_type: "hist_gradient_boosting",
      display_name: "HGB",
      mae: 100,
      rmse: 120,
      wape: 0.2,
      mae_improvement_pct: 10,
      is_champion: true,
      model_family: "ml",
      selection_role: "validation_champion",
    }),
    "Champion (Validation)",
  );
  assert.equal(
    getCandidateRoleLabel({
      model_type: "ridge",
      display_name: "Ridge",
      mae: 110,
      rmse: 130,
      wape: 0.22,
      mae_improvement_pct: 5,
      is_champion: false,
      model_family: "ml",
      selection_role: "candidate",
    }),
    "Ứng viên ML",
  );
  assert.equal(
    getCandidateRoleLabel({
      model_type: "seasonal_naive",
      display_name: "Seasonal Naive",
      mae: 90,
      rmse: 100,
      wape: 0.18,
      mae_improvement_pct: 20,
      is_champion: false,
      model_family: "baseline",
      selection_role: "baseline",
    }),
    "Baseline",
  );
});

test("isProtocolVerified detects legacy artifacts lacking target-aware-h7-v1", () => {
  assert.equal(isProtocolVerified(null, null, null), false);
  assert.equal(isProtocolVerified(null, null, "target-aware-h7-v1"), true);

  const legacyForecast = {
    interval_status: "LEGACY_UNVERIFIED",
    metrics_summary: { mae: 1, rmse: 1, wape: 0.1, mape: null, test_days: 14 },
  };
  assert.equal(isProtocolVerified(legacyForecast, null), false);

  const verifiedForecast = {
    interval_status: "CALIBRATED",
    metrics_summary: {
      protocol_version: "target-aware-h7-v1",
      mae: 1,
      rmse: 1,
      wape: 0.1,
      mape: null,
      test_days: 14,
    },
  };
  const verifiedEval = {
    evaluation_window: { protocol_version: "target-aware-h7-v1", start: "2026-11-08", end: "2026-11-21", points: 14 },
  };
  assert.equal(isProtocolVerified(verifiedForecast, verifiedEval), true);
});

test("formatForecastLimitation neutralizes frozen benchmark/demo text while preserving operational caveats", () => {
  const neutralized = formatForecastLimitation(
    "Dữ liệu huấn luyện là tập benchmark giả lập, các dự báo cần được đối chiếu thêm trước khi quyết định tồn kho thực tế.",
  );
  assert.doesNotMatch(neutralized, /demo|giả lập|dữ liệu mẫu|benchmark|synthetic/i);
  assert.match(neutralized, /tồn kho/);
  assert.doesNotMatch(formatForecastLimitation("Đánh giá rolling-origin có target chồng lấp"), /rolling-origin|target|embargo/i);

  const unchanged = "Chưa tích hợp biến số khuyến mãi, sự kiện kích cầu hoặc giá vốn sản phẩm.";
  assert.equal(formatForecastLimitation(unchanged), unchanged);
});

test("FORECAST-33B helpers support H=30 protocol, order_count formatting, Croston-SBA, and demand regimes", () => {
  assert.equal(formatForecastValueVi(145, "order_count", "VND"), "145 đơn hàng");
  assert.equal(formatForecastValueVi(38, "quantity", "VND"), "38 đơn vị");
  assert.equal(
    mapForecastMethodLabelVi("croston_sba"),
    "Nhịp cầu ngắt quãng hiệu chỉnh độ chệch",
  );
  assert.equal(mapDemandRegimeLabelVi("intermittent"), "Nhu cầu ngắt quãng theo đợt");
  assert.equal(mapDemandRegimeLabelVi("low_count_sparse"), "Chuỗi thưa giao dịch");
  assert.match(mapPolicyModeLabelVi("baseline_only_sparse"), /chuỗi thưa/i);
  assert.equal(mapAvailabilityBasisLabelVi("deterministic_calendar"), "Lịch tất định");

  assert.equal(
    isScopedProtocolVerified(
      {
        status: "READY",
        protocol_version: "target-aware-h30-multifold-v2",
        interval_status: "CALIBRATED",
      },
      {
        protocol_version: "target-aware-h30-multifold-v2",
      },
    ),
    true,
  );
});

test("MODEL-48 governance helpers map lifecycle, promotion decisions, and monitoring states to plain Vietnamese", () => {
  assert.equal(parseForecastWorkspaceView("registry", false), "registry");
  assert.equal(parseForecastWorkspaceView("registry", true), "forecast");
  assert.equal(parseForecastWorkspaceView("monitoring", true), "monitoring");
  assert.equal(parseForecastWorkspaceView("schedules", true), "forecast");

  assert.equal(
    formatShortSuiteCode("suite_20261125_015345_081834_325dda"),
    "Phiên 25/11-325dda",
  );
  assert.equal(
    mapLifecycleStatusDisplayVi("ACTIVE_CHAMPION").label,
    "Bản chính thức đang chạy",
  );
  assert.equal(
    mapLifecycleStatusDisplayVi("CANDIDATE").label,
    "Ứng viên chờ xét duyệt",
  );
  assert.equal(
    mapPromotionDecisionDisplayVi("NOT_RECOMMENDED_CV_REGRESSION")
      .requiresOverrideAck,
    true,
  );
  assert.equal(
    mapPromotionDecisionDisplayVi("BLOCKED_SOURCE_MISMATCH").canPromoteCleanly,
    false,
  );
  assert.equal(
    mapMonitoringHealthDisplayVi("AWAITING_ACTUALS").shortLabel,
    "Chờ thực tế sau ngày chốt",
  );
  assert.equal(
    mapMonitoringHealthDisplayVi("DATA_FRESHNESS_STALE").shortLabel,
    "Dữ liệu nguồn trễ hạn",
  );
  assert.equal(
    mapMonitoringHealthDisplayVi("MODEL_DEGRADATION").shortLabel,
    "Cần rà soát sai số",
  );
  assert.equal(
    mapGovernanceEventTypeVi("SUITE_ROLLED_BACK"),
    "Khôi phục nguyên tử về phiên trước",
  );
  assert.equal(formatSignedPointsDeltaVi(0.034), "+3,4 điểm %");
  assert.equal(
    formatSignedBiasPctVi(0.125),
    "+12,5% (thấp hơn thực tế)",
  );
});

test("FORECAST-65 helpers map research view, validation badges, and forecast-minus-actual bias labels", () => {
  assert.equal(parseForecastWorkspaceView("research", false), "research");
  assert.equal(parseForecastWorkspaceView("research", true), "research");
  assert.deepEqual(mapValidationBadgeDisplayVi("VALIDATED"), {
    label: "Đã kiểm định",
    variant: "success",
  });
  assert.deepEqual(mapValidationBadgeDisplayVi("NOT_VALIDATED"), {
    label: "Chưa đủ lịch sử kiểm định",
    variant: "warning",
  });
  assert.equal(
    mapSegmentBiasBadgeDisplayVi("OVERFORECAST_TENDENCY").label,
    "Dự báo cao hơn thực tế",
  );
  assert.equal(
    mapSegmentBiasBadgeDisplayVi("UNDERFORECAST_TENDENCY").label,
    "Dự báo thấp hơn thực tế",
  );
  assert.equal(
    formatForecastMinusActualBiasPctVi(0.142),
    "+14,2% (cao hơn thực tế)",
  );
  assert.equal(
    formatForecastMinusActualBiasPctVi(-0.118),
    "-11,8% (thấp hơn thực tế)",
  );
});
