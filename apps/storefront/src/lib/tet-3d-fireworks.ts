import {
  GLOW_COLORS,
  drawSprite,
  glowSprite,
  haloSprite,
  starSprite,
  type CanvasStage,
} from "./glow-sprites";
import { depthAlpha, fibonacciSphere, perspectiveScale, tiltedRing, type Vec3 } from "./tet-3d-math";

export const FRAME_MS = 1000 / 60;
const FLASH_MS = 320;
const TRAIL_BANDS = 4;
const POINTS_PER_BAND = 3;
const TRAIL_SEGMENTS = TRAIL_BANDS * POINTS_PER_BAND;
const RING_TILT = (32 * Math.PI) / 180;

const GOLD = "#FCD34D";
const RUBY = "#FB7185";
const VERMILION = "#EF4444";

/** welcome: two shells at the flanks. lucky: two small ones. salute: three. finale: five. paid: two large ones in daylight. */
export type FireworkShowKind = "welcome" | "lucky" | "salute" | "finale" | "paid";
type ShellKind = "chrysanthemum" | "brocade" | "peony" | "saturn";

interface Point {
  x: number;
  y: number;
}

/** One spark: its launch velocity in space, in px per 60 Hz frame. */
interface Ray extends Vec3 {
  headSize: number;
  twinkle: number;
}

/** Sparks that share a colour and a side of the ball, so each needs one path per trail band. */
interface RayGroup {
  color: string;
  near: boolean;
  rays: Ray[];
}

export interface Shell3D {
  launchMs: number;
  burstMs: number;
  lifeMs: number;
  from: Point;
  at: Point;
  sway: number;
  drag: number;
  gravity: number;
  /** Frames between two trail points: the longer, the more the rays weep. */
  trailStep: number;
  tailColor: string;
  /** The heads crackle like metal stars during the second half. */
  strobe: boolean;
  groups: RayGroup[];
}

export interface FireworkShow {
  kind: FireworkShowKind | "backdrop";
  shells: Shell3D[];
  /** How dark the night sky behind the show gets, 0 to 1. */
  night: number;
  lengthMs: number;
  /** Size of the pool of light a shell throws on a light backdrop. Such a show is painted, not added up as light. */
  glowPx?: number;
}

/**
 * Closed-form flight under drag and gravity: how far a particle has travelled after `frames`
 * 60Hz frames. Being a pure function of time it looks the same at 30, 60 or 120 fps, and any
 * earlier point of the trail can be recomputed instead of stored.
 *
 *   x = vx * glide            y = vy * glide + fall            z = vz * glide
 */
export function driftAfter(frames: number, drag: number, gravity: number) {
  const n = Math.max(0, frames);
  const glide = (drag * (1 - drag ** n)) / (1 - drag);
  const terminal = gravity / (1 - drag);
  return { glide, fall: terminal * (n - glide) };
}

function rayGroups(directions: Vec3[], colors: readonly string[], reach: number, drag: number): RayGroup[] {
  // Speed at which a ray glides `reach` pixels before drag stops it.
  const speed = (reach * (1 - drag)) / drag;
  const groups = colors.flatMap((color) => [
    { color, near: false, rays: [] as Ray[] },
    { color, near: true, rays: [] as Ray[] },
  ]);
  directions.forEach((dir, i) => {
    const v = speed * (0.95 + Math.random() * 0.1);
    groups[(i % colors.length) * 2 + (dir.z < 0 ? 1 : 0)].rays.push({
      x: dir.x * v,
      y: dir.y * v,
      z: dir.z * v,
      headSize: 13 + Math.random() * 5,
      twinkle: Math.random() * Math.PI * 2,
    });
  });
  return groups;
}

interface ShellPlan {
  kind: ShellKind;
  launchMs: number;
  flightMs: number;
  lifeMs: number;
  from: Point;
  at: Point;
  reach: number;
  /** Share of the full number of sparks; phones use half. */
  density: number;
}

