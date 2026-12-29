import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import {
  containsTechnicalTerms,
  DEFAULT_USER_ERROR_MESSAGE,
  formatUserFacingError,
  mapErrorCodeToLabel,
  mapFieldNameToLabel,
  sanitizeBusinessNote,
} from "../../src/lib/plain-language.ts";

test("formatUserFacingError drops the field path in front of an input error", () => {
  assert.equal(
    formatUserFacingError({ message: "body.new_password: Cần ít nhất 12 ký tự." }),
    "Cần ít nhất 12 ký tự.",
  );
  assert.equal(formatUserFacingError({ message: "Lý do: hàng lỗi." }), "Lý do: hàng lỗi.");
});

test("formatUserFacingError strips technical messages and preserves clean Vietnamese messages", () => {
  assert.equal(
    formatUserFacingError({
      isNetworkError: true,
      errorCode: "BACKEND_UNREACHABLE",
      message: "Không thể kết nối tới Backend FastAPI.",
    }),
    DEFAULT_USER_ERROR_MESSAGE,
  );
  assert.equal(
    formatUserFacingError({
      errorCode: "HTTP_ERROR",
      message: "Backend trả về phản hồi không hợp lệ (HTTP 503).",
    }),
    DEFAULT_USER_ERROR_MESSAGE,
  );
  assert.equal(
    formatUserFacingError({
      errorCode: "HTTP_ERROR",
      message: "Dữ liệu từ Gold Parquet (DuckDB) chưa sẵn sàng.",
    }),
    DEFAULT_USER_ERROR_MESSAGE,
  );
  assert.equal(
    formatUserFacingError({
      errorCode: "INVALID_CREDENTIALS",
      message: "Tên đăng nhập hoặc mật khẩu không đúng.",
    }),
    "Tên đăng nhập hoặc mật khẩu không đúng.",
  );
});

test("mapSourceLayerLabel, mapErrorCodeToLabel, mapFieldNameToLabel, and sanitizeBusinessNote produce plain Vietnamese", () => {

  assert.equal(
    mapErrorCodeToLabel("NEGATIVE_QUANTITY_UNCONFIRMED_RETURN"),
    "Số lượng âm",
  );
  assert.equal(mapFieldNameToLabel("order_id"), "Mã đơn hàng");
  assert.equal(mapFieldNameToLabel("product_id"), "Mã sản phẩm");

  const cleanedAssumption = sanitizeBusinessNote(
    "ASSUMPTION: Cặp (order_id, product_id) được coi là duy nhất; bản ghi lặp bị tách vào rejected_records (DUPLICATE_ORDER_PRODUCT).",
  );
  assert.equal(containsTechnicalTerms(cleanedAssumption), false);
  assert.match(cleanedAssumption, /mã đơn hàng và mã sản phẩm/i);

  const cleanedDecision = sanitizeBusinessNote(
    "Không phải mô hình AI; thiếu thời gian giao hàng (lead time).",
  );
  assert.equal(containsTechnicalTerms(cleanedDecision), false);
  assert.doesNotMatch(cleanedDecision, /lead time/i);
});

test("user-facing view components contain no banned technical UI copy", () => {
  const srcRoot = path.resolve(import.meta.dirname, "../../src");
  // Every screen, so a new or renamed file is never missed
  const filesToInspect = ["app", "components"].flatMap((folder) =>
    fs
      .readdirSync(path.join(srcRoot, folder), { recursive: true })
      .map((name) => path.join(folder, String(name)).replaceAll("\\", "/"))
      .filter((name) => /\.tsx?$/.test(name)),
  );
  assert.ok(filesToInspect.length > 200);

  // Check visible JSX text / string literals for obvious forbidden UI copy
  const forbiddenVisibleCopy = [
    /Minh bạch dữ liệu gửi đi/i,
    /Trạng thái dịch vụ Google Gemini/i,
    /Khóa\s*&\s*Model/i,
    /20\s*\+\s*67/,
    /API trực tuyến/i,
    /\bSớm có\b/i,
    /\bMã SKU\b/i,
    /\(AOV\)/i,
    /\bHoldout\b/i,
    /\bWAPE\b/,
    /\bRMSE\b/,
    /\bMAE\b/,
    /Ridge Regression/i,
    /HistGradientBoosting/i,
    /Seasonal Naive/i,
    /Moving Average/i,
    /Direct Multi-step/i,
    /all-or-nothing/i,
    /Backend FastAPI/i,
    /PostgreSQL/i,
    /\bDuckDB\b/i,
    /\bParquet\b/i,
    /\bBronze\b/i,
    /\bSilver\b/i,
    /\bGold\b(?!-cash)/i, // gold-cash is the file name of a voucher icon, never shown
  ];

  for (const relPath of filesToInspect) {
    const raw = fs.readFileSync(path.join(srcRoot, relPath), "utf8");
    const content = raw
      .replace(/\{\/\*[\s\S]*?\*\/\}/g, "")
      .replace(/\/\/.*$/gm, "");
    for (const pattern of forbiddenVisibleCopy) {
      assert.doesNotMatch(
        content,
        pattern,
        `Found forbidden UI copy ${pattern} in ${relPath}`,
      );
    }
  }
});
