import assert from "node:assert/strict";
import test from "node:test";
import {
  buildDecisionUrl,
  classifyDecisionGovernanceError,
  classifyRecommendationsError,
  formatAverageDailyUnits,
  formatDaysOfCover,
  formatRulePercent,
  getAuditEventLabel,
  getDecisionClassificationBadge,
  getEvaluationStatusMeta,
  getExecutionModeMeta,
  getExecutionStatusLabel,
  getForecastSummaryStatusMeta,
  getInventoryStatusBanner,
  getOutcomeVerdictMeta,
  getOverviewStatusMeta,
  getPriorityTierMeta,
  getProductAlertBadgeMeta,
  getProposalStatusMeta,
  getProposalTypeLabel,
  getReasonCodeLabel,
  getRiskLevelMeta,
  getRuleStatusMeta,
  normalizeWindowDays,
  parseDecisionTabParam,
  splitRulesByActivation,
} from "../../src/components/decisions/decision-helpers.ts";

test("formatRulePercent preserves exact scale and distinguishes 0 from null", () => {
  assert.equal(formatRulePercent(13.75, { signed: true }), "+13,75%");
  assert.equal(formatRulePercent(-10, { signed: true }), "-10,00%");
  assert.equal(formatRulePercent(0, { signed: true }), "0,00%");
  assert.equal(formatRulePercent(-0.001, { signed: true }), "0,00%");
  assert.equal(formatRulePercent(40.5), "40,50%");
  assert.equal(formatRulePercent(null), "Chưa đủ căn cứ");
  assert.equal(formatRulePercent(undefined), "Chưa đủ căn cứ");
});

test("status, reason, and classification badges map accurately", () => {
  assert.equal(getRuleStatusMeta("TRIGGERED").label, "Cần xem xét");
  assert.equal(getRuleStatusMeta("NOT_TRIGGERED").label, "Chưa kích hoạt");
  assert.equal(getRuleStatusMeta("INSUFFICIENT_DATA").label, "Chưa đủ dữ liệu");
  assert.equal(getRuleStatusMeta("NOT_APPLICABLE").label, "Không áp dụng");

  assert.equal(getOverviewStatusMeta("EMPTY", 0).label, "Chưa có dữ liệu");
  assert.equal(getOverviewStatusMeta("PARTIAL", 1).label, "Đủ dữ liệu một phần");
  assert.equal(getOverviewStatusMeta("READY", 2).label, "Có dấu hiệu cần xem xét");
  assert.equal(
    getOverviewStatusMeta("READY", 0).label,
    "Chưa có biến động bất thường",
  );

  assert.match(getReasonCodeLabel("INCOMPLETE_CURRENT_PERIOD") ?? "", /Kỳ hiện tại/);
  assert.match(getReasonCodeLabel("CATEGORY_FILTER_ACTIVE") ?? "", /danh mục/);
  assert.equal(getReasonCodeLabel(null), null);

  const demoBadge = getDecisionClassificationBadge("DEMO_SYNTHETIC_DATA");
  const realBadge = getDecisionClassificationBadge("REAL_DATA");
  const extBadge = getDecisionClassificationBadge("EXTERNAL_RESEARCH_DATA");

  assert.equal(demoBadge.variant, "teal");
  assert.equal(demoBadge.label, "Nguồn dữ liệu phân tích");
  assert.equal(realBadge.variant, "success");
  assert.equal(realBadge.label, "Nguồn dữ liệu vận hành");
  assert.equal(extBadge.variant, "default");
  assert.equal(extBadge.label, "Nguồn dữ liệu nghiên cứu");
  for (const badge of [demoBadge, realBadge, extBadge]) {
    assert.doesNotMatch(badge.label, /demo|giả lập|dữ liệu mẫu|synthetic|mock/i);
  }
});

test("splitRulesByActivation separates triggered items and normalizeWindowDays validates", () => {
  const sampleRules = [
    {
      rule_id: "R1",
      rule_code: "REVENUE_DECLINE",
      title: "R1",
      status: "NOT_TRIGGERED",
      reason_code: null,
      severity: "INFO",
      metric_name: "revenue_change_percent",
      threshold_label: "<= -10%",
      threshold_value: -10,
      observed_value: 13.75,
      summary: "ok",
      suggested_actions: [],
      limitations: [],
      evidence: null,
    },
    {
      rule_id: "R2",
      rule_code: "PRODUCT_REVENUE_CONCENTRATION",
      title: "R2",
      status: "TRIGGERED",
      reason_code: null,
      severity: "WARNING",
      metric_name: "top_product_revenue_share_percent",
      threshold_label: ">= 40%",
      threshold_value: 40,
      observed_value: 45,
      summary: "triggered",
      suggested_actions: ["check"],
      limitations: ["limit"],
      evidence: null,
    },
  ];
  const split = splitRulesByActivation(sampleRules);
  assert.equal(split.triggered.length, 1);
  assert.equal(split.triggered[0].rule_id, "R2");
  assert.equal(split.remaining.length, 1);
  assert.equal(split.remaining[0].rule_id, "R1");

  assert.equal(normalizeWindowDays(14), 14);
  assert.equal(normalizeWindowDays("30"), 30);
  assert.equal(normalizeWindowDays(99), 7);
});

