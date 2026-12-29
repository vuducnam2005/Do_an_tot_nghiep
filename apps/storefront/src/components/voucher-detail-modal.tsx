"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  CalendarClock,
  Check,
  Copy,
  Layers,
  Loader2,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Store,
  Tag,
  X,
  Zap,
} from "lucide-react";
import {
  formatDateTimeVi,
  formatVnd,
  type PublicVoucherItem,
} from "@/lib/api";

export interface VoucherDetailModalProps {
  voucher: PublicVoucherItem | null;
  subtotalVnd?: number;
  isApplied?: boolean;
  isBusy?: boolean;
  hasApplyHandler?: boolean;
  hideHubLink?: boolean;
  onClose: () => void;
  onClaim?: (v: PublicVoucherItem, originEl?: HTMLElement | null) => void;
  onApplyOrRemove?: (v: PublicVoucherItem, originEl?: HTMLElement | null) => void;
  onOpenCart?: () => void;
}

export function VoucherDetailModal({
  voucher,
  subtotalVnd = 0,
  isApplied = false,
  isBusy = false,
  hasApplyHandler = false,
  hideHubLink = false,
  onClose,
  onClaim,
  onApplyOrRemove,
  onOpenCart,
}: VoucherDetailModalProps) {
  const [copied, setCopied] = useState(false);
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!voucher) return;
    closeBtnRef.current?.focus();
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [voucher, onClose]);

  if (!voucher) return null;

  const isExhausted = voucher.claim_state === "EXHAUSTED" || voucher.is_exhausted;
  const isSaved = voucher.claim_state === "SAVED";
  const isUsed = voucher.claim_state === "USED";

  const handleCopyCode = async () => {
    try {
      await navigator.clipboard.writeText(voucher.coupon_code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Fallback noop if clipboard denied
    }
  };

  const statusMeta = isExhausted
    ? {
        label: "Đã hết lượt phát hành",
        pill: "border-slate-300 bg-slate-100 text-slate-600 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-300",
        dot: "bg-slate-400",
      }
    : isUsed
      ? {
          label: "Bạn đã sử dụng mã này",
          pill: "border-slate-300 bg-slate-100 text-slate-600 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-300",
          dot: "bg-slate-400",
        }
      : isSaved
        ? {
            label: "Đã lưu trong ví của bạn",
            pill: "border-[#86EFAC] bg-[#E9F7EE] text-[#0B5329] dark:border-[#34D399]/50 dark:bg-[#14532D]/60 dark:text-[#BBF7D0]",
            dot: "bg-[#15803D]",
          }
        : {
            label: "Đang mở lưu",
            pill: "border-[#F3D892] bg-[#FFFBEB] text-[#92400E] dark:border-[#F59E0B]/45 dark:bg-[#451A03]/60 dark:text-[#FDE68A]",
            dot: "bg-[#D97706]",
          };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="sf-voucher-detail-title"
      data-testid="sf-voucher-detail-modal"
      className="fixed inset-0 z-[85] flex items-end justify-center bg-[#071A11]/55 p-0 sm:items-center sm:p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="sf-modal-pop relative flex max-h-[92dvh] w-full max-w-lg flex-col overflow-hidden rounded-t-3xl border border-[#CBEAD6] bg-white shadow-[0_28px_64px_-16px_rgba(6,38,24,0.45)] dark:border-[#244032] dark:bg-[#111D17] sm:rounded-3xl">
        {/* Top Royal Botanical Emerald & Champagne Gold Header */}
        <div
          className={`relative shrink-0 overflow-hidden px-5 pb-5 pt-5 text-white sm:px-6 ${
            isExhausted
              ? "bg-gradient-to-br from-[#334155] via-[#475569] to-[#1E293B]"
              : voucher.is_flash
                ? "bg-gradient-to-br from-[#1A2E20] via-[#7C3A0B] to-[#B45309]"
                : "bg-gradient-to-br from-[#072C19] via-[#0F5D32] to-[#0E745A]"
          }`}
        >
          <span
            aria-hidden="true"
            className="pointer-events-none absolute -right-10 -top-10 h-36 w-36 rounded-full bg-[#FDE68A]/20 blur-2xl"
          />
          <button
            ref={closeBtnRef}
            type="button"
            onClick={onClose}
            aria-label="Đóng chi tiết voucher"
            data-testid="sf-voucher-detail-close"
            className="absolute right-4 top-4 z-20 inline-flex h-8 w-8 items-center justify-center rounded-full bg-white/15 text-white transition hover:bg-white/25 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>

          <div className="relative z-10 flex items-center gap-4 pr-9">
            {/* Pure Studio White 3D Icon Pedestal */}
            <div
              className={`product-media-stage flex h-[74px] w-[74px] shrink-0 items-center justify-center overflow-hidden rounded-2xl border border-white/50 p-2 shadow-lg ${
                isExhausted ? "grayscale opacity-80" : ""
              }`}
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={voucher.icon_url || "/images/voucher-icons/emerald-percent.webp"}
                alt={voucher.title}
                width={64}
                height={64}
                className="h-full w-full object-contain"
              />
            </div>

            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="inline-flex items-center rounded-lg bg-[#FEF08A] px-2.5 py-0.5 text-xs font-black text-[#0E2419] shadow-xs tabular-nums">
                  {voucher.discount_badge_vi}
                </span>
                {voucher.is_flash && !isExhausted ? (
                  <span className="inline-flex items-center gap-0.5 rounded-full bg-white/18 px-2 py-0.5 text-[10.5px] font-bold text-[#FEF3C7]">
                    <Zap className="h-3 w-3 fill-current" aria-hidden="true" />
                    Khung giờ vàng
                  </span>
                ) : null}
              </div>
              <h2
                id="sf-voucher-detail-title"
                className="mt-1.5 text-base font-extrabold leading-snug text-white sm:text-lg"
              >
                {voucher.title}
              </h2>
              {voucher.description ? (
                <p className="mt-1 line-clamp-2 text-xs text-white/85">{voucher.description}</p>
              ) : null}
            </div>
          </div>
        </div>

        {/* Scrollable Details Body */}
        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4 sm:px-6 sm:py-5">
          {/* Code Strip + Status Pill */}
          <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-2xl border border-[#DCECE2] bg-[#F7FBF8] px-3.5 py-3 dark:border-[#243B2E] dark:bg-[#15241C]">
            <div className="min-w-0">
              <span className="block text-[10.5px] font-semibold uppercase tracking-wide text-[#5D7367] dark:text-[#9BB5A6]">
                Mã ưu đãi
              </span>
              <span
                data-testid="sf-voucher-detail-code"
                className="font-mono text-base font-black tracking-wider text-[#0E2419] dark:text-[#ECFDF5]"
              >
                {voucher.coupon_code}
              </span>
            </div>

            <div className="flex items-center gap-2">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-bold ${statusMeta.pill}`}
              >
                <span className={`h-1.5 w-1.5 rounded-full ${statusMeta.dot}`} aria-hidden="true" />
                {statusMeta.label}
              </span>
              <button
                type="button"
                onClick={() => void handleCopyCode()}
                data-testid="sf-voucher-detail-copy"
                className="inline-flex h-8 items-center gap-1 rounded-full border border-[#B7E4C7] bg-white px-2.5 text-[11px] font-bold text-[#0B5329] transition hover:border-[#15803D] hover:bg-[#E9F7EE] active:scale-[0.95] dark:border-[#335442] dark:bg-[#192B21] dark:text-[#A7F3D0]"
              >
                {copied ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                    Đã chép
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                    Chép mã
                  </>
                )}
              </button>
            </div>
          </div>

          {/* Smart Cart Eligibility Banner (when subtotal known and voucher active) */}
          {!isExhausted && !isUsed && subtotalVnd > 0 ? (
            <div
              className={`rounded-2xl border px-3.5 py-2.5 text-xs font-semibold ${
                voucher.is_eligible
                  ? "border-[#86EFAC] bg-[#ECFDF5] text-[#0B5329] dark:border-[#34D399]/40 dark:bg-[#132C1E] dark:text-[#A7F3D0]"
                  : "border-[#F3D892] bg-[#FFFBEB] text-[#92400E] dark:border-[#F59E0B]/40 dark:bg-[#2A1D0A] dark:text-[#FDE68A]"
              }`}
            >
              {voucher.is_eligible
                ? `✓ Giỏ hàng hiện tại đủ điều kiện áp dụng${
                    voucher.estimated_discount_vnd > 0
                      ? ` — dự kiến giảm ${formatVnd(voucher.estimated_discount_vnd)}`
                      : ""
                  }.`
                : `Mua thêm ${formatVnd(voucher.amount_needed_vnd)} để mở khóa ưu đãi này.`}
            </div>
          ) : null}

          {/* Structured Conditions List (strictly NO remaining/total claim count numbers) */}
          <dl className="divide-y divide-[#EDF4EF] rounded-2xl border border-[#E3EDE7] bg-white px-4 text-xs dark:divide-[#203328] dark:border-[#243B2E] dark:bg-[#132019]">
            <div className="flex items-start justify-between gap-3 py-2.5">
              <dt className="flex items-center gap-1.5 text-[#5D7367] dark:text-[#9BB5A6]">
                <Tag className="h-3.5 w-3.5 shrink-0 text-[#15803D] dark:text-[#4ADE80]" aria-hidden="true" />
                Mức ưu đãi
              </dt>
              <dd className="text-right font-bold text-[#0E2419] dark:text-[#ECFDF5]">
                {voucher.discount_badge_vi}
                {voucher.max_discount_amount_vnd ? (
                  <span className="block text-[11px] font-medium text-[#5D7367] dark:text-[#9BB5A6]">
                    Giảm tối đa {formatVnd(voucher.max_discount_amount_vnd)}
                  </span>
                ) : null}
              </dd>
            </div>

            <div className="flex items-start justify-between gap-3 py-2.5">
              <dt className="flex items-center gap-1.5 text-[#5D7367] dark:text-[#9BB5A6]">
                <ShoppingBag className="h-3.5 w-3.5 shrink-0 text-[#15803D] dark:text-[#4ADE80]" aria-hidden="true" />
                Đơn hàng tối thiểu
              </dt>
              <dd className="text-right font-bold text-[#0E2419] tabular-nums dark:text-[#ECFDF5]">
                {voucher.min_order_subtotal_vnd > 0
                  ? formatVnd(voucher.min_order_subtotal_vnd)
                  : "Áp dụng cho mọi đơn hàng"}
              </dd>
            </div>

            <div className="flex items-start justify-between gap-3 py-2.5">
              <dt className="flex items-center gap-1.5 text-[#5D7367] dark:text-[#9BB5A6]">
                <CalendarClock className="h-3.5 w-3.5 shrink-0 text-[#C88A1E] dark:text-[#FBBF24]" aria-hidden="true" />
                Thời gian hiệu lực
              </dt>
              <dd className="text-right font-semibold text-[#0E2419] tabular-nums dark:text-[#ECFDF5]">
                <span className="block">{formatDateTimeVi(voucher.starts_at)}</span>
                <span className="block text-[11px] text-[#5D7367] dark:text-[#9BB5A6]">
                  đến {formatDateTimeVi(voucher.ends_at)}
                </span>
              </dd>
            </div>

            <div className="flex items-start justify-between gap-3 py-2.5">
              <dt className="flex items-center gap-1.5 text-[#5D7367] dark:text-[#9BB5A6]">
                <Layers className="h-3.5 w-3.5 shrink-0 text-[#15803D] dark:text-[#4ADE80]" aria-hidden="true" />
                Chính sách cộng dồn
              </dt>
              <dd className="text-right font-semibold text-[#0E2419] dark:text-[#ECFDF5]">
                {voucher.is_stackable
                  ? "Có thể cộng dồn khuyến mãi khác"
                  : "Áp dụng độc lập (1 mã / đơn hàng)"}
              </dd>
            </div>

            <div className="flex items-start justify-between gap-3 py-2.5">
              <dt className="flex items-center gap-1.5 text-[#5D7367] dark:text-[#9BB5A6]">
                <Store className="h-3.5 w-3.5 shrink-0 text-[#15803D] dark:text-[#4ADE80]" aria-hidden="true" />
                Phạm vi áp dụng
              </dt>
              <dd className="max-w-[66%] text-right font-semibold text-[#0E2419] dark:text-[#ECFDF5]">
                <span>{voucher.target_scope_summary_vi || "Tất cả sản phẩm"}</span>
                {voucher.target_categories && voucher.target_categories.length > 0 ? (
                  <div className="mt-1.5 flex flex-wrap justify-end gap-1">
                    {voucher.target_categories.map((cat) => (
                      <span
                        key={cat}
                        className="inline-flex rounded-full border border-[#B7E4C7] bg-[#E9F7EE] px-2 py-0.5 text-[10.5px] font-bold text-[#0B5329] dark:border-[#34D399]/40 dark:bg-[#14532D]/60 dark:text-[#A7F3D0]"
                      >
                        {cat}
                      </span>
                    ))}
                  </div>
                ) : null}
                {voucher.target_product_names && voucher.target_product_names.length > 0 ? (
                  <div className="mt-1.5 flex flex-wrap justify-end gap-1">
                    {voucher.target_product_names.slice(0, 6).map((name) => (
                      <span
                        key={name}
                        className="inline-flex max-w-full truncate rounded-full border border-[#DCECE2] bg-[#F7FAF8] px-2 py-0.5 text-[10.5px] font-semibold text-[#0E2419] dark:border-[#2A4235] dark:bg-[#17281F] dark:text-[#DCFCE7]"
                        title={name}
                      >
                        {name}
                      </span>
                    ))}
                    {voucher.target_product_names.length > 6 ? (
                      <span className="inline-flex rounded-full bg-[#EEF5F0] px-2 py-0.5 text-[10.5px] font-bold text-[#3E5649]">
                        +{voucher.target_product_names.length - 6} sản phẩm khác
                      </span>
                    ) : null}
                  </div>
                ) : null}
              </dd>
            </div>

            <div className="flex items-start justify-between gap-3 py-2.5">
              <dt className="flex items-center gap-1.5 text-[#5D7367] dark:text-[#9BB5A6]">
                <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-[#15803D] dark:text-[#4ADE80]" aria-hidden="true" />
                Tóm tắt điều kiện
              </dt>
              <dd className="text-right font-medium text-[#3E5649] dark:text-[#B9D0C3]">
                {voucher.condition_summary_vi}
              </dd>
            </div>
          </dl>
        </div>

        {/* Footer Actions */}
        <div className="shrink-0 space-y-2.5 border-t border-[#E3EDE7] bg-[#FBFDFC] px-5 py-4 dark:border-[#22352B] dark:bg-[#0E1813] sm:px-6">
          {isExhausted ? (
            <button
              type="button"
              disabled
              className="flex min-h-[44px] w-full cursor-not-allowed items-center justify-center rounded-full border border-slate-300 bg-slate-100 text-sm font-bold text-slate-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-400"
            >
              Mã đã hết lượt phát hành
            </button>
          ) : isUsed ? (
            <button
              type="button"
              disabled
              className="flex min-h-[44px] w-full cursor-not-allowed items-center justify-center rounded-full border border-slate-300 bg-slate-100 text-sm font-bold text-slate-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-400"
            >
              Bạn đã sử dụng mã này
            </button>
          ) : hasApplyHandler && onApplyOrRemove ? (
            <button
              type="button"
              disabled={isBusy || (!isApplied && isSaved && !voucher.is_eligible && subtotalVnd > 0)}
              onClick={(e) => onApplyOrRemove(voucher, e.currentTarget)}
              className={`flex min-h-[44px] w-full items-center justify-center gap-2 rounded-full text-sm font-extrabold transition active:scale-[0.98] disabled:opacity-45 ${
                isApplied
                  ? "border border-[#15803D] bg-[#E9F7EE] text-[#0B5329] hover:bg-[#DCFCE7]"
                  : "sf-btn-sheen bg-gradient-to-r from-[#15803D] via-[#16A34A] to-[#0F766E] text-white shadow-md hover:brightness-105"
              }`}
            >
              {isBusy ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <Sparkles className="h-4 w-4" aria-hidden="true" />
              )}
              <span>
                {isApplied
                  ? "Bỏ áp dụng mã này"
                  : isSaved
                    ? "Áp dụng cho đơn hàng"
                    : "Lưu & Áp dụng ngay"}
              </span>
            </button>
          ) : isSaved ? (
            <button
              type="button"
              onClick={() => {
                onClose();
                onOpenCart?.();
              }}
              className="sf-btn-sheen flex min-h-[44px] w-full items-center justify-center gap-2 rounded-full bg-gradient-to-r from-[#15803D] via-[#16A34A] to-[#0F766E] text-sm font-extrabold text-white shadow-md transition hover:brightness-105 active:scale-[0.98]"
            >
              <ShoppingBag className="h-4 w-4" aria-hidden="true" />
              <span>Dùng ngay trong giỏ hàng</span>
            </button>
          ) : (
            <button
              type="button"
              disabled={isBusy}
              data-testid="sf-voucher-detail-claim"
              onClick={(e) => onClaim?.(voucher, e.currentTarget)}
              className="sf-btn-sheen flex min-h-[44px] w-full items-center justify-center gap-2 rounded-full bg-gradient-to-r from-[#15803D] via-[#16A34A] to-[#0F766E] text-sm font-extrabold text-white shadow-md transition hover:brightness-105 active:scale-[0.98] disabled:opacity-50"
            >
              {isBusy ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <Sparkles className="h-4 w-4 text-[#FDE68A]" aria-hidden="true" />
              )}
              <span>Lưu Voucher vào ví ngay</span>
            </button>
          )}

          {!hideHubLink ? (
            <Link
              href="/vouchers"
              onClick={onClose}
              className="flex min-h-[38px] w-full items-center justify-center gap-1.5 rounded-full border border-[#DCECE2] bg-white text-xs font-bold text-[#0B5329] transition hover:border-[#15803D] hover:bg-[#E9F7EE] dark:border-[#243B2E] dark:bg-[#14221B] dark:text-[#86EFAC]"
            >
              <span>Xem toàn bộ Kho Voucher của Shop</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          ) : null}
        </div>
      </div>
    </div>
  );
}
