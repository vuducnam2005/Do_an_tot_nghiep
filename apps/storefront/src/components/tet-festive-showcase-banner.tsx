"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, Gift, RefreshCw, Sparkles } from "lucide-react";
import { isPageInSight, watchPageInSight } from "@/lib/page-in-sight";
import {
  buildCategoryUrl,
  sfFetch,
  type CatalogListResponse,
  type ProductCardItem,
} from "@/lib/api";
import { setLixiStageOpen } from "@/lib/tet-lixi";
import { ProductCard } from "@/components/product-card";
import { RevealGrid } from "@/components/reveal-grid";
import { useStorefront } from "@/components/storefront-provider";
import {
  TetBlossomBranch,
  TetHangingLantern,
  TetLixiCharm,
} from "@/components/tet-festive-charms";

export const TET_CATEGORY_NAME = "Quà Tết & Đặc Sản Xuân";

const TET_QUICK_MOODS = [
  {
    id: "gifts",
    label: "Hộp & Giỏ Quà Biếu",
    href: `/products?category=${encodeURIComponent(TET_CATEGORY_NAME)}&q=${encodeURIComponent("Quà Tết")}`,
  },
  {
    id: "feast",
    label: "Bánh Chưng · Mâm Cỗ",
    href: `/products?category=${encodeURIComponent(TET_CATEGORY_NAME)}&q=${encodeURIComponent("Bánh")}`,
  },
  {
    id: "jam-nuts",
    label: "Mứt Tết · Hạt Rang",
    href: `/products?category=${encodeURIComponent(TET_CATEGORY_NAME)}&q=${encodeURIComponent("Hạt")}`,
  },
  {
    id: "tea-lixi",
    label: "Trà Sen · Bao Lì Xì",
    href: buildCategoryUrl(TET_CATEGORY_NAME),
  },
] as const;

const COINS = [
  { left: "14%", top: "18%", delay: "0s" },
  { left: "48%", top: "12%", delay: "-1.4s" },
  { left: "78%", top: "76%", delay: "-2.6s" },
  { left: "26%", top: "78%", delay: "-3.1s" },
] as const;