test("classifyRecommendationsError handles backend error codes safely", () => {
  const invalidCtx = classifyRecommendationsError({
    errorCode: "DECISION_CONTEXT_INVALID",
    message: "Dữ liệu kỳ phân tích không nhất quán.",
  });
  assert.equal(invalidCtx.title, "Dữ liệu kỳ đối chiếu chưa nhất quán");
  assert.equal(invalidCtx.isRetryable, true);

  const unreachable = classifyRecommendationsError({
    errorCode: "BACKEND_UNREACHABLE",
    message: "Không thể kết nối máy chủ.",
  });
  assert.equal(unreachable.title, "Không thể kết nối máy chủ");
});

test("inventory-aware decision helpers format zero sales, days of cover, and banners cleanly", () => {
  assert.equal(formatDaysOfCover(null, 0), "Chưa phát sinh bán");
  assert.equal(formatDaysOfCover(null, 5), "Chưa đủ dữ liệu");
  assert.equal(formatDaysOfCover(4.2, 10), "4,2 ngày");
  assert.equal(formatAverageDailyUnits(1.5), "1,50 / ngày");

  assert.equal(
    getProductAlertBadgeMeta("CRITICAL", "HIGH_DEMAND_LOW_STOCK").variant,
    "danger",
  );
  assert.equal(
    getProductAlertBadgeMeta("WARNING", "BELOW_REORDER_POINT").variant,
    "warning",
  );
  assert.equal(
    getProductAlertBadgeMeta("INFO", "SLOW_MOVING_HIGH_STOCK").variant,
    "teal",
  );

  assert.equal(
    getInventoryStatusBanner({
      status: "READY",
      has_snapshot: true,
      provenance_status: "MATCHED",
      provenance_message: null,
      snapshot_date: null,
      total_active_products: 1,
      total_catalog_products: 1,
      total_on_hand_units: 10,
      locations_count: 1,
      out_of_stock_count: 0,
      low_stock_count: 0,
      attention_count: 0,
      high_stock_count: 0,
      missing_data_count: 0,
      unmatched_sales_products_count: 0,
    }),
    null,
  );
  const noSnap = getInventoryStatusBanner({
    status: "NO_INVENTORY_SNAPSHOT",
    has_snapshot: false,
    provenance_status: "MATCHED",
    provenance_message: null,
    snapshot_date: null,
    total_active_products: 1,
    total_catalog_products: 1,
    total_on_hand_units: null,
    locations_count: 0,
    out_of_stock_count: 0,
    low_stock_count: 0,
    attention_count: 0,
    high_stock_count: 0,
    missing_data_count: 1,
    unmatched_sales_products_count: 0,
  });
  assert.ok(noSnap);
  assert.match(noSnap.message, /không tự suy tồn kho/i);

  assert.equal(
    getForecastSummaryStatusMeta({
      status: "SOURCE_MISMATCH",
      forecast_horizon: null,
      forecast_start_date: null,
      forecast_end_date: null,
      cutoff_date: null,
      total_forecast_revenue: null,
      currency: null,
      data_classification: null,
      source_fingerprint: null,
      message: "Mismatch",
    }).badgeVariant,
    "warning",
  );
});

test("DECISION-50 governance, ranking, outcome, URL, and error helpers work cleanly", () => {
  assert.equal(parseDecisionTabParam(null), "alerts");
  assert.equal(parseDecisionTabParam("anomalies"), "anomalies");
  assert.equal(parseDecisionTabParam("inbox"), "inbox");
  assert.equal(parseDecisionTabParam("proposals"), "proposals");
  assert.equal(parseDecisionTabParam("outcomes"), "outcomes");
  assert.equal(parseDecisionTabParam("unknown"), "alerts");

  assert.equal(buildDecisionUrl({ tab: "alerts" }), "/decisions");
  assert.equal(buildDecisionUrl({ tab: "anomalies" }), "/decisions?tab=anomalies");
  assert.equal(buildDecisionUrl({ tab: "inbox" }), "/decisions?tab=inbox");
  assert.equal(
    buildDecisionUrl({ tab: "proposals", proposalId: "dprop_0123456789abcdef" }),
    "/decisions?tab=proposals&proposal_id=dprop_0123456789abcdef",
  );

  assert.equal(getProposalStatusMeta("PENDING_APPROVAL").variant, "warning");
  assert.equal(getProposalStatusMeta("APPROVED").variant, "success");
  assert.equal(getProposalStatusMeta("REJECTED").variant, "danger");

  assert.equal(getPriorityTierMeta("P1_CRITICAL").variant, "danger");
  assert.equal(getRiskLevelMeta("LOW").variant, "success");
  assert.equal(getExecutionModeMeta("DRAFT_ONLY_UNSUPPORTED_DOMAIN").variant, "neutral");
  assert.equal(getExecutionStatusLabel("EXECUTED_AS_PLANNED"), "Thực hiện đúng kế hoạch");
  assert.equal(getEvaluationStatusMeta("OBSERVATIONAL_READY").variant, "teal");
  assert.equal(getOutcomeVerdictMeta("POSITIVE_OBSERVED").variant, "success");
  assert.equal(getAuditEventLabel("APPROVED"), "Phê duyệt quyết định");
  assert.match(getProposalTypeLabel("PRICE_ADJUSTMENT"), /Điều chỉnh giá/);

  const staleErr = classifyDecisionGovernanceError({ errorCode: "DECISION_EVIDENCE_STALE" });
  assert.match(staleErr, /đồng bộ phiên bản mới/i);
  const capErr = classifyDecisionGovernanceError({
    errorCode: "DECISION_ACTION_CAPABILITY_NOT_READY",
  });
  assert.match(capErr, /chỉ lưu tham khảo/i);
});
