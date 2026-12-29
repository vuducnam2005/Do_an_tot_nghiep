"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  CheckCircle2,
  ChevronDown,
  Clock,
  Copy,
  CreditCard,
  KeyRound,
  Loader2,
  QrCode,
  RefreshCw,
  RotateCcw,
  ShoppingCart,
  Star,
} from "lucide-react";
import {
  FULFILLMENT_MODE_VI,
  DISPATCHED_FULFILLMENT_STATUSES,
  FULFILLMENT_STATUS_VI,
  ORDER_STATUS_VI,
  PAYMENT_STATUS_VI,
  formatDateTimeVi,
  formatVnd,
  normalizeBankNameVi,
  sfFetch,
  type PhotoStatus,
} from "@/lib/api";
import { useCelebration } from "@/components/celebration-fireworks-provider";
import { useStorefront } from "@/components/storefront-provider";
import { Breadcrumbs } from "@/components/breadcrumbs";
import { DeliveryProgressStepper } from "@/components/delivery-progress-stepper";
import { OrderProductLineCard } from "@/components/order-product-line-card";
import {
  OrderServiceReviewCard,
  OrderServiceReviewModal,
  type OrderServiceReviewData,
} from "@/components/order-service-review-modal";
import { PaymentSuccessModal } from "@/components/payment-success-modal";
import { ScheduledPickupCard, type ScheduleAnswer } from "@/components/scheduled-pickup-card";
import { prefersReducedMotion } from "@/lib/glow-sprites";
import { describeOrderMoney, isPaidOrder } from "@/lib/order-money";
import { isScheduledPickup, type ScheduleOffer } from "@/lib/scheduled-pickup";
import { useOrderRealtime } from "@/lib/use-order-realtime";

interface BankTransferInfo {
  request_id: string;
  order_id: string;
  order_code: string;
  payment_method: string;
  bank_bin: string;
  bank_short_name: string;
  bank_name: string;
  account_number: string;
  account_name: string;
  qr_url: string;
  qr_is_static: boolean;
  dynamic_qr_url?: string | null;
  vietqr_payload?: string | null;
  auto_reconcile_enabled?: boolean;
  has_fixed_amount: boolean;
  has_fixed_memo: boolean;
  expected_amount_vnd: number;
  received_amount_vnd: number | null;
  transfer_reference: string;
  status: string;
  status_label_vi: string;
  guidance_vi: string;
  customer_reported_at: string | null;
  verified_at: string | null;
  reservation_expires_at: string | null;
}

interface OrderDetail {
  order_id: string;
  order_code: string;
  location_name: string;
  fulfillment_mode: string;
  selected_payment_method: string;
  order_status: string;
  payment_status: string;
  fulfillment_status: string;
  cancel_request_status?: string | null;
  lifecycle_state?: string;
  lifecycle_label_vi?: string;
  reservation_ttl_seconds?: number | null;
  subtotal_vnd: number;
  discount_vnd: number;
  loyalty_points_redeemed?: number;
  loyalty_discount_vnd?: number;
  loyalty_points_earned?: number;
  delivery_slot_date?: string | null;
  delivery_slot_code?: string | null;
  delivery_slot_label_vi?: string | null;
  shipping_fee_vnd: number;
  tax_vnd: number;
  total_payable_vnd: number;
  paid_amount_vnd: number;
  refunded_amount_vnd: number;
  missing_amount_vnd?: number;
  refund_due_vnd?: number;
  refund_in_progress_vnd?: number;
  shipping_policy_version?: number | null;
  shipping_distance_basis?: string | null;
  shipping_distance_m?: number | null;
  shipping_distance_km?: number | null;
  shipping_snapshot?: {
    store_name?: string;
    store_address?: string;
    delivery_address?: string;
    delivery_note?: string | null;
    chargeable_extra_km?: number;
    policy_version?: number;
  } | null;
  carrier_name: string | null;
  tracking_code: string | null;
  reservation_expires_at: string | null;
  pickup_code: string | null;
  pickup_code_status: string | null;
  bank_transfer: BankTransferInfo | null;
  items: {
    order_item_id: number;
    sku?: string;
    product_code?: string | null;
    slug?: string | null;
    product_name: string;
    category?: string | null;
    brand_name?: string | null;
    pack_spec?: string | null;
    variant_id?: string | null;
    variant_name?: string | null;
    unit_label?: string | null;
    image_url?: string | null;
    photo_status?: PhotoStatus;
    specifications?: Record<string, string>;
    quantity: number;
    quantity_label_vi?: string;
    base_quantity_label_vi?: string | null;
    unit_price_vnd?: number;
    original_unit_price_vnd?: number | null;
    promo_discount_pct?: number;
    line_subtotal_vnd?: number;
    line_discount_vnd?: number;
    line_net_vnd: number;
    returned_quantity: number;
  }[];
  events: { event_type: string; summary_vi: string; created_at: string }[];
  promised_ready_at: string | null;
  schedule_proposals: ScheduleOffer[];
  service_review?: OrderServiceReviewData | null;
  item_reviews?: {
    review_id: string;
    order_item_id: number;
    product_name: string;
    rating: number;
    comment_text: string;
    store_reply_text: string | null;
    store_replied_at: string | null;
    created_at: string;
  }[];
}

interface PaymentMethodsResp {
  methods: { code: string; enabled: boolean }[];
}

async function copyText(value: string): Promise<boolean> {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(value);
      return true;
    }
  } catch {
    // Fall through to textarea copy fallback for HTTP local environments.
  }
  try {
    const area = document.createElement("textarea");
    area.value = value;
    area.setAttribute("readonly", "true");
    area.style.position = "fixed";
    area.style.left = "-9999px";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(area);
    return ok;
  } catch {
    return false;
  }
}

const REVIEW_AFTER_FIREWORKS_MS = 2900;

