import assert from "node:assert/strict";
import test from "node:test";
import {
  getCustomerNameProblem,
  getReceiptAmountProblem,
  getSaleCollectionMeta,
  getSaleDateProblem,
  getSaleDateState,
  getTypedCustomerName,
  readCustomerNameProblem,
  readSaleDateProblem,
  formatDecimalVnd,
  getCostBasisAtIssueLabel,
  getImportStatusMeta,
  getManualPaymentMethodLabel,
  getManualPaymentStatusMeta,
  getNextPollDelayMs,
  getOperationalPublishStatusMeta,
  getOperationalSaleStatusMeta,
  getOrderActionMeta,
  getOrderOriginMeta,
  getPriceSourceLabel,
  getPublishStatusMeta,
  getSalesChannelLabel,
  isImportBatchTerminal,
  isOperationalSalePublishTerminal,
  MAX_CSV_UPLOAD_BYTES,
  MAX_XLSX_UPLOAD_BYTES,
  validateSalesFileCandidate,
} from "../../src/components/sales/sales-helpers.ts";
import { formatFileSizeVi } from "../../src/lib/formatters/retail.ts";

const BANNED_UI_SUBSTRINGS = ["demo", "giả lập", "dữ liệu mẫu", "synthetic", "mock"];

test("formatDecimalVnd renders exact integer VND without float rounding drift", () => {
  assert.equal(formatDecimalVnd("0"), "0 ₫");
  assert.equal(formatDecimalVnd("150000"), "150.000 ₫");
  assert.equal(formatDecimalVnd("9007199254740993"), "9.007.199.254.740.993 ₫");
  assert.equal(formatDecimalVnd("125000", "vnd"), "125.000 ₫");
  assert.equal(formatDecimalVnd("invalid"), "invalid VND");
});

test("formatFileSizeVi formats bytes, kilobytes, and megabytes cleanly", () => {
  assert.equal(formatFileSizeVi(512), "512 B");
  assert.equal(formatFileSizeVi(2048), "2,0 KB");
  assert.equal(formatFileSizeVi(MAX_CSV_UPLOAD_BYTES), "2,00 MB");
});

test("status and action badges provide clean Vietnamese copy without banned terms", () => {
  const metas = [
    getImportStatusMeta("PREVIEW_VALID"),
    getImportStatusMeta("PREVIEW_INVALID"),
    getImportStatusMeta("QUEUED"),
    getImportStatusMeta("COMMITTING"),
    getImportStatusMeta("COMMITTED"),
    getImportStatusMeta("FAILED_COMMIT"),
    getPublishStatusMeta("NOT_STARTED"),
    getPublishStatusMeta("PENDING"),
    getPublishStatusMeta("PUBLISHING"),
    getPublishStatusMeta("PUBLISHED"),
    getPublishStatusMeta("FAILED_PUBLISH"),
    getOrderActionMeta("NEW"),
    getOrderActionMeta("DUPLICATE_SKIP"),
    getOrderActionMeta("CONFLICT"),
  ];

  for (const meta of metas) {
    assert.ok(meta.label.length > 0);
    const lower = meta.label.toLowerCase();
    for (const banned of BANNED_UI_SUBSTRINGS) {
      assert.equal(lower.includes(banned), false, `Found banned copy "${banned}" in "${meta.label}"`);
    }
  }
  assert.equal(getImportStatusMeta("COMMITTED").label, "Đã lưu giao dịch");
  assert.equal(getPublishStatusMeta("PUBLISHED").label, "Đã cập nhật báo cáo");
});

