/**
 * "Velvet wave": every card stays in its own column and rises into its slot while it opens up from a
 * backward tilt. The cards follow each other along the diagonal of the shelf, and a band of light
 * crosses each one as it lands. Pure maths, no DOM.
 *
 * A card has to clear up well before it slows down. If most of the way is behind it while it is still
 * see-through, the shopper sees no effect at all.
 */

const FRAMES = 40;
const START_SCALE = 0.92;
const START_OPACITY = 0.01;
const PERSPECTIVE_PX = 1050;
/** Share of the rise after which a card is fully opaque. */
const FADE_SHARE = 0.28;
/** The higher, the earlier the card slows down and the longer it glides out. */
const SETTLE_POWER = 2.6;
/** From this scroll speed on the wave is at its shortest. */
const FULL_HURRY_PX_PER_SEC = 2200;

/**
 * Share of the rise at which the light starts to cross the card: once it is flat. Light over a card that
 * is still tilted costs dropped frames, because the browser has to cut a moving layer to a turning shape.
 */
export const SHEEN_AT = 0.96;
export const SHEEN_MS = 650;

export interface VelvetTempo {
  duration: number;
  /** Wait between one column and the next, and between one row and the next. */
  colGap: number;
  rowGap: number;
  /** Longest wait between the first and the last card of one wave. */
  maxSpread: number;
}

export interface VelvetShape {
  /** Start offset in px: below the slot (+), or above it (-) when the shopper scrolls up. */
  liftPx: number;
  /** Backward tilt at the start in degrees. */
  tiltXDeg: number;
}

/** Shorter rises in a tighter wave the faster the page moves, without steps. */
export function velvetTempo(scrollPxPerSec: number, isMobile: boolean): VelvetTempo {
  const hurry = smoothstep(scrollPxPerSec / FULL_HURRY_PX_PER_SEC);
  const between = (calm: number, fast: number) => Math.round(calm + (fast - calm) * hurry);
  return {
    duration: between(isMobile ? 600 : 700, 400),
    colGap: between(isMobile ? 60 : 70, 28),
    rowGap: between(90, 36),
    maxSpread: between(520, 280),
  };
}

/** A card always moves the way the page does; inside a scrolling panel (the mini cart) it hardly moves. */
export function velvetShape(isMobile: boolean, inPanel: boolean, scrollDir: -1 | 1): VelvetShape {
  const fromBelow = isMobile ? 40 : 64;
  return {
    liftPx: inPanel ? 16 : scrollDir < 0 ? -36 : fromBelow,
    tiltXDeg: isMobile ? 10 : 16,
  };
}

/**
 * Start delays of a diagonal wave: left to right, top to bottom. `slots` are the places of the cards in
 * a grid of `cols` columns, counted from 0. The first card starts at once and a long wave closes up to
 * fit `maxSpread`.
 */
export function waveStaggerDelays(
  slots: readonly number[],
  cols: number,
  colGap: number,
  rowGap: number,
  maxSpread: number,
): number[] {
  const raw = slots.map((slot) => Math.floor(slot / cols) * rowGap + (slot % cols) * colGap);
  const first = Math.min(...raw);
  const spread = Math.max(...raw) - first;
  const squeeze = spread > maxSpread ? maxSpread / spread : 1;
  return raw.map((delay) => Math.round((delay - first) * squeeze));
}

function smoothstep(t: number): number {
  const c = Math.min(1, Math.max(0, t));
  return c * c * (3 - 2 * c);
}

/** The same for every card, so it is worked out once. */
const CURVE = Array.from({ length: FRAMES + 1 }, (_, i) => {
  const t = i / FRAMES;
  const left = (1 - t) ** SETTLE_POWER;
  return {
    offset: t,
    opacity: Number((START_OPACITY + (1 - START_OPACITY) * smoothstep(t / FADE_SHARE)).toFixed(3)),
    left,
    // Never past 1: a card shown larger than its size has blurred text and prices.
    scale: Number((1 - (1 - START_SCALE) * left).toFixed(4)),
  };
});

/** Keyframes for `Element.animate`; the same ones serve every card of a wave. */
export function buildVelvetRise({ liftPx, tiltXDeg }: VelvetShape): Keyframe[] {
  return CURVE.map(({ offset, opacity, left, scale }) => ({
    offset,
    opacity,
    transform:
      `translate3d(0px, ${(liftPx * left).toFixed(2)}px, 0px) perspective(${PERSPECTIVE_PX}px) ` +
      `rotateX(${(tiltXDeg * left).toFixed(3)}deg) scale3d(${scale}, ${scale}, 1)`,
  }));
}
