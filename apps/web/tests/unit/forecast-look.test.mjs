import assert from "node:assert/strict";
import test from "node:test";
import {
  buildDays,
  describeError,
  describeWindow,
  explainMissing,
  readTarget,
  showFigure,
  showShort,
  summarizeDays,
} from "../../src/components/forecasting/forecast-look.ts";

const day = (date, predicted_value, lower_bound = null, upper_bound = null) => ({
  date,
  predicted_value,
  lower_bound,
  upper_bound,
  actual_value: null,
});

const forecast = (over = {}) => ({
  status: "READY",
  horizon: 7,
  interval_status: "CALIBRATED",
  cutoff_date: "2026-12-23",
  forecast_start_date: "2026-12-24",
  forecast_end_date: "2026-12-25",
  holdout_wape: 0.168,
  observed_days: 40,
  minimum_required_days: 90,
  historical_context: [
    { date: "2026-12-20", actual_value: 100 },
    { date: "2026-12-23", actual_value: 130 },
  ],
  predictions: [day("2026-12-24", 120, 90, 150), day("2026-12-25", 160, 110, 210)],
  ...over,
});

test("the address bar decides the scope, and half a scope falls back to the whole chain", () => {
  const read = (query) => readTarget(new URLSearchParams(query));
  assert.deepEqual(read(""), {
    scopeType: "overall",
    category: null,
    productId: null,
    locationId: null,
    metric: "revenue",
    horizon: 7,
  });
  const product = read("scope_type=product&product_id=SP_01&target_metric=quantity&horizon=14");
  assert.equal(product.scopeType, "product");
  assert.equal(product.metric, "quantity");
  assert.equal(product.horizon, 14);
  assert.equal(read("scope_type=product").scopeType, "overall");
  assert.equal(read("scope_type=category").scopeType, "overall");
  assert.equal(read("horizon=365&target_metric=profit").horizon, 7);
  assert.equal(read("horizon=365&target_metric=profit").metric, "revenue");
});

test("a day without a record stays empty and the two lines meet at the last real day", () => {
  const days = buildDays(forecast());
  assert.deepEqual(
    days.map((item) => item.date),
    ["2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25"],
  );
  assert.equal(days[1].actual, null);
  assert.equal(days[1].predicted, null);
  assert.equal(days[3].predicted, 130);
  assert.deepEqual(days[3].band, [130, 130]);
  assert.deepEqual(days[4].band, [90, 150]);
  assert.equal(days[4].actual, null);
  assert.deepEqual(buildDays(forecast({ historical_context: [], predictions: [] })), []);
});

test("without a checked range, none is drawn or quoted", () => {
  const unchecked = forecast({ interval_status: "UNCALIBRATED" });
  assert.equal(buildDays(unchecked)[4].band, null);
  assert.deepEqual(summarizeDays(unchecked), {
    peak: unchecked.predictions[1],
    low: null,
    high: null,
  });
});

test("a peak is named only when one day stands out", () => {
  const { peak, low, high } = summarizeDays(forecast());
  assert.equal(peak.date, "2026-12-25");
  assert.deepEqual([low, high], [90, 210]);
  const flat = forecast({ predictions: [day("2026-12-24", 100), day("2026-12-25", 101)] });
  assert.equal(summarizeDays(flat).peak, null);
});

test("a missing forecast says why and what happens next", () => {
  const short = explainMissing(forecast({ status: "INSUFFICIENT_DATA" }));
  assert.match(short.text, /ít nhất 90 ngày.*hiện có 40 ngày.*thiếu 50 ngày/);
  const sparse = explainMissing(forecast({ status: "INSUFFICIENT_DATA", observed_days: 200 }));
  assert.match(sparse.text, /quá thưa/);
  assert.match(explainMissing(forecast({ status: "SOURCE_MISMATCH" })).title, /cập nhật/);
  assert.match(explainMissing(forecast({ status: "NOT_TRAINED" })).text, /mỗi đêm/);
});

test("figures carry their unit and an unknown error is not shown as zero", () => {
  assert.equal(showFigure(1240, "quantity"), "1.240 sản phẩm");
  assert.match(showFigure(31_300_000, "revenue"), /31\.300\.000\s₫/);
  assert.equal(showShort(31_300_000, "revenue"), "31,3 tr");
  assert.equal(describeError(forecast()), "16,8%");
  assert.equal(describeError(forecast({ holdout_wape: null })), null);
  assert.equal(describeWindow(forecast()), "24/12–25/12/2026");
  assert.equal(describeWindow(forecast({ forecast_end_date: null })), null);
});
