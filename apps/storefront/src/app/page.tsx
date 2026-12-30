"use client";

import { Fragment, useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  Clock,
  Headphones,
  MapPin,
  RefreshCw,
  ShieldCheck,
  ShoppingBasket,
  Truck,
} from "lucide-react";
import {
  buildCategoryUrl,
  formatVnd,
  sfFetch,
  storefrontCmsMediaUrl,
  type HomepageFeedResponse,
  type PromoBannerItem,
} from "@/lib/api";
import { getCategoryVisual } from "@/components/category-illustrations";
import { BrandLogoBadge } from "@/components/brand-logos";
import { ExpiryDealsShelf } from "@/components/expiry-deals-shelf";
import { HomeExploreCatalog } from "@/components/home-explore-catalog";
import { HomePromoBand } from "@/components/home-promo-band";
import { HomePromoSpotlightDuo } from "@/components/home-promo-spotlight-duo";
import { Tet2027SeasonBanner } from "@/components/tet-2027-season-banner";
import { Tet3DFlipCountdown } from "@/components/tet-3d-flip-countdown";
import { TET_CATEGORY_NAME, TetFestiveShowcaseBanner } from "@/components/tet-festive-showcase-banner";
import { ProductCard } from "@/components/product-card";
import { RecentlyViewedShelf } from "@/components/recently-viewed-shelf";
import { RevealGrid } from "@/components/reveal-grid";
import { ScrollReveal } from "@/components/scroll-reveal";
import { VoucherWallet } from "@/components/voucher-wallet";
import { useStorefront } from "@/components/storefront-provider";
import { useMinuteClock } from "@/components/use-minute-clock";
import { estimatePickupReady } from "@/lib/pickup-time";

const DEFAULT_PROMO_BANNERS: PromoBannerItem[] = [
  {
    id: "tet-sub-1",
    title: "Hộp & Giỏ Quà Biếu Tết\nSang Trọng Đón Xuân",
    subtitle: "Hộp quà Hoàng Gia, giỏ mây 8 món, bánh quy bơ và trà sen cao cấp.",
    cta_label: "Chọn quà biếu",
    cta_href: buildCategoryUrl(TET_CATEGORY_NAME),
    tone: "amber",
    image_url: "/images/banners/promo-tet-gifts.webp",
  },
  {
    id: "tet-sub-2",
    title: "Mâm Cỗ Đoàn Viên\nBánh Chưng · Giò · Kiệu",
    subtitle: "Bánh chưng gấc, bánh tét, giò lụa Ước Lễ, lạp xưởng và củ kiệu Huế.",
    cta_label: "Sắm mâm cỗ",
    cta_href: `/products?category=${encodeURIComponent(TET_CATEGORY_NAME)}&q=${encodeURIComponent("Bánh")}`,
    tone: "sage",
    image_url: "/images/banners/promo-tet-feast.webp",
  },
  {
    id: "tet-sub-3",
    title: "Khay Mứt, Hạt & Trà Sen\nĐón Khách Đầu Năm",
    subtitle: "Mứt bát vị, hạt điều rang củi, hạt dưa đỏ, trà sen và bao lì xì ép kim.",
    cta_label: "Xem đồ tiếp khách",
    cta_href: `/products?category=${encodeURIComponent(TET_CATEGORY_NAME)}&q=${encodeURIComponent("Mứt")}`,
    tone: "mint",
    image_url: "/images/banners/promo-tet-tea-jam.webp",
  },
];

const DEFAULT_SECTION_ORDER = [
  "seasonal",
  "service_strip",
  "tet_showcase",
  "vouchers",
  "expiry_deals",
  "categories",
  "promo_spotlight",
  "promo_banners",
  "highlights",
  "recently_viewed",
  "promotions",
  "shelves",
  "explore_all",
  "brands",
  "branches",
];

function sanitizePromoHref(raw: string | undefined, fallback: string): string {
  if (!raw || typeof raw !== "string") return fallback;
  const s = raw.trim();
  if (!s.startsWith("/") || s.startsWith("//") || s.includes("\\") || s.includes("..")) return fallback;
  return s;
}

