"use client";

import { useCallback } from "react";
import { usePathname, useSearchParams } from "next/navigation";

/** Filters live in the address bar, so a link or a reload opens the same view. */
export function useUrlParams(): [
  ReturnType<typeof useSearchParams>,
  (changes: Record<string, string | null>) => void,
] {
  const pathname = usePathname();
  const params = useSearchParams();
  const update = useCallback(
    (changes: Record<string, string | null>) => {
      const next = new URLSearchParams(window.location.search);
      for (const [key, value] of Object.entries(changes)) {
        if (value === null || value === "") next.delete(key);
        else next.set(key, value);
      }
      const text = next.toString();
      window.history.replaceState(null, "", text ? `${pathname}?${text}` : pathname);
    },
    [pathname],
  );
  return [params, update];
}