test("isImportBatchTerminal and polling backoff work across worker lifecycle states", () => {
  const baseBatch = {
    import_id: "imp_0123456789abcdef",
    filename: "sales.csv",
    source_profile: "standard_retail_vnd",
    source_label: "Nguồn bán hàng chuẩn (VND)",
    source_namespace: "operational_sales",
    data_classification: "DEMO_SYNTHETIC_DATA",
    currency: "VND",
    file_checksum_sha256: "abc",
    file_size_bytes: 120,
    import_status: "QUEUED",
    publish_status: "PENDING",
    total_rows: 2,
    valid_rows: 2,
    error_rows: 0,
    warning_count: 0,
    total_orders_in_file: 1,
    new_orders_count: 1,
    duplicate_orders_count: 0,
    conflict_orders_count: 0,
    inserted_orders_count: 0,
    inserted_items_count: 0,
    skipped_duplicate_orders_count: 0,
    error_code: null,
    error_message: null,
    gold_run_id: null,
    snapshot_id: null,
    snapshot_watermark: null,
    created_by_username: "admin",
    can_commit: false,
    can_retry: false,
    created_at: "2026-11-22T10:00:00Z",
    committed_at: null,
    published_at: null,
  };

  assert.equal(isImportBatchTerminal(baseBatch), false);
  assert.equal(
    isImportBatchTerminal({ ...baseBatch, import_status: "COMMITTED", publish_status: "PUBLISHING" }),
    false,
  );
  assert.equal(
    isImportBatchTerminal({ ...baseBatch, import_status: "FAILED_COMMIT", publish_status: "NOT_STARTED" }),
    true,
  );
  assert.equal(
    isImportBatchTerminal({ ...baseBatch, import_status: "COMMITTED", publish_status: "PUBLISHED" }),
    true,
  );
  assert.equal(
    isImportBatchTerminal({ ...baseBatch, import_status: "COMMITTED", publish_status: "FAILED_PUBLISH" }),
    true,
  );

  assert.equal(getNextPollDelayMs(0), 500);
  assert.equal(getNextPollDelayMs(3), 1800);
  assert.equal(getNextPollDelayMs(99), 3000);
});

test("validateSalesFileCandidate supports CSV and XLSX while blocking macros and oversize uploads", () => {
  assert.equal(validateSalesFileCandidate({ name: "sales_nov.csv", size: 256 }), null);
  assert.equal(validateSalesFileCandidate({ name: "sales_nov.xlsx", size: 1024 }), null);
  assert.match(
    validateSalesFileCandidate({ name: "macro.xlsm", size: 512 }) ?? "",
    /macro/i,
  );
  assert.match(
    validateSalesFileCandidate({ name: "big.xlsx", size: MAX_XLSX_UPLOAD_BYTES + 1 }) ?? "",
    /1,5 MB/,
  );
});

test("SALES-30 operational sales helpers map statuses, manual payment, price sources, and publish finality cleanly", () => {
  assert.equal(
    getOperationalSaleStatusMeta("DRAFT").label,
    "Đơn nháp (chưa xuất kho)",
  );
  assert.equal(
    getOperationalSaleStatusMeta("CONFIRMED").label,
    "Đã xác nhận & xuất kho",
  );
  assert.equal(
    getOperationalSaleStatusMeta("CANCELLED").label,
    "Đã hủy đơn nháp",
  );

  assert.equal(
    getOperationalPublishStatusMeta("PUBLISHED").label,
    "Đã đồng bộ Tổng quan",
  );
  assert.equal(isOperationalSalePublishTerminal("PENDING"), false);
  assert.equal(isOperationalSalePublishTerminal("PUBLISHING"), false);
  assert.equal(isOperationalSalePublishTerminal("PUBLISHED"), true);
  assert.equal(isOperationalSalePublishTerminal("FAILED_PUBLISH"), true);

  assert.equal(getManualPaymentMethodLabel("CASH_MANUAL"), "Tiền mặt tại quầy");
  assert.match(getManualPaymentMethodLabel("BANK_TRANSFER_MANUAL"), /thủ công/i);
  assert.equal(
    getManualPaymentStatusMeta("PAID_MANUAL").label,
    "Đã thu tiền (thủ công)",
  );
  assert.equal(getManualPaymentStatusMeta("UNPAID_MANUAL").variant, "warning");

  assert.equal(getPriceSourceLabel("LOCATION_PRICE_LIST"), "Bảng giá cửa hàng");
  assert.equal(getPriceSourceLabel("MANUAL_OVERRIDE"), "Giá điều chỉnh tại quầy");
  assert.match(
    getCostBasisAtIssueLabel("VERIFIED_WEIGHTED_AVG"),
    /xác thực/i,
  );
  assert.match(
    getCostBasisAtIssueLabel("UNVERIFIED_OPENING_ONLY"),
    /mở sổ/i,
  );

  assert.equal(
    getOrderOriginMeta("OPERATIONAL_POS").label,
    "Đơn bán mới tại quầy",
  );
  assert.equal(
    getOrderOriginMeta("HISTORICAL_IMPORT").label,
    "Tệp nhập lịch sử",
  );
});

