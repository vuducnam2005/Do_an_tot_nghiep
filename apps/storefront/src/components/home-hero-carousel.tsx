"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, ChevronLeft, ChevronRight, Gift, ShoppingBag, Sparkles } from "lucide-react";
import {
  buildCategoryUrl,
  storefrontCmsMediaUrl,
  type HeroSlideItem,
  type HomepageCmsPayload,
} from "@/lib/api";
import { TetDragonPhoenixStage } from "./tet-dragon-phoenix-stage";
import type { StoreItem } from "./storefront-provider";

function sanitizeInternalHref(raw: string | undefined, fallback: string): string {
  if (!raw || typeof raw !== "string") return fallback;
  const s = raw.trim();
  if (!s.startsWith("/") || s.startsWith("//") || s.includes("\\") || s.includes("..")) {
    return fallback;
  }
  return s;
}

const TET_SLIDE_DESKTOP = "/images/banners/hero-tet-2027-desktop.webp";
const TET_SLIDE_MOBILE = "/images/banners/hero-tet-2027-mobile.webp";

function isRetiredSeasonalOrMilkSlide(s: HeroSlideItem): boolean {
  const desk = (s.desktop_image_url ?? "").toLowerCase();
  const mob = (s.mobile_image_url ?? "").toLowerCase();
  const title = (s.title ?? "").toLowerCase();
  return (
    s.id === "slide-noel-2026" ||
    desk.includes("hero-noel-") ||
    mob.includes("hero-noel-") ||
    desk.includes("hero-desktop-2") ||
    mob.includes("hero-mobile-2") ||
    title.includes("giáng sinh") ||
    (s.id === "slide-2" && s.title.includes("Chọn nhanh mỗi ngày"))
  );
}

function isTet2027Slide(s: HeroSlideItem): boolean {
  const desk = (s.desktop_image_url ?? "").toLowerCase();
  const mob = (s.mobile_image_url ?? "").toLowerCase();
  return (
    s.id === "slide-tet-2027" ||
    desk.includes("hero-tet-2027") ||
    mob.includes("hero-tet-2027")
  );
}

export function buildDefaultHeroSlides(storeName?: string | null): HeroSlideItem[] {
  return [
    {
      id: "slide-tet-2027",
      eyebrow: storeName
        ? `Chào Xuân Đinh Mùi 2027 · ${storeName}`
        : "Chào Xuân Đinh Mùi · Tết Đoàn Viên 2027",
      title: "Khai Xuân Rực Rỡ\nĐủ Đầy Lộc Tết Sum Vầy",
      subtitle:
        "Sắm trọn bánh kẹo, giỏ quà biếu, đồ uống tiệc và nguyên liệu mâm cỗ đầu năm — kiểm tra sẵn hàng và đặt nhanh tại chi nhánh gần bạn.",
      cta_label: "Sắm Quà Tết & Đặc Sản",
      cta_href: buildCategoryUrl("Quà Tết & Đặc Sản Xuân"),
      secondary_cta_label: "Xem bộ Combo & Đồ uống",
      secondary_cta_href: "/combos",
      desktop_image_url: TET_SLIDE_DESKTOP,
      mobile_image_url: TET_SLIDE_MOBILE,
    },
    {
      id: "slide-1",
      eyebrow: storeName ? `Đang phục vụ tại ${storeName}` : "Hàng thiết yếu cho gia đình",
      title: "Mua sắm dễ dàng\nĐủ đầy mỗi ngày",
      subtitle:
        "Thực phẩm, đồ uống, gia vị và đồ dùng gia đình — giá bán rõ ràng, tồn kho cập nhật theo từng chi nhánh.",
      cta_label: "Mua sắm ngay",
      cta_href: "/products",
      secondary_cta_label: "Xem chi nhánh",
      secondary_cta_href: "/stores",
      desktop_image_url: "/images/banners/hero-desktop-1.webp",
      mobile_image_url: "/images/banners/hero-mobile-1.webp",
    },
  ];
}

