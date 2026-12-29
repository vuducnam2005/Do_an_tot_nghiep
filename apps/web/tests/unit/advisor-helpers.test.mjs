import assert from "node:assert/strict";
import test from "node:test";
import {
  buildForecastingHrefFromAdvisor,
  describeExpiry,
  parseAdvisorTabParam,
} from "../../src/components/advisor/advisor-helpers.ts";
import { resolveAllowedBffRoute } from "../../src/lib/auth/bff.ts";

test("an unknown tab opens the first one", () => {
  for (const tab of ["overview", "sales", "inventory", "profit", "actions"]) {
    assert.equal(parseAdvisorTabParam(tab), tab);
  }
  assert.equal(parseAdvisorTabParam("invalid"), "overview");
  assert.equal(parseAdvisorTabParam(null), "overview");
});

test("the time a lot has left is told in days, with a colour that matches", () => {
  assert.deepEqual(describeExpiry(null), { text: "Chưa có hạn dùng", tone: "slate" });
  assert.deepEqual(describeExpiry(-3), { text: "Quá hạn 3 ngày", tone: "red" });
  assert.deepEqual(describeExpiry(0), { text: "Hết hạn hôm nay", tone: "red" });
  assert.equal(describeExpiry(7).tone, "red");
  assert.equal(describeExpiry(30).tone, "orange");
  assert.deepEqual(describeExpiry(31), { text: "Còn 31 ngày", tone: "green" });
});

test("the forecast link carries the narrowest thing on screen: product, store, then category", () => {
  const read = (target) =>
    Object.fromEntries(
      new URLSearchParams(buildForecastingHrefFromAdvisor(target).split("?")[1] ?? ""),
    );
  assert.deepEqual(read({ productId: "SP 01&x", locationId: "loc_1", category: "Đồ uống" }), {
    scope_type: "product",
    product_id: "SP 01&x",
    target_metric: "quantity",
  });
  assert.deepEqual(read({ locationId: "loc_1", category: "Đồ uống" }), {
    scope_type: "location",
    location_id: "loc_1",
  });
  assert.deepEqual(read({ category: "Đồ uống" }), {
    scope_type: "category",
    category: "Đồ uống",
  });
  assert.equal(buildForecastingHrefFromAdvisor({ category: "  " }), "/forecasting");
});

test("the proxy lets the advisor's own addresses through and nothing else", () => {
  for (const [method, ...path] of [
    ["GET", "advisor", "overview"],
    ["GET", "advisor", "sales-trend"],
    ["GET", "advisor", "inventory-expiry"],
    ["GET", "advisor", "actions"],
    ["POST", "advisor", "actions", "handoff"],
    ["GET", "advisor", "items", "PRD-001"],
    ["GET", "inventory", "lots"],
    ["POST", "inventory", "lots"],
    ["POST", "inventory", "lots", "lot_1234567890abcdef", "status"],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, path).ok, true, path.join("/"));
  }
  for (const [method, ...path] of [
    ["GET", "advisor", "profitability"],
    ["GET", "advisor", "export.csv"],
    ["GET", "advisor", "export.xlsx"],
    ["POST", "advisor", "ai-explain"],
    ["POST", "inventory", "lots", "import", "preview"],
    ["POST", "inventory", "lots", "import", "commit"],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, path).ok, false, path.join("/"));
  }
});