function getPromoToneStyle(tone: PromoBannerItem["tone"], imageUrl?: string) {
  if (imageUrl?.includes("promo-tet-tea-jam")) {
    return {
      card: "border-[#FECDD3] bg-[#FFF1F2] dark:border-[#9F1239]/55 dark:bg-[#230E14]",
      title: "text-[#881337] dark:text-[#FFE4E6]",
      subtitle: "text-[#9F1239] dark:text-[#FECDD3]",
      btn: "bg-[#C8102E] hover:bg-[#A50D25] text-white dark:bg-[#E11D48] dark:hover:bg-[#F43F5E]",
      fade: "from-[#FFF1F2] via-[#FFF1F2]/92 via-58% to-transparent dark:from-[#230E14] dark:via-[#230E14]/92 dark:via-58%",
      charmLabel: "Lộc",
      charmBg: "bg-gradient-to-br from-[#DC2626] to-[#991B1B] text-[#FEF08A] border-[#FDE68A]/70",
    };
  }
  if (tone === "amber") {
    return {
      card: "border-[#FDE68A] bg-[#FEF6DB] dark:border-[#92400E]/60 dark:bg-[#1E160B]",
      title: "text-[#78350F] dark:text-[#FEF3C7]",
      subtitle: "text-[#92400E] dark:text-[#FDE68A]",
      btn: "bg-[#B45309] hover:bg-[#92400E] text-white dark:bg-[#D97706] dark:hover:bg-[#F59E0B]",
      fade: "from-[#FEF6DB] via-[#FEF6DB]/92 via-58% to-transparent dark:from-[#1B140A] dark:via-[#1B140A]/92 dark:via-58%",
      charmLabel: "Phúc",
      charmBg: "bg-gradient-to-br from-[#F59E0B] to-[#B45309] text-[#FFFBEB] border-[#FEF08A]/80",
    };
  }
  if (tone === "sage") {
    return {
      card: "border-[#CBEBD6] bg-[#EAF8EE] dark:border-[#244A34] dark:bg-[#0F1E16]",
      title: "text-[#0B5329] dark:text-[#ECFDF5]",
      subtitle: "text-[#2E5740] dark:text-[#BBF7D0]",
      btn: "bg-[#15803D] hover:bg-[#126B32] text-white dark:bg-[#16A34A] dark:hover:bg-[#22C55E]",
      fade: "from-[#EAF8EE] via-[#EAF8EE]/92 via-58% to-transparent dark:from-[#0E1C14] dark:via-[#0E1C14]/92 dark:via-58%",
      charmLabel: "Xuân",
      charmBg: "bg-gradient-to-br from-[#15803D] to-[#0B5329] text-[#FEF08A] border-[#FDE68A]/70",
    };
  }
  return {
    card: "border-[#CBEBD6] bg-[#E8F6EC] dark:border-[#244A34] dark:bg-[#0F1E16]",
    title: "text-[#0B5329] dark:text-[#ECFDF5]",
    subtitle: "text-[#2E5740] dark:text-[#BBF7D0]",
    btn: "bg-[#0E6B38] hover:bg-[#0B5329] text-white dark:bg-[#16A34A] dark:hover:bg-[#22C55E]",
    fade: "from-[#E8F6EC] via-[#E8F6EC]/92 via-58% to-transparent dark:from-[#0E1C14] dark:via-[#0E1C14]/92 dark:via-58%",
    charmLabel: "Tết",
    charmBg: "bg-gradient-to-br from-[#DC2626] to-[#B91C1C] text-[#FEF08A] border-[#FDE68A]/70",
  };
}

/** The feed shown last. Coming back shows it at once, so the page is tall enough to return to the same place; it is refreshed right after. */
let lastFeed: { key: string; data: HomepageFeedResponse } | null = null;

function ProductRowsSkeleton({ label }: { label: string }) {
  return (
    <section className="space-y-3" aria-label={label}>
      <div className="h-6 w-52 animate-pulse rounded-lg bg-[#DCECE2]" />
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
    </section>
  );
}

