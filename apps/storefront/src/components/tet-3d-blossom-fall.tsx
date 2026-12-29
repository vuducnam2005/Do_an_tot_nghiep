"use client";

import { useEffect, useRef } from "react";
import { onBlossomBurst, type BlossomBurst } from "@/lib/blossom-bursts";
import { GLOW_COLORS, glowSprite } from "@/lib/glow-sprites";
import {
  blossomSprite,
  warmBlossomSprites,
  type BlossomKind,
  type BlossomSprite,
} from "@/lib/tet-3d-blossom-sprites";
import { faceSprite, glintStrength, perspectiveScale, type Facing } from "@/lib/tet-3d-math";
import { isPageInSight, watchPageInSight } from "@/lib/page-in-sight";

const MAX_DPR = 1.5;
/** Petals closer than this fly past out of focus; beyond FAR_Z they are small and joined by gold leaf. */
const NEAR_Z = -40;
const FAR_Z = 240;
const DEPTH = { min: -220, max: 520 } as const;
const MAX_BURST_PETALS = 40;
const SWIPE_SPEED = 13;
const SWIPE_GAP_MS = 340;
const GUST_GAP_MS = 180;
/** Screens above about 75 Hz draw the slow petals on every other frame and keep the rest for scrolling. */
const MIN_FRAME_MS = 12.5;
/** Average frame time that counts as struggling, and how many frames in a row it must last. */
const SLOW_FRAME_MS = 30;
const SLOW_FRAMES = 50;
const LOAD_STEPS = [1, 0.7, 0.45] as const;

interface Petal {
  kind: BlossomKind;
  sprite: BlossomSprite;
  /** Position in the world, measured from the middle of the screen. */
  x: number;
  y: number;
  z: number;
  size: number;
  alpha: number;
  fall: number;
  swayAmp: number;
  swayFreq: number;
  phase: number;
  pitch: number;
  yaw: number;
  roll: number;
  spinPitch: number;
  spinYaw: number;
  spinRoll: number;
  /** Extra speed from wind, in world px per 60 Hz frame. */
  gustX: number;
  gustY: number;
  /** Extra tumbling from wind; decays back to the petal's own spin. */
  whirl: number;
  /** Half-angle between the two halves of a petal; 0 for flat pieces. */
  curl: number;
  /** Burst petals live for a while; falling petals live forever. */
  ageMs: number;
  lifeMs: number;
}

const between = (min: number, max: number) => min + Math.random() * (max - min);

function petalCount(width: number): number {
  if (width >= 1024) return 56;
  return width >= 768 ? 40 : 26;
}

function makePetal(kind: BlossomKind, z: number, size: number): Petal {
  const flat = kind === "goldFoilFlake" || kind === "maiBlossom" || kind === "daoBlossom";
  return {
    kind,
    sprite: blossomSprite(kind),
    x: 0,
    y: 0,
    z,
    size,
    alpha: z < NEAR_Z ? between(0.5, 0.68) : z > FAR_Z ? between(0.6, 0.85) : between(0.86, 1),
    fall: between(0.62, 1.06),
    swayAmp: between(0.35, 0.95),
    swayFreq: between(0.5, 1.15),
    phase: Math.random() * Math.PI * 2,
    pitch: Math.random() * Math.PI * 2,
    yaw: Math.random() * Math.PI * 2,
    roll: Math.random() * Math.PI * 2,
    spinPitch: between(0.7, 1.7) * (Math.random() < 0.5 ? -1 : 1),
    spinYaw: between(0.4, 1.2) * (Math.random() < 0.5 ? -1 : 1),
    spinRoll: between(-0.6, 0.6),
    gustX: 0,
    gustY: 0,
    whirl: 0,
    curl: flat ? 0 : between(0.3, 0.55),
    ageMs: 0,
    lifeMs: Infinity,
  };
}

/** A fixed mix by index, so every screen shows all depths whatever its petal count. */
function makeFallingPetal(index: number): Petal {
  const slot = index % 14;
  const dao = index % 2 === 0;
  if (slot < 2) {
    return makePetal(dao ? "daoPetal" : "maiPetal", between(DEPTH.min, -80), between(21, 25));
  }
  if (slot < 10) {
    const blossom = slot >= 7;
    const kind = blossom ? (dao ? "daoBlossom" : "maiBlossom") : dao ? "daoPetal" : "maiPetal";
    return makePetal(kind, between(NEAR_Z, FAR_Z), blossom ? between(25, 34) : between(19, 26));
  }
  if (slot < 12) return makePetal("goldFoilFlake", between(FAR_Z, DEPTH.max), between(13, 19));
  return makePetal(dao ? "daoPetal" : "maiPetal", between(FAR_Z, DEPTH.max), between(18, 24));
}

