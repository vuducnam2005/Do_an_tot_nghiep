"use client";

import { Suspense, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Globe,
  LayoutGrid,
  List,
  Loader2,
  PackageSearch,
  RefreshCw,
  SlidersHorizontal,
  X,
} from "lucide-react";
import {
  sfFetch,
  type CatalogListResponse,
  type CategorySummary,
  type ProductCardItem,
} from "@/lib/api";
import { ProductCard } from "@/components/product-card";
import { RevealGrid, type ShelfMemory } from "@/components/reveal-grid";
import { useStorefront } from "@/components/storefront-provider";
import { registerStorefrontCacheInvalidator } from "@/lib/storefront-realtime";

const ALLOWED_LIMITS = [24, 48, 72] as const;
const DEFAULT_INITIAL_LIMIT = 48;
const LOAD_MORE_STEP = 24;
const CATALOG_CACHE_MAX = 24;
const CATALOG_CACHE_TTL_MS = 45_000;
const RESTORE_STORAGE_KEY = "sf.catalog.restore.v1";
const RESTORE_TTL_MS = 5 * 60_000;
const RESTORE_MAX_ITEMS = 480;
/** Marks the browser history entries that have shown the list: Back returns to its place, a link opens at the top. */
const VISITED_STATE_KEY = "sfCatalogVisited";

/** Rows and chips held while the category list loads, so the filters below it do not jump. */
const CATEGORY_PLACEHOLDER_ROWS = 12;

const PRICE_RANGES = [
  { id: "", label: "Tất cả mức giá", min: "", max: "" },
  { id: "u25", label: "Dưới 25.000 ₫", min: "", max: "25000" },
  { id: "25_60", label: "25.000 ₫ – 60.000 ₫", min: "25000", max: "60000" },
  { id: "o60", label: "Trên 60.000 ₫", min: "60000", max: "" },
];

interface CachedCatalogEntry {
  ts: number;
  data: CatalogListResponse;
}

interface StoredRestoreSnapshot {
  key: string;
  ts: number;
  items: ProductCardItem[];
  total: number;
  hasMore: boolean;
  nextOffset: number | null;
  categoryCounts: CategorySummary[];
  chainCategoryCounts: CategorySummary[];
  hasRealSales: boolean;
  hasRealReviews: boolean;
  scrollY: number;
}

// Bounded in-memory LRU cache (never stores aborted/errored promises)
const catalogLruCache = new Map<string, CachedCatalogEntry>();
const inFlightPrefetchKeys = new Set<string>();

export function clearCatalogClientCaches(): void {
  catalogLruCache.clear();
  if (typeof window !== "undefined") {
    try {
      window.sessionStorage.removeItem(RESTORE_STORAGE_KEY);
    } catch {
      // Ignore storage access errors
    }
  }
}

if (typeof window !== "undefined") {
  registerStorefrontCacheInvalidator((domains) => {
    if (
      domains.has("catalog_stock") ||
      domains.has("vouchers_promos") ||
      domains.has("stores_cms")
    ) {
      clearCatalogClientCaches();
    }
  });
}

function readCatalogCache(key: string): CatalogListResponse | null {
  const hit = catalogLruCache.get(key);
  if (!hit) return null;
  if (Date.now() - hit.ts > CATALOG_CACHE_TTL_MS) {
    catalogLruCache.delete(key);
    return null;
  }
  // Refresh LRU order
  catalogLruCache.delete(key);
  catalogLruCache.set(key, hit);
  return hit.data;
}

function writeCatalogCache(key: string, data: CatalogListResponse): void {
  catalogLruCache.delete(key);
  catalogLruCache.set(key, { ts: Date.now(), data });
  while (catalogLruCache.size > CATALOG_CACHE_MAX) {
    const oldest = catalogLruCache.keys().next().value;
    if (oldest === undefined) break;
    catalogLruCache.delete(oldest);
  }
}

function readRestoreSnapshot(key: string): StoredRestoreSnapshot | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(RESTORE_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Record<string, StoredRestoreSnapshot>;
    const snap = parsed?.[key];
    if (!snap || Date.now() - snap.ts > RESTORE_TTL_MS || !Array.isArray(snap.items)) {
      return null;
    }
    return snap;
  } catch {
    return null;
  }
}

function writeRestoreSnapshot(snap: StoredRestoreSnapshot): void {
  if (typeof window === "undefined") return;
  try {
    const raw = window.sessionStorage.getItem(RESTORE_STORAGE_KEY);
    const parsed: Record<string, StoredRestoreSnapshot> = raw ? (JSON.parse(raw) as Record<string, StoredRestoreSnapshot>) : {};
    // Keep only the 5 most recent filter keys and a bounded list, to stay under the sessionStorage quota.
    // A cut list continues from the cut, so nothing after it is skipped.
    const isCut = snap.items.length > RESTORE_MAX_ITEMS;
    parsed[snap.key] = isCut
      ? { ...snap, items: snap.items.slice(0, RESTORE_MAX_ITEMS), hasMore: true, nextOffset: RESTORE_MAX_ITEMS }
      : snap;
    const entries = Object.entries(parsed)
      .filter(([, v]) => Date.now() - v.ts <= RESTORE_TTL_MS)
      .sort((a, b) => b[1].ts - a[1].ts)
      .slice(0, 5);
    window.sessionStorage.setItem(RESTORE_STORAGE_KEY, JSON.stringify(Object.fromEntries(entries)));
  } catch {
    // Ignore private-mode/quota errors silently
  }
}

function mergeUniqueProducts(existing: ProductCardItem[], incoming: ProductCardItem[]): ProductCardItem[] {
  if (existing.length === 0) return incoming;
  const seen = new Set(existing.map((it) => it.product_id));
  const merged = [...existing];
  for (const item of incoming) {
    if (!seen.has(item.product_id)) {
      seen.add(item.product_id);
      merged.push(item);
    }
  }
  return merged;
}

function buildCatalogApiParams(opts: {
  q: string;
  category: string;
  brand: string;
  locationId: string;
  inStockOnly: boolean;
  featuredOnly: boolean;
  priceMin: string;
  priceMax: string;
  sortBy: string;
  offset: number;
  pageSize: number;
}): URLSearchParams {
  const p = new URLSearchParams({
    offset: String(Math.max(0, opts.offset)),
    page_size: String(opts.pageSize),
    sort_by: opts.sortBy,
  });
  if (opts.q.trim()) p.set("q", opts.q.trim());
  if (opts.category) p.set("category", opts.category);
  if (opts.brand) p.set("brand", opts.brand);
  if (opts.locationId) p.set("location_id", opts.locationId);
  if (opts.inStockOnly) p.set("in_stock_only", "true");
  if (opts.featuredOnly) p.set("featured_only", "true");
  if (opts.priceMin) p.set("price_min", opts.priceMin);
  if (opts.priceMax) p.set("price_max", opts.priceMax);
  return p;
}

