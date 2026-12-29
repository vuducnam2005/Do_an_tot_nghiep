import assert from "node:assert/strict";
import test from "node:test";
import { periodQuery, readPeriod } from "../../src/components/shared/period-helpers.ts";

function params(obj) {
  return new URLSearchParams(obj);
}

test("Dashboard defaults to Hôm nay (today) when URL has no period param", () => {
  const choice = readPeriod(params({}), { defaultPreset: "today" });
  assert.deepEqual(choice, { preset: "today", from: null, to: null });
  assert.deepEqual(periodQuery(choice), { today: true });
});

test("Historical pages keep 30 ngày default when defaultPreset is omitted", () => {
  const choice = readPeriod(params({}));
  assert.deepEqual(choice, { preset: "30", from: null, to: null });
  assert.deepEqual(periodQuery(choice), { lastDays: 30 });
});

test("Explicit period=30 overrides defaultPreset=today cleanly", () => {
  const choice = readPeriod(params({ period: "30" }), { defaultPreset: "today" });
  assert.deepEqual(choice, { preset: "30", from: null, to: null });
  assert.deepEqual(periodQuery(choice), { lastDays: 30 });
});

test("Explicit period=today works on any page", () => {
  const choice = readPeriod(params({ period: "today" }));
  assert.deepEqual(choice, { preset: "today", from: null, to: null });
  assert.deepEqual(periodQuery(choice), { today: true });
});

test("Other presets (7, month, custom) parse identically regardless of defaultPreset", () => {
  assert.equal(readPeriod(params({ period: "7" }), { defaultPreset: "today" }).preset, "7");
  assert.equal(readPeriod(params({ period: "month" }), { defaultPreset: "today" }).preset, "month");
  assert.deepEqual(
    readPeriod(params({ period: "custom", from: "2026-12-01", to: "2026-12-10" }), {
      defaultPreset: "today",
    }),
    { preset: "custom", from: "2026-12-01", to: "2026-12-10" },
  );
});
