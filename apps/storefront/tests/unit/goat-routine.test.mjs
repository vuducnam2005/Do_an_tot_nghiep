import test from "node:test";
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { GOAT_POSE_COUNT, goatLandings, goatLeaps, goatPath, goatPose, goatRoutine } from "../../src/lib/goat-routine.ts";
import { goatCell } from "../../src/lib/goat-painter.ts";

const read = (frame) => {
  const [, stage, self, ground, sx, sy] =
    /translate3d\(calc\((-?[\d.]+)vw \+ (-?[\d.]+)%\), (-?[\d.]+)vh, 0\) scale\((-?[\d.]+), ([\d.]+)\)/.exec(frame.transform);
  return { offset: frame.offset, stage: +stage, self: +self, ground: +ground, sx: +sx, sy: +sy };
};
const hidden = ({ stage, self }) => (stage === 0 && self === -110) || (stage === 100 && self === 10);

for (const wide of [true, false]) {
  const name = wide ? "wide" : "narrow";
  const routine = goatRoutine(wide);
  const path = goatPath(routine).map(read);

  test(`the goat's path has no jump the shopper could see (${name})`, () => {
    assert.equal(path[0].offset, 0);
    assert.ok(Math.abs(path.at(-1).offset - 1) < 1e-9);
    for (let i = 1; i < path.length; i++) assert.ok(path[i].offset >= path[i - 1].offset - 1e-9);
    // A leg starts where the last one ended; it changes height, size or direction only behind an edge.
    for (let i = 2; i < path.length; i += 2) {
      const now = { ...path[i], offset: 0 };
      const before = { ...path[i - 1], offset: 0 };
      assert.deepEqual([now.stage, now.self], [before.stage, before.self]);
      if (!hidden(now)) assert.deepEqual(now, before);
    }
    assert.deepEqual([path.at(-1).stage, path.at(-1).self], [path[0].stage, path[0].self]);
  });

  test(`the goat faces the way it runs and greets once from each side (${name})`, () => {
    const rests = [];
    for (let i = 0; i < path.length; i += 2) {
      const way = Math.sign(path[i + 1].stage - path[i].stage);
      if (way === 0) rests.push(path[i]);
      else assert.equal(Math.sign(path[i].sx), way);
    }
    assert.deepEqual(rests.map((rest) => Math.sign(rest.sx)).sort(), [-1, 1]);
    assert.equal(rests[0].stage + rests[1].stage, 100);
  });

  test(`the legs never skip a pose, not even on a slow screen (${name})`, () => {
    // Between two screen frames the goat moves on by at most a few hundredths of a stride.
    let last = null;
    for (let t = 0; t < routine.seconds; t += 1 / 240) {
      const { pose, next, mix } = goatPose(routine, t);
      assert.ok(mix >= 0 && mix < 1);
      for (const n of [pose, next]) assert.ok(Number.isInteger(n) && n >= 0 && n < GOAT_POSE_COUNT, `pose ${n} at ${t}`);
      const at = pose + mix;
      if (last !== null && pose < 64 && last < 64) {
        const step = (at - last + 64) % 64;
        assert.ok(step < 1.2 || step > 63.99 || path.some((p) => hidden(p) && Math.abs(p.offset * routine.seconds - t) < 0.01), `step ${step} at ${t}`);
      }
      last = at;
    }
  });

  test(`it is airborne only during its leaps and lands on the ground (${name})`, () => {
    const frames = goatLeaps(routine, { opacity: 1 }, { opacity: 0 });
    assert.equal(frames.filter((frame) => frame.opacity === 0).length, routine.leaps.length);
    for (let i = 1; i < frames.length; i++) assert.ok(frames[i].offset >= frames[i - 1].offset && frames[i].offset <= 1);
    for (const { up, down } of routine.leaps) {
      assert.equal(Math.round(goatPose(routine, up + 1e-6).pose), 34);
      assert.ok(Math.abs(goatPose(routine, down + 1e-6).pose - 54) <= 1);
    }
    assert.equal(goatLandings(routine).length, routine.leaps.length);
  });
}

test("every pose has its own place on a sheet that exists", () => {
  const seen = new Set();
  for (let pose = 0; pose < GOAT_POSE_COUNT; pose++) {
    const { sheet, x, y, width, height } = goatCell(pose);
    assert.ok(x + width <= 1.0001 && y + height <= 1.0001);
    seen.add(`${sheet} ${x.toFixed(3)} ${y.toFixed(3)}`);
    for (const size of ["l", "s"]) {
      assert.ok(existsSync(new URL(`../../public/images/tet-goat/${size}${sheet}.webp`, import.meta.url)), `${size}${sheet}`);
    }
  }
  assert.equal(seen.size, GOAT_POSE_COUNT);
});
