/**
 * Pre-baked glow sprites for every canvas on the storefront.
 *
 * Halos and stars are painted ONCE into small offscreen canvases. Animation loops only call
 * `drawImage`, so no gradient or shadow work ever happens per frame.
 */

export const GLOW_COLORS = {
  champagne: "#FDE68A",
  amber: "#F59E0B",
  emerald: "#34D399",
  pearl: "#FFFDF7",
} as const;

const SPRITE_PX = 48;
const HALO_PX = 64;
const RAYS_PX = 384;
const RAY_COUNT = 18;
const FULLSCREEN_MAX_DPR = 1.5;

const cache = new Map<string, HTMLCanvasElement>();

function withAlpha(hex: string, alpha: number): string {
  const n = Number.parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
}

function bake(
  key: string,
  px: number,
  paint: (ctx: CanvasRenderingContext2D, center: number) => void,
): HTMLCanvasElement {
  const hit = cache.get(key);
  if (hit) return hit;
  const sprite = document.createElement("canvas");
  sprite.width = px;
  sprite.height = px;
  const ctx = sprite.getContext("2d");
  if (ctx) paint(ctx, px / 2);
  cache.set(key, sprite);
  return sprite;
}

function fillRadial(
  ctx: CanvasRenderingContext2D,
  center: number,
  stops: ReadonlyArray<readonly [number, string]>,
) {
  const gradient = ctx.createRadialGradient(center, center, 0, center, center, center);
  for (const [offset, color] of stops) gradient.addColorStop(offset, color);
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, center * 2, center * 2);
}

/** Bright round spark: near-white heart, tinted body, feathered edge. */
export function glowSprite(color: string): HTMLCanvasElement {
  return bake(`glow:${color}`, SPRITE_PX, (ctx, c) =>
    fillRadial(ctx, c, [
      [0, "rgba(255, 255, 250, 1)"],
      [0.16, withAlpha(color, 1)],
      [0.42, withAlpha(color, 0.36)],
      [1, withAlpha(color, 0)],
    ]),
  );
}

/** Four-point star sitting on its own soft halo. */
export function starSprite(color: string): HTMLCanvasElement {
  return bake(`star:${color}`, SPRITE_PX, (ctx, c) => {
    fillRadial(ctx, c, [
      [0, withAlpha(color, 0.62)],
      [0.36, withAlpha(color, 0.2)],
      [1, withAlpha(color, 0)],
    ]);
    const tracePoints = (outer: number, pinch: number) => {
      ctx.beginPath();
      ctx.moveTo(c, c - outer);
      ctx.quadraticCurveTo(c + pinch, c - pinch, c + outer, c);
      ctx.quadraticCurveTo(c + pinch, c + pinch, c, c + outer);
      ctx.quadraticCurveTo(c - pinch, c + pinch, c - outer, c);
      ctx.quadraticCurveTo(c - pinch, c - pinch, c, c - outer);
      ctx.closePath();
      ctx.fill();
    };
    ctx.fillStyle = color;
    tracePoints(c * 0.94, c * 0.13);
    // A small bright heart only: a larger one leaves the star looking hollow on white pages.
    ctx.fillStyle = "rgba(255, 255, 250, 0.9)";
    tracePoints(c * 0.32, c * 0.05);
  });
}

/** Wide feathered light pool. Baked at full strength; callers set the strength with globalAlpha. */
export function haloSprite(color: string): HTMLCanvasElement {
  return bake(`halo:${color}`, HALO_PX, (ctx, c) =>
    fillRadial(ctx, c, [
      [0, withAlpha(color, 1)],
      [0.5, withAlpha(color, 0.28)],
      [1, withAlpha(color, 0)],
    ]),
  );
}

