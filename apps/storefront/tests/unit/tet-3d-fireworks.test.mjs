import test from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";

// The app resolves "./glow-sprites" through its bundler; plain node needs the file extension.
registerHooks({
  resolve(specifier, context, next) {
    return next(/^\.\/[\w-]+$/.test(specifier) ? `${specifier}.ts` : specifier, context);
  },
});
const { buildFireworkShow, driftAfter, nightAlpha } = await import("../../src/lib/tet-3d-fireworks.ts");

const DESKTOP = { width: 1440, height: 900 };
const PHONE = { width: 375, height: 812 };
const sparks = (show) => show.shells.flatMap((s) => s.groups).reduce((sum, g) => sum + g.rays.length, 0);

test("each occasion has its own show", () => {
  const count = (kind) => buildFireworkShow(kind, DESKTOP).shells.length;
  assert.deepEqual(["welcome", "lucky", "salute", "finale", "paid"].map(count), [2, 2, 3, 5, 2]);
});

test("the finale fires five shells in 3.8 seconds, each higher than the one before", () => {
  const { shells, lengthMs } = buildFireworkShow("finale", DESKTOP);
  near(lengthMs, 3800);
  for (let i = 1; i < shells.length; i++) {
    assert.ok(shells[i].launchMs > shells[i - 1].launchMs);
    assert.ok(shells[i].at.y < shells[i - 1].at.y);
  }
  function near(actual, expected) {
    assert.ok(Math.abs(actual - expected) <= 60, `${actual}`);
  }
});

test("the welcome shells stay at the two flanks, clear of the text", () => {
  const [left, right] = buildFireworkShow("welcome", DESKTOP).shells;
  assert.ok(left.at.x < DESKTOP.width * 0.2 && right.at.x > DESKTOP.width * 0.8);
  assert.equal(nightAlpha(buildFireworkShow("welcome", DESKTOP), 500), 0);
});

test("sparks fly towards the viewer as well as away, and phones draw half of them", () => {
  for (const kind of ["welcome", "lucky", "salute", "finale", "paid"]) {
    const show = buildFireworkShow(kind, DESKTOP);
    for (const shell of show.shells) {
      const near = shell.groups.filter((g) => g.near).flatMap((g) => g.rays);
      const far = shell.groups.filter((g) => !g.near).flatMap((g) => g.rays);
      assert.ok(near.length > 8 && far.length > 8);
      assert.ok(near.every((r) => r.z < 0) && far.every((r) => r.z >= 0));
      // Far groups are painted first, so near sparks cover them.
      const firstNear = shell.groups.findIndex((g) => g.near);
      assert.ok(shell.groups.slice(firstNear).every((g) => g.near));
    }
    const share = sparks(buildFireworkShow(kind, PHONE)) / sparks(show);
    assert.ok(share > 0.44 && share < 0.56, `${kind}: ${share}`);
  }
});

test("lucky shells take off from the button that was pressed", () => {
  const show = buildFireworkShow("lucky", DESKTOP, { x: 500, y: 640 });
  assert.ok(show.shells.every((s) => s.from.x === 500 && s.from.y === 640));
});

test("sparks slow down in the air and then sink", () => {
  const early = driftAfter(10, 0.968, 0.075);
  const late = driftAfter(90, 0.968, 0.075);
  assert.deepEqual(driftAfter(-5, 0.968, 0.075), { glide: 0, fall: 0 });
  assert.ok(late.glide > early.glide && late.glide < 0.968 / (1 - 0.968));
  assert.ok(late.fall > early.fall * 9);
});

test("a paid order is celebrated beside the receipt, and the page never gets darker", () => {
  const show = buildFireworkShow("paid", DESKTOP);
  for (let ms = 0; ms <= show.lengthMs; ms += 100) assert.equal(nightAlpha(show, ms), 0);
  const receipt = { left: DESKTOP.width / 2 - 224, right: DESKTOP.width / 2 + 224 };
  const [left, right] = show.shells;
  assert.ok(left.at.x < receipt.left && right.at.x > receipt.right);
  // Painted with body, not added up as light, which would vanish on a bright page.
  assert.ok(show.glowPx > 0);
});

test("the night sky fades in and out with the show", () => {
  const show = buildFireworkShow("finale", DESKTOP);
  assert.equal(nightAlpha(show, 0), 0);
  assert.equal(nightAlpha(show, 1500), show.night);
  assert.equal(nightAlpha(show, show.lengthMs), 0);
});
