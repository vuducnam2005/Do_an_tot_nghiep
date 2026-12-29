"use client";

import { useEffect, useState } from "react";

/**
 * Returns the current time refreshed once per minute, or `null` before the component mounts.
 * Returning `null` on the server and on the first client render avoids hydration mismatches
 * for time-dependent labels on prerendered pages.
 */
export function useMinuteClock(): Date | null {
  const [now, setNow] = useState<Date | null>(null);
  useEffect(() => {
    const first = window.setTimeout(() => setNow(new Date()), 0);
    const timer = window.setInterval(() => setNow(new Date()), 60_000);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(timer);
    };
  }, []);
  return now;
}
