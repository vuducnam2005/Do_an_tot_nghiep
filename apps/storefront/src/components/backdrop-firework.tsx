"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";
import { pickBurstSpot, sampleStep, type Spot } from "@/lib/backdrop-firework";
import { isPageInSight, watchPageInSight } from "@/lib/page-in-sight";
import { buildBackdropShow, burstReach, drawFireworkShow } from "@/lib/tet-3d-fireworks";
import { useReducedMotion } from "./use-reduced-motion";

const FIRST_WAIT_MS = 6_000;
const MIN_GAP_MS = 22_000;
const MAX_GAP_MS = 38_000;
/** When it is not a good moment, look again after this long. */
const RETRY_MS = 2_500;
/** Shells wait for a place where at least this much of them is seen, but not for ever. */
const WANTED_SHARE = 0.25;
const PATIENT_TRIES = 3;
const SCROLL_REST_MS = 500;
/** Asking what lies at each point is slow, so the search works in short turns and never holds up a frame. */
const TURN_BUDGET_MS = 3;
const TURN_GAP_MS = 10;
/** Sparks drift a little further than the reach of the burst. */
const MARGIN = 1.35;

/** Whether an element hides what is behind it, or carries text that should stay easy to read. */
function hidesBackdrop(el: Element): boolean {
  if (el instanceof SVGElement || /^(IMG|VIDEO|CANVAS|INPUT|SELECT|BUTTON)$/.test(el.tagName)) return true;
  if (Array.from(el.childNodes).some((node) => node.nodeType === Node.TEXT_NODE && node.nodeValue?.trim())) return true;
  const style = window.getComputedStyle(el);
  if (style.backgroundImage !== "none") return true;
  const alpha = /^rgba\(.*[, ]([\d.]+)\)$/.exec(style.backgroundColor);
  return alpha ? Number(alpha[1]) > 0.3 : true;
}

/** Finds the sample points of the screen at which the backdrop shows through, a few per call. */
function scanBackdrop() {
  const step = sampleStep(window.innerWidth);
  const spots: Spot[] = [];
  const known = new Map<Element, boolean>();
  let x = step / 2;
  let y = step / 2;
  const isHidden = (el: Element | null): boolean => {
    if (!el || el === document.body || el.classList.contains("sf-page")) return false;
    const before = known.get(el);
    if (before !== undefined) return before;
    const hidden = hidesBackdrop(el) || isHidden(el.parentElement);
    known.set(el, hidden);
    return hidden;
  };
  return {
    spots,
    /** Works for about `budgetMs`; returns whether points are left. */
    readMore(budgetMs: number): boolean {
      const until = performance.now() + budgetMs;
      while (y < window.innerHeight && performance.now() < until) {
        if (!isHidden(document.elementFromPoint(x, y))) spots.push({ x, y });
        x += step;
        if (x >= window.innerWidth) {
          x = step / 2;
          y += step;
        }
      }
      return y < window.innerHeight;
    },
  };
}

/**
 * Now and then one silent firework in the landscape behind the page. It lies under every card and button,
 * takes no clicks, and stays away while the shopper scrolls and wherever an order is placed or paid. The
 * canvas covers only the burst and its climb, and is gone between two shells.
 */
export function BackdropFirework() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const reducedMotion = useReducedMotion();
  const isPaying = /^\/(checkout|orders)(\/|$)/.test(usePathname());

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx || reducedMotion || isPaying) return;

    let timer = 0;
    let frame = 0;
    let tries = 0;
    let scrolledAt = 0;

    const later = (next: () => void, ms: number) => {
      window.clearTimeout(timer);
      timer = window.setTimeout(next, ms);
    };
    const lookAgainIn = (ms: number) => later(lookForPlace, ms);
    const isGoodMoment = () => isPageInSight() && performance.now() - scrolledAt >= SCROLL_REST_MS;
    const finish = () => {
      window.cancelAnimationFrame(frame);
      frame = 0;
      canvas.style.display = "none";
      lookAgainIn(MIN_GAP_MS + Math.random() * (MAX_GAP_MS - MIN_GAP_MS));
    };

    const fire = (at: Spot, reach: number) => {
      const show = buildBackdropShow({ width: window.innerWidth, height: window.innerHeight }, at);
      const left = Math.floor(at.x - reach * MARGIN);
      const top = Math.floor(at.y - reach * MARGIN);
      canvas.width = Math.ceil(reach * MARGIN * 2);
      canvas.height = window.innerHeight - top;
      canvas.style.width = `${canvas.width}px`;
      canvas.style.height = `${canvas.height}px`;
      canvas.style.left = `${left}px`;
      canvas.style.top = `${top}px`;
      canvas.style.display = "block";
      let startedAt: number | null = null;
      const step = (now: number) => {
        startedAt ??= now;
        const showMs = now - startedAt;
        if (showMs >= show.lengthMs) {
          finish();
          return;
        }
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        ctx.setTransform(1, 0, 0, 1, -left, -top);
        drawFireworkShow(ctx, show, showMs);
        frame = window.requestAnimationFrame(step);
      };
      frame = window.requestAnimationFrame(step);
    };

    function lookForPlace() {
      const scan = scanBackdrop();
      const turn = () => {
        // A page that has moved since the first points were read has to be read again.
        if (!isGoodMoment()) lookAgainIn(RETRY_MS);
        else if (scan.readMore(TURN_BUDGET_MS)) later(turn, TURN_GAP_MS);
        else tryToFire(scan.spots);
      };
      turn();
    }

    function tryToFire(open: readonly Spot[]) {
      const screen = { width: window.innerWidth, height: window.innerHeight };
      const reach = burstReach(screen);
      const spot = pickBurstSpot(open, screen, reach);
      tries += 1;
      if (!spot || (spot.share < WANTED_SHARE && tries < PATIENT_TRIES)) {
        lookAgainIn(RETRY_MS);
        return;
      }
      tries = 0;
      fire(spot.at, reach);
    }

    const onScroll = () => {
      scrolledAt = performance.now();
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    const stopWatching = watchPageInSight(() => {
      if (frame !== 0 && !isPageInSight()) finish();
    });
    lookAgainIn(FIRST_WAIT_MS);

    return () => {
      window.removeEventListener("scroll", onScroll);
      stopWatching();
      window.clearTimeout(timer);
      window.cancelAnimationFrame(frame);
      canvas.style.display = "none";
    };
  }, [reducedMotion, isPaying]);

  return (
    <canvas ref={canvasRef} data-testid="sf-backdrop-firework" className="absolute" style={{ display: "none" }} />
  );
}
