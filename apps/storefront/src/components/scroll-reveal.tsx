"use client";

import { useLayoutEffect, useRef, type ReactNode } from "react";
import { prefersReducedMotion } from "@/lib/glow-sprites";
import { subscribeScrollVelocity } from "./reveal-grid";

/**
 * Lightweight one-shot IntersectionObserver scroll-reveal wrapper (620ms expo-out, 26px lift).
 * - Never hides content in SSR HTML or under `prefers-reduced-motion`.
 * - Marks below-the-fold sections pending in `useLayoutEffect` before first paint, then glides
 *   smoothly into view once (never re-hides on scroll up, never gets stuck invisible on fast jumps).
 */
export function ScrollReveal({
  children,
  className = "",
  id,
}: {
  children: ReactNode;
  className?: string;
  id?: string;
}) {
  const ref = useRef<HTMLDivElement | null>(null);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;

    if (
      typeof window === "undefined" ||
      typeof IntersectionObserver === "undefined" ||
      prefersReducedMotion()
    ) {
      el.dataset.revealState = "visible";
      return;
    }

    // Already within or above the initial viewport: keep immediately visible with zero flash
    const rect = el.getBoundingClientRect();
    if (rect.top < window.innerHeight - 20) {
      el.dataset.revealState = "visible";
      return;
    }

    el.dataset.revealState = "pending";
    let revealed = false;

    const markVisible = () => {
      if (revealed) return;
      revealed = true;
      el.dataset.revealState = "visible";
      io.disconnect();
      unsubscribeIdle();
    };

    const io = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting || entry.boundingClientRect.bottom <= 0) {
            markVisible();
            return;
          }
        }
      },
      { threshold: 0.01, rootMargin: "0px 0px -20px 0px" },
    );
    io.observe(el);

    const unsubscribeIdle = subscribeScrollVelocity(() => {
      if (revealed || !el.isConnected) return;
      if (el.getBoundingClientRect().top < window.innerHeight - 12) {
        markVisible();
      }
    });

    return () => {
      io.disconnect();
      unsubscribeIdle();
    };
  }, []);

  return (
    <div ref={ref} id={id} className={`sf-reveal ${className}`.trim()}>
      {children}
    </div>
  );
}
