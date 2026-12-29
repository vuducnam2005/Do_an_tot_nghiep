import assert from "node:assert/strict";
import test from "node:test";
import {
  clearAllClientRuntimeCaches,
  forgetAnswers,
  recallAnswer,
  rememberAnswer,
} from "../../src/lib/api/runtime-cache.ts";

test("nothing is remembered on the server, where people share one process", () => {
  rememberAnswer("figures|a", { total: 1 });
  assert.equal(recallAnswer("figures|a"), null);
});

test("a page opened again finds its own last figures, until something changes or the person signs out", (t) => {
  globalThis.window = {};
  t.after(() => delete globalThis.window);
  t.mock.timers.enable({ apis: ["Date"] });

  rememberAnswer("short|p1", ["sắp hết"]);
  rememberAnswer("high|p1", ["dư hàng"]);
  assert.deepEqual(recallAnswer("short|p1"), ["sắp hết"]);
  assert.deepEqual(recallAnswer("high|p1"), ["dư hàng"]);
  assert.equal(recallAnswer("short|p2"), null);

  forgetAnswers();
  assert.equal(recallAnswer("short|p1"), null);

  rememberAnswer("short|p1", ["sắp hết"]);
  clearAllClientRuntimeCaches();
  assert.equal(recallAnswer("short|p1"), null);

  rememberAnswer("short|p1", ["sắp hết"]);
  t.mock.timers.tick(10 * 60_000);
  assert.equal(recallAnswer("short|p1"), null);

  for (let i = 0; i <= 60; i += 1) rememberAnswer(`list|${i}`, i);
  assert.equal(recallAnswer("list|0"), null);
  assert.equal(recallAnswer("list|60"), 60);
});
