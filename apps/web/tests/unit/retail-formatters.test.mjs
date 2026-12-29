import assert from "node:assert/strict";
import test from "node:test";
import {
  formatCompactVnd,
  formatCostVnd,
  formatCurrency,
  formatCurrencyVnd,
  formatDateTimeVi,
  formatDateVi,
  formatForecastDateRangeVi,
  formatMomentVi,
  formatPercentVi,
  formatShortDateVi,
  shortStoreName,
} from "../../src/lib/formatters/retail.ts";
import { getUserInitials } from "../../src/lib/user-initials.ts";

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

test("a cost the server withheld is a dash, never 0 đồng", () => {
  assert.equal(formatCostVnd(null), "—");
  assert.equal(formatCostVnd(undefined), "—");
  assert.equal(formatCostVnd("0"), formatCurrency(0, "VND"));
  assert.equal(formatCostVnd("20000"), formatCurrency(20000, "VND"));
});

test("large sums are shortened the Vietnamese way", () => {
  assert.equal(formatCompactVnd(1_234_000_000), "1,2 tỷ");
  assert.equal(formatCompactVnd(462_671_280), "462,7 tr");
  assert.equal(formatCompactVnd(5_000_000), "5 tr");
  assert.equal(formatCompactVnd(-46_591), "-47K");
  assert.equal(formatCompactVnd(0), "0");
});

test("an unknown share is a dash, never 0%", () => {
  assert.equal(formatPercentVi(20.812), "20,8%");
  assert.equal(formatPercentVi(0), "0,0%");
  assert.equal(formatPercentVi(null), "—");
});

test("dates follow the Vietnamese order and clocks show the time in Vietnam", () => {
  assert.equal(formatDateVi("2026-12-24"), "24/12/2026");
  assert.equal(formatShortDateVi("2026-12-24"), "24/12");
  assert.equal(formatMomentVi("2026-12-24T18:05:00Z"), "01:05 25/12");
  assert.match(formatDateTimeVi("2026-12-24T18:05:00Z"), /01:05.*25\/12\/2026/);
  assert.equal(formatMomentVi("chưa rõ"), "chưa rõ");
  assert.equal(formatForecastDateRangeVi("2026-11-24", "2026-11-30"), "24–30/11/2026");
  assert.equal(formatForecastDateRangeVi("2026-11-24", "2026-12-07"), "24/11–07/12/2026");
  assert.equal(formatForecastDateRangeVi("2026-12-28", "2027-01-03"), "28/12/2026–03/01/2027");
  assert.equal(formatForecastDateRangeVi(null, null), "");
});

test("store names lose their prefix and people get two letters", () => {
  assert.equal(shortStoreName("Cơ sở Phố Xốm"), "Phố Xốm");
  assert.equal(shortStoreName("Kho trung tâm"), "Kho trung tâm");
  assert.equal(getUserInitials("Nguyễn Văn An", "an"), "NA");
  assert.equal(getUserInitials("Admin", "admin"), "AD");
  assert.equal(getUserInitials(null, "ql_phoxom"), "QL");
  assert.equal(getUserInitials("", "x"), "ND");
});
