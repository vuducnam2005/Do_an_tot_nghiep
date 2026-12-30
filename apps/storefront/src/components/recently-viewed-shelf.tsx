"use client";

import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { ChevronLeft, ChevronRight, History } from "lucide-react";
import { sfFetch, type CatalogListResponse, type ProductCardItem } from "@/lib/api";
import { readRecentlyViewedSkus, subscribeRecentlyViewed } from "@/lib/recently-viewed";
import { ProductCard } from "./product-card";
import { RevealGrid } from "./reveal-grid";
import { useStorefront } from "./storefront-provider";

const EMPTY_SKU_SIG = "";

function getRecentlyViewedSignature(): string {
  return readRecentlyViewedSkus().join(",");
}

function getServerSignature(): string {
  return EMPTY_SKU_SIG;
}

export function RecentlyViewedShelf({
  excludeSku,
  title = "Sản phẩm bạn vừa xem",
}: {
  excludeSku?: string;
  title?: string;
}) {
  const { selectedLocationId, locationReady, catalogLiveTick } = useStorefront();
  const rawSig = useSyncExternalStore(
    subscribeRecentlyViewed,
    getRecentlyViewedSignature,
    getServerSignature,
  );
  const railRef = useRef<HTMLDivElement | null>(null);

  const targetSkus = useMemo(() => {
    const cleanExclude = (excludeSku ?? "").trim();
    return rawSig
      .split(",")
      .map((s) => s.trim())
      .filter((s) => Boolean(s) && s !== cleanExclude)
      .slice(0, 12);
  }, [rawSig, excludeSku]);

  const queryKey = useMemo(() => {
    if (!locationReady || targetSkus.length === 0) return "";
    return `${targetSkus.join(",")}@${selectedLocationId || ""}`;
  }, [locationReady, targetSkus, selectedLocationId]);

  const [items, setItems] = useState<ProductCardItem[]>([]);
  const [loadedKey, setLoadedKey] = useState("");

  useEffect(() => {
    if (!queryKey || targetSkus.length === 0) return;
    let active = true;
    const ctrl = new AbortController();
    const qs = new URLSearchParams({
      skus: targetSkus.join(","),
      page_size: "12",
    });
    if (selectedLocationId) qs.set("location_id", selectedLocationId);

    sfFetch<CatalogListResponse>(`catalog?${qs.toString()}`, { signal: ctrl.signal })
      .then((res) => {
        if (!active || ctrl.signal.aborted) return;
        const orderIndex = new Map(targetSkus.map((sku, idx) => [sku, idx]));
        const ordered = [...res.items].sort(
          (a, b) => (orderIndex.get(a.sku) ?? 999) - (orderIndex.get(b.sku) ?? 999),
        );
        setItems(ordered);
        setLoadedKey(queryKey);
      })
      .catch(() => {
        if (active && !ctrl.signal.aborted) {
          setLoadedKey(queryKey);
        }
      });

    return () => {
      active = false;
      ctrl.abort();
    };
  }, [queryKey, targetSkus, selectedLocationId, catalogLiveTick]);

  if (targetSkus.length === 0) return null;
  const displayItems = loadedKey === queryKey ? items : [];
  if (loadedKey === queryKey && displayItems.length === 0) return null;

  const scrollRail = (dir: -1 | 1) => {
    railRef.current?.scrollBy({ left: dir * 480, behavior: "smooth" });
  };

  return (
    <section
      data-testid="sf-recently-viewed-shelf"
      aria-label={title}
      className="space-y-3.5"
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-[#E9F7EE] text-[#15803D]">
            <History className="h-4 w-4" aria-hidden="true" />
          </span>
          <h2 className="text-lg font-extrabold tracking-tight text-[#0E2419] sm:text-[21px]">
            {title}
          </h2>
        </div>
        {displayItems.length > 3 ? (
          <div className="hidden items-center gap-1.5 sm:flex">
            <button
              type="button"
              aria-label="Cuộn sang trái"
              onClick={() => scrollRail(-1)}
              className="flex h-8 w-8 items-center justify-center rounded-full border border-[#DCECE2] bg-white text-[#3E5649] transition hover:border-[#15803D] hover:text-[#15803D] active:scale-[0.96]"
            >
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            </button>
            <button
              type="button"
              aria-label="Cuộn sang phải"
              onClick={() => scrollRail(1)}
              className="flex h-8 w-8 items-center justify-center rounded-full border border-[#DCECE2] bg-white text-[#3E5649] transition hover:border-[#15803D] hover:text-[#15803D] active:scale-[0.96]"
            >
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        ) : null}
      </div>

      {loadedKey !== queryKey ? (
        <div className="no-scrollbar flex gap-3 overflow-hidden pb-1.5">
          {Array.from({ length: Math.min(5, targetSkus.length) }).map((_, i) => (
            <div
              key={i}
              className="min-h-[302px] w-[180px] shrink-0 rounded-2xl border border-[#E3EDE7] bg-white p-2.5 sm:min-h-[326px] sm:w-[210px] lg:min-h-[345px] lg:w-[228px]"
            >
              <div className="aspect-[5/4] animate-pulse rounded-xl bg-[#EEF5F0]" />
              <div className="mt-2.5 h-4 w-4/5 animate-pulse rounded bg-[#DCECE2]" />
              <div className="mt-2 h-5 w-1/2 animate-pulse rounded bg-[#EEF5F0]" />
            </div>
          ))}
        </div>
      ) : (
        <RevealGrid
          ref={railRef}
          revealKey={queryKey}
          className="no-scrollbar flex snap-x snap-mandatory gap-3 overflow-x-auto overflow-y-hidden pb-1.5"
        >
          {displayItems.map((prod) => (
            <div
              key={prod.product_id}
              className="w-[180px] shrink-0 snap-start rounded-2xl sm:w-[210px] lg:w-[228px]"
            >
              <ProductCard product={prod} showBuyNow={false} />
            </div>
          ))}
        </RevealGrid>
      )}
    </section>
  );
}
