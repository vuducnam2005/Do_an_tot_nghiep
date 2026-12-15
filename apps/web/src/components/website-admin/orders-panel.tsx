"use client";

import { useCallback, useEffect, useState } from "react";
import { KeyRound, PackageCheck, RefreshCw } from "lucide-react";
import { adminFetch, type AdminOverviewData } from "./api";
import {
  FULFILLMENT_MODE_VI,
  FULFILLMENT_STATUS_VI,
  ORDER_STATUS_VI,
  PAYMENT_STATUS_VI,
  formatDateTimeVi,
  formatVnd,
  labelOrFallback,
} from "./labels";

interface AdminOrderRow {
  order_id: string;
  order_code: string;
  environment_mode: string;
  location_name: string;
  fulfillment_mode: string;
  order_status: string;
  payment_status: string;
  fulfillment_status: string;
  total_payable_vnd: number;
  paid_amount_vnd: number;
  refunded_amount_vnd: number;
  carrier_name: string | null;
  tracking_code: string | null;
  created_at: string;
  items: { order_item_id: number; product_name: string; quantity: number; unit_price_vnd: number }[];
  events: { event_type: string; summary_vi: string; created_at: string }[];
}

export function OrdersPanel({ overview }: { overview: AdminOverviewData }) {
  const canFulfill = overview.capabilities.can_fulfill_orders;
  const [orders, setOrders] = useState<AdminOrderRow[]>([]);
  const [selected, setSelected] = useState<AdminOrderRow | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [pickupCode, setPickupCode] = useState("");
  const [carrierName, setCarrierName] = useState("");
  const [trackingCode, setTrackingCode] = useState("");
  const [sourceLocId, setSourceLocId] = useState("");
  const [proposedReadyAt, setProposedReadyAt] = useState("");

  const loadOrders = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = new URLSearchParams({ page: "1", page_size: "50" });
      if (statusFilter) qs.set("order_status", statusFilter);
      const res = await adminFetch<{ items: AdminOrderRow[] }>(
        `/api/v1/commerce/admin/orders?${qs.toString()}`,
      );
      setOrders(res.items);
      if (selected) {
        const refreshed = res.items.find((o) => o.order_id === selected.order_id);
        if (refreshed) setSelected(refreshed);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải danh sách đơn hàng.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, selected]);

  useEffect(() => {
    let active = true;
    const qs = new URLSearchParams({ page: "1", page_size: "50" });
    if (statusFilter) qs.set("order_status", statusFilter);
    adminFetch<{ items: AdminOrderRow[] }>(`/api/v1/commerce/admin/orders?${qs.toString()}`)
      .then((res) => {
        if (!active) return;
        setOrders(res.items);
        setError(null);
      })
      .catch((e) => {
        if (!active) return;
        setError(e instanceof Error ? e.message : "Không thể tải danh sách đơn hàng.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [statusFilter]);

  async function runAction(orderId: string, action: string, extra?: Record<string, unknown>) {
    setError(null);
    setNotice(null);
    try {
      await adminFetch(`/api/v1/commerce/admin/orders/${encodeURIComponent(orderId)}/fulfillment`, {
        method: "POST",
        body: JSON.stringify({ action, ...extra }),
      });
      setNotice("Đã cập nhật trạng thái xử lý đơn hàng.");
      await loadOrders();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể chuyển trạng thái đơn.");
    }
  }

  async function verifyPickup(orderId: string) {
    if (!pickupCode.trim()) return;
    setError(null);
    setNotice(null);
    try {
      await adminFetch(`/api/v1/commerce/admin/orders/${encodeURIComponent(orderId)}/verify-pickup`, {
        method: "POST",
        body: JSON.stringify({ pickup_code: pickupCode.trim() }),
      });
      setPickupCode("");
      setNotice("Đã xác thực mã nhận hàng dùng một lần và hoàn tất bàn giao.");
      await loadOrders();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Mã nhận hàng không hợp lệ.");
    }
  }

  return (
    <div className="space-y-4">
      {error ? <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div> : null}
      {notice ? <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div> : null}

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E7E5E4] bg-white p-4">
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
          >
            <option value="">Tất cả trạng thái đơn</option>
            {Object.entries(ORDER_STATUS_VI).map(([k, v]) => (
              <option key={k} value={k}>{v}</option>
            ))}
          </select>
        </div>
        <button
          type="button"
          onClick={() => void loadOrders()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm font-medium hover:bg-[#F5F5F4]"
        >
          <RefreshCw className="h-4 w-4" />
          Làm mới
        </button>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="overflow-x-auto rounded-2xl border border-[#E7E5E4] bg-white lg:col-span-3">
          {loading ? (
            <div className="py-12 text-center text-sm text-[#57534E]">Đang tải đơn hàng…</div>
          ) : orders.length === 0 ? (
            <div className="py-12 text-center text-sm text-[#57534E]">Chưa có đơn hàng trực tuyến trong bộ lọc này.</div>
          ) : (
            <table className="w-full min-w-[600px] text-left text-sm">
              <thead className="border-b border-[#E7E5E4] bg-[#FAFAF9] text-xs font-semibold text-[#57534E]">
                <tr>
                  <th className="px-4 py-3">Đơn hàng</th>
                  <th className="px-4 py-3">Phương thức</th>
                  <th className="px-4 py-3">Thanh toán</th>
                  <th className="px-4 py-3">Giao nhận</th>
                  <th className="px-4 py-3 text-right">Tổng tiền</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F5F5F4]">
                {orders.map((o) => (
                  <tr
                    key={o.order_id}
                    onClick={() => setSelected(o)}
                    className={`cursor-pointer transition ${
                      selected?.order_id === o.order_id ? "bg-[#F0FDFA]" : "hover:bg-[#FAFAF9]"
                    }`}
                  >
                    <td className="px-4 py-3">
                      <p className="font-semibold text-[#1C1917]">{o.order_code}</p>
                      <p className="text-xs text-[#78716C]">{o.location_name} · {formatDateTimeVi(o.created_at)}</p>
                    </td>
                    <td className="px-4 py-3 text-xs">{labelOrFallback(FULFILLMENT_MODE_VI, o.fulfillment_mode)}</td>
                    <td className="px-4 py-3 text-xs">{labelOrFallback(PAYMENT_STATUS_VI, o.payment_status)}</td>
                    <td className="px-4 py-3 text-xs">{labelOrFallback(FULFILLMENT_STATUS_VI, o.fulfillment_status)}</td>
                    <td className="px-4 py-3 text-right tabular-nums font-medium">{formatVnd(o.total_payable_vnd)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5 lg:col-span-2">
          {!selected ? (
            <div className="py-12 text-center text-sm text-[#57534E]">
              Chọn một đơn hàng để xem chi tiết, xử lý giao nhận hoặc xác thực mã nhận hàng.
            </div>
          ) : (
            <div className="space-y-4">
              <div>
                <h3 className="flex items-center gap-2 text-base font-semibold">
                  <PackageCheck className="h-4 w-4 text-[#0F766E]" />
                  {selected.order_code}
                </h3>
                <p className="mt-1 text-xs text-[#57534E]">
                  Trạng thái đơn: <strong>{labelOrFallback(ORDER_STATUS_VI, selected.order_status)}</strong> · Thanh toán: <strong>{labelOrFallback(PAYMENT_STATUS_VI, selected.payment_status)}</strong> · Giao nhận: <strong>{labelOrFallback(FULFILLMENT_STATUS_VI, selected.fulfillment_status)}</strong>
                </p>
              </div>

              <div className="rounded-xl border border-[#F5F5F4] bg-[#FAFAF9] p-3 text-xs">
                <p className="font-semibold text-[#44403C]">Sản phẩm trong đơn</p>
                <ul className="mt-2 space-y-1">
                  {selected.items.map((it) => (
                    <li key={it.order_item_id} className="flex justify-between gap-2">
                      <span>{it.product_name} × {it.quantity}</span>
                      <span className="tabular-nums font-medium">{formatVnd(it.unit_price_vnd * it.quantity)}</span>
                    </li>
                  ))}
                </ul>
              </div>

              {canFulfill ? (
                <div className="space-y-3 border-t border-[#E7E5E4] pt-3 text-xs">
                  <p className="font-semibold text-[#44403C]">Thao tác xử lý đơn</p>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => void runAction(selected.order_id, "START_PREPARING")}
                      className="rounded-lg border border-[#D6D3D1] px-2.5 py-1.5 font-medium hover:bg-[#F5F5F4]"
                    >
                      Bắt đầu chuẩn bị
                    </button>
                    <button
                      type="button"
                      onClick={() => void runAction(selected.order_id, "MARK_READY_FOR_PICKUP")}
                      className="rounded-lg bg-[#0F766E] px-2.5 py-1.5 font-medium text-white hover:bg-[#115E59]"
                    >
                      Sẵn sàng nhận tại quầy
                    </button>
                    <button
                      type="button"
                      onClick={() => void runAction(selected.order_id, "PACK_READY_TO_SHIP")}
                      className="rounded-lg border border-[#D6D3D1] px-2.5 py-1.5 font-medium hover:bg-[#F5F5F4]"
                    >
                      Chờ bàn giao vận chuyển
                    </button>
                    <button
                      type="button"
                      onClick={() => void runAction(selected.order_id, "MARK_DELIVERED")}
                      className="rounded-lg bg-emerald-700 px-2.5 py-1.5 font-medium text-white hover:bg-emerald-800"
                    >
                      Đã giao thành công
                    </button>
                    <button
                      type="button"
                      onClick={() => void runAction(selected.order_id, "MARK_DELIVERY_FAILED")}
                      className="rounded-lg border border-amber-300 bg-amber-50 px-2.5 py-1.5 font-medium text-amber-800"
                    >
                      Giao thất bại (chờ kiểm hàng)
                    </button>
                    {selected.payment_status !== "PAID" ? (
                      <button
                        type="button"
                        onClick={() => void runAction(selected.order_id, "CANCEL_UNPAID")}
                        className="rounded-lg border border-red-200 bg-red-50 px-2.5 py-1.5 font-medium text-red-700"
                      >
                        Hủy đơn chưa thanh toán
                      </button>
                    ) : null}
                  </div>

                  {selected.fulfillment_mode === "PICKUP_IN_STOCK" ||
                  selected.fulfillment_mode === "TRANSFER_PICKUP" ||
                  selected.fulfillment_mode === "PREORDER_PICKUP" ? (
                    <div className="rounded-xl border border-[#CCFBF1] bg-[#F0FDFA] p-3">
                      <p className="flex items-center gap-1.5 font-semibold text-[#115E59]">
                        <KeyRound className="h-3.5 w-3.5" />
                        Xác thực mã nhận hàng dùng một lần
                      </p>
                      <div className="mt-2 flex gap-2">
                        <input
                          value={pickupCode}
                          onChange={(e) => setPickupCode(e.target.value.toUpperCase())}
                          placeholder="Nhập mã 8 ký tự của khách"
                          className="flex-1 rounded-lg border border-[#99F6E4] bg-white px-3 py-1.5 font-mono text-xs"
                        />
                        <button
                          type="button"
                          onClick={() => void verifyPickup(selected.order_id)}
                          className="rounded-lg bg-[#0F766E] px-3 py-1.5 font-medium text-white hover:bg-[#115E59]"
                        >
                          Xác nhận bàn giao
                        </button>
                      </div>
                    </div>
                  ) : null}

                  {selected.fulfillment_mode === "DELIVERY" ? (
                    <div className="space-y-2 rounded-xl border border-[#E7E5E4] p-3">
                      <p className="font-semibold">Bàn giao đơn vị vận chuyển</p>
                      <div className="grid grid-cols-2 gap-2">
                        <input
                          value={carrierName}
                          onChange={(e) => setCarrierName(e.target.value)}
                          placeholder="Đơn vị giao vận"
                          className="rounded-lg border border-[#D6D3D1] px-2.5 py-1.5"
                        />
                        <input
                          value={trackingCode}
                          onChange={(e) => setTrackingCode(e.target.value)}
                          placeholder="Mã vận đơn"
                          className="rounded-lg border border-[#D6D3D1] px-2.5 py-1.5"
                        />
                      </div>
                      <button
                        type="button"
                        onClick={() =>
                          void runAction(selected.order_id, "HAND_TO_CARRIER", {
                            carrier_name: carrierName,
                            tracking_code: trackingCode,
                          })
                        }
                        className="rounded-lg border border-[#D6D3D1] px-3 py-1.5 font-medium hover:bg-[#F5F5F4]"
                      >
                        Cập nhật đang giao
                      </button>
                    </div>
                  ) : null}

                  {selected.fulfillment_mode === "TRANSFER_PICKUP" ? (
                    <div className="space-y-2 rounded-xl border border-[#E7E5E4] p-3">
                      <p className="font-semibold">Tạo lệnh điều chuyển nội bộ</p>
                      <div className="flex gap-2">
                        <input
                          value={sourceLocId}
                          onChange={(e) => setSourceLocId(e.target.value)}
                          placeholder="Mã chi nhánh nguồn (loc_...)"
                          className="flex-1 rounded-lg border border-[#D6D3D1] px-2.5 py-1.5"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            void runAction(selected.order_id, "INITIATE_TRANSFER", {
                              source_location_id: sourceLocId.trim() || undefined,
                            })
                          }
                          className="rounded-lg border border-[#D6D3D1] px-3 py-1.5 font-medium hover:bg-[#F5F5F4]"
                        >
                          Lập phiếu chuyển
                        </button>
                      </div>
                    </div>
                  ) : null}

                  {selected.fulfillment_mode === "PREORDER_PICKUP" ? (
                    <div className="space-y-2 rounded-xl border border-[#E7E5E4] p-3">
                      <p className="font-semibold">Đề xuất lịch hẹn nhận hàng</p>
                      <div className="flex gap-2">
                        <input
                          type="datetime-local"
                          value={proposedReadyAt}
                          onChange={(e) => setProposedReadyAt(e.target.value)}
                          className="flex-1 rounded-lg border border-[#D6D3D1] px-2.5 py-1.5"
                        />
                        <button
                          type="button"
                          onClick={() => {
                            if (!proposedReadyAt) return;
                            void runAction(selected.order_id, "PROPOSE_SCHEDULE", {
                              proposed_ready_at: new Date(proposedReadyAt).toISOString(),
                            });
                          }}
                          className="rounded-lg border border-[#D6D3D1] px-3 py-1.5 font-medium hover:bg-[#F5F5F4]"
                        >
                          Gửi lịch hẹn
                        </button>
                      </div>
                    </div>
                  ) : null}
                </div>
              ) : null}

              <div className="border-t border-[#E7E5E4] pt-3">
                <p className="text-xs font-semibold text-[#44403C]">Lịch sử xử lý</p>
                <ol className="mt-2 space-y-1.5 text-xs text-[#57534E]">
                  {selected.events.map((ev, idx) => (
                    <li key={`${ev.created_at}-${idx}`}>
                      <span className="font-medium text-[#1C1917]">{formatDateTimeVi(ev.created_at)}:</span> {ev.summary_vi}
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