function buildShell({ kind, launchMs, flightMs, lifeMs, from, at, reach, density }: ShellPlan): Shell3D {
  const count = (full: number) => Math.round(full * density);
  const base = {
    launchMs,
    burstMs: launchMs + flightMs,
    lifeMs,
    from,
    at,
    sway: at.x < from.x ? -14 : 14,
    strobe: false,
  };
  const farFirst = (groups: RayGroup[]) => groups.sort((a, b) => Number(a.near) - Number(b.near));

  switch (kind) {
    case "chrysanthemum":
      return {
        ...base,
        drag: 0.968,
        gravity: 0.075,
        trailStep: 1.6,
        tailColor: GOLD,
        groups: farFirst([
          ...rayGroups(fibonacciSphere(count(58)), [GOLD], reach, 0.968),
          ...rayGroups(fibonacciSphere(count(30)), [RUBY, GLOW_COLORS.pearl], reach * 0.54, 0.968),
        ]),
      };
    case "brocade":
      return {
        ...base,
        drag: 0.976,
        gravity: 0.125,
        trailStep: 2.9,
        tailColor: GLOW_COLORS.amber,
        strobe: true,
        groups: farFirst(rayGroups(fibonacciSphere(count(64)), [GLOW_COLORS.amber, GLOW_COLORS.champagne], reach, 0.976)),
      };
    case "peony":
      return {
        ...base,
        drag: 0.966,
        gravity: 0.07,
        trailStep: 1.1,
        tailColor: RUBY,
        groups: farFirst([
          ...rayGroups(fibonacciSphere(count(60)), [RUBY, GOLD], reach, 0.966),
          ...rayGroups(fibonacciSphere(count(26)), [GLOW_COLORS.emerald], reach * 0.6, 0.966),
        ]),
      };
    case "saturn":
      return {
        ...base,
        drag: 0.966,
        gravity: 0.045,
        trailStep: 0.8,
        tailColor: VERMILION,
        groups: farFirst([
          ...rayGroups(fibonacciSphere(count(34)), [VERMILION], reach * 0.5, 0.966),
          ...rayGroups(tiltedRing(count(56), RING_TILT, at.x < from.x ? 0.2 : -0.2), [GOLD], reach * 1.12, 0.966),
        ]),
      };
  }
}

/** How far the sparks of a full-size shell fly on this screen. */
export function burstReach({ width, height }: CanvasStage): number {
  return Math.max(104, Math.min(250, width * 0.19, height * 0.29));
}

const BACKDROP_SHELLS: readonly ShellKind[] = ["chrysanthemum", "brocade", "peony", "saturn"];
/** The colours of the shows are made for white pages and a night sky; on the peach landscape they need more body. */
const ON_LANDSCAPE: Readonly<Record<string, string>> = {
  [GOLD]: "#F59E0B",
  [RUBY]: "#E11D48",
  [VERMILION]: "#DC2626",
  [GLOW_COLORS.pearl]: "#F97316",
  [GLOW_COLORS.amber]: "#EA580C",
  [GLOW_COLORS.champagne]: "#F59E0B",
  [GLOW_COLORS.emerald]: "#059669",
};
const onLandscape = (color: string) => ON_LANDSCAPE[color] ?? color;

/** Recolours a shell for a light page, where pale sparks would vanish. */
function forDaylight(shell: Shell3D): Shell3D {
  shell.tailColor = onLandscape(shell.tailColor);
  for (const group of shell.groups) {
    group.color = onLandscape(group.color);
    for (const ray of group.rays) ray.headSize *= 1.35;
  }
  return shell;
}

/** One shell behind the page: it climbs slowly to `at` and glows for longer than those of the shows. */
export function buildBackdropShow(stage: CanvasStage, at: Point): FireworkShow {
  const shell = forDaylight(buildShell({
    kind: BACKDROP_SHELLS[Math.floor(Math.random() * BACKDROP_SHELLS.length)],
    launchMs: 0,
    flightMs: 900,
    lifeMs: 2300,
    from: { x: at.x + (at.x < stage.width / 2 ? 30 : -30), y: stage.height },
    at,
    reach: burstReach(stage),
    density: stage.width < 768 ? 0.5 : 0.8,
  }));
  return {
    kind: "backdrop",
    shells: [shell],
    night: 0,
    lengthMs: shell.burstMs + shell.lifeMs,
    glowPx: burstReach(stage) * 2.6,
  };
}

