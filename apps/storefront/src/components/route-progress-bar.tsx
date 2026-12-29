"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";
import { prefersReducedMotion } from "@/lib/glow-sprites";

const GIVE_UP_MS = 8000;

function leadsToAnotherPage(event: MouseEvent): boolean {
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return false;
  const link = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>("a[href]") : null;
  if (!link || link.target === "_blank" || link.hasAttribute("download")) return false;
  const { origin, pathname, search } = window.location;
  return link.origin === origin && (link.pathname !== pathname || link.search !== search);
}

/**
 * Thin beam along the top of the header. It sets off the moment a link is tapped, waits at 72%
 * while the next page loads and runs to the end once the address has changed.
 */
export function RouteTransitionBar() {
  const pathname = usePathname();
  const search = useSearchParams().toString();
  const beamRef = useRef<HTMLSpanElement | null>(null);
  const pendingRef = useRef<Animation | null>(null);
  const routeRef = useRef<string | null>(null);

  useEffect(() => {
    let giveUp: number | undefined;
    const onClick = (event: MouseEvent) => {
      if (!beamRef.current || !leadsToAnotherPage(event) || prefersReducedMotion()) return;
      pendingRef.current?.cancel();
      const pending = beamRef.current.animate(
        [
          { transform: "scaleX(0)", opacity: 1 },
          { transform: "scaleX(0.72)", opacity: 1 },
        ],
        { duration: 1400, easing: "cubic-bezier(0.1, 0.7, 0.2, 1)", fill: "forwards" },
      );
      pendingRef.current = pending;
      window.clearTimeout(giveUp);
      giveUp = window.setTimeout(() => pending.cancel(), GIVE_UP_MS);
    };
    // Capture phase: the router stops the default action of its own links.
    document.addEventListener("click", onClick, true);
    return () => {
      document.removeEventListener("click", onClick, true);
      window.clearTimeout(giveUp);
    };
  }, []);

  useEffect(() => {
    const route = `${pathname}?${search}`;
    const previous = routeRef.current;
    routeRef.current = route;
    if (previous === null || previous === route || !beamRef.current || prefersReducedMotion()) return;
    const pending = pendingRef.current;
    pendingRef.current = null;
    const finish = beamRef.current.animate(
      [
        { offset: 0.55, transform: "scaleX(1)", opacity: 1 },
        { offset: 1, transform: "scaleX(1)", opacity: 0 },
      ],
      { duration: 460, easing: "cubic-bezier(0.22, 1, 0.36, 1)" },
    );
    finish.onfinish = () => pending?.cancel();
  }, [pathname, search]);

  return (
    <span
      ref={beamRef}
      aria-hidden="true"
      data-testid="sf-route-progress-bar"
      className="pointer-events-none absolute inset-x-0 top-0 z-20 h-[2.5px] origin-left scale-x-0 bg-gradient-to-r from-[#10B981] via-[#34D399] to-[#F5D076] opacity-0"
    />
  );
}
