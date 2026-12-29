"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  BarChart3,
  Loader2,
  Repeat,
  ShoppingCart,
  Tag,
  TrendingUp,
  Trophy,
  Users,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { adminFetch, type AdminOverviewData } from "./api";
import { formatDateTimeVi, formatVnd } from "./labels";

interface RankingRow {
  customer_id: string;
  customer_code?: string;
  full_name: string;
  email: string;
  total_spent_vnd: number;
  order_count: number;
  aov_vnd: number;
  last_order_at: string;
  primary_branch_name: string;
}

interface CustomerAnalyticsResp {
  as_of: string;
  period_days: number;
  revenue_definition_vi: string;
  kpis: {
    total_customers: number;
    new_customers_in_period: number;
    active_customers: number;
    buyers_in_period: number;
    returning_customers: number;
    total_revenue_vnd: number;
    gross_paid_vnd: number;
    total_refunded_vnd: number;
    aov_vnd: number;
    avg_purchase_frequency: number;
    repeat_purchase_rate_pct: number;
    one_time_buyer_rate_pct: number;
    total_valid_orders: number;
    unpaid_pending_orders_count?: number;
    cancelled_orders_count?: number;
    refunded_orders_count?: number;
    avg_orders_per_customer: number;
    total_discount_used_vnd: number;
    discounted_orders_count: number;
  };
  rankings: {
    top_spenders: RankingRow[];
    top_order_count: RankingRow[];
    most_frequent: RankingRow[];
    most_recent: RankingRow[];
    highest_aov: RankingRow[];
  };
  charts: {
    customer_trend: { period: string; new_customers: number; returning_orders: number; revenue_vnd: number }[];
    revenue_by_tier: { tier: string; customers: number; revenue_vnd: number }[];
    revenue_by_branch: { location_id: string; location_name: string; orders: number; unique_customers: number; revenue_vnd: number }[];
    order_value_distribution: { bucket: string; order_count: number }[];
    top_products: { sku: string; product_name: string; category: string | null; quantity_sold: number; revenue_vnd: number; unique_buyers: number }[];
    top_categories: { category: string; quantity_sold: number; revenue_vnd: number; unique_buyers: number }[];
    discount_summary: {
      coupon_discount_vnd: number;
      sale_promo_discount_vnd: number;
      total_discount_vnd: number;
      discounted_orders_count: number;
      coupon_orders_count: number;
    };
  };
}

interface StoreOption {
  location_id: string;
  location_name: string;
}

const RANK_TABS: { key: keyof CustomerAnalyticsResp["rankings"]; label: string }[] = [
  { key: "top_spenders", label: "Chi tiêu cao nhất" },
  { key: "top_order_count", label: "Nhiều đơn nhất" },
  { key: "most_frequent", label: "Mua thường xuyên" },
  { key: "most_recent", label: "Mua gần nhất" },
  { key: "highest_aov", label: "Đơn trung bình cao nhất" },
];

