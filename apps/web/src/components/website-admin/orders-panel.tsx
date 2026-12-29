"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowLeft, ChevronRight, PackageCheck, RefreshCw, Star } from "lucide-react";
import { useAdminOrdersRealtime } from "@/components/orders/use-admin-orders-realtime";
import { formatCostVnd } from "@/lib/formatters/retail";
import { adminFetch, type AdminOverviewData } from "./api";
import { isPaidForDelivery, type OrderAction, type OrderForStaff } from "./fulfillment-helpers";
import { OrderFulfillmentPanel } from "./order-fulfillment-panel";
import { OrderReportStatusCard } from "./order-report-status";
import {
  OrderServiceReviewCard,
  type AdminOrderServiceReview,
} from "./order-service-review-card";
import {
  FULFILLMENT_MODE_VI,
  FULFILLMENT_STATUS_VI,
  ORDER_STATUS_VI,
  PAYMENT_STATUS_VI,
  formatDateTimeVi,
  formatVnd,
  labelOrFallback,
} from "./labels";

/** Có mặt chỉ khi tài khoản được xem giá vốn; null khi hàng của đơn chưa xuất kho. */
interface RecordedCost {
  status: "RECORDED" | "INCOMPLETE";
  cost_of_goods_vnd: number | null;
  base_unit_cost_vnd: string | null;
  base_unit: string;
  returned_to_stock_cost_vnd: number | null;
  damaged_cost_vnd: number | null;
}

function recordedCostLabel(cost: RecordedCost): string {
  if (cost.status !== "RECORDED" || cost.cost_of_goods_vnd === null) {
    return "Chưa đủ dữ liệu giá vốn";
  }
  const parts = [
    `Giá vốn đã ghi nhận: ${formatVnd(cost.cost_of_goods_vnd)} (${formatCostVnd(cost.base_unit_cost_vnd)}/${cost.base_unit})`,
  ];
  if (cost.returned_to_stock_cost_vnd) parts.push(`đã nhập lại kho ${formatVnd(cost.returned_to_stock_cost_vnd)}`);
  if (cost.damaged_cost_vnd) parts.push(`hàng hỏng ${formatVnd(cost.damaged_cost_vnd)}`);
  return parts.join(" · ");
}

interface AdminOrderRow extends OrderForStaff {
  order_id: string;
  order_code: string;
  customer_code?: string;
  customer_name?: string;
  environment_mode: string;
  location_name: string;
  available_actions: OrderAction[];
  total_payable_vnd: number;
  paid_amount_vnd: number;
  refunded_amount_vnd: number;
  refund_in_progress_vnd?: number;
  carrier_name: string | null;
  tracking_code: string | null;
  delivery_slot_date?: string | null;
  delivery_slot_code?: string | null;
  delivery_slot_label_vi?: string | null;
  loyalty_points_redeemed?: number;
  loyalty_discount_vnd?: number;
  created_at: string;
  items: {
    order_item_id: number;
    product_name: string;
    quantity: number;
    unit_price_vnd: number;
    recorded_cost?: RecordedCost | null;
  }[];
  events: { event_type: string; summary_vi: string; created_at: string }[];
  service_review?: AdminOrderServiceReview | null;
}