function parseInitialLimit(raw: string | null): (typeof ALLOWED_LIMITS)[number] {
  const n = Number(raw);
  if (n === 24 || n === 48 || n === 72) return n;
  return DEFAULT_INITIAL_LIMIT;
}

function ProductsCatalogContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const {
    selectedLocationId,
    stores,
    locationReady,
    categories: globalCategories,
    ingestCategories,
    catalogLiveTick,
    voucherRefreshTick,
  } = useStorefront();

  const q = searchParams.get("q") ?? "";
  const category = searchParams.get("category") ?? "";
  const brand = searchParams.get("brand") ?? "";
  const inStockOnly = searchParams.get("in_stock") === "true";
  const featuredOnly = searchParams.get("featured") === "true";
  const priceMin = searchParams.get("price_min") ?? "";
  const priceMax = searchParams.get("price_max") ?? "";
  const sortBy = searchParams.get("sort_by") ?? "featured";
  const scope = searchParams.get("scope") === "chain" ? "chain" : "branch";
  const initialLimit = parseInitialLimit(searchParams.get("limit"));
  const startPage = Math.max(1, Number(searchParams.get("page") ?? "1") || 1);
  const startOffset = (startPage - 1) * initialLimit;
  const viewMode: "grid" | "list" = searchParams.get("view") === "list" ? "list" : "grid";

  const effectiveLocationId = scope === "chain" ? "" : selectedLocationId;

  const filterKey = useMemo(
    () =>
      locationReady
        ? [
            q.trim(),
            category,
            brand,
            effectiveLocationId,
            scope,
            inStockOnly ? "1" : "0",
            featuredOnly ? "1" : "0",
            priceMin,
            priceMax,
            sortBy,
            String(initialLimit),
            String(startPage),
          ].join("|")
        : "__waiting_loc__",
    [
      locationReady,
      q,
      category,
      brand,
      effectiveLocationId,
      scope,
      inStockOnly,
      featuredOnly,
      priceMin,
      priceMax,
      sortBy,
      initialLimit,
      startPage,
    ],
  );

  const [items, setItems] = useState<ProductCardItem[]>([]);
  const [categoryCounts, setCategoryCounts] = useState<CategorySummary[]>([]);
  const [chainCategoryCounts, setChainCategoryCounts] = useState<CategorySummary[]>([]);
  const [hasRealSales, setHasRealSales] = useState(false);
  const [hasRealReviews, setHasRealReviews] = useState(false);
  const [total, setTotal] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [nextOffset, setNextOffset] = useState<number | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [loadMoreError, setLoadMoreError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState(0);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [draftFilter, setDraftFilter] = useState({
    category: "",
    priceMin: "",
    priceMax: "",
    inStockOnly: false,
    featuredOnly: false,
  });

  const resultsAnchorRef = useRef<HTMLDivElement | null>(null);
  const sentinelRef = useRef<HTMLDivElement | null>(null);
  const requestSeqRef = useRef(0);
  const initialAbortRef = useRef<AbortController | null>(null);
  const loadMoreAbortRef = useRef<AbortController | null>(null);
  const loadingMoreRef = useRef(false);
  const activeFilterKeyRef = useRef(filterKey);
  const prevNavKeyRef = useRef<string | null>(null);
  const restoredScrollRef = useRef<number | null>(null);
  /** The grid is taken down while a new list loads, so the page remembers what it last showed. */
  const shelfMemoryRef = useRef<ShelfMemory | null>(null);

  useEffect(() => {
    activeFilterKeyRef.current = filterKey;
  }, [filterKey]);

  const scrollToResultsTopIfNeeded = useCallback(() => {
    if (typeof window === "undefined") return;
    const anchor = resultsAnchorRef.current;
    if (!anchor) return;
    const rect = anchor.getBoundingClientRect();
    // If user scrolled down past the top of results (e.g., reading lower rows or clicking bottom sidebar categories),
    // immediately align viewport to the top of results so the new category/skeleton is always visible (zero blank void).
    if (rect.top < 96 || window.scrollY > 260) {
      const targetTop = Math.max(0, window.scrollY + rect.top - 124);
      window.scrollTo({ top: targetTop, behavior: "instant" as ScrollBehavior });
    }
  }, []);

  const updateParams = useCallback(
    (patch: Record<string, string | null>, options?: { resetPage?: boolean; replace?: boolean }) => {
      const resetPage = options?.resetPage ?? true;
      const useReplace = options?.replace ?? false;
      const next = new URLSearchParams(searchParams.toString());
      for (const [k, v] of Object.entries(patch)) {
        if (v === null || v === "") next.delete(k);
        else next.set(k, v);
      }
      if (resetPage && !("page" in patch)) next.delete("page");
      const qs = next.toString();
      const target = qs ? `/products?${qs}` : "/products";
      if (useReplace) {
        router.replace(target, { scroll: false });
      } else {
        router.push(target, { scroll: false });
      }
    },
    [router, searchParams],
  );

  const clearAllFilters = useCallback(() => {
    router.push("/products", { scroll: false });
  }, [router]);

  const openMobileDrawer = () => {
    setDraftFilter({ category, priceMin, priceMax, inStockOnly, featuredOnly });
    setDrawerOpen(true);
  };

  // Prefetch a single hovered/focused category lightly into our bounded LRU cache (JSON only, no images/extra pages)
  const prefetchCategory = useCallback(
    (targetCategory: string) => {
      if (!locationReady || targetCategory === category) return;
      const prefKey = [
        q.trim(),
        targetCategory,
        brand,
        effectiveLocationId,
        scope,
        inStockOnly ? "1" : "0",
        featuredOnly ? "1" : "0",
        priceMin,
        priceMax,
        sortBy,
        String(initialLimit),
        "1",
      ].join("|");
      if (readCatalogCache(prefKey) || inFlightPrefetchKeys.has(prefKey)) return;
      inFlightPrefetchKeys.add(prefKey);
      const apiParams = buildCatalogApiParams({
        q,
        category: targetCategory,
        brand,
        locationId: effectiveLocationId,
        inStockOnly,
        featuredOnly,
        priceMin,
        priceMax,
        sortBy,
        offset: 0,
        pageSize: initialLimit,
      });
      void sfFetch<CatalogListResponse>(`catalog?${apiParams.toString()}`)
        .then((res) => {
          writeCatalogCache(prefKey, res);
        })
        .catch(() => {
          // Never cache failed/aborted prefetches
        })
        .finally(() => {
          inFlightPrefetchKeys.delete(prefKey);
        });
    },
    [
      locationReady,
      category,
      q,
      brand,
      effectiveLocationId,
      scope,
      inStockOnly,
      featuredOnly,
      priceMin,
      priceMax,
      sortBy,
      initialLimit,
    ],
  );

  useEffect(() => {
    if (!drawerOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDrawerOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawerOpen]);

  // Initial load whenever filterKey changes (or retryTick increments)
  useEffect(() => {
    if (!locationReady) return;

    // Abort any prior initial or load-more requests cleanly
    if (initialAbortRef.current) initialAbortRef.current.abort();
    if (loadMoreAbortRef.current) loadMoreAbortRef.current.abort();
    loadingMoreRef.current = false;

    const seq = ++requestSeqRef.current;
    const isFilterChange = prevNavKeyRef.current !== null && prevNavKeyRef.current !== filterKey;
    prevNavKeyRef.current = filterKey;

    if (isFilterChange) {
      scrollToResultsTopIfNeeded();
    }

    // 1. Check session restore snapshot on Back navigation (when not explicitly retrying)
    const isReturning = Boolean(window.history.state?.[VISITED_STATE_KEY]);
    const snap = retryTick === 0 && !isFilterChange && isReturning ? readRestoreSnapshot(filterKey) : null;
    if (snap && snap.items.length > 0) {
      setItems(snap.items);
      setTotal(snap.total);
      setHasMore(snap.hasMore);
      setNextOffset(snap.nextOffset);
      if (snap.categoryCounts.length > 0) setCategoryCounts(snap.categoryCounts);
      if (snap.chainCategoryCounts.length > 0) setChainCategoryCounts(snap.chainCategoryCounts);
      setHasRealSales(snap.hasRealSales);
      setHasRealReviews(snap.hasRealReviews);
      setError(null);
      setLoadMoreError(null);
      setLoadingMore(false);
      setStatus("ready");
      if (snap.scrollY > 0) {
        restoredScrollRef.current = snap.scrollY;
        window.requestAnimationFrame(() => {
          if (restoredScrollRef.current !== null) {
            window.scrollTo({ top: restoredScrollRef.current, behavior: "instant" as ScrollBehavior });
            restoredScrollRef.current = null;
          }
        });
      }
      return;
    }

    // 2. Check bounded in-memory LRU cache (when not explicitly retrying)
    const cached = retryTick === 0 ? readCatalogCache(filterKey) : null;
    if (cached) {
      const nextCats =
        cached.category_counts?.length > 0
          ? cached.category_counts
          : cached.categories.map((name) => ({ name, count: 0 }));
      setItems(cached.items);
      setCategoryCounts(nextCats);
      setChainCategoryCounts(cached.chain_category_counts ?? []);
      if (nextCats.length > 0 && !q.trim() && !brand && !featuredOnly && !inStockOnly && !priceMin && !priceMax) {
        ingestCategories(nextCats);
      }
      setHasRealSales(Boolean(cached.has_real_sales_data));
      setHasRealReviews(Boolean(cached.has_real_reviews_data));
      setTotal(cached.total);
      const computedHasMore =
        typeof cached.has_more === "boolean"
          ? cached.has_more
          : startOffset + cached.items.length < cached.total;
      setHasMore(computedHasMore);
      setNextOffset(
        computedHasMore
          ? (cached.next_offset ?? startOffset + cached.items.length)
          : null,
      );
      setError(null);
      setLoadMoreError(null);
      setLoadingMore(false);
      setStatus("ready");
      return;
    }

    // 3. Live network fetch with AbortController & monotonic sequence guard
    const ctrl = new AbortController();
    initialAbortRef.current = ctrl;
    setError(null);
    setLoadMoreError(null);
    setLoadingMore(false);
    setStatus("loading");

    const apiParams = buildCatalogApiParams({
      q,
      category,
      brand,
      locationId: effectiveLocationId,
      inStockOnly,
      featuredOnly,
      priceMin,
      priceMax,
      sortBy,
      offset: startOffset,
      pageSize: initialLimit,
    });

    sfFetch<CatalogListResponse>(`catalog?${apiParams.toString()}`, { signal: ctrl.signal })
      .then((res) => {
        if (ctrl.signal.aborted || requestSeqRef.current !== seq) return;
        writeCatalogCache(filterKey, res);
        const nextCats =
          res.category_counts?.length > 0
            ? res.category_counts
            : res.categories.map((name) => ({ name, count: 0 }));
        const computedHasMore =
          typeof res.has_more === "boolean"
            ? res.has_more
            : startOffset + res.items.length < res.total;
        const computedNextOffset = computedHasMore
          ? (res.next_offset ?? startOffset + res.items.length)
          : null;

        setError(null);
        setLoadMoreError(null);
        setItems(res.items);
        setCategoryCounts(nextCats);
        setChainCategoryCounts(res.chain_category_counts ?? []);
        if (nextCats.length > 0 && !q.trim() && !brand && !featuredOnly && !inStockOnly && !priceMin && !priceMax) {
          ingestCategories(nextCats);
        }
        setHasRealSales(Boolean(res.has_real_sales_data));
        setHasRealReviews(Boolean(res.has_real_reviews_data));
        setTotal(res.total);
        setHasMore(computedHasMore);
        setNextOffset(computedNextOffset);
        setStatus("ready");
      })
      .catch((e) => {
        // NEVER treat aborted requests as empty or error states
        if (ctrl.signal.aborted || requestSeqRef.current !== seq) return;
        if (e instanceof DOMException && e.name === "AbortError") return;
        setError(e instanceof Error ? e.message : "Không thể tải danh sách sản phẩm.");
        setStatus("error");
      });

    return () => {
      ctrl.abort();
    };
  }, [
    locationReady,
    filterKey,
    retryTick,
    q,
    category,
    brand,
    effectiveLocationId,
    inStockOnly,
    featuredOnly,
    priceMin,
    priceMax,
    sortBy,
    startOffset,
    initialLimit,
    ingestCategories,
    scrollToResultsTopIfNeeded,
  ]);

  // Silent in-place refresh when catalog stock, pricing, or promotions mutate via SSE
  useEffect(() => {
    if (!locationReady || status !== "ready" || (catalogLiveTick === 0 && voucherRefreshTick === 0)) {
      return;
    }
    if (loadingMoreRef.current) return;
    let active = true;
    const ctrl = new AbortController();
    const visibleCount = Math.max(initialLimit, Math.min(200, items.length || initialLimit));
    const apiParams = buildCatalogApiParams({
      q,
      category,
      brand,
      locationId: effectiveLocationId,
      inStockOnly,
      featuredOnly,
      priceMin,
      priceMax,
      sortBy,
      offset: startOffset,
      pageSize: visibleCount,
    });

    sfFetch<CatalogListResponse>(`catalog?${apiParams.toString()}`, { signal: ctrl.signal })
      .then((res) => {
        if (!active || ctrl.signal.aborted || activeFilterKeyRef.current !== filterKey) return;
        writeCatalogCache(filterKey, res);
        const nextCats =
          res.category_counts?.length > 0
            ? res.category_counts
            : res.categories.map((name) => ({ name, count: 0 }));
        const computedHasMore =
          typeof res.has_more === "boolean"
            ? res.has_more
            : startOffset + res.items.length < res.total;
        const computedNextOffset = computedHasMore
          ? (res.next_offset ?? startOffset + res.items.length)
          : null;

        setItems(res.items);
        setCategoryCounts(nextCats);
        setChainCategoryCounts(res.chain_category_counts ?? []);
        if (nextCats.length > 0 && !q.trim() && !brand && !featuredOnly && !inStockOnly && !priceMin && !priceMax) {
          ingestCategories(nextCats);
        }
        setHasRealSales(Boolean(res.has_real_sales_data));
        setHasRealReviews(Boolean(res.has_real_reviews_data));
        setTotal(res.total);
        setHasMore(computedHasMore);
        setNextOffset(computedNextOffset);
      })
      .catch(() => {});

    return () => {
      active = false;
      ctrl.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [catalogLiveTick, voucherRefreshTick]);

  // Incremental Load-More (appends LOAD_MORE_STEP = 24 items, single in-flight guard, dedupes by product_id)
  const loadMore = useCallback(async () => {
    if (
      !locationReady ||
      status !== "ready" ||
      !hasMore ||
      nextOffset === null ||
      loadingMoreRef.current
    ) {
      return;
    }
    const seq = requestSeqRef.current;
    const expectedKey = activeFilterKeyRef.current;
    loadingMoreRef.current = true;
    setLoadingMore(true);
    setLoadMoreError(null);

    if (loadMoreAbortRef.current) loadMoreAbortRef.current.abort();
    const ctrl = new AbortController();
    loadMoreAbortRef.current = ctrl;

    const apiParams = buildCatalogApiParams({
      q,
      category,
      brand,
      locationId: effectiveLocationId,
      inStockOnly,
      featuredOnly,
      priceMin,
      priceMax,
      sortBy,
      offset: nextOffset,
      pageSize: LOAD_MORE_STEP,
    });

    try {
      const res = await sfFetch<CatalogListResponse>(`catalog?${apiParams.toString()}`, {
        signal: ctrl.signal,
      });
      if (ctrl.signal.aborted || requestSeqRef.current !== seq || activeFilterKeyRef.current !== expectedKey) {
        return;
      }
      setItems((prev) => mergeUniqueProducts(prev, res.items));
      setTotal(res.total);
      const advancedOffset = nextOffset + res.items.length;
      const more =
        typeof res.has_more === "boolean"
          ? res.has_more && res.items.length > 0
          : advancedOffset < res.total && res.items.length > 0;
      setHasMore(more);
      setNextOffset(more ? (res.next_offset ?? advancedOffset) : null);
      setLoadMoreError(null);
    } catch (e) {
      if (ctrl.signal.aborted || requestSeqRef.current !== seq || activeFilterKeyRef.current !== expectedKey) {
        return;
      }
      if (e instanceof DOMException && e.name === "AbortError") return;
      // Preserve all already-loaded products and let user retry ONLY this failed batch!
      setLoadMoreError(
        e instanceof Error ? e.message : "Không thể tải thêm sản phẩm. Vui lòng thử lại.",
      );
    } finally {
      if (requestSeqRef.current === seq) {
        loadingMoreRef.current = false;
        setLoadingMore(false);
      }
    }
  }, [
    locationReady,
    status,
    hasMore,
    nextOffset,
    q,
    category,
    brand,
    effectiveLocationId,
    inStockOnly,
    featuredOnly,
    priceMin,
    priceMax,
    sortBy,
  ]);

  // Auto-load next batch cleanly when sentinel approaches viewport (only if no loadMoreError and not already loading)
  useEffect(() => {
    const el = sentinelRef.current;
    if (!el || status !== "ready" || !hasMore || loadMoreError) return;
    if (typeof IntersectionObserver === "undefined") return;

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          void loadMore();
        }
      },
      { rootMargin: "360px 0px" },
    );
    observer.observe(el);
    return () => {
      observer.disconnect();
    };
  }, [status, hasMore, loadMoreError, loadMore]);

  // Remember the loaded list and the place in it for Back and reload. This is a layout effect because its
  // cleanup runs while the list is still on screen: a moment later the next, shorter page has replaced it
  // and the browser has cut the scroll position down to that page's height.
  useLayoutEffect(() => {
    if (status !== "ready" || items.length === 0 || filterKey === "__waiting_loc__") return;
    if (!window.history.state?.[VISITED_STATE_KEY]) {
      window.history.replaceState({ ...window.history.state, [VISITED_STATE_KEY]: true }, "");
    }
    const save = () => {
      writeRestoreSnapshot({
        key: filterKey,
        ts: Date.now(),
        items,
        total,
        hasMore,
        nextOffset,
        categoryCounts,
        chainCategoryCounts,
        hasRealSales,
        hasRealReviews,
        scrollY: window.scrollY,
      });
    };
    window.addEventListener("pagehide", save);
    return () => {
      window.removeEventListener("pagehide", save);
      save();
    };
  }, [
    status,
    filterKey,
    items,
    total,
    hasMore,
    nextOffset,
    categoryCounts,
    chainCategoryCounts,
    hasRealSales,
    hasRealReviews,
  ]);

  const activeFilters: Array<{ label: string; onClear: () => void }> = [];
  if (q.trim()) activeFilters.push({ label: `Từ khóa: “${q.trim()}”`, onClear: () => updateParams({ q: null }) });
  if (category) activeFilters.push({ label: category, onClear: () => updateParams({ category: null }) });
  if (brand) activeFilters.push({ label: `Thương hiệu: ${brand}`, onClear: () => updateParams({ brand: null }) });
  if (scope === "chain") activeFilters.push({ label: "Phạm vi: Toàn chuỗi", onClear: () => updateParams({ scope: null }) });
  if (featuredOnly) activeFilters.push({ label: "Sản phẩm nổi bật", onClear: () => updateParams({ featured: null }) });
  if (inStockOnly) activeFilters.push({ label: "Chỉ hàng có sẵn", onClear: () => updateParams({ in_stock: null }) });
  if (priceMin || priceMax) {
    const label =
      priceMin && priceMax
        ? `${Number(priceMin).toLocaleString("vi-VN")}–${Number(priceMax).toLocaleString("vi-VN")} ₫`
        : priceMin
          ? `Từ ${Number(priceMin).toLocaleString("vi-VN")} ₫`
          : `Dưới ${Number(priceMax).toLocaleString("vi-VN")} ₫`;
    activeFilters.push({ label, onClear: () => updateParams({ price_min: null, price_max: null }) });
  }

  const selectedStoreName = stores.find((s) => s.location_id === selectedLocationId)?.location_name;

  // Sidebar categories strictly use Backend filtered counts when ready (falling back to global only before first load)
  const hasNarrowingFilter = Boolean(q.trim() || brand || featuredOnly || inStockOnly || priceMin || priceMax);
  const displayCategoryCounts = useMemo(() => {
    const base =
      categoryCounts.length > 0 || (status === "ready" && hasNarrowingFilter)
        ? categoryCounts
        : globalCategories;
    if (category && !base.some((c) => c.name === category)) {
      return [{ name: category, count: status === "ready" ? total : 0 }, ...base];
    }
    return base;
  }, [categoryCounts, globalCategories, status, hasNarrowingFilter, category, total]);

  const totalAcrossDisplayedCategories = useMemo(
    () => displayCategoryCounts.reduce((acc, c) => acc + c.count, 0),
    [displayCategoryCounts],
  );

  // Detect if branch scope has fewer listed SKUs than full chain catalog for the active view
  const chainCountForCurrentScope = useMemo(() => {
    if (scope === "chain" || chainCategoryCounts.length === 0) return null;
    if (category) {
      return chainCategoryCounts.find((c) => c.name === category)?.count ?? null;
    }
    return chainCategoryCounts.reduce((acc, c) => acc + c.count, 0);
  }, [scope, chainCategoryCounts, category]);

  const showChainScopeHint =
    status === "ready" &&
    scope !== "chain" &&
    chainCountForCurrentScope !== null &&
    chainCountForCurrentScope > total;

  const displayedCount = items.length;
  const remainingCount = Math.max(0, total - (startOffset + displayedCount));
  const nextLoadCount = Math.min(LOAD_MORE_STEP, remainingCount);
  const isInitialLoading = !locationReady || status === "loading";

  const gridClass =
    "grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4 min-[1360px]:grid-cols-5 sm:gap-3";

  const renderFilterBody = (mode: "desktop" | "draft") => {
    const curCat = mode === "draft" ? draftFilter.category : category;
    const curMin = mode === "draft" ? draftFilter.priceMin : priceMin;
    const curMax = mode === "draft" ? draftFilter.priceMax : priceMax;
    const curInStock = mode === "draft" ? draftFilter.inStockOnly : inStockOnly;
    const curFeatured = mode === "draft" ? draftFilter.featuredOnly : featuredOnly;
    const curPriceId = PRICE_RANGES.find((r) => r.min === curMin && r.max === curMax)?.id ?? "";

    return (
      <div className="space-y-4">
        <div>
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-xs font-bold uppercase tracking-wide text-[#3E5649]">Danh mục</h3>
            {hasNarrowingFilter && mode === "desktop" ? (
              <span className="rounded bg-[#E9F7EE] px-1.5 py-0.5 text-[10px] font-semibold text-[#15803D]">
                Theo bộ lọc
              </span>
            ) : null}
          </div>
          <div className="mt-2 space-y-0.5">
            <button
              type="button"
              onMouseEnter={() => mode === "desktop" && prefetchCategory("")}
              onFocus={() => mode === "desktop" && prefetchCategory("")}
              onClick={() =>
                mode === "draft"
                  ? setDraftFilter((prev) => ({ ...prev, category: "" }))
                  : updateParams({ category: null })
              }
              aria-current={!curCat ? "true" : undefined}
              className={`flex min-h-[36px] w-full items-center justify-between rounded-xl px-2.5 py-1.5 text-left text-xs font-medium transition ${
                !curCat ? "bg-[#E9F7EE] font-semibold text-[#15803D]" : "text-[#3E5649] hover:bg-[#F7FAF8]"
              }`}
            >
              <span>Tất cả danh mục</span>
              {totalAcrossDisplayedCategories > 0 ? (
                <span className="ml-2 text-[#5D7367] tabular-nums">{totalAcrossDisplayedCategories}</span>
              ) : null}
            </button>
            {displayCategoryCounts.length === 0 && status !== "error"
              ? Array.from({ length: CATEGORY_PLACEHOLDER_ROWS }).map((_, i) => (
                  <div key={i} aria-hidden="true" className="flex h-9 items-center px-2.5">
                    <span className="h-3 w-3/5 animate-pulse rounded bg-[#EEF5F0]" />
                  </div>
                ))
              : null}
            {displayCategoryCounts.map((cat) => (
              <button
                key={cat.name}
                type="button"
                onMouseEnter={() => mode === "desktop" && prefetchCategory(cat.name)}
                onFocus={() => mode === "desktop" && prefetchCategory(cat.name)}
                onClick={() =>
                  mode === "draft"
                    ? setDraftFilter((prev) => ({ ...prev, category: cat.name }))
                    : updateParams({ category: cat.name })
                }
                aria-current={curCat === cat.name ? "true" : undefined}
                className={`flex min-h-[36px] w-full items-center justify-between rounded-xl px-2.5 py-1.5 text-left text-xs font-medium transition ${
                  curCat === cat.name
                    ? "bg-[#E9F7EE] font-semibold text-[#15803D]"
                    : "text-[#3E5649] hover:bg-[#F7FAF8]"
                }`}
              >
                <span className="truncate">{cat.name}</span>
                <span className="ml-2 shrink-0 text-[#5D7367] tabular-nums">{cat.count}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="border-t border-[#E3EDE7] pt-3.5">
          <h3 className="text-xs font-bold uppercase tracking-wide text-[#3E5649]">Khoảng giá</h3>
          <div className="mt-2 space-y-0.5">
            {PRICE_RANGES.map((range) => (
              <button
                key={range.id || "all"}
                type="button"
                onClick={() =>
                  mode === "draft"
                    ? setDraftFilter((prev) => ({ ...prev, priceMin: range.min, priceMax: range.max }))
                    : updateParams({ price_min: range.min || null, price_max: range.max || null })
                }
                className={`flex min-h-[36px] w-full items-center rounded-xl px-2.5 py-1.5 text-left text-xs font-medium transition ${
                  curPriceId === range.id
                    ? "bg-[#E9F7EE] font-semibold text-[#15803D]"
                    : "text-[#3E5649] hover:bg-[#F7FAF8]"
                }`}
              >
                {range.label}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-2 border-t border-[#E3EDE7] pt-3.5">
          <h3 className="text-xs font-bold uppercase tracking-wide text-[#3E5649]">Tình trạng</h3>
          <label className="flex min-h-[34px] cursor-pointer items-center gap-2.5 text-xs text-[#3E5649]">
            <input
              type="checkbox"
              checked={curInStock}
              onChange={(e) =>
                mode === "draft"
                  ? setDraftFilter((prev) => ({ ...prev, inStockOnly: e.target.checked }))
                  : updateParams({ in_stock: e.target.checked ? "true" : null })
              }
              className="h-4 w-4 rounded border-[#C7DDD0] accent-[#15803D]"
            />
            Chỉ hiển thị sản phẩm còn sẵn
          </label>
          <label className="flex min-h-[34px] cursor-pointer items-center gap-2.5 text-xs text-[#3E5649]">
            <input
              type="checkbox"
              checked={curFeatured}
              onChange={(e) =>
                mode === "draft"
                  ? setDraftFilter((prev) => ({ ...prev, featuredOnly: e.target.checked }))
                  : updateParams({ featured: e.target.checked ? "true" : null })
              }
              className="h-4 w-4 rounded border-[#C7DDD0] accent-[#15803D]"
            />
            Chỉ sản phẩm nổi bật
          </label>
        </div>

        {mode === "desktop" && activeFilters.length > 0 ? (
          <button
            type="button"
            onClick={clearAllFilters}
            className="w-full rounded-xl border border-[#C7DDD0] bg-white px-3 py-2 text-xs font-semibold text-[#3E5649] transition hover:border-[#15803D] hover:text-[#15803D]"
          >
            Xóa tất cả bộ lọc
          </button>
        ) : null}
      </div>
    );
  };

  return (
    <div ref={resultsAnchorRef} className="space-y-4">
      {/* Breadcrumb */}
      <nav aria-label="Đường dẫn" className="flex flex-wrap items-center gap-1.5 text-xs text-[#5D7367]">
        <Link href="/" className="font-medium hover:text-[#15803D]">
          Trang chủ
        </Link>
        <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
        <Link href="/products" className={category || brand ? "font-medium hover:text-[#15803D]" : "font-semibold text-[#0E2419]"}>
          Sản phẩm
        </Link>
        {category ? (
          <>
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="font-semibold text-[#0E2419]">{category}</span>
          </>
        ) : null}
        {brand ? (
          <>
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="font-semibold text-[#0E2419]">Thương hiệu: {brand}</span>
          </>
        ) : null}
      </nav>

      {/* Title & Toolbar */}
      <div className="flex flex-col gap-3 rounded-2xl border border-[#E3EDE7] bg-white p-3.5 sm:flex-row sm:items-center sm:justify-between sm:p-4">
        <div className="min-w-0">
          <h1 className="truncate text-lg font-extrabold tracking-tight text-[#0E2419] sm:text-xl">
            {category
              ? category
              : brand
                ? `Thương hiệu ${brand}`
                : q.trim()
                  ? `Kết quả cho “${q.trim()}”`
                  : featuredOnly
                    ? "Sản phẩm nổi bật"
                    : "Tất cả sản phẩm"}
          </h1>
          <p className="mt-0.5 text-xs text-[#5D7367]" data-testid="catalog-count-summary">
            {isInitialLoading ? (
              <span>Đang tải danh sách sản phẩm…</span>
            ) : (
              <>
                Đã hiển thị{" "}
                <span className="font-semibold text-[#0E2419] tabular-nums">
                  {displayedCount}/{total}
                </span>{" "}
                sản phẩm
                {scope === "chain"
                  ? " · Danh mục toàn chuỗi"
                  : selectedStoreName
                    ? ` · Tồn kho theo ${selectedStoreName}`
                    : ""}
              </>
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={openMobileDrawer}
            className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[#C7DDD0] bg-white px-3 text-xs font-semibold text-[#0E2419] hover:border-[#15803D] lg:hidden"
          >
            <SlidersHorizontal className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
            Bộ lọc
            {activeFilters.length > 0 ? (
              <span className="rounded-full bg-[#15803D] px-1.5 py-0.5 text-[10px] text-white tabular-nums">
                {activeFilters.length}
              </span>
            ) : null}
          </button>

          <select
            aria-label="Số sản phẩm tải ban đầu"
            value={String(initialLimit)}
            onChange={(e) => updateParams({ limit: e.target.value === String(DEFAULT_INITIAL_LIMIT) ? null : e.target.value })}
            className="h-9 rounded-xl border border-[#C7DDD0] bg-white px-2.5 text-base font-medium text-[#0E2419] focus:border-[#15803D] focus:outline-none sm:text-xs"
          >
            {ALLOWED_LIMITS.map((n) => (
              <option key={n} value={String(n)}>
                Hiển thị: {n}
              </option>
            ))}
          </select>

          <select
            aria-label="Sắp xếp sản phẩm"
            value={sortBy}
            onChange={(e) => updateParams({ sort_by: e.target.value })}
            className="h-9 rounded-xl border border-[#C7DDD0] bg-white px-2.5 text-base font-medium text-[#0E2419] focus:border-[#15803D] focus:outline-none sm:text-xs"
          >
            <option value="featured">Sắp xếp: Nổi bật</option>
            <option value="newest">Mới cập nhật</option>
            <option value="price_asc">Giá tăng dần</option>
            <option value="price_desc">Giá giảm dần</option>
            <option value="name_asc">Tên A → Z</option>
            {hasRealSales ? <option value="best_selling">Bán chạy nhất</option> : null}
            {hasRealReviews ? <option value="top_rated">Đánh giá cao</option> : null}
          </select>

          <div className="inline-flex h-9 items-center rounded-xl border border-[#C7DDD0] bg-[#F7FAF8] p-0.5">
            <button
              type="button"
              aria-label="Hiển thị dạng lưới"
              aria-pressed={viewMode === "grid"}
              onClick={() => updateParams({ view: null }, { resetPage: false, replace: true })}
              className={`inline-flex h-7 w-7 items-center justify-center rounded-lg transition ${
                viewMode === "grid" ? "bg-white text-[#15803D] shadow-sm" : "text-[#5D7367]"
              }`}
            >
              <LayoutGrid className="h-4 w-4" aria-hidden="true" />
            </button>
            <button
              type="button"
              aria-label="Hiển thị dạng danh sách"
              aria-pressed={viewMode === "list"}
              onClick={() => updateParams({ view: "list" }, { resetPage: false, replace: true })}
              className={`inline-flex h-7 w-7 items-center justify-center rounded-lg transition ${
                viewMode === "list" ? "bg-white text-[#15803D] shadow-sm" : "text-[#5D7367]"
              }`}
            >
              <List className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>

      {/* Active filter chips */}
      {activeFilters.length > 0 ? (
        <div className="flex flex-wrap items-center gap-2">
          {activeFilters.map((f) => (
            <button
              key={f.label}
              type="button"
              onClick={f.onClear}
              className="inline-flex items-center gap-1.5 rounded-full border border-[#B7E4C7] bg-[#E9F7EE] px-3 py-1 text-xs font-medium text-[#15803D] transition hover:bg-[#DCFCE7]"
            >
              {f.label}
              <X className="h-3 w-3" aria-hidden="true" />
            </button>
          ))}
          <button
            type="button"
            onClick={clearAllFilters}
            className="text-xs font-semibold text-[#5D7367] hover:text-[#15803D] hover:underline"
          >
            Xóa bộ lọc
          </button>
        </div>
      ) : null}

      {/* Branch vs Chain Scope Clarification Banner (shown whenever branch lists fewer SKUs than full chain) */}
      {showChainScopeHint ? (
        <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-2xl border border-[#BFDBFE] bg-[#EFF6FF] px-4 py-3 text-xs text-[#1E3A8A]">
          <span className="inline-flex items-center gap-2 font-medium">
            <Globe className="h-4 w-4 shrink-0 text-[#1D4ED8]" aria-hidden="true" />
            {selectedStoreName ? `${selectedStoreName}` : "Cơ sở đang chọn"} hiện mở bán{" "}
            <strong className="tabular-nums">{total}</strong> /{" "}
            <strong className="tabular-nums">{chainCountForCurrentScope}</strong> sản phẩm toàn chuỗi
            {category ? ` trong danh mục “${category}”` : ""}.
          </span>
          <button
            type="button"
            onClick={() => updateParams({ scope: "chain" })}
            className="inline-flex h-8 items-center rounded-full bg-[#1D4ED8] px-3.5 text-xs font-bold text-white transition hover:bg-[#1E40AF]"
          >
            Xem đủ {chainCountForCurrentScope} sản phẩm toàn chuỗi
          </button>
        </div>
      ) : null}

      {/* Mobile horizontal category strip for instant category switching on phones */}
      {displayCategoryCounts.length > 0 ? (
        <div className="no-scrollbar flex gap-1.5 overflow-x-auto pb-0.5 lg:hidden" role="navigation" aria-label="Chuyển nhanh danh mục">
          <button
            type="button"
            onClick={() => updateParams({ category: null })}
            className={`shrink-0 whitespace-nowrap rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
              !category
                ? "border-[#15803D] bg-[#15803D] text-white"
                : "border-[#DCECE2] bg-white text-[#2E4638]"
            }`}
          >
            Tất cả ({totalAcrossDisplayedCategories})
          </button>
          {displayCategoryCounts.map((cat) => (
            <button
              key={cat.name}
              type="button"
              onClick={() => updateParams({ category: cat.name })}
              className={`shrink-0 whitespace-nowrap rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                category === cat.name
                  ? "border-[#15803D] bg-[#15803D] text-white"
                  : "border-[#DCECE2] bg-white text-[#2E4638]"
              }`}
            >
              {cat.name} ({cat.count})
            </button>
          ))}
        </div>
      ) : status !== "error" ? (
        <div aria-hidden="true" className="flex gap-1.5 overflow-hidden pb-0.5 lg:hidden">
          {[88, 112, 96, 120].map((w) => (
            <span key={w} style={{ width: w }} className="h-[30px] shrink-0 animate-pulse rounded-full bg-[#EEF5F0]" />
          ))}
        </div>
      ) : null}

      <div className="flex items-start gap-5">
        {/* Desktop filter sidebar — independently scrollable inside viewport height so it NEVER creates a blank void */}
        <aside className="hidden w-56 shrink-0 rounded-2xl border border-[#E3EDE7] bg-white p-3.5 lg:sticky lg:top-[128px] lg:block lg:max-h-[calc(100vh-144px)] lg:overflow-y-auto">
          {renderFilterBody("desktop")}
        </aside>

        {/* Product results */}
        <div className="min-w-0 flex-1 space-y-4">
          {status === "error" && error ? (
            <div
              role="alert"
              data-testid="catalog-error-banner"
              className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#FECACA] bg-[#FEF2F2] p-5 text-sm text-[#B91C1C]"
            >
              <div className="flex items-start gap-2.5">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <div>
                  <p className="font-semibold">Không thể tải danh sách sản phẩm</p>
                  <p className="mt-0.5 text-xs">{error}</p>
                </div>
              </div>
              <button
                type="button"
                data-testid="catalog-retry-btn"
                onClick={() => setRetryTick((t) => t + 1)}
                className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[#FCA5A5] bg-white px-3.5 text-xs font-bold text-[#B91C1C] transition hover:bg-red-50"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                Thử lại
              </button>
            </div>
          ) : isInitialLoading ? (
            <div
              data-testid="catalog-loading-skeleton"
              aria-label="Đang tải danh sách sản phẩm"
              className={viewMode === "list" ? "space-y-3" : gridClass}
            >
              {Array.from({ length: viewMode === "list" ? 6 : 15 }).map((_, i) => (
                <div key={i} className="rounded-2xl border border-[#E3EDE7] bg-white p-2.5">
                  <div className="aspect-[5/4] animate-pulse rounded-xl bg-[#EEF5F0]" />
                  <div className="mt-2.5 h-3.5 w-4/5 animate-pulse rounded bg-[#DCECE2]" />
                  <div className="mt-1.5 h-4 w-1/2 animate-pulse rounded bg-[#DCECE2]" />
                  <div className="mt-2.5 h-9 w-full animate-pulse rounded-xl bg-[#EEF5F0]" />
                </div>
              ))}
            </div>
          ) : items.length === 0 ? (
            <div
              data-testid="catalog-empty-state"
              className="rounded-2xl border border-[#E3EDE7] bg-white p-12 text-center"
            >
              <PackageSearch className="mx-auto h-9 w-9 text-[#8BA396]" aria-hidden="true" />
              <p className="mt-3 text-sm font-semibold text-[#0E2419]">Không tìm thấy sản phẩm phù hợp</p>
              <p className="mt-1 text-xs text-[#5D7367]">
                Thử bỏ bớt bộ lọc, đổi chi nhánh hoặc tìm với từ khóa không dấu ngắn gọn hơn.
              </p>
              <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
                {showChainScopeHint ? (
                  <button
                    type="button"
                    onClick={() => updateParams({ scope: "chain" })}
                    className="inline-flex min-h-[40px] items-center rounded-full border border-[#15803D] bg-white px-5 text-xs font-bold text-[#15803D] hover:bg-[#E9F7EE]"
                  >
                    Xem danh mục toàn chuỗi
                  </button>
                ) : null}
                {activeFilters.length > 0 ? (
                  <button
                    type="button"
                    onClick={clearAllFilters}
                    className="inline-flex min-h-[40px] items-center rounded-full bg-[#15803D] px-5 text-xs font-bold text-white hover:bg-[#126B32]"
                  >
                    Xem toàn bộ sản phẩm
                  </button>
                ) : null}
              </div>
            </div>
          ) : (
            <>
              {startPage > 1 ? (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#DCECE2] bg-[#F7FAF8] px-3.5 py-2 text-xs text-[#3E5649]">
                  <span>
                    Đang xem từ vị trí <strong className="tabular-nums">{startOffset + 1}</strong> (Trang{" "}
                    <strong className="tabular-nums">{startPage}</strong>).
                  </span>
                  <button
                    type="button"
                    onClick={() => updateParams({ page: null })}
                    className="font-bold text-[#15803D] hover:underline"
                  >
                    Về từ đầu danh sách
                  </button>
                </div>
              ) : null}

              {viewMode === "list" ? (
                <RevealGrid
                  revealKey={filterKey}
                  memoryRef={shelfMemoryRef}
                  className="space-y-2.5"
                  data-testid="catalog-results-list"
                >
                  {items.map((p) => (
                    <ProductCard key={p.product_id} product={p} variant="list" />
                  ))}
                </RevealGrid>
              ) : (
                <RevealGrid
                  revealKey={filterKey}
                  memoryRef={shelfMemoryRef}
                  className={gridClass}
                  data-testid="catalog-results-grid"
                >
                  {items.map((p) => (
                    <ProductCard key={p.product_id} product={p} variant="grid" />
                  ))}
                </RevealGrid>
              )}

              {/* Bottom Skeleton when loading next incremental batch */}
              {loadingMore ? (
                <div
                  data-testid="catalog-load-more-skeleton"
                  aria-label="Đang tải thêm sản phẩm"
                  className={`sf-below-list ${viewMode === "list" ? "space-y-2.5" : gridClass}`}
                >
                  {Array.from({ length: viewMode === "list" ? 3 : 5 }).map((_, i) => (
                    <div key={`more-${i}`} className="rounded-2xl border border-[#E3EDE7] bg-white p-2.5">
                      <div className="aspect-[5/4] animate-pulse rounded-xl bg-[#EEF5F0]" />
                      <div className="mt-2.5 h-3.5 w-4/5 animate-pulse rounded bg-[#DCECE2]" />
                      <div className="mt-1.5 h-4 w-1/2 animate-pulse rounded bg-[#DCECE2]" />
                      <div className="mt-2.5 h-9 w-full animate-pulse rounded-xl bg-[#EEF5F0]" />
                    </div>
                  ))}
                </div>
              ) : null}

              {/* Load-More Error (preserves all already-loaded products and retries ONLY the failed batch) */}
              {loadMoreError ? (
                <div
                  role="alert"
                  data-testid="catalog-load-more-error"
                  className="sf-below-list flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#B91C1C]"
                >
                  <span className="inline-flex items-center gap-2 font-medium">
                    <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
                    {loadMoreError}
                  </span>
                  <button
                    type="button"
                    data-testid="catalog-load-more-retry"
                    onClick={() => void loadMore()}
                    className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[#FCA5A5] bg-white px-3 font-bold text-[#B91C1C] hover:bg-red-50"
                  >
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                    Thử lại tải thêm
                  </button>
                </div>
              ) : null}

              {/* Sentinel for automatic incremental load on scroll + explicit fallback button */}
              <div ref={sentinelRef} className="sf-below-list flex flex-col items-center justify-center gap-2.5 pt-2">
                <p className="text-xs font-medium text-[#5D7367] tabular-nums" data-testid="catalog-progress-text">
                  Đã hiển thị <strong className="text-[#0E2419]">{displayedCount}</strong> /{" "}
                  <strong className="text-[#0E2419]">{total}</strong> sản phẩm
                </p>

                {hasMore ? (
                  <button
                    type="button"
                    disabled={loadingMore}
                    data-testid="catalog-load-more-btn"
                    onClick={() => void loadMore()}
                    className="inline-flex min-h-[42px] items-center gap-2 rounded-full border border-[#15803D] bg-white px-6 text-xs font-bold text-[#15803D] shadow-2xs transition hover:bg-[#E9F7EE] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] disabled:opacity-60"
                  >
                    {loadingMore ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        <span>Đang tải thêm sản phẩm…</span>
                      </>
                    ) : (
                      <>
                        <span>
                          Xem thêm sản phẩm
                          {nextLoadCount > 0 ? ` (+${nextLoadCount} · còn ${remainingCount})` : ""}
                        </span>
                        <ChevronDown className="h-4 w-4" aria-hidden="true" />
                      </>
                    )}
                  </button>
                ) : (
                  <p
                    data-testid="catalog-all-loaded"
                    className="inline-flex items-center gap-1.5 rounded-full border border-[#DCECE2] bg-[#F7FAF8] px-4 py-1.5 text-xs font-semibold text-[#3E5649] tabular-nums"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                    Đã hiển thị đầy đủ {displayedCount}/{total} sản phẩm
                  </p>
                )}
              </div>
            </>
          )}
        </div>
      </div>

      {/* Mobile Bottom-Sheet Filters */}
      {drawerOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-end lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Bộ lọc sản phẩm"
        >
          <div className="fixed inset-0 bg-[#0E2419]/45" onClick={() => setDrawerOpen(false)} />
          <div className="relative flex max-h-[85vh] w-full flex-col rounded-t-3xl bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-[#E3EDE7] px-5 py-3.5">
              <h2 className="text-sm font-extrabold text-[#0E2419]">Bộ lọc sản phẩm</h2>
              <button
                type="button"
                aria-label="Đóng bộ lọc"
                onClick={() => setDrawerOpen(false)}
                className="flex h-9 w-9 items-center justify-center rounded-full text-[#3E5649] hover:bg-[#EFF8F2]"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto px-5 py-4">{renderFilterBody("draft")}</div>
            <div className="flex items-center gap-2.5 border-t border-[#E3EDE7] bg-white px-5 pb-[max(1rem,env(safe-area-inset-bottom))] pt-3">
              <button
                type="button"
                onClick={() => {
                  clearAllFilters();
                  setDrawerOpen(false);
                }}
                className="inline-flex min-h-[44px] flex-1 items-center justify-center rounded-xl border border-[#C7DDD0] bg-white px-4 text-xs font-bold text-[#3E5649]"
              >
                Xóa lọc
              </button>
              <button
                type="button"
                onClick={() => {
                  updateParams({
                    category: draftFilter.category || null,
                    price_min: draftFilter.priceMin || null,
                    price_max: draftFilter.priceMax || null,
                    in_stock: draftFilter.inStockOnly ? "true" : null,
                    featured: draftFilter.featuredOnly ? "true" : null,
                  });
                  setDrawerOpen(false);
                }}
                className="inline-flex min-h-[44px] flex-[2] items-center justify-center rounded-xl bg-[#15803D] px-4 text-xs font-bold text-white hover:bg-[#126B32]"
              >
                Áp dụng bộ lọc
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

export default function ProductsPage() {
  return (
    <Suspense
      fallback={
        <div className="grid min-h-screen grid-cols-2 content-start gap-2.5 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 sm:gap-3">
          {Array.from({ length: 10 }).map((_, i) => (
            <div key={i} className="rounded-2xl border border-[#E3EDE7] bg-white p-2.5">
              <div className="aspect-[5/4] animate-pulse rounded-xl bg-[#EEF5F0]" />
              <div className="mt-2.5 h-3.5 w-4/5 animate-pulse rounded bg-[#DCECE2]" />
              <div className="mt-2 h-9 w-full animate-pulse rounded-xl bg-[#EEF5F0]" />
            </div>
          ))}
        </div>
      }
    >
      <ProductsCatalogContent />
    </Suspense>
  );
}
