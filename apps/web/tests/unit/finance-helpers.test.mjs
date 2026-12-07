import assert from "node:assert/strict";
import test from "node:test";
import {
  buildFinanceDeepLink,
  FINANCE_TABS,
  formatCoveragePctVi,
  formatMarginPctVi,
  formatNullableVndOrUnknown,
  formatSignedVndString,
  getCustomerRefundMethodLabel,
  getCustomerRefundStatusMeta,
  getOriginalCostBasisMeta,
  getProfitabilityCoverageMeta,
  getReturnConditionMeta,
  getReturnReasonCategoryLabel,
  normalizeFinanceTab,
} from "../../src/components/finance/finance-helpers.ts";

test("FINANCE-31 missing cost NEVER renders as 0 VND and signed VND handles negative gross profit", () => {
  assert.equal(formatNullableVndOrUnknown(null), "Chưa xác định giá vốn");
  assert.equal(formatNullableVndOrUnknown(undefined), "Chưa xác định giá vốn");
  assert.equal(formatNullableVndOrUnknown(""), "Chưa xác định giá vốn");
  assert.equal(
    formatNullableVndOrUnknown(null, "Chưa đủ giá vốn"),
    "Chưa đủ giá vốn",
  );
  assert.notEqual(formatNullableVndOrUnknown(null), "0 ₫");

  assert.equal(formatSignedVndString("0"), "0 ₫");
  assert.equal(formatSignedVndString("140000"), "140.000 ₫");
  assert.equal(formatSignedVndString("-90000"), "-90.000 ₫");
  assert.equal(formatSignedVndString("2700000.00"), "2.700.000 ₫");
});

test("FINANCE-31 tab normalization enforces RBAC sales:view guard and deep links", () => {
  assert.equal(FINANCE_TABS.length, 3);
  assert.equal(normalizeFinanceTab("returns", true), "returns");
  assert.equal(normalizeFinanceTab("returns", false), "profitability");
  assert.equal(normalizeFinanceTab("valuation", false), "valuation");
  assert.equal(normalizeFinanceTab("unknown", true), "profitability");

  assert.equal(
    buildFinanceDeepLink({
      tab: "returns",
      locationId: "loc_31aa000000000001",
      saleId: "opso_0123456789abcdef0123",
    }),
    "/finance?tab=returns&location_id=loc_31aa000000000001&sale_id=opso_0123456789abcdef0123",
  );
});

test("FINANCE-31 status, coverage, refund, and condition labels stay plain Vietnamese without claiming net profit", () => {
  assert.equal(formatMarginPctVi(null), "Chưa đủ giá vốn");
  assert.equal(formatMarginPctVi(34.15), "34,15%");
  assert.equal(formatMarginPctVi(-12.5), "-12,50%");

  assert.equal(formatCoveragePctVi(null, "NO_SALES_ACTIVITY"), "Chưa phát sinh");
  assert.equal(formatCoveragePctVi(100, "FULL_VERIFIED"), "100,0%");
  assert.equal(formatCoveragePctVi(0, "NO_VERIFIED_COST"), "0,0%");

  assert.equal(getProfitabilityCoverageMeta("FULL_VERIFIED").variant, "success");
  assert.equal(
    getProfitabilityCoverageMeta("PARTIAL_VERIFIED").variant,
    "warning",
  );
  assert.equal(
    getProfitabilityCoverageMeta("NO_VERIFIED_COST").variant,
    "neutral",
  );

  assert.equal(getReturnConditionMeta("RESTOCKABLE").variant, "success");
  assert.equal(getReturnConditionMeta("DAMAGED").variant, "danger");

  assert.match(
    getCustomerRefundMethodLabel("CASH_MANUAL"),
    /thủ công/i,
  );
  assert.match(
    getCustomerRefundMethodLabel("NONE_UNPAID_ORDER"),
    /chưa thu tiền/i,
  );
  assert.equal(
    getCustomerRefundStatusMeta("REFUNDED_MANUAL").variant,
    "success",
  );
  assert.equal(
    getCustomerRefundStatusMeta("PENDING_MANUAL").variant,
    "warning",
  );
  assert.equal(
    getCustomerRefundStatusMeta("NO_REFUND_UNPAID_ORDER").variant,
    "neutral",
  );

  assert.equal(
    getOriginalCostBasisMeta("VERIFIED_WEIGHTED_AVG").variant,
    "success",
  );
  assert.equal(
    getOriginalCostBasisMeta("UNVERIFIED_OPENING_ONLY").variant,
    "neutral",
  );
  assert.match(
    getReturnReasonCategoryLabel("PACKAGING_DAMAGE"),
    /bao bì/i,
  );
});
