"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Clock, Sparkles, Tag } from "lucide-react";
import {
  buildCategoryUrl,
  type ActivePromotionItem,
  type CategorySummary,
} from "@/lib/api";
import { getCategoryVisual } from "./category-illustrations";
import { ProductCard } from "./product-card";
import { RevealGrid } from "./reveal-grid";

function computeRemainingParts(endsAtIso: string) {
  const diff = new Date(endsAtIso).getTime() - Date.now();
  if (!Number.isFinite(diff) || diff <= 0) {
    return { expired: true, days: 0, hh: "00", mm: "00", ss: "00" };
  }
  const totalSec = Math.floor(diff / 1000);
  const days = Math.floor(totalSec / 86400);
  const hrs = Math.floor((totalSec % 86400) / 3600);
  const mins = Math.floor((totalSec % 3600) / 60);
  const secs = totalSec % 60;
  return {
    expired: false,
    days,
    hh: String(hrs).padStart(2, "0"),
    mm: String(mins).padStart(2, "0"),
    ss: String(secs).padStart(2, "0"),
  };
}

function PromotionCountdown({ endsAt }: { endsAt: string }) {
  const [rem, setRem] = useState(() => computeRemainingParts(endsAt));

  useEffect(() => {
    const timer = window.setInterval(() => {
      const next = computeRemainingParts(endsAt);
      setRem(next);
      if (next.expired) window.clearInterval(timer);
    }, 1000);
    return () => window.clearInterval(timer);
  }, [endsAt]);

  if (rem.expired) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-white px-3 py-1 text-xs font-semibold text-[#5D7367]">
        Đã kết thúc
      </span>
    );
  }

  return (
    <div
      className="flex items-center gap-1 text-xs font-extrabold tabular-nums text-[#0E2419]"
      aria-label="Thời gian còn lại của chương trình"
    >
      {rem.days > 0 ? (
        <span className="rounded-lg border border-[#EBD59E] bg-white px-2 py-1 text-[#8E560B] shadow-2xs dark:border-[#92400E]/50 dark:bg-[#231B0E] dark:text-[#FDE68A]">
          {rem.days} ngày
        </span>
      ) : null}
      <span className="rounded-lg border border-[#EBD59E] bg-white px-2 py-1 text-[#8E560B] shadow-2xs dark:border-[#92400E]/50 dark:bg-[#231B0E] dark:text-[#FDE68A]">
        {rem.hh}
      </span>
      <span className="text-[#C88A1E]">:</span>
      <span className="rounded-lg border border-[#EBD59E] bg-white px-2 py-1 text-[#8E560B] shadow-2xs dark:border-[#92400E]/50 dark:bg-[#231B0E] dark:text-[#FDE68A]">
        {rem.mm}
      </span>
      <span className="text-[#C88A1E]">:</span>
      <span className="rounded-lg border border-[#EBD59E] bg-white px-2 py-1 text-[#8E560B] shadow-2xs dark:border-[#92400E]/50 dark:bg-[#231B0E] dark:text-[#FDE68A]">
        {rem.ss}
      </span>
    </div>
  );
}

