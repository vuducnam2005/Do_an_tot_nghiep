import test from "node:test";
import assert from "node:assert/strict";
import { buildFlight, flightTempo, launchDrop, launchReach, lineUp, sideOf, TOUCHDOWN } from "../../src/lib/card-flight.ts";

function parse(frame) {
  const args = (name) => frame.transform.match(new RegExp(`(?:^| )${name}\\(([^)]*)\\)`))[1].split(",").map(parseFloat);
  const [x, y] = args("translate3d");
  const [sx, sy] = args("scale3d");
  return { at: frame.offset, opacity: frame.opacity, x, y, sx, sy, deg: args("rotate")[0], turn: args("rotateY")[0] };
}

const row = (r, cols, cardWidth = 260, gap = 12) =>
  Array.from({ length: cols }, (_, col) => ({ row: r, col, centerX: 24 + col * (cardWidth + gap) + cardWidth / 2, width: cardWidth }));

test("a row splits into a left and a right line, a middle column alternates by row", () => {
  assert.deepEqual([0, 1, 2, 3, 4].map((col) => sideOf(col, 0, 5)), [-1, -1, -1, 1, 1]);
  assert.equal(sideOf(2, 1, 5), 1);
  assert.deepEqual([0, 1].map((r) => sideOf(0, r, 1)), [-1, 1]);
});

test("every card starts just outside the screen edge, whatever its slot", () => {
  for (const viewport of [390, 1440]) {
    for (const inset of [100, viewport / 2]) {
      const half = (170 * 0.17) / 2;
      assert.ok(inset + launchReach(-1, { centerX: inset, width: 170 }, viewport) + half <= 1);
      const centerX = viewport - inset;
      assert.ok(centerX + launchReach(1, { centerX, width: 170 }, viewport) - half >= viewport - 1);
    }
  }
});

test("the card with the furthest slot leads and the others follow one by one", () => {
  // Five columns, first row: the middle card belongs to the left line and has the longest way.
  assert.deepEqual(lineUp(row(0, 5), 5, 100, 1, 600), [200, 100, 0, 0, 100]);
});

test("the line starts with the row that comes into view first, in both scroll directions", () => {
  const slots = [...row(0, 4), ...row(1, 4)];
  assert.deepEqual(lineUp(slots, 4, 100, 1, 600), [100, 0, 0, 100, 300, 200, 200, 300]);
  assert.deepEqual(lineUp(slots, 4, 100, -1, 600), [300, 200, 200, 300, 100, 0, 0, 100]);
});

test("two columns close like a zip, and a long line fits the time it is given", () => {
  assert.deepEqual(lineUp([...row(0, 2), ...row(1, 2)], 2, 100, 1, 600), [0, 50, 100, 150]);
  const many = lineUp([0, 1, 2, 3, 4, 5, 6, 7].flatMap((r) => row(r, 4)), 4, 112, 1, 620);
  assert.equal(Math.max(...many), 620);
});

const flown = (dx, dy = 96) => buildFlight({ dx, dy, lean: 12, turn: 38 }).map(parse);

test("a card starts at a sixth of its size, hidden, and rests exactly in its slot", () => {
  const frames = flown(-600);
  assert.deepEqual([frames[0].opacity, frames[0].x, frames[0].y, frames[0].sx], [0, -600, 96, 0.17]);
  const last = frames.at(-1);
  assert.deepEqual(
    [last.at, last.opacity, last.x, last.y, last.sx, last.sy, last.deg, last.turn].map((n) => n + 0),
    [1, 1, 0, 0, 1, 1, 0, 0],
  );
  frames.slice(1).forEach((f, i) => {
    assert.ok(f.x >= frames[i].x, "never moves back");
    assert.ok(f.sx >= frames[i].sx && f.sx <= 1, "only grows, never past its size: the text stays sharp");
    assert.equal(f.sx, f.sy);
  });
});

test("it is still small when most of the way is done, then zooms up into the slot", () => {
  const frames = flown(-600);
  const nearlyThere = frames.find((f) => Math.abs(f.x) < 600 * 0.25);
  assert.ok(nearlyThere.sx < 0.5, `already ${nearlyThere.sx}`);
  const landed = frames.find((f) => f.at >= TOUCHDOWN);
  assert.ok(Math.abs(landed.x) < 8, `still ${landed.x} px away`);
  assert.ok(landed.sx > 0.9, `only ${landed.sx}`);
});

test("speed never jumps: it pulls away gently, and place, size and turn change without a corner", () => {
  const frames = flown(-600);
  for (const [key, limit] of [["x", 0.2], ["sx", 0.2], ["deg", 0.3], ["turn", 0.2]]) {
    const steps = frames.slice(1).map((f, i) => f[key] - frames[i][key]);
    const fastest = Math.max(...steps.map(Math.abs));
    const jumps = steps.map((step, i) => Math.abs(step - (steps[i - 1] ?? (key === "deg" ? step : 0))) / fastest);
    assert.ok(Math.max(...jumps) < limit, `${key}: ${Math.max(...jumps).toFixed(3)} of its top speed in one step`);
  }
});

test("in the slot it swings over once, softly, and calms down", () => {
  for (const dx of [-600, 600]) {
    const turns = flown(dx).filter((f) => f.at >= TOUCHDOWN - 0.03).map((f) => f.deg * Math.sign(dx));
    const over = Math.max(...turns);
    const back = Math.min(...turns);
    assert.ok(over > 1 && over < 2.2, `over by ${over}`);
    assert.ok(back < -0.2 && Math.abs(back) < over / 2, `back by ${back}`);
  }
});

test("a card leaves the edge where it can be seen, near its slot", () => {
  assert.equal(launchDrop(450, 60, 80, 900), 60);
  // A slot that only peeks in from below, or from above when scrolling up.
  assert.equal(launchDrop(1040, 60, 80, 900), 780 - 1040);
  assert.equal(launchDrop(-40, -60, 80, 900), 200 + 40);
});

test("faster scrolling gives shorter flights in a tighter line, without steps", () => {
  assert.deepEqual(flightTempo(0), { duration: 1500, gap: 110 });
  assert.deepEqual(flightTempo(4000), { duration: 740, gap: 36 });
  for (let speed = 0; speed < 3000; speed += 50) {
    const [slow, fast] = [flightTempo(speed), flightTempo(speed + 50)];
    assert.ok(slow.duration >= fast.duration && slow.duration - fast.duration < 32);
  }
});