export function CustomerAnalyticsPanel({ overview }: { overview: AdminOverviewData }) {
  const [days, setDays] = useState(90);
  const [locationId, setLocationId] = useState("");
  const [stores, setStores] = useState<StoreOption[]>([]);
  const [data, setData] = useState<CustomerAnalyticsResp | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [rankTab, setRankTab] = useState<keyof CustomerAnalyticsResp["rankings"]>("top_spenders");

  useEffect(() => {
    adminFetch<{ stores?: StoreOption[] } | StoreOption[]>("/api/v1/commerce/admin/stores")
      .then((res) => {
        const list = Array.isArray(res) ? res : (res.stores ?? []);
        setStores(list);
      })
      .catch(() => {});
  }, []);

  const loadAnalytics = useCallback(
    async (options?: { silent?: boolean }) => {
      if (!options?.silent) {
        setLoading(true);
        setError(null);
      }
      const qs = new URLSearchParams({ days: String(days) });
      if (locationId) qs.set("location_id", locationId);
      try {
        const res = await adminFetch<CustomerAnalyticsResp>(
          `/api/v1/commerce/admin/customers/analytics?${qs.toString()}`,
        );
        setData(res);
      } catch (e) {
        if (!options?.silent) {
          setError(
            e instanceof Error
              ? e.message
              : "Không thể tải phân tích hành vi khách hàng.",
          );
        }
      } finally {
        if (!options?.silent) {
          setLoading(false);
        }
      }
    },
    [days, locationId],
  );

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadAnalytics();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [loadAnalytics]);

  useRealtimeDomains(
    ["customers_reviews", "commerce_orders", "cms_storefront", "sales"],
    useCallback(() => {
      void loadAnalytics({ silent: true });
    }, [loadAnalytics]),
  );

  const activeRankings = data ? data.rankings[rankTab] : [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-extrabold text-[#0E2419]">
            <BarChart3 className="h-5 w-5 text-[#15803D]" aria-hidden="true" />
            Phân tích khách hàng
          </h2>
          <p className="text-xs text-[#475569]">
            Tính trên đơn đã thanh toán, đã trừ hoàn tiền và loại trừ đơn hủy.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Khoảng thời gian thống kê"
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="h-9 rounded-xl border border-[#CBD5E1] bg-white px-3 text-xs font-medium"
          >
            <option value={1}>Hôm nay</option>
            <option value={7}>7 ngày gần nhất</option>
            <option value={30}>30 ngày gần nhất</option>
            <option value={90}>90 ngày gần nhất</option>
            <option value={365}>365 ngày gần nhất</option>
          </select>
          {overview.scope.has_all_access ? (
            <select
              aria-label="Lọc theo chi nhánh"
              value={locationId}
              onChange={(e) => setLocationId(e.target.value)}
              className="h-9 rounded-xl border border-[#CBD5E1] bg-white px-3 text-xs font-medium"
            >
              <option value="">Toàn chuỗi chi nhánh</option>
              {stores.map((s) => (
                <option key={s.location_id} value={s.location_id}>
                  {s.location_name}
                </option>
              ))}
            </select>
          ) : null}
        </div>
      </div>

      {error ? (
        <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      {loading && !data ? (
        <div className="rounded-2xl border border-[#E3EDE7] bg-white py-16 text-center text-xs text-[#64748B]">
          <Loader2 className="mx-auto mb-2 h-6 w-6 animate-spin text-[#15803D]" />
          Đang tổng hợp dữ liệu hành vi khách hàng…
        </div>
      ) : data ? (
        <>
          {/* KPI Grid */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              {
                label: "Tổng khách hàng",
                val: String(data.kpis.total_customers),
                sub: `+${data.kpis.new_customers_in_period} mới · ${data.kpis.active_customers} hoạt động`,
                icon: Users,
              },
              {
                label: "Doanh thu thực thu",
                val: formatVnd(data.kpis.total_revenue_vnd),
                sub: `${data.kpis.total_valid_orders} đơn đã thanh toán · Hoàn tiền: ${formatVnd(data.kpis.total_refunded_vnd)}${(data.kpis.cancelled_orders_count ?? 0) > 0 ? ` · ${data.kpis.cancelled_orders_count} đơn hủy (0 ₫)` : ""}`,
                icon: TrendingUp,
              },
              {
                label: "Tỷ lệ khách quay lại",
                val: `${data.kpis.repeat_purchase_rate_pct}%`,
                sub: `${data.kpis.returning_customers} quay lại · Mua 1 lần: ${data.kpis.one_time_buyer_rate_pct}%`,
                icon: Repeat,
              },
              {
                label: "Giá trị đơn trung bình",
                val: formatVnd(data.kpis.aov_vnd),
                sub: `Tần suất: ${data.kpis.avg_purchase_frequency} đơn/người mua`,
                icon: ShoppingCart,
              },
            ].map((card) => {
              const Icon = card.icon;
              return (
                <div key={card.label} className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-medium text-[#64748B]">{card.label}</span>
                    <Icon className="h-4 w-4 text-[#15803D]" />
                  </div>
                  <p className="mt-1.5 text-2xl font-extrabold text-[#0E2419] tabular-nums">{card.val}</p>
                  <p className="mt-1 text-[11px] text-[#475569]">{card.sub}</p>
                </div>
              );
            })}
          </div>

          {/* Discount Utilization Bar */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E3EDE7] bg-[#F7FAF8] px-4 py-3 text-xs">
            <div className="flex items-center gap-2 font-semibold text-[#0E2419]">
              <Tag className="h-4 w-4 text-red-600" />
              Mức giảm giá khách đã sử dụng trong kỳ:
              <span className="font-extrabold text-red-700 tabular-nums">
                {formatVnd(data.charts.discount_summary.total_discount_vnd)}
              </span>
            </div>
            <span className="text-[11px] text-[#475569]">
              Giảm giá trực tiếp: {formatVnd(data.charts.discount_summary.sale_promo_discount_vnd)} · Mã giảm giá:{" "}
              {formatVnd(data.charts.discount_summary.coupon_discount_vnd)} ·{" "}
              {data.charts.discount_summary.discounted_orders_count} đơn có ưu đãi
            </span>
          </div>

          {/* 2x2 Focused Charts (never overcrowded) */}
          <div className="grid gap-4 lg:grid-cols-2">
            <section className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
              <h3 className="mb-3 text-sm font-bold text-[#0E2419]">Khách mới &amp; Đơn quay lại theo kỳ</h3>
              {data.charts.customer_trend.length === 0 ? (
                <p className="py-12 text-center text-xs text-[#64748B]">Chưa có dữ liệu trong khoảng thời gian đã chọn.</p>
              ) : (
                <div className="h-56 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.charts.customer_trend}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="new_customers" name="Khách mới" fill="#15803D" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="returning_orders" name="Đơn quay lại" fill="#0284C7" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </section>

            <section className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
              <h3 className="mb-3 text-sm font-bold text-[#0E2419]">Doanh thu theo chi nhánh</h3>
              {data.charts.revenue_by_branch.length === 0 ? (
                <p className="py-12 text-center text-xs text-[#64748B]">Chưa có đơn hàng đã thanh toán trong kỳ.</p>
              ) : (
                <div className="h-56 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.charts.revenue_by_branch} layout="vertical" margin={{ left: 20 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis type="number" tick={{ fontSize: 11 }} />
                      <YAxis dataKey="location_name" type="category" width={120} tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(val) => formatVnd(Number(val))} />
                      <Bar dataKey="revenue_vnd" name="Doanh thu (VND)" fill="#15803D" radius={[0, 6, 6, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </section>

            <section className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
              <h3 className="mb-3 text-sm font-bold text-[#0E2419]">Phân bố giá trị đơn hàng</h3>
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.charts.order_value_distribution}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="bucket" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="order_count" name="Số đơn" fill="#EA580C" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>

            <section className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
              <h3 className="mb-3 text-sm font-bold text-[#0E2419]">Phân nhóm chi tiêu khách hàng</h3>
              <div className="space-y-2.5 text-xs">
                {data.charts.revenue_by_tier.map((t) => (
                  <div key={t.tier} className="flex items-center justify-between rounded-xl bg-[#F7FAF8] px-3.5 py-2.5">
                    <div>
                      <p className="font-bold text-[#0E2419]">{t.tier}</p>
                      <p className="text-[11px] text-[#64748B]">{t.customers} khách hàng</p>
                    </div>
                    <span className="font-extrabold text-[#15803D] tabular-nums">{formatVnd(t.revenue_vnd)}</span>
                  </div>
                ))}
              </div>
            </section>
          </div>

          {/* 5-Tab Top Customer Rankings */}
          <section className="overflow-hidden rounded-2xl border border-[#E3EDE7] bg-white">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E3EDE7] px-4 py-3">
              <h3 className="flex items-center gap-1.5 text-sm font-bold text-[#0E2419]">
                <Trophy className="h-4 w-4 text-amber-500" /> Bảng xếp hạng Khách hàng
              </h3>
              <div className="flex flex-wrap gap-1">
                {RANK_TABS.map((t) => (
                  <button
                    key={t.key}
                    type="button"
                    onClick={() => setRankTab(t.key)}
                    className={`rounded-full px-3 py-1 text-[11px] font-semibold transition ${
                      rankTab === t.key
                        ? "bg-[#15803D] text-white"
                        : "border border-[#CBD5E1] bg-white text-[#475569] hover:bg-[#F1F5F9]"
                    }`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[700px] text-left text-xs">
                <thead className="bg-[#F7FAF8] text-[#475569]">
                  <tr>
                    <th className="px-4 py-2.5">#</th>
                    <th className="px-3 py-2.5">Khách hàng</th>
                    <th className="px-3 py-2.5">Chi nhánh chính</th>
                    <th className="px-3 py-2.5 text-right">Số đơn</th>
                    <th className="px-3 py-2.5 text-right">Tổng chi tiêu</th>
                    <th className="px-3 py-2.5 text-right">Đơn trung bình</th>
                    <th className="px-4 py-2.5 text-right">Mua gần nhất</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {activeRankings.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-8 text-center text-[#64748B]">
                        Chưa có khách hàng phát sinh đơn thanh toán trong kỳ này.
                      </td>
                    </tr>
                  ) : (
                    activeRankings.map((r, idx) => (
                      <tr key={r.customer_id} className="hover:bg-[#F8FBF9]">
                        <td className="px-4 py-2.5 font-bold text-[#64748B]">#{idx + 1}</td>
                        <td className="px-3 py-2.5">
                          <div className="flex items-center gap-1.5">
                            {r.customer_code ? (
                              <span className="rounded border border-[#B7E4C7] bg-[#E9F7EE] px-1.5 py-0.5 font-mono text-[10px] font-bold text-[#0B5329]">
                                {r.customer_code}
                              </span>
                            ) : null}
                            <p className="font-bold text-[#0E2419]">{r.full_name}</p>
                          </div>
                          <p className="text-[11px] text-[#64748B]">{r.email}</p>
                        </td>
                        <td className="px-3 py-2.5 text-[#334155]">{r.primary_branch_name || "—"}</td>
                        <td className="px-3 py-2.5 text-right font-semibold tabular-nums">{r.order_count}</td>
                        <td className="px-3 py-2.5 text-right font-extrabold text-[#15803D] tabular-nums">
                          {formatVnd(r.total_spent_vnd)}
                        </td>
                        <td className="px-3 py-2.5 text-right tabular-nums">{formatVnd(r.aov_vnd)}</td>
                        <td className="px-4 py-2.5 text-right text-[11px] text-[#64748B]">
                          {formatDateTimeVi(r.last_order_at)}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>

          {/* Top Products & Top Categories */}
          <div className="grid gap-4 lg:grid-cols-2">
            <section className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
              <h3 className="mb-2.5 text-sm font-bold text-[#0E2419]">Sản phẩm được nhiều khách mua nhất</h3>
              {data.charts.top_products.length === 0 ? (
                <p className="py-6 text-center text-xs text-[#64748B]">Chưa có dữ liệu mua hàng trong kỳ.</p>
              ) : (
                <ul className="divide-y divide-[#F1F5F9] text-xs">
                  {data.charts.top_products.map((p) => (
                    <li key={p.sku} className="flex items-center justify-between py-2">
                      <div className="min-w-0 pr-3">
                        <p className="truncate font-semibold text-[#0E2419]">{p.product_name}</p>
                        <p className="text-[11px] text-[#64748B]">
                          {p.unique_buyers} khách mua · Số lượng: {p.quantity_sold}
                        </p>
                      </div>
                      <span className="shrink-0 font-bold text-[#15803D] tabular-nums">{formatVnd(p.revenue_vnd)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
              <h3 className="mb-2.5 text-sm font-bold text-[#0E2419]">Danh mục được nhiều khách mua nhất</h3>
              {data.charts.top_categories.length === 0 ? (
                <p className="py-6 text-center text-xs text-[#64748B]">Chưa có dữ liệu danh mục trong kỳ.</p>
              ) : (
                <ul className="divide-y divide-[#F1F5F9] text-xs">
                  {data.charts.top_categories.map((c) => (
                    <li key={c.category} className="flex items-center justify-between py-2">
                      <div>
                        <p className="font-semibold text-[#0E2419]">{c.category}</p>
                        <p className="text-[11px] text-[#64748B]">
                          {c.unique_buyers} khách mua · Số lượng: {c.quantity_sold}
                        </p>
                      </div>
                      <span className="font-bold text-[#15803D] tabular-nums">{formatVnd(c.revenue_vnd)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </>
      ) : null}
    </div>
  );
}
