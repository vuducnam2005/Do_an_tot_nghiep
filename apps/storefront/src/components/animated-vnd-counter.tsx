"use client";

import { useEffect, useRef, useState } from "react";
import { formatVnd } from "@/lib/api";

const DURATION_MS = 240;

function easeOutCubic(t: number): number {
  return 1 - Math.pow(1 - t, 3);
}

/**
 * Smoothly interpolates VND currency values over 240ms using requestAnimationFrame
 * with tabular-nums formatting, instantly jumping when prefers-reduced-motion is active.
 */
export function AnimatedVndCounter({
  value,
  className = "",
  testId,
}: {
  value: number;
  className?: string;
  testId?: string;
}) {
  const safeTarget = Number.isFinite(value) ? Math.round(value) : 0;
  const [displayed, setDisplayed] = useState(safeTarget);
  const currentRef = useRef(safeTarget);

  useEffect(() => {
    const startVal = currentRef.current;
    const endVal = safeTarget;
    if (startVal === endVal) return;

    const prefersReduced =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    if (prefersReduced) {
      currentRef.current = endVal;
      const frame = window.requestAnimationFrame(() => {
        setDisplayed(endVal);
      });
      return () => window.cancelAnimationFrame(frame);
    }

    let rafId = 0;
    const startTime = performance.now();

    const step = (now: number) => {
      const elapsed = now - startTime;
      const progress = Math.min(1, elapsed / DURATION_MS);
      const nextVal = Math.round(startVal + (endVal - startVal) * easeOutCubic(progress));
      currentRef.current = nextVal;
      setDisplayed(nextVal);
      if (progress < 1) {
        rafId = window.requestAnimationFrame(step);
      } else {
        currentRef.current = endVal;
      }
    };

    rafId = window.requestAnimationFrame(step);
    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, [safeTarget]);

  return (
    <span data-testid={testId} className={`tabular-nums ${className}`.trim()}>
      {formatVnd(displayed)}
    </span>
  );
}
