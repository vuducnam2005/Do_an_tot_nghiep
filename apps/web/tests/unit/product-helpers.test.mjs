import assert from "node:assert/strict";
import test from "node:test";
import {
  computeLiveProductMarginPreview,
  formatCatalogActionError,
  formatCatalogPriceVi,
  formatMarginPctVi,
  formatSignedVndVi,
  getAdjustmentTypeLabel,
  getAttentionReasonMeta,
  getInventoryRowActionMeta,
  getMarginBandMeta,
  getPriceAuditFieldLabel,
  getPriceListScopeLabel,
  getProductRowActionMeta,
  getProductStatusMeta,
  validateProductFormValues,
  validateStockAdjustmentValues,
} from "../../src/components/products/product-helpers.ts";

test("formatCatalogPriceVi and metadata helpers return plain Vietnamese labels", () => {
  assert.equal(formatCatalogPriceVi(null), "Chưa khai báo");
  assert.equal(formatCatalogPriceVi(""), "Chưa khai báo");
  assert.equal(formatCatalogPriceVi("145000"), "145.000 ₫");

  assert.equal(getProductStatusMeta("ACTIVE").label, "Đang bán");
  assert.equal(getProductStatusMeta("INACTIVE").label, "Ngừng bán");

  assert.equal(getAttentionReasonMeta("OUT_OF_STOCK").label, "Hết hàng");
  assert.equal(getAttentionReasonMeta("LOW_STOCK").label, "Sắp hết hàng");
  assert.equal(getAttentionReasonMeta("MISSING_SELLING_PRICE").label, "Chưa có giá bán");
  assert.equal(getAttentionReasonMeta("MISSING_COST_PRICE").label, "Chưa có giá vốn");
  assert.equal(getAttentionReasonMeta("SELLING_BELOW_COST").label, "Bán dưới giá gốc");
  assert.equal(getAttentionReasonMeta("LOW_MARGIN_ALERT").label, "Biên lãi mỏng");

  assert.equal(getAdjustmentTypeLabel("INITIAL_IMPORT"), "Nhập tồn ban đầu");
  assert.equal(getAdjustmentTypeLabel("RESTOCK"), "Nhập thêm hàng");
  assert.equal(getAdjustmentTypeLabel("DAMAGE_LOSS"), "Hao hụt / hỏng");
  assert.equal(getAdjustmentTypeLabel("SNAPSHOT_IMPORT"), "Cập nhật từ tệp tồn kho");

  assert.equal(getProductRowActionMeta("NEW").label, "Sản phẩm mới");
  assert.equal(getProductRowActionMeta("REPAIR_UPDATE").label, "Bổ sung thông tin thiếu");
  assert.equal(getProductRowActionMeta("CONFLICT").label, "Xung đột thông tin");

  assert.equal(getInventoryRowActionMeta("NEW_SNAPSHOT").label, "Mốc tồn mới");
  assert.equal(getInventoryRowActionMeta("UPDATE_SNAPSHOT").label, "Cập nhật tồn kho");
  assert.equal(getInventoryRowActionMeta("DUPLICATE_SKIP").label, "Trùng mốc (bỏ qua)");
  assert.equal(getInventoryRowActionMeta("CONFLICT").label, "Xung đột dữ liệu");
});

test("validateProductFormValues rejects invalid product IDs, prices, and negative stock", () => {
  assert.equal(
    validateProductFormValues({
      mode: "create",
      externalProductId: "SP-001",
      productName: "Cà phê rang xay",
      category: "Đồ uống",
      sellingPrice: "120000",
      costPrice: "80000",
      reorderPoint: "10",
      initialStock: "25",
    }),
    null,
  );

  assert.match(
    validateProductFormValues({
      mode: "create",
      externalProductId: "SP 001/bad",
      productName: "Cà phê rang xay",
      category: "Đồ uống",
      sellingPrice: "",
      costPrice: "",
      reorderPoint: "",
      initialStock: "0",
    }) ?? "",
    /Mã sản phẩm/,
  );

  assert.match(
    validateProductFormValues({
      mode: "edit",
      externalProductId: "SP-001",
      productName: "Cà phê rang xay",
      category: "Đồ uống",
      sellingPrice: "120000.123",
      costPrice: "",
      reorderPoint: "",
      initialStock: "0",
    }) ?? "",
    /2 chữ số thập phân/,
  );
});

