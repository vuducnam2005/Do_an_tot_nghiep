import assert from "node:assert/strict";
import test from "node:test";
import {
  buildInventoryDeepLink,
  computeTotalOwnedUnits,
  formatSignedDeltaVi,
  formatStockoutRateVi,
  getAdjustmentDocStatusMeta,
  getAdjustmentDocTypeMeta,
  getBalanceStockStatusMeta,
  getCostCoverageMeta,
  getCutoverMappingLabel,
  getCutoverReconcileMeta,
  getCutoverStatusMeta,
  getDiscrepancyResolutionLabel,
  getMovementTypeMeta,
  getStocktakeStatusMeta,
  getTransferStatusMeta,
  verifyBalanceEquation,
} from "../../src/components/inventory/inventory-helpers.ts";

test("STOCK-28 equation & conservation helpers validate stock invariants", () => {
  assert.equal(verifyBalanceEquation(20, -8, 12), true);
  assert.equal(verifyBalanceEquation(20, -8, 20), false);
  assert.equal(computeTotalOwnedUnits(28, 12), 40);

  assert.equal(formatSignedDeltaVi(5), "+5");
  assert.equal(formatSignedDeltaVi(-3), "-3");
  assert.equal(formatSignedDeltaVi(0), "0");

  assert.equal(formatStockoutRateVi(null), "Chưa có dữ liệu");
  assert.equal(formatStockoutRateVi(12.5), "12,5%");
});

test("STOCK-28 Vietnamese status & type formatters cover all enum values cleanly", () => {
  assert.equal(getBalanceStockStatusMeta("OUT_OF_STOCK").variant, "danger");
  assert.equal(getBalanceStockStatusMeta("LOW_STOCK").variant, "warning");
  assert.equal(getBalanceStockStatusMeta("IN_STOCK").variant, "success");
  assert.equal(getBalanceStockStatusMeta("THRESHOLD_NOT_SET").variant, "neutral");

  assert.equal(getMovementTypeMeta("OPENING_CUTOVER").label, "Mở sổ đầu kỳ");
  assert.equal(getMovementTypeMeta("TRANSFER_OUT").label, "Xuất chuyển kho");
  assert.equal(getMovementTypeMeta("TRANSFER_IN").label, "Nhận chuyển kho");
  assert.equal(
    getMovementTypeMeta("TRANSFER_RETURN_IN").label,
    "Hoàn trả kho xuất",
  );
  assert.equal(getMovementTypeMeta("DAMAGE_LOSS").label, "Xuất hủy hư hỏng");
  assert.equal(getMovementTypeMeta("REVERSAL_IN").label, "Đảo bút toán (tăng)");
  assert.equal(getMovementTypeMeta("REVERSAL_OUT").label, "Đảo bút toán (giảm)");
  assert.equal(getMovementTypeMeta("PURCHASE_RECEIPT").label, "Nhập mua nhà cung cấp");
  assert.equal(getMovementTypeMeta("PURCHASE_RECEIPT").variant, "success");
  assert.equal(getMovementTypeMeta("VENDOR_RETURN_OUT").label, "Xuất trả nhà cung cấp");
  assert.equal(getMovementTypeMeta("VENDOR_RETURN_OUT").variant, "warning");
  assert.equal(getMovementTypeMeta("SALE_ISSUE").label, "Xuất bán hàng");
  assert.equal(getMovementTypeMeta("SALE_ISSUE").variant, "default");
  assert.equal(
    getMovementTypeMeta("CUSTOMER_RETURN_RESTOCK").label,
    "Nhập lại hàng khách trả",
  );
  assert.equal(getMovementTypeMeta("CUSTOMER_RETURN_RESTOCK").variant, "success");
  assert.equal(
    getMovementTypeMeta("CUSTOMER_RETURN_DAMAGED_IN").label,
    "Nhận hàng khách trả hỏng",
  );
  assert.equal(
    getMovementTypeMeta("CUSTOMER_RETURN_DAMAGE_WRITEOFF").label,
    "Xuất hủy hàng khách trả lỗi",
  );
  assert.equal(
    getMovementTypeMeta("CUSTOMER_RETURN_DAMAGE_WRITEOFF").variant,
    "danger",
  );

  assert.equal(getCostCoverageMeta("FULL_VERIFIED").variant, "success");
  assert.equal(getCostCoverageMeta("PARTIAL_OPENING_UNVERIFIED").variant, "warning");
  assert.equal(getCostCoverageMeta("UNVERIFIED_OPENING_ONLY").variant, "neutral");

  assert.equal(getTransferStatusMeta("DRAFT").label, "Phiếu nháp");
  assert.equal(getTransferStatusMeta("IN_TRANSIT").label, "Đang vận chuyển");
  assert.equal(
    getTransferStatusMeta("PARTIALLY_RECEIVED").label,
    "Đã nhận một phần",
  );
  assert.equal(getTransferStatusMeta("RECEIVED").label, "Đã nhận đủ");

  assert.equal(
    getDiscrepancyResolutionLabel("WRITE_OFF_TRANSIT_LOSS"),
    "Hủy hao hụt đường đi",
  );
  assert.equal(
    getDiscrepancyResolutionLabel("RETURN_TO_SOURCE"),
    "Hoàn trả kho xuất",
  );

  assert.equal(getStocktakeStatusMeta("DRAFT").label, "Đang đếm (nháp)");
  assert.equal(getStocktakeStatusMeta("POSTED").label, "Đã chốt sổ");

  assert.equal(
    getAdjustmentDocTypeMeta("DAMAGE_WRITE_OFF").variant,
    "danger",
  );
  assert.equal(
    getAdjustmentDocTypeMeta("REVERSAL").variant,
    "teal",
  );
  assert.equal(
    getAdjustmentDocStatusMeta("REVERSED").label,
    "Đã đảo bút toán",
  );

  assert.equal(getCutoverStatusMeta("APPLIED").variant, "success");
  assert.equal(getCutoverReconcileMeta("RECONCILED_OK").variant, "success");
  assert.equal(getCutoverReconcileMeta("MISMATCH_BLOCKED").variant, "danger");
  assert.match(getCutoverMappingLabel("UNMAPPED_TO_UNKNOWN"), /chưa xác định/i);

  assert.equal(
    buildInventoryDeepLink({
      tab: "transfers",
      locationId: "loc_a280000111223344",
    }),
    "/inventory?tab=transfers&location_id=loc_a280000111223344",
  );
});
