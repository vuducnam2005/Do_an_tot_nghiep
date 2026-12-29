"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Ban,
  CheckCircle2,
  Download,
  Eye,
  Loader2,
  MapPin,
  MessageSquare,
  Phone,
  Search,
  ShieldAlert,
  ShoppingBag,
  Users,
  X,
} from "lucide-react";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { adminFetch, type AdminOverviewData } from "./api";
import {
  FULFILLMENT_MODE_VI,
  FULFILLMENT_STATUS_VI,
  ORDER_STATUS_VI,
  PAYMENT_STATUS_VI,
  formatDateTimeVi,
  formatVnd,
} from "./labels";

interface CustomerRow {
  customer_id: string;
  customer_code: string;
  full_name: string;
  email: string;
  phone: string | null;
  status: string;
  created_at: string;
  last_login_at: string | null;
  total_orders: number;
  paid_orders: number;
  unpaid_orders: number;
  cancelled_orders: number;
  refunded_orders: number;
  total_spent_vnd: number;
  aov_vnd: number;
  last_paid_order_at: string | null;
  last_order_at: string | null;
  primary_branch_id: string | null;
  primary_branch_name: string | null;
  has_duplicate_contact: boolean;
}

interface CustomersListResp {
  items: CustomerRow[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  pii_masked: boolean;
}

interface CustomerDetailResp {
  customer: {
    customer_id: string;
    customer_code: string;
    full_name: string;
    email: string;
    phone: string | null;
    status: string;
    created_at: string;
    last_login_at: string | null;
    pii_masked: boolean;
  };
  metrics: {
    total_orders: number;
    valid_paid_orders: number;
    unpaid_orders: number;
    cancelled_orders: number;
    refunded_orders: number;
    total_spent_vnd: number;
    aov_vnd: number;
    total_discount_used_vnd: number;
    last_order_at: string | null;
  };
  addresses: {
    address_id: string;
    label: string;
    recipient_name: string;
    recipient_phone: string | null;
    normalized_address: string;
    is_default: boolean;
    geo_verification_status: string;
  }[];
  favorite_categories: { category: string; quantity_bought: number; total_spent_vnd: number }[];
  top_products: { sku: string; product_name: string; quantity_bought: number; total_spent_vnd: number }[];
  preferred_branches: { location_id: string; location_name: string; order_count: number }[];
  fulfillment_modes: Record<string, number>;
  orders: {
    order_id: string;
    order_code: string;
    created_at: string;
    location_name: string;
    fulfillment_mode: string;
    order_status: string;
    payment_status: string;
    fulfillment_status: string;
    subtotal_vnd: number;
    discount_vnd: number;
    shipping_fee_vnd: number;
    total_payable_vnd: number;
    paid_amount_vnd: number;
    refunded_amount_vnd: number;
    return_statuses: string[];
    items_count: number;
    items_preview: {
      sku: string;
      product_name: string;
      quantity: number;
      unit_price_vnd: number;
      original_unit_price_vnd: number;
      promo_discount_pct: number;
      line_net_vnd: number;
    }[];
  }[];
  cskh_conversations: {
    conversation_id: string;
    subject: string;
    ticket_status: string;
    priority: string;
    location_name: string;
    last_message_preview: string | null;
    last_message_at: string;
  }[];
  can_view_cskh: boolean;
}

const ORDER_FILTER_TABS: { key: string; label: string }[] = [
  { key: "ALL", label: "Tất cả" },
  { key: "PLACED", label: "Đã đặt" },
  { key: "PROCESSING", label: "Đang xử lý" },
  { key: "PAID", label: "Đã thanh toán" },
  { key: "DELIVERING", label: "Đang giao" },
  { key: "COMPLETED", label: "Hoàn thành" },
  { key: "CANCELLED", label: "Đã hủy" },
  { key: "RETURN_REQUESTED", label: "Hoàn/Trả" },
];

export function CustomersPanel({ overview }: { overview: AdminOverviewData }) {
  const canChain = overview.capabilities.can_manage_chain;

  const [data, setData] = useState<CustomersListResp | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [sortBy, setSortBy] = useState<"spent_desc" | "orders_desc" | "recent_order_desc" | "created_desc" | "name_asc">("spent_desc");
  const [minOrders, setMinOrders] = useState("");
  const [recentDays, setRecentDays] = useState("");
  const [page, setPage] = useState(1);

  // Detail Drawer
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<CustomerDetailResp | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [orderFilter, setOrderFilter] = useState("ALL");
  const [statusReason, setStatusReason] = useState("");
  const [statusBusy, setStatusBusy] = useState(false);

  const loadCustomers = useCallback(
    async (options?: { silent?: boolean }) => {
      if (!options?.silent) {
        setLoading(true);
        setError(null);
      }
      const qs = new URLSearchParams({
        status: statusFilter,
        sort_by: sortBy,
        page: String(page),
        page_size: "20",
      });
      if (q.trim()) qs.set("q", q.trim());
      if (minOrders.trim()) qs.set("min_orders", minOrders.trim());
      if (recentDays.trim()) qs.set("recent_days", recentDays.trim());
      try {
        const res = await adminFetch<CustomersListResp>(
          `/api/v1/commerce/admin/customers?${qs.toString()}`,
        );
        setData(res);
      } catch (e) {
        if (!options?.silent) {
          setError(e instanceof Error ? e.message : "Không thể tải danh sách khách hàng.");
        }
      } finally {
        if (!options?.silent) {
          setLoading(false);
        }
      }
    },
    [q, statusFilter, sortBy, minOrders, recentDays, page],
  );

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadCustomers();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [loadCustomers]);

