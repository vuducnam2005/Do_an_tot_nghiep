import { prefersReducedMotion } from "./glow-sprites";

/** Rendered once by SiteShell. It scrolls with the page, so a splash stays on its card. */
export const SPLASH_LAYER_ID = "sf-splash-layer";

const MAX_LIVE_SPLASHES = 10;
const RIPPLE_MS = 760;
const DROPS_MS = 640;

export interface Landing {
  card: HTMLElement;
  /** Side the card was heading for: the drops leave there. */
  heading: -1 | 1;
  /** Time until this card touches down. */
  inMs: number;
}

let liveSplashes = 0;

/**
 * A soft ripple around each card of a row and a few drops that hop off it. The whole row is measured
 * and built in one go and then runs without the page's script, so no card is disturbed as it lands.
 */
export function splashRow(grid: HTMLElement, landings: readonly Landing[]): void {
  const layer = document.getElementById(SPLASH_LAYER_ID);
  if (!layer || document.hidden || prefersReducedMotion()) return;

  // The cards are still moving, so their slots are read from the layout, which ignores transforms.
  const origin = layer.getBoundingClientRect();
  const box = grid.getBoundingClientRect();
  const spots = landings
    .map(({ card, heading, inMs }) => {
      const inside = card.offsetParent === grid;
      return {
        heading,
        inMs,
        left: box.left - grid.scrollLeft + card.offsetLeft + (inside ? grid.clientLeft : -grid.offsetLeft),
        top: box.top + card.offsetTop + (inside ? grid.clientTop : -grid.offsetTop),
        width: card.offsetWidth,
        height: card.offsetHeight,
        radius: getComputedStyle(card).borderRadius,
      };
    })
    .filter((s) => s.top + s.height > 0 && s.top < window.innerHeight && s.left + s.width > 0 && s.left < window.innerWidth)
    .slice(0, MAX_LIVE_SPLASHES - liveSplashes);
  if (spots.length === 0) return;

  const row = document.createElement("div");
  const parts = spots.map((spot) => {
    const splash = document.createElement("div");
    splash.className = "sf-splash";
    splash.style.cssText =
      `left:${(spot.left - origin.left).toFixed(1)}px;top:${(spot.top - origin.top).toFixed(1)}px;` +
      `width:${spot.width}px;height:${spot.height}px;border-radius:${spot.radius}`;
    const ripple = document.createElement("span");
    ripple.className = "sf-droplet-ripple";
    const drops = document.createElement("span");
    drops.className = `sf-droplets ${spot.heading > 0 ? "sf-droplets-right" : "sf-droplets-left"}`;
    splash.append(ripple, drops);
    row.append(splash);
    return { ripple, drops, delay: Math.max(0, spot.inMs) };
  });
  layer.append(row);
  liveSplashes += spots.length;

  const running = parts.flatMap(({ ripple, drops, delay }) => [
    ripple.animate(
      [
        { opacity: 0, transform: "scale3d(0.97, 0.97, 1)", easing: "ease-out" },
        { offset: 0.22, opacity: 0.9, transform: "scale3d(1.012, 1.012, 1)", easing: "ease-out" },
        { opacity: 0, transform: "scale3d(1.075, 1.075, 1)" },
      ],
      { duration: RIPPLE_MS, delay, fill: "both" },
    ),
    drops.animate(
      [
        { opacity: 0, transform: "translate3d(0, 2px, 0) scale3d(0.95, 0.97, 1)", easing: "cubic-bezier(0.2, 0.7, 0.4, 1)" },
        { offset: 0.4, opacity: 1, transform: "translate3d(0, -12px, 0) scale3d(1.02, 1, 1)", easing: "cubic-bezier(0.5, 0, 0.8, 0.6)" },
        { opacity: 0, transform: "translate3d(0, 9px, 0) scale3d(1.06, 1.01, 1)" },
      ],
      { duration: DROPS_MS, delay, fill: "both" },
    ),
  ]);
  void Promise.allSettled(running.map((animation) => animation.finished)).then(() => {
    liveSplashes -= spots.length;
    row.remove();
  });
}
