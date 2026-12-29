"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ArrowRight, Gift, Sparkles } from "lucide-react";
import { isPageInSight, watchPageInSight } from "@/lib/page-in-sight";
import { buildCategoryUrl } from "@/lib/api";
import { setLixiStageOpen } from "@/lib/tet-lixi";
import { TetDragonPhoenixStage } from "@/components/tet-dragon-phoenix-stage";
import {
  TetBlossomBranch,
  TetHangingLantern,
  TetLixiCharm,
} from "@/components/tet-festive-charms";
import { TET_CATEGORY_NAME } from "@/components/tet-festive-showcase-banner";

export function Tet2027SeasonBanner({ storeName }: { storeName: string | null }) {
  const rootRef = useRef<HTMLElement | null>(null);
  const [paused, setPaused] = useState(false);

  // Pause video buffers whenever the hero scrolls out of view or the tab is hidden.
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

  const pickupText = storeName ? `nhận tại ${storeName}` : "nhận tại cơ sở gần bạn";

  return (
    <section
      ref={rootRef}
      aria-label="Chương trình Chào Xuân Đinh Mùi Tết 2027"
      data-testid="sf-tet-2027-banner"
      className={`rounded-2xl border border-[#F5D07A]/35 bg-[#190507] shadow-[0_16px_42px_rgba(45,6,12,0.32)] md:rounded-3xl ${
        paused ? "sf-seasonal-paused" : ""
      }`}
    >
      {/* The pieces that reach a corner are rounded one by one. Clipping the whole banner to a rounded
          shape makes the graphics card redraw all of it separately on every frame of the video. */}
      {/* Desktop / tablet: full-bleed seamless looping Tet 2027 Dragon-Phoenix cinema stage */}
      <div className="relative hidden h-[364px] overflow-hidden md:block lg:h-[412px] xl:h-[444px]">
        <div className="absolute inset-0 z-0">
          <TetDragonPhoenixStage
            variant="desktop"
            alt="Đại cảnh Rồng Bay Phượng Múa rực rỡ chào Xuân Đinh Mùi Tết 2027 cùng đèn lồng đỏ, hoa đào và hoa mai"
            surfaceClassName="bg-transparent"
            mediaClassName="rounded-r-[23px]"
            pausedOverride={paused}
            fetchPriority="high"
          />
        </div>

        {/* Left readability veil color-matched to deep imperial crimson-obsidian (#190507) */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-10 rounded-[23px]"
          style={{
            background:
              "linear-gradient(90deg, #190507 0%, #190507 32%, rgba(25, 5, 7, 0.88) 43%, rgba(25, 5, 7, 0.34) 54%, rgba(25, 5, 7, 0) 64%)",
          }}
        />

        {/* Subtle warm golden imperial top accent hairline */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-5 top-0 z-20 h-[1.5px]"
          style={{
            background:
              "linear-gradient(90deg, rgba(245, 208, 122, 0.12) 0%, rgba(253, 230, 138, 0.55) 36%, rgba(245, 158, 11, 0.22) 72%, transparent 100%)",
          }}
        />

        {/* Swaying imperial spring decorations ("rung rinh") positioned clear of headline & dragon */}
        <TetBlossomBranch
          variant="mai"
          side="left"
          className="absolute -left-2 -top-2 z-20 h-16 w-28 opacity-90 lg:h-20 lg:w-36"
        />
        <TetHangingLantern
          size="md"
          className="absolute left-[43%] -top-1 z-20 hidden lg:block"
        />
        <TetHangingLantern
          size="sm"
          altPhase
          delaySec={-1.4}
          className="absolute left-[48.5%] -top-1 z-20 hidden xl:block"
        />

        <div className="relative z-20 flex h-full max-w-[600px] flex-col justify-center gap-4 px-8 lg:px-12">
          <div className="flex items-center gap-2.5">
            <span className="inline-flex w-fit items-center gap-1.5 rounded-full border border-[#F7D788]/60 bg-[#2A080D]/75 px-3.5 py-1 text-[12px] font-semibold tracking-wide text-[#FDE68A] shadow-[0_4px_14px_rgba(0,0,0,0.28)]">
              <Sparkles className="h-3.5 w-3.5 text-[#FCD34D]" aria-hidden="true" />
              Chào Xuân Đinh Mùi · Tết Đoàn Viên 2027
            </span>
            <TetLixiCharm label="Xuân" className="hidden h-8 w-6 sm:inline-flex" />
          </div>

          <h1 className="text-[28px] font-extrabold leading-[1.15] tracking-tight text-white drop-shadow-[0_2px_12px_rgba(0,0,0,0.52)] lg:text-[36px] xl:text-[38px]">
            Khai Xuân Rực Rỡ
            <span className="mt-0.5 block bg-gradient-to-r from-[#FFF3C4] via-[#FCD34D] to-[#F59E0B] bg-clip-text text-transparent drop-shadow-none">
              Đủ Đầy Lộc Tết Sum Vầy
            </span>
          </h1>

          <p className="max-w-[445px] text-[14px] leading-relaxed text-[#F5E6DE] drop-shadow-[0_1px_6px_rgba(0,0,0,0.48)] lg:text-[15px]">
            Sắm trọn bánh kẹo, giỏ quà biếu, đồ uống tiệc và nguyên liệu mâm cỗ đầu năm. Đặt trực tuyến nhanh chóng,{" "}
            {pickupText} hoặc giao tận nơi.
          </p>

          <div className="flex flex-wrap items-center gap-2.5 pt-0.5">
            <Link
              href={buildCategoryUrl(TET_CATEGORY_NAME)}
              className="sf-btn-sheen group inline-flex min-h-[44px] items-center gap-2 rounded-full bg-gradient-to-r from-[#C8102E] via-[#DC2626] to-[#B91C1C] px-5 text-sm font-bold text-white shadow-[0_8px_22px_rgba(200,16,46,0.46)] ring-1 ring-[#FDE68A]/45 transition hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FDE68A] focus-visible:ring-offset-2 focus-visible:ring-offset-[#190507]"
            >
              <Gift className="sf-tet-charm-bob h-4 w-4 text-[#FEF08A]" aria-hidden="true" />
              Sắm Quà Tết &amp; Đặc Sản
            </Link>
            <button
              type="button"
              data-testid="sf-open-lixi-hero"
              onClick={() => setLixiStageOpen(true)}
              className="tet-gold-button sf-btn-sheen"
            >
              <span aria-hidden="true" className="tet-lixi-badge">
                Lộc
              </span>
              Hái Lộc 3D
            </button>
            <Link
              href="/combos"
              className="inline-flex min-h-[44px] items-center gap-2 rounded-full border border-[#FDE68A]/45 bg-black/25 px-5 text-sm font-semibold text-[#FFFBEB] backdrop-blur-xs transition hover:border-[#FDE68A]/75 hover:bg-[#FDE68A]/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FDE68A]"
            >
              Xem bộ Combo &amp; Đồ uống
              <ArrowRight className="h-4 w-4 text-[#FDE68A]" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </div>

      {/* Mobile: compact high-impact Tet 2027 stage (<= 50% first viewport so shelves appear immediately below) */}
      <div className="md:hidden">
        <div className="relative rounded-t-[15px] bg-gradient-to-b from-[#2B080D] via-[#21060A] to-[#190507] px-3.5 pb-3.5 pt-3.5 sm:px-5 sm:pb-4 sm:pt-4">
          <TetHangingLantern size="sm" className="absolute right-1.5 top-0 z-10 opacity-90" />
          <div className="relative z-20 space-y-2 pr-7">
            <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-full border border-[#F7D788]/60 bg-[#2A080D]/80 px-2.5 py-0.5 text-[10.5px] font-semibold text-[#FDE68A]">
              <Sparkles className="h-3 w-3 shrink-0 text-[#FCD34D]" aria-hidden="true" />
              Xuân Đinh Mùi · Tết Đoàn Viên 2027
            </span>

            <h2 className="text-[19px] font-extrabold leading-[1.2] tracking-tight text-balance text-white min-[390px]:text-[21px] sm:text-[23px]">
              Khai Xuân Rực Rỡ
              <span className="mt-0.5 block bg-gradient-to-r from-[#FFF3C4] via-[#FCD34D] to-[#F59E0B] bg-clip-text text-transparent">
                Đủ Đầy Lộc Tết Sum Vầy
              </span>
            </h2>

            <p className="line-clamp-2 text-xs leading-relaxed text-[#F5E6DE]">
              Bánh kẹo, giỏ quà biếu, đồ uống tiệc và mâm cỗ đầu năm — đặt nhanh, {pickupText} hoặc giao tận nơi.
            </p>

            <div className="grid grid-cols-2 gap-2 pt-1">
              <Link
                href={buildCategoryUrl(TET_CATEGORY_NAME)}
                className="sf-btn-sheen group inline-flex min-h-[40px] items-center justify-center gap-1.5 whitespace-nowrap rounded-full bg-gradient-to-r from-[#C8102E] via-[#DC2626] to-[#B91C1C] px-3 text-xs font-bold text-white ring-1 ring-[#FDE68A]/45 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FDE68A]"
              >
                <Gift className="sf-tet-charm-bob h-3.5 w-3.5 shrink-0 text-[#FEF08A]" aria-hidden="true" />
                <span>Sắm Quà Tết</span>
              </Link>
              <Link
                href="/combos"
                className="inline-flex min-h-[40px] items-center justify-center gap-1 whitespace-nowrap rounded-full border border-[#FDE68A]/45 bg-black/25 px-3 text-xs font-semibold text-[#FFFBEB] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FDE68A]"
              >
                <span>Bộ Combo</span>
                <ArrowRight className="h-3.5 w-3.5 shrink-0 text-[#FDE68A]" aria-hidden="true" />
              </Link>
              <button
                type="button"
                data-testid="sf-open-lixi-hero-mobile"
                onClick={() => setLixiStageOpen(true)}
                className="tet-gold-button sf-btn-sheen col-span-2 text-[13px]"
              >
                <span aria-hidden="true" className="tet-lixi-badge">
                  Lộc
                </span>
                Hái Lộc 3D đầu xuân
              </button>
            </div>
          </div>
        </div>

        <div className="relative aspect-[21/9] w-full overflow-hidden border-t border-[#F5D07A]/25">
          <TetDragonPhoenixStage
            variant="mobile"
            alt="Đại cảnh Rồng Bay Phượng Múa rực rỡ chào Xuân Đinh Mùi Tết 2027 cùng đèn lồng đỏ, hoa đào và hoa mai"
            surfaceClassName="bg-transparent"
            mediaClassName="rounded-b-[15px]"
            pausedOverride={paused}
            fetchPriority="high"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-x-0 top-0 z-30 h-5 bg-gradient-to-b from-[#190507]/75 to-transparent"
          />
        </div>
      </div>
    </section>
  );
}
