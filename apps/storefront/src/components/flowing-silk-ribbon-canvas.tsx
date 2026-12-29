"use client";

import { useEffect, useRef, useState } from "react";
import {
  GLOW_COLORS,
  drawSprite,
  glowSprite,
  haloSprite,
  prefersReducedMotion,
  starSprite,
} from "@/lib/glow-sprites";
import { isPageInSight, watchPageInSight } from "@/lib/page-in-sight";

interface AuroraMote {
  x: number;
  y: number;
  vx: number;
  vy: number;
  radius: number;
  twinklePhase: number;
  twinkleSpeed: number;
  isStar: boolean;
  sprite: HTMLCanvasElement;
  depth: number;
}

interface VolumetricWaveSpec {
  baseYFrac: number;
  amp1: number;
  freq1: number;
  speed1: number;
  amp2: number;
  freq2: number;
  speed2: number;
  thickness: number;
  phase: number;
  stops: readonly [string, string, string];
  crest: string;
  opacity: number;
}

const DARK_WAVES: readonly VolumetricWaveSpec[] = [
  {
    baseYFrac: 0.24,
    amp1: 36,
    freq1: 0.0028,
    speed1: 0.00055,
    amp2: 18,
    freq2: 0.0056,
    speed2: 0.00085,
    thickness: 84,
    phase: 0.3,
    stops: [
      "rgba(245, 208, 118, 0.24)",
      "rgba(52, 211, 153, 0.20)",
      "rgba(253, 230, 138, 0.16)",
    ],
    crest: "rgba(254, 240, 138, 0.65)",
    opacity: 0.92,
  },
  {
    baseYFrac: 0.54,
    amp1: 42,
    freq1: 0.0024,
    speed1: -0.00048,
    amp2: 20,
    freq2: 0.0049,
    speed2: 0.00072,
    thickness: 108,
    phase: 2.1,
    stops: [
      "rgba(16, 185, 129, 0.28)",
      "rgba(251, 191, 36, 0.18)",
      "rgba(52, 211, 153, 0.22)",
    ],
    crest: "rgba(167, 243, 208, 0.55)",
    opacity: 0.88,
  },
  {
    baseYFrac: 0.80,
    amp1: 30,
    freq1: 0.0032,
    speed1: 0.00066,
    amp2: 14,
    freq2: 0.0063,
    speed2: -0.00092,
    thickness: 72,
    phase: 4.0,
    stops: [
      "rgba(253, 224, 71, 0.20)",
      "rgba(20, 184, 166, 0.18)",
      "rgba(245, 158, 11, 0.22)",
    ],
    crest: "rgba(253, 230, 138, 0.58)",
    opacity: 0.82,
  },
];

const LIGHT_WAVES: readonly VolumetricWaveSpec[] = [
  {
    baseYFrac: 0.34,
    amp1: 24,
    freq1: 0.003,
    speed1: 0.00055,
    amp2: 12,
    freq2: 0.006,
    speed2: 0.0008,
    thickness: 64,
    phase: 0.4,
    stops: [
      "rgba(200, 138, 30, 0.14)",
      "rgba(21, 128, 61, 0.12)",
      "rgba(245, 208, 118, 0.14)",
    ],
    crest: "rgba(245, 208, 118, 0.5)",
    opacity: 0.85,
  },
  {
    baseYFrac: 0.7,
    amp1: 28,
    freq1: 0.0026,
    speed1: -0.00048,
    amp2: 14,
    freq2: 0.0052,
    speed2: 0.00072,
    thickness: 72,
    phase: 2.3,
    stops: [
      "rgba(16, 185, 129, 0.14)",
      "rgba(245, 158, 11, 0.11)",
      "rgba(52, 211, 153, 0.13)",
    ],
    crest: "rgba(52, 211, 153, 0.4)",
    opacity: 0.8,
  },
];

const DARK_MOTE_COLORS = ["#FEF08A", "#F5D076", "#FFFBEB", "#6EE7B7", "#34D399"] as const;
const LIGHT_MOTE_COLORS = ["#C88A1E", "#D97706", "#15803D", "#10B981", "#F59E0B"] as const;

function traceSmoothCurve(
  ctx: CanvasRenderingContext2D,
  pts: ReadonlyArray<{ x: number; y: number }>,
  moveToFirst: boolean,
) {
  if (pts.length < 2) return;
  if (moveToFirst) {
    ctx.moveTo(pts[0].x, pts[0].y);
  } else {
    ctx.lineTo(pts[0].x, pts[0].y);
  }
  for (let i = 1; i < pts.length - 1; i++) {
    const midX = (pts[i].x + pts[i + 1].x) * 0.5;
    const midY = (pts[i].y + pts[i + 1].y) * 0.5;
    ctx.quadraticCurveTo(pts[i].x, pts[i].y, midX, midY);
  }
  const last = pts[pts.length - 1];
  ctx.lineTo(last.x, last.y);
}

