"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  CreditCard,
  KeyRound,
  QrCode,
  RefreshCw,
  Star,
} from "lucide-react";
import {
  FULFILLMENT_MODE_VI,
  FULFILLMENT_STATUS_VI,
  ORDER_STATUS_VI,
  PAYMENT_STATUS_VI,
  formatDateTimeVi,
  formatVnd,
  sfFetch,
} from "@/lib/api";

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
  subtotal_vnd: number;
  discount_vnd: number;
  shipping_fee_vnd: number;
  tax_vnd: number;
  total_payable_vnd: number;
  paid_amount_vnd: number;
  refunded_amount_vnd: number;
  carrier_name: string | null;
  tracking_code: string | null;
  reservation_expires_at: string | null;
  pickup_code: string | null;
  pickup_code_status: string | null;
  bank_transfer: BankTransferInfo | null;
  items: {
    order_item_id: number;
    product_name: string;
    quantity: number;
    line_net_vnd: number;
    returned_quantity: number;
  }[];
  events: { event_type: string; summary_vi: string; created_at: string }[];
  schedule_proposals: {
    schedule_id: string;
    proposed_ready_at: string;
    reason_vi: string;
    customer_decision: string;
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

export default function OrderDetailPage() {
  const { orderId } = useParams<{ orderId: string }>();
  const [order, setOrder] = useState<OrderDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [vnpayEnabled, setVnpayEnabled] = useState(false);
  const [manualEnabled, setManualEnabled] = useState(true);
  const [transferBusy, setTransferBusy] = useState(false);
  const [reportingBusy, setReportingBusy] = useState(false);
  const [reportNote, setReportNote] = useState("");
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [qrVersion, setQrVersion] = useState(0);
  const [qrLoadError, setQrLoadError] = useState(false);
  const [reviewItemId, setReviewItemId] = useState<number | null>(null);
  const [rating, setRating] = useState(5);
  const [comment, setComment] = useState("");

  const fetchOrder = useCallback(async () => {
    if (!orderId) return;
    const res = await sfFetch<OrderDetail>(`orders/${encodeURIComponent(orderId)}`);
    setOrder(res);
  }, [orderId]);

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
            setOrder({ ...ord, bank_transfer: btr });
            return;
          } catch {
            // Keep order visible so customer can retry loading transfer details.
          }
        }
        setOrder(ord);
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
  }, [orderId]);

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
      setOrder({ ...order, payment_status: "PENDING", bank_transfer: btr });
      setNotice("Đã ghi nhận thông báo chuyển khoản của bạn. Trạng thái hiện là Chờ xác nhận chuyển khoản cho đến khi cửa hàng đối chiếu xong.");
      await fetchOrder();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể gửi thông báo đã chuyển khoản.");
    } finally {
      setReportingBusy(false);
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
      const att = await sfFetch<{ payment_url: string }>(
        `orders/${encodeURIComponent(order.order_id)}/payment-attempts`,
        { method: "POST", body: JSON.stringify({ env_mode: "sandbox" }) },
      );
      const parsedPay = new URL(att.payment_url);
      if (parsedPay.protocol !== "https:") {
        throw new Error("Đường dẫn cổng thanh toán không an toàn.");
      }
      window.location.href = parsedPay.toString();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Cổng thanh toán VNPAY hiện chưa sẵn sàng.");
    }
  }

  async function cancelOrder() {
    if (!order) return;
    setError(null);
    setNotice(null);
    try {
      const updated = await sfFetch<OrderDetail>(
        `orders/${encodeURIComponent(order.order_id)}/cancel`,
        { method: "POST" },
      );
      setOrder(updated);
      setNotice("Đã gửi yêu cầu hủy đơn hàng.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể hủy đơn hàng lúc này.");
    }
  }

  async function decideSchedule(schedId: string, decision: "ACCEPTED" | "CANCEL_REQUESTED") {
    if (!order) return;
    try {
      const updated = await sfFetch<OrderDetail>(
        `orders/${encodeURIComponent(order.order_id)}/schedule/${encodeURIComponent(schedId)}/decision`,
        { method: "POST", body: JSON.stringify({ decision }) },
      );
      setOrder(updated);
      setNotice(decision === "ACCEPTED" ? "Đã xác nhận lịch hẹn mới." : "Đã gửi yêu cầu hủy.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể cập nhật lịch hẹn.");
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
    return <div className="py-12 text-center text-sm text-[#57534E]">Đang tải chi tiết đơn…</div>;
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
  const showBankTransferCard =
    btr !== null ||
    (order.order_status === "AWAITING_PAYMENT" &&
      order.payment_status !== "PAID" &&
      order.selected_payment_method === "BANK_TRANSFER_MANUAL");

  const statusTone =
    btr?.status === "VERIFIED_PAID" || order.payment_status === "PAID"
      ? "border-emerald-200 bg-emerald-50 text-emerald-900"
      : btr?.status === "CUSTOMER_REPORTED"
        ? "border-amber-200 bg-amber-50 text-amber-900"
        : btr?.status === "RECONCILIATION_REQUIRED" || order.order_status === "EXCEPTION_REVIEW"
          ? "border-orange-200 bg-orange-50 text-orange-900"
          : btr?.status === "EXPIRED" || btr?.status === "CANCELLED" || order.order_status === "EXPIRED"
            ? "border-stone-300 bg-stone-100 text-stone-700"
            : "border-[#99F6E4] bg-[#F0FDFA] text-[#115E59]";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-[#E7E5E4] bg-white p-5">
        <div>
          <h1 className="text-xl font-semibold">Đơn hàng {order.order_code}</h1>
          <p className="mt-1 text-xs text-[#57534E]">
            {order.location_name} · {FULFILLMENT_MODE_VI[order.fulfillment_mode] ?? "Nhận tại quầy"}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="rounded-full bg-stone-100 px-3 py-1">
            {ORDER_STATUS_VI[order.order_status] ?? "Đang xử lý"}
          </span>
          <span className="rounded-full bg-teal-50 px-3 py-1 text-teal-800">
            {btr?.status === "CUSTOMER_REPORTED" && order.payment_status !== "PAID"
              ? "Chờ xác nhận chuyển khoản"
              : (PAYMENT_STATUS_VI[order.payment_status] ?? "Chưa xác nhận")}
          </span>
          <span className="rounded-full bg-amber-50 px-3 py-1 text-amber-800">
            {FULFILLMENT_STATUS_VI[order.fulfillment_status] ?? "Đang chờ"}
          </span>
          <button
            type="button"
            disabled={refreshing}
            onClick={() => void reload()}
            className="inline-flex items-center gap-1 rounded-full border border-[#D6D3D1] bg-white px-3 py-1 font-medium text-[#44403C] hover:bg-[#F5F5F4] disabled:opacity-50"
          >
            <RefreshCw className={`h-3 w-3 ${refreshing ? "animate-spin" : ""}`} />
            Kiểm tra trạng thái mới nhất
          </button>
        </div>
      </div>

      {error ? (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {notice}
        </div>
      ) : null}

      {showBankTransferCard ? (
        <section
          aria-label="Thanh toán chuyển khoản ngân hàng"
          className="rounded-2xl border border-[#DCE5EF] bg-white p-5 sm:p-6 shadow-xs"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#F5F5F4] pb-4">
            <div className="flex items-center gap-2">
              <QrCode className="h-5 w-5 text-[#0F766E]" />
              <h2 className="text-base font-semibold text-[#102A43]">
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

          {!btr ? (
            <div className="mt-4 space-y-3 text-sm text-[#57534E]">
              <p>Thông tin mã QR chuyển khoản cho đơn hàng này chưa được khởi tạo.</p>
              <button
                type="button"
                disabled={transferBusy || !manualEnabled}
                onClick={() => void initBankTransfer()}
                className="inline-flex items-center gap-2 rounded-xl bg-[#0F766E] px-4 py-2 text-sm font-medium text-white hover:bg-[#115E59] disabled:opacity-50"
              >
                <QrCode className="h-4 w-4" />
                {transferBusy ? "Đang tải mã QR…" : "Hiển thị mã QR chuyển khoản"}
              </button>
            </div>
          ) : (
            <div className="mt-5 grid gap-6 md:grid-cols-[minmax(0,300px)_1fr] md:items-start">
              <div className="mx-auto flex w-full max-w-[300px] flex-col items-center rounded-2xl border border-[#E7E5E4] bg-[#F8FAFC] p-4">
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
                  <img
                    src={`/api/storefront/payments/bank-transfer-qr?v=${qrVersion}`}
                    alt={`Mã QR chuyển khoản ${btr.bank_name} cho ${btr.account_name} số tài khoản ${btr.account_number}`}
                    width={872}
                    height={1136}
                    onError={() => setQrLoadError(true)}
                    className="h-auto w-full rounded-xl bg-white object-contain shadow-xs"
                  />
                )}
                <p className="mt-3 text-center text-[11px] leading-relaxed text-[#57534E]">
                  Mã QR nhận tiền cố định. Sau khi quét, vui lòng nhập đúng số tiền và nội dung chuyển khoản bên cạnh trên ứng dụng ngân hàng.
                </p>
              </div>

              <div className="space-y-4">
                <p className="rounded-xl bg-[#F0FDFA] px-4 py-3 text-sm font-medium text-[#115E59]">
                  {btr.guidance_vi}
                </p>

                <div className="divide-y divide-[#F1F5F9] rounded-2xl border border-[#E7E5E4] bg-white text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                    <span className="text-xs text-[#57534E]">Ngân hàng</span>
                    <span className="font-semibold text-[#102A43]">{btr.bank_name}</span>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                    <span className="text-xs text-[#57534E]">Chủ tài khoản</span>
                    <span className="font-semibold tracking-wide text-[#102A43]">
                      {btr.account_name}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                    <div>
                      <span className="block text-xs text-[#57534E]">Số tài khoản</span>
                      <span className="font-mono text-base font-bold tabular-nums text-[#102A43]">
                        {btr.account_number}
                      </span>
                    </div>
                    <button
                      type="button"
                      data-testid="copy-account-number"
                      onClick={() => void handleCopy("acct", btr.account_number)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#D6D3D1] px-3 py-1.5 text-xs font-medium text-[#102A43] hover:bg-[#F5F5F4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0F766E]"
                    >
                      {copiedKey === "acct" ? (
                        <>
                          <Check className="h-3.5 w-3.5 text-emerald-600" />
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
                      <span className="block text-xs text-[#57534E]">Số tiền cần chuyển</span>
                      <span className="text-lg font-bold tabular-nums text-[#0F766E]">
                        {formatVnd(btr.expected_amount_vnd)}
                      </span>
                    </div>
                    <button
                      type="button"
                      data-testid="copy-amount"
                      onClick={() => void handleCopy("amt", String(btr.expected_amount_vnd))}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#D6D3D1] px-3 py-1.5 text-xs font-medium text-[#102A43] hover:bg-[#F5F5F4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0F766E]"
                    >
                      {copiedKey === "amt" ? (
                        <>
                          <Check className="h-3.5 w-3.5 text-emerald-600" />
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
                      <span className="block text-xs text-[#57534E]">Nội dung chuyển khoản</span>
                      <span className="font-mono text-base font-bold text-[#102A43]">
                        {btr.transfer_reference}
                      </span>
                    </div>
                    <button
                      type="button"
                      data-testid="copy-transfer-ref"
                      onClick={() => void handleCopy("ref", btr.transfer_reference)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#D6D3D1] px-3 py-1.5 text-xs font-medium text-[#102A43] hover:bg-[#F5F5F4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0F766E]"
                    >
                      {copiedKey === "ref" ? (
                        <>
                          <Check className="h-3.5 w-3.5 text-emerald-600" />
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
                  <p className="text-xs text-[#57534E]">
                    Thời hạn giữ hàng cho đơn:{" "}
                    <strong className="text-[#102A43]">
                      {formatDateTimeVi(order.reservation_expires_at)}
                    </strong>
                    . Việc bấm báo đã chuyển khoản không kéo dài thời hạn giữ hàng.
                  </p>
                ) : null}

                {btr.status === "AWAITING_TRANSFER" && order.order_status === "AWAITING_PAYMENT" ? (
                  <div className="space-y-3 rounded-xl border border-[#E7E5E4] bg-[#FAFAF9] p-4">
                    <label className="block text-xs font-medium text-[#44403C]">
                      Ghi chú thêm cho cửa hàng (tùy chọn)
                      <input
                        value={reportNote}
                        onChange={(e) => setReportNote(e.target.value)}
                        placeholder="Ví dụ: Đã chuyển lúc 14:25 từ tài khoản cá nhân"
                        className="mt-1 w-full rounded-lg border border-[#D6D3D1] bg-white px-3 py-2 text-sm"
                      />
                    </label>
                    <button
                      type="button"
                      data-testid="btn-i-have-transferred"
                      disabled={reportingBusy}
                      onClick={() => void reportTransferred()}
                      className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#0F766E] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#115E59] disabled:opacity-50"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      {reportingBusy ? "Đang gửi yêu cầu kiểm tra…" : "Tôi đã chuyển khoản"}
                    </button>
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
                  <div className="space-y-1 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-900">
                    <p className="font-semibold">Đã xác nhận nhận tiền</p>
                    <p>
                      Cửa hàng đã xác minh nhận đủ {formatVnd(btr.received_amount_vnd ?? btr.expected_amount_vnd)} lúc{" "}
                      {formatDateTimeVi(btr.verified_at)}.
                    </p>
                  </div>
                ) : btr.status === "RECONCILIATION_REQUIRED" ? (
                  <div className="space-y-1 rounded-xl border border-orange-200 bg-orange-50 p-4 text-xs text-orange-900">
                    <p className="font-semibold">Khoản thanh toán đang được đối soát thêm</p>
                    <p>
                      Vui lòng liên hệ bộ phận hỗ trợ khách hàng nếu bạn cần bổ sung thông tin giao dịch.
                    </p>
                  </div>
                ) : btr.status === "EXPIRED" || order.order_status === "EXPIRED" ? (
                  <div className="space-y-1 rounded-xl border border-stone-300 bg-stone-100 p-4 text-xs text-stone-700">
                    <p className="font-semibold">Đã hết hạn giữ hàng</p>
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
        <div className="rounded-2xl border border-[#99F6E4] bg-[#F0FDFA] p-5 text-center">
          <p className="flex items-center justify-center gap-1.5 text-sm font-semibold text-[#115E59]">
            <KeyRound className="h-4 w-4" />
            Mã nhận hàng dùng một lần của bạn
          </p>
          <p className="mt-2 font-mono text-3xl font-bold tracking-[0.25em] text-[#0F766E]">
            {order.pickup_code}
          </p>
          <p className="mt-1 text-xs text-[#134E4A]">
            Vui lòng chỉ cung cấp mã này cho nhân viên khi nhận hàng trực tiếp tại quầy.
          </p>
        </div>
      ) : null}

      {order.schedule_proposals
        .filter((s) => s.customer_decision === "PENDING")
        .map((s) => (
          <div key={s.schedule_id} className="rounded-2xl border border-amber-200 bg-amber-50 p-5 text-sm">
            <p className="font-semibold text-amber-950">
              Đề xuất lịch hẹn sẵn sàng hàng mới: {formatDateTimeVi(s.proposed_ready_at)}
            </p>
            <p className="mt-1 text-xs text-amber-900">{s.reason_vi}</p>
            <div className="mt-3 flex gap-2">
              <button
                type="button"
                onClick={() => void decideSchedule(s.schedule_id, "ACCEPTED")}
                className="rounded-xl bg-[#0F766E] px-4 py-1.5 text-xs font-medium text-white"
              >
                Đồng ý lịch hẹn
              </button>
              <button
                type="button"
                onClick={() => void decideSchedule(s.schedule_id, "CANCEL_REQUESTED")}
                className="rounded-xl border border-amber-300 bg-white px-4 py-1.5 text-xs font-medium text-amber-900"
              >
                Yêu cầu hủy
              </button>
            </div>
          </div>
        ))}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <section className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
            <h2 className="text-base font-semibold">Sản phẩm đã đặt</h2>
            <ul className="mt-3 divide-y divide-[#F5F5F4] text-sm">
              {order.items.map((it) => (
                <li key={it.order_item_id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                  <div>
                    <p className="font-medium">
                      {it.product_name} × {it.quantity}
                    </p>
                    {it.returned_quantity > 0 ? (
                      <p className="text-xs text-amber-700">Đã hoàn: {it.returned_quantity}</p>
                    ) : null}
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="tabular-nums font-medium">{formatVnd(it.line_net_vnd)}</span>
                    {order.order_status === "COMPLETED" ? (
                      <button
                        type="button"
                        onClick={() => setReviewItemId(it.order_item_id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-[#D6D3D1] px-2.5 py-1 text-xs font-medium"
                      >
                        <Star className="h-3.5 w-3.5 text-amber-500" />
                        Đánh giá
                      </button>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          </section>

          <section className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
            <h2 className="text-base font-semibold">Tiến trình đơn hàng</h2>
            <ol className="mt-3 space-y-2 text-xs text-[#57534E]">
              {order.events.map((ev, i) => (
                <li key={i}>
                  <strong className="text-[#1C1917]">{formatDateTimeVi(ev.created_at)}:</strong>{" "}
                  {ev.summary_vi}
                </li>
              ))}
            </ol>
          </section>
        </div>

        <aside className="h-fit space-y-4 rounded-2xl border border-[#E7E5E4] bg-white p-5 text-sm">
          <h2 className="text-base font-semibold">Thanh toán</h2>
          <dl className="space-y-1.5 text-xs">
            <div className="flex justify-between">
              <dt className="text-[#57534E]">Tạm tính</dt>
              <dd className="tabular-nums">{formatVnd(order.subtotal_vnd)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[#57534E]">Ưu đãi</dt>
              <dd className="tabular-nums">-{formatVnd(order.discount_vnd)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[#57534E]">Phí giao</dt>
              <dd className="tabular-nums">{formatVnd(order.shipping_fee_vnd)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[#57534E]">Thuế VAT</dt>
              <dd className="tabular-nums">{formatVnd(order.tax_vnd)}</dd>
            </div>
            <div className="flex justify-between border-t border-[#E7E5E4] pt-2 text-sm font-semibold">
              <dt>Tổng tiền</dt>
              <dd className="tabular-nums text-[#0F766E]">{formatVnd(order.total_payable_vnd)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[#57534E]">Đã xác nhận thu</dt>
              <dd className="tabular-nums">{formatVnd(order.paid_amount_vnd)}</dd>
            </div>
            {order.refunded_amount_vnd > 0 ? (
              <div className="flex justify-between">
                <dt className="text-[#57534E]">Đã hoàn tiền</dt>
                <dd className="tabular-nums text-amber-700">{formatVnd(order.refunded_amount_vnd)}</dd>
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
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#0F766E] py-2.5 text-sm font-medium text-white"
            >
              <CreditCard className="h-4 w-4" />
              Thanh toán qua VNPAY
            </button>
          ) : null}

          {order.order_status !== "COMPLETED" &&
          order.order_status !== "CANCELLED" &&
          order.order_status !== "EXPIRED" ? (
            <button
              type="button"
              onClick={() => void cancelOrder()}
              className="w-full rounded-xl border border-red-200 bg-red-50 py-2 text-xs font-medium text-red-700"
            >
              Yêu cầu hủy đơn
            </button>
          ) : null}

          {order.tracking_code ? (
            <div className="rounded-xl bg-[#FAFAF9] p-3 text-xs">
              <p className="font-semibold">Thông tin vận chuyển</p>
              <p className="mt-0.5 text-[#57534E]">
                {order.carrier_name ?? "Đơn vị giao vận"} · Mã {order.tracking_code}
              </p>
            </div>
          ) : null}
        </aside>
      </div>

      {reviewItemId ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <h3 className="text-base font-semibold">Gửi đánh giá sản phẩm đã mua</h3>
            <div className="mt-4 space-y-3 text-xs font-medium">
              <label className="block">
                Số sao
                <select
                  value={rating}
                  onChange={(e) => setRating(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                >
                  <option value={5}>5 sao — Rất hài lòng</option>
                  <option value={4}>4 sao — Hài lòng</option>
                  <option value={3}>3 sao — Bình thường</option>
                  <option value={2}>2 sao — Chưa hài lòng</option>
                  <option value={1}>1 sao — Không hài lòng</option>
                </select>
              </label>
              <label className="block">
                Nhận xét (tối thiểu 5 ký tự)
                <textarea
                  rows={3}
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                />
              </label>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setReviewItemId(null)}
                className="rounded-lg border border-[#D6D3D1] px-4 py-2 text-sm"
              >
                Đóng
              </button>
              <button
                type="button"
                onClick={() => void submitReview()}
                className="rounded-lg bg-[#0F766E] px-4 py-2 text-sm font-medium text-white"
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