/** Sun rays over a warm pool of light, for showing one item off. */
export function raysSprite(): HTMLCanvasElement {
  return bake("rays", RAYS_PX, (ctx, c) => {
    ctx.fillStyle = "rgba(245, 185, 58, 0.62)";
    const half = Math.PI / RAY_COUNT / 2;
    for (let i = 0; i < RAY_COUNT; i++) {
      const angle = (Math.PI * 2 * i) / RAY_COUNT;
      ctx.beginPath();
      ctx.moveTo(c, c);
      ctx.lineTo(c + Math.cos(angle - half) * c, c + Math.sin(angle - half) * c);
      ctx.lineTo(c + Math.cos(angle + half) * c, c + Math.sin(angle + half) * c);
      ctx.fill();
    }
    fillRadial(ctx, c, [
      [0, "rgba(253, 224, 128, 0.85)"],
      [0.45, "rgba(253, 224, 128, 0.4)"],
      [1, "rgba(253, 224, 128, 0)"],
    ]);
    // Fades the rays out towards the edge.
    ctx.globalCompositeOperation = "destination-in";
    fillRadial(ctx, c, [
      [0, "rgba(0, 0, 0, 1)"],
      [0.5, "rgba(0, 0, 0, 0.85)"],
      [1, "rgba(0, 0, 0, 0)"],
    ]);
  });
}

/** Satin ribbon with a metallic fold. Callers flip it around its long axis to make it flutter. */
export function ribbonSprite(front: string, back: string): HTMLCanvasElement {
  return bake(`ribbon:${front}:${back}`, SPRITE_PX, (ctx, c) => {
    const satin = ctx.createLinearGradient(3, 0, SPRITE_PX - 3, 0);
    satin.addColorStop(0, back);
    satin.addColorStop(0.35, front);
    satin.addColorStop(0.5, GLOW_COLORS.pearl);
    satin.addColorStop(0.65, front);
    satin.addColorStop(1, back);
    ctx.strokeStyle = satin;
    ctx.lineWidth = 8;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(5, c);
    ctx.bezierCurveTo(c * 0.7, c - 13, c * 1.3, c + 13, SPRITE_PX - 5, c);
    ctx.stroke();
  });
}

/** Paints every shared sprite during idle time, so the first tap only has to stamp them. */
export function warmGlowSprites(): () => void {
  const jobs: Array<() => void> = Object.values(GLOW_COLORS).flatMap((color) => [
    () => glowSprite(color),
    () => starSprite(color),
    () => haloSprite(color),
  ]);
  jobs.push(raysSprite);
  let timer = window.setTimeout(function next() {
    jobs.shift()?.();
    if (jobs.length > 0) timer = window.setTimeout(next, 30);
  }, 1200);
  return () => window.clearTimeout(timer);
}

/** Draws a sprite centred on (x, y) at `size` CSS pixels. */
export function drawSprite(
  ctx: CanvasRenderingContext2D,
  sprite: HTMLCanvasElement,
  x: number,
  y: number,
  size: number,
) {
  ctx.drawImage(sprite, x - size / 2, y - size / 2, size, size);
}

/** Four-point star with rotation (the only sprite whose angle is visible). */
export function drawSpinningSprite(
  ctx: CanvasRenderingContext2D,
  sprite: HTMLCanvasElement,
  x: number,
  y: number,
  size: number,
  angle: number,
) {
  ctx.translate(x, y);
  ctx.rotate(angle);
  ctx.drawImage(sprite, -size / 2, -size / 2, size, size);
  ctx.rotate(-angle);
  ctx.translate(-x, -y);
}

export interface CanvasStage {
  width: number;
  height: number;
}

/** Shows a full-viewport canvas and matches its bitmap to the window, capped at 1.5x density. */
export function openFullscreenStage(canvas: HTMLCanvasElement): CanvasStage {
  const dpr = Math.min(window.devicePixelRatio || 1, FULLSCREEN_MAX_DPR);
  const width = Math.max(1, window.innerWidth);
  const height = Math.max(1, window.innerHeight);
  const bitmapW = Math.floor(width * dpr);
  const bitmapH = Math.floor(height * dpr);
  if (canvas.width !== bitmapW || canvas.height !== bitmapH) {
    canvas.width = bitmapW;
    canvas.height = bitmapH;
  }
  canvas.getContext("2d")?.setTransform(dpr, 0, 0, dpr, 0, 0);
  canvas.style.display = "block";
  return { width, height };
}

/** Hides an idle full-viewport canvas so the browser stops compositing an empty layer. */
export function closeFullscreenStage(canvas: HTMLCanvasElement, stage: CanvasStage) {
  canvas.getContext("2d")?.clearRect(0, 0, stage.width, stage.height);
  canvas.style.display = "none";
}

export function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}
