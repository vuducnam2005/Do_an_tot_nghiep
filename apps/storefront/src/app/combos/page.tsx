"use client";

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ChevronRight,
  Home,
  MapPin,
  PackagePlus,
  RefreshCw,
  Search,
  ShoppingBag,
  SlidersHorizontal,
  Sparkles,
  X,
} from "lucide-react";
import {
  sfFetch,
  type BundleGroupCode,
  type PublicBundlesResponse,
  type PublicShoppableBundle,
} from "@/lib/api";
import { RevealGrid, type ShelfMemory } from "@/components/reveal-grid";
import { FlowingSilkRibbonCanvas } from "@/components/flowing-silk-ribbon-canvas";
import { InteractiveComboCard } from "@/components/shoppable-bundles-shelf";
import { useStorefront } from "@/components/storefront-provider";

type GroupFilterKey = "ALL" | BundleGroupCode;

const GROUP_ORDER: ReadonlyArray<{ code: BundleGroupCode; label: string }> = [
  { code: "MEAL_COOKING", label: "Bữa ăn & Nấu nướng" },
  { code: "BREAKFAST_DRINK", label: "Bữa sáng & Đồ uống" },
  { code: "PERSONAL_CARE", label: "Chăm sóc Cá nhân" },
  { code: "HOME_CARE", label: "Nhà cửa & Bếp sạch" },
  { code: "FAMILY_BABY_PET", label: "Gia đình & Bé yêu" },
];

function normalizeSearchVi(raw: string): string {
  return raw
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/gi, "d")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

