/**
 * Flight of a row of cards into the grid: they leave the two screen edges small and turned a little
 * sideways, one behind the other, swoop into their slot while they grow and open up, and swing out
 * softly. Every value runs on one curve from the first to the last moment, without a corner in its
 * speed: that is what makes it look smooth. Pure maths, no DOM.
 */

const FRAMES = 72;
const LAUNCH_SCALE = 0.17;
const MAX_REACH = 1100;
/** How far the path rises above the straight line half way, in px. */
const ARC_PX = 26;
/** Shares of the flight between which the card grows. */
const ZOOM_FROM = 0.04;
const ZOOM_TO = 0.84;
/** Depth of the sideways turn: smaller looks closer. */
const PERSPECTIVE_PX = 900;

/** Share of the flight at which the card is in its slot; the rest is it swinging out. */
export const TOUCHDOWN = 0.7;

export interface FlightTempo {
  duration: number;
  /** Time between one card and the next in the same line. */
  gap: number;
}

export interface FlightShape {
  /** Launch offset in px; negative comes from the left. */
  dx: number;
  /** Launch offset down (+) or up (-) in px. */
  dy: number;
  /** Lean at launch in degrees. It swings out like a pendulum; about an eighth is left at touchdown. */
  lean: number;
  /** Sideways turn at launch in degrees. */
  turn: number;
}

export interface GridSlot {
  row: number;
  col: number;
  /** Centre of the slot on screen and width of the card, in px. */
  centerX: number;
  width: number;
}

/** Shorter flights in a tighter line the faster the page moves, without steps between rows. */
export function flightTempo(scrollPxPerSec: number): FlightTempo {
  const hurry = smoothstep((scrollPxPerSec - 300) / 2100);
  return { duration: Math.round(1500 - 760 * hurry), gap: Math.round(110 - 74 * hurry) };
}

/** Left half of a row comes from the left, right half from the right, a middle column alternates by row. */
export function sideOf(col: number, row: number, cols: number): -1 | 1 {
  const fromMiddle = col - (cols - 1) / 2;
  if (Math.abs(fromMiddle) < 0.001) return row % 2 === 0 ? -1 : 1;
  return fromMiddle < 0 ? -1 : 1;
}

/** Distance from the slot to just outside the screen edge, signed by side. */
export function launchReach(side: -1 | 1, slot: Pick<GridSlot, "centerX" | "width">, viewportWidth: number): number {
  const toEdge = side < 0 ? slot.centerX : viewportWidth - slot.centerX;
  return side * Math.round(Math.min(MAX_REACH, Math.max(0, toEdge) + (slot.width * LAUNCH_SCALE) / 2));
}

/**
 * Start delays. Each side is one line: the card with the furthest slot leads, so nobody overtakes.
 * `scrollDir` -1 (scrolling up) lets the lowest row lead. A long line closes up to fit `maxSpread`.
 */
export function lineUp(
  slots: readonly GridSlot[],
  cols: number,
  gap: number,
  scrollDir: -1 | 1,
  maxSpread: number,
): number[] {
  const order = slots.map((slot, i) => ({ i, slot, side: sideOf(slot.col, slot.row, cols) }));
  order.sort((a, b) => {
    if (a.slot.row !== b.slot.row) return (a.slot.row - b.slot.row) * scrollDir;
    return Math.abs(a.slot.col - (cols - 1) / 2) - Math.abs(b.slot.col - (cols - 1) / 2);
  });

  const places = new Array<number>(slots.length).fill(0);
  const next = { [-1]: 0, [1]: 0 };
  for (const { i, side } of order) {
    places[i] = next[side];
    next[side] += 1;
  }
  // One or two columns: the sides take turns, like a zip.
  if (cols <= 2) order.forEach(({ i, side }) => (places[i] += side > 0 ? 0.5 : 0));

  const last = Math.max(0, ...places);
  const step = last > 0 ? Math.min(gap, maxSpread / last) : 0;
  return places.map((place) => Math.round(place * step));
}

/** Height at which a card leaves the screen edge: near its slot, but always where it can be seen. */
export function launchDrop(centerY: number, follow: number, viewTop: number, viewBottom: number): number {
  const margin = Math.min(120, (viewBottom - viewTop) * 0.15);
  return Math.round(Math.min(viewBottom - margin, Math.max(viewTop + margin, centerY + follow)) - centerY);
}

function smoothstep(t: number): number {
  const c = Math.min(1, Math.max(0, t));
  return c * c * (3 - 2 * c);
}

/** Like `smoothstep`, but its acceleration is smooth too. */
function smootherstep(t: number): number {
  const c = Math.min(1, Math.max(0, t));
  return c * c * c * (c * (6 * c - 15) + 10);
}

/** The same for every card, so it is worked out once. */
const CURVE = Array.from({ length: FRAMES + 1 }, (_, i) => {
  const t = i / FRAMES;
  // Pulls away gently, is fastest after a fifth of the time and glides in for the rest.
  const left = (1 - t) ** 5 * (1 + 5 * t);
  const zoom = smootherstep((t - ZOOM_FROM) / (ZOOM_TO - ZOOM_FROM));
  return {
    offset: t,
    opacity: Number(smoothstep(t / 0.1).toFixed(3)),
    left,
    drop: smoothstep(left),
    arc: 4 * left * (1 - left),
    // Even growth to the eye: the same percentage, not the same pixels, in the same time.
    scale: Number((LAUNCH_SCALE ** (1 - zoom)).toFixed(4)),
    turn: 1 - zoom,
    // A pendulum that speeds up and dies out: through the middle before touchdown, once over, once back.
    swing: Math.cos(3 * Math.PI * t ** 3.6) * (1 - t) ** 1.5,
  };
});

/** Keyframes for `Element.animate`. */
export function buildFlight({ dx, dy, lean, turn }: FlightShape): Keyframe[] {
  const side = dx < 0 ? -1 : 1;
  return CURVE.map((at) => ({
    offset: at.offset,
    opacity: at.opacity,
    transform:
      `translate3d(${(dx * at.left).toFixed(2)}px, ${(dy * at.drop - ARC_PX * at.arc).toFixed(2)}px, 0) ` +
      `perspective(${PERSPECTIVE_PX}px) rotateY(${(side * turn * at.turn).toFixed(3)}deg) ` +
      `rotate(${(-side * lean * at.swing).toFixed(3)}deg) scale3d(${at.scale}, ${at.scale}, 1)`,
  }));
}