/** `origin` is where lucky shells take off, usually the button that was pressed. */
export function buildFireworkShow(
  kind: FireworkShowKind,
  stage: CanvasStage,
  origin: Point | null = null,
): FireworkShow {
  const { width, height } = stage;
  const phone = width < 768;
  const density = phone ? 0.5 : 1;
  const reach = burstReach(stage);
  const ground = height * 0.98;
  const shell = (
    shellKind: ShellKind,
    x: number,
    y: number,
    launchMs: number,
    flightMs: number,
    lifeMs: number,
    size: number,
    from?: Point,
  ) =>
    buildShell({
      kind: shellKind,
      launchMs,
      flightMs,
      lifeMs,
      from: from ?? { x: width * (x + (0.5 - x) * 0.1), y: ground },
      at: { x: width * x, y: height * y },
      reach: reach * size,
      density,
    });
  const show = (night: number, shells: Shell3D[]): FireworkShow => ({
    kind,
    shells,
    night,
    lengthMs: Math.max(...shells.map((s) => s.burstMs + s.lifeMs)),
  });

  switch (kind) {
    case "welcome":
      return show(0, [
        shell("chrysanthemum", 0.15, 0.32, 0, 440, 1700, 0.88),
        shell("peony", 0.85, 0.28, 320, 440, 1750, 0.88),
      ]);
    case "lucky": {
      const from = origin ?? { x: width / 2, y: ground };
      return show(0, [
        shell("saturn", phone ? 0.26 : 0.32, 0.27, 0, 360, 1500, 0.7, from),
        shell("peony", phone ? 0.75 : 0.68, 0.22, 200, 380, 1550, 0.72, from),
      ]);
    }
    case "salute":
      return show(0.44, [
        shell("chrysanthemum", 0.24, 0.32, 0, 430, 1800, 1),
        shell("saturn", 0.75, 0.28, 340, 440, 1800, 1),
        shell("brocade", 0.5, 0.24, 760, 480, 2100, 1.12),
      ]);
    case "finale":
      return show(0.5, [
        shell("peony", 0.2, 0.42, 0, 400, 1500, 0.78),
        shell("saturn", 0.8, 0.38, 380, 420, 1500, 0.86),
        shell("chrysanthemum", 0.3, 0.29, 780, 440, 1550, 0.98),
        shell("peony", 0.7, 0.25, 1180, 460, 1600, 1.06),
        shell("brocade", 0.5, 0.21, 1640, 500, 1660, 1.28),
      ]);
    case "paid": {
      // One on each side of the receipt; on a phone, above it. The page keeps its full brightness.
      const daylight = show(0, [
        shell("chrysanthemum", phone ? 0.3 : 0.17, phone ? 0.16 : 0.36, 0, 620, 2500, 1),
        shell("peony", phone ? 0.72 : 0.83, phone ? 0.13 : 0.3, 620, 640, 2600, 1.06),
      ]);
      for (const s of daylight.shells) {
        forDaylight(s);
        s.tailColor = onLandscape(GOLD); // Both throw golden light; a red pool would tint the page.
      }
      return { ...daylight, glowPx: reach * 2.4 };
    }
  }
}

export function drawFlash(ctx: CanvasRenderingContext2D, x: number, y: number, ageMs: number, size: number) {
  if (ageMs < 0 || ageMs >= FLASH_MS) return;
  const t = ageMs / FLASH_MS;
  ctx.globalAlpha = (1 - t) * 0.85;
  drawSprite(ctx, haloSprite(GLOW_COLORS.champagne), x, y, size * (0.55 + 0.45 * t));
}

function drawRocket(ctx: CanvasRenderingContext2D, shell: Shell3D, showMs: number) {
  const flight = shell.burstMs - shell.launchMs;
  const pointAt = (ms: number) => {
    const u = Math.max(0, Math.min(1, (ms - shell.launchMs) / flight));
    const climb = 1 - (1 - u) ** 2;
    return {
      x: shell.from.x + (shell.at.x - shell.from.x) * u + Math.sin(Math.PI * u) * shell.sway,
      y: shell.from.y + (shell.at.y - shell.from.y) * climb,
    };
  };

  ctx.strokeStyle = shell.tailColor;
  let from = pointAt(showMs);
  for (let i = 1; i <= 10; i++) {
    const to = pointAt(showMs - i * 12);
    ctx.globalAlpha = 0.85 * (1 - i / 11);
    ctx.lineWidth = 3.4 * (1 - i / 13);
    ctx.beginPath();
    ctx.moveTo(from.x, from.y);
    ctx.lineTo(to.x, to.y);
    ctx.stroke();
    from = to;
  }

  // Embers shed along the climb, each one sinking and dying behind the head.
  const ember = glowSprite(GLOW_COLORS.amber);
  for (let i = 1; i <= 12; i++) {
    const ageMs = i * 26;
    const born = showMs - ageMs;
    if (born < shell.launchMs) break;
    const p = pointAt(born);
    ctx.globalAlpha = 0.8 * (1 - i / 13);
    drawSprite(ctx, ember, p.x + Math.sin(born * 0.9) * 5, p.y + ageMs * 0.05, 8);
  }
  const head = pointAt(showMs);
  ctx.globalAlpha = 1;
  drawSprite(ctx, glowSprite(GLOW_COLORS.pearl), head.x, head.y, 24);
}

