"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { Bookmark, Check, ChevronRight, Clock, Loader2, Sparkles, Ticket, Zap } from "lucide-react";
import {
  StorefrontApiError,
  formatVnd,
  sfFetch,
  type PublicVoucherClaimResponse,
  type PublicVoucherItem,
  type PublicVoucherWalletResponse,
} from "@/lib/api";
import { primeSoundEngine } from "@/lib/sound-effects";
import { emitTapRippleFrom } from "@/lib/tap-ripple";
import { useCelebration } from "./celebration-fireworks-provider";
import { RevealGrid } from "./reveal-grid";
import { SparkleBurst } from "./sparkle-burst";
import { PENDING_VOUCHER_CLAIM_KEY, useStorefront } from "./storefront-provider";
import { VoucherAuroraStage } from "./voucher-aurora-stage";
import { VoucherDetailModal } from "./voucher-detail-modal";

interface VoucherWalletProps {
  subtotalVnd: number;
  locationId?: string | null;
  appliedCode?: string | null;
  onApplyCode?: (code: string) => void;
  onRemoveCode?: () => void;
  layout?: "stack" | "compact" | "grid";
  title?: string;
  hideWhenEmpty?: boolean;
  /** Holds the wallet's place while it loads, so the sections below do not jump. */
  reserveSpace?: boolean;
  testId?: string;
}

export const VOUCHER_COUNTDOWN_WINDOW_MS = 6 * 60 * 60 * 1000;

export function splitVoucherCountdown(msRemaining: number): [string, string, string] {
  const totalSec = Math.max(0, Math.floor(msRemaining / 1000));
  const hrs = Math.floor(totalSec / 3600);
  const mins = Math.floor((totalSec % 3600) / 60);
  const secs = totalSec % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  return [pad(hrs), pad(mins), pad(secs)];
}

function FourPointStar({
  className,
  style,
}: {
  className?: string;
  style?: React.CSSProperties;
}) {
  return (
    <svg
      viewBox="0 0 16 16"
      fill="currentColor"
      aria-hidden="true"
      style={style}
      className={className}
    >
      <path d="M8 0L9.75 6.25L16 8L9.75 9.75L8 16L6.25 9.75L0 8L6.25 6.25L8 0Z" />
    </svg>
  );
}

export interface HolographicVoucherTicketProps {
  v: PublicVoucherItem;
  isApplied: boolean;
  isExhausted: boolean;
  isSaved: boolean;
  isUsed: boolean;
  isJustStamped: boolean;
  isBusy: boolean;
  burstKey: number;
  remainingMs: number;
  showCountdown: boolean;
  subtotalVnd: number;
  onStage: boolean;
  hasApplyHandler: boolean;
  onApplyOrRemove: (v: PublicVoucherItem, originEl?: HTMLElement | null) => void;
  onClaim: (v: PublicVoucherItem, applyAfterClaim: boolean, originEl?: HTMLElement | null) => void;
  onOpenCart: () => void;
  onOpenDetail: (v: PublicVoucherItem) => void;
}

