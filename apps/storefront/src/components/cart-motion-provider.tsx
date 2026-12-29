"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { ShoppingBag } from "lucide-react";
import {
  GLOW_COLORS,
  closeFullscreenStage,
  drawSpinningSprite,
  openFullscreenStage,
  prefersReducedMotion,
  raysSprite,
  starSprite,
  warmGlowSprites,
  type CanvasStage,
} from "@/lib/glow-sprites";
import {
  playCartImpactChime,
  playCartLiftSound,
  playCartShakeSound,
  playCartWhooshSound,
  warmSoundEngine,
} from "@/lib/sound-effects";
import { drawSpinningCoin } from "@/lib/tet-3d-blossom-sprites";

const MAX_ACTIVE_FLIGHTS = 8;
const CASCADE_STAGGER_MS = 140;
const CASCADE_MAX_ORBS = 4;
/**
 * Three beats: the item grows out of its card to the middle of the screen, shakes twice, then dives
 * into the cart while it shrinks.
 */
const SHOW_BEATS = { rise: 400, shake: 540, dive: 760 } as const;
/** Items added while another one is still on its way skip the show, so quick tapping stays quick. */
const QUICK_BEATS = { rise: 180, shake: 0, dive: 600 } as const;
const FADE_OUT_MS = 30;
const QUICK_LIFT_PX = 40;
const SHAKE_SWINGS = 2;
const SHAKE_DEG = 13;
const SHAKE_PX = 11;
/** Visual size of the item when it drops into the cart. */
const LANDING_PX = 34;
const KEYFRAME_MS = 16;

const TRAIL_POINTS = 22;
const TRAIL_STEP_MS = 15;
const TRAIL_MS = TRAIL_POINTS * TRAIL_STEP_MS;
const FLIGHT_SPARKLES = 26;
const SHOW_STARS = 18;
const IMPACT_STARS = 16;
const IMPACT_MS = 640;
/** Gold coins that hop out of the cart as the item lands and drop back in. */
const COIN_MS = 900;
const COIN_STAGGER_MS = 95;
const COIN_PX = 30;
const COIN_TURNS = 2;
const COINS_NEED_PX = 28;
const COINS_BELOW_PX = 62;
const CANCEL_FADE_MS = 160;

export interface FlyToCartParams {
  imageUrl?: string | null;
  sourceElement?: HTMLElement | null;
  fallbackText?: string;
  deltaCount?: number;
}

export interface CascadeFlyItem {
  imageUrl?: string | null;
  sourceElement?: HTMLElement | null;
  fallbackText?: string;
}

export interface FlyToCartHandle {
  /** The add failed: give the badge its count back and let the item fade out mid-air. */
  releaseEarly: () => void;
}

/** "step" is a combo item landing before the last one; it nudges the cart instead of slamming it. */
export type CartLandingKind = "single" | "step" | "final";

export interface CartImpact {
  tick: number;
  kind: CartLandingKind;
  delta: number;
}

interface CartMotionActions {
  triggerFlyToCart: (params: FlyToCartParams) => FlyToCartHandle;
  triggerCascadeFlyToCart: (items: CascadeFlyItem[], totalDeltaCount?: number) => FlyToCartHandle;
}

interface CartImpactState {
  heldBadgeDelta: number;
  impact: CartImpact | null;
  cartReducedFlashTick: number;
}

/** A short-lived star whose whole path is known up front, so a frame only evaluates it. */
interface Sparkle {
  bornMs: number;
  lifeMs: number;
  x: number;
  y: number;
  driftX: number;
  driftY: number;
  size: number;
  spin: number;
  color: string;
}

interface Point {
  x: number;
  y: number;
}

type DivePath = readonly [Point, Point, Point, Point];

/** Everything needed to place the item at any moment. */
interface Course {
  beats: { rise: number; shake: number; dive: number };
  source: Point;
  /** Cubic Bézier: centre stage, two high control points, cart centre. */
  path: DivePath;
  fromScale: number;
  stageScale: number;
}

interface Cue {
  atMs: number;
  play: () => void;
}

interface Flight {
  id: number;
  imageUrl: string | null;
  /** The photo already on the page. Painting it directly means the item is never blank at take-off. */
  photo: HTMLImageElement | null;
  /** Full on-screen size. The item is drawn this large and scaled down, so it stays sharp. */
  size: number;
  course: Course;
  /** Sounds still to come, in order. */
  cues: Cue[];
  delayMs: number;
  deltaCount: number;
  kind: CartLandingKind;
  comboStep: number;
  sparkles: Sparkle[];
  /** Frame-clock time at which the rise starts; set on the first animated frame. */
  epoch: number | null;
  landed: boolean;
  released: boolean;
  cancelledAt: number | null;
}

