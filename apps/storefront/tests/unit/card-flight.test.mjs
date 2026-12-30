import test from "node:test";
import assert from "node:assert/strict";
import { buildVelvetRise, SHEEN_AT, SHEEN_MS, velvetShape, velvetTempo, waveStaggerDelays } from "../../src/lib/card-flight.ts";

function parse(frame) {
  const args = (name) => frame.transform.match(new RegExp(`(?:^| )${name}\\(([^)]*)\\)`))[1].split(",").map(parseFloat);
  const [x, y, z] = args("translate3d");
  const [sx, sy, sz] = args("scale3d");
  return { at: frame.offset, opacity: frame.opacity, x, y, z, sx, sy, sz, tilt: args("rotateX")[0], depth: args("perspective")[0] };
}

const SHAPES = {
  desktop: velvetShape(false, false, 1),
  mobile: velvetShape(true, false, 1),
  panel: velvetShape(false, true, 1),
  upwards: velvetShape(false, false, -1),
};

test("a card lifts 64 px on a desktop, 40 px on a phone, 16 px in a panel, and comes down when scrolling up", () => {
  assert.deepEqual(SHAPES.desktop, { liftPx: 64, tiltXDeg: 16 });
  assert.deepEqual(SHAPES.mobile, { liftPx: 40, tiltXDeg: 10 });
  assert.equal(SHAPES.upwards.liftPx, -36);
  assert.equal(velvetShape(true, false, -1).liftPx, -36);
  for (const dir of [-1, 1]) assert.equal(velvetShape(false, true, dir).liftPx, 16);
});

for (const [name, shape] of Object.entries(SHAPES)) {
  const frames = buildVelvetRise(shape).map(parse);

  test(`${name}: starts lifted, tilted back and almost clear, and rests exactly in its slot`, () => {
    const first = frames[0];
    assert.deepEqual([first.at, first.x, first.y, first.sx, first.tilt], [0, 0, shape.liftPx, 0.92, shape.tiltXDeg]);
    assert.ok(first.opacity > 0 && first.opacity <= 0.02);
    const last = frames.at(-1);
    assert.deepEqual([last.at, last.opacity, last.x, last.y, last.sx, last.sy, last.tilt], [1, 1, 0, 0, 1, 1, 0]);
  });

  test(`${name}: never moves sideways and never shows a card larger than it is`, () => {
    frames.forEach((f, i) => {
      assert.deepEqual([f.x, f.z, f.sz, f.depth], [0, 0, 1, 1050]);
      assert.equal(f.sx, f.sy);
      assert.ok(f.sx <= 1, `scale ${f.sx}`);
      if (i === 0) return;
      const before = frames[i - 1];
      assert.ok(f.at > before.at && f.sx >= before.sx && f.opacity >= before.opacity, "only grows and clears up");
      assert.ok(Math.abs(f.y) <= Math.abs(before.y) && f.tilt <= before.tilt, "never swings back");
      assert.ok(f.y * shape.liftPx >= 0, "never overshoots its slot");
    });
  });

  test(`${name}: slows down all the way, without a jolt`, () => {
    const steps = frames.slice(1).map((f, i) => Math.abs(f.y - frames[i].y));
    steps.slice(1).forEach((step, i) => assert.ok(step <= steps[i] + 0.011, "a later step is never longer"));
    assert.ok(steps.at(-1) < 0.02, `still moving ${steps.at(-1)} px in the last step`);
  });
}

test("a card is fully opaque after 28% of the rise", () => {
  const frames = buildVelvetRise(SHAPES.desktop).map(parse);
  assert.ok(frames.filter((f) => f.at >= 0.28).every((f) => f.opacity === 1));
});

