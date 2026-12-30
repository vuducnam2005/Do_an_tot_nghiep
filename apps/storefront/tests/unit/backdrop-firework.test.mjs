import test from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";

// The app resolves "./glow-sprites" through its bundler; plain node needs the file extension.
registerHooks({
  resolve(specifier, context, next) {
    return next(/^\.\/[\w-]+$/.test(specifier) ? `${specifier}.ts` : specifier, context);
  },
});
const { pickBurstSpot, sampleStep } = await import("../../src/lib/backdrop-firework.ts");
const { buildBackdropShow, burstReach } = await import("../../src/lib/tet-3d-fireworks.ts");

const DESKTOP = { width: 1440, height: 900 };
const PHONE = { width: 375, height: 812 };
const REACH = burstReach(DESKTOP);

/** The sample points of a screen for which `isOpen` holds. */
function openWhere(isOpen, { width, height } = DESKTOP) {
  const spots = [];
  const step = sampleStep(width);
  for (let y = step / 2; y < height; y += step) {
    for (let x = step / 2; x < width; x += step) if (isOpen(x, y)) spots.push({ x, y });
  }
  return spots;
}

test("a shell bursts in the large open part of the page, not in a thin gap", () => {
  const spots = openWhere((x, y) => x < 40 || (x > 900 && y > 200 && y < 650));
  for (const roll of [0, 0.3, 0.7, 0.999]) {
    const { at, share } = pickBurstSpot(spots, DESKTOP, REACH, () => roll);
    assert.ok(at.x > 900 && at.y > 200 && at.y < 650, `burst at ${at.x}, ${at.y}`);
    assert.ok(share > 0.5, `only ${share} of it is seen`);
  }
});

test("the share tells an open page from one full of cards", () => {
  assert.ok(pickBurstSpot(openWhere(() => true), DESKTOP, REACH).share > 0.8);
  const onlyGutter = pickBurstSpot(openWhere((x) => x < 40), DESKTOP, REACH);
  assert.ok(onlyGutter.share > 0 && onlyGutter.share < 0.3, `${onlyGutter.share}`);
});

test("nothing is fired when the page hides the whole backdrop or shows only its very bottom", () => {
  assert.equal(pickBurstSpot([], DESKTOP, REACH), null);
  assert.equal(pickBurstSpot(openWhere((x, y) => y > 800), DESKTOP, REACH), null);
});

test("on an open page the shells do not all burst at the same place", () => {
  const spots = openWhere(() => true);
  const places = new Set([0, 0.25, 0.5, 0.75, 0.99].map((roll) => JSON.stringify(pickBurstSpot(spots, DESKTOP, REACH, () => roll).at)));
  assert.equal(places.size, 5);
});

test("a phone is read more closely, so the narrow gaps between its cards are found", () => {
  const gap = openWhere((x, y) => y > 380 && y < 405, PHONE);
  const { at, share } = pickBurstSpot(gap, PHONE, burstReach(PHONE));
  assert.ok(at.y > 380 && at.y < 405);
  assert.ok(share > 0 && share < 0.5, `${share}`);
});

test("one shell without a night sky climbs from the bottom edge and is over in a few seconds", () => {
  for (const stage of [DESKTOP, PHONE]) {
    for (let i = 0; i < 12; i++) {
      const at = { x: stage.width * 0.7, y: stage.height * 0.4 };
      const show = buildBackdropShow(stage, at);
      assert.equal(show.shells.length, 1);
      assert.equal(show.night, 0);
      assert.deepEqual(show.shells[0].at, at);
      assert.equal(show.shells[0].from.y, stage.height);
      assert.ok(show.lengthMs < 3500, `${show.lengthMs} ms`);
    }
  }
});