interface ImpactBurst {
  startedAt: number;
  cart: Point;
  coins: number;
  sparkles: Sparkle[];
}

const ActionsContext = createContext<CartMotionActions | null>(null);
const ImpactContext = createContext<CartImpactState | null>(null);

const SPARKLE_COLORS = [GLOW_COLORS.amber, "#FB7185", GLOW_COLORS.champagne] as const;

const NOOP_HANDLE: FlyToCartHandle = { releaseEarly: () => {} };

function easeOutCubic(t: number): number {
  return 1 - (1 - t) ** 3;
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function isLaidOut(el: Element): boolean {
  const r = el.getBoundingClientRect();
  return r.width > 0 && r.height > 0;
}

function findVisibleCartTarget(): HTMLElement | null {
  const candidates = document.querySelectorAll<HTMLElement>('[data-cart-target="true"]');
  return Array.from(candidates).find(isLaidOut) ?? null;
}

function resolveOriginElement(sourceElement: HTMLElement | null | undefined): HTMLElement | null {
  if (!sourceElement) return null;
  if (sourceElement.tagName === "IMG") return sourceElement;
  const card = sourceElement.closest<HTMLElement>("[data-sku]");
  if (card) {
    const img = card.querySelector<HTMLElement>(".product-media-stage img, img");
    if (img && isLaidOut(img)) return img;
    const stage = card.querySelector<HTMLElement>(".product-media-stage");
    if (stage && isLaidOut(stage)) return stage;
  }
  return sourceElement;
}

function findLoadedPhoto(origin: HTMLElement): HTMLImageElement | null {
  const photo = origin instanceof HTMLImageElement ? origin : origin.querySelector("img");
  return photo?.complete && photo.naturalWidth > 0 ? photo : null;
}

/** Same result as `object-fit: contain`, on a canvas. */
function paintPhoto(canvas: HTMLCanvasElement, photo: HTMLImageElement, cssPx: number) {
  const px = Math.round(cssPx * Math.min(window.devicePixelRatio || 1, 2));
  canvas.width = px;
  canvas.height = px;
  const fit = px / Math.max(photo.naturalWidth, photo.naturalHeight);
  const w = photo.naturalWidth * fit;
  const h = photo.naturalHeight * fit;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(photo, (px - w) / 2, (px - h) / 2, w, h);
}

function bezierAxis(a: number, b: number, c: number, d: number, t: number): number {
  const u = 1 - t;
  return u * u * u * a + 3 * u * u * t * b + 3 * u * t * t * c + t * t * t * d;
}

function diveAtMs({ beats }: Course): number {
  return beats.rise + beats.shake;
}

function totalMs(course: Course): number {
  return diveAtMs(course) + course.beats.dive;
}

function impactMs(course: Course): number {
  return totalMs(course) - FADE_OUT_MS;
}

/** Springs a little past 1 and settles. */
function easeOutBack(t: number): number {
  const u = t - 1;
  return 1 + 2.4 * u * u * u + 1.4 * u * u;
}

/** Leaves the stage at rest and keeps accelerating into the cart. */
function diveProgress(raw: number): number {
  return raw ** 1.8;
}

/** Shrinks evenly along the way, down to the landing size. */
function diveScale(raw: number, stageScale: number, size: number): number {
  return stageScale + (LANDING_PX / size - stageScale) * raw ** 1.15;
}

/** Position, scale and tilt of an item `ms` after its rise began. */
function poseAt(course: Course, size: number, ms: number) {
  const { beats, source, path, fromScale, stageScale } = course;
  const [stage, c1, c2, cart] = path;
  if (ms < beats.rise) {
    const raw = clamp(ms / beats.rise, 0, 1);
    const move = easeOutCubic(raw);
    return {
      x: source.x + (stage.x - source.x) * move,
      y: source.y + (stage.y - source.y) * move,
      scale: fromScale + (stageScale - fromScale) * easeOutBack(raw),
      tilt: -7 * Math.sin(Math.PI * raw),
    };
  }
  const diveAt = diveAtMs(course);
  if (ms < diveAt) {
    const raw = (ms - beats.rise) / beats.shake;
    const swing = Math.sin(raw * Math.PI * 2 * SHAKE_SWINGS) * (1 - raw) ** 0.45;
    return {
      x: stage.x + SHAKE_PX * swing,
      y: stage.y,
      scale: stageScale * (1 + 0.05 * Math.sin(Math.PI * raw)),
      tilt: SHAKE_DEG * swing,
    };
  }
  const raw = clamp((ms - diveAt) / beats.dive, 0, 1);
  const t = diveProgress(raw);
  return {
    x: bezierAxis(stage.x, c1.x, c2.x, cart.x, t),
    y: bezierAxis(stage.y, c1.y, c2.y, cart.y, t),
    scale: diveScale(raw, stageScale, size),
    tilt: 20 * t,
  };
}

function opacityAt(course: Course, ms: number): number {
  if (ms < 40) return ms / 40;
  const impact = impactMs(course);
  if (ms > impact) return 1 - (ms - impact) / FADE_OUT_MS;
  return 1;
}

/**
 * A tall arch over the cart. The control points sit 90-150px above it, then come down just enough
 * to keep the whole item on screen, because the cart itself lives near the top edge.
 */
function buildDivePath(
  start: Point,
  cart: Point,
  sway: number,
  size: number,
  stageScale: number,
): DivePath {
  const dx = cart.x - start.x;
  const rise = clamp(Math.hypot(dx, cart.y - start.y) * 0.2, 90, 150);
  // An item almost straight below the cart would fly in a line; bow it sideways instead.
  const bow = Math.abs(dx) < 180 ? (dx >= 0 ? -90 : 90) : 0;
  const topMargin = Math.min(6, cart.y - LANDING_PX / 2);

  let controlY = Math.min(start.y, cart.y) - rise + sway;
  for (;;) {
    const path = [
      start,
      { x: start.x + dx * 0.12 + bow, y: controlY },
      { x: start.x + dx * 0.72 + bow, y: controlY },
      cart,
    ] as const;
    let top = Infinity;
    for (let i = 1; i <= 20; i++) {
      const y = bezierAxis(start.y, controlY, controlY, cart.y, diveProgress(i / 20));
      top = Math.min(top, y - (size * diveScale(i / 20, stageScale, size)) / 2);
    }
    if (top >= topMargin || controlY >= Math.max(cart.y, start.y)) return path;
    controlY += 8;
  }
}

function buildOrbKeyframes(course: Course, size: number): Keyframe[] {
  const half = size / 2;
  const total = totalMs(course);
  const steps = Math.round(total / KEYFRAME_MS);
  return Array.from({ length: steps + 1 }, (_, i) => {
    const ms = (total * i) / steps;
    const pose = poseAt(course, size, ms);
    return {
      transform: `translate3d(${(pose.x - half).toFixed(2)}px, ${(pose.y - half).toFixed(2)}px, 0) scale(${pose.scale.toFixed(4)}) rotate(${pose.tilt.toFixed(2)}deg)`,
      opacity: opacityAt(course, ms),
    };
  });
}

/** Stars shed along the dive. */
function buildDiveSparkles(course: Course, size: number): Sparkle[] {
  const diveAt = diveAtMs(course);
  return Array.from({ length: FLIGHT_SPARKLES }, (_, i) => {
    const bornMs = diveAt + (i / FLIGHT_SPARKLES) * (course.beats.dive - 80);
    const origin = poseAt(course, size, bornMs);
    const spread = size * origin.scale * 0.7;
    return {
      bornMs,
      lifeMs: 380 + Math.random() * 260,
      x: origin.x + (Math.random() - 0.5) * spread,
      y: origin.y + (Math.random() - 0.5) * spread,
      driftX: (Math.random() - 0.5) * 30,
      driftY: 12 + Math.random() * 30,
      size: 14 + Math.random() * 15,
      spin: (Math.random() - 0.5) * 2.4,
      color: SPARKLE_COLORS[i % SPARKLE_COLORS.length],
    };
  });
}

/** A crown of stars that opens around the item as it reaches the middle of the screen. */
function buildShowSparkles(course: Course, size: number): Sparkle[] {
  const [stage] = course.path;
  const radius = size * course.stageScale * 0.5;
  return Array.from({ length: SHOW_STARS }, (_, i) => {
    const angle = (Math.PI * 2 * i) / SHOW_STARS + (Math.random() - 0.5) * 0.2;
    const reach = radius * (0.55 + Math.random() * 0.5);
    return {
      bornMs: course.beats.rise - 130 + (i % 3) * 110,
      lifeMs: 620 + Math.random() * 260,
      x: stage.x + Math.cos(angle) * radius,
      y: stage.y + Math.sin(angle) * radius,
      driftX: Math.cos(angle) * reach,
      driftY: Math.sin(angle) * reach,
      size: i % 2 === 0 ? 28 : 18,
      spin: (Math.random() - 0.5) * 3,
      color: SPARKLE_COLORS[i % SPARKLE_COLORS.length],
    };
  });
}

function buildImpactSparkles(center: Point, kind: CartLandingKind): Sparkle[] {
  const count = kind === "step" ? IMPACT_STARS / 2 : IMPACT_STARS;
  return Array.from({ length: count }, (_, i) => {
    const angle = (Math.PI * 2 * i) / count + (Math.random() - 0.5) * 0.24;
    const reach = (i % 2 === 0 ? 62 : 40) + Math.random() * 14;
    return {
      bornMs: 0,
      lifeMs: 440 + Math.random() * 180,
      x: center.x,
      y: center.y,
      driftX: Math.cos(angle) * reach,
      driftY: Math.sin(angle) * reach,
      size: i % 2 === 0 ? 21 : 14,
      spin: (Math.random() - 0.5) * 3,
      color: SPARKLE_COLORS[i % SPARKLE_COLORS.length],
    };
  });
}

const trailX = new Float32Array(TRAIL_POINTS);
const trailY = new Float32Array(TRAIL_POINTS);

/** Fills one tapered silk strip along the trail, widest at the item and closing to a point. */
function fillTaperedTrail(ctx: CanvasRenderingContext2D, points: number, headWidth: number) {
  ctx.beginPath();
  for (let side = 1; side >= -1; side -= 2) {
    for (let n = 0; n < points; n++) {
      const i = side === 1 ? n : points - 1 - n;
      const ahead = Math.max(0, i - 1);
      const behind = Math.min(points - 1, i + 1);
      const dirX = trailX[ahead] - trailX[behind];
      const dirY = trailY[ahead] - trailY[behind];
      const length = Math.hypot(dirX, dirY) || 1;
      const reach = (headWidth / 2) * (1 - i / (points - 1)) * side;
      ctx.lineTo(trailX[i] - (dirY / length) * reach, trailY[i] + (dirX / length) * reach);
    }
  }
  ctx.closePath();
  ctx.fill();
}

function drawTrail(ctx: CanvasRenderingContext2D, { course, size }: Flight, elapsed: number) {
  const diveAt = diveAtMs(course);
  const total = totalMs(course);
  for (let i = 0; i < TRAIL_POINTS; i++) {
    const pose = poseAt(course, size, clamp(elapsed - i * TRAIL_STEP_MS, diveAt, total));
    trailX[i] = pose.x;
    trailY[i] = pose.y;
  }
  // As wide as the item it follows, so the comet narrows on its way into the cart.
  const headWidth = Math.max(16, size * poseAt(course, size, Math.min(elapsed, total)).scale * 0.62);
  // Outer aura: red silk along the full tail, gold over its front half.
  ctx.globalAlpha = 0.52;
  ctx.fillStyle = "#EF4444";
  fillTaperedTrail(ctx, TRAIL_POINTS, headWidth);
  ctx.globalAlpha = 0.6;
  ctx.fillStyle = "#FBBF24";
  fillTaperedTrail(ctx, Math.ceil(TRAIL_POINTS * 0.7), headWidth * 0.64);
  // Inner cream core.
  ctx.globalAlpha = 0.92;
  ctx.fillStyle = GLOW_COLORS.pearl;
  fillTaperedTrail(ctx, TRAIL_POINTS, headWidth * 0.24);
}

/** Rays turning slowly behind the item while it is centre stage. */
function drawRays(ctx: CanvasRenderingContext2D, { course, size }: Flight, elapsed: number) {
  const diveAt = diveAtMs(course);
  const open = easeOutCubic(clamp((elapsed - 60) / course.beats.rise, 0, 1));
  const close = clamp((elapsed - diveAt) / 240, 0, 1);
  if (open === 0 || close === 1) return;
  const [stage] = course.path;
  ctx.globalAlpha = open * (1 - close);
  drawSpinningSprite(ctx, raysSprite(), stage.x, stage.y, size * (0.9 + 1.5 * open + 0.4 * close), elapsed * 0.0009);
}

function drawSparkles(ctx: CanvasRenderingContext2D, sparkles: Sparkle[], elapsed: number) {
  for (const s of sparkles) {
    const age = (elapsed - s.bornMs) / s.lifeMs;
    if (age <= 0 || age >= 1) continue;
    const travel = easeOutCubic(age);
    ctx.globalAlpha = (1 - age) ** 0.7;
    drawSpinningSprite(
      ctx,
      starSprite(s.color),
      s.x + s.driftX * travel,
      s.y + s.driftY * travel,
      s.size * (1 - age * 0.45),
      s.spin * age,
    );
  }
}

function coinTossMs(coins: number): number {
  return COIN_MS + (coins - 1) * COIN_STAGGER_MS;
}

/** Each coin rises out of the cart, turns twice around its upright axis and falls back in. */
function drawCoins(ctx: CanvasRenderingContext2D, { cart, coins }: ImpactBurst, age: number) {
  // On phones the cart touches the top edge; there the coins hop out below it instead.
  const roomAbove = cart.y - COIN_PX;
  const hop = roomAbove < COINS_NEED_PX ? -COINS_BELOW_PX : Math.min(roomAbove, 84);
  for (let i = 0; i < coins; i++) {
    const t = (age - i * COIN_STAGGER_MS) / COIN_MS;
    if (t <= 0 || t >= 1) continue;
    const arc = Math.sin(Math.PI * t ** 0.86);
    const side = i - (coins - 1) / 2;
    ctx.globalAlpha = Math.min(1, t / 0.08, (1 - t) / 0.12);
    drawSpinningCoin(
      ctx,
      cart.x + side * 40 * arc,
      cart.y - hop * arc,
      COIN_PX * (0.7 + 0.45 * arc),
      Math.PI * 2 * COIN_TURNS * t,
    );
  }
}

function buildCues(beats: Course["beats"], extraDiveMs: number): Cue[] {
  const whoosh = {
    atMs: beats.rise + beats.shake,
    play: () => playCartWhooshSound((beats.dive + extraDiveMs) / 1000),
  };
  return beats.shake > 0 ? [{ atMs: beats.rise, play: playCartShakeSound }, whoosh] : [whoosh];
}

function FlyingOrb({
  flight,
  onLaunch,
}: {
  flight: Flight;
  onLaunch: (id: number, node: HTMLElement, animation: Animation) => void;
}) {
  const ref = useRef<HTMLDivElement | null>(null);
  const photoRef = useRef<HTMLCanvasElement | null>(null);

  useLayoutEffect(() => {
    if (photoRef.current && flight.photo) paintPhoto(photoRef.current, flight.photo, flight.size * 0.86);
  }, [flight]);

  // The whole journey is handed to the compositor at once, so a busy main thread (the cart
  // response re-rendering the page, for example) cannot make the item stutter.
  useLayoutEffect(() => {
    const node = ref.current;
    if (!node) return;
    const animation = node.animate(buildOrbKeyframes(flight.course, flight.size), {
      duration: totalMs(flight.course),
      delay: flight.delayMs,
      easing: "linear",
      fill: "both",
    });
    // A new animation otherwise starts a few frames late, and the trail would run ahead of the item.
    animation.startTime = document.timeline.currentTime;
    onLaunch(flight.id, node, animation);
    return () => animation.cancel();
  }, [flight, onLaunch]);

  return (
    <div
      ref={ref}
      data-testid="sf-flying-cart-orb"
      style={{ width: flight.size, height: flight.size, padding: flight.size * 0.07 }}
      className="product-media-stage fixed left-0 top-0 flex items-center justify-center overflow-hidden rounded-[18%] bg-white opacity-0 shadow-[0_26px_60px_-12px_rgba(11,83,41,0.5)] ring-4 ring-[#F5C451] will-change-transform"
    >
      {flight.photo ? (
        <canvas ref={photoRef} className="h-full w-full" />
      ) : flight.imageUrl ? (
        <img
          src={flight.imageUrl}
          alt=""
          decoding="sync"
          className="h-full w-full object-contain"
          draggable={false}
        />
      ) : (
        <ShoppingBag className="h-1/2 w-1/2 text-[#15803D]" aria-hidden="true" />
      )}
    </div>
  );
}

export function CartMotionProvider({ children }: { children: ReactNode }) {
  const [orbs, setOrbs] = useState<Flight[]>([]);
  const [heldBadgeDelta, setHeldBadgeDelta] = useState(0);
  const [impact, setImpact] = useState<CartImpact | null>(null);
  const [cartReducedFlashTick, setCartReducedFlashTick] = useState(0);

  const flightsRef = useRef<Flight[]>([]);
  const burstsRef = useRef<ImpactBurst[]>([]);
  const launchedRef = useRef(new Map<number, { node: HTMLElement; animation: Animation }>());
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const stageRef = useRef<CanvasStage>({ width: 0, height: 0 });
  const nextIdRef = useRef(1);
  const rafRef = useRef<number | null>(null);
  const stepRef = useRef<(now: number) => void>(() => {});

  const releaseDelta = useCallback((flight: Flight) => {
    if (flight.released) return;
    flight.released = true;
    if (flight.deltaCount > 0) {
      setHeldBadgeDelta((held) => Math.max(0, held - flight.deltaCount));
    }
  }, []);

  const reactToLanding = useCallback((kind: CartLandingKind, delta: number, comboStep = 0) => {
    playCartImpactChime(kind !== "single", comboStep);
    setImpact((prev) => ({ tick: (prev?.tick ?? 0) + 1, kind, delta }));
  }, []);

  // Prepares sprites and audio ahead of time, so the first tap does no one-off setup mid-flight.
  useEffect(() => {
    if (prefersReducedMotion()) return;
    const stopSprites = warmGlowSprites();
    const stopAudio = warmSoundEngine();
    return () => {
      stopSprites();
      stopAudio();
    };
  }, []);

  useEffect(() => {
    stepRef.current = (now: number) => {
      const canvas = canvasRef.current;
      const ctx = canvas?.getContext("2d");
      const flights = flightsRef.current;
      const { width, height } = stageRef.current;
      let orbLeft = false;

      ctx?.clearRect(0, 0, width, height);

      const remaining: Flight[] = [];
      for (const flight of flights) {
        const launched = launchedRef.current.get(flight.id);
        if (flight.epoch === null) {
          const start = launched?.animation.startTime;
          if (typeof start === "number") flight.epoch = start + flight.delayMs;
        }
        const elapsed = flight.epoch === null ? -1 : now - flight.epoch;
        const total = totalMs(flight.course);

        if (flight.cancelledAt !== null) {
          if (now - flight.cancelledAt > CANCEL_FADE_MS) {
            launchedRef.current.delete(flight.id);
            orbLeft = true;
          } else {
            remaining.push(flight);
          }
          continue;
        }
        while (flight.cues.length > 0 && elapsed >= flight.cues[0].atMs) flight.cues.shift()?.play();
        if (elapsed >= impactMs(flight.course) && !flight.landed) {
          flight.landed = true;
          releaseDelta(flight);
          reactToLanding(flight.kind, flight.deltaCount, flight.comboStep);
          burstsRef.current.push({
            startedAt: now,
            cart: flight.course.path[3],
            coins: flight.kind === "step" ? 2 : 3,
            sparkles: buildImpactSparkles(flight.course.path[3], flight.kind),
          });
        }
        if (elapsed >= total && launched) {
          launchedRef.current.delete(flight.id);
          orbLeft = true;
        }
        if (elapsed >= total + TRAIL_MS) continue;
        remaining.push(flight);
        if (ctx && flight.course.beats.shake > 0) drawRays(ctx, flight, elapsed);
        if (ctx && elapsed > diveAtMs(flight.course)) drawTrail(ctx, flight, elapsed);
      }

      burstsRef.current = burstsRef.current.filter(
        (burst) => now - burst.startedAt < Math.max(IMPACT_MS, coinTossMs(burst.coins)),
      );

      if (ctx) {
        ctx.globalCompositeOperation = "lighter";
        for (const flight of remaining) {
          if (flight.epoch !== null) drawSparkles(ctx, flight.sparkles, now - flight.epoch);
        }
        for (const burst of burstsRef.current) {
          drawSparkles(ctx, burst.sparkles, now - burst.startedAt);
        }
        ctx.globalCompositeOperation = "source-over";
        for (const burst of burstsRef.current) drawCoins(ctx, burst, now - burst.startedAt);
        ctx.globalAlpha = 1;
      }

      flightsRef.current = remaining;
      if (orbLeft) {
        setOrbs(
          remaining.filter((f) => f.epoch === null || now - f.epoch < totalMs(f.course)),
        );
      }

      if (remaining.length > 0 || burstsRef.current.length > 0) {
        rafRef.current = window.requestAnimationFrame((ts) => stepRef.current(ts));
      } else {
        rafRef.current = null;
        if (canvas) closeFullscreenStage(canvas, stageRef.current);
      }
    };
  }, [reactToLanding, releaseDelta]);

  useEffect(() => {
    const onResize = () => {
      if (rafRef.current !== null && canvasRef.current) {
        stageRef.current = openFullscreenStage(canvasRef.current);
      }
    };
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
    };
  }, []);

  const handleLaunch = useCallback((id: number, node: HTMLElement, animation: Animation) => {
    launchedRef.current.set(id, { node, animation });
  }, []);

  const launch = useCallback(
    (created: Flight[], delta: number) => {
      let next = [...flightsRef.current, ...created];
      if (next.length > MAX_ACTIVE_FLIGHTS) {
        const cut = next.length - MAX_ACTIVE_FLIGHTS;
        for (const evicted of next.slice(0, cut)) {
          releaseDelta(evicted);
          launchedRef.current.delete(evicted.id);
        }
        next = next.slice(cut);
      }
      flightsRef.current = next;
      setOrbs(next.filter((f) => !f.landed));
      if (delta > 0) setHeldBadgeDelta((held) => held + delta);
      playCartLiftSound();
      if (rafRef.current === null) {
        if (canvasRef.current) stageRef.current = openFullscreenStage(canvasRef.current);
        rafRef.current = window.requestAnimationFrame((ts) => stepRef.current(ts));
      }
    },
    [releaseDelta],
  );

  const createFlight = useCallback(
    (
      item: CascadeFlyItem,
      cart: DOMRect,
      options: Pick<Flight, "delayMs" | "deltaCount" | "kind" | "comboStep" | "cues"> & {
        quick: boolean;
        /** Place in a combo line-up; a single item stands alone in the middle. */
        lineUp: { index: number; count: number };
        sway: number;
      },
    ): Flight | null => {
      const origin = resolveOriginElement(item.sourceElement);
      if (!origin || !isLaidOut(origin)) return null;
      const { quick, lineUp, sway, ...landing } = options;
      const from = origin.getBoundingClientRect();
      const { innerWidth, innerHeight } = window;
      const wide = innerWidth >= 768;
      const size = lineUp.count > 1 ? (wide ? 168 : 112) : wide ? 264 : 208;
      // A photo can be partly scrolled away; start from the part the shopper can see.
      const source = {
        x: clamp(from.left + from.width / 2, 40, innerWidth - 40),
        y: clamp(from.top + from.height / 2, 60, innerHeight - 40),
      };
      const gap =
        lineUp.count > 1 ? Math.min(size * 1.12, (innerWidth - size - 24) / (lineUp.count - 1)) : 0;
      const stage = quick
        ? { x: source.x, y: source.y - QUICK_LIFT_PX }
        : { x: innerWidth / 2 + (lineUp.index - (lineUp.count - 1) / 2) * gap, y: innerHeight * 0.45 };
      const stageScale = quick ? 0.4 : 1;
      const target = { x: cart.left + cart.width / 2, y: cart.top + cart.height / 2 };
      const course: Course = {
        beats: quick ? QUICK_BEATS : SHOW_BEATS,
        source,
        path: buildDivePath(stage, target, sway, size, stageScale),
        fromScale: clamp(Math.min(from.width, from.height) / size, 0.2, 1),
        stageScale,
      };
      return {
        id: nextIdRef.current++,
        imageUrl: item.imageUrl ?? null,
        photo: findLoadedPhoto(origin),
        size,
        course,
        sparkles: [...(quick ? [] : buildShowSparkles(course, size)), ...buildDiveSparkles(course, size)],
        epoch: null,
        landed: false,
        released: false,
        cancelledAt: null,
        ...landing,
      };
    },
    [],
  );

  const cancelFlights = useCallback(
    (created: Flight[]) => {
      const now = performance.now();
      for (const flight of created) {
        releaseDelta(flight);
        if (flight.landed || flight.cancelledAt !== null) continue;
        flight.cancelledAt = now;
        launchedRef.current
          .get(flight.id)
          ?.node.animate([{ opacity: 0 }], { duration: CANCEL_FADE_MS, fill: "forwards" });
      }
    },
    [releaseDelta],
  );

  const triggerFlyToCart = useCallback(
    ({ imageUrl, sourceElement, deltaCount = 1 }: FlyToCartParams): FlyToCartHandle => {
      if (typeof window === "undefined") return NOOP_HANDLE;
      if (prefersReducedMotion()) {
        setCartReducedFlashTick((t) => t + 1);
        return NOOP_HANDLE;
      }
      const delta = Math.max(0, Math.round(deltaCount));
      const cart = findVisibleCartTarget()?.getBoundingClientRect();
      const quick = flightsRef.current.some((f) => !f.landed && f.cancelledAt === null);
      const flight =
        cart &&
        createFlight({ imageUrl, sourceElement }, cart, {
          delayMs: 0,
          deltaCount: delta,
          kind: "single",
          comboStep: 0,
          sway: 0,
          quick,
          lineUp: { index: 0, count: 1 },
          cues: buildCues(quick ? QUICK_BEATS : SHOW_BEATS, 0),
        });
      if (!flight) {
        reactToLanding("single", delta);
        return NOOP_HANDLE;
      }
      launch([flight], delta);
      return { releaseEarly: () => cancelFlights([flight]) };
    },
    [cancelFlights, createFlight, launch, reactToLanding],
  );

  const triggerCascadeFlyToCart = useCallback(
    (items: CascadeFlyItem[], totalDeltaCount?: number): FlyToCartHandle => {
      if (typeof window === "undefined" || items.length === 0) return NOOP_HANDLE;
      if (prefersReducedMotion()) {
        setCartReducedFlashTick((t) => t + 1);
        return NOOP_HANDLE;
      }
      const delta = Math.max(0, Math.round(totalDeltaCount ?? items.length));
      const cart = findVisibleCartTarget()?.getBoundingClientRect();
      const created: Flight[] = [];
      if (cart) {
        const lineUp = items.slice(0, CASCADE_MAX_ORBS);
        for (const item of lineUp) {
          const step = created.length;
          const flight = createFlight(item, cart, {
            delayMs: step * CASCADE_STAGGER_MS,
            deltaCount: 0,
            kind: "step",
            comboStep: step,
            sway: step % 2 === 0 ? -14 : 14,
            quick: false,
            lineUp: { index: step, count: lineUp.length },
            // One set of sounds for the whole line-up; each landing still has its own note.
            cues: step === 0 ? buildCues(SHOW_BEATS, (lineUp.length - 1) * CASCADE_STAGGER_MS) : [],
          });
          if (flight) created.push(flight);
        }
      }
      const last = created.at(-1);
      if (!last) {
        reactToLanding("final", delta);
        return NOOP_HANDLE;
      }
      // The badge only moves once the whole set has arrived.
      last.kind = "final";
      last.deltaCount = delta;
      launch(created, delta);
      return { releaseEarly: () => cancelFlights(created) };
    },
    [cancelFlights, createFlight, launch, reactToLanding],
  );

  // Two contexts on purpose: every product card needs the triggers, only the cart buttons need the
  // impact. One shared value would re-render every card on the page each time an item lands.
  const actions = useMemo<CartMotionActions>(
    () => ({ triggerFlyToCart, triggerCascadeFlyToCart }),
    [triggerFlyToCart, triggerCascadeFlyToCart],
  );
  const impactState = useMemo<CartImpactState>(
    () => ({ heldBadgeDelta, impact, cartReducedFlashTick }),
    [heldBadgeDelta, impact, cartReducedFlashTick],
  );

  return (
    <ActionsContext.Provider value={actions}>
      <ImpactContext.Provider value={impactState}>
        {children}
        <canvas
          ref={canvasRef}
          aria-hidden="true"
          data-testid="sf-comet-trail-canvas"
          style={{ display: "none" }}
          className="pointer-events-none fixed inset-0 z-[89] h-full w-full"
        />
        <div
          aria-hidden="true"
          data-testid="sf-fly-to-cart-layer"
          className="pointer-events-none fixed inset-0 z-[90] overflow-hidden"
        >
          {orbs.map((flight) => (
            <FlyingOrb key={flight.id} flight={flight} onLaunch={handleLaunch} />
          ))}
        </div>
      </ImpactContext.Provider>
    </ActionsContext.Provider>
  );
}

const NOOP_ACTIONS: CartMotionActions = {
  triggerFlyToCart: () => NOOP_HANDLE,
  triggerCascadeFlyToCart: () => NOOP_HANDLE,
};

const IDLE_IMPACT: CartImpactState = { heldBadgeDelta: 0, impact: null, cartReducedFlashTick: 0 };

export function useCartMotion(): CartMotionActions {
  return useContext(ActionsContext) ?? NOOP_ACTIONS;
}

export function useCartImpact(): CartImpactState {
  return useContext(ImpactContext) ?? IDLE_IMPACT;
}