test("the rise can be seen: a card that has cleared up still has a good part of the way to go", () => {
  for (const [name, half, full] of [["desktop", 40, 24], ["mobile", 25, 15]]) {
    const frames = buildVelvetRise(SHAPES[name]).map(parse);
    const [atHalf, atFull] = [frames.find((f) => f.opacity >= 0.5), frames.find((f) => f.opacity === 1)];
    assert.ok(atHalf.y >= half, `${name}: only ${atHalf.y} px left once half clear`);
    assert.ok(atFull.y >= full, `${name}: only ${atFull.y} px left once fully clear`);
    assert.ok(atFull.tilt >= SHAPES[name].tiltXDeg / 3, `${name}: only ${atFull.tilt} degrees left once fully clear`);
  }
});

test("the wave runs along the diagonal, left to right and top to bottom", () => {
  const twoRows = [0, 1, 2, 3, 4, 5, 6, 7];
  assert.deepEqual(waveStaggerDelays(twoRows, 4, 38, 56, 420), [0, 38, 76, 114, 56, 94, 132, 170]);
  // The same wave further down the shelf: the first card never waits for rows that are already up.
  assert.deepEqual(waveStaggerDelays(twoRows.map((i) => i + 12), 4, 38, 56, 420), [0, 38, 76, 114, 56, 94, 132, 170]);
  // The rest of a half-filled row.
  assert.deepEqual(waveStaggerDelays([3, 4], 5, 38, 56, 420), [0, 38]);
  assert.deepEqual(waveStaggerDelays([7], 5, 38, 56, 420), [0]);
  assert.deepEqual(waveStaggerDelays([], 5, 38, 56, 420), []);
});

test("a long wave closes up evenly to fit the time it is given", () => {
  const cols = 5;
  const slots = Array.from({ length: 60 }, (_, i) => i);
  for (const speed of [0, 900, 2200, 9000]) {
    const { colGap, rowGap, maxSpread } = velvetTempo(speed, false);
    const delays = waveStaggerDelays(slots, cols, colGap, rowGap, maxSpread);
    assert.equal(Math.min(...delays), 0);
    assert.equal(Math.max(...delays), maxSpread);
    slots.forEach((slot, i) => {
      if (slot % cols > 0) assert.ok(delays[i] > delays[i - 1], "left before right");
      if (slot >= cols) assert.ok(delays[i] > delays[i - cols], "top before bottom");
    });
  }
});

test("the tempo is calm on a slow scroll and short on a fast one", () => {
  assert.deepEqual(velvetTempo(0, false), { duration: 700, colGap: 70, rowGap: 90, maxSpread: 520 });
  assert.deepEqual(velvetTempo(0, true), { duration: 600, colGap: 60, rowGap: 90, maxSpread: 520 });
  for (const isMobile of [false, true]) {
    for (const speed of [2200, 8000]) {
      assert.deepEqual(velvetTempo(speed, isMobile), { duration: 400, colGap: 28, rowGap: 36, maxSpread: 280 });
    }
  }
});

test("the tempo follows the scroll speed without steps", () => {
  for (const isMobile of [false, true]) {
    for (let speed = 0; speed < 2600; speed += 50) {
      const [slow, fast] = [velvetTempo(speed, isMobile), velvetTempo(speed + 50, isMobile)];
      for (const [key, limit] of [["duration", 13], ["colGap", 3], ["rowGap", 3], ["maxSpread", 9]]) {
        const drop = slow[key] - fast[key];
        assert.ok(drop >= 0 && drop <= limit, `${key} drops ${drop} at ${speed} px/s`);
      }
    }
  }
});

test("the light starts once the card lies flat and is gone soon after", () => {
  const { duration } = velvetTempo(0, false);
  const { y, tilt } = buildVelvetRise(SHAPES.desktop).map(parse).find((f) => f.at >= SHEEN_AT);
  assert.ok(Math.abs(y) < 0.1 && tilt < 0.1, `still ${y} px and ${tilt} degrees away`);
  assert.ok(duration * SHEEN_AT + SHEEN_MS < 1400);
});
