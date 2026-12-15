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
  mapSourceLayerLabel,
  sanitizeBusinessNote,
} from "../../src/lib/plain-language.ts";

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
  assert.equal(mapSourceLayerLabel("gold_parquet"), "Dữ liệu phân tích");
  assert.equal(mapSourceLayerLabel("csv"), "Tệp bán hàng");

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
  const filesToInspect = [
    "components/layout/app-shell.tsx",
    "components/layout/sidebar-account-menu.tsx",
    "components/layout/notification-bell-menu.tsx",
    "components/layout/api-status-badge.tsx",
    "components/layout/nav-items.ts",
    "components/layout/app-section-layout.tsx",
    "components/account/user-avatar.tsx",
    "components/account/personal-profile-card.tsx",
    "components/account/change-password-card.tsx",
    "components/account/account-management-view.tsx",
    "app/account/page.tsx",
    "components/auth/login-view.tsx",
    "components/auth/change-password-view.tsx",
    "components/auth/auth-service-unavailable.tsx",
    "components/dashboard/dashboard-view.tsx",
    "components/dashboard/dashboard-helpers.ts",
    "components/dashboard/category-breakdown-card.tsx",
    "components/dashboard/branch-performance-card.tsx",
    "components/dashboard/dashboard-side-widgets.tsx",
    "components/dashboard/kpi-card.tsx",
    "components/dashboard/revenue-trend-chart.tsx",
    "components/dashboard/top-products-table.tsx",
    "components/sources/sources-view.tsx",
    "components/sources/connect-helpers.ts",
    "components/sources/source-governance-panel.tsx",
    "app/sources/page.tsx",
    "components/jobs/jobs-view.tsx",
    "app/jobs/page.tsx",
    "components/lakehouse/lakehouse-view.tsx",
    "components/lakehouse/lakehouse-lifecycle-helpers.ts",
    "components/lakehouse/lakehouse-lifecycle-panel.tsx",
    "app/lakehouse/page.tsx",
    "components/metrics/metric-definitions-drawer.tsx",
    "components/organization/organization-view.tsx",
    "components/organization/tenant-helpers.ts",
    "components/organization/tenant-governance-panel.tsx",
    "components/organization/saas-helpers.ts",
    "components/organization/saas-governance-panel.tsx",
    "app/organization/page.tsx",
    "app/dashboard/page.tsx",
    "components/dashboard/dashboard-target-variance-cards.tsx",
    "components/dashboard/dashboard-builder-drawer.tsx",
    "components/dashboard/dashboard-snapshot-modal.tsx",
    "components/analytics/analytics-view.tsx",
    "app/analytics/page.tsx",
    "components/quality/data-quality-view.tsx",
    "app/data-quality/page.tsx",
    "components/sales/sales-view.tsx",
    "components/sales/sales-helpers.ts",
    "components/sales/sales-operational-panel.tsx",
    "components/sales/operational-sale-drawer.tsx",
    "components/sales/operational-sale-receipt-modal.tsx",
    "components/sales/sales-orders-panel.tsx",
    "components/sales/sales-import-history-panel.tsx",
    "components/sales/sales-import-wizard.tsx",
    "components/sales/order-detail-drawer.tsx",
    "components/forecasting/forecasting-view.tsx",
    "components/forecasting/forecast-governance-panels.tsx",
    "components/forecasting/forecast-research-panel.tsx",
    "app/forecasting/page.tsx",
    "components/anomalies/anomalies-view.tsx",
    "app/anomalies/page.tsx",
    "components/alerts/alerts-view.tsx",
    "components/alerts/alert-helpers.ts",
    "app/alerts/page.tsx",
    "components/decisions/decisions-view.tsx",
    "components/decisions/decision-proposals-tab.tsx",
    "components/decisions/decision-outcomes-tab.tsx",
    "components/decisions/decision-helpers.ts",
    "app/decisions/page.tsx",
    "components/assistant/assistant-view.tsx",
    "components/assistant/assistant-draft-cards.tsx",
    "components/assistant/assistant-llmops-panels.tsx",
    "components/assistant/assistant-agent-workflows-panel.tsx",
    "components/knowledge/knowledge-view.tsx",
    "app/knowledge/page.tsx",
    "components/scenarios/scenarios-view.tsx",
    "components/scenarios/simulation-optimization-panels.tsx",
    "components/scenarios/scenario-helpers.ts",
    "app/scenarios/page.tsx",
    "components/audit/audit-helpers.ts",
    "components/audit/audit-security-view.tsx",
    "app/audit/page.tsx",
    "components/ops/ops-helpers.ts",
    "components/ops/ops-view.tsx",
    "app/ops/page.tsx",
    "components/settings/settings-view.tsx",
    "components/settings/user-role-helpers.ts",
    "components/settings/identity-helpers.ts",
    "components/settings/identity-security-panels.tsx",
    "app/settings/page.tsx",
    "components/products/products-view.tsx",
    "components/products/catalog-tree-and-pricing-panels.tsx",
    "components/products/product-detail-drawer.tsx",
    "components/products/product-form-modal.tsx",
    "components/products/product-import-wizard.tsx",
    "components/products/inventory-import-wizard.tsx",
    "components/products/product-helpers.ts",
    "app/products/page.tsx",
    "components/inventory/inventory-helpers.ts",
    "components/inventory/inventory-balance-drawer.tsx",
    "components/inventory/inventory-transfers-tab.tsx",
    "components/inventory/inventory-stocktakes-docs-tab.tsx",
    "components/inventory/inventory-view.tsx",
    "app/inventory/page.tsx",
    "components/purchasing/purchasing-helpers.ts",
    "components/purchasing/purchasing-view.tsx",
    "components/purchasing/purchasing-orders-tab.tsx",
    "components/purchasing/purchasing-order-drawer.tsx",
    "components/purchasing/purchasing-receipts-returns-tab.tsx",
    "components/purchasing/purchasing-suppliers-terms-tab.tsx",
    "app/purchasing/page.tsx",
    "app/purchasing/layout.tsx",
    "components/finance/finance-helpers.ts",
    "components/finance/finance-view.tsx",
    "components/finance/customer-return-drawer.tsx",
    "app/finance/page.tsx",
    "app/finance/layout.tsx",
    "components/replenishment/replenishment-helpers.ts",
    "components/replenishment/replenishment-plan-drawer.tsx",
    "components/replenishment/replenishment-view.tsx",
    "app/replenishment/page.tsx",
    "app/replenishment/layout.tsx",
    "components/dashboard/inventory-operations-card.tsx",
    "components/reports/reports-view.tsx",
    "components/reports/report-preview-panels.tsx",
    "components/reports/report-helpers.ts",
    "app/reports/page.tsx",
  ];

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
    /Holdout/i,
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
    /\bGold\b/i,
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
