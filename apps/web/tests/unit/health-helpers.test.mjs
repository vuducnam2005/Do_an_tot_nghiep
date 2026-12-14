import test from "node:test";
import assert from "node:assert/strict";
import {
  clampScoreWidthPct,
  formatHealthScore,
  getHealthDataAvailabilityLabel,
  getHealthGradeMeta,
  HEALTH_WINDOW_OPTIONS,
  parseHealthWindowParam,
  PILLAR_ORDER,
  PILLAR_SHORT_LABELS_VI,
} from "../../src/components/health/health-helpers.ts";

test("health grade metadata covers all 4 Vietnamese business health grades", () => {
  assert.equal(getHealthGradeMeta("EXCELLENT").labelVi, "Rất khỏe");
  assert.equal(getHealthGradeMeta("EXCELLENT").badgeVariant, "success");
  assert.equal(getHealthGradeMeta("GOOD").labelVi, "Ổn định");
  assert.equal(getHealthGradeMeta("WATCH").labelVi, "Cần chú ý");
  assert.equal(getHealthGradeMeta("CRITICAL").labelVi, "Cảnh báo rủi ro");
  assert.equal(getHealthGradeMeta("CRITICAL").badgeVariant, "danger");
});

test("health pillar order and labels include all 6 retail pillars in plain Vietnamese", () => {
  assert.equal(PILLAR_ORDER.length, 6);
  for (const key of PILLAR_ORDER) {
    const label = PILLAR_SHORT_LABELS_VI[key];
    assert.ok(label && label.length >= 4);
    assert.equal(/\b(API|SKU|KPI|WAPE|demo|mock|synthetic)\b/i.test(label), false);
  }
  assert.deepEqual(
    HEALTH_WINDOW_OPTIONS.map((o) => o.value),
    [7, 30, 90],
  );
});

test("health score formatters and window parser handle edge values safely", () => {
  assert.equal(formatHealthScore(84.56), "84.6");
  assert.equal(formatHealthScore(Number.NaN), "0.0");
  assert.equal(clampScoreWidthPct(0), 4);
  assert.equal(clampScoreWidthPct(120), 100);
  assert.equal(clampScoreWidthPct(72.4), 72);
  assert.equal(parseHealthWindowParam("7"), 7);
  assert.equal(parseHealthWindowParam("90"), 90);
  assert.equal(parseHealthWindowParam("30"), 30);
  assert.equal(parseHealthWindowParam("invalid"), 30);
  assert.equal(parseHealthWindowParam(null), 30);
  assert.equal(getHealthDataAvailabilityLabel("FULL"), "Đủ dữ liệu");
  assert.equal(getHealthDataAvailabilityLabel("PARTIAL"), "Tái chuẩn hóa một phần");
  assert.equal(getHealthDataAvailabilityLabel("LIMITED"), "Dữ liệu hạn chế");
});
