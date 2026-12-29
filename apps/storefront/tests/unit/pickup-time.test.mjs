import test from "node:test";
import assert from "node:assert/strict";
import { estimatePickupReady, parseHhmm, vietnamMinuteOfDay } from "../../src/lib/pickup-time.ts";

const STORE = {
  open_time_hhmm: "07:30",
  close_time_hhmm: "21:30",
  order_cutoff_hhmm: "19:30",
  prep_time_minutes: 30,
  accepting_new_orders: true,
};

// Vietnam local HH:MM -> UTC Date (UTC+7)
function vn(hh, mm) {
  return new Date(Date.UTC(2026, 11, 16, hh - 7 < 0 ? hh + 17 : hh - 7, mm, 0));
}

test("parseHhmm and Vietnam minute-of-day conversion", () => {
  assert.equal(parseHhmm("07:30"), 450);
  assert.equal(parseHhmm("24:00"), null);
  assert.equal(parseHhmm("bad"), null);
  assert.equal(vietnamMinuteOfDay(vn(14, 5)), 14 * 60 + 5);
  assert.equal(vietnamMinuteOfDay(vn(2, 0)), 120);
});

test("before opening: ready at opening + prep time today", () => {
  const r = estimatePickupReady(STORE, vn(6, 10));
  assert.equal(r.kind, "TODAY");
  assert.equal(r.readyHhmm, "08:00");
  assert.equal(r.label, "Nhận từ 08:00 hôm nay");
});

test("during service hours: now + prep rounded up to 5 minutes", () => {
  const r = estimatePickupReady(STORE, vn(14, 3));
  assert.equal(r.kind, "TODAY");
  assert.equal(r.readyHhmm, "14:35");
  assert.match(r.detail, /30 phút/);
});

test("per-branch prep override is used instead of store default", () => {
  const r = estimatePickupReady(STORE, vn(14, 0), 45);
  assert.equal(r.readyHhmm, "14:45");
  assert.equal(r.prepMinutes, 45);
});

test("exactly at cut-off still accepted today, after cut-off moves to tomorrow", () => {
  assert.equal(estimatePickupReady(STORE, vn(19, 30)).kind, "TODAY");
  const late = estimatePickupReady(STORE, vn(19, 31));
  assert.equal(late.kind, "TOMORROW");
  assert.equal(late.label, "Nhận từ 08:00 ngày mai");
});

test("preparation that cannot finish before closing moves to tomorrow", () => {
  const store = { ...STORE, order_cutoff_hhmm: "21:20" };
  assert.equal(estimatePickupReady(store, vn(21, 10)).kind, "TOMORROW");
});

test("paused store and invalid schedule are reported honestly", () => {
  assert.equal(estimatePickupReady({ ...STORE, accepting_new_orders: false }, vn(10, 0)).kind, "PAUSED");
  const unknown = estimatePickupReady({ ...STORE, open_time_hhmm: "xx" }, vn(10, 0));
  assert.equal(unknown.kind, "UNKNOWN");
  assert.equal(unknown.readyHhmm, null);
});
