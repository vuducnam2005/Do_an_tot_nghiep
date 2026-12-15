"use client";

import { useCallback, useEffect, useState } from "react";
import {
  CreditCard,
  FileText,
  LayoutDashboard,
  MessageSquare,
  Package,
  ShoppingBag,
  Star,
  Store,
  AlertCircle,
  CheckCircle2,
} from "lucide-react";
import { adminFetch, type AdminOverviewData } from "./api";
import { formatVnd } from "./labels";
import { ProductsCmsPanel } from "./products-cms-panel";
import { StoresPanel } from "./stores-panel";
import { OrdersPanel } from "./orders-panel";
import { PaymentsReturnsPanel } from "./payments-returns-panel";
import { CskhReviewsPanel } from "./cskh-reviews-panel";

type TabKey = "overview" | "products" | "stores" | "cms" | "orders" | "payments" | "cskh" | "reviews";

const TABS: { key: TabKey; label: string; icon: typeof LayoutDashboard }[] = [
  { key: "overview", label: "Tổng quan", icon: LayoutDashboard },
  { key: "products", label: "Sản phẩm & Ảnh", icon: Package },
  { key: "stores", label: "Chi nhánh & Niêm yết", icon: Store },
  { key: "cms", label: "Nội dung trang", icon: FileText },
  { key: "orders", label: "Đơn hàng & Giao nhận", icon: ShoppingBag },
  { key: "payments", label: "Thanh toán & Hoàn tiền", icon: CreditCard },
  { key: "cskh", label: "CSKH trực tuyến", icon: MessageSquare },
  { key: "reviews", label: "Đánh giá & Phễu", icon: Star },
];

