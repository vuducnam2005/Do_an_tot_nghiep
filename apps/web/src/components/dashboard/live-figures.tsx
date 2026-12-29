"use client";

import { useEffect, useRef, useState } from "react";
import { formatCurrencyVnd } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";

/** Exact cubic-bezier(0.16, 1, 0.3, 1) ease-out approximation for 60fps number rolling. */
function easeOutExpoish(t: number): number {
  if (t <= 0) return 0;
  if (t >= 1) return 1;
  return 1 - Math.pow(1 - t, 4);
}

function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Smooth 60fps rolling numeric display with tabular-nums.
 * Snaps immediately when `scopeKey` changes (e.g. switching period or branch filter)
 * and animates smoothly over 620ms when live figures update within the same view.
 */
export function RollingNumber({
  value,
  format,
  scopeKey,
  durationMs = 620,
  className,
}: {
  value: number;
  format: (amount: number) => string;
  /** Change this key when switching filters so numbers snap instead of rolling across unrelated scopes. */
  scopeKey: string;
  durationMs?: number;
  className?: string;
}) {
  const [displayed, setDisplayed] = useState(value);
  const currentRef = useRef(value);
  const scopeRef = useRef(scopeKey);
  const rafRef = useRef<number | null>(null);

  useEffect(() => {
    if (rafRef.current !== null) {
      window.cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }

    const scopeChanged = scopeRef.current !== scopeKey;
    scopeRef.current = scopeKey;

    if (scopeChanged || prefersReducedMotion() || currentRef.current === value) {
      currentRef.current = value;
      setDisplayed(value);
      return;
    }

    const from = currentRef.current;
    const diff = value - from;
    const startTime = performance.now();

    const step = (now: number) => {
      const elapsed = now - startTime;
      const progress = Math.min(1, elapsed / durationMs);
      const eased = easeOutExpoish(progress);
      const next = progress >= 1 ? value : Math.round(from + diff * eased);
      currentRef.current = next;
      setDisplayed(next);
      if (progress < 1) {
        rafRef.current = window.requestAnimationFrame(step);
      } else {
        rafRef.current = null;
      }
    };

    rafRef.current = window.requestAnimationFrame(step);
    return () => {
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
    };
  }, [value, scopeKey, durationMs]);

  return <span className={cn("tabular-nums", className)}>{format(displayed)}</span>;
}

/** Floating live-gain badge (`+325.000 ₫`) shown briefly when a new order lands in real time. */
export function LiveGainBadge({
  delta,
  pulseKey,
  variant = "card",
  format = (amount) => `+${formatCurrencyVnd(amount)}`,
  testId = "live-gain-badge",
  className,
}: {
  delta: number;
  pulseKey: number;
  variant?: "hero" | "card";
  format?: (amount: number) => string;
  testId?: string;
  className?: string;
}) {
  if (pulseKey <= 0 || delta <= 0) return null;

  return (
    <span
      key={pulseKey}
      data-testid={testId}
      data-delta={delta}
      className={cn(
        "rda-live-gain-badge pointer-events-none inline-flex shrink-0 items-center rounded-full px-2 py-0.5 text-xs font-bold whitespace-nowrap tabular-nums",
        variant === "hero"
          ? "bg-emerald-400/25 text-emerald-100 ring-1 ring-emerald-300/60"
          : "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-300/80 dark:bg-emerald-500/20 dark:text-emerald-200 dark:ring-emerald-400/45",
        className,
      )}
    >
      {format(delta)}
    </span>
  );
}