export function HomePromoBand({
  promotions,
  categories,
  excludedCategories,
}: {
  promotions: ActivePromotionItem[];
  categories: CategorySummary[];
  excludedCategories: string[];
}) {
  if (promotions.length > 0) {
    const promo = promotions[0];
    return (
      <section
        aria-label={`Chương trình ưu đãi ${promo.campaign_name}`}
        className="relative overflow-hidden rounded-3xl border border-[#E8D8B0] bg-gradient-to-br from-[#FCF9F0] via-[#FAF4E4] to-[#F3FAF6] p-4 shadow-[0_14px_34px_-18px_rgba(14,36,25,0.16)] dark:border-[#8C5B15]/45 dark:from-[#1B160D] dark:via-[#19170F] dark:to-[#101E17] sm:p-6"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-14 -top-14 h-52 w-52 rounded-full bg-[#F5D076]/25 blur-3xl dark:bg-[#F59E0B]/10"
        />
        <div className="relative z-10 grid items-center gap-5 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-4 xl:col-span-3">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#EBD59E] bg-white/95 px-3 py-1 text-[11px] font-bold text-[#8E560B] shadow-2xs dark:border-[#92400E]/50 dark:bg-[#2A1F0D] dark:text-[#FDE68A]">
              <Tag className="h-3.5 w-3.5 text-[#C88A1E]" aria-hidden="true" />
              Ưu đãi đang áp dụng
            </span>
            <h2 className="text-xl font-extrabold leading-tight tracking-tight text-[#0E2419] dark:text-[#FEF3C7] sm:text-2xl">
              {promo.campaign_name}
            </h2>
            {promo.description ? (
              <p className="text-xs leading-relaxed text-[#524A38] dark:text-[#DDD0B0]">{promo.description}</p>
            ) : null}
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#5C533D] dark:text-[#D5C7A4]">
                <Clock className="h-3.5 w-3.5 text-[#C88A1E]" aria-hidden="true" />
                Kết thúc sau:
              </span>
              <PromotionCountdown key={promo.ends_at} endsAt={promo.ends_at} />
            </div>
            <div className="pt-1">
              <Link
                href="/sale"
                className="sf-btn-sheen inline-flex h-10 items-center gap-1.5 rounded-full bg-gradient-to-r from-[#0F5D32] via-[#15803D] to-[#0F766E] px-5 text-xs font-bold text-white shadow-[0_10px_22px_-10px_rgba(15,93,50,0.65)] transition hover:brightness-105 active:scale-[0.97]"
              >
                <span>Xem tất cả ưu đãi</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
          </div>

          <RevealGrid className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 lg:col-span-8 xl:col-span-9">
            {promo.items.slice(0, 4).map((item) => (
              <ProductCard
                key={item.product_id}
                product={item}
                className="border-[#EBE0C4] hover:border-[#C88A1E]"
              />
            ))}
          </RevealGrid>
        </div>
      </section>
    );
  }

  // Honest Category Discovery banner when no time-bound online promo is active
  const discoveryCats = categories.filter((c) => !excludedCategories.includes(c.name));
  const showCats = discoveryCats.length > 0 ? discoveryCats.slice(0, 6) : categories.slice(0, 6);
  if (showCats.length === 0) return null;

  return (
    <section
      aria-label="Khám phá thêm nhóm sản phẩm"
      className="overflow-hidden rounded-3xl border border-[#D6EAD9] bg-gradient-to-r from-[#EEF8F1] via-[#F7FCF8] to-[#FFFDF5] p-5 dark:border-[#244130] dark:from-[#122219] dark:via-[#111B16] dark:to-[#1C1B12] sm:p-6"
    >
      <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="max-w-md space-y-1.5">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#E9F7EE] px-3 py-1 text-[11px] font-semibold text-[#15803D]">
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            Khám phá theo nhu cầu hằng ngày
          </span>
          <h2 className="text-lg font-extrabold tracking-tight text-[#0B5329] sm:text-xl">
            Đầy đủ gia vị, đồ hộp &amp; vật dụng thiết yếu cho gia đình
          </h2>
          <p className="text-xs leading-relaxed text-[#3E5649]">
            Chọn nhanh nhóm hàng bạn cần để xem chi tiết quy cách đóng gói và tồn khả dụng tại chi nhánh.
          </p>
        </div>

        <RevealGrid className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:flex lg:flex-wrap lg:justify-end">
          {showCats.map((cat) => {
            const vis = getCategoryVisual(cat.name);
            return (
              <Link
                key={cat.name}
                href={buildCategoryUrl(cat.name)}
                prefetch={false}
                className="sf-card-physics flex items-center gap-2 rounded-2xl border border-[#DCECE2] bg-white px-3 py-2 text-xs font-semibold text-[#0E2419] shadow-2xs hover:-translate-y-0.5 hover:border-[#15803D] hover:bg-[#E9F7EE]/50 hover:text-[#15803D]"
              >
                <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border p-0.5 ${vis.tileBg} ${vis.tileBorder}`}>
                  {vis.renderIcon("h-full w-full")}
                </span>
                <span className="truncate">{vis.shortLabel}</span>
                {cat.count > 0 ? (
                  <span className="shrink-0 text-[11px] font-medium text-[#5D7367] tabular-nums">
                    ({cat.count})
                  </span>
                ) : null}
              </Link>
            );
          })}
        </RevealGrid>
      </div>
    </section>
  );
}