export function OrdersPanel({ overview, initialOrderId }: { overview: AdminOverviewData; initialOrderId?: string }) {
  const canFulfill = overview.capabilities.can_fulfill_orders;
  const canReplyServiceReview =
    overview.capabilities.can_manage_branch || overview.capabilities.can_fulfill_orders;
  const [orders, setOrders] = useState<AdminOrderRow[]>([]);
  const [selected, setSelected] = useState<AdminOrderRow | null>(null);
  const [mobileDetailOpen, setMobileDetailOpen] = useState<boolean>(Boolean(initialOrderId));
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const openedId = useRef<string | null>(null);
  const listSeqRef = useRef(0);
  const detailSeqRef = useRef(0);
  const sseDebounceRef = useRef<number | null>(null);

  const loadOrders = useCallback(async (opts?: { silent?: boolean }) => {
    const seq = ++listSeqRef.current;
    if (!opts?.silent) setLoading(true);
    try {
      const qs = new URLSearchParams({ page: "1", page_size: "50" });
      if (statusFilter) qs.set("order_status", statusFilter);
      const res = await adminFetch<{ items: AdminOrderRow[] }>(`/api/v1/commerce/admin/orders?${qs.toString()}`);
      if (seq !== listSeqRef.current) return;
      setOrders(res.items);
      setError(null);
    } catch (e) {
      if (seq !== listSeqRef.current) return;
      setError(e instanceof Error ? e.message : "Không thể tải danh sách đơn hàng.");
    } finally {
      if (!opts?.silent && seq === listSeqRef.current) setLoading(false);
    }
  }, [statusFilter]);

  /** Danh sách không kèm tình hình hàng, nên mở đơn nào thì đọc chi tiết đơn đó. */
  const loadDetail = useCallback(async (orderId: string, opts?: { silent?: boolean }) => {
    openedId.current = orderId;
    const seq = ++detailSeqRef.current;
    if (!opts?.silent) setLoadingDetail(true);
    try {
      const order = await adminFetch<AdminOrderRow>(`/api/v1/commerce/admin/orders/${encodeURIComponent(orderId)}`);
      if (openedId.current === orderId && seq === detailSeqRef.current) setSelected(order);
    } catch (e) {
      if (openedId.current === orderId && seq === detailSeqRef.current) setError(e instanceof Error ? e.message : "Không thể mở đơn hàng.");
    } finally {
      if (openedId.current === orderId && seq === detailSeqRef.current && !opts?.silent) setLoadingDetail(false);
    }
  }, []);

  function openOrder(row: AdminOrderRow) {
    setError(null);
    setNotice(null);
    setSelected(row);
    setMobileDetailOpen(true);
    void loadDetail(row.order_id);
  }

  useEffect(() => {
    const timer = window.setTimeout(() => void loadOrders(), 0);
    return () => window.clearTimeout(timer);
  }, [loadOrders]);

  useEffect(() => {
    if (!initialOrderId) return;
    const timer = window.setTimeout(() => void loadDetail(initialOrderId), 0);
    return () => window.clearTimeout(timer);
  }, [initialOrderId, loadDetail]);

  useEffect(() => {
    return () => {
      if (sseDebounceRef.current !== null) {
        window.clearTimeout(sseDebounceRef.current);
      }
    };
  }, []);

  const handleRealtimeUpdate = useCallback(() => {
    if (sseDebounceRef.current !== null) {
      window.clearTimeout(sseDebounceRef.current);
    }
    sseDebounceRef.current = window.setTimeout(() => {
      sseDebounceRef.current = null;
      if (openedId.current) {
        void loadDetail(openedId.current, { silent: true });
      }
      void loadOrders({ silent: true });
    }, 100);
  }, [loadOrders, loadDetail]);

  const { status: realtimeStatus, recentlyUpdatedIds } = useAdminOrdersRealtime({
    enabled: true,
    onOrderUpdate: handleRealtimeUpdate,
  });

  async function send(orderId: string, path: string, body: unknown, done: string, failed: string): Promise<boolean> {
    setBusy(true);
    setError(null);
    setNotice(null);
    let problem: string | null = null;
    let summary = done;
    try {
      const res = await adminFetch<{ summary_vi?: string }>(
        `/api/v1/commerce/admin/orders/${encodeURIComponent(orderId)}/${path}`,
        { method: "POST", body: JSON.stringify(body) },
      );
      summary = res.summary_vi || done;
    } catch (e) {
      problem = e instanceof Error ? e.message : failed;
    }
    // Bị từ chối thường là do đơn vừa đổi trạng thái, nên lần nào cũng đọc lại.
    await Promise.all([loadOrders(), loadDetail(orderId)]);
    if (problem) setError(problem);
    else setNotice(summary);
    setBusy(false);
    return problem === null;
  }

  return (
    <div className="space-y-4">
      {error ? <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div> : null}
      {notice ? <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div> : null}

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E3EDE7] bg-white p-4">
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Lọc theo trạng thái đơn"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="min-h-[40px] rounded-lg border border-[#CBD5E1] px-3 py-2 text-base sm:text-sm"
          >
            <option value="">Tất cả trạng thái đơn</option>
            {Object.entries(ORDER_STATUS_VI).map(([k, v]) => (
              <option key={k} value={k}>{v}</option>
            ))}
          </select>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span
            data-testid="admin-orders-realtime-status"
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold ${
              realtimeStatus === "live"
                ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                : "border-amber-200 bg-amber-50 text-amber-800"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                realtimeStatus === "live" ? "bg-emerald-500 animate-pulse" : "bg-amber-500"
              }`}
              aria-hidden="true"
            />
            {realtimeStatus === "live" ? "Đồng bộ trực tiếp" : "Đang đồng bộ…"}
          </span>
          <button
            type="button"
            onClick={() => {
              void loadOrders();
              if (selected) void loadDetail(selected.order_id);
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#CBD5E1] px-3 py-2 text-sm font-medium hover:bg-[#F1F5F9]"
          >
            <RefreshCw className="h-4 w-4" />
            Làm mới
          </button>
        </div>
      </div>

      <div className="grid gap-6 xl:grid-cols-5">
        <div
          className={`rda-table-container rounded-2xl border border-[#E3EDE7] bg-white xl:col-span-3 ${
            mobileDetailOpen && selected ? "hidden xl:block" : "block"
          }`}
        >
          {loading && orders.length === 0 ? (
            <div className="py-12 text-center text-sm text-[#475569]">Đang tải đơn hàng…</div>
          ) : orders.length === 0 ? (
            <div className="py-12 text-center text-sm text-[#475569]">Chưa có đơn hàng trực tuyến trong bộ lọc này.</div>
          ) : (
            <>
              <div className="rda-table-scroll hidden md:block">
                <table className="rda-table w-full text-left text-sm">
                  <thead className="border-b border-[#E3EDE7] bg-[#F7FAF8] text-xs font-semibold text-[#475569]">
                    <tr>
                      <th className="col-fluid px-4 py-3">Đơn hàng</th>
                      <th className="col-hug px-3 py-3">Phương thức</th>
                      <th className="col-hug px-3 py-3">Thanh toán</th>
                      <th className="col-hug px-3 py-3">Giao nhận</th>
                      <th className="col-hug px-4 py-3 text-right">Tổng tiền</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F1F5F9]">
                    {orders.map((o) => {
                      const isFlashed = recentlyUpdatedIds.has(o.order_id);
                      return (
                      <tr
                        key={o.order_id}
                        data-testid={`admin-order-row-${o.order_code}`}
                        onClick={() => openOrder(o)}
                        className={`cursor-pointer transition-all ${
                          isFlashed
                            ? "bg-emerald-100/80 ring-2 ring-inset ring-emerald-400"
                            : selected?.order_id === o.order_id
                              ? "bg-[#E9F7EE]"
                              : "hover:bg-[#F7FAF8]"
                        }`}
                      >
                        <td className="col-fluid px-4 py-3">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <button
                              type="button"
                              aria-current={selected?.order_id === o.order_id ? "true" : undefined}
                              onClick={(e) => {
                                e.stopPropagation();
                                openOrder(o);
                              }}
                              className="cursor-pointer whitespace-nowrap rounded font-semibold text-[#0E2419] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
                            >
                              {o.order_code}
                            </button>
                            {o.customer_code ? (
                              <span className="rda-pill rounded border border-[#B7E4C7] bg-[#E9F7EE] px-1.5 py-0.5 font-mono text-[10px] font-bold text-[#0B5329]">
                                {o.customer_code}
                              </span>
                            ) : null}
                            {o.service_review ? (
                              <span className="inline-flex items-center gap-0.5 rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-bold text-amber-800 tabular-nums">
                                <Star className="h-3 w-3 fill-amber-400 text-amber-400" aria-hidden="true" />
                                {o.service_review.overall_service_rating}/5
                              </span>
                            ) : null}
                          </div>
                          <p className="text-xs text-[#64748B]">
                            {o.customer_name ? `${o.customer_name} · ` : ""}{o.location_name} · {formatDateTimeVi(o.created_at)}
                          </p>
                          {o.delivery_slot_label_vi ? (
                            <p className="mt-0.5 text-[11px] font-semibold text-[#15803D]">
                              Khung giờ: {o.delivery_slot_label_vi}
                            </p>
                          ) : null}
                        </td>
                        <td className="col-hug px-3 py-3 text-xs whitespace-nowrap">{labelOrFallback(FULFILLMENT_MODE_VI, o.fulfillment_mode)}</td>
                        <td className="col-hug px-3 py-3 text-xs">
                          <span
                            className={`rda-badge ${
                              o.payment_status === "PAID"
                                ? "bg-[#E9F7EE] text-[#15803D]"
                                : o.payment_status === "PENDING" || o.payment_status === "PARTIALLY_REFUNDED"
                                  ? "bg-amber-50 text-amber-800"
                                  : "bg-rose-50 text-rose-700"
                            }`}
                          >
                            {labelOrFallback(PAYMENT_STATUS_VI, o.payment_status)}
                          </span>
                        </td>
                        <td className="col-hug px-3 py-3 text-xs whitespace-nowrap">{labelOrFallback(FULFILLMENT_STATUS_VI, o.fulfillment_status)}</td>
                        <td className="col-hug px-4 py-3 text-right whitespace-nowrap tabular-nums">
                          <p className="font-medium whitespace-nowrap text-[#0E2419]">{formatVnd(o.total_payable_vnd)}</p>
                          <p className={`text-[11px] font-semibold whitespace-nowrap ${o.paid_amount_vnd > 0 ? "text-[#15803D]" : "text-rose-700"}`}>
                            Đã thu: {formatVnd(o.paid_amount_vnd)}
                          </p>
                        </td>
                      </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              <div className="divide-y divide-[#F1F5F9] md:hidden">
                {orders.map((o) => (
                  <button
                    key={o.order_id}
                    type="button"
                    onClick={() => openOrder(o)}
                    className={`w-full space-y-1.5 p-3.5 text-left text-xs transition ${
                      selected?.order_id === o.order_id ? "bg-[#E9F7EE]" : "hover:bg-[#F7FAF8]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-bold text-[#0E2419]">{o.order_code}</span>
                      <span
                        className={`rda-badge ${
                          o.payment_status === "PAID"
                            ? "bg-[#E9F7EE] text-[#15803D]"
                            : o.payment_status === "PENDING" || o.payment_status === "PARTIALLY_REFUNDED"
                              ? "bg-amber-50 text-amber-800"
                              : "bg-rose-50 text-rose-700"
                        }`}
                      >
                        {labelOrFallback(PAYMENT_STATUS_VI, o.payment_status)}
                      </span>
                    </div>
                    <p className="text-[11px] text-[#64748B]">
                      {o.customer_name ? `${o.customer_name} · ` : ""}{o.location_name}
                    </p>
                    <div className="flex items-center justify-between gap-2 pt-0.5 tabular-nums">
                      <span className="text-[11px] font-medium text-[#15803D]">
                        {labelOrFallback(FULFILLMENT_STATUS_VI, o.fulfillment_status)}
                      </span>
                      <span className="inline-flex items-center gap-1 font-bold text-[#0E2419]">
                        {formatVnd(o.total_payable_vnd)}
                        <ChevronRight className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                      </span>
                    </div>
                  </button>
                ))}
              </div>
            </>
          )}
        </div>

        <div
          className={`rounded-2xl border border-[#E3EDE7] bg-white p-4 sm:p-5 xl:col-span-2 ${
            mobileDetailOpen && selected ? "block" : "hidden xl:block"
          }`}
        >
          {!selected ? (
            <div className="py-12 text-center text-sm text-[#475569]">
              Chọn đơn hàng để xem chi tiết và xử lý giao nhận.
            </div>
          ) : (
            <div className="space-y-4">
              <div className="xl:hidden">
                <button
                  type="button"
                  data-testid="wa-orders-back-to-list"
                  onClick={() => setMobileDetailOpen(false)}
                  className="inline-flex min-h-[38px] items-center gap-1.5 rounded-full border border-[#CBD5E1] bg-[#F7FAF8] px-3.5 py-1.5 text-xs font-bold text-[#0E2419] active:scale-95"
                >
                  <ArrowLeft className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                  <span>Quay lại danh sách đơn ({orders.length})</span>
                </button>
              </div>
              <div>
                <h3 className="flex items-center gap-2 text-base font-semibold">
                  <PackageCheck className="h-4 w-4 text-[#15803D]" />
                  {selected.order_code}
                  {selected.customer_code ? (
                    <span className="rounded border border-[#B7E4C7] bg-[#E9F7EE] px-1.5 py-0.5 font-mono text-[11px] font-bold text-[#0B5329]">
                      {selected.customer_code}
                    </span>
                  ) : null}
                </h3>
                {selected.customer_name ? (
                  <p className="mt-0.5 text-xs font-medium text-[#334155]">
                    Khách hàng: {selected.customer_name}
                  </p>
                ) : null}
                <p className="mt-0.5 text-xs text-[#334155]">
                  {labelOrFallback(FULFILLMENT_MODE_VI, selected.fulfillment_mode)} · {selected.location_name}
                  {selected.delivery_slot_label_vi ? ` · Khung giờ: ${selected.delivery_slot_label_vi}` : ""}
                </p>
                {(selected.loyalty_discount_vnd ?? 0) > 0 ? (
                  <p className="mt-0.5 text-xs font-medium text-[#15803D] tabular-nums">
                    Đã đổi {selected.loyalty_points_redeemed ?? 0} điểm hội viên (-{formatVnd(selected.loyalty_discount_vnd ?? 0)})
                  </p>
                ) : null}
                <p className="mt-1 text-xs text-[#475569]">
                  Trạng thái đơn: <strong>{labelOrFallback(ORDER_STATUS_VI, selected.order_status)}</strong> · Thanh toán:{" "}
                  <strong className={isPaidForDelivery(selected) ? "text-[#15803D]" : "text-rose-700"}>
                    {labelOrFallback(PAYMENT_STATUS_VI, selected.payment_status)}
                  </strong>{" "}
                  (Đã thu {formatVnd(selected.paid_amount_vnd)} / {formatVnd(selected.total_payable_vnd)}) · Giao nhận:{" "}
                  <strong>{labelOrFallback(FULFILLMENT_STATUS_VI, selected.fulfillment_status)}</strong>
                </p>
                {selected.missing_amount_vnd || selected.refund_due_vnd || selected.refund_in_progress_vnd ? (
                  <p className="mt-1 text-xs font-semibold tabular-nums text-[#92400E]" data-testid="order-money-gap">
                    {[
                      selected.missing_amount_vnd ? `Còn thiếu ${formatVnd(selected.missing_amount_vnd)}` : null,
                      selected.refund_due_vnd ? `Cần trả lại khách ${formatVnd(selected.refund_due_vnd)}` : null,
                      selected.refund_in_progress_vnd ? `Đang hoàn ${formatVnd(selected.refund_in_progress_vnd)}` : null,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                    {overview.capabilities.can_reconcile && (selected.missing_amount_vnd || selected.refund_due_vnd) ? (
                      <>
                        {" · "}
                        <a href="/website-admin?section=payments" className="text-[#15803D] underline underline-offset-2">
                          Mở Tiền cần quyết định
                        </a>
                      </>
                    ) : null}
                  </p>
                ) : null}
              </div>

              <div className="rounded-xl border border-[#F1F5F9] bg-[#F7FAF8] p-3 text-xs">
                <p className="font-semibold text-[#44403C]">Sản phẩm trong đơn</p>
                <ul className="mt-2 space-y-1">
                  {selected.items.map((it) => (
                    <li key={it.order_item_id}>
                      <div className="flex justify-between gap-2">
                        <span>{it.product_name} × {it.quantity}</span>
                        <span className="tabular-nums font-medium">{formatVnd(it.unit_price_vnd * it.quantity)}</span>
                      </div>
                      {it.recorded_cost ? (
                        <p className="mt-0.5 text-[#475569] tabular-nums" data-testid="order-item-recorded-cost">
                          {recordedCostLabel(it.recorded_cost)}
                        </p>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </div>

              <OrderReportStatusCard
                key={`${selected.order_id}:${selected.order_status}:${selected.payment_status}`}
                orderId={selected.order_id}
                canOpenReturns={overview.capabilities.can_reconcile}
              />

              {canFulfill ? (
                <OrderFulfillmentPanel
                  key={selected.order_id}
                  order={selected}
                  loadingDetail={loadingDetail}
                  busy={busy}
                  onAction={(action, extra) =>
                    send(
                      selected.order_id,
                      "fulfillment",
                      { action, ...extra },
                      "Đã cập nhật đơn hàng.",
                      "Không thể chuyển trạng thái đơn.",
                    )
                  }
                  onVerifyPickup={(code) =>
                    send(
                      selected.order_id,
                      "verify-pickup",
                      { pickup_code: code },
                      "Đã đối chiếu mã nhận hàng và hoàn tất bàn giao.",
                      "Mã nhận hàng không hợp lệ.",
                    )
                  }
                />
              ) : null}

              {selected.service_review ? (
                <OrderServiceReviewCard
                  review={selected.service_review}
                  canReply={canReplyServiceReview}
                  onReplied={() => {
                    void loadDetail(selected.order_id);
                    void loadOrders({ silent: true });
                  }}
                />
              ) : null}

              <div className="border-t border-[#E3EDE7] pt-3">
                <p className="text-xs font-semibold text-[#44403C]">Lịch sử xử lý</p>
                <ol className="mt-2 space-y-1.5 text-xs text-[#475569]">
                  {selected.events.map((ev, idx) => (
                    <li key={`${ev.created_at}-${idx}`}>
                      <span className="font-medium text-[#0E2419]">{formatDateTimeVi(ev.created_at)}:</span> {ev.summary_vi}
                    </li>
                  ))}
                </ol>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