  const loadDetail = useCallback(
    async (cid: string, ordFilter: string, options?: { silent?: boolean }) => {
      if (!options?.silent) {
        setDetailLoading(true);
        setError(null);
      }
      try {
        const res = await adminFetch<CustomerDetailResp>(
          `/api/v1/commerce/admin/customers/${encodeURIComponent(cid)}?order_filter=${encodeURIComponent(ordFilter)}`,
        );
        setDetail(res);
      } catch (e) {
        if (!options?.silent) {
          setError(e instanceof Error ? e.message : "Không thể tải hồ sơ khách hàng.");
        }
      } finally {
        if (!options?.silent) {
          setDetailLoading(false);
        }
      }
    },
    [],
  );

  useRealtimeDomains(
    ["customers_reviews", "commerce_orders", "promotions_vouchers", "cskh"],
    useCallback(() => {
      if (statusBusy) return;
      void loadCustomers({ silent: true });
      if (selectedId) {
        void loadDetail(selectedId, orderFilter, { silent: true });
      }
    }, [loadCustomers, loadDetail, orderFilter, selectedId, statusBusy]),
  );

  function openCustomer(cid: string) {
    setSelectedId(cid);
    setOrderFilter("ALL");
    setStatusReason("");
    void loadDetail(cid, "ALL");
  }