export default function CombosHubPage() {
  const {
    selectedLocationId,
    selectedStore,
    locationReady,
    catalogLiveTick,
    voucherRefreshTick,
  } = useStorefront();

  const [bundles, setBundles] = useState<PublicShoppableBundle[]>([]);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState(0);
  const [searchQuery, setSearchQuery] = useState("");
  const [activeGroup, setActiveGroup] = useState<GroupFilterKey>("ALL");
  const [highlightedCode, setHighlightedCode] = useState<string | null>(null);
  /** The grid is taken down while a new list loads, so the page remembers what it last showed. */
  const shelfMemoryRef = useRef<ShelfMemory | null>(null);

  const tabBarRef = useRef<HTMLDivElement | null>(null);
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const [sliderStyle, setSliderStyle] = useState<{ left: number; width: number; ready: boolean }>({
    left: 0,
    width: 0,
    ready: false,
  });

  const reqKey = locationReady
    ? `${selectedLocationId || "__default__"}:${retryTick}`
    : "__waiting__";
  const loading = !locationReady || loadedKey !== reqKey;

  useEffect(() => {
    if (!locationReady) return;
    let active = true;
    const ctrl = new AbortController();
    const qs = selectedLocationId ? `?location_id=${encodeURIComponent(selectedLocationId)}` : "";

    sfFetch<PublicBundlesResponse>(`bundles${qs}`, { signal: ctrl.signal })
      .then((res) => {
        if (!active || ctrl.signal.aborted) return;
        setError(null);
        setBundles(res.bundles ?? []);
      })
      .catch((e) => {
        if (!active || ctrl.signal.aborted) return;
        if (loadedKey !== reqKey) {
          setError(e instanceof Error ? e.message : "Không thể tải danh sách Combo lúc này.");
        }
      })
      .finally(() => {
        if (active && !ctrl.signal.aborted) setLoadedKey(reqKey);
      });

    return () => {
      active = false;
      ctrl.abort();
    };
  }, [
    locationReady,
    selectedLocationId,
    reqKey,
    loadedKey,
    catalogLiveTick,
    voucherRefreshTick,
  ]);

  // Smooth scroll + brief highlight if navigated to /combos#<bundle_code> (e.g. from Product Detail)
  useEffect(() => {
    if (loading || bundles.length === 0 || typeof window === "undefined") return;
    const rawHash = window.location.hash.replace(/^#/, "").trim();
    if (!rawHash) return;
    const targetCode = decodeURIComponent(rawHash);
    if (!bundles.some((b) => b.bundle_code === targetCode)) return;
    const scrollTimer = window.setTimeout(() => {
      setActiveGroup("ALL");
      setHighlightedCode(targetCode);
      const el = document.getElementById(targetCode);
      el?.scrollIntoView({ behavior: "smooth", block: "center" });
    }, 60);
    const clearTimer = window.setTimeout(() => {
      setHighlightedCode((cur) => (cur === targetCode ? null : cur));
    }, 3200);
    return () => {
      window.clearTimeout(scrollTimer);
      window.clearTimeout(clearTimer);
    };
  }, [loading, bundles]);

  const availableTabs = useMemo(() => {
    const counts = new Map<BundleGroupCode, number>();
    for (const b of bundles) {
      const g: BundleGroupCode = b.group_code ?? "MEAL_COOKING";
      counts.set(g, (counts.get(g) ?? 0) + 1);
    }
    const list: Array<{ key: GroupFilterKey; label: string; count: number }> = [
      { key: "ALL", label: "Tất cả Combo", count: bundles.length },
    ];
    for (const g of GROUP_ORDER) {
      const c = counts.get(g.code) ?? 0;
      if (c > 0) {
        list.push({ key: g.code, label: g.label, count: c });
      }
    }
    return list;
  }, [bundles]);

  const effectiveGroup: GroupFilterKey =
    activeGroup === "ALL" || availableTabs.some((t) => t.key === activeGroup)
      ? activeGroup
      : "ALL";

  const measureSlider = useCallback(() => {
    const btn = tabRefs.current[effectiveGroup];
    if (!btn) {
      setSliderStyle((prev) => ({ ...prev, ready: false }));
      return;
    }
    setSliderStyle({
      left: btn.offsetLeft,
      width: btn.offsetWidth,
      ready: true,
    });
  }, [effectiveGroup]);

  useLayoutEffect(() => {
    measureSlider();
  }, [measureSlider, availableTabs.length]);

  useEffect(() => {
    const onResize = () => measureSlider();
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, [measureSlider]);

  const filteredBundles = useMemo(() => {
    const normQ = normalizeSearchVi(searchQuery);
    return bundles.filter((b) => {
      const g: BundleGroupCode = b.group_code ?? "MEAL_COOKING";
      if (effectiveGroup !== "ALL" && g !== effectiveGroup) return false;
      if (!normQ) return true;
      const haystack = normalizeSearchVi(
        [
          b.title,
          b.subtitle,
          b.tag_vi,
          b.group_label_vi ?? "",
          ...b.items.flatMap((it) => [it.role_label_vi, it.card.product_name, it.card.category ?? ""]),
        ].join(" "),
      );
      return haystack.includes(normQ);
    });
  }, [bundles, effectiveGroup, searchQuery]);

  const hasActiveFilters = searchQuery.trim().length > 0 || effectiveGroup !== "ALL";

  return (
    <div data-testid="sf-combos-hub-page" className="space-y-6">
      {/* Breadcrumb */}
      <nav aria-label="Đường dẫn" className="flex items-center gap-1.5 text-xs text-[#5D7367] dark:text-[#9BB5A6]">
        <Link href="/" className="inline-flex items-center gap-1 hover:text-[#15803D]">
          <Home className="h-3.5 w-3.5" aria-hidden="true" />
          Trang chủ
        </Link>
        <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
        <span className="font-semibold text-[#0E2419] dark:text-[#ECFDF5]">Combo mua theo bộ</span>
      </nav>

      {/* Combo Boutique Hero Stage — Compact on Mobile so Combo cards appear above the fold */}
      <section className="relative overflow-hidden rounded-2xl border border-[#22643E]/45 bg-gradient-to-br from-[#072316] via-[#0B3521] to-[#0E4429] p-4 shadow-[0_22px_52px_-16px_rgba(7,35,22,0.5)] sm:rounded-3xl sm:p-7">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-[#F5C451]/18 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 left-1/4 h-64 w-64 rounded-full bg-[#10B981]/20 blur-3xl"
        />
        <FlowingSilkRibbonCanvas
          variant="emerald-dark"
          className="z-[1]"
          testId="sf-combos-hero-silk-canvas"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-[2] rounded-2xl ring-1 ring-inset ring-[#F5C451]/25 sm:rounded-3xl"
        />

        <div className="relative z-10 min-w-0 max-w-3xl space-y-2 sm:space-y-3">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#F5C451]/55 bg-white/12 px-2.5 py-0.5 text-[10.5px] font-bold tracking-[0.04em] text-[#FEF08A] sm:px-3 sm:py-1 sm:text-[11px]">
            <Sparkles className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            MUA SẮM THEO BỘ SẢN PHẨM LIÊN QUAN
          </span>
          <h1 className="text-xl font-extrabold leading-snug tracking-tight text-balance text-white drop-shadow-[0_2px_12px_rgba(0,0,0,0.35)] sm:text-3xl">
            Combo Sản Phẩm Liên Quan — Mua Trọn Bộ 1 Chạm
          </h1>
          <p className="hidden text-xs leading-relaxed text-[#DCFCE7]/92 sm:block sm:text-sm">
            Mỗi bộ sản phẩm được ghép sẵn theo đúng nhu cầu sử dụng thực tế và tồn kho tại chi nhánh của bạn. Tự do bỏ tích món đã có ở nhà, chỉnh số lượng từng món hoặc mua trọn bộ ngay.
          </p>

          {/* 3 Frosted Glass Stat Pills */}
          <div className="flex flex-wrap items-center gap-1.5 pt-0.5 sm:gap-2 sm:pt-1">
            <span
              data-testid="sf-combos-stat-count"
              className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border border-[#86EFAC]/45 bg-[#15803D]/45 px-2.5 py-1 text-[11px] font-bold text-[#ECFDF5] tabular-nums sm:px-3 sm:text-xs"
            >
              <PackagePlus className="h-3.5 w-3.5 text-[#86EFAC]" aria-hidden="true" />
              {loading ? "Đang tải…" : `${bundles.length} bộ Combo`}
            </span>
            <span
              data-testid="sf-combos-stat-branch"
              className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border border-white/25 bg-white/10 px-2.5 py-1 text-[11px] font-bold text-white/95 sm:px-3 sm:text-xs"
            >
              <MapPin className="h-3.5 w-3.5 text-[#F5C451]" aria-hidden="true" />
              {selectedStore ? selectedStore.location_name : "Đang chọn chi nhánh"}
            </span>
            <span className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border border-[#F5C451]/50 bg-[#F5C451]/18 px-2.5 py-1 text-[11px] font-bold text-[#FEF9C3] sm:px-3 sm:text-xs">
              <SlidersHorizontal className="h-3.5 w-3.5 text-[#F5C451]" aria-hidden="true" />
              Tùy chọn từng món
            </span>
          </div>
        </div>
      </section>

      {/* Instant Search Bar + Sliding Pill Group Tabs */}
      <div className="space-y-3 rounded-2xl border border-[#DCECE2] bg-white p-3.5 shadow-[0_6px_20px_-14px_rgba(14,36,25,0.14)] dark:border-[#243B2E] dark:bg-[#121D17] sm:p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          {/* Instant Search Input */}
          <div className="relative w-full lg:max-w-md">
            <Search
              className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5D7367]"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              data-testid="sf-combos-search-input"
              placeholder='Tìm nhanh: "lẩu", "sữa tươi", "gia dụng"…'
              className="h-10 w-full rounded-xl border border-[#CBEAD6] bg-[#FAFDFB] pl-10 pr-9 text-base font-medium text-[#0E2419] placeholder:text-xs placeholder:text-[#6C8276] focus:border-[#15803D] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#15803D]/20 sm:text-xs dark:border-[#2A4537] dark:bg-[#16251D] dark:text-[#ECFDF5] dark:placeholder:text-[#84A392]"
            />
            {searchQuery ? (
              <button
                type="button"
                aria-label="Xóa từ khóa tìm kiếm"
                data-testid="sf-combos-search-clear"
                onClick={() => setSearchQuery("")}
                className="absolute right-2.5 top-1/2 flex h-6 w-6 -translate-y-1/2 items-center justify-center rounded-full text-[#5D7367] hover:bg-[#E9F7EE] hover:text-[#0B5329]"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            ) : null}
          </div>

          <p className="text-xs font-medium text-[#5D7367] tabular-nums dark:text-[#9BB5A6]">
            Hiển thị{" "}
            <strong className="font-extrabold text-[#0B5329] dark:text-[#86EFAC]">
              {filteredBundles.length}
            </strong>{" "}
            / {bundles.length} bộ Combo khả dụng
          </p>
        </div>

        {/* Sliding Pill Group Filter Tabs */}
        <div
          ref={tabBarRef}
          role="tablist"
          aria-label="Lọc Combo theo nhóm chủ đề"
          data-testid="sf-combos-group-tabs"
          className="no-scrollbar relative flex items-center gap-1.5 overflow-x-auto rounded-2xl bg-[#F2F8F4] p-1.5 dark:bg-[#0E1813]"
        >
          {sliderStyle.ready ? (
            <span
              aria-hidden="true"
              className="pointer-events-none absolute bottom-1.5 top-1.5 rounded-xl bg-[#15803D] shadow-[0_8px_20px_-10px_rgba(21,128,61,0.75)] transition-all duration-300 ease-out"
              style={{
                left: `${sliderStyle.left}px`,
                width: `${sliderStyle.width}px`,
              }}
            />
          ) : null}

          {availableTabs.map((tab) => {
            const selected = effectiveGroup === tab.key;
            return (
              <button
                key={tab.key}
                ref={(el) => {
                  tabRefs.current[tab.key] = el;
                }}
                type="button"
                role="tab"
                aria-selected={selected}
                data-testid={`sf-combos-tab-${tab.key}`}
                onClick={() => setActiveGroup(tab.key)}
                className={`relative z-10 inline-flex min-h-[38px] shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl px-3.5 text-xs font-bold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] ${
                  selected
                    ? "text-white"
                    : "text-[#2E4638] hover:text-[#15803D] dark:text-[#B9D1C3] dark:hover:text-[#86EFAC]"
                }`}
              >
                <span>{tab.label}</span>
                <span
                  className={`inline-flex min-w-[20px] items-center justify-center rounded-full px-1.5 py-0.5 text-[10.5px] font-extrabold tabular-nums transition-colors ${
                    selected
                      ? "bg-white/20 text-white"
                      : "bg-white text-[#3E5649] dark:bg-[#192A21] dark:text-[#A3C2B0]"
                  }`}
                >
                  {tab.count}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Main Content States: Error -> Loading -> Empty -> Grid */}
      {error ? (
        <div
          data-testid="sf-combos-error"
          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#FECACA] bg-[#FEF2F2] p-5 text-sm text-[#B91C1C]"
        >
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-bold">Không thể tải danh sách Combo</p>
              <p className="mt-0.5 text-xs">{error}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setRetryTick((t) => t + 1)}
            className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[#FCA5A5] bg-white px-3 text-xs font-semibold text-[#B91C1C] hover:bg-red-50"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Thử tải lại
          </button>
        </div>
      ) : loading ? (
        <div
          data-testid="sf-combos-loading"
          className="grid gap-5 md:grid-cols-2 xl:grid-cols-3"
        >
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <div
              key={i}
              className="flex h-[470px] flex-col overflow-hidden rounded-2xl border border-[#E3EDE7] bg-white dark:border-[#24382E] dark:bg-[#121D17]"
            >
              <div className="h-[112px] animate-pulse bg-[#EEF6F0] dark:bg-[#16271E]" />
              <div className="flex-1 space-y-3 p-4">
                {[0, 1, 2, 3].map((row) => (
                  <div key={row} className="flex items-center gap-3">
                    <div className="h-5 w-5 animate-pulse rounded-md bg-[#E3EDE7]" />
                    <div className="h-[52px] w-[52px] animate-pulse rounded-xl bg-[#EEF5F0]" />
                    <div className="flex-1 space-y-1.5">
                      <div className="h-2.5 w-20 animate-pulse rounded bg-[#DCECE2]" />
                      <div className="h-3.5 w-4/5 animate-pulse rounded bg-[#EEF5F0]" />
                    </div>
                  </div>
                ))}
              </div>
              <div className="h-[84px] animate-pulse border-t border-[#EEF5F0] bg-[#FAFDFB] p-4" />
            </div>
          ))}
        </div>
      ) : filteredBundles.length === 0 ? (
        <div
          data-testid="sf-combos-empty"
          className="flex flex-col items-center justify-center rounded-3xl border border-dashed border-[#CBEAD6] bg-white px-6 py-12 text-center dark:border-[#243B2E] dark:bg-[#121E17]"
        >
          <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-[#EEF8F1] text-[#15803D] dark:bg-[#163022] dark:text-[#6EE7B7]">
            <PackagePlus className="h-7 w-7" aria-hidden="true" />
          </span>
          <p className="mt-3 text-sm font-extrabold text-[#0E2419] dark:text-[#ECFDF5]">
            {hasActiveFilters
              ? "Không tìm thấy bộ Combo phù hợp từ khóa hoặc chủ đề đã chọn"
              : "Chi nhánh hiện tạm chưa đủ sản phẩm để ghép bộ Combo"}
          </p>
          <p className="mt-1 max-w-md text-xs text-[#5D7367] dark:text-[#9BB5A6]">
            {hasActiveFilters
              ? "Thử xóa bộ lọc tìm kiếm hoặc chuyển sang thẻ Tất cả Combo để khám phá đủ các bộ sản phẩm liên quan."
              : "Bạn có thể chọn chi nhánh khác trên thanh đầu trang hoặc xem toàn bộ danh mục sản phẩm đang mở bán."}
          </p>
          <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
            {hasActiveFilters ? (
              <button
                type="button"
                data-testid="sf-combos-reset-filters"
                onClick={() => {
                  setSearchQuery("");
                  setActiveGroup("ALL");
                }}
                className="inline-flex min-h-[40px] items-center gap-1.5 rounded-full bg-[#15803D] px-5 text-xs font-bold text-white shadow-xs transition hover:bg-[#126B32]"
              >
                Xóa bộ lọc tìm kiếm
              </button>
            ) : null}
            <Link
              href="/products"
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-full border border-[#CBEAD6] bg-white px-5 text-xs font-bold text-[#0B5329] transition hover:bg-[#E9F7EE] dark:border-[#2E4D3B] dark:bg-[#15251D] dark:text-[#A7F3D0]"
            >
              <ShoppingBag className="h-3.5 w-3.5" aria-hidden="true" />
              Xem toàn bộ sản phẩm
            </Link>
          </div>
        </div>
      ) : (
        <RevealGrid
          revealKey={`${effectiveGroup}|${searchQuery.trim()}|${selectedLocationId}`}
          memoryRef={shelfMemoryRef}
          data-testid="sf-combos-grid"
          className="grid gap-5 md:grid-cols-2 xl:grid-cols-3"
        >
          {filteredBundles.map((bundle) => (
            <InteractiveComboCard
              key={bundle.bundle_code}
              bundle={bundle}
              highlighted={highlightedCode === bundle.bundle_code}
            />
          ))}
        </RevealGrid>
      )}
    </div>
  );
}
