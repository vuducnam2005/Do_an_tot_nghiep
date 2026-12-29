import assert from "node:assert/strict";
import test from "node:test";
import { getCostDeclarationProblem, splitCostDeclarations } from "../../src/components/finance/cost-declaration-helpers.ts";
import { getMaxBodyBytesForPath, isBinaryDownloadRoute, resolveAllowedBffRoute } from "../../src/lib/auth/bff.ts";

const line = { location_id: "loc_1", location_name: "Cửa hàng A", on_hand_quantity: 8, uncosted_quantity: 5, quantity: 5 };
const form = { unitCost: "12000.5", evidence: "HĐ 12", evidenceDate: "2026-12-01", reason: "Hóa đơn cũ", lines: [line] };

test("a complete declaration has no problem", () => {
  assert.equal(getCostDeclarationProblem(form), null);
});

test("the first thing to correct is named", () => {
  const cases = [
    [{ lines: [] }, /ít nhất một nơi/],
    [{ lines: [{ ...line, quantity: 6 }] }, /Cửa hàng A phải từ 1 đến 5/],
    [{ lines: [{ ...line, quantity: 0 }] }, /từ 1 đến 5/],
    [{ lines: [{ ...line, quantity: 1.5 }] }, /từ 1 đến 5/],
    [{ unitCost: "0" }, /lớn hơn 0/],
    [{ unitCost: "-5" }, /lớn hơn 0/],
    [{ unitCost: "1e5" }, /lớn hơn 0/],
    [{ unitCost: "10.123" }, /2 chữ số/],
    [{ evidenceDate: "" }, /ngày trên chứng từ/],
    [{ evidence: " a " }, /số hóa đơn/],
    [{ reason: "cũ" }, /lý do/],
  ];
  for (const [change, expected] of cases) {
    assert.match(getCostDeclarationProblem({ ...form, ...change }) ?? "", expected);
  }
});

test("the browser may only reach the declaration routes that exist", () => {
  assert.equal(resolveAllowedBffRoute("GET", ["finance", "cost-declarations"]).ok, true);
  assert.equal(resolveAllowedBffRoute("POST", ["finance", "cost-declarations"]).ok, true);
  assert.equal(resolveAllowedBffRoute("POST", ["finance", "cost-declarations", "scd_0123456789abcdef", "void"]).ok, true);
  assert.equal(resolveAllowedBffRoute("DELETE", ["finance", "cost-declarations"]).ok, false);
  assert.equal(resolveAllowedBffRoute("POST", ["finance", "cost-declarations", "x", "void"]).ok, false);
});

test("a file is sent in parts of at most 100 products and 1000 rows of stock", () => {
  const entry = (places) => ({ lines: Array.from({ length: places }, () => ({})) });
  const sizes = (entries) => splitCostDeclarations(entries).map((part) => part.length);
  assert.deepEqual(sizes([]), []);
  assert.deepEqual(sizes(Array.from({ length: 250 }, () => entry(6))), [100, 100, 50]);
  assert.deepEqual(sizes(Array.from({ length: 30 }, () => entry(90))), [11, 11, 8]);
  assert.deepEqual(sizes([entry(200)]), [1]);
});

test("the browser may reach the file routes and send a whole Excel file", () => {
  const file = (name) => ["finance", "cost-declarations", name];
  assert.equal(resolveAllowedBffRoute("GET", file("template.xlsx")).ok, true);
  assert.equal(resolveAllowedBffRoute("POST", file("file-preview")).ok, true);
  assert.equal(resolveAllowedBffRoute("POST", file("batch")).ok, true);
  assert.equal(resolveAllowedBffRoute("DELETE", file("batch")).ok, false);
  assert.equal(isBinaryDownloadRoute("/api/v1/finance/cost-declarations/template.xlsx"), true);
  assert.ok(getMaxBodyBytesForPath("/api/v1/finance/cost-declarations/file-preview") > 2_100_000);
  assert.equal(getMaxBodyBytesForPath("/api/v1/finance/cost-declarations/batch"), 524_288);
});