export default function OrderDetailPage() {
  const { orderId } = useParams<{ orderId: string }>();
  const router = useRouter();
  const { refreshAuthAndCart, mergeItemsIntoCart, openMiniCart } = useStorefront();
  const { fireGrandFireworks } = useCelebration();
  const reviewTimerRef = useRef<number | null>(null);
  useEffect(
    () => () => {
      if (reviewTimerRef.current !== null) window.clearTimeout(reviewTimerRef.current);
    },
    [],
  );
  const [order, setOrder] = useState<OrderDetail | null>(null);
  const [returningCart, setReturningCart] = useState(false);
  const [reordering, setReordering] = useState(false);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [vnpayEnabled, setVnpayEnabled] = useState(false);
  const [manualEnabled, setManualEnabled] = useState(true);
  const [transferBusy, setTransferBusy] = useState(false);
  const [cancelBusy, setCancelBusy] = useState(false);
  const [answering, setAnswering] = useState(false);
  const [reportingBusy, setReportingBusy] = useState(false);
  const [reportNote, setReportNote] = useState("");
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [qrVersion, setQrVersion] = useState(0);
  const [qrLoadError, setQrLoadError] = useState(false);
  const [reviewItemId, setReviewItemId] = useState<number | null>(null);
  const [rating, setRating] = useState(5);
  const [comment, setComment] = useState("");
  const [confirmReceivedBusy, setConfirmReceivedBusy] = useState(false);
  const [serviceReviewOpen, setServiceReviewOpen] = useState(false);
  const [nowMs, setNowMs] = useState<number>(() => Date.now());
  const [showPaidModal, setShowPaidModal] = useState(false);
  const [showPaidQrDetails, setShowPaidQrDetails] = useState(false);
  const expiryPolledForRef = useRef<string | null>(null);
  const vnpayAttemptKeyRef = useRef<string | null>(null);
  const wasUnpaidRef = useRef(false);
  const paidModalShownRef = useRef(false);

  const maybeOpenPaidSuccessModal = useCallback(
    (nextOrd: OrderDetail, isStatusRefresh: boolean) => {
      if (!isPaidOrder(nextOrd)) {
        wasUnpaidRef.current = true;
        return;
      }
      if (paidModalShownRef.current) return;
      const storageKey = `sf.paid_popup.${nextOrd.order_id}`;
      let alreadyShown = false;
      try {
        alreadyShown = window.sessionStorage.getItem(storageKey) === "1";
      } catch {
        alreadyShown = false;
      }
      const justTransitioned = isStatusRefresh && wasUnpaidRef.current;
      let justReturnedPaid = false;
      if (!isStatusRefresh && typeof window !== "undefined") {
        const qs = new URLSearchParams(window.location.search);
        const alreadyFulfillmentMoved =
          nextOrd.order_status === "COMPLETED" ||
          [
            "PACKED_READY_TO_SHIP",
            "READY_TO_SHIP",
            "HANDED_TO_CARRIER",
            "IN_TRANSIT",
            "DELIVERED",
            "PICKED_UP",
          ].includes(nextOrd.fulfillment_status);
        if (qs.get("paid") === "1" || qs.get("vnp_ResponseCode") === "00") {
          justReturnedPaid = true;
        } else if (!alreadyFulfillmentMoved && nextOrd.bank_transfer?.verified_at) {
          const verifiedMs = new Date(nextOrd.bank_transfer.verified_at).getTime();
          if (!Number.isNaN(verifiedMs) && Date.now() - verifiedMs <= 180_000) {
            justReturnedPaid = true;
          }
        }
      }
      if (justTransitioned || (!alreadyShown && justReturnedPaid)) {
        paidModalShownRef.current = true;
        try {
          window.sessionStorage.setItem(storageKey, "1");
        } catch {
          // Ignore private-mode storage failures.
        }
        setShowPaidModal(true);
        if (justTransitioned) {
          void refreshAuthAndCart();
        }
      }
    },
    [refreshAuthAndCart],
  );

  const fetchOrder = useCallback(async () => {
    if (!orderId) return;
    const res = await sfFetch<OrderDetail>(`orders/${encodeURIComponent(orderId)}`);
    setOrder(res);
    maybeOpenPaidSuccessModal(res, true);
  }, [orderId, maybeOpenPaidSuccessModal]);

  const handleRealtimeSnapshot = useCallback(
    (incoming: OrderDetail) => {
      setOrder(incoming);
      if (
        incoming.fulfillment_status === "HANDED_TO_CARRIER" ||
        incoming.fulfillment_status === "DELIVERED" ||
        incoming.order_status === "COMPLETED"
      ) {
        setShowPaidModal(false);
      }
      maybeOpenPaidSuccessModal(incoming, true);
    },
    [maybeOpenPaidSuccessModal],
  );

  const { status: realtimeStatus } = useOrderRealtime<OrderDetail>({
    enabled: Boolean(orderId && !loading),
    orderId,
    onOrderSnapshot: handleRealtimeSnapshot,
    onFallbackPoll: () => {
      void fetchOrder().catch(() => undefined);
    },
  });

  // Visual countdown indicator ONLY; Backend server clock remains sole authority for expiry!
  useEffect(() => {
    if (!order || order.order_status !== "AWAITING_PAYMENT" || order.payment_status === "PAID" || !order.reservation_expires_at) {
      return;
    }
    const expMs = new Date(order.reservation_expires_at).getTime();
    if (Number.isNaN(expMs)) return;
    const id = window.setInterval(() => {
      const cur = Date.now();
      setNowMs(cur);
      if (cur >= expMs && expiryPolledForRef.current !== order.reservation_expires_at) {
        expiryPolledForRef.current = order.reservation_expires_at;
        void fetchOrder().catch(() => undefined);
      }
    }, 1000);
    return () => window.clearInterval(id);
  }, [order, fetchOrder]);

  // Automatic status polling while awaiting bank transfer when SePay auto-reconciliation is enabled.
  useEffect(() => {
    if (
      !order ||
      order.order_status !== "AWAITING_PAYMENT" ||
      order.payment_status === "PAID" ||
      !order.bank_transfer?.auto_reconcile_enabled
    ) {
      return;
    }
    const id = window.setInterval(() => {
      if (typeof document !== "undefined" && document.visibilityState === "hidden") return;
      void fetchOrder().catch(() => undefined);
    }, 5_000);
    return () => window.clearInterval(id);
  }, [order, fetchOrder]);

  useEffect(() => {
    if (!orderId) return;
    let active = true;
    Promise.all([
      sfFetch<OrderDetail>(`orders/${encodeURIComponent(orderId)}`),
      sfFetch<PaymentMethodsResp>("payment-methods").catch(() => ({ methods: [] })),
    ])
      .then(async ([ord, pm]) => {
        if (!active) return;
        const manualOpt = pm.methods.find((m) => m.code === "BANK_TRANSFER_MANUAL");
        const vnpayOpt = pm.methods.find((m) => m.code === "VNPAY");
        setManualEnabled(Boolean(manualOpt?.enabled ?? true));
        setVnpayEnabled(Boolean(vnpayOpt?.enabled));

        if (
          ord.order_status === "AWAITING_PAYMENT" &&
          ord.payment_status !== "PAID" &&
          ord.selected_payment_method === "BANK_TRANSFER_MANUAL" &&
          !ord.bank_transfer
        ) {
          try {
            const btr = await sfFetch<BankTransferInfo>(
              `orders/${encodeURIComponent(ord.order_id)}/bank-transfer`,
              { method: "POST" },
            );
            if (!active) return;
            const mergedOrd = { ...ord, bank_transfer: btr };
            setOrder(mergedOrd);
            maybeOpenPaidSuccessModal(mergedOrd, false);
            return;
          } catch {
            // Keep order visible so customer can retry loading transfer details.
          }
        }
        setOrder(ord);
        maybeOpenPaidSuccessModal(ord, false);
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : "Không thể tải chi tiết đơn hàng.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [orderId, maybeOpenPaidSuccessModal]);

  async function reload() {
    if (!orderId) return;
    setRefreshing(true);
    setError(null);
    try {
      await fetchOrder();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể cập nhật trạng thái đơn hàng.");
    } finally {
      setRefreshing(false);
    }
  }

  async function initBankTransfer() {
    if (!order) return;
    setTransferBusy(true);
    setError(null);
    try {
      const btr = await sfFetch<BankTransferInfo>(
        `orders/${encodeURIComponent(order.order_id)}/bank-transfer`,
        { method: "POST" },
      );
      setOrder({ ...order, selected_payment_method: "BANK_TRANSFER_MANUAL", bank_transfer: btr });
      setQrLoadError(false);
      setQrVersion((v) => v + 1);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải thông tin chuyển khoản ngân hàng.");
    } finally {
      setTransferBusy(false);
    }
  }

  async function reportTransferred() {
    if (!order) return;
    setReportingBusy(true);
    setError(null);
    setNotice(null);
    try {
      const btr = await sfFetch<BankTransferInfo>(
        `orders/${encodeURIComponent(order.order_id)}/bank-transfer/report`,
        { method: "POST", body: JSON.stringify({ note: reportNote.trim() || null }) },
      );
      setOrder({ ...order, bank_transfer: btr });
      setNotice("Đã gửi báo chuyển khoản. Cửa hàng đang đối soát.");
      await Promise.all([fetchOrder(), refreshAuthAndCart()]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể gửi thông báo đã chuyển khoản.");
    } finally {
      setReportingBusy(false);
    }
  }

  async function returnToCartWithoutPaying() {
    if (!order) return;
    setReturningCart(true);
    setError(null);
    setNotice(null);
    try {
      await sfFetch(`orders/${encodeURIComponent(order.order_id)}/return-to-cart`, {
        method: "POST",
      });
      await refreshAuthAndCart();
      router.push("/cart");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể quay lại giỏ hàng lúc này.");
      setReturningCart(false);
    }
  }

  async function reorderThisOrder() {
    if (!order || reordering) return;
    const validItems = order.items.filter((it) => Boolean(it.sku) && it.quantity >= 1);
    if (validItems.length === 0) return;
    setReordering(true);
    setError(null);
    const res = await mergeItemsIntoCart(
      validItems.map((it) => ({
        product_sku: it.sku!,
        variant_id: it.variant_id ?? null,
        quantity: it.quantity,
      })),
    );
    setReordering(false);
    if (res.ok) {
      openMiniCart();
    }
  }

  async function handleCopy(key: string, value: string) {
    const ok = await copyText(value);
    if (ok) {
      setCopiedKey(key);
      window.setTimeout(() => setCopiedKey((cur) => (cur === key ? null : cur)), 2000);
    } else {
      setError("Trình duyệt không cho phép sao chép tự động. Vui lòng chọn và sao chép thủ công.");
    }
  }

  async function payWithVnpay() {
    if (!order) return;
    setError(null);
    try {
      if (!vnpayAttemptKeyRef.current) {
        vnpayAttemptKeyRef.current = `vnp_${order.order_id}_${Date.now()}`.slice(0, 64);
      }
      const att = await sfFetch<{ payment_url: string }>(
        `orders/${encodeURIComponent(order.order_id)}/payment-attempts`,
        {
          method: "POST",
          body: JSON.stringify({
            env_mode: "sandbox",
            idempotency_key: vnpayAttemptKeyRef.current,
          }),
        },
      );
      const parsedPay = new URL(att.payment_url);
      if (parsedPay.protocol !== "https:") {
        throw new Error("Đường dẫn cổng thanh toán không an toàn.");
      }
      window.location.href = parsedPay.toString();
    } catch (e) {
      vnpayAttemptKeyRef.current = null;
      setError(e instanceof Error ? e.message : "Cổng thanh toán VNPAY hiện chưa sẵn sàng.");
    }
  }

  async function cancelOrder() {
    if (!order || cancelBusy) return;
    setCancelBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await sfFetch<OrderDetail>(
        `orders/${encodeURIComponent(order.order_id)}/cancel`,
        { method: "POST" },
      );
      setOrder(updated);
      setNotice(
        updated.order_status === "CANCELLED"
          ? "Đơn hàng đã được hủy."
          : "Đã gửi yêu cầu hủy. Cửa hàng sẽ kiểm tra và phản hồi cho bạn.",
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể hủy đơn hàng lúc này.");
    } finally {
      setCancelBusy(false);
    }
  }

  async function answerSchedule(offer: ScheduleOffer, decision: ScheduleAnswer) {
    if (!order || answering) return;
    const wasPaid = isPaidOrder(order);
    setAnswering(true);
    setError(null);
    setNotice(null);
    try {
      let updated = await sfFetch<OrderDetail>(
        `orders/${encodeURIComponent(order.order_id)}/schedule/${encodeURIComponent(offer.schedule_id)}/decision`,
        { method: "POST", body: JSON.stringify({ decision }) },
      );
      if (
        updated.order_status === "AWAITING_PAYMENT" &&
        updated.selected_payment_method === "BANK_TRANSFER_MANUAL" &&
        !updated.bank_transfer
      ) {
        const transfer = await sfFetch<BankTransferInfo>(
          `orders/${encodeURIComponent(order.order_id)}/bank-transfer`,
          { method: "POST" },
        ).catch(() => null); // Thẻ thanh toán có nút tải lại mã QR.
        if (transfer) updated = { ...updated, bank_transfer: transfer };
      }
      setOrder(updated);
      setNotice(
        decision === "ACCEPTED"
          ? wasPaid
            ? "Đã đổi ngày nhận hàng."
            : "Đã chốt ngày nhận. Mời bạn thanh toán để cửa hàng chuẩn bị."
          : decision === "DECLINED"
            ? wasPaid
              ? "Ngày nhận đã hẹn được giữ nguyên."
              : "Đã báo cửa hàng. Bạn sẽ nhận được một ngày khác tại đây."
            : updated.order_status === "CANCELLED"
              ? "Đơn hàng đã được hủy."
              : "Đã gửi yêu cầu hủy.",
      );
    } catch (e) {
      // Ngày hẹn có thể vừa được thay hoặc hết hạn, nên đọc lại đơn để hiện đúng tình trạng.
      await fetchOrder().catch(() => undefined);
      setError(e instanceof Error ? e.message : "Không thể gửi câu trả lời lúc này.");
    } finally {
      setAnswering(false);
    }
  }

  async function confirmDeliveryReceived() {
    if (!order || confirmReceivedBusy) return;
    setConfirmReceivedBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await sfFetch<OrderDetail>(
        `orders/${encodeURIComponent(order.order_id)}/confirm-received`,
        { method: "POST" },
      );
      setOrder(updated);
      const pts = updated.loyalty_points_earned ?? 0;
      setNotice(
        pts > 0
          ? `Chúc mừng bạn đã nhận hàng thành công! Bạn đã được cộng +${pts.toLocaleString("vi-VN")} điểm thưởng hội viên.`
          : "Chúc mừng bạn đã nhận hàng thành công! Mời bạn gửi đánh giá chất lượng dịch vụ nhé.",
      );
      fireGrandFireworks();
      if (!updated.service_review) {
        // The review sheet waits for the fireworks instead of opening underneath them.
        const wait = prefersReducedMotion() ? 0 : REVIEW_AFTER_FIREWORKS_MS;
        reviewTimerRef.current = window.setTimeout(() => setServiceReviewOpen(true), wait);
      }
      void refreshAuthAndCart();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể xác nhận đã nhận hàng lúc này.");
      await fetchOrder().catch(() => undefined);
    } finally {
      setConfirmReceivedBusy(false);
    }
  }

  async function submitReview() {
    if (!order || !reviewItemId || comment.trim().length < 5) return;
    try {
      await sfFetch(`orders/${encodeURIComponent(order.order_id)}/reviews`, {
        method: "POST",
        body: JSON.stringify({ order_item_id: reviewItemId, rating, comment_text: comment.trim() }),
      });
      setReviewItemId(null);
      setComment("");
      setNotice("Cảm ơn bạn! Đánh giá đã được ghi nhận.");
      await fetchOrder();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể gửi đánh giá.");
    }
  }

  if (loading && !order) {
    return (
      <div className="space-y-5" aria-label="Đang tải chi tiết đơn hàng">
        <div className="h-20 animate-pulse rounded-2xl border border-[#E3EDE7] bg-white" />
        <div className="grid gap-5 md:grid-cols-2">
          <div className="h-72 animate-pulse rounded-2xl border border-[#E3EDE7] bg-white" />
          <div className="h-72 animate-pulse rounded-2xl border border-[#E3EDE7] bg-white" />
        </div>
      </div>
    );
  }
  if (error && !order) {
    return (
      <div className="space-y-3 rounded-2xl border border-red-200 bg-red-50 p-6 text-sm text-red-800">
        <p>{error}</p>
        <button
          type="button"
          onClick={() => window.location.reload()}
          className="rounded-lg bg-white px-3 py-1.5 text-xs font-medium text-red-900 shadow-xs"
        >
          Thử lại
        </button>
      </div>
    );
  }
  if (!order) return null;

  const btr = order.bank_transfer;
  const moneyNotice = describeOrderMoney(order);
  // Tiền đã về nhưng chưa khớp, hoặc đang được trả lại: không mời khách chuyển thêm.
  const nothingToSend = moneyNotice !== null && moneyNotice.kind !== "SHORT";
  const showBankTransferCard =
    !nothingToSend &&
    (btr !== null ||
      (order.order_status === "AWAITING_PAYMENT" &&
        order.payment_status !== "PAID" &&
        order.selected_payment_method === "BANK_TRANSFER_MANUAL"));

  const amountToSend = order.missing_amount_vnd && order.paid_amount_vnd > 0 ? order.missing_amount_vnd : (btr?.expected_amount_vnd ?? 0);
  const canReportRest =
    btr?.status === "RECONCILIATION_REQUIRED" && moneyNotice?.kind === "SHORT" && !btr.customer_reported_at;

  const statusTone =
    isPaidOrder(order)
      ? "border-emerald-200 bg-emerald-50 text-emerald-900"
      : btr?.status === "CUSTOMER_REPORTED"
        ? "border-amber-200 bg-amber-50 text-amber-900"
        : btr?.status === "RECONCILIATION_REQUIRED" ||
            order.order_status === "EXCEPTION_REVIEW" ||
            order.payment_status === "RECONCILIATION_REQUIRED" ||
            order.payment_status === "OVERPAID_REVIEW" ||
            order.payment_status === "LATE_PAYMENT_EXCEPTION"
          ? "border-orange-200 bg-orange-50 text-orange-900"
          : btr?.status === "EXPIRED" || btr?.status === "CANCELLED" || order.order_status === "EXPIRED"
            ? "border-stone-300 bg-stone-100 text-stone-700"
            : "border-[#B7E4C7] bg-[#E9F7EE] text-[#0B5329]";

  const scheduled = isScheduledPickup(order.fulfillment_mode);
  const isPreorder = order.fulfillment_mode === "PREORDER_PICKUP";

  const primaryStatusBadgeLabel =
    order.payment_status === "LATE_PAYMENT_EXCEPTION" || order.lifecycle_state === "LATE_PAYMENT_EXCEPTION"
      ? "Đơn bị ảnh hưởng do thanh toán đến muộn"
      : moneyNotice
        ? moneyNotice.badge
        : btr?.status === "CUSTOMER_REPORTED" && order.payment_status !== "PAID"
          ? "Chờ xác minh chuyển khoản"
          : order.order_status === "AWAITING_PAYMENT" && order.payment_status !== "PAID"
            ? (scheduled ? order.lifecycle_label_vi : null) ?? "Đang giữ hàng · Chờ thanh toán"
            : isPaidOrder(order) && order.fulfillment_status && order.fulfillment_status !== "PENDING"
              ? `${PAYMENT_STATUS_VI[order.payment_status] ?? "Đã thanh toán"} · ${FULFILLMENT_STATUS_VI[order.fulfillment_status] ?? ""}`
              : (order.lifecycle_label_vi ?? ORDER_STATUS_VI[order.order_status] ?? PAYMENT_STATUS_VI[order.payment_status] ?? "Đang xử lý");

  const remainingHoldSec =
    order.reservation_expires_at && order.order_status === "AWAITING_PAYMENT" && order.payment_status !== "PAID"
      ? Math.max(0, Math.floor((new Date(order.reservation_expires_at).getTime() - nowMs) / 1000))
      : null;
  const remainingHoldText =
    remainingHoldSec !== null
      ? `${String(Math.floor(remainingHoldSec / 60)).padStart(2, "0")}:${String(remainingHoldSec % 60).padStart(2, "0")}`
      : null;

  return (
    <div className="space-y-6">
      <Breadcrumbs items={[{ label: "Đơn hàng của tôi", href: "/orders" }, { label: `Đơn ${order.order_code}` }]} />
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E3EDE7] bg-white p-5">
        <div>
          <h1 className="text-xl font-extrabold text-[#0E2419]">Đơn hàng {order.order_code}</h1>
          <p className="mt-1 text-xs text-[#3E5649]">
            {order.location_name} · {FULFILLMENT_MODE_VI[order.fulfillment_mode] ?? "Nhận tại quầy"}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className={`inline-flex items-center rounded-full border px-3 py-1 font-semibold whitespace-nowrap ${statusTone}`}>
            {primaryStatusBadgeLabel}
          </span>
          <button
            type="button"
            disabled={refreshing}
            onClick={() => void reload()}
            className="inline-flex min-h-[36px] items-center gap-1 rounded-full border border-[#C7DDD0] bg-white px-3 py-1 font-medium text-[#0E2419] hover:bg-[#EFF8F2] disabled:opacity-50"
          >
            <RefreshCw className={`h-3 w-3 ${refreshing ? "animate-spin" : ""}`} />
            Làm mới
          </button>
          {order.items.some((it) => Boolean(it.sku)) ? (
            <button
              type="button"
              data-testid="order-detail-reorder-btn"
              disabled={reordering}
              onClick={() => void reorderThisOrder()}
              className="inline-flex min-h-[36px] items-center gap-1.5 rounded-full border border-[#15803D] bg-[#EAF6EE] px-3.5 py-1 font-bold text-[#0E6B38] transition hover:bg-[#15803D] hover:text-white active:scale-[0.96] disabled:opacity-50"
            >
              {reordering ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              {reordering ? "Đang thêm…" : "Đặt lại đơn này"}
            </button>
          ) : null}
        </div>
      </div>

      {error ? (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] px-4 py-3 text-sm text-[#0B5329]">
          {notice}
        </div>
      ) : null}

      {order.order_status === "EXPIRED" ? (
        <div
          role="alert"
          data-testid="order-expired-banner"
          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-stone-300 bg-stone-100 px-5 py-4 text-xs text-stone-800"
        >
          <div className="space-y-1">
            <p className="text-sm font-bold text-stone-900">{isPreorder ? "Hết hạn thanh toán" : "Hết hạn giữ hàng"}</p>
            <p>
              {isPreorder
                ? "Đơn đặt trước này đã quá thời hạn thanh toán. Nếu bạn vẫn cần hàng, vui lòng gửi một yêu cầu đặt trước mới."
                : "Thời hạn giữ tồn kho cho đơn này đã kết thúc theo thời gian máy chủ và tồn kho đã được hoàn trả. Nếu bạn chưa thanh toán, vui lòng kiểm tra lại tồn kho để đặt lại đơn mới."}
            </p>
          </div>
          <Link
            href="/cart"
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-full bg-[#15803D] px-4 py-1.5 font-bold text-white hover:bg-[#126B32]"
          >
            <ShoppingCart className="h-3.5 w-3.5" aria-hidden="true" />
            Kiểm tra giỏ &amp; Đặt lại
          </Link>
        </div>
      ) : null}

      {moneyNotice ? (
        <div
          role="status"
          data-testid="order-reconciliation-banner"
          className={`space-y-1 rounded-2xl border px-5 py-4 text-xs ${
            moneyNotice.kind === "PAID"
              ? "border-[#B7E4C7] bg-[#E9F7EE] text-[#0B5329]"
              : "border-orange-200 bg-orange-50 text-orange-950"
          }`}
        >
          <p className="text-sm font-bold">{moneyNotice.title}</p>
          <p>{moneyNotice.text}</p>
        </div>
      ) : null}

      {scheduled ? (
        <ScheduledPickupCard order={order} busy={answering} onAnswer={(offer, answer) => void answerSchedule(offer, answer)} />
      ) : null}

      {order.fulfillment_mode === "DELIVERY" ? (
        <DeliveryProgressStepper
          order={order}
          realtimeStatus={realtimeStatus}
          confirmBusy={confirmReceivedBusy}
          onConfirmReceived={confirmDeliveryReceived}
          onOpenReviewModal={() => setServiceReviewOpen(true)}
        />
      ) : null}

      {order.service_review ? (
        <OrderServiceReviewCard review={order.service_review} />
      ) : null}

      {showBankTransferCard ? (
        <section
          aria-label="Thanh toán chuyển khoản ngân hàng"
          className="rounded-2xl border border-[#E3EDE7] bg-white p-5 sm:p-6 shadow-xs"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#EEF5F0] pb-4">
            <div className="flex items-center gap-2">
              <QrCode className="h-5 w-5 text-[#15803D]" />
              <h2 className="text-base font-bold text-[#0E2419]">
                Thanh toán chuyển khoản ngân hàng
              </h2>
            </div>
            {btr ? (
              <span className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${statusTone}`}>
                {btr.status === "VERIFIED_PAID" ? (
                  <CheckCircle2 className="h-3.5 w-3.5" />
                ) : btr.status === "CUSTOMER_REPORTED" ? (
                  <Clock className="h-3.5 w-3.5" />
                ) : btr.status === "RECONCILIATION_REQUIRED" ? (
                  <AlertTriangle className="h-3.5 w-3.5" />
                ) : null}
                {btr.status_label_vi}
              </span>
            ) : null}
          </div>

          {btr && isPaidOrder(order) && btr.status === "VERIFIED_PAID" && !showPaidQrDetails ? (
            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/70 px-4 py-3 text-xs text-emerald-950">
              <div className="space-y-0.5">
                <p className="font-bold text-emerald-900">
                  Đã xác nhận nhận đủ {formatVnd(btr.received_amount_vnd ?? btr.expected_amount_vnd)}
                </p>
                <p className="text-emerald-800">
                  {normalizeBankNameVi(btr.bank_name, btr.bank_bin)} · Nội dung {btr.transfer_reference}
                  {btr.verified_at ? ` · ${formatDateTimeVi(btr.verified_at)}` : ""}
                </p>
              </div>
              <button
                type="button"
                aria-expanded={showPaidQrDetails}
                onClick={() => setShowPaidQrDetails(true)}
                className="inline-flex min-h-[36px] items-center gap-1.5 rounded-full border border-emerald-300 bg-white px-3.5 py-1.5 text-xs font-bold text-emerald-900 transition hover:bg-emerald-100"
              >
                <span>Xem lại mã QR &amp; chi tiết</span>
                <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>
          ) : !btr ? (
            <div className="mt-4 space-y-3 text-sm text-[#3E5649]">
              <p>Thông tin mã QR chuyển khoản cho đơn hàng này chưa được khởi tạo.</p>
              <button
                type="button"
                disabled={transferBusy || !manualEnabled}
                onClick={() => void initBankTransfer()}
                className="inline-flex min-h-[42px] items-center gap-2 rounded-full bg-[#15803D] px-5 py-2 text-sm font-bold text-white hover:bg-[#126B32] disabled:opacity-50"
              >
                <QrCode className="h-4 w-4" />
                {transferBusy ? "Đang tải mã QR…" : "Hiển thị mã QR chuyển khoản"}
              </button>
            </div>
          ) : (
            <div className="mt-5 grid gap-6 md:grid-cols-[minmax(0,300px)_1fr] md:items-start">
              <div className="mx-auto flex w-full max-w-[300px] flex-col items-center rounded-2xl border border-[#E3EDE7] bg-[#F7FAF8] p-4">
                {qrLoadError ? (
                  <div className="flex min-h-[240px] w-full flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-red-300 bg-red-50/70 p-4 text-center text-xs text-red-800">
                    <AlertTriangle className="h-6 w-6 text-red-600" />
                    <p>Không tải được ảnh mã QR chuyển khoản. Vui lòng thử tải lại.</p>
                    <button
                      type="button"
                      onClick={() => {
                        setQrLoadError(false);
                        setQrVersion((v) => v + 1);
                      }}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-white px-3 py-1.5 font-medium text-red-900 shadow-xs"
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      Tải lại mã QR
                    </button>
                  </div>
                ) : (
                  <div className="qr-media-stage w-full rounded-xl bg-white p-3 shadow-xs">
                    {btr.dynamic_qr_url ? (
                      <div className="mb-2 flex items-center justify-between gap-2 border-b border-[#EEF5F0] pb-2 text-[11px]">
                        <span className="font-extrabold tracking-tight text-[#0B5329]">
                          VietQR · NAPAS 247
                        </span>
                        <span className="rounded-full bg-[#E9F7EE] px-2 py-0.5 font-bold text-[#15803D]">
                          {btr.bank_short_name}
                        </span>
                      </div>
                    ) : null}
                    <img
                      src={
                        btr.dynamic_qr_url
                          ? `/api/storefront/orders/${encodeURIComponent(order.order_id)}/bank-transfer/qr?v=${qrVersion}&amt=${amountToSend}`
                          : `/api/storefront/payments/bank-transfer-qr?v=${qrVersion}`
                      }
                      alt={`Mã VietQR chuyển khoản ${normalizeBankNameVi(btr.bank_name, btr.bank_bin)} cho ${btr.account_name} số tài khoản ${btr.account_number}`}
                      width={btr.dynamic_qr_url ? 320 : 872}
                      height={btr.dynamic_qr_url ? 320 : 1136}
                      onError={() => setQrLoadError(true)}
                      className="mx-auto h-auto w-full rounded-lg bg-white object-contain"
                    />
                    {btr.dynamic_qr_url ? (
                      <div className="mt-2 border-t border-[#EEF5F0] pt-2 text-center text-[11px]">
                        <p className="font-bold tracking-wide text-[#0E2419]">{btr.account_name}</p>
                        <p className="font-mono font-semibold tabular-nums text-[#3E5649]">
                          {btr.account_number}
                        </p>
                      </div>
                    ) : null}
                  </div>
                )}
                <p className="mt-3 text-center text-[11px] leading-relaxed text-[#3E5649]">
                  {btr.dynamic_qr_url
                    ? "Quét mã VietQR bằng ứng dụng ngân hàng — tự điền sẵn số tiền và nội dung chuyển khoản."
                    : "Quét mã QR, nhập đúng số tiền và nội dung bên cạnh."}
                </p>
                {btr.auto_reconcile_enabled && order.order_status === "AWAITING_PAYMENT" && order.payment_status !== "PAID" ? (
                  <p
                    data-testid="auto-reconcile-live-badge"
                    className="mt-2 inline-flex items-center gap-1.5 rounded-full border border-[#B7E4C7] bg-[#E9F7EE] px-2.5 py-1 text-[11px] font-medium text-[#0B5329]"
                  >
                    <span className="h-2 w-2 rounded-full bg-[#15803D] animate-pulse" aria-hidden="true" />
                    Tự động xác nhận sau 3–5 giây
                  </p>
                ) : null}
              </div>

              <div className="space-y-4">
                <div className="divide-y divide-[#EEF5F0] rounded-2xl border border-[#E3EDE7] bg-white text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                    <span className="text-xs text-[#3E5649]">Ngân hàng</span>
                    <span className="font-semibold text-[#0E2419]">
                      {normalizeBankNameVi(btr.bank_name, btr.bank_bin)}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                    <span className="text-xs text-[#3E5649]">Chủ tài khoản</span>
                    <span className="font-semibold tracking-wide text-[#0E2419]">
                      {btr.account_name}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                    <div>
                      <span className="block text-xs text-[#3E5649]">Số tài khoản</span>
                      <span className="font-mono text-base font-bold tabular-nums text-[#0E2419]">
                        {btr.account_number}
                      </span>
                    </div>
                    <button
                      type="button"
                      data-testid="copy-account-number"
                      onClick={() => void handleCopy("acct", btr.account_number)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#C7DDD0] px-3 py-1.5 text-xs font-medium text-[#0E2419] hover:bg-[#EFF8F2] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
                    >
                      {copiedKey === "acct" ? (
                        <>
                          <Check className="h-3.5 w-3.5 text-[#15803D]" />
                          Đã sao chép
                        </>
                      ) : (
                        <>
                          <Copy className="h-3.5 w-3.5" />
                          Sao chép
                        </>
                      )}
                    </button>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                    <div>
                      <span className="block text-xs text-[#3E5649]">{moneyNotice?.kind === "SHORT" ? "Số tiền cần chuyển thêm" : "Số tiền cần chuyển"}</span>
                      <span className="text-lg font-extrabold tabular-nums text-[#0B5329]">
                        {formatVnd(amountToSend)}
                      </span>
                    </div>
                    <button
                      type="button"
                      data-testid="copy-amount"
                      onClick={() => void handleCopy("amt", String(amountToSend))}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#C7DDD0] px-3 py-1.5 text-xs font-medium text-[#0E2419] hover:bg-[#EFF8F2] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
                    >
                      {copiedKey === "amt" ? (
                        <>
                          <Check className="h-3.5 w-3.5 text-[#15803D]" />
                          Đã sao chép
                        </>
                      ) : (
                        <>
                          <Copy className="h-3.5 w-3.5" />
                          Sao chép số tiền
                        </>
                      )}
                    </button>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                    <div>
                      <span className="block text-xs text-[#3E5649]">Nội dung chuyển khoản</span>
                      <span className="font-mono text-base font-bold text-[#0E2419]">
                        {btr.transfer_reference}
                      </span>
                    </div>
                    <button
                      type="button"
                      data-testid="copy-transfer-ref"
                      onClick={() => void handleCopy("ref", btr.transfer_reference)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#C7DDD0] px-3 py-1.5 text-xs font-medium text-[#0E2419] hover:bg-[#EFF8F2] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
                    >
                      {copiedKey === "ref" ? (
                        <>
                          <Check className="h-3.5 w-3.5 text-[#15803D]" />
                          Đã sao chép
                        </>
                      ) : (
                        <>
                          <Copy className="h-3.5 w-3.5" />
                          Sao chép nội dung
                        </>
                      )}
                    </button>
                  </div>
                </div>

                {order.reservation_expires_at && order.order_status === "AWAITING_PAYMENT" ? (
                  <div
                    data-testid="order-reservation-hold-box"
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] px-3.5 py-2.5 text-xs text-[#0B5329]"
                  >
                    <span className="inline-flex items-center gap-1.5">
                      <Clock className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                      {isPreorder ? "Vui lòng thanh toán trước" : "Đang giữ hàng đến"}{" "}
                      <strong className="text-[#0E2419]">
                        {formatDateTimeVi(order.reservation_expires_at)}
                      </strong>
                    </span>
                    {remainingHoldText ? (
                      <span className="rounded-full bg-white px-2.5 py-0.5 font-mono font-bold tabular-nums text-[#15803D]">
                        Còn lại {remainingHoldText}
                      </span>
                    ) : null}
                  </div>
                ) : null}

                {(btr.status === "AWAITING_TRANSFER" || canReportRest) && order.order_status === "AWAITING_PAYMENT" ? (
                  <div className="space-y-3 rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] p-4">
                    <label className="block text-xs font-medium text-[#0E2419]">
                      Ghi chú thêm cho cửa hàng (tùy chọn)
                      <input
                        value={reportNote}
                        onChange={(e) => setReportNote(e.target.value)}
                        placeholder="Ví dụ: Đã chuyển lúc 14:25 từ tài khoản cá nhân"
                        className="mt-1 w-full rounded-xl border border-[#C7DDD0] bg-white px-3 py-2 text-base focus:border-[#15803D] focus:outline-none sm:text-sm"
                      />
                    </label>
                    <button
                      type="button"
                      data-testid="btn-i-have-transferred"
                      disabled={reportingBusy || returningCart}
                      onClick={() => void reportTransferred()}
                      className="inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-full bg-[#15803D] px-4 py-2.5 text-sm font-bold text-white hover:bg-[#126B32] disabled:opacity-50"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      {reportingBusy ? "Đang gửi yêu cầu kiểm tra…" : canReportRest ? "Tôi đã chuyển phần còn thiếu" : "Tôi đã chuyển khoản"}
                    </button>
                    {canReportRest ? null : (
                      <>
                      <button
                        type="button"
                        data-testid="btn-return-to-cart"
                        disabled={returningCart || reportingBusy}
                        onClick={() => void returnToCartWithoutPaying()}
                        className="inline-flex min-h-[42px] w-full items-center justify-center gap-2 rounded-full border border-[#C7DDD0] bg-white px-4 py-2 text-xs font-bold text-[#0E2419] transition hover:border-[#15803D] hover:bg-[#EFF8F2] disabled:opacity-50"
                      >
                        <ArrowLeft className="h-3.5 w-3.5" />
                        <ShoppingCart className="h-3.5 w-3.5 text-[#15803D]" />
                        {returningCart ? "Đang quay lại giỏ hàng…" : "Quay lại giỏ hàng (Chưa thanh toán)"}
                      </button>
                      <p className="text-center text-[11px] text-[#5D7367]">
                        Nếu bạn chưa thanh toán và quay lại, các sản phẩm vẫn được giữ nguyên trong giỏ hàng.
                      </p>
                      </>
                    )}
                  </div>
                ) : btr.status === "CUSTOMER_REPORTED" ? (
                  <div className="space-y-1 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
                    <p className="font-semibold">Chờ xác nhận chuyển khoản</p>
                    <p>
                      Cửa hàng đã nhận được thông báo của bạn lúc{" "}
                      {formatDateTimeVi(btr.customer_reported_at)}. Nhân viên sẽ kiểm tra sao kê ngân hàng và cập nhật trạng thái đơn hàng.
                    </p>
                  </div>
                ) : btr.status === "VERIFIED_PAID" ? (
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-900">
                    <div className="space-y-1">
                      <p className="font-semibold">Đã xác nhận nhận tiền</p>
                      <p>
                        Cửa hàng đã xác minh nhận đủ {formatVnd(btr.received_amount_vnd ?? btr.expected_amount_vnd)} lúc{" "}
                        {formatDateTimeVi(btr.verified_at)}.
                      </p>
                    </div>
                    {isPaidOrder(order) ? (
                      <button
                        type="button"
                        onClick={() => setShowPaidQrDetails(false)}
                        className="rounded-full border border-emerald-300 bg-white px-3 py-1 font-bold text-emerald-900 hover:bg-emerald-100"
                      >
                        Thu gọn mã QR
                      </button>
                    ) : null}
                  </div>
                ) : btr.status === "RECONCILIATION_REQUIRED" ? (
                  <div className="space-y-1 rounded-xl border border-orange-200 bg-orange-50 p-4 text-xs text-orange-900">
                    <p className="font-semibold">
                      {btr.customer_reported_at && moneyNotice?.kind === "SHORT"
                        ? `Bạn đã báo chuyển thêm lúc ${formatDateTimeVi(btr.customer_reported_at)}`
                        : "Cửa hàng đang kiểm tra khoản tiền này"}
                    </p>
                    <p>Vui lòng liên hệ cửa hàng nếu bạn cần bổ sung thông tin giao dịch.</p>
                  </div>
                ) : btr.status === "EXPIRED" || order.order_status === "EXPIRED" ? (
                  <div className="space-y-1 rounded-xl border border-stone-300 bg-stone-100 p-4 text-xs text-stone-700">
                    <p className="font-semibold">{isPreorder ? "Đã hết hạn thanh toán" : "Đã hết hạn giữ hàng"}</p>
                    <p>
                      Nếu bạn đã chuyển tiền sau thời điểm hết hạn, vui lòng liên hệ cửa hàng để được đối soát và hỗ trợ hoàn tiền.
                    </p>
                  </div>
                ) : null}
              </div>
            </div>
          )}
        </section>
      ) : null}

      {order.pickup_code && order.pickup_code_status === "ACTIVE" ? (
        <div className="rounded-2xl border border-[#B7E4C7] bg-[#E9F7EE] p-5 text-center">
          <p className="flex items-center justify-center gap-1.5 text-sm font-semibold text-[#0B5329]">
            <KeyRound className="h-4 w-4" />
            Mã nhận hàng dùng một lần của bạn
          </p>
          <p className="mt-2 font-mono text-3xl font-extrabold tracking-[0.25em] text-[#15803D]">
            {order.pickup_code}
          </p>
          <p className="mt-1 text-xs text-[#0B5329]">
            Vui lòng chỉ cung cấp mã này cho nhân viên khi nhận hàng trực tiếp tại quầy.
          </p>
        </div>
      ) : null}

      <div className="grid items-start gap-6 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <section
            data-testid="order-detail-products-section"
            className="space-y-4 rounded-2xl border border-[#E3EDE7] bg-white p-5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-extrabold text-[#0E2419]">Sản phẩm đã đặt</h2>
              <span className="rounded-full bg-[#E9F7EE] px-2.5 py-0.5 text-xs font-bold text-[#15803D] tabular-nums">
                {order.items.length} mặt hàng
              </span>
            </div>
            <div className="space-y-3">
              {order.items.map((it) => (
                <OrderProductLineCard
                  key={it.order_item_id}
                  testId={`order-item-${it.order_item_id}`}
                  productName={it.product_name}
                  sku={it.sku ?? ""}
                  productCode={it.product_code}
                  slug={it.slug}
                  imageUrl={it.image_url}
                  photoStatus={it.photo_status}
                  category={it.category}
                  brandName={it.brand_name}
                  packSpec={it.pack_spec}
                  variantName={it.variant_name}
                  unitLabel={it.unit_label}
                  specifications={it.specifications}
                  quantity={it.quantity}
                  quantityLabel={it.quantity_label_vi}
                  baseQuantityLabel={it.base_quantity_label_vi}
                  unitPriceVnd={it.unit_price_vnd}
                  originalUnitPriceVnd={it.original_unit_price_vnd}
                  promoDiscountPct={it.promo_discount_pct}
                  lineTotalVnd={it.line_net_vnd}
                  footerSlot={
                    it.returned_quantity > 0 || (it.line_discount_vnd ?? 0) > 0 || order.order_status === "COMPLETED" ? (
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                        <div className="flex flex-wrap items-center gap-2">
                          {it.returned_quantity > 0 ? (
                            <span className="inline-flex items-center rounded-full bg-[#FFFBEB] px-2.5 py-0.5 font-semibold text-[#B45309]">
                              Đã hoàn: {it.returned_quantity} {it.unit_label?.toLowerCase() ?? ""}
                            </span>
                          ) : null}
                          {(it.line_discount_vnd ?? 0) > 0 ? (
                            <span className="font-semibold text-[#15803D] tabular-nums">
                              Giảm ưu đãi: -{formatVnd(it.line_discount_vnd)}
                            </span>
                          ) : null}
                        </div>
                        {order.order_status === "COMPLETED" ? (
                          (order.item_reviews ?? []).some((r) => r.order_item_id === it.order_item_id) ? (
                            <span className="inline-flex items-center gap-1 rounded-full border border-[#B7E4C7] bg-[#E9F7EE] px-2.5 py-0.5 text-[11px] font-semibold text-[#0B5329]">
                              <Star className="h-3 w-3 fill-amber-400 text-amber-400" aria-hidden="true" />
                              Đã đánh giá{" "}
                              {(order.item_reviews ?? []).find((r) => r.order_item_id === it.order_item_id)?.rating ?? 5}/5
                            </span>
                          ) : (
                            <button
                              type="button"
                              onClick={() => setReviewItemId(it.order_item_id)}
                              className="inline-flex items-center gap-1 rounded-lg border border-[#C7DDD0] bg-white px-3 py-1 text-xs font-semibold text-[#0E2419] hover:border-[#15803D] hover:text-[#15803D]"
                            >
                              <Star className="h-3.5 w-3.5 text-amber-500" aria-hidden="true" />
                              Đánh giá sản phẩm
                            </button>
                          )
                        ) : null}
                      </div>
                    ) : undefined
                  }
                />
              ))}
            </div>
          </section>

          <section className="rounded-2xl border border-[#E3EDE7] bg-white p-5">
            <h2 className="text-base font-extrabold text-[#0E2419]">Tiến trình đơn hàng</h2>
            <ol className="mt-3 space-y-2 text-xs text-[#3E5649]">
              {order.events.map((ev, i) => (
                <li key={i}>
                  <strong className="text-[#0E2419]">{formatDateTimeVi(ev.created_at)}:</strong>{" "}
                  {ev.summary_vi}
                </li>
              ))}
            </ol>
          </section>
        </div>

        <aside className="h-fit space-y-4 rounded-2xl border border-[#E3EDE7] bg-white p-5 text-sm lg:sticky lg:top-24">
          <h2 className="text-base font-extrabold text-[#0E2419]">Thanh toán</h2>
          <dl className="space-y-1.5 text-xs">
            <div className="flex justify-between">
              <dt className="text-[#3E5649]">Tạm tính</dt>
              <dd className="tabular-nums">{formatVnd(order.subtotal_vnd)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[#3E5649]">Ưu đãi</dt>
              <dd className="tabular-nums">-{formatVnd(order.discount_vnd)}</dd>
            </div>
            {(order.loyalty_discount_vnd ?? 0) > 0 ? (
              <div className="flex justify-between text-[#15803D]">
                <dt>Đổi điểm hội viên ({order.loyalty_points_redeemed ?? 0} điểm)</dt>
                <dd className="font-semibold tabular-nums">-{formatVnd(order.loyalty_discount_vnd)}</dd>
              </div>
            ) : null}
            {order.delivery_slot_label_vi ? (
              <div className="flex justify-between gap-2 rounded-lg bg-[#F4FAF6] px-2.5 py-1.5 text-[#0B5329]" data-testid="order-detail-time-slot">
                <dt className="font-medium">Khung giờ chọn</dt>
                <dd className="text-right font-bold">{order.delivery_slot_label_vi}</dd>
              </div>
            ) : null}
            <div className="flex justify-between">
              <dt className="text-[#3E5649]">Phí giao</dt>
              <dd className="tabular-nums">{formatVnd(order.shipping_fee_vnd)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[#3E5649]">Thuế VAT</dt>
              <dd className="tabular-nums">{formatVnd(order.tax_vnd)}</dd>
            </div>
            <div className="flex justify-between border-t border-[#E3EDE7] pt-2 text-sm font-bold">
              <dt className="text-[#0E2419]">Tổng tiền</dt>
              <dd className="tabular-nums text-[#0B5329]">{formatVnd(order.total_payable_vnd)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[#3E5649]">Đã xác nhận thu</dt>
              <dd className="tabular-nums">{formatVnd(order.paid_amount_vnd)}</dd>
            </div>
            {(order.loyalty_points_earned ?? 0) > 0 ? (
              <div className="flex justify-between rounded-lg bg-[#ECFDF5] px-2.5 py-1.5 font-semibold text-[#0B5329]">
                <dt>Điểm thưởng đã tích</dt>
                <dd className="tabular-nums text-[#15803D]">
                  +{(order.loyalty_points_earned ?? 0).toLocaleString("vi-VN")} điểm (= {formatVnd(order.loyalty_points_earned ?? 0)})
                </dd>
              </div>
            ) : null}
            {order.refunded_amount_vnd > 0 ? (
              <div className="flex justify-between">
                <dt className="text-[#3E5649]">Đã hoàn tiền</dt>
                <dd className="tabular-nums text-amber-700">{formatVnd(order.refunded_amount_vnd)}</dd>
              </div>
            ) : null}
            {order.missing_amount_vnd && order.paid_amount_vnd > 0 ? (
              <div className="flex justify-between font-semibold text-orange-800">
                <dt>Còn thiếu</dt>
                <dd className="tabular-nums">{formatVnd(order.missing_amount_vnd)}</dd>
              </div>
            ) : null}
            {(order.refund_due_vnd ?? 0) + (order.refund_in_progress_vnd ?? 0) > 0 ? (
              <div className="flex justify-between">
                <dt className="text-[#3E5649]">Sẽ hoàn lại cho bạn</dt>
                <dd className="tabular-nums text-amber-700">
                  {formatVnd((order.refund_due_vnd ?? 0) + (order.refund_in_progress_vnd ?? 0))}
                </dd>
              </div>
            ) : null}
          </dl>

          {order.order_status === "AWAITING_PAYMENT" &&
          order.payment_status !== "PAID" &&
          order.selected_payment_method === "VNPAY" &&
          vnpayEnabled ? (
            <button
              type="button"
              onClick={() => void payWithVnpay()}
              className="inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-full bg-[#15803D] py-2.5 text-sm font-bold text-white hover:bg-[#126B32]"
            >
              <CreditCard className="h-4 w-4" />
              Thanh toán qua VNPAY
            </button>
          ) : null}

          {order.order_status !== "COMPLETED" &&
          order.order_status !== "CANCELLED" &&
          order.order_status !== "EXPIRED" &&
          !DISPATCHED_FULFILLMENT_STATUSES.includes(order.fulfillment_status) ? (
            order.cancel_request_status === "REQUESTED" ||
            order.cancel_request_status === "APPROVED_AWAITING_RETURN" ? (
              <p
                role="status"
                className="rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-3 py-2 text-xs font-medium text-[#92400E]"
              >
                Yêu cầu hủy đơn đang chờ cửa hàng duyệt. Đơn sẽ không được giao trong lúc này.
              </p>
            ) : (
              <>
                {order.cancel_request_status === "REJECTED" ? (
                  <p className="text-xs text-[#3E5649]">
                    Cửa hàng đã từ chối yêu cầu hủy trước đó; đơn đang tiếp tục được xử lý.
                  </p>
                ) : null}
                <button
                  type="button"
                  disabled={cancelBusy}
                  onClick={() => void cancelOrder()}
                  className="w-full rounded-xl border border-red-200 bg-red-50 py-2 text-xs font-medium text-red-700 hover:bg-red-100 disabled:opacity-50"
                >
                  {cancelBusy ? "Đang gửi…" : "Yêu cầu hủy đơn"}
                </button>
              </>
            )
          ) : null}

          {order.shipping_snapshot || order.shipping_distance_km !== undefined ? (
            <div className="space-y-1 rounded-xl bg-[#F7FAF8] p-3 text-xs text-[#3E5649]">
              <p className="font-semibold text-[#0E2419]">Chi tiết giao nhận đã chốt</p>
              {order.shipping_distance_km !== null && order.shipping_distance_km !== undefined ? (
                <p>
                  Khoảng cách tính phí: <strong className="text-[#0E2419]">{order.shipping_distance_km.toFixed(2)} km</strong>
                  {order.shipping_policy_version ? ` (Chính sách v${order.shipping_policy_version})` : ""}
                </p>
              ) : null}
              {order.shipping_snapshot?.delivery_address ? (
                <p>Địa chỉ nhận: {order.shipping_snapshot.delivery_address}</p>
              ) : null}
              {order.shipping_snapshot?.delivery_note ? (
                <p>Ghi chú giao: {order.shipping_snapshot.delivery_note}</p>
              ) : null}
            </div>
          ) : null}

          {order.tracking_code ? (
            <div className="rounded-xl bg-[#F7FAF8] p-3 text-xs">
              <p className="font-semibold text-[#0E2419]">Thông tin vận chuyển</p>
              <p className="mt-0.5 text-[#3E5649]">
                {order.carrier_name ?? "Đơn vị giao vận"} · Mã {order.tracking_code}
              </p>
            </div>
          ) : null}

          <Link
            href={`/support?order_id=${encodeURIComponent(order.order_id)}`}
            className="flex min-h-[40px] w-full items-center justify-center gap-1.5 rounded-xl border border-[#C7DDD0] bg-[#F7FAF8] px-3 py-2 text-xs font-semibold text-[#0B5329] transition hover:border-[#15803D] hover:bg-[#E9F7EE]"
          >
            Cần hỗ trợ cho đơn hàng này? Liên hệ CSKH →
          </Link>
        </aside>
      </div>

      <PaymentSuccessModal
        open={showPaidModal}
        onClose={() => setShowPaidModal(false)}
        orderCode={order.order_code}
        locationName={order.location_name}
        fulfillmentMode={order.fulfillment_mode}
        deliverySlotLabel={order.delivery_slot_label_vi}
        paidAmountVnd={order.paid_amount_vnd || order.total_payable_vnd}
        pointsEarned={order.loyalty_points_earned ?? 0}
        pointsRedeemed={order.loyalty_points_redeemed ?? 0}
        loyaltyDiscountVnd={order.loyalty_discount_vnd ?? 0}
      />

      <OrderServiceReviewModal
        open={serviceReviewOpen}
        orderId={order.order_id}
        orderCode={order.order_code}
        items={order.items.map((it) => ({
          order_item_id: it.order_item_id,
          product_name: it.product_name,
          quantity: it.quantity,
          variant_name: it.variant_name,
        }))}
        reviewedItemIds={(order.item_reviews ?? []).map((r) => r.order_item_id)}
        pointsEarned={order.loyalty_points_earned ?? 0}
        onClose={() => setServiceReviewOpen(false)}
        onSubmitted={(review) => {
          setServiceReviewOpen(false);
          setOrder((prev) => (prev ? { ...prev, service_review: review } : prev));
          setNotice("Cảm ơn bạn đã gửi phiếu đánh giá chất lượng dịch vụ & sản phẩm!");
          void fetchOrder().catch(() => undefined);
        }}
      />

      {reviewItemId ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <h3 className="text-base font-extrabold text-[#0E2419]">Gửi đánh giá sản phẩm đã mua</h3>
            <div className="mt-4 space-y-3 text-xs font-medium">
              <label className="block text-[#0E2419]">
                Số sao
                <select
                  value={rating}
                  onChange={(e) => setRating(Number(e.target.value))}
                  className="mt-1 w-full rounded-xl border border-[#C7DDD0] px-3 py-2 text-base focus:border-[#15803D] focus:outline-none sm:text-sm"
                >
                  <option value={5}>5 sao — Rất hài lòng</option>
                  <option value={4}>4 sao — Hài lòng</option>
                  <option value={3}>3 sao — Bình thường</option>
                  <option value={2}>2 sao — Chưa hài lòng</option>
                  <option value={1}>1 sao — Không hài lòng</option>
                </select>
              </label>
              <label className="block text-[#0E2419]">
                Nhận xét (tối thiểu 5 ký tự)
                <textarea
                  rows={3}
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#C7DDD0] px-3 py-2 text-base focus:border-[#15803D] focus:outline-none sm:text-sm"
                />
              </label>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setReviewItemId(null)}
                className="rounded-xl border border-[#C7DDD0] px-4 py-2 text-sm text-[#0E2419]"
              >
                Đóng
              </button>
              <button
                type="button"
                onClick={() => void submitReview()}
                className="rounded-xl bg-[#15803D] px-4 py-2 text-sm font-bold text-white hover:bg-[#126B32]"
              >
                Gửi đánh giá
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