export function resolveHeroSlides(
  cms: HomepageCmsPayload | null | undefined,
  selectedStore: StoreItem | null,
): HeroSlideItem[] {
  const defaults = buildDefaultHeroSlides(selectedStore?.location_name);
  const tetDefault = defaults[0];
  const classicDefault = defaults[1];

  if (Array.isArray(cms?.slides) && cms.slides.length > 0) {
    const mapped = cms.slides
      .filter((s) => s && typeof s.title === "string" && s.title.trim())
      .map((s, idx) => {
        // Automatically upgrade retired Noel / milk-carton CMS slides to Tet 2027 Dragon-Phoenix
        if (isRetiredSeasonalOrMilkSlide(s)) {
          return { ...tetDefault };
        }
        const fallback = idx === 0 ? classicDefault : tetDefault;
        return {
          id: s.id || `slide-${idx + 1}`,
          eyebrow: s.eyebrow?.trim() || fallback.eyebrow,
          title: s.title.trim(),
          subtitle: s.subtitle?.trim() || fallback.subtitle,
          cta_label: s.cta_label?.trim() || "Mua sắm ngay",
          cta_href: sanitizeInternalHref(s.cta_href, "/products"),
          secondary_cta_label: s.secondary_cta_label?.trim() || undefined,
          secondary_cta_href: s.secondary_cta_label
            ? sanitizeInternalHref(s.secondary_cta_href, "/stores")
            : undefined,
          desktop_image_url: storefrontCmsMediaUrl(s.desktop_image_url, fallback.desktop_image_url),
          mobile_image_url: storefrontCmsMediaUrl(s.mobile_image_url, fallback.mobile_image_url),
        };
      });

    // Put the Tet 2027 Dragon-Phoenix slide first so shoppers see it immediately on open
    const tetIdx = mapped.findIndex(isTet2027Slide);
    if (tetIdx > 0) {
      const [tetSlide] = mapped.splice(tetIdx, 1);
      mapped.unshift(tetSlide);
    }
    return mapped.length > 0 ? mapped : defaults;
  }

  // Backward-compatible fallback for v1 single-hero CMS payloads
  if (cms?.hero_title || cms?.hero_subtitle || cms?.cta_label || cms?.hero_image_url) {
    const first = { ...classicDefault };
    if (cms.hero_title?.trim()) first.title = cms.hero_title.trim();
    if (cms.hero_subtitle?.trim()) first.subtitle = cms.hero_subtitle.trim();
    if (cms.cta_label?.trim()) first.cta_label = cms.cta_label.trim();
    if (cms.hero_image_url?.trim()) {
      const resolved = storefrontCmsMediaUrl(cms.hero_image_url, first.desktop_image_url);
      first.desktop_image_url =
        resolved === "/images/storefront-hero.webp" ? "/images/banners/hero-desktop-1.webp" : resolved;
    }
    return [tetDefault, first];
  }

  return defaults;
}

