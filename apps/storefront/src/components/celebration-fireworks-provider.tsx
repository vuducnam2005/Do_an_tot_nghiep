"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  GLOW_COLORS,
  closeFullscreenStage,
  drawSpinningSprite,
  openFullscreenStage,
  prefersReducedMotion,
  ribbonSprite,
  starSprite,
  type CanvasStage,
} from "@/lib/glow-sprites";
import {
  panAtX,
  playTet3DFireworkSound,
  playTetDrumAndGongFinale,
  playVoucherClaimSound,
} from "@/lib/sound-effects";
import { drawSpinningCoin } from "@/lib/tet-3d-blossom-sprites";
import {
  FRAME_MS,
  buildFireworkShow,
  drawFireworkShow,
  drawFlash,
  driftAfter,
  nightAlpha,
  type FireworkShow,
  type FireworkShowKind,
} from "@/lib/tet-3d-fireworks";

export type CelebrationOrigin =
  | HTMLElement
  | { x: number; y: number }
  | null
  | undefined;

interface ConfettiOptions {
  /** Pass `silent` when another sound already marks the moment. */
  silent?: boolean;
  /** Gold coins spinning among the paper. */
  coins?: boolean;
}

interface CelebrationContextValue {
  fireConfettiBurst: (origin?: CelebrationOrigin, options?: ConfettiOptions) => void;
  /** The five-shell finale under a night sky, for the turn of the year. */
  fireGrandFireworks: () => void;
  /** Two shells that leave the page bright. `keepReadable` is the dialog they frame; sparks crossing it are dimmed. */
  firePaidFireworks: (keepReadable?: HTMLElement | null) => void;
  /** Any other show; `origin` is where lucky shells take off. */
  fireTetFireworks: (kind: Exclude<FireworkShowKind, "finale" | "paid">, origin?: CelebrationOrigin) => void;
}

const CelebrationContext = createContext<CelebrationContextValue | null>(null);

const CONFETTI_MS = 2100;
const MAX_LIVE_SHELLS = 9;
const NIGHT_SKY = "#0B1030";

interface RunningShow {
  startedAt: number;
  show: FireworkShow;
  keepReadable: HTMLElement | null;
  dialogRect: DOMRect | null;
}

interface ConfettiPiece {
  shape: "ribbon" | "star" | "coin";
  /** Empty for coins, which are drawn as solids. */
  sprite: HTMLCanvasElement | null;
  vx: number;
  vy: number;
  size: number;
  angle: number;
  spin: number;
  flutter: number;
  flutterSpeed: number;
  lifeMs: number;
}

interface ConfettiBurst {
  startedAt: number;
  x: number;
  y: number;
  pieces: ConfettiPiece[];
}

const RIBBONS: ReadonlyArray<readonly [string, string]> = [
  ["#F7D98B", "#C88A1E"],
  ["#F87171", "#B91C1C"],
  ["#FDE68A", "#D97706"],
  ["#FDA4AF", "#BE123C"],
];

function drawRunningShow(ctx: CanvasRenderingContext2D, running: RunningShow, showMs: number, stage: CanvasStage) {
  drawFireworkShow(ctx, running.show, showMs);
  const night = nightAlpha(running.show, showMs);
  if (night > 0) {
    ctx.globalCompositeOperation = "destination-over";
    ctx.globalAlpha = night;
    ctx.fillStyle = NIGHT_SKY;
    ctx.fillRect(0, 0, stage.width, stage.height);
  }

  // Measured once, after the dialog has finished popping in.
  if (!running.dialogRect && running.keepReadable && showMs > 400) {
    running.dialogRect = running.keepReadable.getBoundingClientRect();
  }
  const dialog = running.dialogRect;
  if (dialog && running.keepReadable?.isConnected) {
    ctx.globalCompositeOperation = "destination-out";
    // On a phone the receipt fills the screen: dimmed that far, the paid show would hardly be seen.
    ctx.globalAlpha = running.show.kind === "paid" && stage.width < 768 ? 0.45 : 0.8;
    ctx.beginPath();
    ctx.roundRect(dialog.left, dialog.top, dialog.width, dialog.height, 24);
    ctx.fill();
  }
}

