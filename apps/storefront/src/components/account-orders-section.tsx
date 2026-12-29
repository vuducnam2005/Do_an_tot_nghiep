"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import {
  Award,
  ChevronRight,
  Clock,
  Loader2,
  Package,
  QrCode,
  RotateCcw,
  Search,
  Store,
  Truck,
} from "lucide-react";
import {
  FULFILLMENT_MODE_VI,
  FULFILLMENT_STATUS_VI,
  ORDER_STATUS_VI,
  PAYMENT_STATUS_VI,
  formatDateTimeVi,
  formatVnd,
  storefrontMediaUrl,
} from "@/lib/api";
import { useStorefront } from "@/components/storefront-provider";
import { describeOrderMoney, isPaidOrder } from "@/lib/order-money";
import { isScheduledPickup, isWaitingForSchedule } from "@/lib/scheduled-pickup";

export interface AccountOrderItem {
  order_item_id: number;
  sku?: string;
  variant_id?: string | null;
  product_name: string;
  brand_name?: string | null;
  pack_spec?: string | null;
  variant_name?: string | null;
  quantity_label_vi?: string;
  image_url?: string | null;
  quantity: number;
  line_net_vnd: number;
}

export interface AccountOrderSummary {
  order_id: string;
  order_code: string;
  location_name: string;
  fulfillment_mode: string;
  lifecycle_label_vi?: string;
  order_status: string;
  payment_status: string;
  fulfillment_status: string;
  subtotal_vnd?: number;
  discount_vnd?: number;
  shipping_fee_vnd?: number;
  tax_vnd?: number;
  total_payable_vnd: number;
  paid_amount_vnd: number;
  refunded_amount_vnd?: number;
  missing_amount_vnd?: number;
  refund_due_vnd?: number;
  refund_in_progress_vnd?: number;
  coupon_code?: string | null;
  delivery_slot_label_vi?: string | null;
  loyalty_points_redeemed?: number;
  loyalty_discount_vnd?: number;
  loyalty_points_earned?: number;
  service_review?: { review_id: string; overall_service_rating: number } | null;
  created_at: string;
  items?: AccountOrderItem[];
}

type OrderFilterKey =
  | "ALL"
  | "AWAITING_PAYMENT"
  | "PREPARING"
  | "IN_TRANSIT"
  | "COMPLETED"
  | "CANCELLED";

function classifyOrderBucket(o: AccountOrderSummary): Exclude<OrderFilterKey, "ALL"> {
  if (o.order_status === "CANCELLED" || o.order_status === "EXPIRED") {
    return "CANCELLED";
  }
  if (o.order_status === "COMPLETED" || o.fulfillment_status === "DELIVERED" || o.fulfillment_status === "PICKED_UP") {
    return "COMPLETED";
  }
  if (o.order_status === "AWAITING_PAYMENT" && !isPaidOrder(o)) {
    return "AWAITING_PAYMENT";
  }
  if (
    o.fulfillment_status === "READY_FOR_PICKUP" ||
    o.fulfillment_status === "HANDED_TO_CARRIER" ||
    o.fulfillment_status === "DELIVERY_FAILED" ||
    o.fulfillment_status === "OUT_FOR_DELIVERY" ||
    o.fulfillment_status === "SHIPPED" ||
    o.fulfillment_status === "IN_TRANSIT"
  ) {
    return "IN_TRANSIT";
  }
  return "PREPARING";
}

function getPrimaryStatusStyle(bucket: Exclude<OrderFilterKey, "ALL">): string {
  switch (bucket) {
    case "AWAITING_PAYMENT":
      return "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]";
    case "PREPARING":
      return "border-[#BFDBFE] bg-[#EFF6FF] text-[#1D4ED8]";
    case "IN_TRANSIT":
      return "border-[#A7F3D0] bg-[#ECFDF5] text-[#047857]";
    case "COMPLETED":
      return "border-[#B7E4C7] bg-[#E9F7EE] text-[#0B5329]";
    case "CANCELLED":
      return "border-[#E5E7EB] bg-[#F3F4F6] text-[#4B5563]";
  }
}

