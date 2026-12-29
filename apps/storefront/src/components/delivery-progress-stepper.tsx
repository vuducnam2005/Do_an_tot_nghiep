"use client";

import { useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  ClipboardCheck,
  CreditCard,
  Loader2,
  PackageCheck,
  Star,
  Truck,
} from "lucide-react";
import { formatDateTimeVi } from "@/lib/api";
import { isPaidOrder } from "@/lib/order-money";
import type { OrderRealtimeStatus } from "@/lib/use-order-realtime";

interface OrderEventLite {
  event_type: string;
  summary_vi: string;
  created_at: string;
}

interface DeliveryStepperOrder {
  order_id: string;
  order_code: string;
  fulfillment_mode: string;
  order_status: string;
  payment_status: string;
  fulfillment_status: string;
  carrier_name?: string | null;
  tracking_code?: string | null;
  loyalty_points_earned?: number;
  events: OrderEventLite[];
  service_review?: { review_id: string; overall_service_rating: number } | null;
}

interface Props {
  order: DeliveryStepperOrder;
  realtimeStatus: OrderRealtimeStatus;
  confirmBusy: boolean;
  onConfirmReceived: () => Promise<void>;
  onOpenReviewModal: () => void;
}

function findEventTime(events: OrderEventLite[], types: readonly string[]): string | null {
  for (let i = events.length - 1; i >= 0; i -= 1) {
    if (types.includes(events[i].event_type)) {
      return formatDateTimeVi(events[i].created_at);
    }
  }
  return null;
}

/**
 * Shopee-grade 5-stage horizontal progress stepper for DELIVERY orders +
 * prominent "Đã nhận được hàng" confirmation card & live SSE indicator.
 */