const glideAt = new Float64Array(TRAIL_SEGMENTS + 1);
const fallAt = new Float64Array(TRAIL_SEGMENTS + 1);

/** The open ball: sparks flying at the viewer swell and brighten, those behind it shrink and dim. */
function drawBurst(ctx: CanvasRenderingContext2D, shell: Shell3D, ageMs: number) {
  const life = ageMs / shell.lifeMs;
  if (life >= 1) return;
  const frames = ageMs / FRAME_MS;
  // Every ray of one shell shares these factors, so a frame computes them once, not per ray.
  for (let i = 0; i <= TRAIL_SEGMENTS; i++) {
    const drift = driftAfter(frames - i * shell.trailStep, shell.drag, shell.gravity);
    glideAt[i] = drift.glide;
    fallAt[i] = drift.fall;
  }
  const fade = life < 0.5 ? 1 : ((1 - life) / 0.5) ** 1.2;
  const { x, y } = shell.at;
  const twinkling = life > 0.5;

  for (const { color, near, rays } of shell.groups) {
    ctx.strokeStyle = color;
    for (let band = 0; band < TRAIL_BANDS; band++) {
      const strength = 1 - band / TRAIL_BANDS;
      const first = band * POINTS_PER_BAND;
      ctx.globalAlpha = fade * (near ? 0.86 : 0.42) * strength ** 1.5;
      ctx.lineWidth = (0.8 + 1.7 * strength) * (near ? 1.35 : 0.72);
      ctx.beginPath();
      for (const ray of rays) {
        for (let i = first; i <= first + POINTS_PER_BAND; i++) {
          const p = perspectiveScale(ray.z * glideAt[i]);
          const px = x + ray.x * glideAt[i] * p;
          const py = y + (ray.y * glideAt[i] + fallAt[i]) * p;
          if (i === first) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        }
      }
      ctx.stroke();
    }

    const sprite = twinkling ? starSprite(color) : glowSprite(color);
    for (const ray of rays) {
      const z = ray.z * glideAt[0];
      const p = perspectiveScale(z);
      const px = x + ray.x * glideAt[0] * p;
      const py = y + (ray.y * glideAt[0] + fallAt[0]) * p;
      const size = ray.headSize * p;
      const wave = Math.sin(ageMs * 0.012 + ray.twinkle);
      ctx.globalAlpha = fade * depthAlpha(z) * (twinkling ? 0.35 + 0.65 * Math.abs(wave) : 1);
      drawSprite(ctx, sprite, px, py, size * (twinkling ? 1.15 : 1));
      if (shell.strobe && twinkling && Math.sin(ageMs * 0.045 + ray.twinkle * 9) > 0.45) {
        ctx.globalAlpha = Math.min(1, fade * 1.5) * depthAlpha(z);
        drawSprite(ctx, starSprite(GLOW_COLORS.pearl), px + wave * 9, py + Math.cos(ray.twinkle) * 9, size * 1.35);
      }
    }
  }
}

/** The light of a burst on the landscape around it; between the cards this is what is seen first. */
function drawGlowPool(ctx: CanvasRenderingContext2D, shell: Shell3D, ageMs: number, size: number) {
  const left = 1 - ageMs / shell.lifeMs;
  if (left <= 0) return;
  ctx.globalAlpha = 0.62 * Math.min(1, ageMs / 90) * left ** 1.6;
  drawSprite(ctx, haloSprite(shell.tailColor), shell.at.x, shell.at.y, size);
}

export function drawFireworkShow(ctx: CanvasRenderingContext2D, show: FireworkShow, showMs: number) {
  ctx.globalCompositeOperation = show.glowPx ? "source-over" : "lighter";
  ctx.lineCap = "round";
  for (const shell of show.shells) {
    if (showMs < shell.launchMs) continue;
    if (showMs < shell.burstMs) {
      drawRocket(ctx, shell, showMs);
      continue;
    }
    if (show.glowPx) drawGlowPool(ctx, shell, showMs - shell.burstMs, show.glowPx);
    drawBurst(ctx, shell, showMs - shell.burstMs);
    drawFlash(ctx, shell.at.x, shell.at.y, showMs - shell.burstMs, 320);
  }
}

/** Night sky behind a show, so gold and pearl sparks stand out on a white page. */
export function nightAlpha(show: FireworkShow, showMs: number): number {
  if (show.night === 0) return 0;
  const fadeIn = Math.min(1, showMs / 320);
  const fadeOut = Math.min(1, (show.lengthMs - showMs) / 700);
  return show.night * Math.max(0, Math.min(fadeIn, fadeOut));
}
