"use client";

import { useState } from "react";
import { Package } from "lucide-react";
import { cn } from "@/lib/utils";

/** Product picture on a light stage in both themes; a plain icon when there is none or it fails to load. */
export function ProductThumb({
  url,
  alt,
  size = "md",
}: {
  url: string | null | undefined;
  alt: string;
  size?: "sm" | "md" | "lg" | "xl";
}) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  return (
    <span
      className={cn(
        "product-media-stage flex shrink-0 items-center justify-center overflow-hidden rounded-lg border border-border p-0.5",
        { sm: "h-8 w-8", md: "h-11 w-11", lg: "h-14 w-14", xl: "h-20 w-20" }[size],
      )}
    >
      {url && url !== failedUrl ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={url}
          alt={alt}
          loading="lazy"
          decoding="async"
          onError={() => setFailedUrl(url)}
          className="h-full w-full object-contain"
        />
      ) : (
        <Package className="h-4 w-4 text-slate-400" aria-hidden="true" />
      )}
    </span>
  );
}