export function DeliveryProgressStepper({
  order,
  realtimeStatus,
  confirmBusy,
  onConfirmReceived,
  onOpenReviewModal,
}: Props) {
  const [confirmPromptOpen, setConfirmPromptOpen] = useState(false);

  if (order.fulfillment_mode !== "DELIVERY") return null;
  if (order.order_status === "CANCELLED" || order.order_status === "EXPIRED") return null;

  const paid = isPaidOrder(order);
  const fst = order.fulfillment_status;
  const completed = order.order_status === "COMPLETED" || fst === "DELIVERED";
  const failedDelivery = fst === "DELIVERY_FAILED";
  const hasReview = Boolean(order.service_review);

  // Active stage index: 0=Paid, 1=Awaiting/Preparing, 2=Packed, 3=Handed to carrier, 4=Delivered/Reviewed
  let currentIndex = -1;
  if (completed) {
    currentIndex = 4;
  } else if (paid) {
    if (fst === "HANDED_TO_CARRIER" || failedDelivery) currentIndex = 3;
    else if (fst === "PACKED_READY_TO_SHIP") currentIndex = 2;
    else if (fst === "PREPARING" || fst === "AWAITING_CONFIRMATION" || fst === "PENDING") currentIndex = 1;
    else currentIndex = 0;
  }

  const paidTime = findEventTime(order.events, [
    "BANK_TRANSFER_VERIFIED_PAID",
    "PAYMENT_CONFIRMED",
    "MONEY_CONFIRM_ORDER",
    "SYNTHETIC_PAYMENT_RECORDED",
  ]);
  const packStartTime = findEventTime(order.events, ["FULFILLMENT_START_PREPARING"]);
  const packedTime = findEventTime(order.events, ["FULFILLMENT_PACK_READY_TO_SHIP"]);
  const shipTime = findEventTime(order.events, ["FULFILLMENT_HAND_TO_CARRIER"]);
  const deliveredTime = findEventTime(order.events, [
    "CUSTOMER_CONFIRMED_RECEIVED",
    "FULFILLMENT_MARK_DELIVERED",
  ]);

  const stage2Title =
    currentIndex > 1
      ? "Đã soạn hàng"
      : fst === "PREPARING"
        ? "Đang đóng gói hàng"
        : "Đang chờ đóng gói";

  const stage2Hint =
    fst === "PREPARING"
      ? "Cửa hàng đang soạn & đóng gói sản phẩm của bạn"
      : "Đơn đã thanh toán, chờ cửa hàng xác nhận đóng gói";

  const steps = [
    {
      key: "paid",
      title: "Đã thanh toán",
      shortTitle: "Đã thu tiền",
      sub: paid ? "Đơn hàng đã xác nhận" : "Chờ hoàn tất thanh toán",
      time: paidTime,
      icon: CreditCard,
    },
    {
      key: "packing",
      title: stage2Title,
      shortTitle: "Soạn hàng",
      sub: currentIndex === 1 ? stage2Hint : currentIndex > 1 ? "Đã hoàn tất soạn hàng" : "Chờ xác nhận đóng gói",
      time: packStartTime,
      icon: ClipboardCheck,
    },
    {
      key: "packed",
      title: "Đã đóng gói",
      shortTitle: "Đã đóng gói",
      sub:
        currentIndex === 2
          ? "Kiện hàng đã đóng gói hoàn tất, chuẩn bị xuất giao"
          : currentIndex > 2
            ? "Đã đóng gói hoàn tất"
            : "Chuẩn bị đóng gói",
      time: packedTime,
      icon: PackageCheck,
    },
    {
      key: "shipping",
      title: failedDelivery ? "Giao chưa thành công" : "Đang giao hàng",
      shortTitle: failedDelivery ? "Giao lại" : "Đang giao",
      sub:
        failedDelivery
          ? "Cửa hàng sẽ liên hệ giao lại"
          : currentIndex === 3
            ? "Đơn hàng đang trên đường giao đến bạn"
            : currentIndex > 3
              ? "Đã giao tới địa chỉ nhận"
              : "Chờ bàn giao vận chuyển",
      time: shipTime,
      icon: Truck,
    },
    {
      key: "delivered",
      title: hasReview ? "Đã nhận & Đánh giá" : completed ? "Đã nhận hàng" : "Nhận hàng & Đánh giá",
      shortTitle: hasReview ? "Đã đánh giá" : "Nhận hàng",
      sub: hasReview
        ? `Bạn đã đánh giá ${order.service_review?.overall_service_rating ?? 5}/5 sao`
        : completed
          ? "Mời bạn gửi đánh giá dịch vụ"
          : "Xác nhận khi nhận đủ hàng",
      time: deliveredTime,
      icon: Star,
    },
  ];

  const railPercent =
    currentIndex <= 0 ? 0 : Math.min(100, Math.round((currentIndex / (steps.length - 1)) * 100));

  const currentBannerText =
    !paid
      ? "Vui lòng hoàn tất thanh toán để cửa hàng bắt đầu xác nhận và đóng gói đơn giao tận nơi."
      : completed
        ? hasReview
          ? "Cảm ơn bạn đã xác nhận nhận hàng và gửi đánh giá chất lượng dịch vụ!"
          : "Đơn hàng đã giao hoàn tất. Hãy dành 15 giây đánh giá chất lượng đóng gói và giao hàng nhé!"
        : failedDelivery
          ? "Lần giao trước chưa thành công. Cửa hàng sẽ liên hệ lại để hẹn giao lại sớm nhất."
          : fst === "HANDED_TO_CARRIER"
            ? "Đơn hàng đang được giao đến địa chỉ của bạn. Vui lòng chỉ bấm xác nhận sau khi bạn đã kiểm tra và nhận đủ hàng."
            : fst === "PACKED_READY_TO_SHIP"
              ? "Kiện hàng đã đóng gói hoàn tất, chuẩn bị bàn giao cho nhân viên giao hàng."
              : fst === "PREPARING"
                ? "Cửa hàng đang kiểm soạn và đóng gói cẩn thận từng sản phẩm cho bạn."
                : "Đơn đã thanh toán thành công, đang chờ cửa hàng xác nhận đóng gói.";

  return (
    <section
      aria-label="Tiến độ giao hàng tận nơi"
      data-testid="delivery-progress-stepper"
      data-fulfillment-status={fst}
      className="overflow-hidden rounded-2xl border border-[#CFE7D8] bg-white shadow-xs"
    >
      {/* Top strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#EAF4EE] bg-gradient-to-r from-[#F3FBF6] via-[#FFFFFF] to-[#F3FBF6] px-5 py-3.5">
        <div className="flex items-center gap-2">
          <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-[#E9F7EE] text-[#15803D]">
            <Truck className="h-4 w-4" aria-hidden="true" />
          </span>
          <div>
            <h2 className="text-sm font-extrabold text-[#0E2419]">
              Hành trình giao hàng tận nơi
            </h2>
            <p className="text-[11px] text-[#3E5649]">
              {order.carrier_name ? `Đơn vị giao: ${order.carrier_name}` : "Giao trực tiếp từ cơ sở phục vụ"}
              {order.tracking_code ? ` · Mã vận đơn: ${order.tracking_code}` : ""}
            </p>
          </div>
        </div>
        <span
          data-testid="storefront-realtime-badge"
          className="inline-flex items-center gap-1.5 rounded-full border border-[#B7E4C7] bg-[#ECFDF5] px-3 py-1 text-[11px] font-semibold text-[#0B5329]"
        >
          <span
            aria-hidden="true"
            className={`h-2 w-2 rounded-full ${
              realtimeStatus === "live"
                ? "bg-[#15803D] motion-safe:animate-pulse"
                : "bg-amber-500"
            }`}
          />
          {realtimeStatus === "live" ? "Cập nhật trực tiếp" : "Đang đồng bộ…"}
        </span>
      </div>

      {/* Horizontal 5-node Stepper (Shopee-style horizontal across Mobile, iPad & Desktop) */}
      <div className="px-3.5 py-5 sm:px-6 sm:py-6">
        <div className="relative">
          {/* Connecting rail */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute left-[10%] right-[10%] top-4 block h-1 rounded-full bg-[#E3EDE7] sm:top-5"
          >
            <div
              className="h-full rounded-full bg-gradient-to-r from-[#15803D] to-[#0F766E] transition-all duration-500 ease-out"
              style={{ width: `${railPercent}%` }}
            />
          </div>

          <ol className="grid grid-cols-5 gap-1 sm:gap-2">
            {steps.map((step, idx) => {
              const Icon = step.icon;
              const isDone =
                completed
                  ? idx < 4 || (idx === 4 && hasReview)
                  : idx < currentIndex;
              const isActive =
                completed
                  ? idx === 4 && !hasReview
                  : idx === currentIndex;
              const isWarn = isActive && failedDelivery && idx === 3;

              return (
                <li
                  key={step.key}
                  data-testid={`delivery-step-${step.key}`}
                  data-step-state={isDone ? "done" : isActive ? "active" : "upcoming"}
                  className="relative flex flex-col items-center text-center"
                >
                  <div className="relative z-10 flex h-8 w-8 shrink-0 items-center justify-center sm:h-10 sm:w-10">
                    {isActive && !isWarn ? (
                      <span
                        aria-hidden="true"
                        className="absolute inset-0 rounded-full bg-[#15803D]/25 motion-safe:animate-ping"
                      />
                    ) : null}
                    <span
                      className={`relative flex h-8 w-8 items-center justify-center rounded-full border-2 transition-all duration-300 sm:h-10 sm:w-10 ${
                        isWarn
                          ? "border-amber-500 bg-amber-50 text-amber-700"
                          : isDone
                            ? "border-[#15803D] bg-[#15803D] text-white shadow-xs"
                            : isActive
                              ? "border-[#15803D] bg-[#E9F7EE] text-[#15803D] ring-4 ring-[#15803D]/15"
                              : "border-[#DCE8E0] bg-white text-[#8AA094]"
                      }`}
                    >
                      {isDone ? (
                        <Check className="h-4 w-4 stroke-[2.5] sm:h-5 sm:w-5" aria-hidden="true" />
                      ) : isWarn ? (
                        <AlertTriangle className="h-4 w-4 sm:h-5 sm:w-5" aria-hidden="true" />
                      ) : (
                        <Icon className="h-3.5 w-3.5 sm:h-4 sm:w-4" aria-hidden="true" />
                      )}
                    </span>
                  </div>

                  {/* Compact 2-line label on phones (<640px) */}
                  <p
                    className={`mt-1.5 line-clamp-2 text-[10.5px] font-bold leading-tight sm:hidden ${
                      isWarn
                        ? "text-amber-800"
                        : isDone || isActive
                          ? "text-[#0E2419]"
                          : "text-[#7A9084]"
                    }`}
                  >
                    {step.shortTitle}
                  </p>

                  {/* Full label + subtitle + timestamp on >=640px (iPad & Desktop) */}
                  <div className="mt-2 hidden min-w-0 flex-1 sm:block">
                    <p
                      className={`text-xs font-bold leading-snug ${
                        isWarn
                          ? "text-amber-800"
                          : isDone || isActive
                            ? "text-[#0E2419]"
                            : "text-[#7A9084]"
                      }`}
                    >
                      {step.title}
                    </p>
                    <p className="mt-0.5 text-[11px] leading-snug text-[#5D7367]">{step.sub}</p>
                    {step.time ? (
                      <p className="mt-1 font-mono text-[10px] font-medium tabular-nums text-[#15803D]">
                        {step.time}
                      </p>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ol>

          {/* Mobile active-stage detail pill right below the 5 horizontal nodes */}
          {(() => {
            const focusIdx = completed ? 4 : Math.max(0, currentIndex);
            const focusStep = steps[focusIdx];
            if (!focusStep) return null;
            return (
              <div className="mt-3 flex items-center justify-between gap-2 rounded-xl border border-[#DCECE2] bg-[#F7FAF8] px-3 py-2 text-xs sm:hidden">
                <div className="min-w-0">
                  <p className="font-bold text-[#0E2419]">{focusStep.title}</p>
                  <p className="text-[11px] text-[#5D7367]">{focusStep.sub}</p>
                </div>
                {focusStep.time ? (
                  <span className="shrink-0 font-mono text-[10.5px] font-semibold tabular-nums text-[#15803D]">
                    {focusStep.time}
                  </span>
                ) : null}
              </div>
            );
          })()}
        </div>

        {/* Highlighted action strip below the stepper */}
        {paid && fst === "HANDED_TO_CARRIER" ? (
          <div
            data-testid="confirm-received-banner"
            className="mt-6 flex flex-col gap-4 rounded-2xl border border-[#B7E4C7] bg-gradient-to-r from-[#ECFDF5] via-[#F4FBF7] to-[#E6F7F5] p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5"
          >
            <div className="space-y-1">
              <p className="flex items-center gap-1.5 text-sm font-extrabold text-[#0B5329]">
                <Truck className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
                Đơn hàng đang trên đường giao đến bạn
              </p>
              <p className="text-xs leading-relaxed text-[#3E5649]">{currentBannerText}</p>
            </div>

            {!confirmPromptOpen ? (
              <button
                type="button"
                data-testid="btn-confirm-delivery-received"
                disabled={confirmBusy}
                onClick={() => setConfirmPromptOpen(true)}
                className="inline-flex min-h-[46px] w-full shrink-0 cursor-pointer items-center justify-center gap-2 rounded-full bg-gradient-to-r from-[#15803D] to-[#0F766E] px-6 py-2.5 text-sm font-extrabold text-white shadow-md transition-transform hover:scale-[1.02] active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-55 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-2 sm:w-auto"
              >
                {confirmBusy ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                )}
                Đã nhận được hàng
              </button>
            ) : (
              <div
                data-testid="confirm-received-dialog-inline"
                className="flex flex-col gap-2 rounded-xl border border-[#A7F3D0] bg-white p-3 shadow-sm sm:min-w-[280px]"
              >
                <p className="text-xs font-bold text-[#0E2419]">
                  Xác nhận bạn đã kiểm tra và nhận đủ hàng?
                </p>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    data-testid="btn-confirm-delivery-received-yes"
                    disabled={confirmBusy}
                    onClick={() => {
                      void onConfirmReceived().finally(() => setConfirmPromptOpen(false));
                    }}
                    className="inline-flex min-h-[38px] flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-full bg-gradient-to-r from-[#15803D] to-[#0F766E] px-4 py-1.5 text-xs font-extrabold text-white hover:opacity-95 disabled:opacity-55"
                  >
                    {confirmBusy ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    ) : (
                      <Check className="h-3.5 w-3.5" aria-hidden="true" />
                    )}
                    Xác nhận ngay
                  </button>
                  <button
                    type="button"
                    disabled={confirmBusy}
                    onClick={() => setConfirmPromptOpen(false)}
                    className="inline-flex min-h-[38px] cursor-pointer items-center justify-center rounded-full border border-[#C7DDD0] bg-white px-3.5 py-1.5 text-xs font-semibold text-[#3E5649] hover:bg-[#F4FAF6]"
                  >
                    Để sau
                  </button>
                </div>
              </div>
            )}
          </div>
        ) : completed ? (
          <div
            data-testid="delivery-completed-banner"
            className="mt-6 flex flex-col gap-3 rounded-2xl border border-[#B7E4C7] bg-[#ECFDF5] p-4 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="space-y-1">
              <p className="flex items-center gap-1.5 text-sm font-extrabold text-[#0B5329]">
                <CheckCircle2 className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
                Giao hàng hoàn tất
                {(order.loyalty_points_earned ?? 0) > 0 ? (
                  <span className="ml-1 rounded-full bg-white px-2.5 py-0.5 text-[11px] font-bold text-[#15803D] tabular-nums">
                    +{(order.loyalty_points_earned ?? 0).toLocaleString("vi-VN")} điểm thưởng
                  </span>
                ) : null}
              </p>
              <p className="text-xs text-[#3E5649]">{currentBannerText}</p>
            </div>
            {!hasReview ? (
              <button
                type="button"
                data-testid="btn-open-service-review"
                onClick={onOpenReviewModal}
                className="inline-flex min-h-[42px] shrink-0 cursor-pointer items-center justify-center gap-1.5 rounded-full bg-[#15803D] px-5 py-2 text-xs font-bold text-white shadow-xs transition hover:bg-[#126B32]"
              >
                <Star className="h-4 w-4 fill-amber-300 text-amber-300" aria-hidden="true" />
                Đánh giá dịch vụ &amp; sản phẩm
              </button>
            ) : null}
          </div>
        ) : (
          <p
            data-testid="delivery-status-hint"
            className={`mt-5 rounded-xl px-4 py-3 text-xs font-medium ${
              failedDelivery
                ? "border border-amber-200 bg-amber-50 text-amber-900"
                : "border border-[#E3EDE7] bg-[#F7FAF8] text-[#3E5649]"
            }`}
          >
            {currentBannerText}
          </p>
        )}
      </div>
    </section>
  );
}