export function WebsiteAdminWorkspace() {
  const [tab, setTab] = useState<TabKey>("overview");
  const [overview, setOverview] = useState<AdminOverviewData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadOverview = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await adminFetch<AdminOverviewData>("/api/v1/commerce/admin/overview");
      setOverview(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải tổng quan kênh bán trực tuyến.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    adminFetch<AdminOverviewData>("/api/v1/commerce/admin/overview")
      .then((data) => {
        if (!active) return;
        setOverview(data);
        setError(null);
      })
      .catch((e) => {
        if (!active) return;
        setError(e instanceof Error ? e.message : "Không thể tải tổng quan kênh bán trực tuyến.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="space-y-6">
      <nav aria-label="Điều hướng quản lý website" className="flex flex-wrap gap-1.5 rounded-2xl border border-[#E7E5E4] bg-white p-1.5">
        {TABS.map((item) => {
          const Icon = item.icon;
          const active = tab === item.key;
          return (
            <button
              key={item.key}
              type="button"
              onClick={() => setTab(item.key)}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-medium transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0F766E] ${
                active ? "bg-[#0F766E] text-white shadow-xs" : "text-[#44403C] hover:bg-[#F5F5F4]"
              }`}
            >
              <Icon className="h-3.5 w-3.5" aria-hidden="true" />
              {item.label}
            </button>
          );
        })}
      </nav>

      {loading && !overview ? (
        <div className="rounded-2xl border border-[#E7E5E4] bg-white p-12 text-center text-sm text-[#57534E]">
          Đang tải dữ liệu quản lý website…
        </div>
      ) : error && !overview ? (
        <div className="rounded-2xl border border-red-200 bg-red-50 p-6 text-sm text-red-800">
          <p>{error}</p>
          <button
            type="button"
            onClick={() => void loadOverview()}
            className="mt-3 rounded-lg bg-white px-3 py-1.5 text-xs font-medium text-red-900 shadow-xs"
          >
            Thử lại
          </button>
        </div>
      ) : overview ? (
        <>
          {tab === "overview" ? (
            <div className="space-y-6">
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
                  <p className="text-xs text-[#57534E]">Đơn đã đặt</p>
                  <p className="mt-1 text-2xl font-semibold tabular-nums">{overview.kpis.orders_placed_count}</p>
                  <p className="mt-1 text-xs text-[#78716C]">
                    Thực tế: {overview.kpis.live_orders_count} · Thử nghiệm: {overview.kpis.sandbox_orders_count}
                  </p>
                </div>
                <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
                  <p className="text-xs text-[#57534E]">Tiền đã xác nhận thu</p>
                  <p className="mt-1 text-2xl font-semibold tabular-nums text-[#0F766E]">
                    {formatVnd(overview.kpis.paid_collected_vnd)}
                  </p>
                  <p className="mt-1 text-xs text-[#78716C]">
                    Đã quyết toán: {formatVnd(overview.kpis.settled_amount_vnd)}
                  </p>
                </div>
                <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
                  <p className="text-xs text-[#57534E]">Nghĩa vụ hàng chờ giao/nhận</p>
                  <p className="mt-1 text-2xl font-semibold tabular-nums text-amber-700">
                    {formatVnd(overview.kpis.pending_fulfillment_liability_vnd)}
                  </p>
                  <p className="mt-1 text-xs text-[#78716C]">
                    Doanh thu hoàn tất: {formatVnd(overview.kpis.completed_revenue_vnd)}
                  </p>
                </div>
                <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
                  <p className="text-xs text-[#57534E]">Hoàn tiền &amp; Phí cổng</p>
                  <p className="mt-1 text-2xl font-semibold tabular-nums">
                    {formatVnd(overview.kpis.refunded_total_vnd)}
                  </p>
                  <p className="mt-1 text-xs text-[#78716C]">
                    Phí cổng: {formatVnd(overview.kpis.gateway_fees_vnd)} · Ngoại lệ: {overview.kpis.open_exceptions_count}
                  </p>
                </div>
              </div>

              <div className="grid gap-4 lg:grid-cols-2">
                <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
                  <h2 className="text-sm font-semibold">Phương thức thanh toán đang áp dụng</h2>
                  <div className="mt-3 space-y-2 text-xs text-[#57534E]">
                    {(overview.payment_methods?.methods ?? []).map((pm) => (
                      <div key={pm.code} className="flex items-start gap-2">
                        {pm.enabled ? (
                          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                        ) : (
                          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                        )}
                        <div>
                          <p className="font-medium text-[#1C1917]">
                            {pm.label_vi}{" "}
                            <span className="font-normal text-[#78716C]">
                              ({pm.enabled ? "Đang bật" : "Chưa kích hoạt"})
                            </span>
                          </p>
                          {pm.bank_info ? (
                            <p>
                              {pm.bank_info.bank_name} · STK {pm.bank_info.account_number} ·{" "}
                              {pm.bank_info.account_name}
                            </p>
                          ) : null}
                        </div>
                      </div>
                    ))}
                    <div className="border-t border-[#F5F5F4] pt-2">
                      <p>
                        VNPAY kiểm thử:{" "}
                        <strong>{overview.vnpay.sandbox_configured ? "Đã cấu hình" : "Chưa cấu hình"}</strong> ·
                        VNPAY thực tế:{" "}
                        <strong>
                          {overview.vnpay.live_enabled && overview.vnpay.live_configured
                            ? "Đang bật"
                            : "Đang khóa an toàn"}
                        </strong>
                      </p>
                      <p>
                        Khoản chuyển khoản thủ công chỉ được ghi nhận đã thu sau khi nhân viên đối chiếu sao kê ngân hàng.
                      </p>
                    </div>
                  </div>
                </div>

                <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
                  <h2 className="text-sm font-semibold">Vận hành &amp; đồng bộ nền</h2>
                  <dl className="mt-3 space-y-1.5 text-xs text-[#57534E]">
                    <div className="flex justify-between">
                      <dt>Sản phẩm đã mở bán trực tuyến</dt>
                      <dd className="font-semibold text-[#1C1917] tabular-nums">{overview.published_products_count}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>Sự kiện đồng bộ chờ xử lý</dt>
                      <dd className="font-semibold text-[#1C1917] tabular-nums">{overview.outbox.pending_count}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>Sự kiện lỗi cần rà soát</dt>
                      <dd className="font-semibold text-[#1C1917] tabular-nums">{overview.outbox.dead_letter_count}</dd>
                    </div>
                  </dl>
                </div>
              </div>
            </div>
          ) : null}

          {tab === "products" || tab === "cms" ? <ProductsCmsPanel overview={overview} subView={tab} /> : null}
          {tab === "stores" ? <StoresPanel overview={overview} /> : null}
          {tab === "orders" ? <OrdersPanel overview={overview} /> : null}
          {tab === "payments" ? <PaymentsReturnsPanel overview={overview} /> : null}
          {tab === "cskh" || tab === "reviews" ? <CskhReviewsPanel overview={overview} subView={tab} /> : null}
        </>
      ) : null}
    </div>
  );
}