export default function HomePage() {
  const {
    stores,
    selectedLocationId,
    selectedStore,
    locationReady,
    ingestCategories,
    catalogLiveTick,
    cmsLiveTick,
    voucherRefreshTick,
  } = useStorefront();
  const now = useMinuteClock();
  const pickupEstimate = selectedStore && now ? estimatePickupReady(selectedStore, now) : null;
  const [error, setError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState(0);

  const reqKey = locationReady ? `${selectedLocationId || "__default__"}:${retryTick}` : "__waiting_loc__";
  const [feed, setFeed] = useState(() => (lastFeed?.key === reqKey ? lastFeed.data : null));
  const [loadedKey, setLoadedKey] = useState(() => (lastFeed?.key === reqKey ? reqKey : null));
  // Coming back: the page is complete at once and the browser restores the exact place. Nothing above
  // is still to arrive, so there is nothing the page would have to be held still for.
  const [isBack] = useState(feed !== null);
  const loading = !locationReady || loadedKey !== reqKey;

  useEffect(() => {
    if (!locationReady) return;
    let active = true;
    const ctrl = new AbortController();
    const locParam = selectedLocationId ? `?location_id=${encodeURIComponent(selectedLocationId)}` : "";

    sfFetch<HomepageFeedResponse>(`homepage-feed${locParam}`, { signal: ctrl.signal })
      .then((res) => {
        if (!active || ctrl.signal.aborted) return;
        setError(null);
        setFeed(res);
        lastFeed = { key: reqKey, data: res };
        if (Array.isArray(res.categories) && res.categories.length > 0) {
          ingestCategories(res.categories);
        }
      })
      .catch((e) => {
        if (!active || ctrl.signal.aborted) return;
        if (loadedKey !== reqKey) {
          setError(e instanceof Error ? e.message : "Không thể tải dữ liệu trang chủ lúc này.");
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
    cmsLiveTick,
    voucherRefreshTick,
    ingestCategories,
  ]);

  const cmsPayload = feed?.cms?.payload;
  const hiddenSet = new Set(
    Array.isArray(cmsPayload?.hidden_sections) ? cmsPayload.hidden_sections : [],
  );
  const rawOrder = Array.isArray(cmsPayload?.section_order) && cmsPayload.section_order.length > 0
    ? cmsPayload.section_order
    : DEFAULT_SECTION_ORDER;
  // Keep seasonal hero banner at the top and personalized shelves in logical slots when
  // existing CMS section_order predates them (admins can still reorder/hide explicitly).
  const baseOrder = [
    ...(!rawOrder.includes("seasonal") ? ["seasonal"] : []),
    ...rawOrder.filter((k) => k !== "bundles" && DEFAULT_SECTION_ORDER.includes(k)),
    ...DEFAULT_SECTION_ORDER.filter(
      (k) =>
        k !== "seasonal" &&
        k !== "tet_showcase" &&
        k !== "vouchers" &&
        k !== "expiry_deals" &&
        k !== "promo_spotlight" &&
        k !== "recently_viewed" &&
        k !== "explore_all" &&
        !rawOrder.includes(k),
    ),
  ];
  if (!baseOrder.includes("tet_showcase")) {
    const stripIdx = baseOrder.indexOf("service_strip");
    baseOrder.splice(stripIdx >= 0 ? stripIdx + 1 : 0, 0, "tet_showcase");
  }
  if (!baseOrder.includes("vouchers")) {
    const tetIdx = baseOrder.indexOf("tet_showcase");
    baseOrder.splice(tetIdx >= 0 ? tetIdx + 1 : 0, 0, "vouchers");
  }
  if (!baseOrder.includes("expiry_deals")) {
    const vIdx = baseOrder.indexOf("vouchers");
    baseOrder.splice(vIdx >= 0 ? vIdx + 1 : 0, 0, "expiry_deals");
  }
  if (!baseOrder.includes("promo_spotlight")) {
    const catIdx = baseOrder.indexOf("categories");
    baseOrder.splice(catIdx >= 0 ? catIdx + 1 : baseOrder.length, 0, "promo_spotlight");
  }
  if (!baseOrder.includes("recently_viewed")) {
    const hiIdx = baseOrder.indexOf("highlights");
    baseOrder.splice(hiIdx >= 0 ? hiIdx + 1 : baseOrder.length, 0, "recently_viewed");
  }
  if (!baseOrder.includes("explore_all")) {
    const shelfIdx = baseOrder.indexOf("shelves");
    if (shelfIdx >= 0) {
      baseOrder.splice(shelfIdx + 1, 0, "explore_all");
    } else {
      baseOrder.push("explore_all");
    }
  }
  const sectionOrder = baseOrder.filter((k) => k !== "bundles" && !hiddenSet.has(k));

  const promoBanners: PromoBannerItem[] =
    Array.isArray(cmsPayload?.promo_banners) && cmsPayload.promo_banners.length > 0
      ? cmsPayload.promo_banners.slice(0, 3).map((b, idx) => {
          const def = DEFAULT_PROMO_BANNERS[idx % DEFAULT_PROMO_BANNERS.length];
          const isLegacyGeneric =
            b.id === "sub-1" ||
            b.id === "sub-2" ||
            b.id === "sub-3" ||
            (b.image_url ?? "").includes("promo-essentials") ||
            (b.image_url ?? "").includes("promo-dairy-drinks") ||
            (b.image_url ?? "").includes("promo-home-care");
          if (isLegacyGeneric) {
            return def;
          }
          return {
            id: b.id || def.id,
            title: b.title?.trim() || def.title,
            subtitle: b.subtitle?.trim() || def.subtitle,
            cta_label: b.cta_label?.trim() || def.cta_label,
            cta_href: sanitizePromoHref(b.cta_href, def.cta_href),
            tone: b.tone === "amber" || b.tone === "sage" ? b.tone : "mint",
            image_url: storefrontCmsMediaUrl(b.image_url, def.image_url),
          };
        })
      : DEFAULT_PROMO_BANNERS;

  const rawCategories = feed?.categories ?? [];
  const categories = [
    ...rawCategories.filter((c) => c.name === TET_CATEGORY_NAME),
    ...rawCategories.filter((c) => c.name !== TET_CATEGORY_NAME),
  ];
  const shelfCatNames = (feed?.category_shelves ?? []).map((s) => s.category);

  const renderSection = (key: string): ReactNode => {
    switch (key) {
      case "seasonal":
        return (
          <Fragment key="seasonal">
            <Tet2027SeasonBanner storeName={selectedStore?.location_name ?? null} />
            <Tet3DFlipCountdown />
          </Fragment>
        );

      case "tet_showcase":
        return <TetFestiveShowcaseBanner key="tet_showcase" />;

      case "vouchers":
        return (
          <VoucherWallet
            key="vouchers"
            testId="home-voucher-wallet"
            reserveSpace
            layout="grid"
            subtotalVnd={0}
            locationId={selectedLocationId || null}
            title="Kho Voucher Đặc Quyền — Lưu 1 Chạm, Giảm Tức Thì"
          />
        );

      case "expiry_deals":
        return (
          <ScrollReveal key="expiry_deals" id="sf-expiry-deals" className="scroll-mt-44">
            <ExpiryDealsShelf testId="home-expiry-deals-shelf" />
          </ScrollReveal>
        );

      case "bundles":
        return null;

      case "promo_spotlight":
        return (
          <HomePromoSpotlightDuo key="promo_spotlight" />
        );

      case "recently_viewed":
        return (
          <ScrollReveal key="recently_viewed">
            <RecentlyViewedShelf />
          </ScrollReveal>
        );

      case "service_strip":
        return (
          <section
            key="service_strip"
            aria-label="Thông tin phục vụ của cửa hàng"
            data-testid="sf-service-strip"
            className="grid grid-cols-2 gap-2 sm:gap-2.5 lg:grid-cols-4 lg:gap-3"
          >
            <div className="group flex items-center gap-2 rounded-2xl border border-[#DCECE2] bg-white/95 px-2.5 py-2 shadow-[0_4px_14px_-8px_rgba(14,36,25,0.12)] transition-all duration-200 hover:-translate-y-0.5 hover:border-[#86EFAC] hover:shadow-[0_10px_22px_-12px_rgba(16,185,129,0.3)] sm:gap-2.5 sm:px-3 sm:py-2.5 dark:border-[#24382E] dark:bg-[#121D17]/95 dark:hover:border-[#4ADE80]/60">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#E9F7EE] to-[#DCFCE7] text-[#15803D] ring-1 ring-[#B7E4C7]/60 transition-colors group-hover:from-[#15803D] group-hover:to-[#0F766E] group-hover:text-white sm:h-8 sm:w-8 dark:from-[#14532D]/50 dark:to-[#064E3B]/60 dark:text-[#4ADE80] dark:ring-[#22C55E]/30">
                <Truck
                  className="h-3.5 w-3.5 transition-transform duration-300 ease-out group-hover:translate-x-0.5 sm:h-4 sm:w-4"
                  aria-hidden="true"
                />
              </span>
              <span className="line-clamp-2 text-[11px] font-bold leading-tight text-[#0E2419] sm:truncate sm:text-xs">
                {selectedStore?.delivery_enabled && selectedStore.free_shipping_threshold_vnd != null
                  ? `Miễn phí từ ${formatVnd(selectedStore.free_shipping_threshold_vnd)}`
                  : pickupEstimate && pickupEstimate.kind !== "UNKNOWN"
                    ? pickupEstimate.label
                    : `Nhận quầy sau ${selectedStore?.prep_time_minutes ?? 30} phút`}
              </span>
            </div>

            <div className="group flex items-center gap-2 rounded-2xl border border-[#DCECE2] bg-white/95 px-2.5 py-2 shadow-[0_4px_14px_-8px_rgba(14,36,25,0.12)] transition-all duration-200 hover:-translate-y-0.5 hover:border-[#86EFAC] hover:shadow-[0_10px_22px_-12px_rgba(16,185,129,0.3)] sm:gap-2.5 sm:px-3 sm:py-2.5 dark:border-[#24382E] dark:bg-[#121D17]/95 dark:hover:border-[#4ADE80]/60">
              <span className="relative sf-badge-sheen flex h-7 w-7 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#E9F7EE] to-[#DCFCE7] text-[#15803D] ring-1 ring-[#B7E4C7]/60 transition-colors group-hover:from-[#15803D] group-hover:to-[#0F766E] group-hover:text-white sm:h-8 sm:w-8 dark:from-[#14532D]/50 dark:to-[#064E3B]/60 dark:text-[#4ADE80] dark:ring-[#22C55E]/30">
                <ShieldCheck
                  className="h-3.5 w-3.5 transition-transform duration-300 ease-out group-hover:scale-110 sm:h-4 sm:w-4"
                  aria-hidden="true"
                />
              </span>
              <span className="line-clamp-2 text-[11px] font-bold leading-tight text-[#0E2419] sm:truncate sm:text-xs">
                Tồn kho theo cơ sở
              </span>
            </div>

            <div className="group flex items-center gap-2 rounded-2xl border border-[#DCECE2] bg-white/95 px-2.5 py-2 shadow-[0_4px_14px_-8px_rgba(14,36,25,0.12)] transition-all duration-200 hover:-translate-y-0.5 hover:border-[#86EFAC] hover:shadow-[0_10px_22px_-12px_rgba(16,185,129,0.3)] sm:gap-2.5 sm:px-3 sm:py-2.5 dark:border-[#24382E] dark:bg-[#121D17]/95 dark:hover:border-[#4ADE80]/60">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#E9F7EE] to-[#DCFCE7] text-[#15803D] ring-1 ring-[#B7E4C7]/60 transition-colors group-hover:from-[#15803D] group-hover:to-[#0F766E] group-hover:text-white sm:h-8 sm:w-8 dark:from-[#14532D]/50 dark:to-[#064E3B]/60 dark:text-[#4ADE80] dark:ring-[#22C55E]/30">
                <Clock
                  className="h-3.5 w-3.5 transition-transform duration-300 ease-out group-hover:rotate-12 sm:h-4 sm:w-4"
                  aria-hidden="true"
                />
              </span>
              <span className="line-clamp-2 text-[11px] font-bold leading-tight text-[#0E2419] tabular-nums sm:truncate sm:text-xs">
                {selectedStore
                  ? `Mở cửa ${selectedStore.open_time_hhmm}–${selectedStore.close_time_hhmm}`
                  : "Mở cửa 07:30–21:30"}
              </span>
            </div>

            <div className="group flex items-center gap-2 rounded-2xl border border-[#DCECE2] bg-white/95 px-2.5 py-2 shadow-[0_4px_14px_-8px_rgba(14,36,25,0.12)] transition-all duration-200 hover:-translate-y-0.5 hover:border-[#86EFAC] hover:shadow-[0_10px_22px_-12px_rgba(16,185,129,0.3)] sm:gap-2.5 sm:px-3 sm:py-2.5 dark:border-[#24382E] dark:bg-[#121D17]/95 dark:hover:border-[#4ADE80]/60">
              <span className="relative flex h-7 w-7 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#E9F7EE] to-[#DCFCE7] text-[#15803D] ring-1 ring-[#B7E4C7]/60 transition-colors group-hover:from-[#15803D] group-hover:to-[#0F766E] group-hover:text-white sm:h-8 sm:w-8 dark:from-[#14532D]/50 dark:to-[#064E3B]/60 dark:text-[#4ADE80] dark:ring-[#22C55E]/30">
                <span
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-0 rounded-xl opacity-0 ring-2 ring-[#34D399]/60 transition-opacity duration-300 group-hover:opacity-100"
                />
                <Headphones
                  className="h-3.5 w-3.5 transition-transform duration-300 ease-out group-hover:scale-110 sm:h-4 sm:w-4"
                  aria-hidden="true"
                />
              </span>
              <span className="line-clamp-2 text-[11px] font-bold leading-tight text-[#0E2419] sm:truncate sm:text-xs">
                Thanh toán VietQR
              </span>
            </div>
          </section>
        );

      case "categories":
        if (categories.length === 0) {
          if (!loading) return null;
          return (
            <section key="categories-loading" aria-label="Đang tải danh mục nổi bật" className="space-y-3.5">
              <div className="flex items-center justify-between gap-2">
                <div className="h-6 w-44 animate-pulse rounded-lg bg-[#DCECE2]" />
                <div className="h-4 w-28 animate-pulse rounded bg-[#EEF5F0]" />
              </div>
              <div className="no-scrollbar flex gap-2.5 overflow-hidden pb-1 md:grid md:grid-cols-5 md:gap-2.5 xl:grid-cols-10">
                {Array.from({ length: 10 }).map((_, idx) => (
                  <div
                    key={idx}
                    className="flex h-[132px] w-[104px] shrink-0 flex-col items-center rounded-2xl border border-[#E3EDE7] bg-white px-2 py-2.5 md:w-auto"
                  >
                    <div className="h-14 w-14 animate-pulse rounded-2xl bg-[#EEF5F0]" />
                    <div className="mt-2 h-3.5 w-16 animate-pulse rounded bg-[#DCECE2]" />
                    <div className="mt-1.5 h-2.5 w-12 animate-pulse rounded bg-[#EEF5F0]" />
                  </div>
                ))}
              </div>
            </section>
          );
        }
        return (
          <section key="categories" aria-labelledby="home-cats-heading" className="space-y-3.5">
            <ScrollReveal className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="h-5 w-1.5 rounded-full bg-[#15803D]" aria-hidden="true" />
                <h2
                  id="home-cats-heading"
                  className="text-lg font-extrabold tracking-tight text-[#0E2419] sm:text-[22px]"
                >
                  Danh mục nổi bật
                </h2>
              </div>
              <Link
                href="/products"
                prefetch={false}
                className="inline-flex shrink-0 items-center gap-1 text-xs font-bold text-[#15803D] hover:underline sm:text-[13px]"
              >
                Xem tất cả danh mục
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </ScrollReveal>

            {/* Mobile horizontal rail with peek affordance; tablet/desktop crisp tile grid */}
            <div className="relative">
              <RevealGrid className="no-scrollbar flex snap-x snap-mandatory gap-2.5 overflow-x-auto overflow-y-hidden pb-1 pr-6 [mask-image:linear-gradient(to_right,#000_calc(100%-28px),transparent)] md:[mask-image:none] md:grid md:grid-cols-5 md:gap-2.5 md:overflow-visible md:pb-0 md:pr-0 xl:grid-cols-10">
                {categories.map((cat) => {
                  const vis = getCategoryVisual(cat.name);
                  return (
                    <Link
                      key={cat.name}
                      href={buildCategoryUrl(cat.name)}
                      prefetch={false}
                      title={`${cat.name} (${cat.count} sản phẩm)`}
                      className="sf-card-physics group relative flex w-[104px] shrink-0 snap-start flex-col items-center overflow-hidden rounded-2xl border border-[#E3EDE7] bg-white px-2 py-2.5 text-center hover:-translate-y-1 hover:border-[#86EFAC] hover:shadow-[0_12px_26px_-12px_rgba(16,185,129,0.34)] md:w-auto md:px-2 md:py-2.5"
                    >
                      {/* Layered Category Medallion: Per-category colored aura halo + corner twinkle star */}
                      <span className="relative mt-0.5 flex h-14 w-14 items-center justify-center">
                        <span
                          aria-hidden="true"
                          className={`pointer-events-none absolute -inset-1.5 rounded-2xl bg-gradient-to-br opacity-45 blur-md transition-all duration-300 group-hover:scale-110 group-hover:opacity-85 ${vis.auraClass}`}
                        />
                        <svg
                          viewBox="0 0 16 16"
                          fill="currentColor"
                          aria-hidden="true"
                          className="pointer-events-none absolute -right-1.5 -top-1.5 z-20 h-3 w-3 scale-50 text-[#F59E0B] opacity-0 transition-all duration-300 group-hover:scale-100 group-hover:opacity-100"
                        >
                          <path d="M8 0L9.7 6.3L16 8L9.7 9.7L8 16L6.3 9.7L0 8L6.3 6.3L8 0Z" />
                        </svg>
                        <span
                          className={`relative z-10 flex h-14 w-14 items-center justify-center rounded-2xl border p-1 shadow-[0_4px_12px_-6px_rgba(14,36,25,0.22)] transition-transform duration-300 ease-out group-hover:scale-110 group-hover:-rotate-3 ${vis.tileBg} ${vis.tileBorder}`}
                        >
                          {vis.renderIcon("h-full w-full")}
                        </span>
                      </span>
                      <span className="mt-2 line-clamp-2 w-full min-h-[1.95rem] break-words text-[11.5px] font-semibold leading-tight text-[#0E2419] group-hover:text-[#15803D] xl:text-[12px]">
                        {vis.shortLabel}
                      </span>
                      {cat.count > 0 ? (
                        <span className="mt-0.5 whitespace-nowrap text-[10.5px] font-medium text-[#5D7367] tabular-nums">
                          {cat.count} sản phẩm
                        </span>
                      ) : null}
                    </Link>
                  );
                })}
              </RevealGrid>
            </div>
          </section>
        );

      case "promo_banners":
        return (
          <section key="promo_banners" aria-label="Chuyên mục Tết 2027 nổi bật">
            <RevealGrid className="grid grid-cols-1 gap-3.5 md:grid-cols-3 md:gap-4">
              {promoBanners.map((b, idx) => {
                const tone = getPromoToneStyle(b.tone, b.image_url);
                return (
                  <Link
                    key={b.id}
                    href={b.cta_href}
                    prefetch={false}
                    className={`sf-card-physics group relative flex min-h-[156px] overflow-hidden rounded-2xl border hover:-translate-y-1 hover:shadow-[0_14px_28px_-10px_rgba(127,29,29,0.2)] ${tone.card}`}
                  >
                    <img
                      src={b.image_url}
                      alt={b.title.replace(/\n/g, " ")}
                      width={720}
                      height={405}
                      loading="lazy"
                      className="absolute inset-0 h-full w-full object-cover object-right transition duration-500 ease-out group-hover:scale-[1.05]"
                    />
                    <div
                      aria-hidden="true"
                      className={`pointer-events-none absolute inset-y-0 left-0 w-[76%] bg-gradient-to-r ${tone.fade}`}
                    />
                    {/* Swaying festive Tet corner pendant ("rung rinh" at rest, jiggles playfully on hover) */}
                    <span
                      aria-hidden="true"
                      style={{ animationDelay: `${idx * -0.9}s` }}
                      className={`sf-tet-charm-bob pointer-events-none absolute right-2.5 top-2.5 z-20 inline-flex h-8 w-8 items-center justify-center rounded-full border text-[10px] font-black shadow-md ${tone.charmBg}`}
                    >
                      {tone.charmLabel}
                    </span>
                    <div className="relative z-10 flex w-[62%] flex-col justify-between p-4 sm:p-5">
                      <div>
                        <h3
                          className={`whitespace-pre-line text-[16px] font-extrabold leading-snug sm:text-[17px] ${tone.title}`}
                        >
                          {b.title}
                        </h3>
                        <p className={`mt-1 line-clamp-2 text-[11.5px] leading-snug ${tone.subtitle}`}>
                          {b.subtitle}
                        </p>
                      </div>
                      <span
                        className={`sf-btn-sheen mt-3 inline-flex w-fit items-center gap-1 rounded-full px-3.5 py-1.5 text-[11.5px] font-bold shadow-xs transition ${tone.btn}`}
                      >
                        {b.cta_label}
                        <ArrowRight className="h-3.5 w-3.5 transition-transform duration-300 group-hover:translate-x-0.5" aria-hidden="true" />
                      </span>
                    </div>
                  </Link>
                );
              })}
            </RevealGrid>
          </section>
        );

      case "highlights":
        if (error) {
          return (
            <div
              key="highlights-err"
              className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#FECACA] bg-[#FEF2F2] p-5 text-sm text-[#B91C1C]"
            >
              <div className="flex items-start gap-2.5">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <div>
                  <p className="font-semibold">Không thể tải danh mục sản phẩm</p>
                  <p className="mt-0.5 text-xs">{error}</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setRetryTick((t) => t + 1)}
                className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[#FCA5A5] bg-white px-3 text-xs font-semibold text-[#B91C1C] hover:bg-red-50"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                Thử lại
              </button>
            </div>
          );
        }
        if (loading) {
          return <ProductRowsSkeleton key="highlights-loading" label="Đang tải sản phẩm" />;
        }
        if (!feed || feed.highlight_items.length === 0) {
          return (
            <div key="highlights-empty" className="rounded-2xl border border-[#E3EDE7] bg-white p-10 text-center">
              <ShoppingBasket className="mx-auto h-9 w-9 text-[#8BA396]" aria-hidden="true" />
              <p className="mt-2 text-sm font-semibold text-[#0E2419]">
                Hiện chưa có sản phẩm nào đang mở bán trực tuyến
              </p>
              <p className="mt-1 text-xs text-[#5D7367]">
                Vui lòng chọn chi nhánh khác hoặc quay lại sau.
              </p>
            </div>
          );
        }
        return (
          <section key="highlights" aria-labelledby="home-featured-heading" className="space-y-3.5">
            <ScrollReveal className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="h-5 w-1.5 rounded-full bg-[#15803D]" aria-hidden="true" />
                <div>
                  <h2
                    id="home-featured-heading"
                    className="text-lg font-extrabold tracking-tight text-[#0E2419] sm:text-[22px]"
                  >
                    {feed.highlight_title}
                  </h2>
                </div>
              </div>
              <Link
                href={feed.highlight_mode === "best_selling" ? "/products?sort_by=best_selling" : "/products?featured=true"}
                className="inline-flex shrink-0 items-center gap-1 text-xs font-bold text-[#15803D] hover:underline sm:text-[13px]"
              >
                Xem tất cả
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </ScrollReveal>
            <RevealGrid
              data-testid="home-highlights-grid"
              className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 sm:gap-3"
            >
              {feed.highlight_items.map((item) => (
                <ProductCard key={item.product_id} product={item} />
              ))}
            </RevealGrid>
          </section>
        );

      case "promotions":
        if (loading || error || !feed) return null;
        return (
          <HomePromoBand
            key="promotions"
            promotions={feed.active_promotions}
            categories={categories}
            excludedCategories={shelfCatNames}
          />
        );

      case "shelves":
        // Holds the place of the shelves, so whoever scrolls ahead of the feed meets them and not the page end.
        if (loading) return <ProductRowsSkeleton key="shelves-loading" label="Đang tải các nhóm sản phẩm" />;
        if (error || !feed || feed.category_shelves.length === 0) return null;
        const visibleShelves = hiddenSet.has("tet_showcase")
          ? feed.category_shelves
          : feed.category_shelves.filter((s) => s.category !== TET_CATEGORY_NAME);
        if (visibleShelves.length === 0) return null;
        return (
          <div key="shelves" className="space-y-8">
            {visibleShelves.map((shelf) => (
              <section
                key={shelf.category}
                aria-label={`Nhóm sản phẩm ${shelf.category}`}
                className="space-y-3.5"
              >
                <ScrollReveal className="flex items-center justify-between gap-2 border-b border-[#E3EDE7] pb-2.5">
                  <div className="flex items-center gap-2.5">
                    <span className="h-5 w-1.5 rounded-full bg-[#15803D]" aria-hidden="true" />
                    <h2 className="text-lg font-extrabold tracking-tight text-[#0E2419] sm:text-[21px]">
                      {shelf.category}
                    </h2>
                    <span className="hidden rounded-full bg-[#E9F7EE] px-2.5 py-0.5 text-[11px] font-semibold text-[#15803D] tabular-nums sm:inline-flex">
                      {shelf.total_count} sản phẩm
                    </span>
                  </div>
                  <Link
                    href={buildCategoryUrl(shelf.category)}
                    prefetch={false}
                    className="inline-flex shrink-0 items-center gap-1 text-xs font-bold text-[#15803D] hover:underline sm:text-[13px]"
                  >
                    Xem tất cả
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Link>
                </ScrollReveal>
                <RevealGrid
                  data-testid="home-shelf-grid"
                  className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 sm:gap-3"
                >
                  {shelf.items.map((item) => (
                    <ProductCard key={item.product_id} product={item} />
                  ))}
                </RevealGrid>
              </section>
            ))}
          </div>
        );

      case "explore_all":
        if (error) return null;
        return (
          <HomeExploreCatalog
            key="explore_all"
            selectedLocationId={selectedLocationId}
            locationReady={locationReady}
            categories={categories}
          />
        );

      case "brands":
        if (loading || !feed || feed.brands.length === 0) return null;
        return (
          <section key="brands" aria-labelledby="home-brands-heading" className="sf-below-list space-y-3.5">
            <ScrollReveal className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="h-5 w-1.5 rounded-full bg-[#15803D]" aria-hidden="true" />
                <h2
                  id="home-brands-heading"
                  className="text-lg font-extrabold tracking-tight text-[#0E2419] sm:text-[21px]"
                >
                  Thương hiệu đang phân phối
                </h2>
              </div>
              <Link
                href="/products"
                className="inline-flex items-center gap-1 text-xs font-bold text-[#15803D] hover:underline"
              >
                Tất cả sản phẩm
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </ScrollReveal>
            <RevealGrid className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-6">
              {feed.brands.map((br) => (
                <Link
                  key={br.name}
                  href={`/products?brand=${encodeURIComponent(br.name)}`}
                  prefetch={false}
                  className="sf-card-physics group flex flex-col items-center justify-center gap-2 rounded-2xl border border-[#E3EDE7] bg-white px-3 py-3.5 text-center hover:-translate-y-0.5 hover:border-[#15803D] hover:bg-[#E9F7EE]/50 hover:shadow-xs"
                >
                  <BrandLogoBadge brandName={br.name} />
                  <div className="flex flex-col items-center">
                    <span className="text-sm font-bold text-[#0B5329] group-hover:text-[#0E2419]">
                      {br.name}
                    </span>
                    <span className="mt-0.5 text-[11px] text-[#5D7367] tabular-nums">
                      {br.count} sản phẩm
                    </span>
                  </div>
                </Link>
              ))}
            </RevealGrid>
          </section>
        );

      case "why_us":
        return null;

      case "branches":
        if (stores.length === 0) return null;
        return (
          <section key="branches" aria-labelledby="home-stores-heading" className="sf-below-list space-y-3.5">
            <ScrollReveal className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="h-5 w-1.5 rounded-full bg-[#15803D]" aria-hidden="true" />
                <h2
                  id="home-stores-heading"
                  className="text-lg font-extrabold tracking-tight text-[#0E2419] sm:text-[21px]"
                >
                  Chi nhánh phục vụ
                </h2>
              </div>
              <Link
                href="/stores"
                className="inline-flex items-center gap-1 text-xs font-bold text-[#15803D] hover:underline"
              >
                Chi tiết chi nhánh
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </ScrollReveal>
            <RevealGrid className="grid gap-3.5 sm:grid-cols-2">
              {stores.slice(0, 4).map((s) => (
                <div
                  key={s.location_id}
                  className="flex items-start justify-between gap-3 rounded-2xl border border-[#E3EDE7] bg-white p-4 transition hover:border-[#B7E4C7]"
                >
                  <div className="min-w-0">
                    <p className="flex items-center gap-1.5 text-sm font-bold text-[#0E2419]">
                      <MapPin className="h-4 w-4 shrink-0 text-[#15803D]" aria-hidden="true" />
                      <span className="truncate">{s.location_name}</span>
                    </p>
                    <p className="mt-1 text-xs text-[#5D7367]">
                      {s.address_line || [s.district_name, s.city_name].filter(Boolean).join(", ") || "Phục vụ nhận tại quầy & đặt hàng trực tuyến"}
                    </p>
                    <p className="mt-1.5 flex items-center gap-1.5 text-[11.5px] text-[#3E5649] tabular-nums">
                      <Clock className="h-3.5 w-3.5 text-[#5D7367]" aria-hidden="true" />
                      {s.open_time_hhmm} – {s.close_time_hhmm} · Chốt đơn {s.order_cutoff_hhmm}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                      s.accepting_new_orders
                        ? "bg-[#DCFCE7] text-[#15803D]"
                        : "bg-[#F1F6F3] text-[#5D7367]"
                    }`}
                  >
                    {s.accepting_new_orders ? "Đang nhận đơn" : "Tạm ngưng"}
                  </span>
                </div>
              ))}
            </RevealGrid>
          </section>
        );

      default:
        return null;
    }
  };

  return (
    <div className={`space-y-7 sm:space-y-8 ${isBack ? "sf-place-restored" : ""}`}>
      {sectionOrder.map((key) => renderSection(key))}
    </div>
  );
}