interface AccountOrdersSectionProps {
  orders: AccountOrderSummary[];
  loading: boolean;
  error: string | null;
  compactEmpty?: boolean;
}

export function AccountOrdersSection({
  orders,
  loading,
  error,
  compactEmpty = false,
}: AccountOrdersSectionProps) {
  const { mergeItemsIntoCart, openMiniCart } = useStorefront();
  const [filter, setFilter] = useState<OrderFilterKey>("ALL");
  const [query, setQuery] = useState("");
  const [reorderingId, setReorderingId] = useState<string | null>(null);

  const counts = useMemo(() => {
    const map: Record<OrderFilterKey, number> = {
      ALL: orders.length,
      AWAITING_PAYMENT: 0,
      PREPARING: 0,
      IN_TRANSIT: 0,
      COMPLETED: 0,
      CANCELLED: 0,
    };
    for (const o of orders) {
      map[classifyOrderBucket(o)] += 1;
    }
    return map;
  }, [orders]);

  const filteredOrders = useMemo(() => {
    const q = query.trim().toLowerCase();
    return orders.filter((o) => {
      if (filter !== "ALL" && classifyOrderBucket(o) !== filter) return false;
      if (!q) return true;
      if (o.order_code.toLowerCase().includes(q)) return true;
      if (o.location_name.toLowerCase().includes(q)) return true;
      return (o.items ?? []).some((it) => it.product_name.toLowerCase().includes(q));
    });
  }, [orders, filter, query]);

  async function handleReorder(order: AccountOrderSummary) {
    if (reorderingId) return;
    const validItems = (order.items ?? []).filter((it) => Boolean(it.sku) && it.quantity >= 1);
    if (validItems.length === 0) return;
    setReorderingId(order.order_id);
    const res = await mergeItemsIntoCart(
      validItems.map((it) => ({
        product_sku: it.sku!,
        variant_id: it.variant_id ?? null,
        quantity: it.quantity,
      })),
    );
    setReorderingId(null);
    if (res.ok) {
      openMiniCart();
    }
  }

  const filterTabs: { key: OrderFilterKey; label: string }[] = [
    { key: "ALL", label: "Tất cả" },
    { key: "AWAITING_PAYMENT", label: "Chờ thanh toán" },
    { key: "PREPARING", label: "Đang chuẩn bị" },
    { key: "IN_TRANSIT", label: "Đang giao / Chờ nhận" },
    { key: "COMPLETED", label: "Hoàn tất" },
    { key: "CANCELLED", label: "Đã hủy" },
  ];

  return (
    <section aria-label="Danh sách đơn hàng của tôi" className="space-y-4">
      {error ? (
        <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-sm text-[#B91C1C]">
          {error}
        </div>
      ) : null}

      {/* Filter Pills + Search */}
      <div className="flex flex-col gap-3 rounded-2xl border border-[#E3EDE7] bg-white p-3.5 sm:flex-row sm:items-center sm:justify-between">
        <div
          role="tablist"
          aria-label="Lọc trạng thái đơn hàng"
          className="no-scrollbar flex items-center gap-1.5 overflow-x-auto pb-0.5 sm:pb-0"
        >
          {filterTabs.map((tab) => {
            const active = filter === tab.key;
            const count = counts[tab.key];
            const highlightUnpaid = tab.key === "AWAITING_PAYMENT" && count > 0 && !active;
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={active}
                data-testid={`orders-filter-${tab.key.toLowerCase()}`}
                onClick={() => setFilter(tab.key)}
                className={`inline-flex min-h-[34px] shrink-0 items-center gap-1.5 rounded-full px-3 text-xs font-semibold transition ${
                  active
                    ? "bg-[#15803D] text-white shadow-xs"
                    : highlightUnpaid
                      ? "border border-[#FDE68A] bg-[#FFFBEB] text-[#B45309] hover:bg-[#FEF3C7]"
                      : "bg-[#F4FAF6] text-[#3E5649] hover:bg-[#E7F4EC] hover:text-[#0E2419]"
                }`}
              >
                <span>{tab.label}</span>
                <span
                  className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold tabular-nums ${
                    active
                      ? "bg-white/20 text-white"
                      : highlightUnpaid
                        ? "bg-[#F59E0B]/20 text-[#92400E]"
                        : "bg-white text-[#4D6357]"
                  }`}
                >
                  {count}
                </span>
              </button>
            );
          })}
        </div>

        <div className="relative w-full shrink-0 sm:w-60">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#6B7F74]"
            aria-hidden="true"
          />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Tìm mã đơn, tên món…"
            aria-label="Tìm kiếm đơn hàng theo mã đơn hoặc tên sản phẩm"
            className="min-h-[40px] w-full rounded-full border border-[#DCECE2] bg-[#F7FAF8] pl-8.5 pr-3 text-base text-[#0E2419] placeholder:text-xs placeholder:text-[#6B7F74] focus:border-[#15803D] focus:bg-white focus:outline-none sm:min-h-[36px] sm:text-xs"
          />
        </div>
      </div>

      {/* Orders Content */}
      {loading ? (
        <div className="space-y-3">
          {[1, 2].map((idx) => (
            <div
              key={idx}
              className="h-44 animate-pulse rounded-2xl border border-[#E3EDE7] bg-white p-5"
            />
          ))}
        </div>
      ) : filteredOrders.length === 0 ? (
        <div
          className={`rounded-2xl border border-[#E3EDE7] bg-white text-center ${
            compactEmpty ? "p-8" : "p-12"
          }`}
        >
          <Package className="mx-auto h-10 w-10 text-[#8BA396]" aria-hidden="true" />
          <p className="mt-3 text-sm font-bold text-[#0E2419]">
            {orders.length === 0
              ? "Bạn chưa có đơn hàng nào."
              : "Không tìm thấy đơn hàng khớp với bộ lọc hiện tại."}
          </p>
          <p className="mt-1 text-xs text-[#5D7367]">
            {orders.length === 0
              ? "Mỗi 1.000 ₫ mua sắm sẽ tích ngay 1 điểm (= 1 ₫) để trừ trực tiếp cho đơn sau."
              : "Hãy chọn mục Tất cả hoặc xóa từ khóa tìm kiếm để xem đầy đủ lịch sử mua hàng."}
          </p>
          <div className="mt-4 flex flex-wrap justify-center gap-2">
            {orders.length > 0 ? (
              <button
                type="button"
                onClick={() => {
                  setFilter("ALL");
                  setQuery("");
                }}
                className="inline-flex min-h-[38px] items-center rounded-full border border-[#C7DDD0] bg-white px-4 text-xs font-bold text-[#0E2419] hover:border-[#15803D] hover:text-[#15803D]"
              >
                Xem tất cả đơn hàng
              </button>
            ) : null}
            <Link
              href="/products"
              className="inline-flex min-h-[38px] items-center rounded-full bg-[#15803D] px-5 text-xs font-bold text-white hover:bg-[#126B32]"
            >
              Khám phá sản phẩm
            </Link>
          </div>
        </div>
      ) : (
        <div className="space-y-3.5">
          {filteredOrders.map((o) => {
            const bucket = classifyOrderBucket(o);
            const previewItems = (o.items ?? []).slice(0, 3);
            const extraCount = Math.max(0, (o.items ?? []).length - previewItems.length);
            const scheduled = isScheduledPickup(o.fulfillment_mode);
            const needsAnswer = o.order_status === "AWAITING_CUSTOMER_ACCEPT";
            const canReorder = (o.items ?? []).some((it) => Boolean(it.sku));
            const isReordering = reorderingId === o.order_id;
            const awaitingPay = bucket === "AWAITING_PAYMENT";
            const moneyDesc = describeOrderMoney(o);
            const earnedPts = o.loyalty_points_earned ?? 0;
            const redeemedPts = o.loyalty_points_redeemed ?? 0;
            const loyaltyDisc = o.loyalty_discount_vnd ?? 0;
            const couponDisc = o.discount_vnd ?? 0;
            const shippingFee = o.shipping_fee_vnd ?? 0;
            const subtotal = o.subtotal_vnd ?? o.total_payable_vnd;

            return (
              <article
                key={o.order_id}
                data-testid={`account-order-card-${o.order_code}`}
                className="overflow-hidden rounded-2xl border border-[#E3EDE7] bg-white shadow-[0_1px_2px_rgba(14,36,25,0.04)] transition hover:border-[#15803D]/45"
              >
                {/* Header strip */}
                <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-[#EEF5F0] bg-[#FAFDFB] px-5 py-3.5">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <Link
                      href={`/orders/${encodeURIComponent(o.order_id)}`}
                      className="font-mono text-sm font-extrabold text-[#0E2419] hover:text-[#15803D]"
                    >
                      {o.order_code}
                    </Link>
                    <span className="inline-flex items-center gap-1 text-xs text-[#4D6357]">
                      <Store className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                      {o.location_name}
                    </span>
                    <span className="inline-flex items-center gap-1 text-xs text-[#5D7367]">
                      {o.fulfillment_mode === "DELIVERY" ? (
                        <Truck className="h-3.5 w-3.5 text-[#5D7367]" aria-hidden="true" />
                      ) : (
                        <Clock className="h-3.5 w-3.5 text-[#5D7367]" aria-hidden="true" />
                      )}
                      {FULFILLMENT_MODE_VI[o.fulfillment_mode] ?? "Nhận tại quầy"}
                      {o.delivery_slot_label_vi ? ` · ${o.delivery_slot_label_vi}` : ""}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    <span className="text-[#6B7F74] tabular-nums">
                      {formatDateTimeVi(o.created_at)}
                    </span>
                    <span
                      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 font-bold ${getPrimaryStatusStyle(bucket)}`}
                    >
                      {(scheduled && !needsAnswer ? o.lifecycle_label_vi : null) ??
                        ORDER_STATUS_VI[o.order_status] ??
                        "Đang xử lý"}
                    </span>
                  </div>
                </div>

                {/* Items body */}
                <div className="px-5 py-4">
                  {previewItems.length > 0 ? (
                    <Link
                      href={`/orders/${encodeURIComponent(o.order_id)}`}
                      className="block space-y-2.5 rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
                    >
                      {previewItems.map((it) => {
                        const thumb = storefrontMediaUrl(it.image_url);
                        return (
                          <div key={it.order_item_id} className="flex items-center gap-3">
                            <div className="product-media-stage flex h-13 w-13 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-[#E3EDE7] bg-white p-1">
                              {thumb ? (
                                <img
                                  src={thumb}
                                  alt={it.product_name}
                                  width={52}
                                  height={52}
                                  loading="lazy"
                                  className="h-full w-full object-contain"
                                />
                              ) : (
                                <Package className="h-5 w-5 text-[#C7DDD0]" aria-hidden="true" />
                              )}
                            </div>
                            <div className="min-w-0 flex-1">
                              <p className="truncate text-sm font-semibold text-[#0E2419]">
                                {it.product_name}
                              </p>
                              <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-[#5D7367]">
                                {it.variant_name || it.pack_spec ? (
                                  <span className="rounded-md bg-[#F4FAF6] px-1.5 py-0.5 text-[11px] font-medium text-[#3E5649]">
                                    {it.variant_name || it.pack_spec}
                                  </span>
                                ) : null}
                                <span className="font-semibold text-[#0E2419] tabular-nums">
                                  {it.quantity_label_vi || `× ${it.quantity}`}
                                </span>
                              </div>
                            </div>
                            <span className="shrink-0 text-sm font-bold tabular-nums text-[#0E2419]">
                              {formatVnd(it.line_net_vnd)}
                            </span>
                          </div>
                        );
                      })}
                      {extraCount > 0 ? (
                        <p className="text-xs font-semibold text-[#15803D]">
                          + {extraCount} sản phẩm khác trong đơn hàng này
                        </p>
                      ) : null}
                    </Link>
                  ) : null}

                  {/* Clear Financial & Loyalty Breakdown Strip */}
                  <div className="mt-4 flex flex-col gap-3 rounded-xl border border-[#EEF5F0] bg-[#F7FAF8] px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-[#4D6357] tabular-nums">
                      <span>
                        Tiền hàng: <strong className="text-[#0E2419]">{formatVnd(subtotal)}</strong>
                      </span>
                      {shippingFee > 0 ? (
                        <span>
                          Phí giao: <strong className="text-[#0E2419]">{formatVnd(shippingFee)}</strong>
                        </span>
                      ) : null}
                      {couponDisc > 0 ? (
                        <span className="text-[#15803D]">
                          Mã giảm giá{o.coupon_code ? ` (${o.coupon_code})` : ""}:{" "}
                          <strong>-{formatVnd(couponDisc)}</strong>
                        </span>
                      ) : null}
                      {loyaltyDisc > 0 ? (
                        <span className="text-[#15803D]">
                          Đổi {redeemedPts.toLocaleString("vi-VN")} điểm:{" "}
                          <strong>-{formatVnd(loyaltyDisc)}</strong>
                        </span>
                      ) : null}
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-3 sm:justify-end">
                      {earnedPts > 0 ? (
                        <span className="inline-flex items-center gap-1 rounded-full border border-[#B7E4C7] bg-[#ECFDF5] px-2.5 py-1 text-[11px] font-bold text-[#0B5329] tabular-nums">
                          <Award className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                          Tích +{earnedPts.toLocaleString("vi-VN")} điểm
                        </span>
                      ) : null}
                      <div className="text-right tabular-nums">
                        <span className="block text-[11px] text-[#5D7367]">
                          {isPaidOrder(o) ? "Đã thanh toán" : "Tổng thanh toán"}
                        </span>
                        <span className="text-base font-black text-[#0B5329]">
                          {formatVnd(o.total_payable_vnd)}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>

                {/* Footer Status & Action Row */}
                <div className="flex flex-wrap items-center justify-between gap-2.5 border-t border-[#EEF5F0] px-5 py-3 text-xs">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="rounded-full bg-[#E9F7EE] px-2.5 py-0.5 font-semibold text-[#15803D]">
                      {moneyDesc?.badge ?? PAYMENT_STATUS_VI[o.payment_status] ?? "Đang cập nhật"}
                    </span>
                    {!isWaitingForSchedule(o) && !awaitingPay && bucket !== "CANCELLED" ? (
                      <span className="rounded-full bg-[#F1F6F3] px-2.5 py-0.5 font-medium text-[#3E5649]">
                        {FULFILLMENT_STATUS_VI[o.fulfillment_status] ?? "Đang xử lý"}
                      </span>
                    ) : null}
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {awaitingPay ? (
                      <Link
                        href={`/orders/${encodeURIComponent(o.order_id)}`}
                        className="inline-flex min-h-[36px] items-center gap-1.5 rounded-full bg-[#15803D] px-4 text-xs font-bold text-white shadow-xs transition hover:bg-[#126B32] active:scale-[0.97]"
                      >
                        <QrCode className="h-3.5 w-3.5" aria-hidden="true" />
                        Thanh toán QR ngay
                      </Link>
                    ) : null}
                    {canReorder ? (
                      <button
                        type="button"
                        data-testid={`order-reorder-btn-${o.order_code}`}
                        disabled={Boolean(reorderingId)}
                        onClick={() => void handleReorder(o)}
                        className="inline-flex min-h-[36px] items-center gap-1.5 rounded-full border border-[#15803D] bg-[#EAF6EE] px-3.5 text-xs font-bold text-[#0E6B38] transition hover:bg-[#15803D] hover:text-white active:scale-[0.97] disabled:opacity-50"
                      >
                        {isReordering ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                        ) : (
                          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                        )}
                        <span>{isReordering ? "Đang thêm…" : "Mua lại"}</span>
                      </button>
                    ) : null}
                    <Link
                      href={`/orders/${encodeURIComponent(o.order_id)}`}
                      className="inline-flex min-h-[36px] items-center gap-1 rounded-full border border-[#DCECE2] bg-white px-3.5 text-xs font-semibold text-[#0E2419] transition hover:border-[#15803D] hover:text-[#15803D]"
                    >
                      <span>Xem chi tiết</span>
                      <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
