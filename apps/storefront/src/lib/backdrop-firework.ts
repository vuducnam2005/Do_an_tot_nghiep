/**
 * Where a firework in the backdrop can be seen. Cards cover most of the painted landscape, so a shell
 * at a random place would nearly always burst unseen behind them. Pure maths, no DOM.
 */

export interface Spot {
  x: number;
  y: number;
}

/** Distance between two sample points on the screen; the gaps between the cards of a phone are narrow. */
export function sampleStep(screenWidth: number): number {
  return screenWidth < 768 ? 24 : 48;
}

/** Lower than this a shell has hardly climbed when it bursts. */
const LOWEST_BURST = 0.78;
/** Any spot this close to the best one will do, so the shells do not all burst at the same place. */
const GOOD_ENOUGH = 0.82;

/**
 * Picks a burst point among the `open` sample points, those where the backdrop shows. `share` says how
 * much of the burst will be seen, 0 to 1; its heart counts most, because the sparks are densest there.
 */
export function pickBurstSpot(
  open: readonly Spot[],
  screen: { width: number; height: number },
  reach: number,
  random: () => number = Math.random,
): { at: Spot; share: number } | null {
  const whole = (Math.PI * reach ** 2) / 3 / sampleStep(screen.width) ** 2;
  const scored = open
    .filter((spot) => spot.y <= screen.height * LOWEST_BURST)
    .map((at) => {
      let seen = 0;
      for (const other of open) seen += Math.max(0, 1 - Math.hypot(other.x - at.x, other.y - at.y) / reach);
      return { at, share: Math.min(1, seen / whole) };
    });
  if (scored.length === 0) return null;
  const best = Math.max(...scored.map((spot) => spot.share));
  const good = scored.filter((spot) => spot.share >= best * GOOD_ENOUGH);
  return good[Math.min(good.length - 1, Math.floor(random() * good.length))];
}