function buildConfetti(coins: boolean): ConfettiPiece[] {
  const starColors = [GLOW_COLORS.amber, "#FB7185", GLOW_COLORS.champagne];
  const paper = Array.from({ length: 36 }, (_, i): ConfettiPiece => {
    const isStar = i % 9 < 4; // 16 stars, 20 ribbons
    const angle = isStar
      ? (Math.PI * 2 * i) / 36 + Math.random() * 0.2
      : -Math.PI / 2 + (Math.random() - 0.5) * Math.PI * 1.4;
    const speed = isStar ? 3.4 + Math.random() * 5.4 : 4.6 + Math.random() * 6;
    const [front, back] = RIBBONS[i % RIBBONS.length];
    return {
      shape: isStar ? "star" : "ribbon",
      sprite: isStar ? starSprite(starColors[i % starColors.length]) : ribbonSprite(front, back),
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed - (isStar ? 1 : 2),
      size: isStar ? 17 + Math.random() * 10 : 20 + Math.random() * 9,
      angle: Math.random() * Math.PI * 2,
      spin: (Math.random() - 0.5) * 0.12,
      flutter: Math.random() * Math.PI * 2,
      flutterSpeed: 0.14 + Math.random() * 0.1,
      lifeMs: isStar ? 800 + Math.random() * 350 : 1150 + Math.random() * 350,
    };
  });
  if (!coins) return paper;
  const gold = Array.from({ length: 14 }, (_, i): ConfettiPiece => {
    const angle = -Math.PI / 2 + ((i + Math.random()) / 14 - 0.5) * Math.PI * 1.1;
    const speed = 6 + Math.random() * 6.5;
    return {
      shape: "coin",
      sprite: null,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed - 3,
      size: 24 + Math.random() * 14,
      angle: 0,
      spin: 0,
      flutter: Math.random() * Math.PI * 2,
      flutterSpeed: 0.13 + Math.random() * 0.12,
      lifeMs: 1500 + Math.random() * 550,
    };
  });
  return [...paper, ...gold];
}

function drawConfetti(ctx: CanvasRenderingContext2D, burst: ConfettiBurst, ageMs: number) {
  const frames = ageMs / FRAME_MS;
  const ribbon = driftAfter(frames, 0.976, 0.17);
  const coin = driftAfter(frames, 0.982, 0.26);
  const star = driftAfter(frames, 0.962, 0.1);

  ctx.globalCompositeOperation = "source-over";
  for (const p of burst.pieces) {
    const left = 1 - ageMs / p.lifeMs;
    if (p.shape === "star" || left <= 0) continue;
    const phase = p.flutter + frames * p.flutterSpeed;
    ctx.globalAlpha = Math.min(1, left / 0.3);
    if (!p.sprite) {
      drawSpinningCoin(ctx, burst.x + p.vx * coin.glide, burst.y + p.vy * coin.glide + coin.fall, p.size, phase);
      continue;
    }
    ctx.save();
    ctx.translate(
      burst.x + p.vx * ribbon.glide + Math.sin(phase * 0.6) * 7,
      burst.y + p.vy * ribbon.glide + ribbon.fall,
    );
    ctx.rotate(p.angle + frames * p.spin);
    ctx.scale(1, Math.cos(phase));
    ctx.drawImage(p.sprite, -p.size / 2, -p.size / 2, p.size, p.size);
    ctx.restore();
  }

  ctx.globalCompositeOperation = "lighter";
  drawFlash(ctx, burst.x, burst.y, ageMs, 150);
  for (const p of burst.pieces) {
    const left = 1 - ageMs / p.lifeMs;
    if (p.shape !== "star" || !p.sprite || left <= 0) continue;
    ctx.globalAlpha = left ** 0.65;
    drawSpinningSprite(
      ctx,
      p.sprite,
      burst.x + p.vx * star.glide,
      burst.y + p.vy * star.glide + star.fall,
      p.size * (0.5 + 0.5 * left),
      p.angle + frames * p.spin,
    );
  }
}

function resolveOrigin(origin: CelebrationOrigin, stage: CanvasStage): { x: number; y: number } {
  if (origin instanceof HTMLElement) {
    const r = origin.getBoundingClientRect();
    if (r.width > 0 || r.height > 0) return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
  } else if (origin) {
    return origin;
  }
  return { x: stage.width * 0.5, y: stage.height * 0.42 };
}

/**
 * One transparent full-viewport canvas for every celebration. Each frame only draws pre-baked
 * sprites and a handful of batched strokes, and the canvas is hidden whenever nothing is playing.
 */