export function TetFestiveShowcaseBanner() {
  const { selectedLocationId, locationReady } = useStorefront();
  const rootRef = useRef<HTMLElement | null>(null);
  const [paused, setPaused] = useState(false);
  const [items, setItems] = useState<ProductCardItem[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState(0);

  useEffect(() => {
    const el = rootRef.current;
    if (!el) return;
    let visible = true;
    const sync = () => setPaused(!visible || !isPageInSight());
    const io =
      typeof IntersectionObserver !== "undefined"
        ? new IntersectionObserver((entries) => {
            visible = entries.some((e) => e.isIntersecting);
            sync();
          })
        : null;
    io?.observe(el);
    const stopWatching = watchPageInSight(sync);
    return () => {
      io?.disconnect();
      stopWatching();
    };
  }, []);

  useEffect(() => {
    if (!locationReady) return;
    let active = true;
    const ctrl = new AbortController();
    const qs = new URLSearchParams({
      category: TET_CATEGORY_NAME,
      page_size: "10",
      sort_by: "featured",
    });
    if (selectedLocationId) {
      qs.set("location_id", selectedLocationId);
    }

    sfFetch<CatalogListResponse>(`catalog?${qs.toString()}`, { signal: ctrl.signal })
      .then((res) => {
        if (!active || ctrl.signal.aborted) return;
        setError(null);
        setItems(Array.isArray(res.items) ? res.items : []);
        setTotalCount(Number(res.total ?? res.items?.length ?? 0));
      })
      .catch((e) => {
        if (!active || ctrl.signal.aborted) return;
        setError(e instanceof Error ? e.message : "Không thể tải gian hàng Tết lúc này.");
      })
      .finally(() => {
        if (active && !ctrl.signal.aborted) setLoading(false);
      });

    return () => {
      active = false;
      ctrl.abort();
    };
  }, [locationReady, selectedLocationId, retryTick]);

  // If the Tet category has 0 items and finished loading without error, stay cleanly hidden.
  if (!loading && !error && items.length === 0) {
    return null;
  }

  return (
    <section
      ref={rootRef}
      aria-labelledby="home-tet-showcase-heading"
      data-testid="sf-tet-festive-showcase"
      className={`space-y-4 ${paused ? "sf-seasonal-paused" : ""}`}
    >
      {/* Imperial Swaying Tet 2027 Ribbon Banner with Hanging Lanterns, Blossoms & Wiggling Lixi */}
      <div className="sf-tet-ribbon-sheen relative overflow-hidden rounded-3xl border-2 border-[#F5D07A]/65 bg-gradient-to-r from-[#6B0B19] via-[#9E1426] to-[#6E0D1B] px-5 py-6 text-white shadow-[0_18px_40px_-18px_rgba(127,29,29,0.58)] sm:px-8 sm:py-7">
        {/* Subtle inner imperial gold double border */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-2 rounded-2xl border border-[#FDE68A]/25"
        />

        {/* Soft glowing radial golden aura behind center */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 opacity-45"
          style={{
            background:
              "radial-gradient(circle at 22% 50%, rgba(251, 191, 36, 0.24), transparent 52%), radial-gradient(circle at 82% 45%, rgba(253, 224, 71, 0.22), transparent 48%)",
          }}
        />

        {/* Swaying Golden Apricot & Pink Peach Blossom Branches */}
        <TetBlossomBranch
          variant="mai"
          side="left"
          className="absolute -left-3 -top-2 z-10 h-16 w-28 opacity-90 sm:h-20 sm:w-36"
        />
        <TetBlossomBranch
          variant="dao"
          side="right"
          className="absolute -right-3 -bottom-2 z-10 h-16 w-28 opacity-90 sm:h-20 sm:w-36"
        />

        {/* Swaying Hanging Silk Lanterns on top corners */}
        <TetHangingLantern
          size="sm"
          className="absolute right-16 -top-1 z-10 hidden sm:block lg:right-24"
        />
        <TetHangingLantern
          size="md"
          altPhase
          delaySec={-1.1}
          className="absolute right-4 -top-1 z-10 hidden md:block lg:right-8"
        />

        {/* Floating lucky golden coins */}
        {COINS.map((coin) => (
          <span
            key={`${coin.left}-${coin.top}`}
            aria-hidden="true"
            style={{ left: coin.left, top: coin.top, animationDelay: coin.delay }}
            className="sf-tet-coin-float pointer-events-none absolute z-10 hidden h-5 w-5 items-center justify-center rounded-full border border-[#FEF08A]/70 bg-gradient-to-br from-[#FEF08A]/35 to-[#F59E0B]/30 text-[10px] font-black text-[#FEF08A] sm:inline-flex"
          >
            ₫
          </span>
        ))}

        <div className="relative z-20 flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between lg:pr-28">
          <div className="flex items-start gap-3.5">
            <TetLixiCharm label="Lộc" className="mt-1 hidden sm:inline-flex" />
            <div className="space-y-1.5">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[#FDE68A]/55 bg-[#450710]/65 px-3 py-0.5 text-[11px] font-bold tracking-wide text-[#FEF08A]">
                <Sparkles className="h-3 w-3 text-[#FCD34D]" aria-hidden="true" />
                Gian Hàng Chợ Tết Đinh Mùi 2027 · Mới Mở Bán
              </span>
              <h2
                id="home-tet-showcase-heading"
                className="text-xl font-extrabold leading-tight tracking-tight text-white sm:text-[26px]"
              >
                Quà Biếu Hoàng Gia &amp; Đặc Sản Mâm Cỗ Tết
              </h2>
              <p className="max-w-[600px] text-xs leading-relaxed text-[#FDE8E8] sm:text-[13.5px]">
                Tuyển chọn hộp quà biếu sang trọng, bánh chưng gấc, giò lụa, củ kiệu, mứt bát vị, hạt điều rang củi, trà sen Tây Hồ và bao lì xì ép kim — sẵn hàng tại mọi chi nhánh.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 lg:flex-col lg:items-end">
            <Link
              href={buildCategoryUrl(TET_CATEGORY_NAME)}
              data-testid="sf-tet-showcase-view-all"
              className="sf-btn-sheen inline-flex min-h-[42px] shrink-0 items-center gap-2 rounded-full bg-gradient-to-r from-[#FDE68A] via-[#FCD34D] to-[#F59E0B] px-5 text-xs font-extrabold text-[#5B0A14] shadow-[0_10px_24px_-10px_rgba(251,191,36,0.85)] transition hover:brightness-105 active:scale-[0.98] sm:text-[13px]"
            >
              <Gift className="h-4 w-4 text-[#991B1B]" aria-hidden="true" />
              <span>
                Xem trọn {totalCount > 0 ? `${totalCount} ` : ""}sản phẩm Tết
              </span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
            <button
              type="button"
              data-testid="sf-open-lixi-showcase"
              onClick={() => setLixiStageOpen(true)}
              className="tet-ghost-button min-h-[42px] text-xs sm:text-[13px]"
            >
              <span aria-hidden="true" className="tet-lixi-badge">
                Lộc
              </span>
              Hái Lộc 3D
            </button>
          </div>
        </div>

        {/* Interactive Festive Quick-Jump Pills */}
        <div className="relative z-20 mt-4 flex flex-wrap items-center gap-2 border-t border-[#FDE68A]/20 pt-3.5">
          {TET_QUICK_MOODS.map((mood) => (
            <Link
              key={mood.id}
              href={mood.href}
              prefetch={false}
              className="group inline-flex items-center gap-1.5 rounded-full border border-[#FDE68A]/40 bg-[#450710]/55 px-3 py-1.5 text-[11.5px] font-semibold text-[#FFFBEB] transition hover:-translate-y-0.5 hover:border-[#FEF08A] hover:bg-[#FEF08A] hover:text-[#6B0B19]"
            >
              <span className="h-1.5 w-1.5 rounded-full bg-[#FCD34D] transition-transform group-hover:scale-125 group-hover:bg-[#B91C1C]" />
              <span>{mood.label}</span>
            </Link>
          ))}
        </div>
      </div>

      {/* Live Real-API Product Grid for Tet 2027 */}
      {error ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#FECACA] bg-[#FEF2F2] p-4 text-xs text-[#B91C1C]">
          <span>{error}</span>
          <button
            type="button"
            onClick={() => {
              setLoading(true);
              setError(null);
              setRetryTick((t) => t + 1);
            }}
            className="inline-flex h-8 items-center gap-1.5 rounded-xl border border-[#FCA5A5] bg-white px-3 font-semibold text-[#B91C1C] hover:bg-red-50"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Thử lại
          </button>
        </div>
      ) : loading ? (
        <div
          aria-label="Đang tải sản phẩm Tết 2027"
          className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 sm:gap-3"
        >
          {Array.from({ length: 10 }).map((_, idx) => (
            <div
              key={idx}
              className="overflow-hidden rounded-2xl border border-[#F5D07A]/40 bg-white p-2.5"
            >
              <div className="aspect-[5/4] animate-pulse rounded-xl bg-[#FDF2F2]" />
              <div className="mt-2.5 h-3 w-1/2 animate-pulse rounded bg-[#FDE2E2]" />
              <div className="mt-2 h-4 w-4/5 animate-pulse rounded bg-[#FDE2E2]" />
              <div className="mt-3 h-9 w-full animate-pulse rounded-xl bg-[#FDF2F2]" />
            </div>
          ))}
        </div>
      ) : (
        <RevealGrid
          data-testid="sf-tet-products-grid"
          className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 sm:gap-3"
        >
          {items.map((item) => (
            <ProductCard
              key={item.product_id}
              product={item}
              className="border-[#F3D2B3] hover:border-[#DC2626]"
            />
          ))}
        </RevealGrid>
      )}
    </section>
  );
}
