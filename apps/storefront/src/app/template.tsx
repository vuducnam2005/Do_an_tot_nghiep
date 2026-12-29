"use client";

import { usePathname } from "next/navigation";
import { useLayoutEffect, useRef, type ReactNode } from "react";
import { prefersReducedMotion } from "@/lib/glow-sprites";

// Survives the remount Next.js performs on each top-level navigation. The first page of a visit is
// server-rendered and must be readable at once, so only later pages glide in.
let lastPath: string | null = null;

export default function RouteTemplate({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const ref = useRef<HTMLDivElement | null>(null);

  // Keyed on the path as well, because Next.js keeps this template mounted between pages that share
  // their first segment (/products to /products/abc).
  useLayoutEffect(() => {
    const cameFrom = lastPath;
    lastPath = pathname;
    const page = ref.current;
    if (!page || cameFrom === null || cameFrom === pathname || prefersReducedMotion()) return;
    // No fill: a leftover transform would re-anchor the fixed dialogs inside the page.
    page.animate(
      [
        { opacity: 0, transform: "translate3d(0, 10px, 0)" },
        { opacity: 1, transform: "translate3d(0, 0, 0)" },
      ],
      { duration: 300, easing: "cubic-bezier(0.22, 1, 0.36, 1)" },
    );
  }, [pathname]);

  return (
    <div ref={ref} data-testid="sf-route-template">
      {children}
    </div>
  );
}