export function HomeHeroCarousel({
  cms,
  selectedStore,
}: {
  cms: HomepageCmsPayload | null | undefined;
  selectedStore: StoreItem | null;
}) {
  const slides = resolveHeroSlides(cms, selectedStore);
  const [activeIdx, setActiveIdx] = useState(0);
  const [paused, setPaused] = useState(false);

  const safeIdx = activeIdx >= slides.length ? 0 : activeIdx;
  const slide = slides[safeIdx];
  const hasMultiple = slides.length > 1;
  const isTet = isTet2027Slide(slide);

  useEffect(() => {
    if (!hasMultiple || paused) return;
    if (typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
      return;
    }
    const timer = window.setInterval(() => {
      setActiveIdx((prev) => (prev + 1) % slides.length);
    }, 7000);
    return () => window.clearInterval(timer);
  }, [hasMultiple, paused, slides.length]);

  const goPrev = () => setActiveIdx((prev) => (prev - 1 + slides.length) % slides.length);
  const goNext = () => setActiveIdx((prev) => (prev + 1) % slides.length);

  return (
    <section
      aria-label="Ảnh giới thiệu cửa hàng"
      aria-roledescription="carousel"
      tabIndex={0}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
      onKeyDown={(e) => {
        if (!hasMultiple) return;
        if (e.key === "ArrowLeft") {
          e.preventDefault();
          goPrev();
        } else if (e.key === "ArrowRight") {
          e.preventDefault();
          goNext();
        }
      }}
      className={`relative overflow-hidden rounded-2xl border focus:outline-none focus-visible:ring-2 md:rounded-3xl ${
        isTet
          ? "border-[#F5D07A]/35 bg-[#190507] shadow-[0_16px_42px_rgba(45,6,12,0.32)] focus-visible:ring-[#FDE68A]"
          : "border-[#DCECE2] bg-[#EFF8F2] shadow-[0_8px_26px_rgba(11,83,41,0.06)] focus-visible:ring-[#15803D]"
      }`}
    >
      {/* Desktop Hero Layout (>= 768px) */}
      <div className="relative hidden min-h-[340px] md:flex lg:min-h-[396px]">
        {isTet ? (
          <div className="absolute inset-0 z-0">
            <TetDragonPhoenixStage
              variant="desktop"
              alt={slide.title.replace(/\n/g, " ")}
              surfaceClassName="bg-[#190507]"
              fetchPriority="high"
            />
          </div>
        ) : (
          <img
            src={slide.desktop_image_url}
            alt={slide.title.replace(/\n/g, " ")}
            width={1440}
            height={460}
            className="absolute inset-0 h-full w-full object-cover object-right"
          />
        )}

        {/* Left readability veil tuned to slide palette */}
        {isTet ? (
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 z-10"
            style={{
              background:
                "linear-gradient(90deg, #190507 0%, #190507 32%, rgba(25, 5, 7, 0.88) 44%, rgba(25, 5, 7, 0.34) 55%, rgba(25, 5, 7, 0) 65%)",
            }}
          />
        ) : (
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 left-0 z-10 w-[56%] bg-gradient-to-r from-[#F4FAF6]/95 via-[#F4FAF6]/65 to-transparent dark:from-[#0E1813]/95 dark:via-[#0E1813]/75"
          />
        )}

        <div className="relative z-20 flex w-full max-w-[56%] flex-col justify-center px-8 py-7 lg:px-12 lg:py-9">
          {slide.eyebrow ? (
            <span
              className={`inline-flex w-fit items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold shadow-2xs ${
                isTet
                  ? "border-[#F7D788]/60 bg-[#2A080D]/80 text-[#FDE68A]"
                  : "border-[#B7E4C7] bg-white/95 text-[#15803D]"
              }`}
            >
              {isTet ? (
                <Sparkles className="h-3.5 w-3.5 text-[#FCD34D]" aria-hidden="true" />
              ) : (
                <ShoppingBag className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              {slide.eyebrow}
            </span>
          ) : null}

          <h1
            className={`mt-3 whitespace-pre-line text-[30px] font-extrabold leading-[1.15] tracking-tight lg:text-[38px] ${
              isTet ? "text-white drop-shadow-[0_2px_10px_rgba(0,0,0,0.45)]" : "text-[#0B5329]"
            }`}
          >
            {slide.title}
          </h1>

          <p
            className={`mt-2.5 line-clamp-2 max-w-[445px] text-sm leading-relaxed ${
              isTet ? "text-[#F5E6DE]" : "text-[#3E5649]"
            }`}
          >
            {slide.subtitle}
          </p>

          <div className="mt-5 flex flex-wrap items-center gap-2.5">
            <Link
              href={slide.cta_href}
              className={`sf-btn-sheen inline-flex h-10 items-center gap-1.5 rounded-full px-5 text-xs font-bold text-white shadow-xs transition lg:text-[13px] ${
                isTet
                  ? "bg-gradient-to-r from-[#C8102E] via-[#DC2626] to-[#B91C1C] ring-1 ring-[#FDE68A]/45 hover:brightness-110"
                  : "bg-[#15803D] hover:bg-[#126B32]"
              }`}
            >
              {isTet ? <Gift className="h-4 w-4 text-[#FEF08A]" aria-hidden="true" /> : null}
              {slide.cta_label}
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
            {slide.secondary_cta_label && slide.secondary_cta_href ? (
              <Link
                href={slide.secondary_cta_href}
                className={`inline-flex h-10 items-center gap-1.5 rounded-full border px-4 text-xs font-semibold transition ${
                  isTet
                    ? "border-[#FDE68A]/45 bg-black/25 text-[#FFFBEB] hover:bg-[#FDE68A]/15"
                    : "border-[#C7DDD0] bg-white/95 text-[#0E2419] hover:border-[#15803D] hover:text-[#15803D]"
                }`}
              >
                {slide.secondary_cta_label}
              </Link>
            ) : null}
          </div>
        </div>

        {hasMultiple ? (
          <>
            <div className="absolute bottom-4 left-8 z-30 flex items-center gap-2 lg:left-12">
              {slides.map((s, idx) => (
                <button
                  key={s.id}
                  type="button"
                  aria-label={`Chuyển tới ảnh ${idx + 1}`}
                  aria-current={idx === safeIdx ? "true" : undefined}
                  onClick={() => setActiveIdx(idx)}
                  className={`relative h-2 overflow-hidden rounded-full transition-all duration-300 ${
                    idx === safeIdx
                      ? isTet
                        ? "w-10 bg-[#FDE68A]/25 ring-1 ring-[#FDE68A]/45"
                        : "w-10 bg-[#15803D]/25 ring-1 ring-[#15803D]/35"
                      : isTet
                        ? "w-2 bg-white/35 hover:bg-[#FDE68A]/70"
                        : "w-2 bg-[#B7D7C2] hover:bg-[#15803D]/60"
                  }`}
                >
                  {idx === safeIdx ? (
                    <span
                      key={`prog-${safeIdx}-${paused ? "p" : "r"}`}
                      style={{ animationPlayState: paused ? "paused" : "running" }}
                      className={`sf-hero-progress absolute inset-0 rounded-full ${
                        isTet
                          ? "bg-gradient-to-r from-[#DC2626] via-[#F59E0B] to-[#FEF08A]"
                          : "bg-gradient-to-r from-[#15803D] via-[#22C55E] to-[#F59E0B]"
                      }`}
                    />
                  ) : null}
                </button>
              ))}
            </div>

            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-x-0 bottom-0 z-30 h-[2.5px] bg-[#15803D]/15"
            >
              <div
                key={`bar-${safeIdx}-${paused ? "p" : "r"}`}
                style={{ animationPlayState: paused ? "paused" : "running" }}
                className={`sf-hero-progress h-full w-full ${
                  isTet
                    ? "bg-gradient-to-r from-[#DC2626] via-[#F59E0B] to-[#FEF08A]"
                    : "bg-gradient-to-r from-[#15803D] via-[#34D399] to-[#F59E0B]"
                }`}
              />
            </div>

            <div className="absolute bottom-4 right-5 z-30 flex items-center gap-2">
              <button
                type="button"
                aria-label="Ảnh trước"
                onClick={goPrev}
                className={`flex h-9 w-9 items-center justify-center rounded-full border shadow-sm transition ${
                  isTet
                    ? "border-[#FDE68A]/35 bg-[#190507]/80 text-[#FEF3C7] hover:border-[#FDE68A] hover:bg-[#2B080D]"
                    : "border-[#DCECE2] bg-white/95 text-[#0E2419] hover:border-[#15803D] hover:text-[#15803D]"
                }`}
              >
                <ChevronLeft className="h-4 w-4" aria-hidden="true" />
              </button>
              <button
                type="button"
                aria-label="Ảnh tiếp theo"
                onClick={goNext}
                className={`flex h-9 w-9 items-center justify-center rounded-full border shadow-sm transition ${
                  isTet
                    ? "border-[#FDE68A]/35 bg-[#190507]/80 text-[#FEF3C7] hover:border-[#FDE68A] hover:bg-[#2B080D]"
                    : "border-[#DCECE2] bg-white/95 text-[#0E2419] hover:border-[#15803D] hover:text-[#15803D]"
                }`}
              >
                <ChevronRight className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          </>
        ) : null}
      </div>

      {/* Dedicated Mobile Hero Layout (< 768px) */}
      <div className="flex flex-col md:hidden">
        <div
          className={`px-4 pb-3 pt-4 ${
            isTet
              ? "bg-gradient-to-b from-[#2B080D] via-[#21060A] to-[#190507]"
              : "bg-gradient-to-b from-[#EDF8F0] to-[#F5FBF7] dark:from-[#122019] dark:to-[#0E1813]"
          }`}
        >
          {slide.eyebrow ? (
            <span
              className={`inline-flex w-fit items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
                isTet
                  ? "border-[#F7D788]/60 bg-[#2A080D]/80 text-[#FDE68A]"
                  : "border-[#B7E4C7] bg-white text-[#15803D]"
              }`}
            >
              {isTet ? (
                <Sparkles className="h-3 w-3 text-[#FCD34D]" aria-hidden="true" />
              ) : (
                <ShoppingBag className="h-3 w-3" aria-hidden="true" />
              )}
              {slide.eyebrow}
            </span>
          ) : null}

          <h1
            className={`mt-1.5 whitespace-pre-line text-[22px] font-extrabold leading-[1.18] tracking-tight sm:text-[26px] ${
              isTet ? "text-white" : "text-[#0B5329]"
            }`}
          >
            {slide.title}
          </h1>

          <p
            className={`mt-1 line-clamp-2 text-[12.5px] leading-snug ${
              isTet ? "text-[#F5E6DE]" : "text-[#3E5649]"
            }`}
          >
            {slide.subtitle}
          </p>

          <div className="mt-2.5 flex flex-wrap items-center gap-2">
            <Link
              href={slide.cta_href}
              className={`inline-flex min-h-[40px] items-center gap-1.5 rounded-full px-4 text-xs font-bold text-white shadow-xs transition ${
                isTet
                  ? "bg-gradient-to-r from-[#C8102E] via-[#DC2626] to-[#B91C1C] ring-1 ring-[#FDE68A]/45"
                  : "bg-[#15803D] hover:bg-[#126B32]"
              }`}
            >
              {isTet ? <Gift className="h-3.5 w-3.5 text-[#FEF08A]" aria-hidden="true" /> : null}
              {slide.cta_label}
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
            {slide.secondary_cta_label && slide.secondary_cta_href ? (
              <Link
                href={slide.secondary_cta_href}
                className={`inline-flex min-h-[40px] items-center rounded-full border px-3.5 text-xs font-semibold ${
                  isTet
                    ? "border-[#FDE68A]/45 bg-black/25 text-[#FFFBEB]"
                    : "border-[#C7DDD0] bg-white text-[#0E2419]"
                }`}
              >
                {slide.secondary_cta_label}
              </Link>
            ) : null}
          </div>
        </div>

        <div
          className={`relative w-full overflow-hidden ${
            isTet ? "aspect-[16/10] bg-[#190507]" : "h-[156px] bg-[#EFF8F2] sm:h-[190px]"
          }`}
        >
          {isTet ? (
            <TetDragonPhoenixStage
              variant="mobile"
              alt={slide.title.replace(/\n/g, " ")}
              surfaceClassName="bg-[#190507]"
              fetchPriority="high"
            />
          ) : (
            <img
              src={slide.mobile_image_url}
              alt={slide.title.replace(/\n/g, " ")}
              width={760}
              height={480}
              className="h-full w-full object-cover object-bottom"
            />
          )}
          {hasMultiple ? (
            <div className="absolute bottom-2.5 left-1/2 z-40 flex -translate-x-1/2 items-center gap-1.5 rounded-full bg-white/90 px-2.5 py-1 shadow-xs">
              {slides.map((s, idx) => (
                <button
                  key={s.id}
                  type="button"
                  aria-label={`Chuyển tới ảnh ${idx + 1}`}
                  aria-current={idx === safeIdx ? "true" : undefined}
                  onClick={() => setActiveIdx(idx)}
                  className={`h-2 rounded-full transition-all ${
                    idx === safeIdx ? "w-5 bg-[#15803D]" : "w-2 bg-[#B7D7C2]"
                  }`}
                />
              ))}
            </div>
          ) : null}
        </div>
      </div>
    </section>
  );
}