interface WavePaint {
  fill: CanvasGradient;
  crest: CanvasGradient;
}

/** Gradients depend only on the canvas size, so they are rebuilt on resize and never per frame. */
function buildWavePaints(
  ctx: CanvasRenderingContext2D,
  waves: readonly VolumetricWaveSpec[],
  width: number,
  height: number,
): WavePaint[] {
  return waves.map((wave) => {
    const y = height * wave.baseYFrac;
    const fill = ctx.createLinearGradient(0, y - wave.thickness, width, y + wave.thickness);
    fill.addColorStop(0, "rgba(255,255,255,0)");
    fill.addColorStop(0.18, wave.stops[0]);
    fill.addColorStop(0.52, wave.stops[1]);
    fill.addColorStop(0.84, wave.stops[2]);
    fill.addColorStop(1, "rgba(255,255,255,0)");

    const crest = ctx.createLinearGradient(0, 0, width, 0);
    crest.addColorStop(0, "rgba(255,255,255,0)");
    crest.addColorStop(0.22, wave.crest);
    crest.addColorStop(0.78, wave.crest);
    crest.addColorStop(1, "rgba(255,255,255,0)");
    return { fill, crest };
  });
}

/**
 * Volumetric Smooth-Bezier Aurora Silk & Optical Bokeh Canvas (60fps, density capped at 1.5x).
 * Uses additive light blending ("lighter") on dark stages for genuine glowing gold-emerald silk,
 * interactive gentle pointer parallax, and automatic viewport/visibility/reduced-motion pausing.
 */
