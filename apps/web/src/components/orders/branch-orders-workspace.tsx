"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  Building2,
  CheckCircle2,
  Clock,
  CreditCard,
  ExternalLink,
  MapPin,
  Package,
  PackageCheck,
  Phone,
  Printer,
  RefreshCw,
  Search,
  Star,
  Store,
  Truck,
  User,
  Warehouse,
} from "lucide-react";
import { adminFetch } from "@/components/website-admin/api";
import {
  isPaidForDelivery,
  type OrderAction,
  type OrderForStaff,
} from "@/components/website-admin/fulfillment-helpers";
import {
  FULFILLMENT_MODE_VI,
  FULFILLMENT_STATUS_VI,
  ORDER_STATUS_VI,
  PAYMENT_STATUS_VI,
  formatDateTimeVi,
  formatVnd,
  labelOrFallback,
} from "@/components/website-admin/labels";
import { OrderFulfillmentPanel } from "@/components/website-admin/order-fulfillment-panel";
import { OrderReportStatusCard } from "@/components/website-admin/order-report-status";
import {
  OrderServiceReviewCard,
  type AdminOrderServiceReview,
} from "@/components/website-admin/order-service-review-card";
import { formatCostVnd, formatNumberVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { AuthUserPublic } from "@/types/auth";
import { useAdminOrdersRealtime } from "./use-admin-orders-realtime";

type StageKey =
  | "NEEDS_PACKING"
  | "READY_FOR_HANDOVER"
  | "IN_DELIVERY"
  | "COMPLETED"
  | "AWAITING_PAYMENT"
  | "EXCEPTIONS"
  | "ALL";

interface BranchOrderStats {
  location_id: string;
  location_code: string;
  location_name: string;
  needs_packing_count: number;
  ready_for_handover_count: number;
  in_delivery_count: number;
  completed_count: number;
  awaiting_payment_count: number;
  exceptions_count: number;
  total_orders_count: number;
  paid_waiting_vnd: number;
  completed_revenue_vnd: number;
  stock_deducted_count: number;
  sales_synced_count: number;
}

interface FulfillmentSummary {
  is_chain_scope: boolean;
  can_fulfill: boolean;
  selected_location_id: string | null;
  stage_counts: {
    needs_packing: number;
    ready_for_handover: number;
    in_delivery: number;
    completed: number;
    awaiting_payment: number;
    exceptions: number;
    total: number;
  };
  totals: {
    paid_waiting_fulfillment_vnd: number;
    completed_revenue_vnd: number;
    paid_collected_vnd: number;
    stock_deducted_orders_count: number;
    synced_to_sales_count: number;
  };
  by_branch: BranchOrderStats[];
}

interface RecordedCost {
  status: "RECORDED" | "INCOMPLETE";
  cost_of_goods_vnd: number | null;
  base_unit_cost_vnd: string | null;
  base_unit: string;
  returned_to_stock_cost_vnd: number | null;
  damaged_cost_vnd: number | null;
}

interface ShippingSnapshot {
  store_location_name?: string;
  store_address?: string;
  recipient_name?: string;
  recipient_phone?: string;
  city_name?: string;
  district_name?: string;
  ward_name?: string;
  street_address?: string;
  normalized_address?: string;
  address_detail_note?: string | null;
  delivery_note?: string | null;
  distance_km?: number;
  shipping_fee_vnd?: number;
}

interface StaffOrderItem {
  order_item_id: number;
  sku?: string;
  product_code?: string | null;
  product_name: string;
  brand_name?: string | null;
  pack_spec?: string | null;
  variant_name?: string | null;
  image_url?: string | null;
  quantity: number;
  base_quantity?: number;
  quantity_label_vi?: string;
  unit_price_vnd: number;
  line_net_vnd?: number;
  recorded_cost?: RecordedCost | null;
}

interface StaffOrderRow extends OrderForStaff {
  order_id: string;
  order_code: string;
  location_id: string;
  location_name: string;
  customer_code?: string;
  customer_name?: string;
  customer_phone?: string | null;
  selected_payment_method?: string;
  stock_deducted?: boolean;
  sales_synced?: boolean;
  bank_transaction_ref?: string | null;
  workflow_stage?: string;
  available_actions: OrderAction[];
  subtotal_vnd?: number;
  discount_vnd?: number;
  shipping_fee_vnd?: number;
  total_payable_vnd: number;
  paid_amount_vnd: number;
  refunded_amount_vnd: number;
  carrier_name: string | null;
  tracking_code: string | null;
  delivery_slot_date?: string | null;
  delivery_slot_code?: string | null;
  delivery_slot_label_vi?: string | null;
  shipping_snapshot?: ShippingSnapshot | null;
  customer_note?: string | null;
  created_at: string;
  items: StaffOrderItem[];
  events: { event_type: string; summary_vi: string; created_at: string }[];
  service_review?: AdminOrderServiceReview | null;
}

const STAGE_TABS: { key: StageKey; label: string; countField: keyof FulfillmentSummary["stage_counts"] }[] = [
  { key: "NEEDS_PACKING", label: "Cần chuẩn bị & đóng gói", countField: "needs_packing" },
  { key: "READY_FOR_HANDOVER", label: "Sẵn sàng giao / Lấy", countField: "ready_for_handover" },
  { key: "IN_DELIVERY", label: "Đang vận chuyển", countField: "in_delivery" },
  { key: "COMPLETED", label: "Đã hoàn tất", countField: "completed" },
  { key: "AWAITING_PAYMENT", label: "Chờ thanh toán", countField: "awaiting_payment" },
  { key: "EXCEPTIONS", label: "Ngoại lệ / Hủy", countField: "exceptions" },
  { key: "ALL", label: "Tất cả", countField: "total" },
];

function formatShippingAddress(snap?: ShippingSnapshot | null): string | null {
  if (!snap) return null;
  if (snap.normalized_address && snap.normalized_address.trim()) return snap.normalized_address.trim();
  const parts = [snap.street_address, snap.ward_name, snap.district_name, snap.city_name]
    .map((p) => (p ?? "").trim())
    .filter(Boolean);
  return parts.length > 0 ? parts.join(", ") : null;
}

function toAdminMediaUrl(imageUrl?: string | null): string | null {
  if (!imageUrl) return null;
  if (imageUrl.startsWith("/api/v1/storefront/media/")) {
    return imageUrl;
  }
  return imageUrl;
}

export function BranchOrdersWorkspace({ user }: { user: AuthUserPublic }) {
  const canViewFinance = user.is_admin || user.permissions.includes("finance:view_cost");
  const canOpenWebsiteAdmin = user.is_admin || user.permissions.includes("website_admin:view");

  const [summary, setSummary] = useState<FulfillmentSummary | null>(null);
  const [orders, setOrders] = useState<StaffOrderRow[]>([]);
  const [totalOrders, setTotalOrders] = useState(0);
  const [selected, setSelected] = useState<StaffOrderRow | null>(null);
  const [mobileDetailOpen, setMobileDetailOpen] = useState(false);
  const [stage, setStage] = useState<StageKey>("NEEDS_PACKING");
  const [selectedLocationId, setSelectedLocationId] = useState<string>("");
  const [modeFilter, setModeFilter] = useState<string>("");
  const [searchText, setSearchText] = useState<string>("");
  const [debouncedQuery, setDebouncedQuery] = useState<string>("");
  const [packedItemIdsByOrder, setPackedItemIdsByOrder] = useState<Record<string, number[]>>({});
  const [loading, setLoading] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [showPrintSlip, setShowPrintSlip] = useState(false);

  const openedOrderIdRef = useRef<string | null>(null);
  const detailSeqRef = useRef(0);
  const boardSeqRef = useRef(0);
  const sseDebounceRef = useRef<number | null>(null);

  useEffect(() => {
    const id = window.setTimeout(() => setDebouncedQuery(searchText.trim()), 260);
    return () => window.clearTimeout(id);
  }, [searchText]);

  const loadBoard = useCallback(
    async (opts?: { silent?: boolean }) => {
      const seq = ++boardSeqRef.current;
      if (!opts?.silent) setLoading(true);
      try {
        const sumQs = new URLSearchParams();
        if (selectedLocationId) sumQs.set("location_id", selectedLocationId);

        const ordQs = new URLSearchParams({ page: "1", page_size: "50" });
        if (stage !== "ALL") ordQs.set("fulfillment_stage", stage);
        if (selectedLocationId) ordQs.set("location_id", selectedLocationId);
        if (modeFilter) ordQs.set("fulfillment_mode", modeFilter);
        if (debouncedQuery) ordQs.set("q", debouncedQuery);

        const [sumRes, ordRes] = await Promise.all([
          adminFetch<FulfillmentSummary>(
            `/api/v1/commerce/admin/orders/fulfillment-summary${sumQs.toString() ? `?${sumQs.toString()}` : ""}`,
          ),
          adminFetch<{ items: StaffOrderRow[]; total: number }>(
            `/api/v1/commerce/admin/orders?${ordQs.toString()}`,
          ),
        ]);
        if (seq !== boardSeqRef.current) return;
        setSummary(sumRes);
        setOrders(ordRes.items);
        setTotalOrders(ordRes.total);
        setError(null);
      } catch (e) {
        if (seq !== boardSeqRef.current) return;
        setError(e instanceof Error ? e.message : "Không thể tải danh sách đơn hàng trực tuyến.");
      } finally {
        if (!opts?.silent && seq === boardSeqRef.current) setLoading(false);
      }
    },
    [stage, selectedLocationId, modeFilter, debouncedQuery],
  );

  const loadDetail = useCallback(async (orderId: string, opts?: { silent?: boolean }) => {
    openedOrderIdRef.current = orderId;
    const seq = ++detailSeqRef.current;
    if (!opts?.silent) setLoadingDetail(true);
    try {
      const detail = await adminFetch<StaffOrderRow>(
        `/api/v1/commerce/admin/orders/${encodeURIComponent(orderId)}`,
      );
      if (openedOrderIdRef.current === orderId && seq === detailSeqRef.current) {
        setSelected(detail);
      }
    } catch (e) {
      if (openedOrderIdRef.current === orderId && seq === detailSeqRef.current) {
        setError(e instanceof Error ? e.message : "Không thể tải chi tiết đơn hàng.");
      }
    } finally {
      if (openedOrderIdRef.current === orderId && seq === detailSeqRef.current && !opts?.silent) {
        setLoadingDetail(false);
      }
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadBoard(), 0);
    return () => window.clearTimeout(timer);
  }, [loadBoard]);

  useEffect(() => {
    return () => {
      if (sseDebounceRef.current !== null) {
        window.clearTimeout(sseDebounceRef.current);
      }
    };
  }, []);

  const handleRealtimeOrderUpdate = useCallback(() => {
    if (sseDebounceRef.current !== null) {
      window.clearTimeout(sseDebounceRef.current);
    }
    sseDebounceRef.current = window.setTimeout(() => {
      sseDebounceRef.current = null;
      const currentId = openedOrderIdRef.current;
      if (currentId) {
        void loadDetail(currentId, { silent: true });
      }
      void loadBoard({ silent: true });
    }, 100);
  }, [loadBoard, loadDetail]);

  const { status: realtimeStatus, recentlyUpdatedIds } = useAdminOrdersRealtime({
    enabled: true,
    locationId: selectedLocationId || null,
    onOrderUpdate: handleRealtimeOrderUpdate,
  });

  const canFulfill = Boolean(summary?.can_fulfill ?? (user.is_admin || user.permissions.includes("commerce_orders:fulfill")));
  const canReplyServiceReview = Boolean(
    canFulfill || user.is_admin || user.permissions.includes("website_admin:manage_branch"),
  );

  function openOrder(row: StaffOrderRow) {
    setError(null);
    setNotice(null);
    setSelected(row);
    setMobileDetailOpen(true);
    void loadDetail(row.order_id);
  }

  function togglePackedItem(orderId: string, itemId: number) {
    setPackedItemIdsByOrder((prev) => {
      const cur = prev[orderId] ?? [];
      const next = cur.includes(itemId) ? cur.filter((id) => id !== itemId) : [...cur, itemId];
      return { ...prev, [orderId]: next };
    });
  }

  async function sendOrderAction(
    orderId: string,
    path: string,
    body: unknown,
    doneText: string,
    failText: string,
  ): Promise<boolean> {
    setBusy(true);
    setError(null);
    setNotice(null);
    let problem: string | null = null;
    let msg = doneText;
    try {
      const res = await adminFetch<{ summary_vi?: string }>(
        `/api/v1/commerce/admin/orders/${encodeURIComponent(orderId)}/${path}`,
        { method: "POST", body: JSON.stringify(body) },
      );
      msg = res.summary_vi || doneText;
    } catch (e) {
      problem = e instanceof Error ? e.message : failText;
    }
    await Promise.all([loadBoard({ silent: true }), loadDetail(orderId)]);
    if (problem) setError(problem);
    else setNotice(msg);
    setBusy(false);
    return problem === null;
  }

  const singleBranchLabel = useMemo(() => {
    if (!summary || summary.is_chain_scope) return null;
    if (summary.by_branch.length === 1) return summary.by_branch[0].location_name;
    if (summary.by_branch.length > 1) return summary.by_branch.map((b) => b.location_name).join(", ");
    return "Cơ sở được phân công";
  }, [summary]);

  const selectedPackedIds = selected ? (packedItemIdsByOrder[selected.order_id] ?? []) : [];
  const selectedAddress = formatShippingAddress(selected?.shipping_snapshot);

  return (
    <div className="space-y-5" data-testid="branch-orders-workspace">
      {/* Header strip */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold tracking-tight text-text-primary">
              Quản lý đơn hàng trực tuyến
            </h1>
            {singleBranchLabel ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-0.5 text-xs font-semibold text-emerald-800">
                <Store className="h-3.5 w-3.5" aria-hidden="true" />
                {singleBranchLabel}
              </span>
            ) : summary?.is_chain_scope ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-3 py-0.5 text-xs font-semibold text-blue-800">
                <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
                Toàn chuỗi ({summary.by_branch.length} cơ sở)
              </span>
            ) : null}
          </div>
          <p className="mt-1 text-sm text-text-muted">
            Tiếp nhận đơn đã thanh toán từ trang bán hàng, kiểm soạn &amp; đóng gói, bàn giao vận chuyển và đối chiếu tồn kho — doanh thu theo đúng cơ sở.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span
            data-testid="branch-orders-realtime-status"
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold",
              realtimeStatus === "live"
                ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                : "border-amber-200 bg-amber-50 text-amber-800",
            )}
          >
            <span
              className={cn(
                "h-2 w-2 rounded-full",
                realtimeStatus === "live" ? "bg-emerald-500 animate-pulse" : "bg-amber-500",
              )}
              aria-hidden="true"
            />
            {realtimeStatus === "live" ? "Đồng bộ trực tiếp" : "Đang đồng bộ…"}
          </span>
          <button
            type="button"
            onClick={() => void loadBoard()}
            disabled={loading}
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-border bg-surface-card px-3.5 py-1.5 text-xs font-semibold text-text-primary hover:bg-surface-muted disabled:opacity-50"
          >
            <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} aria-hidden="true" />
            Làm mới
          </button>
          {canOpenWebsiteAdmin ? (
            <Link
              href="/website-admin"
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-border bg-surface-card px-3.5 py-1.5 text-xs font-semibold text-text-primary hover:bg-surface-muted"
            >
              Quản trị trang bán hàng
              <ExternalLink className="h-3.5 w-3.5 text-text-muted" aria-hidden="true" />
            </Link>
          ) : null}
        </div>
      </div>

      {error ? (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}
      {notice ? (
        <div role="status" className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{notice}</span>
        </div>
      ) : null}

      {/* Top 4 KPI summary cards (responsive clamp so 10-digit VND never overflows on 360px) */}
      <div className="grid grid-cols-2 gap-2.5 sm:gap-3 xl:grid-cols-4">
        <div className="min-w-0 rounded-xl border border-border bg-surface-card p-3 sm:p-4">
          <div className="flex items-center justify-between gap-1 text-[11px] font-medium text-text-muted sm:text-xs">
            <span className="truncate">Cần chuẩn bị &amp; đóng gói</span>
            <PackageCheck className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden="true" />
          </div>
          <p className="mt-1.5 text-xl font-bold tabular-nums text-text-primary sm:mt-2 sm:text-2xl" data-testid="kpi-needs-packing">
            {formatNumberVi(summary?.stage_counts.needs_packing ?? 0)}
          </p>
          <p className="mt-1 text-[11px] text-text-muted sm:text-xs">
            Đơn đã thanh toán chờ cơ sở soạn hàng
          </p>
        </div>

        <div className="min-w-0 rounded-xl border border-border bg-surface-card p-3 sm:p-4">
          <div className="flex items-center justify-between gap-1 text-[11px] font-medium text-text-muted sm:text-xs">
            <span className="truncate">Tiền đã thu · Chờ hoàn tất</span>
            <CreditCard className="h-4 w-4 shrink-0 text-blue-600" aria-hidden="true" />
          </div>
          <p className="mt-1.5 break-words text-[clamp(0.88rem,3.8vw,1.5rem)] leading-tight font-bold tracking-tight tabular-nums text-text-primary sm:mt-2 sm:text-2xl sm:tracking-normal">
            {formatVnd(summary?.totals.paid_waiting_fulfillment_vnd ?? 0)}
          </p>
          <p className="mt-1 text-[11px] text-text-muted sm:text-xs">
            Tiền đã về tài khoản, hàng đã trừ kho
          </p>
        </div>

        <div className="min-w-0 rounded-xl border border-border bg-surface-card p-3 sm:p-4">
          <div className="flex items-center justify-between gap-1 text-[11px] font-medium text-text-muted sm:text-xs">
            <span className="truncate">Doanh thu hoàn tất ghi sổ</span>
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-700" aria-hidden="true" />
          </div>
          <p className="mt-1.5 break-words text-[clamp(0.88rem,3.8vw,1.5rem)] leading-tight font-bold tracking-tight tabular-nums text-emerald-700 sm:mt-2 sm:text-2xl sm:tracking-normal">
            {formatVnd(summary?.totals.completed_revenue_vnd ?? 0)}
          </p>
          <p className="mt-1 text-[11px] text-text-muted sm:text-xs">
            Đã giao / nhận xong · cộng doanh thu cơ sở
          </p>
        </div>

        <div className="min-w-0 rounded-xl border border-border bg-surface-card p-3 sm:p-4">
          <div className="flex items-center justify-between gap-1 text-[11px] font-medium text-text-muted sm:text-xs">
            <span className="truncate">Kho &amp; Đồng bộ báo cáo</span>
            <Warehouse className="h-4 w-4 shrink-0 text-slate-600" aria-hidden="true" />
          </div>
          <p className="mt-1.5 text-sm font-bold tabular-nums text-text-primary sm:mt-2 sm:text-lg">
            {formatNumberVi(summary?.totals.stock_deducted_orders_count ?? 0)} trừ kho ·{" "}
            {formatNumberVi(summary?.totals.synced_to_sales_count ?? 0)} ghi sổ
          </p>
          <p className="mt-1 text-[11px] text-text-muted sm:text-xs">
            Trừ kho khi thanh toán · Ghi doanh thu khi hoàn tất
          </p>
        </div>
      </div>

      {/* Admin Chain Monitoring Board: Per-Branch Breakdown */}
      {summary?.is_chain_scope && summary.by_branch.length > 0 ? (
        <section
          aria-label="Theo dõi đơn hàng theo từng cơ sở"
          className="rounded-xl border border-border bg-surface-card p-4"
        >
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-text-primary">
                Theo dõi xử lý đơn &amp; doanh thu theo từng cơ sở
              </h2>
              <p className="text-xs text-text-muted">
                Bấm chọn một cơ sở bên dưới để lọc nhanh danh sách đơn hàng của cơ sở đó.
              </p>
            </div>
            {selectedLocationId ? (
              <button
                type="button"
                onClick={() => setSelectedLocationId("")}
                className="rounded-lg border border-border px-2.5 py-1 text-xs font-semibold text-text-primary hover:bg-surface-muted"
              >
                Xem tất cả cơ sở
              </button>
            ) : null}
          </div>

          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
            {summary.by_branch.map((b) => {
              const active = selectedLocationId === b.location_id;
              return (
                <button
                  key={b.location_id}
                  type="button"
                  data-testid={`branch-card-${b.location_code}`}
                  onClick={() => setSelectedLocationId(active ? "" : b.location_id)}
                  className={cn(
                    "rounded-xl border p-3 text-left transition",
                    active
                      ? "border-emerald-600 bg-emerald-50/70 ring-1 ring-emerald-600"
                      : "border-border bg-surface-subtle/40 hover:border-emerald-300 hover:bg-surface-card",
                  )}
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="truncate text-xs font-bold text-text-primary">{b.location_name}</span>
                    {b.needs_packing_count > 0 ? (
                      <span className="shrink-0 rounded-full bg-rose-600 px-2 py-0.5 text-[10px] font-bold text-white tabular-nums">
                        {b.needs_packing_count} chờ gói
                      </span>
                    ) : (
                      <span className="shrink-0 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">
                        Ổn
                      </span>
                    )}
                  </div>
                  <div className="mt-2 grid grid-cols-3 gap-1 text-[11px] text-text-muted tabular-nums">
                    <div>
                      <span className="block text-[10px]">Sẵn sàng</span>
                      <strong className="text-text-primary">{b.ready_for_handover_count}</strong>
                    </div>
                    <div>
                      <span className="block text-[10px]">Đang giao</span>
                      <strong className="text-text-primary">{b.in_delivery_count}</strong>
                    </div>
                    <div>
                      <span className="block text-[10px]">Hoàn tất</span>
                      <strong className="text-emerald-700">{b.completed_count}</strong>
                    </div>
                  </div>
                  <div className="mt-2 border-t border-border/70 pt-1.5 text-[11px] tabular-nums">
                    <div className="flex items-center justify-between text-text-muted">
                      <span>Doanh thu:</span>
                      <span className="font-bold text-emerald-700">{formatVnd(b.completed_revenue_vnd)}</span>
                    </div>
                    {b.paid_waiting_vnd > 0 ? (
                      <div className="flex items-center justify-between text-text-muted">
                        <span>Chờ giao:</span>
                        <span className="font-semibold text-blue-700">{formatVnd(b.paid_waiting_vnd)}</span>
                      </div>
                    ) : null}
                  </div>
                </button>
              );
            })}
          </div>
        </section>
      ) : null}

      {/* Stage tabs + Search & Filter toolbar */}
      <div className="space-y-3 rounded-xl border border-border bg-surface-card p-3.5">
        <div
          className="flex gap-1.5 overflow-x-auto pb-0.5 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden lg:flex-wrap"
          role="tablist"
          aria-label="Giai đoạn xử lý đơn hàng"
        >
          {STAGE_TABS.map((t) => {
            const count = summary?.stage_counts[t.countField] ?? 0;
            const active = stage === t.key;
            return (
              <button
                key={t.key}
                type="button"
                role="tab"
                aria-selected={active}
                data-testid={`stage-tab-${t.key}`}
                onClick={() => setStage(t.key)}
                className={cn(
                  "inline-flex min-h-[38px] shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition",
                  active
                    ? "bg-navy-900 text-white shadow-2xs"
                    : "bg-surface-muted/60 text-text-secondary hover:bg-surface-muted hover:text-text-primary",
                )}
              >
                <span>{t.label}</span>
                <span
                  className={cn(
                    "rounded-full px-1.5 py-0.5 text-[10px] font-bold tabular-nums",
                    active
                      ? "bg-white/20 text-white"
                      : t.key === "NEEDS_PACKING" && count > 0
                        ? "bg-rose-600 text-white"
                        : "bg-border/80 text-text-primary",
                  )}
                >
                  {formatNumberVi(count)}
                </span>
              </button>
            );
          })}
        </div>

        <div className="grid grid-cols-1 gap-2 sm:flex sm:flex-wrap sm:items-center sm:gap-2.5">
          <div className="relative min-w-0 sm:min-w-[220px] sm:flex-1">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              placeholder="Tìm mã đơn (ONL-...), tên khách hoặc SĐT…"
              className="min-h-[40px] w-full rounded-lg border border-border bg-surface-card pl-9 pr-3 text-base text-text-primary placeholder:text-text-muted focus:border-emerald-600 focus:outline-none sm:min-h-[38px] sm:text-xs"
            />
          </div>

          {summary?.is_chain_scope ? (
            <select
              aria-label="Lọc theo cơ sở"
              value={selectedLocationId}
              onChange={(e) => setSelectedLocationId(e.target.value)}
              className="min-h-[40px] max-w-full min-w-0 flex-1 rounded-lg border border-border bg-surface-card px-3 text-base font-medium text-text-primary sm:min-h-[38px] sm:flex-none sm:text-xs"
            >
              <option value="">Tất cả cơ sở ({summary.by_branch.length})</option>
              {summary.by_branch.map((b) => (
                <option key={b.location_id} value={b.location_id}>
                  {b.location_name} ({b.total_orders_count})
                </option>
              ))}
            </select>
          ) : null}

          <select
            aria-label="Lọc theo hình thức giao nhận"
            value={modeFilter}
            onChange={(e) => setModeFilter(e.target.value)}
            className="min-h-[40px] max-w-full min-w-0 flex-1 rounded-lg border border-border bg-surface-card px-3 text-base font-medium text-text-primary sm:min-h-[38px] sm:flex-none sm:text-xs"
          >
            <option value="">Mọi hình thức nhận</option>
            <option value="DELIVERY">Giao hàng tận nơi</option>
            <option value="PICKUP_IN_STOCK">Nhận tại quầy</option>
            <option value="TRANSFER_PICKUP">Chuyển chi nhánh nhận</option>
            <option value="PREORDER_PICKUP">Đặt trước nhận tại quầy</option>
          </select>

          <span className="text-xs text-text-muted tabular-nums">
            Hiển thị {orders.length}/{totalOrders} đơn
          </span>
        </div>
      </div>

      {/* Master-detail queue + fulfillment workspace (Master <-> Detail on Mobile & iPad <1280px) */}
      <div className="grid gap-4 xl:grid-cols-12">
        {/* Left: Order queue */}
        <div
          className={cn(
            "space-y-2.5 xl:col-span-5",
            mobileDetailOpen && selected ? "hidden xl:block" : "block",
          )}
        >
          {loading ? (
            <div className="rounded-xl border border-border bg-surface-card p-8 text-center text-sm text-text-muted">
              Đang tải danh sách đơn hàng…
            </div>
          ) : orders.length === 0 ? (
            <div className="rounded-xl border border-border bg-surface-card p-10 text-center">
              <PackageCheck className="mx-auto h-9 w-9 text-emerald-600/70" aria-hidden="true" />
              <p className="mt-3 text-sm font-semibold text-text-primary">
                Không có đơn hàng nào trong mục này
              </p>
              <p className="mt-1 text-xs text-text-muted">
                {stage === "NEEDS_PACKING"
                  ? "Tuyệt vời! Hiện chưa có đơn đã thanh toán nào đang chờ soạn đóng gói."
                  : "Thử chuyển sang mục khác hoặc xóa từ khóa tìm kiếm."}
              </p>
            </div>
          ) : (
            <ul className="space-y-2" data-testid="branch-orders-list">
              {orders.map((o) => {
                const isSelected = selected?.order_id === o.order_id;
                const isFlashed = recentlyUpdatedIds.has(o.order_id);
                const paidOk = isPaidForDelivery(o);
                const recipientName = o.shipping_snapshot?.recipient_name || o.customer_name || "Khách lẻ";
                return (
                  <li key={o.order_id}>
                    <button
                      type="button"
                      data-testid={`branch-order-row-${o.order_code}`}
                      onClick={() => openOrder(o)}
                      className={cn(
                        "w-full rounded-xl border p-3.5 text-left transition-all",
                        isFlashed
                          ? "border-emerald-500 bg-emerald-50/80 ring-2 ring-emerald-400"
                          : isSelected
                            ? "border-emerald-600 bg-emerald-50/45 ring-1 ring-emerald-600"
                            : "border-border bg-surface-card hover:border-emerald-300",
                      )}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-sm font-bold text-text-primary">
                            {o.order_code}
                          </span>
                          <span
                            className={cn(
                              "rounded-full px-2 py-0.5 text-[10px] font-semibold",
                              paidOk
                                ? "bg-emerald-100 text-emerald-800"
                                : o.order_status === "AWAITING_PAYMENT"
                                  ? "bg-amber-100 text-amber-900"
                                  : "bg-slate-100 text-slate-700",
                            )}
                          >
                            {labelOrFallback(PAYMENT_STATUS_VI, o.payment_status)}
                          </span>
                        </div>
                        <span className="text-sm font-extrabold tabular-nums text-emerald-800">
                          {formatVnd(o.total_payable_vnd)}
                        </span>
                      </div>

                      <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-text-secondary">
                        <span className="inline-flex items-center gap-1 font-medium">
                          <User className="h-3.5 w-3.5 text-text-muted" aria-hidden="true" />
                          {recipientName}
                        </span>
                        <span className="inline-flex items-center gap-1 text-text-muted">
                          <Store className="h-3.5 w-3.5" aria-hidden="true" />
                          {o.location_name}
                        </span>
                      </div>

                      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-text-muted">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="inline-flex items-center gap-1 rounded-md bg-surface-muted px-2 py-0.5 font-medium text-text-primary">
                            {o.fulfillment_mode === "DELIVERY" ? (
                              <Truck className="h-3 w-3 text-blue-600" aria-hidden="true" />
                            ) : (
                              <Store className="h-3 w-3 text-emerald-600" aria-hidden="true" />
                            )}
                            {labelOrFallback(FULFILLMENT_MODE_VI, o.fulfillment_mode)}
                          </span>
                          <span className="rounded-md bg-blue-50 px-2 py-0.5 font-medium text-blue-800">
                            {labelOrFallback(FULFILLMENT_STATUS_VI, o.fulfillment_status)}
                          </span>
                          {o.stock_deducted ? (
                            <span className="rounded-md bg-emerald-50 px-1.5 py-0.5 font-medium text-emerald-800">
                              Đã trừ kho
                            </span>
                          ) : null}
                          {o.sales_synced ? (
                            <span className="rounded-md bg-teal-50 px-1.5 py-0.5 font-medium text-teal-800">
                              Đã ghi doanh thu
                            </span>
                          ) : null}
                          {o.service_review ? (
                            <span className="inline-flex items-center gap-0.5 rounded-md bg-amber-50 px-1.5 py-0.5 font-semibold text-amber-800 tabular-nums">
                              <Star className="h-3 w-3 fill-amber-400 text-amber-400" aria-hidden="true" />
                              {o.service_review.overall_service_rating}/5
                            </span>
                          ) : null}
                        </div>
                        <span className="tabular-nums">{formatDateTimeVi(o.created_at)}</span>
                      </div>

                      {o.delivery_slot_label_vi ? (
                        <p className="mt-1.5 flex items-center gap-1 text-[11px] font-medium text-emerald-700">
                          <Clock className="h-3 w-3" aria-hidden="true" />
                          Khung giờ: {o.delivery_slot_label_vi}
                        </p>
                      ) : null}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        {/* Right: Detailed Order Fulfillment & Packing Desk */}
        <div
          className={cn(
            "xl:col-span-7",
            mobileDetailOpen && selected ? "block" : "hidden xl:block",
          )}
        >
          {!selected ? (
            <div className="flex min-h-[420px] flex-col items-center justify-center rounded-xl border border-dashed border-border bg-surface-card p-8 text-center">
              <Package className="h-10 w-10 text-text-muted/60" aria-hidden="true" />
              <p className="mt-3 text-sm font-semibold text-text-primary">
                Chọn một đơn hàng để xem chi tiết &amp; đóng gói
              </p>
              <p className="mt-1 max-w-sm text-xs text-text-muted">
                Quản lý cơ sở kiểm tra từng món hàng, in phiếu đóng gói, xác nhận đóng gói &amp; bàn giao người giao hàng hoặc xác thực mã nhận tại quầy ngay tại đây.
              </p>
            </div>
          ) : (
            <div className="space-y-4 rounded-xl border border-border bg-surface-card p-4 sm:p-5" data-testid="branch-order-detail">
              <div className="xl:hidden">
                <button
                  type="button"
                  data-testid="branch-orders-back-to-list"
                  onClick={() => setMobileDetailOpen(false)}
                  className="inline-flex min-h-[38px] items-center gap-1.5 rounded-full border border-border bg-surface-subtle px-3.5 py-1.5 text-xs font-bold text-text-primary active:scale-95"
                >
                  <ArrowLeft className="h-3.5 w-3.5 text-emerald-700" aria-hidden="true" />
                  <span>Quay lại danh sách đơn ({orders.length})</span>
                </button>
              </div>
              {/* Order Header */}
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="font-mono text-lg font-extrabold text-text-primary">
                      {selected.order_code}
                    </h2>
                    <span className="rounded-full bg-surface-muted px-2.5 py-0.5 text-xs font-semibold text-text-primary">
                      {labelOrFallback(ORDER_STATUS_VI, selected.order_status)}
                    </span>
                    <span className="rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-blue-800">
                      {labelOrFallback(FULFILLMENT_STATUS_VI, selected.fulfillment_status)}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-text-muted">
                    Cơ sở xử lý: <strong className="text-text-primary">{selected.location_name}</strong> · Tạo lúc{" "}
                    {formatDateTimeVi(selected.created_at)}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    data-testid="btn-print-packing-slip"
                    onClick={() => setShowPrintSlip(true)}
                    className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-border bg-surface-card px-3 py-1.5 text-xs font-semibold text-text-primary hover:bg-surface-muted"
                  >
                    <Printer className="h-3.5 w-3.5 text-emerald-700" aria-hidden="true" />
                    In phiếu đóng gói
                  </button>
                  <button
                    type="button"
                    disabled={loadingDetail}
                    onClick={() => void loadDetail(selected.order_id)}
                    className="inline-flex min-h-[36px] items-center gap-1 rounded-lg border border-border px-2.5 py-1.5 text-xs font-medium text-text-secondary hover:bg-surface-muted"
                  >
                    <RefreshCw className={cn("h-3.5 w-3.5", loadingDetail && "animate-spin")} aria-hidden="true" />
                    Tải lại
                  </button>
                </div>
              </div>

              {/* 3-Pillar Operational Audit Strip: Payment · Inventory · Revenue */}
              <div className="grid gap-2.5 sm:grid-cols-2">
                <div className="rounded-xl border border-border bg-surface-subtle/40 p-3 text-xs">
                  <p className="flex items-center gap-1.5 font-semibold text-text-primary">
                    <CreditCard className="h-3.5 w-3.5 text-emerald-700" aria-hidden="true" />
                    Thanh toán &amp; Dòng tiền
                  </p>
                  <p className="mt-1 font-bold text-emerald-800 tabular-nums">
                    Đã thu: {formatVnd(selected.paid_amount_vnd)} / {formatVnd(selected.total_payable_vnd)}
                  </p>
                  <p className="mt-0.5 text-text-muted">
                    Trạng thái: {labelOrFallback(PAYMENT_STATUS_VI, selected.payment_status)}
                    {selected.bank_transaction_ref ? ` · Mã GD: ${selected.bank_transaction_ref}` : ""}
                  </p>
                </div>

                <div className="rounded-xl border border-border bg-surface-subtle/40 p-3 text-xs">
                  <p className="flex items-center gap-1.5 font-semibold text-text-primary">
                    <Warehouse className="h-3.5 w-3.5 text-emerald-700" aria-hidden="true" />
                    Tồn kho cơ sở ({selected.location_name})
                  </p>
                  <p
                    className={cn(
                      "mt-1 font-bold",
                      selected.stock_deducted ? "text-emerald-800" : "text-amber-800",
                    )}
                  >
                    {selected.stock_deducted
                      ? "Đã xuất trừ kho đúng số lượng theo sổ cái"
                      : selected.order_status === "AWAITING_PAYMENT"
                        ? "Đang tạm giữ hàng · Chưa trừ kho"
                        : "Chưa trừ kho"}
                  </p>
                  <p className="mt-0.5 text-text-muted">
                    Hình thức: {labelOrFallback(FULFILLMENT_MODE_VI, selected.fulfillment_mode)}
                  </p>
                </div>
              </div>

              {/* Customer & Delivery Snapshot */}
              <div className="rounded-xl border border-border p-3.5 text-xs">
                <p className="font-semibold text-text-primary">Thông tin khách hàng &amp; giao nhận</p>
                <div className="mt-2 grid gap-2 sm:grid-cols-2">
                  <div className="space-y-1">
                    <p className="flex items-center gap-1.5 text-text-secondary">
                      <User className="h-3.5 w-3.5 text-text-muted" aria-hidden="true" />
                      <span>
                        Người nhận:{" "}
                        <strong className="text-text-primary">
                          {selected.shipping_snapshot?.recipient_name || selected.customer_name || "Khách hàng"}
                        </strong>
                        {selected.customer_code ? ` (${selected.customer_code})` : ""}
                      </span>
                    </p>
                    <p className="flex items-center gap-1.5 text-text-secondary">
                      <Phone className="h-3.5 w-3.5 text-text-muted" aria-hidden="true" />
                      <span className="font-mono">
                        {selected.shipping_snapshot?.recipient_phone || selected.customer_phone || "Chưa có SĐT"}
                      </span>
                    </p>
                  </div>
                  <div className="space-y-1">
                    {selected.delivery_slot_label_vi ? (
                      <p className="flex items-center gap-1.5 font-medium text-emerald-800">
                        <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                        Khung giờ: {selected.delivery_slot_label_vi}
                      </p>
                    ) : null}
                    {selected.carrier_name ? (
                      <p className="flex items-center gap-1.5 text-text-secondary">
                        <Truck className="h-3.5 w-3.5 text-blue-600" aria-hidden="true" />
                        Vận chuyển: <strong className="text-text-primary">{selected.carrier_name}</strong>
                        {selected.tracking_code ? ` · Mã vận đơn: ${selected.tracking_code}` : ""}
                      </p>
                    ) : null}
                  </div>
                </div>
                {selectedAddress ? (
                  <p className="mt-2 flex items-start gap-1.5 border-t border-border/70 pt-2 text-text-secondary">
                    <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-700" aria-hidden="true" />
                    <span>
                      {selectedAddress}
                      {selected.shipping_snapshot?.address_detail_note
                        ? ` (${selected.shipping_snapshot.address_detail_note})`
                        : ""}
                    </span>
                  </p>
                ) : null}
                {selected.customer_note || selected.shipping_snapshot?.delivery_note ? (
                  <p className="mt-1.5 rounded-lg bg-amber-50 px-2.5 py-1.5 text-amber-900">
                    Ghi chú khách: {selected.customer_note || selected.shipping_snapshot?.delivery_note}
                  </p>
                ) : null}
              </div>

              {/* Interactive Packing Checklist */}
              <div className="rounded-xl border border-border p-3.5">
                <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                  <p className="text-xs font-bold text-text-primary">
                    Danh sách sản phẩm cần soạn &amp; đóng gói ({selected.items.length} mặt hàng)
                  </p>
                  <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800 tabular-nums">
                    Đã kiểm soạn: {selectedPackedIds.length}/{selected.items.length}
                  </span>
                </div>

                <ul className="divide-y divide-border/70">
                  {selected.items.map((it) => {
                    const checked = selectedPackedIds.includes(it.order_item_id);
                    const imgSrc = toAdminMediaUrl(it.image_url);
                    return (
                      <li key={it.order_item_id} className="flex items-start gap-3 py-2.5 text-xs">
                        <label className="mt-1 flex h-5 w-5 shrink-0 cursor-pointer items-center justify-center">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => togglePackedItem(selected.order_id, it.order_item_id)}
                            aria-label={`Đã soạn ${it.product_name}`}
                            className="h-4 w-4 cursor-pointer rounded border-border accent-emerald-700"
                          />
                        </label>
                        <div className="flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-lg border border-border bg-white p-1">
                          {imgSrc ? (
                            <img
                              src={imgSrc}
                              alt={it.product_name}
                              width={48}
                              height={48}
                              className="h-full w-full object-contain"
                            />
                          ) : (
                            <Package className="h-5 w-5 text-text-muted/60" aria-hidden="true" />
                          )}
                        </div>
                        <div className="min-w-0 flex-1">
                          <p className={cn("font-semibold text-text-primary", checked && "line-through opacity-60")}>
                            {it.product_name}
                          </p>
                          <p className="mt-0.5 text-[11px] text-text-muted">
                            {it.pack_spec ? `Quy cách: ${it.pack_spec} · ` : ""}
                            {it.variant_name ? `${it.variant_name} · ` : ""}
                            Số lượng: <strong className="text-text-primary">{it.quantity_label_vi || `x${it.quantity}`}</strong>
                          </p>
                          {it.recorded_cost && it.recorded_cost.status === "RECORDED" && it.recorded_cost.cost_of_goods_vnd !== null ? (
                            <p className="mt-0.5 text-[11px] text-text-muted tabular-nums">
                              Giá vốn xuất kho: {formatVnd(it.recorded_cost.cost_of_goods_vnd)} (
                              {formatCostVnd(it.recorded_cost.base_unit_cost_vnd)}/{it.recorded_cost.base_unit})
                            </p>
                          ) : null}
                        </div>
                        <div className="shrink-0 text-right tabular-nums">
                          <p className="font-bold text-text-primary">
                            {formatVnd(it.line_net_vnd ?? it.unit_price_vnd * it.quantity)}
                          </p>
                          <p className="text-[11px] text-text-muted">
                            {it.quantity} × {formatVnd(it.unit_price_vnd)}
                          </p>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </div>

              {/* Revenue Attribution & Sync Status Card */}
              <OrderReportStatusCard
                key={`${selected.order_id}-${selected.order_status}-${selected.payment_status}`}
                orderId={selected.order_id}
                canOpenReturns={canViewFinance}
              />

              {/* Fulfillment State Machine Controls (Pack -> Ship -> Deliver / Pickup Verify) */}
              {canFulfill ? (
                <OrderFulfillmentPanel
                  key={selected.order_id}
                  order={selected}
                  loadingDetail={loadingDetail}
                  busy={busy}
                  onAction={(action, extra) =>
                    sendOrderAction(
                      selected.order_id,
                      "fulfillment",
                      { action, ...extra },
                      "Đã cập nhật trạng thái xử lý đơn hàng.",
                      "Không thể cập nhật trạng thái đơn hàng.",
                    )
                  }
                  onVerifyPickup={(pickup_code) =>
                    sendOrderAction(
                      selected.order_id,
                      "verify-pickup",
                      { pickup_code },
                      "Đã xác thực mã nhận và hoàn tất bàn giao đơn hàng.",
                      "Mã nhận hàng không hợp lệ.",
                    )
                  }
                />
              ) : null}

              {/* Customer Post-Delivery Service Review & Store Reply */}
              {selected.service_review ? (
                <OrderServiceReviewCard
                  review={selected.service_review}
                  canReply={canReplyServiceReview}
                  onReplied={() => {
                    void loadDetail(selected.order_id);
                    void loadBoard({ silent: true });
                  }}
                />
              ) : null}

              {/* Order Audit Timeline */}
              {selected.events.length > 0 ? (
                <div className="border-t border-border pt-3 text-xs">
                  <p className="mb-2 font-semibold text-text-primary">Lịch sử xử lý đơn hàng</p>
                  <ul className="space-y-1.5">
                    {selected.events.map((ev, idx) => (
                      <li key={`${ev.created_at}-${idx}`} className="flex items-start justify-between gap-2 text-text-secondary">
                        <span>• {ev.summary_vi}</span>
                        <span className="shrink-0 text-[11px] text-text-muted tabular-nums">
                          {formatDateTimeVi(ev.created_at)}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          )}
        </div>
      </div>

      {/* Printable Packing Slip Modal */}
      {showPrintSlip && selected ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={`Phiếu đóng gói đơn ${selected.order_code}`}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 print:static print:bg-white print:p-0"
        >
          <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white p-6 text-slate-900 shadow-2xl print:max-h-none print:rounded-none print:shadow-none">
            <div className="mb-4 flex items-center justify-between border-b border-slate-200 pb-3 print:hidden">
              <h3 className="text-base font-bold">Phiếu đóng gói &amp; Giao hàng</h3>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => window.print()}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-emerald-800"
                >
                  <Printer className="h-3.5 w-3.5" aria-hidden="true" />
                  In phiếu ngay
                </button>
                <button
                  type="button"
                  onClick={() => setShowPrintSlip(false)}
                  className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold hover:bg-slate-100"
                >
                  Đóng
                </button>
              </div>
            </div>

            <div className="space-y-4 text-xs">
              <div className="flex items-start justify-between border-b border-dashed border-slate-300 pb-3">
                <div>
                  <p className="text-base font-extrabold uppercase tracking-wide">PHIẾU ĐÓNG GÓI ĐƠN HÀNG</p>
                  <p className="mt-0.5 text-slate-600">Cơ sở xuất hàng: {selected.location_name}</p>
                </div>
                <div className="text-right">
                  <p className="font-mono text-base font-extrabold">{selected.order_code}</p>
                  <p className="text-slate-600">Ngày đặt: {formatDateTimeVi(selected.created_at)}</p>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-200 p-3">
                <div>
                  <p className="font-bold text-slate-700">NGƯỜI NHẬN</p>
                  <p className="mt-1 font-semibold">
                    {selected.shipping_snapshot?.recipient_name || selected.customer_name || "Khách hàng"}
                  </p>
                  <p className="font-mono">
                    SĐT: {selected.shipping_snapshot?.recipient_phone || selected.customer_phone || "—"}
                  </p>
                  {selectedAddress ? <p className="mt-1 text-slate-700">Đ/C: {selectedAddress}</p> : null}
                </div>
                <div>
                  <p className="font-bold text-slate-700">GIAO NHẬN &amp; THANH TOÁN</p>
                  <p className="mt-1">Hình thức: {labelOrFallback(FULFILLMENT_MODE_VI, selected.fulfillment_mode)}</p>
                  {selected.delivery_slot_label_vi ? <p>Khung giờ: {selected.delivery_slot_label_vi}</p> : null}
                  <p className="mt-1 font-bold text-emerald-800">
                    {isPaidForDelivery(selected)
                      ? "ĐÃ THANH TOÁN ĐỦ · THU HỘ (COD): 0 ₫"
                      : `CẦN THU: ${formatVnd(Math.max(0, selected.total_payable_vnd - selected.paid_amount_vnd))}`}
                  </p>
                </div>
              </div>

              <table className="w-full border-collapse border border-slate-300 text-xs">
                <thead>
                  <tr className="bg-slate-100">
                    <th className="border border-slate-300 px-2 py-1.5 text-center">STT</th>
                    <th className="border border-slate-300 px-2 py-1.5 text-left">Sản phẩm &amp; Quy cách</th>
                    <th className="border border-slate-300 px-2 py-1.5 text-center">SL</th>
                    <th className="border border-slate-300 px-2 py-1.5 text-right">Thành tiền</th>
                    <th className="border border-slate-300 px-2 py-1.5 text-center">Đã soạn</th>
                  </tr>
                </thead>
                <tbody>
                  {selected.items.map((it, idx) => (
                    <tr key={it.order_item_id}>
                      <td className="border border-slate-300 px-2 py-1.5 text-center">{idx + 1}</td>
                      <td className="border border-slate-300 px-2 py-1.5">
                        <div className="font-semibold">{it.product_name}</div>
                        {it.pack_spec ? <div className="text-[11px] text-slate-600">{it.pack_spec}</div> : null}
                      </td>
                      <td className="border border-slate-300 px-2 py-1.5 text-center font-bold tabular-nums">
                        {it.quantity}
                      </td>
                      <td className="border border-slate-300 px-2 py-1.5 text-right tabular-nums">
                        {formatVnd(it.line_net_vnd ?? it.unit_price_vnd * it.quantity)}
                      </td>
                      <td className="border border-slate-300 px-2 py-1.5 text-center">[ &nbsp; ]</td>
                    </tr>
                  ))}
                </tbody>
              </table>

              <div className="flex justify-end text-sm font-bold tabular-nums">
                Tổng thanh toán: {formatVnd(selected.total_payable_vnd)}
              </div>

              <div className="grid grid-cols-3 gap-4 pt-6 text-center text-[11px] text-slate-600">
                <div>
                  <p className="font-bold text-slate-800">Nhân viên soạn hàng</p>
                  <p className="mt-8">(Ký &amp; ghi rõ họ tên)</p>
                </div>
                <div>
                  <p className="font-bold text-slate-800">Đơn vị vận chuyển</p>
                  <p className="mt-8">(Ký nhận bàn giao)</p>
                </div>
                <div>
                  <p className="font-bold text-slate-800">Khách hàng nhận hàng</p>
                  <p className="mt-8">(Ký xác nhận đủ hàng)</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
