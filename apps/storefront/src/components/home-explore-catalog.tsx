"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { AlertCircle, ArrowRight, ChevronDown, RefreshCw } from "lucide-react";
import {
  sfFetch,
  type CatalogListResponse,
  type CategorySummary,
  type ProductCardItem,
} from "@/lib/api";
import { mergeUniqueByKey } from "@/lib/catalog-navigation";
import { getCategoryVisual } from "./category-illustrations";
import { ProductCard } from "./product-card";
import { RevealGrid, type ShelfMemory } from "./reveal-grid";
import { ScrollReveal } from "./scroll-reveal";
import { useStorefront } from "./storefront-provider";

const HOME_EXPLORE_PAGE_SIZE = 25; // 5 full rows × 5 products/row on desktop

interface ExploreState {
  key: string;
  items: ProductCardItem[];
  total: number;
  nextOffset: number | null;
  hasMore: boolean;
  error: string | null;
}

const EMPTY_STATE: ExploreState = {
  key: "",
  items: [],
  total: 0,
  nextOffset: null,
  hasMore: false,
  error: null,
};

export function HomeExploreCatalog({
  selectedLocationId,
  locationReady,
  categories,
}: {
  selectedLocationId: string;
  locationReady: boolean;
  categories: CategorySummary[];
}) {
  const { catalogLiveTick } = useStorefront();
  const [activeCategory, setActiveCategory] = useState("");
  const [retryTick, setRetryTick] = useState(0);
  const [state, setState] = useState<ExploreState>(EMPTY_STATE);
  const [loadingMore, setLoadingMore] = useState(false);
  /** The grid is taken down while a new list loads, so the page remembers what it last showed. */
  const shelfMemoryRef = useRef<ShelfMemory | null>(null);

  const reqKey = locationReady
    ? `${selectedLocationId || "__default__"}|${activeCategory}|${retryTick}`
    : "__waiting__";
  const initialLoading = !locationReady || state.key !== reqKey;

  useEffect(() => {
    if (!locationReady) return;
    let active = true;
    const ctrl = new AbortController();
    const qs = new URLSearchParams({
      page_size: String(HOME_EXPLORE_PAGE_SIZE),
      offset: "0",
      sort_by: "featured",
    });
    if (selectedLocationId) qs.set("location_id", selectedLocationId);
    if (activeCategory) qs.set("category", activeCategory);

    sfFetch<CatalogListResponse>(`catalog?${qs.toString()}`, { signal: ctrl.signal })
      .then((res) => {
        if (!active || ctrl.signal.aborted) return;
        const nextOff =
          typeof res.next_offset === "number"
            ? res.next_offset
            : res.items.length < res.total
              ? res.items.length
              : null;
        setState({
          key: reqKey,
          items: res.items,
          total: res.total,
          nextOffset: nextOff,
          hasMore: Boolean(res.has_more ?? (nextOff !== null && nextOff < res.total)),
          error: null,
        });
      })
      .catch((e) => {
        if (!active || ctrl.signal.aborted) return;
        setState({
          key: reqKey,
          items: [],
          total: 0,
          nextOffset: null,
          hasMore: false,
          error: e instanceof Error ? e.message : "Không thể tải thêm danh sách sản phẩm lúc này.",
        });
      });

    return () => {
      active = false;
      ctrl.abort();
    };
  }, [locationReady, selectedLocationId, activeCategory, reqKey]);

  useEffect(() => {
    if (!locationReady || catalogLiveTick === 0) return;
    let active = true;
    const ctrl = new AbortController();
    const fetchCount = Math.max(HOME_EXPLORE_PAGE_SIZE, state.items.length);
    const qs = new URLSearchParams({
      page_size: String(Math.min(100, fetchCount)),
      offset: "0",
      sort_by: "featured",
    });
    if (selectedLocationId) qs.set("location_id", selectedLocationId);
    if (activeCategory) qs.set("category", activeCategory);

    sfFetch<CatalogListResponse>(`catalog?${qs.toString()}`, { signal: ctrl.signal })
      .then((res) => {
        if (!active || ctrl.signal.aborted) return;
        setState((prev) => {
          if (prev.key !== reqKey) return prev;
          const nextOff =
            typeof res.next_offset === "number"
              ? res.next_offset
              : res.items.length < res.total
                ? res.items.length
                : null;
          return {
            ...prev,
            items: res.items,
            total: res.total,
            nextOffset: nextOff,
            hasMore: Boolean(res.has_more ?? (nextOff !== null && nextOff < res.total)),
            error: null,
          };
        });
      })
      .catch(() => {});

    return () => {
      active = false;
      ctrl.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [catalogLiveTick]);

  async function handleLoadMore() {
    if (loadingMore || !state.hasMore || state.nextOffset === null || state.key !== reqKey) return;
    setLoadingMore(true);
    try {
      const qs = new URLSearchParams({
        page_size: String(HOME_EXPLORE_PAGE_SIZE),
        offset: String(state.nextOffset),
        sort_by: "featured",
      });
      if (selectedLocationId) qs.set("location_id", selectedLocationId);
      if (activeCategory) qs.set("category", activeCategory);
      const res = await sfFetch<CatalogListResponse>(`catalog?${qs.toString()}`);
      setState((prev) => {
        if (prev.key !== reqKey) return prev;
        const merged = mergeUniqueByKey(prev.items, res.items, (it) => it.product_id);
        const nextOff =
          typeof res.next_offset === "number"
            ? res.next_offset
            : merged.length < res.total
              ? merged.length
              : null;
        return {
          ...prev,
          items: merged,
          total: res.total,
          nextOffset: nextOff,
          hasMore: Boolean(res.has_more ?? (nextOff !== null && nextOff < res.total)),
          error: null,
        };
      });
    } catch (e) {
      setState((prev) =>
        prev.key === reqKey
          ? { ...prev, error: e instanceof Error ? e.message : "Không thể tải thêm sản phẩm lúc này." }
          : prev,
      );
    } finally {
      setLoadingMore(false);
    }
  }

  const quickCategories = categories.slice(0, 8);
  const remainingCount = Math.max(0, state.total - state.items.length);
  const nextStepCount = Math.min(HOME_EXPLORE_PAGE_SIZE, remainingCount);

  return (
    <section
      key="explore_all"
      data-testid="home-explore-catalog"
      aria-labelledby="home-explore-heading"
      className="sf-below-list space-y-4"
    >
      <ScrollReveal className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E3EDE7] pb-2.5">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="h-5 w-1.5 rounded-full bg-[#15803D]" aria-hidden="true" />
          <h2
            id="home-explore-heading"
            className="text-lg font-extrabold tracking-tight text-[#0E2419] sm:text-[21px]"
          >
            Khám phá thêm sản phẩm
          </h2>
          {!initialLoading && state.total > 0 ? (
            <span className="rounded-full bg-[#E9F7EE] px-2.5 py-0.5 text-[11px] font-semibold text-[#15803D] tabular-nums">
              Đang hiển thị {state.items.length} / {state.total} sản phẩm
            </span>
          ) : null}
        </div>
        <Link
          href={activeCategory ? `/products?category=${encodeURIComponent(activeCategory)}` : "/products"}
          prefetch={false}
          className="inline-flex shrink-0 items-center gap-1 text-xs font-bold text-[#15803D] hover:underline sm:text-[13px]"
        >
          Mở trang tất cả sản phẩm
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </ScrollReveal>

      {quickCategories.length > 0 ? (
        <div className="no-scrollbar flex gap-2 overflow-x-auto pb-1">
          <button
            type="button"
            onClick={() => setActiveCategory("")}
            className={`shrink-0 rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
              activeCategory === ""
                ? "border-[#15803D] bg-[#15803D] text-white"
                : "border-[#DCECE2] bg-white text-[#2E4638] hover:border-[#A7DCBA] hover:bg-[#F2F8F4]"
            }`}
          >
            Tất cả
          </button>
          {quickCategories.map((cat) => {
            const active = activeCategory === cat.name;
            const vis = getCategoryVisual(cat.name);
            return (
              <button
                key={cat.name}
                type="button"
                onClick={() => setActiveCategory(cat.name)}
                className={`shrink-0 rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
                  active
                    ? "border-[#15803D] bg-[#15803D] text-white"
                    : "border-[#DCECE2] bg-white text-[#2E4638] hover:border-[#A7DCBA] hover:bg-[#F2F8F4]"
                }`}
              >
                {vis.shortLabel}
                {cat.count > 0 ? ` (${cat.count})` : ""}
              </button>
            );
          })}
        </div>
      ) : null}

      {initialLoading ? (
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 sm:gap-3">
          {Array.from({ length: 10 }).map((_, idx) => (
            <div key={idx} className="overflow-hidden rounded-2xl border border-[#E3EDE7] bg-white p-2.5">
              <div className="aspect-[5/4] animate-pulse rounded-xl bg-[#EEF5F0]" />
              <div className="mt-2.5 h-3 w-1/2 animate-pulse rounded bg-[#DCECE2]" />
              <div className="mt-2 h-4 w-4/5 animate-pulse rounded bg-[#DCECE2]" />
              <div className="mt-3 h-9 w-full animate-pulse rounded-xl bg-[#EEF5F0]" />
            </div>
          ))}
        </div>
      ) : state.error && state.items.length === 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#FECACA] bg-[#FEF2F2] p-4 text-xs text-[#B91C1C]">
          <span className="flex items-center gap-2 font-medium">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            {state.error}
          </span>
          <button
            type="button"
            onClick={() => setRetryTick((t) => t + 1)}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[#FCA5A5] bg-white px-3 font-semibold text-[#B91C1C] hover:bg-red-50"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Thử lại
          </button>
        </div>
      ) : state.items.length === 0 ? (
        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-8 text-center text-xs text-[#5D7367]">
          Chưa có sản phẩm phù hợp trong nhóm hàng đang chọn.
        </div>
      ) : (
        <>
          <RevealGrid
            revealKey={reqKey}
            memoryRef={shelfMemoryRef}
            data-testid="home-explore-grid"
            className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 sm:gap-3"
          >
            {state.items.map((item) => (
              <ProductCard key={item.product_id} product={item} />
            ))}
          </RevealGrid>

          {state.error ? (
            <p className="text-center text-xs font-medium text-[#B91C1C]">{state.error}</p>
          ) : null}

          {state.hasMore && remainingCount > 0 ? (
            <div className="flex justify-center pt-2">
              <button
                type="button"
                data-testid="btn-home-explore-load-more"
                disabled={loadingMore}
                onClick={() => void handleLoadMore()}
                className="inline-flex min-h-[44px] items-center gap-2 rounded-full border border-[#15803D] bg-white px-6 text-sm font-bold text-[#15803D] shadow-2xs transition hover:bg-[#E9F7EE] disabled:opacity-50"
              >
                {loadingMore ? (
                  <>
                    <RefreshCw className="h-4 w-4 animate-spin" aria-hidden="true" />
                    Đang tải thêm sản phẩm…
                  </>
                ) : (
                  <>
                    <ChevronDown className="h-4 w-4" aria-hidden="true" />
                    Xem thêm {nextStepCount} sản phẩm (còn {remainingCount} sản phẩm)
                  </>
                )}
              </button>
            </div>
          ) : null}
        </>
      )}
    </section>
  );
}