export function FlowingSilkRibbonCanvas({
  variant = "emerald-dark",
  paused: externalPaused = false,
  className = "",
  testId = "sf-silk-ribbon-canvas",
}: {
  variant?: "emerald-dark" | "ivory-light";
  paused?: boolean;
  className?: string;
  testId?: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const pointerRef = useRef({ targetX: 0.5, targetY: 0.5, x: 0.5, y: 0.5, active: false });
  const [internalPaused, setInternalPaused] = useState(false);

  useEffect(() => {
    const el = canvasRef.current;
    if (!el) return;
    let inView = true;
    const sync = () => setInternalPaused(!inView || !isPageInSight());
    const io =
      typeof IntersectionObserver !== "undefined"
        ? new IntersectionObserver(
            (entries) => {
              inView = entries.some((entry) => entry.isIntersecting);
              sync();
            },
            { rootMargin: "100px 0px" },
          )
        : null;
    io?.observe(el);
    const stopWatching = watchPageInSight(sync);

    const parent = el.parentElement;
    const onMove = (e: PointerEvent) => {
      if (!parent) return;
      const r = parent.getBoundingClientRect();
      if (r.width <= 0 || r.height <= 0) return;
      pointerRef.current.targetX = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
      pointerRef.current.targetY = Math.max(0, Math.min(1, (e.clientY - r.top) / r.height));
      pointerRef.current.active = true;
    };
    const onLeave = () => {
      pointerRef.current.active = false;
      pointerRef.current.targetX = 0.5;
      pointerRef.current.targetY = 0.5;
    };
    parent?.addEventListener("pointermove", onMove, { passive: true });
    parent?.addEventListener("pointerleave", onLeave, { passive: true });

    return () => {
      io?.disconnect();
      stopWatching();
      parent?.removeEventListener("pointermove", onMove);
      parent?.removeEventListener("pointerleave", onLeave);
    };
  }, []);

  const paused = externalPaused || internalPaused;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || paused) return;
    if (prefersReducedMotion()) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const isDark = variant !== "ivory-light";
    const waves = isDark ? DARK_WAVES : LIGHT_WAVES;
    const motePalette = isDark ? DARK_MOTE_COLORS : LIGHT_MOTE_COLORS;
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);

    let width = 0;
    let height = 0;
    let wavePaints: WavePaint[] = [];

    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      width = Math.max(1, Math.floor(rect.width));
      height = Math.max(1, Math.floor(rect.height));
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      wavePaints = buildWavePaints(ctx, waves, width, height);
    };

    resize();
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(resize) : null;
    ro?.observe(canvas);

    const motes: AuroraMote[] = Array.from({ length: 30 }, (_, idx) => {
      const isStar = idx % 3 === 0;
      const color = motePalette[idx % motePalette.length];
      return {
        x: (((idx * 83 + 13) % 100) / 100) * width,
        y: (((idx * 53 + 19) % 100) / 100) * height,
        vx: 0.1 + (idx % 4) * 0.055,
        vy: -(0.09 + (idx % 5) * 0.045),
        radius: isStar ? 5.2 + (idx % 2) * 1.4 : 2.2 + (idx % 4) * 1.15,
        twinklePhase: idx * 1.13,
        twinkleSpeed: 0.0018 + (idx % 4) * 0.0005,
        isStar,
        sprite: isStar ? starSprite(color) : glowSprite(color),
        depth: 0.4 + (idx % 3) * 0.3,
      };
    });

    let rafId = 0;
    const render = (now: number) => {
      ctx.clearRect(0, 0, width, height);

      // Smooth inertial pointer interpolation (0 jitter)
      const ptr = pointerRef.current;
      ptr.x += (ptr.targetX - ptr.x) * 0.06;
      ptr.y += (ptr.targetY - ptr.y) * 0.06;
      const shiftX = (ptr.x - 0.5) * 26;
      const shiftY = (ptr.y - 0.5) * 18;

      ctx.save();
      if (isDark) {
        ctx.globalCompositeOperation = "lighter";
      }

      // 1) Floating aurora pools: pre-baked halos stretched to size
      if (isDark) {
        ctx.globalAlpha = 0.22;
        drawSprite(
          ctx,
          haloSprite("#10B981"),
          width * 0.22 + Math.sin(now * 0.00038) * 60 + shiftX * 0.7,
          height * 0.32 + Math.cos(now * 0.00042) * 28 + shiftY * 0.6,
          width * 0.68,
        );
        ctx.globalAlpha = 0.2;
        drawSprite(
          ctx,
          haloSprite("#F5D076"),
          width * 0.78 + Math.cos(now * 0.00033) * 58 - shiftX * 0.8,
          height * 0.48 + Math.sin(now * 0.00046) * 32 - shiftY * 0.6,
          width * 0.64,
        );
        if (ptr.active) {
          ctx.globalAlpha = 0.14;
          drawSprite(ctx, haloSprite(GLOW_COLORS.champagne), ptr.x * width, ptr.y * height, 480);
        }
      }

      // 2) Smooth Quadratic-Bezier Volumetric Silk Light Ribbons
      const segments = 16;
      const stepX = (width + 120) / segments;

      for (let wIdx = 0; wIdx < waves.length; wIdx++) {
        const rib = waves[wIdx];
        const baseY = height * rib.baseYFrac + shiftY * (0.35 + wIdx * 0.2);
        const ptsTop: Array<{ x: number; y: number }> = [];
        const ptsBot: Array<{ x: number; y: number }> = [];

        for (let i = 0; i <= segments; i++) {
          const x = -60 + i * stepX;
          const wave =
            Math.sin((x + shiftX) * rib.freq1 + now * rib.speed1 + rib.phase) * rib.amp1 +
            Math.cos((x - shiftX * 0.5) * rib.freq2 + now * rib.speed2 + rib.phase * 1.45) * rib.amp2;
          const pinch = 0.42 + 0.58 * (0.5 + 0.5 * Math.sin(x * 0.0038 - now * 0.00055 + rib.phase));
          const halfThick = rib.thickness * 0.5 * pinch;
          ptsTop.push({ x, y: baseY + wave - halfThick });
          ptsBot.push({ x, y: baseY + wave + halfThick });
        }

        ctx.save();
        ctx.globalAlpha = rib.opacity;
        ctx.fillStyle = wavePaints[wIdx].fill;
        ctx.beginPath();
        traceSmoothCurve(ctx, ptsTop, true);
        traceSmoothCurve(ctx, [...ptsBot].reverse(), false);
        ctx.closePath();
        ctx.fill();

        // Crisp luminous silk ridge highlight
        ctx.strokeStyle = wavePaints[wIdx].crest;
        ctx.lineWidth = 1.35;
        ctx.beginPath();
        traceSmoothCurve(ctx, ptsTop, true);
        ctx.stroke();
        ctx.restore();
      }

      // 3) Optical Depth-of-Field Bokeh & Diamond Starlight
      for (const m of motes) {
        m.x += m.vx * m.depth;
        m.y += m.vy * m.depth;
        if (m.x > width + 18) m.x = -14;
        if (m.y < -18) {
          m.y = height + 14;
          m.x = (m.x + width * 0.29) % Math.max(1, width);
        }
        const px = m.x + Math.sin(now * 0.0008 + m.twinklePhase) * 10 + shiftX * 0.35 * m.depth;
        const py = m.y + shiftY * 0.25 * m.depth;
        const twinkle = 0.22 + 0.78 * (0.5 + 0.5 * Math.sin(now * m.twinkleSpeed + m.twinklePhase));

        ctx.globalAlpha = twinkle * (m.isStar ? 0.92 : isDark ? 0.5 : 0.34);
        drawSprite(ctx, m.sprite, px, py, m.radius * (m.isStar ? 3 + twinkle : 6));
      }

      ctx.restore();
      rafId = window.requestAnimationFrame(render);
    };

    rafId = window.requestAnimationFrame(render);
    return () => {
      window.cancelAnimationFrame(rafId);
      ro?.disconnect();
    };
  }, [paused, variant]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      data-testid={testId}
      className={`pointer-events-none absolute inset-0 h-full w-full ${className}`}
    />
  );
}