test("online channel codes read as words, store names stay", () => {
  assert.equal(getSalesChannelLabel("ONLINE_STOREFRONT"), "Cửa hàng trực tuyến");
  assert.equal(getSalesChannelLabel("ONLINE_SANDBOX_TEST"), "Đơn thử trực tuyến");
  assert.equal(getSalesChannelLabel("Cơ sở Phố Xốm"), "Cơ sở Phố Xốm");
});

test("sale date: today, future, and the past with and without the right", () => {
  const today = "2026-12-23";
  assert.equal(getSaleDateState(today, today, false), "today");
  assert.equal(getSaleDateState("2026-12-24", today, true), "future");
  assert.equal(getSaleDateState("2099-01-01", today, true), "future");
  assert.equal(getSaleDateState("2026-12-22", today, true), "allowed");
  assert.equal(getSaleDateState("2026-12-22", today, false), "denied");

  assert.equal(getSaleDateProblem("today", ""), null);
  assert.equal(getSaleDateProblem("future", "lý do").field, "date");
  assert.equal(getSaleDateProblem("denied", "lý do").field, "date");
  assert.deepEqual(getSaleDateProblem("allowed", "  "), {
    field: "reason",
    message: "Vui lòng nhập lý do ghi lùi ngày.",
  });
  assert.equal(getSaleDateProblem("allowed", "Mất mạng"), null);
});

test("server refusal of a sale date goes next to the right field, other errors do not", () => {
  const read = (errorCode) => readSaleDateProblem({ errorCode, message: "m" });
  assert.deepEqual(read("SALE_DATE_IN_FUTURE"), { field: "date", message: "m" });
  assert.deepEqual(read("BACKDATE_NOT_ALLOWED"), { field: "date", message: "m" });
  assert.deepEqual(read("BACKDATE_REASON_REQUIRED"), { field: "reason", message: "m" });
  assert.equal(read("INSUFFICIENT_STOCK"), null);
  assert.equal(readSaleDateProblem(undefined), null);
});

test("W2-03 a receipt is a whole amount no larger than what the customer still owes", () => {
  for (const typed of ["", " ", "0", "000", "-1", "1.5", "1e3", "abc"]) {
    assert.match(getReceiptAmountProblem(typed, "70000"), /số nguyên lớn hơn 0/);
  }
  assert.match(getReceiptAmountProblem("70001", "70000"), /70\.000 ₫/);
  assert.equal(getReceiptAmountProblem("70000", "70000"), null);
  assert.equal(getReceiptAmountProblem(" 1 ", "70000"), null);
});

test("an unpaid sale needs the customer's own name, not the wording the system fills in", () => {
  for (const label of ["", "  ", "Khách lẻ", "KHÁCH LẺ TẠI QUẦY", "Khách lẻ tại quầy".normalize("NFD"), "Khách mã KH-01", "---", "0901234567"]) {
    assert.equal(getTypedCustomerName(label), "");
    assert.match(getCustomerNameProblem("UNPAID_MANUAL", label), /tên khách hàng/);
    assert.equal(getCustomerNameProblem("PAID_MANUAL", label), null);
  }
  assert.equal(getTypedCustomerName(" Chị Lan "), "Chị Lan");
  assert.equal(getCustomerNameProblem("UNPAID_MANUAL", "Khách lẻ chị Lan"), null);
  assert.equal(readCustomerNameProblem({ errorCode: "CUSTOMER_NAME_REQUIRED", message: "m" }), "m");
  assert.equal(readCustomerNameProblem({ errorCode: "INSUFFICIENT_STOCK", message: "m" }), null);
  assert.equal(readCustomerNameProblem(undefined), null);
});

test("W2-03 the payment badge follows the receipts of a confirmed sale", () => {
  const sale = { status: "CONFIRMED", payment_status: "UNPAID_MANUAL" };
  const label = (collection_status, more = {}) => getSaleCollectionMeta({ ...sale, collection_status, ...more }).label;
  assert.equal(label("PARTIAL"), "Mới thu một phần");
  assert.equal(label("NOTHING_DUE"), "Không còn phải thu");
  assert.equal(label("UNPAID"), getManualPaymentStatusMeta("UNPAID_MANUAL").label);
  assert.equal(label("PAID", { payment_status: "PAID_MANUAL" }), getManualPaymentStatusMeta("PAID_MANUAL").label);
  assert.equal(label("NOTHING_DUE", { status: "DRAFT" }), getManualPaymentStatusMeta("UNPAID_MANUAL").label);
});
