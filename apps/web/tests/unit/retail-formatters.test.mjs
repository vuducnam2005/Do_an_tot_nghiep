import assert from "node:assert/strict";
import test from "node:test";
import { formatCurrency, formatCurrencyVnd } from "../../src/lib/formatters/retail.ts";

test("VND keeps the existing whole-dong format", () => {
  assert.equal(formatCurrency(19126000, "VND"), formatCurrencyVnd(19126000));
  assert.equal(formatCurrency(0, "VND"), formatCurrencyVnd(0));
});

test("foreign currency keeps its code and fractional minor units without FX", () => {
  assert.match(formatCurrency(12.34, "gbp"), /12,34\sGBP/);
  assert.match(formatCurrency(12.34, "USD"), /12,34\sUSD/);
  assert.doesNotMatch(formatCurrency(12.34, "GBP"), /₫|VND/);
});

test("zero foreign revenue still names its source currency", () => {
  assert.match(formatCurrency(0, "GBP"), /0,00\sGBP/);
});
