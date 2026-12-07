import assert from "node:assert/strict";
import test from "node:test";
import {
  buildReplenishmentUrl,
  formatSuggestedQuantityVi,
  getBlockingReasonLabelVi,
  getDraftDocStatusMeta,
  getEligibilityMeta,
  getExecutionStatusMeta,
  getPlanEventLabelVi,
  getPlanStatusMeta,
  getPriorityMeta,
  getRiskFlagLabelVi,
  getRiskLevelMeta,
  getServiceLevelZHintVi,
  getVersionChangeLabelVi,
  mapScopeModeLabelVi,
  mapServiceLevelShortVi,
  parseNonNegativeIntInput,
  parseReplenishmentTab,
} from "../../src/components/replenishment/replenishment-helpers.ts";
import { containsTechnicalTerms } from "../../src/lib/plain-language.ts";

test("parseReplenishmentTab and buildReplenishmentUrl preserve clean query state", () => {
  assert.equal(parseReplenishmentTab(null), "simulator");
  assert.equal(parseReplenishmentTab("invalid"), "simulator");
  assert.equal(parseReplenishmentTab("plans"), "plans");

  assert.equal(buildReplenishmentUrl({ tab: "simulator" }), "/replenishment");
  assert.equal(
    buildReplenishmentUrl({
      tab: "plans",
      planId: "rpln_0123456789abcdef0123",
      locationId: "loc_0123456789abcdef",
    }),
    "/replenishment?tab=plans&plan_id=rpln_0123456789abcdef0123&location_id=loc_0123456789abcdef",
  );
});

test("formatSuggestedQuantityVi strictly returns 'Chưa đủ thông tin' when abstained or null (never 0)", () => {
  assert.equal(formatSuggestedQuantityVi(null, "Gói", false), "Chưa đủ thông tin");
  assert.equal(formatSuggestedQuantityVi(undefined, "Gói", false), "Chưa đủ thông tin");
  assert.equal(formatSuggestedQuantityVi(0, "Gói", true), "Chưa đủ thông tin");
  assert.equal(formatSuggestedQuantityVi(12, "Gói", false), "12 Gói");
});

test("parseNonNegativeIntInput validates integer VND and quantity inputs", () => {
  assert.deepEqual(parseNonNegativeIntInput("  "), { ok: true, value: null });
  assert.deepEqual(parseNonNegativeIntInput("0"), { ok: true, value: 0 });
  assert.deepEqual(parseNonNegativeIntInput("15000000"), {
    ok: true,
    value: 15_000_000,
  });
  assert.equal(parseNonNegativeIntInput("-5").ok, false);
  assert.equal(parseNonNegativeIntInput("12.5").ok, false);
  assert.equal(parseNonNegativeIntInput("abc").ok, false);
});

test("replenishment Vietnamese status, eligibility, blocking, and risk labels contain zero technical jargon", () => {
  const labels = [
    mapScopeModeLabelVi("LOCATION"),
    mapScopeModeLabelVi("CHAIN_SKU"),
    mapServiceLevelShortVi("SL_80"),
    mapServiceLevelShortVi("SL_90"),
    mapServiceLevelShortVi("SL_95"),
    getServiceLevelZHintVi("SL_80"),
    getServiceLevelZHintVi("SL_90"),
    getServiceLevelZHintVi("SL_95"),
    getPlanStatusMeta("DRAFT").label,
    getPlanStatusMeta("PENDING_APPROVAL").label,
    getPlanStatusMeta("APPROVED").label,
    getPlanStatusMeta("REJECTED").label,
    getExecutionStatusMeta("NOT_EXECUTED").label,
    getExecutionStatusMeta("DRAFTS_CREATED").label,
    getDraftDocStatusMeta("DRAFT").label,
    getDraftDocStatusMeta("IN_TRANSIT").label,
    getDraftDocStatusMeta("RECEIVED").label,
    getEligibilityMeta("RECOMMENDED_MIXED").label,
    getEligibilityMeta("RECOMMENDED_TRANSFER").label,
    getEligibilityMeta("RECOMMENDED_BUY").label,
    getEligibilityMeta("BUDGET_DEFERRED").label,
    getEligibilityMeta("ABSTAINED_MISSING_INPUTS").label,
    getBlockingReasonLabelVi("MISSING_VERIFIED_LOCATION_MAPPING"),
    getBlockingReasonLabelVi("INSUFFICIENT_QUANTITY_FORECAST_HISTORY"),
    getBlockingReasonLabelVi("MISSING_SUPPLIER_TERMS"),
    getRiskFlagLabelVi("STOCKOUT_IMMINENT"),
    getRiskFlagLabelVi("HIGH_MOQ_OR_MULTIPLE_ROUNDING_UPLIFT"),
    getRiskFlagLabelVi("BUDGET_TRIMMED_OR_DEFERRED"),
    getPriorityMeta("P1_CRITICAL").label,
    getRiskLevelMeta("HIGH").label,
    getVersionChangeLabelVi("MANAGER_ADJUSTMENT"),
    getPlanEventLabelVi("DRAFTS_GENERATED"),
  ];

  for (const label of labels) {
    assert.ok(label.length > 0);
    assert.equal(
      containsTechnicalTerms(label),
      false,
      `Expected plain Vietnamese without technical terms: ${label}`,
    );
  }

  assert.equal(mapServiceLevelShortVi("SL_80"), "Mức phục vụ 80% — Tiết kiệm vốn");
  assert.equal(mapServiceLevelShortVi("SL_90"), "Mức phục vụ 90% — Tiêu chuẩn");
  assert.equal(mapServiceLevelShortVi("SL_95"), "Mức phục vụ 95% — Ưu tiên đủ hàng");
});