export function CelebrationFireworksProvider({ children }: { children: ReactNode }) {
  const [active, setActive] = useState(false);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const stageRef = useRef<CanvasStage>({ width: 0, height: 0 });
  const rafRef = useRef<number | null>(null);
  const showsRef = useRef<RunningShow[]>([]);
  const confettiRef = useRef<ConfettiBurst[]>([]);
  const stepRef = useRef<(now: number) => void>(() => {});

  useEffect(() => {
    stepRef.current = (now: number) => {
      const canvas = canvasRef.current;
      const ctx = canvas?.getContext("2d");
      if (!canvas || !ctx) {
        rafRef.current = null;
        return;
      }
      ctx.globalCompositeOperation = "source-over";
      ctx.globalAlpha = 1;
      ctx.clearRect(0, 0, stageRef.current.width, stageRef.current.height);

      showsRef.current = showsRef.current.filter((r) => now - r.startedAt < r.show.lengthMs);
      for (const running of showsRef.current) {
        drawRunningShow(ctx, running, Math.max(0, now - running.startedAt), stageRef.current);
      }
      confettiRef.current = confettiRef.current.filter((b) => now - b.startedAt < CONFETTI_MS);
      for (const burst of confettiRef.current) {
        drawConfetti(ctx, burst, Math.max(0, now - burst.startedAt));
      }

      if (showsRef.current.length > 0 || confettiRef.current.length > 0) {
        rafRef.current = window.requestAnimationFrame((ts) => stepRef.current(ts));
      } else {
        ctx.globalCompositeOperation = "source-over";
        closeFullscreenStage(canvas, stageRef.current);
        rafRef.current = null;
        setActive(false);
      }
    };
  }, []);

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

  const openStage = useCallback((): CanvasStage | null => {
    if (!canvasRef.current) return null;
    if (rafRef.current === null) {
      stageRef.current = openFullscreenStage(canvasRef.current);
      rafRef.current = window.requestAnimationFrame((ts) => stepRef.current(ts));
      setActive(true);
    }
    return stageRef.current;
  }, []);

  const fireConfettiBurst = useCallback(
    (origin?: CelebrationOrigin, options?: ConfettiOptions) => {
      if (prefersReducedMotion()) return;
      const stage = openStage();
      if (!stage) return;
      confettiRef.current.push({
        startedAt: performance.now(),
        ...resolveOrigin(origin, stage),
        pieces: buildConfetti(options?.coins ?? false),
      });
      if (!options?.silent) playVoucherClaimSound();
    },
    [openStage],
  );

  const startShow = useCallback(
    (kind: FireworkShowKind, origin: CelebrationOrigin, keepReadable: HTMLElement | null) => {
      if (prefersReducedMotion() || document.visibilityState !== "visible") return;
      const flying = showsRef.current;
      const isGrand = kind === "finale" || kind === "paid";
      if (isGrand && flying.some((r) => r.show.kind === kind)) return;
      const stage = openStage();
      if (!stage) return;
      const show = buildFireworkShow(kind, stage, origin ? resolveOrigin(origin, stage) : null);
      // Eager tapping on the fireworks button must not pile up more sparks than a phone can draw.
      if (flying.reduce((sum, r) => sum + r.show.shells.length, show.shells.length) > MAX_LIVE_SHELLS) return;
      flying.push({ startedAt: performance.now(), show, keepReadable, dialogRect: null });
      if (isGrand) playTetDrumAndGongFinale();
      for (const shell of show.shells) {
        playTet3DFireworkSound(panAtX(shell.at.x), kind === "lucky" ? 0.6 : isGrand ? 0.8 : 1, {
          atSec: shell.launchMs / 1000,
          flightSec: (shell.burstMs - shell.launchMs) / 1000,
          crackle: shell.strobe || kind !== "finale",
        });
      }
    },
    [openStage],
  );

  const fireGrandFireworks = useCallback(() => startShow("finale", null, null), [startShow]);
  const firePaidFireworks = useCallback(
    (keepReadable?: HTMLElement | null) => startShow("paid", null, keepReadable ?? null),
    [startShow],
  );
  const fireTetFireworks = useCallback<CelebrationContextValue["fireTetFireworks"]>(
    (kind, origin) => startShow(kind, origin, null),
    [startShow],
  );

  const value = useMemo<CelebrationContextValue>(
    () => ({ fireConfettiBurst, fireGrandFireworks, firePaidFireworks, fireTetFireworks }),
    [fireConfettiBurst, fireGrandFireworks, firePaidFireworks, fireTetFireworks],
  );

  return (
    <CelebrationContext.Provider value={value}>
      {children}
      <canvas
        ref={canvasRef}
        aria-hidden="true"
        data-testid="sf-celebration-canvas"
        data-active={active ? "true" : "false"}
        style={{ display: "none" }}
        className="pointer-events-none fixed inset-0 z-[95] h-full w-full"
      />
    </CelebrationContext.Provider>
  );
}

const NOOP_CELEBRATION: CelebrationContextValue = {
  fireConfettiBurst: () => {},
  fireGrandFireworks: () => {},
  firePaidFireworks: () => {},
  fireTetFireworks: () => {},
};

export function useCelebration(): CelebrationContextValue {
  return useContext(CelebrationContext) ?? NOOP_CELEBRATION;
}