  async function toggleCustomerStatus(target: "ACTIVE" | "SUSPENDED") {
    if (!detail) return;
    if (statusReason.trim().length < 4) {
      setError("Vui lòng nhập lý do tối thiểu 4 ký tự trước khi đổi trạng thái tài khoản.");
      return;
    }
    setStatusBusy(true);
    setError(null);
    setNotice(null);
    try {
      await adminFetch(`/api/v1/commerce/admin/customers/${encodeURIComponent(detail.customer.customer_id)}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: target, reason: statusReason.trim() }),
      });
      setNotice(
        target === "SUSPENDED"
          ? "Đã tạm khóa tài khoản khách hàng và thu hồi toàn bộ phiên đăng nhập đang mở."
          : "Đã mở khóa hoạt động tài khoản khách hàng.",
      );
      setStatusReason("");
      await Promise.all([loadDetail(detail.customer.customer_id, orderFilter), loadCustomers()]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể cập nhật trạng thái khách hàng.");
    } finally {
      setStatusBusy(false);
    }
  }

  const exportUrl = `/api/v1/commerce/admin/customers/export.csv?status=${encodeURIComponent(statusFilter)}${q.trim() ? `&q=${encodeURIComponent(q.trim())}` : ""}`;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-extrabold text-[#0E2419]">
            <Users className="h-5 w-5 text-[#15803D]" aria-hidden="true" />
            Khách hàng &amp; Lịch sử đơn
          </h2>
          <p className="text-xs text-[#475569]">
            Phân quyền theo chi nhánh, bảo vệ thông tin cá nhân và ghi nhật ký truy cập.
          </p>
        </div>
        <a
          href={exportUrl}
          className="inline-flex items-center gap-1.5 rounded-xl border border-[#CBD5E1] bg-white px-3.5 py-2 text-xs font-semibold text-[#0E2419] hover:bg-[#F1F5F9]"
        >
          <Download className="h-3.5 w-3.5 text-[#15803D]" />
          Xuất báo cáo CSV
        </a>
      </div>

      {data?.pii_masked ? (
        <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900">
          <ShieldAlert className="h-4 w-4 shrink-0" />
          <span>Tài khoản của bạn đang ở chế độ che một phần email và số điện thoại theo phân quyền tối thiểu.</span>
        </div>
      ) : null}

      {notice ? (
        <div className="flex items-center gap-2 rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] px-4 py-2.5 text-xs font-medium text-[#0B5329]">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{notice}</span>
        </div>
      ) : null}
      {error ? (
        <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs font-medium text-red-800">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      {/* Filters */}
      <div className="grid grid-cols-2 gap-2 rounded-2xl border border-[#E3EDE7] bg-white p-3 sm:flex sm:flex-wrap sm:items-center">
        <div className="relative col-span-2 min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#64748B]" />
          <input
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
            placeholder="Tìm KH0001, họ tên, email, SĐT..."
            className="h-10 w-full rounded-xl border border-[#CBD5E1] bg-white pl-8 pr-3 text-base focus:border-[#15803D] focus:outline-none sm:h-9 sm:text-xs"
          />
        </div>
        <select
          aria-label="Trạng thái tài khoản"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="h-10 rounded-xl border border-[#CBD5E1] bg-white px-2.5 text-base sm:h-9 sm:px-3 sm:text-xs"
        >
          <option value="ALL">Mọi trạng thái</option>
          <option value="ACTIVE">Đang hoạt động</option>
          <option value="SUSPENDED">Đang tạm khóa</option>
        </select>
        <select
          aria-label="Lọc số đơn tối thiểu"
          value={minOrders}
          onChange={(e) => {
            setMinOrders(e.target.value);
            setPage(1);
          }}
          className="h-10 rounded-xl border border-[#CBD5E1] bg-white px-2.5 text-base sm:h-9 sm:px-3 sm:text-xs"
        >
          <option value="">Mọi số đơn đã thanh toán</option>
          <option value="1">Từ 1 đơn đã thanh toán</option>
          <option value="2">Khách quay lại (≥ 2 đơn)</option>
          <option value="5">Khách thường xuyên (≥ 5 đơn)</option>
        </select>
        <select
          aria-label="Thời gian mua gần nhất"
          value={recentDays}
          onChange={(e) => {
            setRecentDays(e.target.value);
            setPage(1);
          }}
          className="h-10 rounded-xl border border-[#CBD5E1] bg-white px-2.5 text-base sm:h-9 sm:px-3 sm:text-xs"
        >
          <option value="">Mọi thời gian</option>
          <option value="7">Mua trong 7 ngày</option>
          <option value="30">Mua trong 30 ngày</option>
          <option value="90">Mua trong 90 ngày</option>
        </select>
        <select
          aria-label="Sắp xếp khách hàng"
          value={sortBy}
          onChange={(e) => {
            setSortBy(e.target.value as typeof sortBy);
            setPage(1);
          }}
          className="h-10 rounded-xl border border-[#CBD5E1] bg-white px-2.5 text-base sm:h-9 sm:px-3 sm:text-xs"
        >
          <option value="spent_desc">Mua nhiều tiền nhất</option>
          <option value="orders_desc">Mua nhiều đơn nhất</option>
          <option value="recent_order_desc">Mua gần đây nhất</option>
          <option value="created_desc">Mới đăng ký nhất</option>
          <option value="name_asc">Tên A → Z</option>
        </select>
      </div>

      {/* Table (Tablet/Desktop >=768px) + Mobile Executive Cards (<768px) */}
      <div className="overflow-hidden rounded-2xl border border-[#E3EDE7] bg-white">
        <div className="divide-y divide-[#F1F5F9] md:hidden">
          {loading && !data ? (
            <div className="px-4 py-10 text-center text-xs text-[#64748B]">
              <Loader2 className="mx-auto mb-2 h-5 w-5 animate-spin text-[#15803D]" />
              Đang tải danh sách khách hàng…
            </div>
          ) : !data || data.items.length === 0 ? (
            <div className="px-4 py-10 text-center text-xs text-[#64748B]">
              Không tìm thấy khách hàng nào khớp điều kiện lọc.
            </div>
          ) : (
            data.items.map((c) => {
              const dialablePhone =
                c.phone && !c.phone.includes("*") ? c.phone.replace(/\s+/g, "") : null;
              return (
                <div key={c.customer_id} className="space-y-2.5 p-3.5 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="rounded-md border border-[#B7E4C7] bg-[#E9F7EE] px-1.5 py-0.5 font-mono text-[10.5px] font-bold text-[#0B5329]">
                          {c.customer_code}
                        </span>
                        <p className="text-[13.5px] font-bold text-[#0E2419]">{c.full_name}</p>
                      </div>
                      <p className="mt-0.5 truncate text-[11.5px] text-[#475569]">{c.email}</p>
                      <p className="mt-0.5 text-[11.5px] font-medium text-[#334155]">
                        {c.phone || "Chưa cập nhật SĐT"}
                      </p>
                    </div>
                    <span
                      className={`shrink-0 whitespace-nowrap rounded-full px-2.5 py-0.5 text-[10.5px] font-semibold ${
                        c.status === "ACTIVE"
                          ? "bg-[#E9F7EE] text-[#15803D]"
                          : "bg-red-50 text-red-700"
                      }`}
                    >
                      {c.status === "ACTIVE" ? "Hoạt động" : "Tạm khóa"}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#F7FAF8] px-3 py-2 tabular-nums">
                    <div>
                      <p className="text-[11px] text-[#475569]">
                        <strong>{c.paid_orders}</strong> đơn đã TT
                        {c.unpaid_orders > 0 ? ` · ${c.unpaid_orders} chờ TT` : ""}
                        {c.primary_branch_name ? ` · ${c.primary_branch_name}` : ""}
                      </p>
                      <p className={`text-sm font-extrabold ${c.total_spent_vnd > 0 ? "text-[#15803D]" : "text-[#64748B]"}`}>
                        Chi tiêu: {formatVnd(c.total_spent_vnd)}
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      {dialablePhone ? (
                        <a
                          href={`tel:${dialablePhone}`}
                          aria-label={`Gọi ${c.full_name}`}
                          className="inline-flex min-h-[36px] items-center gap-1 rounded-lg border border-[#B7E4C7] bg-[#E9F7EE] px-2.5 text-xs font-bold text-[#0B5329]"
                        >
                          <Phone className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                          <span>Gọi</span>
                        </a>
                      ) : null}
                      <button
                        type="button"
                        onClick={() => openCustomer(c.customer_id)}
                        className="inline-flex min-h-[36px] items-center gap-1 rounded-lg border border-[#CBD5E1] bg-white px-3 text-xs font-semibold text-[#0E2419]"
                      >
                        <Eye className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                        <span>Chi tiết</span>
                      </button>
                    </div>
                  </div>
                </div>
              );
            })
          )}
        </div>

        <div className="hidden overflow-x-auto md:block">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#E3EDE7] bg-[#F7FAF8] text-[#475569]">
              <tr>
                <th className="px-3.5 py-3 font-semibold">Khách hàng</th>
                <th className="px-3 py-3 font-semibold">Liên hệ</th>
                <th className="px-3 py-3 font-semibold">Tình trạng đơn hàng</th>
                <th className="px-3 py-3 text-right font-semibold">Chi tiêu thực thu</th>
                <th className="px-3 py-3 text-right font-semibold">Đơn trung bình</th>
                <th className="px-3 py-3 font-semibold">Chi nhánh / Mua gần nhất</th>
                <th className="px-3 py-3 font-semibold">Trạng thái</th>
                <th className="px-3.5 py-3 text-right font-semibold">Hồ sơ</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {loading && !data ? (
                <tr>
                  <td colSpan={8} className="px-4 py-12 text-center text-[#64748B]">
                    <Loader2 className="mx-auto mb-2 h-5 w-5 animate-spin text-[#15803D]" />
                    Đang tải danh sách khách hàng…
                  </td>
                </tr>
              ) : !data || data.items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-12 text-center text-[#64748B]">
                    Không tìm thấy khách hàng nào khớp điều kiện lọc.
                  </td>
                </tr>
              ) : (
                data.items.map((c) => (
                  <tr key={c.customer_id} className="hover:bg-[#F8FBF9]">
                    <td className="px-3.5 py-3">
                      <div className="flex items-center gap-2">
                        <span className="inline-flex shrink-0 rounded-md border border-[#B7E4C7] bg-[#E9F7EE] px-1.5 py-0.5 font-mono text-[11px] font-bold text-[#0B5329]">
                          {c.customer_code}
                        </span>
                        <p className="font-bold text-[#0E2419]">{c.full_name}</p>
                      </div>
                    </td>
                    <td className="px-3 py-3 text-[#334155]">
                      <p className="max-w-[190px] truncate" title={c.email}>{c.email}</p>
                      <p className="text-[11px] text-[#64748B]">
                        {c.phone || "Chưa cập nhật số điện thoại"}
                        {c.has_duplicate_contact ? (
                          <span className="ml-1.5 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                            Trùng số điện thoại
                          </span>
                        ) : null}
                      </p>
                    </td>
                    <td className="px-3 py-3">
                      {c.paid_orders > 0 ? (
                        <div className="space-y-1">
                          <span className="inline-flex rounded-full bg-[#E9F7EE] px-2 py-0.5 text-[11px] font-bold text-[#15803D] tabular-nums">
                            {c.paid_orders} đơn đã thanh toán
                          </span>
                          <div className="flex flex-wrap gap-1 text-[10px]">
                            {c.unpaid_orders > 0 ? (
                              <span className="rounded bg-amber-50 px-1.5 py-0.5 font-medium text-amber-800">
                                {c.unpaid_orders} chờ thanh toán
                              </span>
                            ) : null}
                            {c.cancelled_orders > 0 ? (
                              <span className="rounded bg-slate-100 px-1.5 py-0.5 font-medium text-slate-600">
                                {c.cancelled_orders} đã hủy
                              </span>
                            ) : null}
                            {c.refunded_orders > 0 ? (
                              <span className="rounded bg-purple-50 px-1.5 py-0.5 font-medium text-purple-700">
                                {c.refunded_orders} đã hoàn tiền
                              </span>
                            ) : null}
                          </div>
                        </div>
                      ) : (
                        <div className="space-y-1">
                          <span className="block text-[11px] font-semibold text-[#64748B]">
                            0 đơn đã thanh toán
                          </span>
                          <div className="flex flex-wrap gap-1 text-[10px]">
                            {c.unpaid_orders > 0 ? (
                              <span className="rounded bg-amber-50 px-1.5 py-0.5 font-semibold text-amber-800">
                                Chờ thanh toán ({c.unpaid_orders})
                              </span>
                            ) : null}
                            {c.cancelled_orders > 0 ? (
                              <span className="rounded bg-rose-50 px-1.5 py-0.5 font-semibold text-rose-700">
                                Chưa thanh toán · Đã hủy ({c.cancelled_orders})
                              </span>
                            ) : null}
                            {c.refunded_orders > 0 ? (
                              <span className="rounded bg-purple-50 px-1.5 py-0.5 font-semibold text-purple-700">
                                Đã hoàn tiền ({c.refunded_orders})
                              </span>
                            ) : null}
                            {c.total_orders === 0 ? (
                              <span className="text-[#94A3B8]">Chưa đặt đơn</span>
                            ) : null}
                          </div>
                        </div>
                      )}
                    </td>
                    <td className={`px-3 py-3 text-right font-extrabold whitespace-nowrap tabular-nums ${c.total_spent_vnd > 0 ? "text-[#15803D]" : "text-[#64748B]"}`}>
                      {formatVnd(c.total_spent_vnd)}
                    </td>
                    <td className="px-3 py-3 text-right whitespace-nowrap text-[#334155] tabular-nums">
                      {formatVnd(c.aov_vnd)}
                    </td>
                    <td className="px-3 py-3 text-[#475569]">
                      {c.paid_orders > 0 ? (
                        <>
                          <p className="font-medium">{c.primary_branch_name || "Đã mua hàng"}</p>
                          <p className="text-[11px] text-[#64748B]">
                            {c.last_paid_order_at ? formatDateTimeVi(c.last_paid_order_at) : "—"}
                          </p>
                        </>
                      ) : (
                        <p className="text-[11px] text-[#94A3B8]">Chưa phát sinh mua hàng</p>
                      )}
                    </td>
                    <td className="px-3 py-3">
                      <span
                        className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                          c.status === "ACTIVE"
                            ? "bg-[#E9F7EE] text-[#15803D]"
                            : "bg-red-50 text-red-700"
                        }`}
                      >
                        {c.status === "ACTIVE" ? "Hoạt động" : "Tạm khóa"}
                      </span>
                    </td>
                    <td className="px-3.5 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => openCustomer(c.customer_id)}
                        className="inline-flex whitespace-nowrap items-center gap-1 rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-[11px] font-semibold text-[#0E2419] hover:bg-[#EFF8F2]"
                      >
                        <Eye className="h-3.5 w-3.5 text-[#15803D]" />
                        Chi tiết
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        {data && data.total_pages > 1 ? (
          <div className="flex items-center justify-between border-t border-[#E3EDE7] px-4 py-3 text-xs text-[#475569]">
            <span>
              Trang {data.page} / {data.total_pages} ({data.total} khách hàng)
            </span>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="inline-flex items-center gap-1 rounded-lg border border-[#CBD5E1] px-2.5 py-1 disabled:opacity-40"
              >
                <ArrowLeft className="h-3.5 w-3.5" /> Trước
              </button>
              <button
                type="button"
                disabled={page >= data.total_pages}
                onClick={() => setPage((p) => p + 1)}
                className="inline-flex items-center gap-1 rounded-lg border border-[#CBD5E1] px-2.5 py-1 disabled:opacity-40"
              >
                Sau <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        ) : null}
      </div>

      {/* Customer Detail & Orders Drawer */}
      {selectedId ? (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/45">
          <div className="flex h-full w-full max-w-3xl flex-col bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-[#E3EDE7] px-5 py-4">
              <div className="flex items-center gap-2.5">
                {detail ? (
                  <span className="inline-flex rounded-lg border border-[#B7E4C7] bg-[#E9F7EE] px-2 py-1 font-mono text-xs font-extrabold text-[#0B5329]">
                    {detail.customer.customer_code}
                  </span>
                ) : null}
                <div>
                  <h3 className="text-base font-extrabold text-[#0E2419]">
                    {detail ? detail.customer.full_name : "Hồ sơ khách hàng"}
                  </h3>
                  <p className="text-[11px] text-[#64748B]">
                    {detail ? `Mã khách hàng: ${detail.customer.customer_code}` : "Đang tải thông tin…"}
                  </p>
                </div>
              </div>
              <button
                type="button"
                aria-label="Đóng hồ sơ"
                onClick={() => {
                  setSelectedId(null);
                  setDetail(null);
                }}
                className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#F1F5F9]"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 space-y-5 overflow-y-auto p-5 text-xs">
              {detailLoading && !detail ? (
                <div className="py-12 text-center text-[#64748B]">
                  <Loader2 className="mx-auto mb-2 h-5 w-5 animate-spin text-[#15803D]" />
                  Đang tải hồ sơ &amp; lịch sử đơn hàng…
                </div>
              ) : detail ? (
                <>
                  {/* Contact & Account Status */}
                  <div className="grid gap-3 rounded-2xl border border-[#E3EDE7] bg-[#F7FAF8] p-4 sm:grid-cols-2">
                    <div className="space-y-1">
                      <p className="text-[11px] text-[#64748B]">Email: <strong className="text-[#0E2419]">{detail.customer.email}</strong></p>
                      <p className="text-[11px] text-[#64748B]">Số điện thoại: <strong className="text-[#0E2419]">{detail.customer.phone || "Chưa có"}</strong></p>
                      <p className="text-[11px] text-[#64748B]">Ngày đăng ký: {formatDateTimeVi(detail.customer.created_at)}</p>
                      {detail.customer.last_login_at ? (
                        <p className="text-[11px] text-[#64748B]">Đăng nhập gần nhất: {formatDateTimeVi(detail.customer.last_login_at)}</p>
                      ) : null}
                    </div>
                    {canChain ? (
                      <div className="space-y-2 border-t border-[#E3EDE7] pt-2 sm:border-l sm:border-t-0 sm:pl-3 sm:pt-0">
                        <p className="font-semibold text-[#0E2419]">Trạng thái tài khoản</p>
                        <input
                          value={statusReason}
                          onChange={(e) => setStatusReason(e.target.value)}
                          placeholder="Nhập lý do khóa/mở tài khoản (bắt buộc lưu nhật ký)..."
                          className="h-8 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 text-xs"
                        />
                        {detail.customer.status === "ACTIVE" ? (
                          <button
                            type="button"
                            disabled={statusBusy}
                            onClick={() => void toggleCustomerStatus("SUSPENDED")}
                            className="inline-flex items-center gap-1 rounded-lg bg-red-600 px-3 py-1.5 text-[11px] font-bold text-white hover:bg-red-700 disabled:opacity-50"
                          >
                            <Ban className="h-3.5 w-3.5" /> Tạm khóa tài khoản
                          </button>
                        ) : (
                          <button
                            type="button"
                            disabled={statusBusy}
                            onClick={() => void toggleCustomerStatus("ACTIVE")}
                            className="inline-flex items-center gap-1 rounded-lg bg-[#15803D] px-3 py-1.5 text-[11px] font-bold text-white hover:bg-[#126B32] disabled:opacity-50"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" /> Mở khóa tài khoản
                          </button>
                        )}
                      </div>
                    ) : null}
                  </div>

                  {/* Metrics */}
                  <div className="grid gap-3 sm:grid-cols-4">
                    {[
                      ["Đơn đã thanh toán", `${detail.metrics.valid_paid_orders} đơn`],
                      [
                        "Chưa thanh toán / Đã hủy",
                        `${detail.metrics.unpaid_orders} chờ · ${detail.metrics.cancelled_orders} hủy`,
                      ],
                      ["Tổng chi tiêu thực thu", formatVnd(detail.metrics.total_spent_vnd)],
                      ["Đơn trung bình", formatVnd(detail.metrics.aov_vnd)],
                    ].map(([lbl, v]) => (
                      <div key={String(lbl)} className="rounded-xl border border-[#E3EDE7] bg-white p-3">
                        <p className="text-[11px] text-[#64748B]">{lbl}</p>
                        <p className="mt-1 text-base font-extrabold text-[#0E2419] tabular-nums">{v}</p>
                      </div>
                    ))}
                  </div>

                  {/* Addresses & Favorite Categories */}
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="space-y-2 rounded-xl border border-[#E3EDE7] p-3.5">
                      <h4 className="flex items-center gap-1.5 font-bold text-[#0E2419]">
                        <MapPin className="h-4 w-4 text-[#15803D]" /> Địa chỉ đã lưu ({detail.addresses.length})
                      </h4>
                      {detail.addresses.length === 0 ? (
                        <p className="text-[#64748B]">Chưa lưu địa chỉ giao hàng.</p>
                      ) : (
                        detail.addresses.map((a) => (
                          <div key={a.address_id} className="rounded-lg bg-[#F7FAF8] p-2.5 text-[11px]">
                            <p className="font-semibold text-[#0E2419]">
                              {a.label} · {a.recipient_name} ({a.recipient_phone || "—"})
                            </p>
                            <p className="text-[#475569]">{a.normalized_address}</p>
                          </div>
                        ))
                      )}
                    </div>
                    <div className="space-y-2 rounded-xl border border-[#E3EDE7] p-3.5">
                      <h4 className="font-bold text-[#0E2419]">Danh mục &amp; Sản phẩm thường mua</h4>
                      {detail.favorite_categories.length === 0 ? (
                        <p className="text-[#64748B]">Chưa có dữ liệu đơn hoàn tất/đã thanh toán.</p>
                      ) : (
                        <div className="space-y-1.5">
                          <div className="flex flex-wrap gap-1.5">
                            {detail.favorite_categories.map((fc) => (
                              <span key={fc.category} className="rounded-full bg-[#E9F7EE] px-2.5 py-0.5 text-[11px] font-semibold text-[#15803D]">
                                {fc.category} ({fc.quantity_bought})
                              </span>
                            ))}
                          </div>
                          <ul className="divide-y divide-[#F1F5F9] pt-1">
                            {detail.top_products.slice(0, 4).map((tp) => (
                              <li key={tp.sku} className="flex justify-between py-1 text-[11px]">
                                <span className="truncate pr-2 text-[#0E2419]">{tp.product_name}</span>
                                <span className="shrink-0 font-bold text-[#15803D] tabular-nums">
                                  ×{tp.quantity_bought} · {formatVnd(tp.total_spent_vnd)}
                                </span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Customer Orders with §9 Filters */}
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h4 className="flex items-center gap-1.5 text-sm font-bold text-[#0E2419]">
                        <ShoppingBag className="h-4 w-4 text-[#15803D]" />
                        Đơn hàng của khách ({detail.orders.length})
                      </h4>
                      <div className="flex flex-wrap gap-1">
                        {ORDER_FILTER_TABS.map((t) => (
                          <button
                            key={t.key}
                            type="button"
                            onClick={() => {
                              setOrderFilter(t.key);
                              void loadDetail(detail.customer.customer_id, t.key);
                            }}
                            className={`rounded-full px-2.5 py-1 text-[11px] font-semibold transition ${
                              orderFilter === t.key
                                ? "bg-[#15803D] text-white"
                                : "border border-[#CBD5E1] bg-white text-[#475569] hover:bg-[#F1F5F9]"
                            }`}
                          >
                            {t.label}
                          </button>
                        ))}
                      </div>
                    </div>

                    {detail.orders.length === 0 ? (
                      <p className="rounded-xl border border-dashed border-[#CBD5E1] py-6 text-center text-[#64748B]">
                        Không có đơn hàng nào ở trạng thái đã chọn.
                      </p>
                    ) : (
                      <div className="space-y-2.5">
                        {detail.orders.map((ord) => (
                          <div key={ord.order_id} className="rounded-xl border border-[#E3EDE7] bg-white p-3.5">
                            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#F1F5F9] pb-2">
                              <div>
                                <span className="font-mono font-bold text-[#0E2419]">{ord.order_code}</span>
                                <span className="ml-2 text-[11px] text-[#64748B]">
                                  {formatDateTimeVi(ord.created_at)} · {ord.location_name} ·{" "}
                                  {FULFILLMENT_MODE_VI[ord.fulfillment_mode] ?? ord.fulfillment_mode}
                                </span>
                              </div>
                              <div className="flex flex-wrap gap-1.5 text-[10px] font-semibold">
                                <span className="rounded-full bg-slate-100 px-2 py-0.5 text-slate-700">
                                  {ORDER_STATUS_VI[ord.order_status] ?? ord.order_status}
                                </span>
                                <span
                                  className={`rounded-full px-2 py-0.5 ${
                                    ord.payment_status === "PAID"
                                      ? "bg-[#E9F7EE] text-[#15803D]"
                                      : ord.payment_status === "PENDING" || ord.payment_status === "PARTIALLY_REFUNDED"
                                        ? "bg-amber-50 text-amber-800"
                                        : "bg-rose-50 text-rose-700"
                                  }`}
                                >
                                  {PAYMENT_STATUS_VI[ord.payment_status] ?? ord.payment_status}
                                </span>
                                <span className="rounded-full bg-amber-50 px-2 py-0.5 text-amber-800">
                                  {FULFILLMENT_STATUS_VI[ord.fulfillment_status] ?? ord.fulfillment_status}
                                </span>
                              </div>
                            </div>
                            <ul className="mt-2 space-y-1 text-[11px]">
                              {ord.items_preview.map((it, idx) => (
                                <li key={`${ord.order_id}-${idx}`} className="flex justify-between gap-2 text-[#334155]">
                                  <span>
                                    {it.product_name} × {it.quantity}
                                    {it.promo_discount_pct > 0 ? (
                                      <span className="ml-1.5 rounded bg-red-50 px-1 text-[10px] font-bold text-red-600">
                                        -{Math.round(it.promo_discount_pct)}%
                                      </span>
                                    ) : null}
                                  </span>
                                  <span className="font-semibold tabular-nums">{formatVnd(it.line_net_vnd)}</span>
                                </li>
                              ))}
                            </ul>
                            <div className="mt-2 flex flex-wrap items-center justify-between border-t border-[#F1F5F9] pt-2 text-[11px] text-[#475569]">
                              <span>
                                Giảm giá: {formatVnd(ord.discount_vnd)} · Phí giao hàng: {formatVnd(ord.shipping_fee_vnd)}
                                {ord.refunded_amount_vnd > 0 ? ` · Đã hoàn: ${formatVnd(ord.refunded_amount_vnd)}` : ""}
                              </span>
                              <span className="text-xs font-extrabold tabular-nums">
                                <span className="text-[#475569]">Giá trị đơn: {formatVnd(ord.total_payable_vnd)}</span>
                                {" · "}
                                <span className={ord.paid_amount_vnd > 0 ? "text-[#0B5329]" : "text-rose-700"}>
                                  Đã thu: {formatVnd(ord.paid_amount_vnd)}
                                </span>
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* CSKH History */}
                  {detail.can_view_cskh && detail.cskh_conversations.length > 0 ? (
                    <div className="space-y-2 rounded-xl border border-[#E3EDE7] p-3.5">
                      <h4 className="flex items-center gap-1.5 font-bold text-[#0E2419]">
                        <MessageSquare className="h-4 w-4 text-[#15803D]" />
                        Lịch sử hỗ trợ / CSKH ({detail.cskh_conversations.length})
                      </h4>
                      {detail.cskh_conversations.map((cv) => (
                        <div key={cv.conversation_id} className="rounded-lg bg-[#F7FAF8] p-2.5 text-[11px]">
                          <p className="font-semibold text-[#0E2419]">
                            {cv.subject} · <span className="text-[#15803D]">{cv.ticket_status}</span>
                          </p>
                          <p className="text-[#475569]">{cv.last_message_preview || "—"}</p>
                        </div>
                      ))}
                    </div>
                  ) : null}
                </>
              ) : null}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