export function HolographicVoucherTicket({
  v,
  isApplied,
  isExhausted,
  isSaved,
  isUsed,
  isJustStamped,
  isBusy,
  burstKey,
  remainingMs,
  showCountdown,
  subtotalVnd,
  onStage,
  hasApplyHandler,
  onApplyOrRemove,
  onClaim,
  onOpenCart,
  onOpenDetail,
}: HolographicVoucherTicketProps) {
  const tiltRef = useRef<HTMLDivElement | null>(null);
  const rafRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (rafRef.current !== null) window.cancelAnimationFrame(rafRef.current);
    };
  }, []);

  const handlePointerMove = useCallback(
    (e: React.MouseEvent<HTMLDivElement>) => {
      if (isExhausted) return;
      const el = tiltRef.current;
      if (!el) return;
      const clientX = e.clientX;
      const clientY = e.clientY;
      if (rafRef.current !== null) return;
      rafRef.current = window.requestAnimationFrame(() => {
        rafRef.current = null;
        const rect = el.getBoundingClientRect();
        if (rect.width <= 0 || rect.height <= 0) return;
        const relX = (clientX - rect.left) / rect.width;
        const relY = (clientY - rect.top) / rect.height;
        const tiltY = (relX - 0.5) * 4.2;
        const tiltX = (0.5 - relY) * 3.4;
        el.style.setProperty("--holo-x", `${Math.round(relX * 100)}%`);
        el.style.setProperty("--holo-y", `${Math.round(relY * 100)}%`);
        el.style.setProperty("--tilt-x", `${tiltX.toFixed(2)}deg`);
        el.style.setProperty("--tilt-y", `${tiltY.toFixed(2)}deg`);
      });
    },
    [isExhausted],
  );

  const handlePointerLeave = useCallback(() => {
    const el = tiltRef.current;
    if (!el) return;
    el.style.setProperty("--tilt-x", "0deg");
    el.style.setProperty("--tilt-y", "0deg");
  }, []);

  const hasFlashBeam = !isExhausted && v.is_flash;
  const hasBestBeam = !isExhausted && !hasFlashBeam && v.is_best_choice;
  const hasBeam = hasFlashBeam || hasBestBeam;

  const [hh, mm, ss] = showCountdown ? splitVoucherCountdown(remainingMs) : ["00", "00", "00"];

  const leftAccent = isExhausted
    ? "bg-[#94A3B8]"
    : v.is_flash
      ? "bg-gradient-to-b from-[#F59E0B] via-[#EA580C] to-[#D97706]"
      : "bg-gradient-to-b from-[#10B981] via-[#15803D] to-[#0F766E]";

  const badgeTone = isExhausted
    ? "bg-slate-100 text-slate-500 dark:bg-slate-800/60 dark:text-slate-400"
    : v.is_flash
      ? "bg-gradient-to-r from-[#FEF3C7] to-[#FFEDD5] text-[#9A3412] ring-1 ring-[#FDBA74]/60 dark:from-[#451A03] dark:to-[#7C2D12] dark:text-[#FDE68A] dark:ring-[#F59E0B]/45"
      : "bg-gradient-to-r from-[#E9F7EE] to-[#DCFCE7] text-[#0B5329] ring-1 ring-[#86EFAC]/60 dark:from-[#14532D] dark:to-[#065F46] dark:text-[#86EFAC] dark:ring-[#4ADE80]/35";

  const notchBg = onStage
    ? "bg-[#092719] border-[#22643E]/60"
    : "bg-[#F7FAF8] border-[#DCECE2] dark:bg-[#0B110E] dark:border-[#23342B]";

  const wrapperBeamClass = hasFlashBeam
    ? "sf-conic-beam-gold p-[1.5px] shadow-[0_14px_34px_-12px_rgba(245,158,11,0.48)]"
    : hasBestBeam
      ? "sf-conic-beam-emerald p-[1.5px] shadow-[0_14px_34px_-12px_rgba(16,185,129,0.44)]"
      : isApplied && !isExhausted
        ? "bg-gradient-to-r from-[#15803D] via-[#34D399] to-[#0F766E] p-[1.5px] shadow-[0_12px_28px_-12px_rgba(21,128,61,0.42)]"
        : isExhausted
          ? "bg-[#CBD5E1]/80 p-[1px] dark:bg-[#334155]/70"
          : isSaved
            ? "bg-gradient-to-br from-[#86EFAC] to-[#A7DCBA] p-[1px] dark:from-[#22C55E]/45 dark:to-[#10B981]/30"
            : "bg-[#DCECE2] p-[1px] hover:bg-[#86EFAC] dark:bg-[#2A4034] dark:hover:bg-[#34D399]/50";

  return (
    <div
      ref={tiltRef}
      onMouseMove={handlePointerMove}
      onMouseLeave={handlePointerLeave}
      data-testid={`voucher-ticket-${v.coupon_code}`}
      data-voucher-state={v.claim_state}
      data-conic-beam={hasFlashBeam ? "gold" : hasBestBeam ? "emerald" : "none"}
      className={`group relative rounded-2xl ${
        isExhausted
          ? "opacity-80"
          : "sf-voucher-tilt hover:shadow-[0_18px_36px_-12px_rgba(16,185,129,0.38)]"
      } ${!isExhausted && !v.is_eligible && subtotalVnd > 0 ? "opacity-92" : ""} ${
        isJustStamped ? "sf-voucher-glow" : ""
      } ${wrapperBeamClass}`}
    >
      {/* Inner Card Shell with Subtle Guilloché Ticket Pattern */}
      <div
        className={`relative flex h-full overflow-hidden rounded-[14.5px] bg-white dark:bg-[#111D17] ${
          !isExhausted ? "sf-guilloche-bg" : ""
        } ${hasBeam ? "shadow-inner" : ""}`}
      >
        {/* Holographic 115deg Periodic Foil Sweep (active cards only) */}
        {!isExhausted ? (
          <>
            <span
              aria-hidden="true"
              className="sf-holo-foil pointer-events-none absolute inset-y-0 left-0 z-10 w-[44%]"
            />
            <span
              aria-hidden="true"
              className="sf-voucher-pointer-glow pointer-events-none absolute inset-0 z-10 opacity-0 transition-opacity duration-200 group-hover:opacity-100"
            />
          </>
        ) : null}

        {/* Realistic Editorial Diagonal Stamp on Exhausted Voucher */}
        {isExhausted ? (
          <div
            aria-hidden="true"
            data-testid={`voucher-exhausted-stamp-${v.coupon_code}`}
            className="pointer-events-none absolute right-2.5 top-2.5 z-20 -rotate-[10deg] rounded-md border-[1.5px] border-dashed border-slate-500/75 bg-white/90 px-2 py-0.5 text-[9px] font-black tracking-[0.09em] text-slate-600 shadow-2xs dark:border-slate-400/65 dark:bg-slate-900/90 dark:text-slate-300"
          >
            ĐÃ HẾT LƯỢT
          </div>
        ) : null}

        {/* Left Color Accent Strip */}
        <div className={`w-1.5 shrink-0 ${leftAccent}`} aria-hidden="true" />

        {/* Left Stub: Perforated Semicircle Notches + Floating Studio 3D Icon + 3 Twinkle Stars */}
        <div
          className={`relative flex shrink-0 flex-col items-center justify-center border-r border-dashed px-1.5 py-2.5 text-center sm:px-2 sm:py-3 ${
            onStage ? "w-[82px] min-[390px]:w-[92px] sm:w-[104px]" : "w-[78px] min-[390px]:w-[88px] sm:w-[94px]"
          } ${
            isExhausted
              ? "border-slate-300 bg-slate-50 dark:border-slate-700 dark:bg-[#141E19]"
              : v.is_flash
                ? "border-[#FCD34D] bg-gradient-to-b from-[#FFFDF4] to-[#FEF3C7]/45 dark:border-[#D97706]/50 dark:from-[#1B1810] dark:to-[#161E19]"
                : "border-[#A7DCBA] bg-gradient-to-b from-[#F5FCF8] to-[#E9F7EE]/65 dark:border-[#2E5942] dark:from-[#14231B] dark:to-[#101C16]"
          }`}
        >
          {/* Perforated Semicircle Punch Holes */}
          <span
            aria-hidden="true"
            className={`pointer-events-none absolute -right-[7.5px] -top-[7.5px] z-20 h-3.5 w-3.5 rounded-full border ${notchBg}`}
          />
          <span
            aria-hidden="true"
            className={`pointer-events-none absolute -bottom-[7.5px] -right-[7.5px] z-20 h-3.5 w-3.5 rounded-full border ${notchBg}`}
          />

          {/* Floating 3D Icon Pedestal (Pure #FFFFFF .product-media-stage) + 3 Twinkle Stars */}
          <div className="relative">
            {!isExhausted ? (
              <>
                <FourPointStar
                  className="sf-star-twinkle pointer-events-none absolute -right-2 -top-1.5 z-20 h-3 w-3 text-[#F59E0B] drop-shadow-[0_0_4px_rgba(253,230,138,0.85)]"
                  style={{ animationDelay: "0s" }}
                />
                <FourPointStar
                  className="sf-star-twinkle pointer-events-none absolute -left-2 top-2 z-20 h-2.5 w-2.5 text-[#10B981] drop-shadow-[0_0_4px_rgba(52,211,153,0.75)]"
                  style={{ animationDelay: "0.85s" }}
                />
                <FourPointStar
                  className="sf-star-twinkle pointer-events-none absolute -bottom-1 -right-1.5 z-20 h-2 w-2 text-[#FBBF24]"
                  style={{ animationDelay: "1.65s" }}
                />
              </>
            ) : null}

            <div
              className={`product-media-stage flex h-11 w-11 items-center justify-center overflow-hidden rounded-2xl border border-[#E3EDE7] p-1 shadow-[0_6px_14px_-6px_rgba(14,36,25,0.22)] min-[390px]:h-12 min-[390px]:w-12 sm:h-14 sm:w-14 sm:p-1.5 ${
                isExhausted ? "grayscale opacity-65" : "sf-float-gentle"
              }`}
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={v.icon_url || "/images/voucher-icons/emerald-percent.webp"}
                alt={v.title}
                width={56}
                height={56}
                className="h-full w-full object-contain"
                loading="lazy"
              />
            </div>
          </div>

          <span
            className={`mt-1.5 inline-flex items-center justify-center whitespace-nowrap rounded-lg px-1.5 py-0.5 text-[11px] font-black tracking-tight tabular-nums sm:mt-2 sm:px-2 sm:text-xs ${badgeTone}`}
          >
            {v.discount_badge_vi}
          </span>
        </div>

        {/* Right Body: Luxury Tags, Title, Conditions, Segmented Countdown, Detail Trigger & Touch-Safe CTA */}
        <div className="relative z-10 flex min-w-0 flex-1 flex-col justify-between gap-1.5 p-2.5 sm:gap-2 sm:p-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-1 pr-1">
              {!isExhausted && v.is_best_choice && (v.is_eligible || subtotalVnd === 0) ? (
                <span
                  data-testid={`voucher-best-badge-${v.coupon_code}`}
                  className="relative sf-badge-sheen inline-flex items-center gap-0.5 whitespace-nowrap rounded-full bg-gradient-to-r from-[#0B5329] via-[#15803D] to-[#0F766E] px-2 py-0.5 text-[9.5px] font-bold text-white shadow-2xs"
                >
                  <Sparkles className="h-2.5 w-2.5 shrink-0 text-[#FDE68A]" aria-hidden="true" />
                  Tiết kiệm tốt nhất
                </span>
              ) : null}
              {!isExhausted && v.is_flash ? (
                <span className="relative sf-badge-sheen inline-flex items-center gap-0.5 whitespace-nowrap rounded-full bg-gradient-to-r from-[#FEF3C7] to-[#FFEDD5] px-2 py-0.5 text-[9.5px] font-extrabold text-[#9A3412] ring-1 ring-[#FDBA74]/60 dark:from-[#451A03] dark:to-[#7C2D12] dark:text-[#FDE68A]">
                  <Zap className="h-2.5 w-2.5 shrink-0 fill-current" aria-hidden="true" />
                  Khung giờ vàng
                </span>
              ) : null}
              {isSaved && !isApplied && !isExhausted ? (
                <span className="inline-flex items-center gap-0.5 whitespace-nowrap rounded-full bg-[#E9F7EE] px-2 py-0.5 text-[9.5px] font-bold text-[#0B5329] dark:bg-[#14532D]/50 dark:text-[#86EFAC]">
                  Trong ví của bạn
                </span>
              ) : null}
            </div>

            <p
              className={`mt-1 line-clamp-1 text-[13px] font-extrabold leading-snug ${
                isExhausted
                  ? "pr-20 text-slate-600 dark:text-slate-300"
                  : "text-[#0E2419] dark:text-[#F1F7F4]"
              }`}
              title={v.title}
            >
              {v.title}
            </p>
            <p className="mt-0.5 text-[10.5px] leading-snug text-[#5D7367] dark:text-[#9BB5A6]">
              {v.condition_summary_vi}
            </p>

            {/* Segmented Digital Countdown Tiles — ONLY time remaining, NEVER remaining quantity! */}
            {showCountdown ? (
              <div
                data-testid={`voucher-countdown-${v.coupon_code}`}
                className="mt-1 inline-flex items-center gap-1 whitespace-nowrap text-[9.5px] font-bold text-[#9A3412] sm:mt-1.5 sm:text-[10px] dark:text-[#FDE68A]"
              >
                <Clock className="h-3 w-3 shrink-0 text-[#D97706] dark:text-[#FBBF24]" aria-hidden="true" />
                <span className="hidden min-[380px]:inline">Kết thúc sau</span>
                <span className="inline-flex items-center gap-0.5 font-mono text-[10px] font-black tabular-nums sm:text-[10.5px]">
                  <span className="rounded-md border border-[#FDBA74] bg-[#FFF7ED] px-1 py-0.5 text-[#9A3412] shadow-2xs sm:px-1.5 dark:border-[#F59E0B]/50 dark:bg-[#3B1D06] dark:text-[#FDE68A]">
                    {hh}
                  </span>
                  <span className="sf-colon-blink text-[#D97706] dark:text-[#FBBF24]" aria-hidden="true">
                    :
                  </span>
                  <span className="rounded-md border border-[#FDBA74] bg-[#FFF7ED] px-1 py-0.5 text-[#9A3412] shadow-2xs sm:px-1.5 dark:border-[#F59E0B]/50 dark:bg-[#3B1D06] dark:text-[#FDE68A]">
                    {mm}
                  </span>
                  <span className="sf-colon-blink text-[#D97706] dark:text-[#FBBF24]" aria-hidden="true">
                    :
                  </span>
                  <span className="rounded-md border border-[#FDBA74] bg-[#FFF7ED] px-1 py-0.5 text-[#9A3412] shadow-2xs sm:px-1.5 dark:border-[#F59E0B]/50 dark:bg-[#3B1D06] dark:text-[#FDE68A]">
                    {ss}
                  </span>
                </span>
              </div>
            ) : null}
          </div>

          <div className="flex items-center justify-between gap-1.5 pt-0.5 sm:gap-2">
            <div className="flex min-w-0 items-center gap-1.5 overflow-hidden sm:flex-wrap sm:gap-x-2">
              {isExhausted ? (
                <span className="truncate font-mono text-[10px] font-bold text-slate-500 sm:text-[10.5px] dark:text-slate-400">
                  {v.coupon_code}
                </span>
              ) : v.is_eligible && v.estimated_discount_vnd > 0 ? (
                <span className="truncate whitespace-nowrap text-[10.5px] font-extrabold text-[#15803D] tabular-nums sm:text-[11px] dark:text-[#4ADE80]">
                  Giảm {formatVnd(v.estimated_discount_vnd)}
                </span>
              ) : !v.is_eligible && v.amount_needed_vnd > 0 ? (
                <span className="truncate whitespace-nowrap text-[10px] font-semibold text-[#B45309] tabular-nums sm:text-[10.5px] dark:text-[#FCD34D]">
                  Thêm {formatVnd(v.amount_needed_vnd)}
                </span>
              ) : (
                <span className="truncate whitespace-nowrap font-mono text-[10px] font-bold tracking-wide text-[#3E5649] sm:text-[10.5px] dark:text-[#B3CCC0]">
                  {v.coupon_code}
                </span>
              )}

              {/* Subtle Detail Modal Trigger */}
              <button
                type="button"
                data-testid={`voucher-detail-btn-${v.coupon_code}`}
                onClick={() => onOpenDetail(v)}
                className="inline-flex shrink-0 items-center gap-0.5 whitespace-nowrap text-[10px] font-bold text-[#15803D] underline-offset-2 transition hover:text-[#0B5329] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] sm:text-[10.5px] dark:text-[#6EE7B7] dark:hover:text-[#A7F3D0]"
              >
                <span>Chi tiết</span>
                <ChevronRight className="h-3 w-3 shrink-0" aria-hidden="true" />
              </button>
            </div>

            {/* Action CTA + 14-Ray Claim Celebration SparkleBurst */}
            <div className="relative shrink-0">
              <SparkleBurst triggerKey={burstKey} />

              {isExhausted ? (
                <button
                  type="button"
                  disabled
                  data-testid={`voucher-exhausted-btn-${v.coupon_code}`}
                  className="inline-flex min-h-[34px] shrink-0 cursor-not-allowed items-center whitespace-nowrap rounded-full border border-slate-300 bg-slate-100 px-3 text-[11px] font-bold text-slate-500 dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-400"
                >
                  Mã đã hết
                </button>
              ) : isUsed ? (
                <button
                  type="button"
                  disabled
                  data-testid={`voucher-used-btn-${v.coupon_code}`}
                  className="inline-flex min-h-[34px] shrink-0 cursor-not-allowed items-center whitespace-nowrap rounded-full border border-[#CBD5E1] bg-slate-50 px-3 text-[11px] font-bold text-slate-500 dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-400"
                >
                  Đã sử dụng
                </button>
              ) : hasApplyHandler ? (
                <button
                  type="button"
                  data-testid={`voucher-apply-btn-${v.coupon_code}`}
                  disabled={isBusy || (!isApplied && isSaved && !v.is_eligible && subtotalVnd > 0)}
                  onClick={(e) => onApplyOrRemove(v, e.currentTarget)}
                  className={`inline-flex min-h-[34px] shrink-0 items-center gap-1 whitespace-nowrap rounded-full px-3.5 text-[11px] font-extrabold transition active:scale-[0.95] disabled:cursor-not-allowed disabled:opacity-45 ${
                    isApplied
                      ? "sf-voucher-stamp border border-[#15803D] bg-[#E9F7EE] text-[#0B5329] dark:border-[#4ADE80]/60 dark:bg-[#14532D]/60 dark:text-[#BBF7D0]"
                      : "sf-btn-sheen bg-gradient-to-r from-[#15803D] via-[#16A34A] to-[#0F766E] text-white shadow-[0_6px_16px_-6px_rgba(16,185,129,0.72)] hover:brightness-105"
                  }`}
                >
                  {isBusy ? (
                    <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                  ) : isApplied ? (
                    <>
                      <Check className="h-3 w-3 shrink-0" aria-hidden="true" />
                      Đang áp dụng
                    </>
                  ) : isSaved ? (
                    "Áp dụng"
                  ) : v.is_eligible || subtotalVnd === 0 ? (
                    "Lưu & Dùng"
                  ) : (
                    "Lưu"
                  )}
                </button>
              ) : isSaved ? (
                <button
                  type="button"
                  data-testid={`voucher-saved-btn-${v.coupon_code}`}
                  onClick={onOpenCart}
                  title="Đã lưu vào ví ưu đãi — bấm để mở giỏ hàng dùng ngay"
                  className="sf-voucher-stamp inline-flex min-h-[34px] shrink-0 items-center gap-1 whitespace-nowrap rounded-full border border-[#15803D] bg-[#E9F7EE] px-3.5 text-[11px] font-extrabold text-[#0B5329] transition hover:bg-[#DCFCE7] dark:border-[#4ADE80]/60 dark:bg-[#14532D]/60 dark:text-[#BBF7D0]"
                >
                  <Check className="h-3 w-3 shrink-0 text-[#15803D] dark:text-[#4ADE80]" aria-hidden="true" />
                  Đã lưu
                </button>
              ) : (
                <button
                  type="button"
                  disabled={isBusy}
                  data-testid={`voucher-claim-btn-${v.coupon_code}`}
                  onClick={(e) => onClaim(v, false, e.currentTarget)}
                  className="sf-btn-sheen inline-flex min-h-[34px] shrink-0 items-center gap-1 whitespace-nowrap rounded-full bg-gradient-to-r from-[#15803D] via-[#16A34A] to-[#0F766E] px-4 text-[11px] font-extrabold text-white shadow-[0_6px_16px_-6px_rgba(16,185,129,0.75)] transition hover:brightness-105 active:scale-[0.95] disabled:opacity-50"
                >
                  {isBusy ? <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" /> : null}
                  Lưu
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export function VoucherWallet({
  subtotalVnd,
  locationId = null,
  appliedCode = null,
  onApplyCode,
  onRemoveCode,
  layout = "compact",
  title = "Kho Voucher Đặc Quyền — Lưu 1 Chạm, Giảm Tức Thì",
  hideWhenEmpty = true,
  reserveSpace = false,
  testId = "sf-voucher-wallet",
}: VoucherWalletProps) {
  const router = useRouter();
  const pathname = usePathname();
  const { customer, showToast, voucherRefreshTick, bumpVoucherRefresh } = useStorefront();
  const { fireConfettiBurst, fireTetFireworks } = useCelebration();

  const [data, setData] = useState<PublicVoucherWalletResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [serverOffsetMs, setServerOffsetMs] = useState(0);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [busyCode, setBusyCode] = useState<string | null>(null);
  const [stampedCode, setStampedCode] = useState<string | null>(null);
  const [burstByCode, setBurstByCode] = useState<Record<string, number>>({});
  const [detailCode, setDetailCode] = useState<string | null>(null);

  const normalizedApplied = (appliedCode ?? "").trim().toUpperCase();
  const customerKey = customer?.customer_id ?? "guest";

  useEffect(() => {
    let active = true;
    const ctrl = new AbortController();
    const qs = new URLSearchParams({ subtotal_vnd: String(Math.max(0, Math.round(subtotalVnd))) });
    if (locationId) qs.set("location_id", locationId);

    sfFetch<PublicVoucherWalletResponse>(`vouchers?${qs.toString()}`, { signal: ctrl.signal })
      .then((res) => {
        if (!active || ctrl.signal.aborted) return;
        setData(res);
        const srvMs = Date.parse(res.server_now);
        if (Number.isFinite(srvMs)) {
          setServerOffsetMs(srvMs - Date.now());
          setNowMs(srvMs);
        } else {
          setNowMs(Date.now());
        }
      })
      .catch(() => {
        if (active && !ctrl.signal.aborted) setData(null);
      })
      .finally(() => {
        if (active && !ctrl.signal.aborted) setLoading(false);
      });

    return () => {
      active = false;
      ctrl.abort();
    };
  }, [subtotalVnd, locationId, customerKey, voucherRefreshTick]);

  const rawVouchers = useMemo(() => data?.vouchers ?? [], [data]);
  const hasAnyVouchers = rawVouchers.length > 0;

  useEffect(() => {
    if (!hasAnyVouchers) return;
    const timer = window.setInterval(() => {
      setNowMs(Date.now() + serverOffsetMs);
    }, 1000);
    return () => window.clearInterval(timer);
  }, [hasAnyVouchers, serverOffsetMs]);

  const liveVouchers = useMemo(() => {
    return rawVouchers.filter((v) => {
      const endMs = Date.parse(v.ends_at);
      if (Number.isFinite(endMs) && nowMs >= endMs) {
        return false;
      }
      return true;
    });
  }, [rawVouchers, nowMs]);

  const detailVoucher = useMemo(
    () => (detailCode ? liveVouchers.find((v) => v.coupon_code === detailCode) ?? null : null),
    [detailCode, liveVouchers],
  );

  const triggerCelebration = useCallback(
    (code: string, originEl?: HTMLElement | null) => {
      setStampedCode(code);
      setBurstByCode((prev) => ({ ...prev, [code]: (prev[code] ?? 0) + 1 }));
      fireConfettiBurst(originEl ?? null);
      fireTetFireworks("lucky", originEl);
    },
    [fireConfettiBurst, fireTetFireworks],
  );

  const updateLocalVoucher = useCallback(
    (code: string, updater: (prev: PublicVoucherItem) => PublicVoucherItem | null) => {
      setData((prev) => {
        if (!prev) return prev;
        const nextList: PublicVoucherItem[] = [];
        for (const item of prev.vouchers) {
          if (item.coupon_code !== code) {
            nextList.push(item);
            continue;
          }
          const updated = updater(item);
          if (updated !== null) nextList.push(updated);
        }
        return { ...prev, vouchers: nextList };
      });
    },
    [],
  );

  const claimVoucher = useCallback(
    async (v: PublicVoucherItem, applyAfterClaim: boolean, originEl?: HTMLElement | null) => {
      if (busyCode) return;
      emitTapRippleFrom(originEl);
      if (!customer) {
        try {
          window.sessionStorage.setItem(PENDING_VOUCHER_CLAIM_KEY, v.coupon_code);
        } catch {
          // Ignore storage unavailability
        }
        showToast("Đăng nhập để lưu voucher vào ví ưu đãi của bạn.", "success");
        const qs = typeof window !== "undefined" ? window.location.search : "";
        const currentUrl = `${pathname || "/"}${qs}`;
        router.push(`/login?next=${encodeURIComponent(currentUrl)}`);
        return;
      }

      primeSoundEngine();
      setBusyCode(v.coupon_code);
      try {
        const res = await sfFetch<PublicVoucherClaimResponse>(
          `vouchers/${encodeURIComponent(v.coupon_code)}/claim`,
          { method: "POST" },
        );
        triggerCelebration(v.coupon_code, originEl);
        updateLocalVoucher(v.coupon_code, (prev) => ({
          ...prev,
          claim_state: res.claim_state,
          is_exhausted: false,
          claimed_at: res.claimed_at,
        }));
        bumpVoucherRefresh();
        if (applyAfterClaim && onApplyCode && res.claim_state === "SAVED" && (v.is_eligible || subtotalVnd === 0)) {
          onApplyCode(v.coupon_code);
          showToast(`Đã lưu và áp dụng mã ${v.coupon_code}.`, "success");
        } else {
          showToast(res.message_vi || `Đã lưu voucher ${v.coupon_code} vào ví ưu đãi.`, "success");
        }
      } catch (err) {
        if (err instanceof StorefrontApiError) {
          if (err.code === "VOUCHER_EXHAUSTED" || err.status === 409) {
            updateLocalVoucher(v.coupon_code, (prev) => ({
              ...prev,
              claim_state: "EXHAUSTED",
              is_exhausted: true,
              is_eligible: false,
              is_best_choice: false,
            }));
            showToast("Mã voucher này vừa hết số lượng phát hành.", "error");
            return;
          }
          if (err.code === "VOUCHER_EXPIRED" || err.status === 410) {
            updateLocalVoucher(v.coupon_code, () => null);
            showToast("Voucher này vừa hết thời gian hiệu lực.", "error");
            return;
          }
          showToast(err.message, "error");
        } else {
          showToast("Không thể lưu voucher lúc này. Vui lòng thử lại.", "error");
        }
      } finally {
        setBusyCode(null);
      }
    },
    [
      busyCode,
      customer,
      showToast,
      pathname,
      router,
      triggerCelebration,
      updateLocalVoucher,
      bumpVoucherRefresh,
      onApplyCode,
      subtotalVnd,
    ],
  );

  const handleApplyOrRemove = useCallback(
    (v: PublicVoucherItem, originEl?: HTMLElement | null) => {
      if (normalizedApplied === v.coupon_code) {
        onRemoveCode?.();
        return;
      }
      if (v.claim_state === "EXHAUSTED" || v.is_exhausted || v.claim_state === "USED") return;
      if (v.claim_state === "CAN_CLAIM") {
        void claimVoucher(v, true, originEl);
        return;
      }
      if (!v.is_eligible && subtotalVnd > 0) return;
      triggerCelebration(v.coupon_code, originEl);
      onApplyCode?.(v.coupon_code);
    },
    [normalizedApplied, onRemoveCode, claimVoucher, subtotalVnd, triggerCelebration, onApplyCode],
  );

  const handleOpenCart = useCallback(() => {
    router.push("/cart");
  }, [router]);

  if (loading && !data) {
    if (reserveSpace) {
      return (
        <div
          aria-hidden="true"
          className="h-[248px] animate-pulse rounded-3xl border border-[#D5E8DC] bg-[#E9F7EE] lg:h-[274px]"
        />
      );
    }
    if (hideWhenEmpty) return null;
    return (
      <div className="space-y-2 rounded-2xl border border-[#E3EDE7] bg-white p-4">
        <div className="h-4 w-36 animate-pulse rounded bg-[#E9F7EE]" />
        <div className="grid gap-2.5 sm:grid-cols-2">
          <div className="h-24 animate-pulse rounded-xl bg-[#F4FAF6]" />
          <div className="h-24 animate-pulse rounded-xl bg-[#F4FAF6]" />
        </div>
      </div>
    );
  }

  if (liveVouchers.length === 0) {
    if (hideWhenEmpty) return null;
    return (
      <div className="rounded-xl border border-dashed border-[#CBEAD6] bg-[#F7FAF8] px-3.5 py-3 text-xs text-[#5D7367]">
        Hiện chưa có mã giảm giá nào đang mở cho chi nhánh này.
      </div>
    );
  }

  const appliedVoucher = liveVouchers.find((v) => v.coupon_code === normalizedApplied);
  const savedCount = liveVouchers.filter((v) => v.claim_state === "SAVED").length;
  const isShowcaseGrid = layout === "grid";

  const ticketGrid = (
    <RevealGrid
      className={
        isShowcaseGrid
          ? "grid gap-3.5 sm:grid-cols-2 lg:grid-cols-3"
          : layout === "stack"
            ? "grid grid-cols-1 gap-2.5"
            : "grid gap-3 sm:grid-cols-2"
      }
    >
      {liveVouchers.map((v) => {
        const isApplied = normalizedApplied === v.coupon_code;
        const isExhausted = v.claim_state === "EXHAUSTED" || v.is_exhausted;
        const isSaved = v.claim_state === "SAVED";
        const isUsed = v.claim_state === "USED";
        const isJustStamped = stampedCode === v.coupon_code && (isApplied || isSaved);
        const isBusy = busyCode === v.coupon_code;

        const endMs = Date.parse(v.ends_at);
        const remainingMs = Number.isFinite(endMs) ? Math.max(0, endMs - nowMs) : 0;
        const showCountdown =
          !isExhausted && remainingMs > 0 && (v.is_flash || remainingMs <= VOUCHER_COUNTDOWN_WINDOW_MS);

        return (
          <HolographicVoucherTicket
            key={v.coupon_code}
            v={v}
            isApplied={isApplied}
            isExhausted={isExhausted}
            isSaved={isSaved}
            isUsed={isUsed}
            isJustStamped={isJustStamped}
            isBusy={isBusy}
            burstKey={burstByCode[v.coupon_code] ?? 0}
            remainingMs={remainingMs}
            showCountdown={showCountdown}
            subtotalVnd={subtotalVnd}
            onStage={isShowcaseGrid}
            hasApplyHandler={Boolean(onApplyCode)}
            onApplyOrRemove={handleApplyOrRemove}
            onClaim={(item, apply, el) => void claimVoucher(item, apply, el)}
            onOpenCart={handleOpenCart}
            onOpenDetail={(item) => setDetailCode(item.coupon_code)}
          />
        );
      })}
    </RevealGrid>
  );

  const detailModalNode = (
    <VoucherDetailModal
      voucher={detailVoucher}
      subtotalVnd={subtotalVnd}
      isApplied={Boolean(detailVoucher && normalizedApplied === detailVoucher.coupon_code)}
      isBusy={Boolean(detailVoucher && busyCode === detailVoucher.coupon_code)}
      hasApplyHandler={Boolean(onApplyCode)}
      onClose={() => setDetailCode(null)}
      onClaim={(item, el) => void claimVoucher(item, false, el)}
      onApplyOrRemove={handleApplyOrRemove}
      onOpenCart={handleOpenCart}
    />
  );

  if (isShowcaseGrid) {
    return (
      <>
        <VoucherAuroraStage
          title={title}
          openCount={liveVouchers.length}
          savedCount={savedCount}
          appliedSavingsVnd={appliedVoucher?.estimated_discount_vnd}
          testId={testId}
        >
          {ticketGrid}
        </VoucherAuroraStage>
        {detailModalNode}
      </>
    );
  }

  return (
    <>
      <div data-testid={testId} className="space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <Ticket className="h-4 w-4 shrink-0 text-[#15803D]" aria-hidden="true" />
            <h3 className="text-xs font-extrabold uppercase tracking-wide text-[#0E2419]">{title}</h3>
            <span className="inline-flex items-center whitespace-nowrap rounded-full bg-[#E9F7EE] px-2 py-0.5 text-[10.5px] font-bold text-[#15803D] tabular-nums">
              {liveVouchers.length} mã
            </span>
            {savedCount > 0 ? (
              <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-full border border-[#B7E4C7] bg-white px-2 py-0.5 text-[10.5px] font-bold text-[#0B5329] tabular-nums">
                <Bookmark className="h-2.5 w-2.5 fill-[#15803D] text-[#15803D]" aria-hidden="true" />
                Đã lưu {savedCount}
              </span>
            ) : null}
          </div>
          {appliedVoucher && appliedVoucher.estimated_discount_vnd > 0 ? (
            <span
              data-testid="sf-voucher-savings-pill"
              className="sf-btn-sheen sf-voucher-stamp inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-gradient-to-r from-[#DCFCE7] to-[#FEF3C7] px-2.5 py-0.5 text-[11px] font-extrabold text-[#0B5329] ring-1 ring-[#86EFAC]/70 tabular-nums dark:from-[#14532D]/70 dark:to-[#451A03]/60 dark:text-[#FDE68A]"
            >
              <Sparkles className="h-3 w-3 shrink-0 text-[#15803D] dark:text-[#FDE68A]" aria-hidden="true" />
              Bạn tiết kiệm thêm {formatVnd(appliedVoucher.estimated_discount_vnd)}
            </span>
          ) : null}
        </div>

        {ticketGrid}
      </div>
      {detailModalNode}
    </>
  );
}
