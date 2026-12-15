import assert from "node:assert/strict";
import test from "node:test";
import {
  buildAdvisorHref,
  formatGrowthDisplayVi,
  formatMarginDeltaPpVi,
  getActionBadgeVariant,
  getExpiryBucketTone,
  getSalesTierBadgeVariant,
  parseAdvisorFiltersFromSearchParams,
  parseAdvisorPeriodDays,
  parseAdvisorTabParam,
} from "../../src/components/advisor/advisor-helpers.ts";
import {
  AI_BFF_UPSTREAM_TIMEOUT_MS,
  MAX_SALES_PREVIEW_BODY_BYTES,
  getMaxBodyBytesForPath,
  getUpstreamTimeoutMsForPath,
  isBinaryCsvDownloadRoute,
  resolveAllowedBffRoute,
} from "../../src/lib/auth/bff.ts";

test("parseAdvisorTabParam and parseAdvisorPeriodDays normalize safely", () => {
  assert.equal(parseAdvisorTabParam("sales"), "sales");
  assert.equal(parseAdvisorTabParam("inventory"), "inventory");
  assert.equal(parseAdvisorTabParam("profit"), "profit");
  assert.equal(parseAdvisorTabParam("actions"), "actions");
  assert.equal(parseAdvisorTabParam("invalid"), "overview");
  assert.equal(parseAdvisorTabParam(null), "overview");

  assert.equal(parseAdvisorPeriodDays("7"), 7);
  assert.equal(parseAdvisorPeriodDays("30"), 30);
  assert.equal(parseAdvisorPeriodDays("90"), 90);
  assert.equal(parseAdvisorPeriodDays("15"), 30);
});

test("buildAdvisorHref and parseAdvisorFiltersFromSearchParams round-trip cleanly", () => {
  const href = buildAdvisorHref({
    advisorTab: "inventory",
    periodDays: 90,
    compareMode: "same_period_last_year",
    locationId: "loc_1234567890abcdef",
    category: "Đồ uống",
    search: "Sữa tươi",
  });
  assert.ok(href.startsWith("/advisor?"));
  const qs = href.slice(href.indexOf("?") + 1);
  const sp = new URLSearchParams(qs);
  assert.equal(sp.get("tab"), null);
  const parsed = parseAdvisorFiltersFromSearchParams(sp);
  assert.equal(parsed.advisorTab, "inventory");
  assert.equal(parsed.periodDays, 90);
  assert.equal(parsed.compareMode, "same_period_last_year");
  assert.equal(parsed.locationId, "loc_1234567890abcdef");
  assert.equal(parsed.category, "Đồ uống");
  assert.equal(parsed.search, "Sữa tươi");
  assert.equal(buildAdvisorHref({}), "/advisor");
});

test("formatGrowthDisplayVi handles zero base, negative base, partial period without Infinity/NaN", () => {
  assert.equal(
    formatGrowthDisplayVi(null, "ZERO_PREVIOUS_PERIOD").text,
    "Kỳ trước bằng 0",
  );
  assert.equal(
    formatGrowthDisplayVi(null, "NEGATIVE_BASE").text,
    "Nền kỳ trước âm",
  );
  assert.equal(formatGrowthDisplayVi(null, "NO_COMPARISON").text, "Chưa so kỳ");
  const pos = formatGrowthDisplayVi(12.34, "COMPARABLE");
  assert.equal(pos.text, "+12,3%");
  assert.equal(pos.tone, "positive");
  const part = formatGrowthDisplayVi(-5.5, "PARTIAL_PERIOD");
  assert.equal(part.text, "-5,5% (kỳ chưa trọn)");
  assert.equal(part.tone, "negative");
});

test("formatMarginDeltaPpVi formats percentage points distinctly from relative growth", () => {
  const up = formatMarginDeltaPpVi(2.45);
  assert.equal(up.text, "+2,45 điểm %");
  assert.equal(up.tone, "positive");
  const down = formatMarginDeltaPpVi(-1.2);
  assert.equal(down.text, "-1,20 điểm %");
  assert.equal(down.tone, "negative");
  assert.equal(formatMarginDeltaPpVi(null).text, "Chưa có đối chiếu");
});

test("badge helpers map all tier, expiry, and action states consistently", () => {
  assert.equal(getSalesTierBadgeVariant("BEST_SELLER"), "success");
  assert.equal(getSalesTierBadgeVariant("OUT_OF_STOCK_NO_SALES"), "danger");
  assert.equal(getExpiryBucketTone("EXPIRED"), "danger");
  assert.equal(getExpiryBucketTone("EXPIRING_7D"), "warning");
  assert.equal(getExpiryBucketTone("HEALTHY"), "success");
  assert.equal(getActionBadgeVariant("CHECK_EXPIRY_OR_DATA"), "danger");
  assert.equal(getActionBadgeVariant("CONSIDER_RESTOCK"), "teal");
});

test("BFF allowlists, AI timeout, CSV download, and lot CSV body limits cover all Advisor & Lot routes", () => {
  assert.equal(resolveAllowedBffRoute("GET", ["advisor", "overview"]).ok, true);
  assert.equal(resolveAllowedBffRoute("GET", ["advisor", "sales-trend"]).ok, true);
  assert.equal(resolveAllowedBffRoute("GET", ["advisor", "inventory-expiry"]).ok, true);
  assert.equal(resolveAllowedBffRoute("GET", ["advisor", "profitability"]).ok, true);
  assert.equal(resolveAllowedBffRoute("GET", ["advisor", "actions"]).ok, true);
  assert.equal(resolveAllowedBffRoute("POST", ["advisor", "actions", "handoff"]).ok, true);
  assert.equal(resolveAllowedBffRoute("GET", ["advisor", "items", "PRD-001"]).ok, true);
  assert.equal(resolveAllowedBffRoute("GET", ["advisor", "export.csv"]).ok, true);
  assert.equal(resolveAllowedBffRoute("POST", ["advisor", "ai-explain"]).ok, true);
  assert.equal(resolveAllowedBffRoute("GET", ["inventory", "lots"]).ok, true);
  assert.equal(resolveAllowedBffRoute("POST", ["inventory", "lots"]).ok, true);
  assert.equal(resolveAllowedBffRoute("POST", ["inventory", "lots", "import", "preview"]).ok, true);
  assert.equal(resolveAllowedBffRoute("POST", ["inventory", "lots", "import", "commit"]).ok, true);
  assert.equal(
    resolveAllowedBffRoute("POST", ["inventory", "lots", "lot_1234567890abcdef", "status"]).ok,
    true,
  );
  assert.equal(isBinaryCsvDownloadRoute("/api/v1/advisor/export.csv"), true);
  assert.equal(
    getUpstreamTimeoutMsForPath("/api/v1/advisor/ai-explain"),
    AI_BFF_UPSTREAM_TIMEOUT_MS,
  );
  assert.equal(
    getMaxBodyBytesForPath("/api/v1/inventory/lots/import/preview"),
    MAX_SALES_PREVIEW_BODY_BYTES,
  );
});