/**
 * Apricot and peach blossom rain in real perspective: every petal has a place in depth, tumbles
 * around three axes, folds like a petal and glints when it faces the sun. Purely decorative: it
 * lies under the header, the bottom bar and every dialog, and never takes a pointer event.
 */
export function Tet3DBlossomStage() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    let width = 1;
    let height = 1;
    let dpr = 1;
    let load = 0;
    let petals: Petal[] = [];
    const bursts: Petal[] = [];
    const facing: Facing = { a: 1, b: 0, c: 0, d: 1, e: 0, f: 0, nz: 1 };
    const glow = glowSprite(GLOW_COLORS.champagne);

    const scatter = (petal: Petal) => {
      const p = perspectiveScale(petal.z);
      petal.x = (between(-0.05, 1.05) * width - width / 2) / p;
      petal.y = (between(-0.1, 1.05) * height - height / 2) / p;
    };

    const fitStage = () => {
      width = Math.max(1, window.innerWidth);
      height = Math.max(1, window.innerHeight);
      dpr = load > 0 ? 1 : Math.min(window.devicePixelRatio || 1, MAX_DPR);
      const bitmapW = Math.floor(width * dpr);
      const bitmapH = Math.floor(height * dpr);
      if (canvas.width !== bitmapW || canvas.height !== bitmapH) {
        canvas.width = bitmapW;
        canvas.height = bitmapH;
      }
      const target = Math.round(petalCount(width) * LOAD_STEPS[load]);
      while (petals.length < target) {
        const petal = makeFallingPetal(petals.length);
        scatter(petal);
        petals.push(petal);
      }
      petals = petals.slice(0, target);
    };
    fitStage();

    let lastScrollY = window.scrollY;
    let scrollPush = 0;
    const onScroll = () => {
      const delta = Math.max(-140, Math.min(140, window.scrollY - lastScrollY));
      lastScrollY = window.scrollY;
      scrollPush = Math.max(-70, Math.min(70, scrollPush + delta * 0.1));
    };

    const onBurst = ({ x, y, count, style, vx = 0, vy = 0, flower }: BlossomBurst) => {
      for (let i = 0; i < count; i++) {
        if (bursts.length >= MAX_BURST_PETALS) bursts.shift();
        const dust = style === "swipe" && i % 3 === 2;
        const dao = flower ? flower === "dao" : i % 2 === 0;
        const blossom = style === "shed" ? i % 2 === 0 : style === "open" && i % 3 === 0;
        const kind: BlossomKind = dust
          ? "goldFoilFlake"
          : blossom
            ? dao
              ? "daoBlossom"
              : "maiBlossom"
            : dao
              ? "daoPetal"
              : "maiPetal";
        const petal = makePetal(kind, between(-30, 60), dust ? between(9, 13) : between(15, 21));
        const p = perspectiveScale(petal.z);
        petal.x = (x - width / 2) / p;
        petal.y = (y - height / 2) / p;
        petal.whirl = style === "shed" ? 1.6 : 4;
        if (style === "open") {
          const angle = (Math.PI * 2 * i) / count + between(-0.3, 0.3);
          const speed = between(4.6, 7.4);
          petal.gustX = Math.cos(angle) * speed;
          petal.gustY = Math.sin(angle) * speed - 2;
          petal.lifeMs = between(900, 1250);
        } else if (style === "shed") {
          petal.gustX = between(-1.9, 1.9);
          petal.gustY = between(-0.4, 1);
          petal.lifeMs = between(3200, 4400);
        } else {
          petal.gustX = vx * 0.2 + between(-1.6, 1.6);
          petal.gustY = vy * 0.2 + between(-1.6, 1.2);
          petal.lifeMs = between(900, 1400);
        }
        bursts.push(petal);
      }
    };

    // Pointer moves are only recorded here; the next frame applies them once, however many came in.
    const pointer = { x: 0, y: 0, dx: 0, dy: 0, at: -Infinity, shedAt: -Infinity };
    const onPointer = (x: number, y: number) => {
      const now = performance.now();
      if (now - pointer.at < GUST_GAP_MS) {
        pointer.dx += x - pointer.x;
        pointer.dy += y - pointer.y;
      }
      pointer.x = x;
      pointer.y = y;
      pointer.at = now;
    };
    const onPointerMove = (event: PointerEvent) => onPointer(event.clientX, event.clientY);
    const onTouchMove = (event: TouchEvent) => {
      const touch = event.touches[0];
      if (touch) onPointer(touch.clientX, touch.clientY);
    };

    /** A cone of wind that opens with depth: it reaches wider, and pushes less, further back. */
    const blow = (now: number) => {
      const speed = Math.hypot(pointer.dx, pointer.dy);
      if (speed < 1) return;
      const pushX = Math.max(-46, Math.min(46, pointer.dx));
      const pushY = Math.max(-46, Math.min(46, pointer.dy));
      for (const petal of petals) {
        const p = perspectiveScale(petal.z);
        const dx = petal.x * p + width / 2 - pointer.x;
        const dy = petal.y * p + height / 2 - pointer.y;
        const reach = 96 + ((petal.z - DEPTH.min) / (DEPTH.max - DEPTH.min)) * 110;
        const distance = Math.hypot(dx, dy);
        if (distance >= reach) continue;
        const force = (1 - distance / reach) ** 2 * Math.min(1.4, p);
        const away = (Math.min(4.2, speed * 0.12) * force) / Math.max(1, distance);
        petal.gustX = Math.max(-9, Math.min(9, petal.gustX + dx * away + pushX * 0.2 * force));
        petal.gustY = Math.max(-9, Math.min(9, petal.gustY + dy * away + pushY * 0.2 * force));
        petal.whirl = Math.min(6, petal.whirl + speed * 0.09 * force);
      }
      if (speed > SWIPE_SPEED && now - pointer.shedAt > SWIPE_GAP_MS) {
        pointer.shedAt = now;
        onBurst({
          x: pointer.x,
          y: pointer.y,
          count: 4 + Math.floor(Math.random() * 3),
          style: "swipe",
          vx: pushX,
          vy: pushY,
        });
      }
      pointer.dx = 0;
      pointer.dy = 0;
    };

    const stamp = (petal: Petal, alpha: number) => {
      const p = perspectiveScale(petal.z);
      const size = petal.size * p;
      const x = petal.x * p + width / 2;
      const y = petal.y * p + height / 2;
      faceSprite(petal.pitch, petal.yaw, petal.roll, facing);
      const { a, b, c, d, e, f, nz } = facing;
      const { front, back, bokeh } = petal.sprite;
      const k = dpr * size;
      const nearLens = petal.z < NEAR_Z;
      ctx.globalAlpha = alpha;

      if (petal.curl > 0 && !nearLens) {
        // Two halves folded along the petal's spine, each lit by its own angle to the viewer.
        const fold = petal.curl * (1 + 0.35 * Math.sin(petal.phase + petal.pitch));
        const flat = Math.cos(fold);
        const lift = Math.sin(fold);
        const half = front.width / 2;
        for (let side = -1; side <= 1; side += 2) {
          const ax = a * flat + e * lift * side;
          const bx = b * flat + f * lift * side;
          ctx.setTransform(k * ax, k * bx, k * c, k * d, dpr * x, dpr * y);
          const lit = ax * d - bx * c > 0;
          ctx.drawImage(
            lit ? front : back,
            side < 0 ? 0 : half,
            0,
            half,
            front.height,
            side < 0 ? -0.5 : -0.006,
            -0.5,
            0.506,
            1,
          );
        }
      } else {
        ctx.setTransform(k * a, k * b, k * c, k * d, dpr * x, dpr * y);
        ctx.drawImage(nearLens ? bokeh : nz >= 0 ? front : back, -0.5, -0.5, 1, 1);
      }

      const glint = glintStrength(nz);
      if (glint > 0.02) {
        const gold = petal.kind === "goldFoilFlake";
        ctx.globalAlpha = alpha * glint * (gold ? 0.95 : nearLens ? 0.35 : 0.55);
        const reach = gold ? 1.9 : 0.85;
        ctx.setTransform(k * reach, 0, 0, k * reach, dpr * x, dpr * y);
        ctx.drawImage(glow, -0.5, -0.5, 1, 1);
      }
    };

    const drift = (petal: Petal, dt: number, seconds: number, clock: number) => {
      const p = perspectiveScale(petal.z);
      const push = scrollPush * p ** 1.6;
      const sway = Math.sin(clock * petal.swayFreq + petal.phase);
      petal.x += (sway * petal.swayAmp + petal.gustX + (Math.sin(clock * 1.7 + petal.phase) * push * 0.12) / p) * dt;
      petal.y += (petal.fall + petal.gustY - (push * 0.5) / p) * dt;
      const calm = 0.95 ** dt;
      petal.gustX *= calm;
      petal.gustY *= calm;
      petal.whirl *= 0.965 ** dt;
      const spin = (1 + petal.whirl + Math.min(1.6, Math.abs(scrollPush) * 0.05)) * seconds;
      petal.pitch += petal.spinPitch * spin;
      petal.yaw += petal.spinYaw * spin;
      petal.roll += petal.spinRoll * spin;
    };

    /** A petal that has left the picture comes back in from the opposite side. */
    const recycle = (petal: Petal) => {
      const p = perspectiveScale(petal.z);
      const halfW = width / 2 / p + petal.size;
      const halfH = height / 2 / p + petal.size;
      if (petal.y > halfH || petal.y < -halfH * 1.12) {
        petal.y = petal.y > halfH ? -halfH : halfH;
        petal.x = between(-halfW, halfW);
        petal.gustX = 0;
        petal.gustY = 0;
      }
      if (petal.x > halfW) petal.x = -halfW;
      else if (petal.x < -halfW) petal.x = halfW;
    };

    let raf = 0;
    let last = 0;
    let clock = 0;
    let smoothed = 16;
    let slowFor = 0;

    const tick = (now: number) => {
      if (now - last < MIN_FRAME_MS) {
        raf = window.requestAnimationFrame(tick);
        return;
      }
      const elapsed = Math.min(60, Math.max(1, now - last));
      last = now;
      const dt = elapsed / (1000 / 60);
      const seconds = elapsed / 1000;
      clock += seconds;

      // Devices that cannot keep up get fewer petals and a lighter bitmap instead of a slow page.
      smoothed += (elapsed - smoothed) * 0.08;
      slowFor = smoothed > SLOW_FRAME_MS ? slowFor + 1 : 0;
      if (slowFor > SLOW_FRAMES && load < LOAD_STEPS.length - 1) {
        load += 1;
        slowFor = 0;
        smoothed = 16;
        fitStage();
      }

      blow(now);
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      for (const petal of petals) {
        drift(petal, dt, seconds, clock);
        recycle(petal);
        stamp(petal, petal.alpha);
      }
      for (let i = bursts.length - 1; i >= 0; i--) {
        const petal = bursts[i];
        petal.ageMs += elapsed;
        if (petal.ageMs >= petal.lifeMs) {
          bursts.splice(i, 1);
          continue;
        }
        drift(petal, dt, seconds, clock);
        stamp(petal, Math.min(1, ((1 - petal.ageMs / petal.lifeMs) / 0.4)));
      }
      scrollPush *= 0.9 ** dt;
      raf = window.requestAnimationFrame(tick);
    };

    const syncRunning = () => {
      window.cancelAnimationFrame(raf);
      if (!isPageInSight()) return;
      last = performance.now();
      lastScrollY = window.scrollY;
      raf = window.requestAnimationFrame(tick);
    };

    const stopWarming = warmBlossomSprites();
    const stopBursts = onBlossomBurst(onBurst);
    window.addEventListener("resize", fitStage, { passive: true });
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("pointermove", onPointerMove, { passive: true });
    window.addEventListener("touchmove", onTouchMove, { passive: true });
    const stopWatching = watchPageInSight(syncRunning);
    syncRunning();

    return () => {
      window.cancelAnimationFrame(raf);
      stopWarming();
      stopBursts();
      window.removeEventListener("resize", fitStage);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("touchmove", onTouchMove);
      stopWatching();
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      data-testid="sf-tet-3d-blossoms"
      className="pointer-events-none fixed inset-0 z-[25] h-full w-full"
    />
  );
}
