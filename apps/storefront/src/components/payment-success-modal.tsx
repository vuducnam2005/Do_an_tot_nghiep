"use client";

import { useEffect, useRef } from "react";
import Link from "next/link";
import { Award, ShoppingBag, Store, X } from "lucide-react";
import { FULFILLMENT_MODE_VI, formatVnd } from "@/lib/api";
import { useCelebration } from "./celebration-fireworks-provider";

export interface PaymentSuccessModalProps {
  open: boolean;
  onClose: () => void;
  orderCode: string;
  locationName: string;
  fulfillmentMode: string;
  deliverySlotLabel?: string | null;
  paidAmountVnd: number;
  pointsEarned: number;
  pointsRedeemed?: number;
  loyaltyDiscountVnd?: number;
}

export function PaymentSuccessModal({
  open,
  onClose,
  orderCode,
  locationName,
  fulfillmentMode,
  deliverySlotLabel,
  paidAmountVnd,
  pointsEarned,
  pointsRedeemed = 0,
  loyaltyDiscountVnd = 0,
}: PaymentSuccessModalProps) {
  const primaryBtnRef = useRef<HTMLButtonElement | null>(null);
  const cardRef = useRef<HTMLDivElement | null>(null);
  const { fireGrandFireworks } = useCelebration();

  useEffect(() => {
    if (!open) return;
    primaryBtnRef.current?.focus();
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);

    fireGrandFireworks(cardRef.current);

    return () => {
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open, onClose, fireGrandFireworks]);

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="sf-payment-success-title"
      data-testid="sf-payment-success-modal"
      className="fixed inset-0 z-[80] flex items-center justify-center bg-[#0E2419]/60 p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div ref={cardRef} className="sf-modal-pop relative w-full max-w-md overflow-hidden rounded-3xl border border-[#CBEAD6] bg-white shadow-2xl">
        {/* Top Forest Emerald Header Band */}
        <div className="relative bg-gradient-to-br from-[#083B1E] via-[#0F6332] to-[#15803D] px-6 pb-6 pt-7 text-center text-white">
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng thông báo"
            className="absolute right-4 top-4 z-40 inline-flex h-8 w-8 items-center justify-center rounded-full bg-white/15 text-white transition hover:bg-white/25"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>

          {/* Animated Stroke-Draw Checkmark Ring */}
          <div className="relative mx-auto flex h-16 w-16 items-center justify-center">
            <span
              aria-hidden="true"
              className="sf-success-ring absolute inset-0 rounded-full border-2 border-[#FDE68A]/85"
            />
            <span className="flex h-16 w-16 items-center justify-center rounded-full bg-white text-[#15803D] shadow-md">
              <svg
                viewBox="0 0 56 56"
                className="h-11 w-11"
                fill="none"
                aria-hidden="true"
              >
                <circle
                  cx="28"
                  cy="28"
                  r="24"
                  stroke="#15803D"
                  strokeWidth="3.2"
                  strokeLinecap="round"
                  className="sf-check-circle"
                />
                <path
                  d="M17 28.5L24.5 36L39.5 20.5"
                  stroke="#15803D"
                  strokeWidth="3.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className="sf-check-tick"
                />
              </svg>
            </span>
          </div>

          <h2
            id="sf-payment-success-title"
            className="mt-4 text-xl font-extrabold tracking-tight text-white"
          >
            Thanh toán thành công!
          </h2>
          <p className="mt-1.5 text-xs text-white/90">
            Hệ thống đã ghi nhận chuyển khoản và chuyển đơn sang cơ sở để chuẩn bị hàng ngay cho bạn.
          </p>
        </div>

        {/* Receipt & Points Body */}
        <div className="space-y-4 p-6">
          <div className="space-y-2.5 rounded-2xl border border-[#E3EDE7] bg-[#F7FAF8] p-4 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[#5D7367]">Mã đơn hàng</span>
              <span className="font-mono text-sm font-extrabold text-[#0E2419]">{orderCode}</span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-[#5D7367]">Số tiền đã thanh toán</span>
              <span className="text-base font-black tabular-nums text-[#0B5329]">
                {formatVnd(paidAmountVnd)}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2 border-t border-[#E3EDE7] pt-2.5">
              <span className="flex items-center gap-1.5 text-[#5D7367]">
                <Store className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                Cơ sở tiếp nhận
              </span>
              <span className="text-right font-semibold text-[#0E2419]">{locationName}</span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-[#5D7367]">Hình thức nhận</span>
              <span className="text-right font-medium text-[#3E5649]">
                {FULFILLMENT_MODE_VI[fulfillmentMode] ?? "Nhận tại quầy"}
                {deliverySlotLabel ? ` · ${deliverySlotLabel}` : ""}
              </span>
            </div>
            {pointsRedeemed > 0 && loyaltyDiscountVnd > 0 ? (
              <div className="flex items-center justify-between gap-2 text-[#15803D]">
                <span>Đã áp dụng điểm giảm giá</span>
                <span className="font-bold tabular-nums">
                  -{formatVnd(loyaltyDiscountVnd)} ({pointsRedeemed.toLocaleString("vi-VN")} điểm)
                </span>
              </div>
            ) : null}
          </div>

          {pointsEarned > 0 ? (
            <div
              data-testid="sf-payment-success-points"
              className="flex items-center justify-between gap-3 rounded-2xl border border-[#B7E4C7] bg-[#ECFDF5] px-4 py-3"
            >
              <div className="flex items-center gap-2.5">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#15803D] text-white">
                  <Award className="h-4.5 w-4.5" aria-hidden="true" />
                </span>
                <div>
                  <p className="text-xs font-extrabold text-[#0B5329]">Điểm thưởng vừa cộng</p>
                  <p className="text-[11px] text-[#3E5649]">
                    Quy đổi 1 điểm = 1 ₫ cho lần mua sau
                  </p>
                </div>
              </div>
              <div className="shrink-0 text-right tabular-nums">
                <p className="text-base font-black text-[#15803D]">
                  +{pointsEarned.toLocaleString("vi-VN")} điểm
                </p>
                <p className="text-[11px] font-semibold text-[#0B5329]">
                  = {formatVnd(pointsEarned)}
                </p>
              </div>
            </div>
          ) : null}

          <div className="space-y-2 pt-1">
            <button
              ref={primaryBtnRef}
              type="button"
              onClick={onClose}
              className="sf-btn-sheen flex min-h-[44px] w-full items-center justify-center rounded-full bg-gradient-to-r from-[#15803D] via-[#16A34A] to-[#0F766E] px-5 text-sm font-bold text-white shadow-xs transition hover:brightness-105 active:scale-[0.98]"
            >
              Theo dõi đơn hàng này
            </button>
            <div className="grid grid-cols-2 gap-2">
              <Link
                href="/account?tab=loyalty"
                onClick={onClose}
                className="flex min-h-[40px] items-center justify-center gap-1.5 rounded-full border border-[#C7DDD0] bg-white px-3 text-xs font-bold text-[#0E2419] transition hover:border-[#15803D] hover:text-[#15803D]"
              >
                <Award className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                Xem điểm thưởng
              </Link>
              <Link
                href="/"
                onClick={onClose}
                className="flex min-h-[40px] items-center justify-center gap-1.5 rounded-full border border-[#C7DDD0] bg-white px-3 text-xs font-bold text-[#0E2419] transition hover:border-[#15803D] hover:text-[#15803D]"
              >
                <ShoppingBag className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                Tiếp tục mua sắm
              </Link>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
