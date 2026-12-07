import assert from "node:assert/strict";
import test from "node:test";
import {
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
  isImportBatchTerminal,
  isOperationalSalePublishTerminal,
  MAX_CSV_UPLOAD_BYTES,
  MAX_XLSX_UPLOAD_BYTES,
  validateCsvFileCandidate,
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

test("validateCsvFileCandidate enforces extension, non-empty, and 2 MiB limits", () => {
  assert.equal(validateCsvFileCandidate({ name: "sales_nov.csv", size: 256 }), null);
  assert.match(
    validateCsvFileCandidate({ name: "sales_nov.xlsx", size: 256 }) ?? "",
    /\.csv/i,
  );
  assert.match(
    validateCsvFileCandidate({ name: "empty.csv", size: 0 }) ?? "",
    /trống/i,
  );
  assert.match(
    validateCsvFileCandidate({ name: "huge.csv", size: MAX_CSV_UPLOAD_BYTES + 1 }) ?? "",
    /2 MiB/,
  );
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
    /1,5 MiB/,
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