test("validateStockAdjustmentValues prevents zero delta and negative resulting stock", () => {
  assert.equal(
    validateStockAdjustmentValues({
      currentStock: 10,
      deltaRaw: "-4",
      reason: "Kiểm kê cuối ngày",
    }),
    null,
  );

  assert.match(
    validateStockAdjustmentValues({
      currentStock: 3,
      deltaRaw: "-5",
      reason: "Kiểm kê cuối ngày",
    }) ?? "",
    /nhỏ hơn 0/,
  );

  assert.match(
    validateStockAdjustmentValues({
      currentStock: 10,
      deltaRaw: "0",
      reason: "Kiểm kê cuối ngày",
    }) ?? "",
    /khác 0/,
  );

  assert.match(
    validateStockAdjustmentValues({
      currentStock: 10,
      deltaRaw: "5",
      reason: "a",
    }) ?? "",
    /từ 3 đến 500/,
  );
});

test("formatCatalogActionError maps error codes to plain Vietnamese without leaking internals", () => {
  const notFound = Object.assign(new Error("PRODUCT_NOT_FOUND in PostgreSQL"), {
    status: 404,
    errorCode: "PRODUCT_NOT_FOUND",
  });
  assert.equal(formatCatalogActionError(notFound, "Fallback"), "Không tìm thấy sản phẩm yêu cầu.");

  const insufficient = Object.assign(new Error("Negative stock"), {
    status: 409,
    errorCode: "INSUFFICIENT_STOCK",
  });
  assert.equal(
    formatCatalogActionError(insufficient, "Fallback"),
    "Số lượng tồn kho sau điều chỉnh không thể nhỏ hơn 0.",
  );

  const leaky = new Error("Backend FastAPI lỗi HTTP 503 ở PostgreSQL");
  assert.equal(formatCatalogActionError(leaky, "Không thể tải dữ liệu."), "Không thể tải dữ liệu.");

  assert.equal(getPriceAuditFieldLabel("BASE_SELLING_PRICE"), "Giá bán niêm yết");
  assert.equal(getPriceListScopeLabel("CHANNEL", "Bán lẻ trực tiếp"), "Kênh: Bán lẻ trực tiếp");
  assert.match(
    validateProductFormValues({
      mode: "create",
      externalProductId: "SP-CONV",
      productName: "Sản phẩm test quy đổi",
      category: "Đồ uống",
      sellingPrice: "10000",
      costPrice: "7000",
      reorderPoint: "5",
      initialStock: "10",
      unitConversionFactor: "0",
    }) ?? "",
    /lớn hơn 0/,
  );
});

test("computeLiveProductMarginPreview and margin band helpers compute exact VND profit & bands", () => {
  const loss = computeLiveProductMarginPreview("90000", "100000");
  assert.equal(loss.isComplete, true);
  assert.equal(loss.isLoss, true);
  assert.equal(loss.unitProfit, -10000);
  assert.equal(loss.grossMarginPct, -11.11);
  assert.equal(loss.markupPct, -10);
  assert.equal(loss.marginBand, "LOSS");
  assert.equal(formatSignedVndVi(loss.unitProfit), "−10.000 ₫");
  assert.equal(formatMarginPctVi(loss.grossMarginPct), "−11,11%");
  assert.equal(getMarginBandMeta("LOSS").shortLabel, "Bán lỗ");

  const low = computeLiveProductMarginPreview("100000", "90000");
  assert.equal(low.isLoss, false);
  assert.equal(low.unitProfit, 10000);
  assert.equal(low.grossMarginPct, 10);
  assert.equal(low.marginBand, "LOW_MARGIN");
  assert.equal(getMarginBandMeta("LOW_MARGIN").variant, "warning");

  const healthy = computeLiveProductMarginPreview("200000", "150000");
  assert.equal(healthy.unitProfit, 50000);
  assert.equal(healthy.grossMarginPct, 25);
  assert.equal(healthy.marginBand, "HEALTHY_MARGIN");
  assert.equal(getMarginBandMeta("HEALTHY_MARGIN").variant, "teal");

  const high = computeLiveProductMarginPreview("300000", "180000");
  assert.equal(high.unitProfit, 120000);
  assert.equal(high.grossMarginPct, 40);
  assert.equal(high.markupPct, 66.67);
  assert.equal(high.marginBand, "HIGH_MARGIN");
  assert.equal(formatSignedVndVi(high.unitProfit), "+120.000 ₫");
  assert.equal(getMarginBandMeta("HIGH_MARGIN").variant, "success");

  const missing = computeLiveProductMarginPreview("250000", "");
  assert.equal(missing.isComplete, false);
  assert.equal(missing.isLoss, false);
  assert.equal(missing.unitProfit, null);
  assert.equal(missing.marginBand, "MISSING_COST");
  assert.equal(getMarginBandMeta("MISSING_COST").variant, "neutral");
});
