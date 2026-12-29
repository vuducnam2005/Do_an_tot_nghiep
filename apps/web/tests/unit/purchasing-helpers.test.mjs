import assert from "node:assert/strict";
import test from "node:test";
import {
  getCostSnapshotEventLabelVi,
  getPaymentSettlementLabelVi,
  getPoStatusMeta,
  getReceiptLotErrors,
  getSupplierStatusMeta,
  normalizePurchasingTab,
  previewPurchaseLineConversion,
  previewReceiptEffectiveUnitCost,
} from "../../src/components/purchasing/purchasing-helpers.ts";
import { createClientActionKey } from "../../src/lib/utils.ts";

test("PURCHASE-29 tab normalization and deep link builders behave deterministically", () => {
  assert.equal(normalizePurchasingTab(undefined), "receipts");
  assert.equal(normalizePurchasingTab("RECEIPTS"), "receipts");
  assert.equal(normalizePurchasingTab("disbursements"), "disbursements");
  assert.equal(normalizePurchasingTab("suppliers"), "suppliers");
  assert.equal(normalizePurchasingTab("orders"), "suppliers");
  assert.equal(normalizePurchasingTab("costs"), "suppliers");
  assert.equal(normalizePurchasingTab("other"), "receipts");
});

test("PURCHASE-29 status labels and honest no-AP settlement label match specifications", () => {
  assert.equal(getPoStatusMeta("DRAFT").variant, "neutral");
  assert.equal(getPoStatusMeta("SUBMITTED").variant, "warning");
  assert.equal(getPoStatusMeta("APPROVED").variant, "teal");
  assert.equal(getPoStatusMeta("PARTIALLY_RECEIVED").variant, "warning");
  assert.equal(getPoStatusMeta("RECEIVED").variant, "success");
  assert.equal(getPoStatusMeta("CLOSED").variant, "default");
  assert.equal(getPoStatusMeta("CANCELLED").variant, "danger");

  assert.equal(getSupplierStatusMeta("ACTIVE").label, "Đang hợp tác");
  assert.equal(getSupplierStatusMeta("INACTIVE").variant, "neutral");

  assert.equal(
    getPaymentSettlementLabelVi("PAID"),
    "Đã thanh toán đủ",
  );
  assert.equal(
    getPaymentSettlementLabelVi("PARTIALLY_PAID"),
    "Trả một phần",
  );
  assert.equal(
    getPaymentSettlementLabelVi("UNPAID"),
    "Đang nợ NCC",
  );
  assert.equal(
    getPaymentSettlementLabelVi("UNTRACKED_NO_AP_SCOPE"),
    "Chưa theo dõi TT",
  );
  assert.equal(
    getCostSnapshotEventLabelVi("RECEIPT_COSTED").variant,
    "success",
  );
  assert.equal(
    getCostSnapshotEventLabelVi("VENDOR_RETURN_COST_REVERSAL").variant,
    "warning",
  );
});

test("PURCHASE-29 conversion, MOQ/multiple validation, and receipt effective unit cost work accurately", () => {
  const validLine = previewPurchaseLineConversion({
    orderedPurchaseQty: 2,
    conversionFactor: 12,
    unitPricePurchase: 240000,
    moqPurchaseUnits: 2,
    orderMultiplePurchaseUnits: 2,
  });
  assert.equal(validLine.orderedBaseQty, 24);
  assert.equal(validLine.contractBaseUnitCost, 20000);
  assert.equal(validLine.lineOrderedAmount, 480000);
  assert.equal(validLine.validationErrorVi, null);

  const belowMoq = previewPurchaseLineConversion({
    orderedPurchaseQty: 1,
    conversionFactor: 12,
    unitPricePurchase: 240000,
    moqPurchaseUnits: 2,
    orderMultiplePurchaseUnits: 1,
  });
  assert.match(belowMoq.validationErrorVi ?? "", /tối thiểu/i);

  const invalidMultiple = previewPurchaseLineConversion({
    orderedPurchaseQty: 3,
    conversionFactor: 12,
    unitPricePurchase: 240000,
    moqPurchaseUnits: 2,
    orderMultiplePurchaseUnits: 2,
  });
  assert.match(invalidMultiple.validationErrorVi ?? "", /bội số/i);

  // 12 accepted base units (1 Thung at 252,000 + 12,000 landed cost = 264,000 -> 22,000/Hop)
  const receiptCost = previewReceiptEffectiveUnitCost({
    acceptedBaseQty: 12,
    conversionFactor: 12,
    actualUnitPricePurchase: 252000,
    landedExtraCostAmount: 12000,
  });
  assert.equal(receiptCost.totalLineCost, 264000);
  assert.equal(receiptCost.effectiveUnitCost, 22000);

  const key = createClientActionKey("grn");
  assert.ok(key.startsWith("grn-"));
});

test("receipt lots are checked beside the field before anything is saved", () => {
  const lot = (over = {}) => ({
    lot_code: "LO-A",
    quantity: "6",
    manufactured_date: "",
    expiry_date: "2027-01-31",
    expiry_date_type: "EXPIRY",
    ...over,
  });
  const check = (lots, expiryRequired = false, accepted = 10) =>
    getReceiptLotErrors({ accepted, lots, expiryRequired });

  assert.deepEqual(check([]), { line: "", lots: [] });
  assert.deepEqual(check([lot()]), { line: "", lots: [{}] });
  assert.match(check([], true).line, /đủ 10 đơn vị/);
  assert.match(check([lot({ quantity: "11" })]).line, /vượt số thực nhận 10/);
  assert.equal(check([lot(), lot({ lot_code: " lo-a ", quantity: "4" })]).lots[1].lot_code, "Mã lô bị lặp.");
  assert.equal(
    check([lot({ quantity: "10", expiry_date: "" })], true).lots[0].expiry_date,
    "Sản phẩm này bắt buộc có hạn dùng.",
  );
  assert.equal(
    check([lot({ manufactured_date: "2027-02-01" })]).lots[0].expiry_date,
    "Hạn dùng phải sau ngày sản xuất.",
  );
});
