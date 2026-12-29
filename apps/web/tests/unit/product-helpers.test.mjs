import assert from "node:assert/strict";
import test from "node:test";
import {
  computeLiveProductMarginPreview,
  formatCatalogActionError,
  formatCatalogPriceVi,
  formatMarginPctVi,
  formatSignedVndVi,
  getMarginBandMeta,
  getDefaultPriceChangeDay,
  getPriceChangeProblem,
  getPricePeriodState,
  getPriceListScopeLabel,
  getProductRowActionMeta,
  getProductStatusMeta,
  formatPackContent,
  getPackConfigErrors,
  getPhotoStatusNote,
  validateProductFormValues,
} from "../../src/components/products/product-helpers.ts";

test("formatCatalogPriceVi and metadata helpers return plain Vietnamese labels", () => {
  assert.equal(formatCatalogPriceVi(null), "Chưa khai báo");
  assert.equal(formatCatalogPriceVi(""), "Chưa khai báo");
  assert.equal(formatCatalogPriceVi("145000"), "145.000 ₫");

  assert.equal(getProductStatusMeta("ACTIVE").label, "Đang bán");
  assert.equal(getProductStatusMeta("INACTIVE").label, "Ngừng bán");

  assert.equal(getProductRowActionMeta("NEW").label, "Sản phẩm mới");
  assert.equal(getProductRowActionMeta("REPAIR_UPDATE").label, "Bổ sung thông tin thiếu");
  assert.equal(getProductRowActionMeta("CONFLICT").label, "Xung đột thông tin");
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
    /Mã tham chiếu/,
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

test("pack helpers describe a pack and point contradictory settings at the right field", () => {
  assert.equal(formatPackContent("Thùng", "24", "Chai"), "1 thùng = 24 chai");
  assert.equal(formatPackContent("Chai", "1", "Chai"), null);

  assert.deepEqual(getPackConfigErrors({ packUnit: "Thùng", baseUnit: "Chai", factor: "24" }), {});
  assert.deepEqual(getPackConfigErrors({ packUnit: "Chai", baseUnit: "Chai", factor: "1" }), {});
  assert.match(getPackConfigErrors({ packUnit: " chai ", baseUnit: "Chai", factor: "24" }).packUnit, /không thể bằng 24 chai/);
  assert.match(getPackConfigErrors({ packUnit: "Thùng", baseUnit: "Chai", factor: "2.5" }).factor, /số nguyên/);
  assert.match(getPackConfigErrors({ packUnit: "Thùng", baseUnit: "Chai", factor: "0" }).factor, /từ 1 trở lên/);

  assert.equal(getPhotoStatusNote("WRONG_PACK"), "Chưa có ảnh đúng quy cách");
  assert.equal(getPhotoStatusNote("OK"), null);
});

test("a list price is past, current or upcoming on the server's day, both ends included", () => {
  const today = "2026-12-24";
  const state = (effective_from, effective_to) => getPricePeriodState({ effective_from, effective_to }, today);
  assert.equal(state("2026-12-01", "2026-12-23"), "past");
  assert.equal(state("2026-12-01", "2026-12-24"), "current");
  assert.equal(state("2026-12-24", null), "current");
  assert.equal(state("2026-12-25", null), "upcoming");
});

test("the proposed day for a price change is always one the server accepts", () => {
  const day = (effective_from, effective_to) =>
    getDefaultPriceChangeDay({ effective_from, effective_to }, "2026-12-31");
  assert.equal(day("2026-12-01", null), "2027-01-01");
  assert.equal(day("2026-12-01", "2026-12-31"), "2026-12-31");
  assert.equal(day("2027-02-01", "2027-02-10"), "2027-02-01");
});

test("a price change is refused on a past day, after the price's last day, or without a reason", () => {
  const check = (input) =>
    getPriceChangeProblem({
      period: { effective_from: "2026-12-01", effective_to: "2026-12-30" },
      today: "2026-12-24",
      from: "2026-12-25",
      reason: "Tăng giá nhập",
      ...input,
    })?.field ?? null;
  assert.equal(check({}), null);
  assert.equal(check({ price: "115000", to: "2026-12-25" }), null);
  assert.equal(check({ from: "2026-12-24" }), null);
  assert.equal(check({ from: "2026-12-23" }), "from");
  assert.equal(check({ from: "" }), "from");
  assert.equal(check({ from: "2026-12-31" }), "from");
  assert.equal(check({ price: "" }), "price");
  assert.equal(check({ price: "115.000" }), "price");
  assert.equal(check({ price: "115000", to: "2026-12-24" }), "to");
  assert.equal(check({ reason: " a " }), "reason");
});
