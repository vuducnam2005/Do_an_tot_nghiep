"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  BarChart3,
  BellRing,
  CheckCircle2,
  CreditCard,
  ExternalLink,
  FileText,
  ImageOff,
  LayoutDashboard,
  Loader2,
  MessageSquare,
  Package,
  Percent,
  Phone,
  Settings,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Store,
  Ticket,
  Users,
  X,
} from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useAdminOrdersRealtime } from "@/components/orders/use-admin-orders-realtime";
import { CountBadge } from "@/components/ui/count-badge";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { adminFetch, type AdminOverviewData } from "./api";
import { resolveSafeStorefrontOrigin } from "./storefront-url";
import { formatVnd, normalizeBankNameVi } from "./labels";
import {
  useAdminCskhRealtime,
  type AdminCskhRealtimeEvent,
} from "./use-admin-cskh-realtime";

function AdminPanelLoadingFallback() {
  return (
    <div className="flex items-center justify-center gap-2 rounded-2xl border border-[#E3EDE7] bg-white p-12 text-sm text-[#64748B]">
      <Loader2 className="h-4 w-4 animate-spin text-[#15803D]" aria-hidden="true" />
      <span>Đang tải phân hệ quản trị…</span>
    </div>
  );
}

const ClosedLoopPanel = dynamic(
  () => import("./closed-loop-panel").then((m) => m.ClosedLoopPanel),
  { loading: AdminPanelLoadingFallback },
);
const CmsPanel = dynamic(() => import("./cms-panel").then((m) => m.CmsPanel), {
  loading: AdminPanelLoadingFallback,
});
const CskhReviewsPanel = dynamic(
  () => import("./cskh-reviews-panel").then((m) => m.CskhReviewsPanel),
  { loading: AdminPanelLoadingFallback },
);
const CustomerAnalyticsPanel = dynamic(
  () => import("./customer-analytics-panel").then((m) => m.CustomerAnalyticsPanel),
  { loading: AdminPanelLoadingFallback },
);
const CustomersPanel = dynamic(() => import("./customers-panel").then((m) => m.CustomersPanel), {
  loading: AdminPanelLoadingFallback,
});
const MediaAuditPanel = dynamic(
  () => import("./media-audit-panel").then((m) => m.MediaAuditPanel),
  { loading: AdminPanelLoadingFallback },
);
const OrdersPanel = dynamic(() => import("./orders-panel").then((m) => m.OrdersPanel), {
  loading: AdminPanelLoadingFallback,
});
const PaymentsReturnsPanel = dynamic(
  () => import("./payments-returns-panel").then((m) => m.PaymentsReturnsPanel),
  { loading: AdminPanelLoadingFallback },
);
const ProductsPanel = dynamic(() => import("./products-panel").then((m) => m.ProductsPanel), {
  loading: AdminPanelLoadingFallback,
});
const PromotionsPanel = dynamic(
  () => import("./promotions-panel").then((m) => m.PromotionsPanel),
  { loading: AdminPanelLoadingFallback },
);
const VouchersPanel = dynamic(
  () => import("./vouchers-panel").then((m) => m.VouchersPanel),
  { loading: AdminPanelLoadingFallback },
);
const RecommendationsPanel = dynamic(
  () => import("./recommendations-panel").then((m) => m.RecommendationsPanel),
  { loading: AdminPanelLoadingFallback },
);
const StoresPanel = dynamic(() => import("./stores-panel").then((m) => m.StoresPanel), {
  loading: AdminPanelLoadingFallback,
});

type SectionKey =
  | "overview"
  | "products"
  | "promotions"
  | "vouchers"
  | "recommendations"
  | "closed_loop"
  | "orders"
  | "customers"
  | "customer_analytics"
  | "stores"
  | "payments"
  | "cms"
  | "cskh"
  | "media"
  | "config";

const SECTIONS: { key: SectionKey; label: string; icon: typeof LayoutDashboard }[] = [
  { key: "overview", label: "Tổng quan trang bán hàng", icon: LayoutDashboard },
  { key: "products", label: "Sản phẩm & Danh mục", icon: Package },
  { key: "promotions", label: "Khuyến mãi", icon: Percent },
  { key: "vouchers", label: "Phát hành Voucher", icon: Ticket },
  { key: "recommendations", label: "Gợi ý mua kèm", icon: Sparkles },
  { key: "closed_loop", label: "Nhu cầu & Xả lô cận hạn", icon: BellRing },
  { key: "orders", label: "Đơn hàng & Giao nhận", icon: ShoppingBag },
  { key: "customers", label: "Khách hàng", icon: Users },
  { key: "customer_analytics", label: "Phân tích khách hàng", icon: BarChart3 },
  { key: "stores", label: "Chi nhánh & Niêm yết", icon: Store },
  { key: "payments", label: "Thanh toán & Đối soát", icon: CreditCard },
  { key: "cms", label: "Nội dung trang bán hàng", icon: FileText },
  { key: "cskh", label: "Đánh giá & CSKH", icon: MessageSquare },
  { key: "media", label: "Ảnh & Kiểm tra dữ liệu", icon: ImageOff },
  { key: "config", label: "Cấu hình & Quyền", icon: Settings },
];

interface CskhToastBanner {
  id: number;
  conversationId: string;
  customerName: string;
  contactPhone: string | null;
  subject: string;
}

export function WebsiteAdminWorkspace() {
  const params = useSearchParams();
  const linkedOrderId = params.get("order_id")?.trim() || undefined;
  const linkedTicketId = params.get("ticket_id")?.trim() || undefined;
  const linkedSection = SECTIONS.find((s) => s.key === params.get("section"))?.key;
  const [section, setSection] = useState<SectionKey>(
    linkedTicketId ? "cskh" : linkedOrderId ? "orders" : (linkedSection ?? "overview"),
  );
  const [cskhTab, setCskhTab] = useState<"cskh" | "reviews">("cskh");
  const [activeOrderId, setActiveOrderId] = useState<string | undefined>(linkedOrderId);
  const [activeTicketId, setActiveTicketId] = useState<string | undefined>(linkedTicketId);
  const [jumpQuery, setJumpQuery] = useState("");
  const [overview, setOverview] = useState<AdminOverviewData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [cskhStreamTick, setCskhStreamTick] = useState(0);
  const [cskhToast, setCskhToast] = useState<CskhToastBanner | null>(null);
  const [showFullBankAccount, setShowFullBankAccount] = useState(false);
  const cskhRefreshDebounceRef = useRef<number | null>(null);
  const cskhToastTimerRef = useRef<number | null>(null);

  const loadOverview = useCallback(async (silent = false) => {
    if (!silent) {
      setLoading(true);
    }
    setError(null);
    try {
      const data = await adminFetch<AdminOverviewData>("/api/v1/commerce/admin/overview");
      setOverview(data);
    } catch (e) {
      if (!silent) {
        setError(e instanceof Error ? e.message : "Không thể tải tổng quan kênh bán trực tuyến.");
      }
    } finally {
      if (!silent) {
        setLoading(false);
      }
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

  useEffect(() => {
    return () => {
      if (cskhRefreshDebounceRef.current !== null) {
        window.clearTimeout(cskhRefreshDebounceRef.current);
      }
      if (cskhToastTimerRef.current !== null) {
        window.clearTimeout(cskhToastTimerRef.current);
      }
    };
  }, []);

  const overviewReady = overview !== null;

  useAdminOrdersRealtime({
    enabled: overviewReady,
    onOrderUpdate: useCallback(() => {
      void loadOverview(true);
    }, [loadOverview]),
  });

  useRealtimeDomains(
    [
      "sales",
      "commerce_orders",
      "inventory",
      "products_pricing",
      "purchasing_finance",
      "promotions_vouchers",
      "customers_reviews",
      "decisions_alerts",
      "cskh",
      "org_ops",
      "cms_storefront",
    ],
    useCallback(() => {
      if (!overviewReady) return;
      void loadOverview(true);
    }, [loadOverview, overviewReady]),
  );

  const handleCskhRealtimeEvent = useCallback(
    (ev: AdminCskhRealtimeEvent) => {
      if (cskhRefreshDebounceRef.current !== null) {
        window.clearTimeout(cskhRefreshDebounceRef.current);
      }
      cskhRefreshDebounceRef.current = window.setTimeout(() => {
        cskhRefreshDebounceRef.current = null;
        void loadOverview(true);
        setCskhStreamTick((v) => v + 1);
      }, 240);

      const isCustomerIncoming =
        ev.eventType === "ticket_created" ||
        (ev.eventType === "message_created" && ev.payload.sender_type === "CUSTOMER");
      if (isCustomerIncoming && ev.payload.conversation_id) {
        const customerName = ev.payload.customer_display_name?.trim() || "Khách hàng";
        const contactPhone = ev.payload.contact_phone?.trim() || null;
        const subject = ev.payload.subject?.trim() || "Yêu cầu hỗ trợ mới";
        setCskhToast({
          id: Date.now(),
          conversationId: ev.payload.conversation_id,
          customerName,
          contactPhone,
          subject,
        });
        if (cskhToastTimerRef.current !== null) {
          window.clearTimeout(cskhToastTimerRef.current);
        }
        cskhToastTimerRef.current = window.setTimeout(() => {
          cskhToastTimerRef.current = null;
          setCskhToast(null);
        }, 6_000);
      }
    },
    [loadOverview],
  );

  useAdminCskhRealtime({
    enabled: overviewReady,
    initialCursorId: overview?.catalog_health?.latest_cskh_event_id,
    onEvent: handleCskhRealtimeEvent,
  });

  const health = overview?.catalog_health;
  const cskhUnreadCount = health?.cskh_unread_messages_count ?? 0;
  const pendingTransferReviews =
    health?.pending_bank_transfer_reviews_count ?? health?.pending_bank_transfers_count ?? 0;
  const pendingOrdersCount = health?.pending_orders_count ?? 0;
  const missingImageCount = health?.missing_image_published_count ?? 0;

  const getSectionBadgeMeta = (
    key: SectionKey,
  ): { count: number; label: string; tone: "danger" | "warning" } | null => {
    if (key === "cskh" && cskhUnreadCount > 0) {
      return { count: cskhUnreadCount, label: "tin nhắn CSKH chưa đọc", tone: "danger" };
    }
    const unclearRefunds = overview?.kpis.unclear_refunds_count ?? 0;
    if (key === "payments" && pendingTransferReviews + unclearRefunds > 0) {
      return {
        count: pendingTransferReviews + unclearRefunds,
        label: "khoản thu hoặc hoàn tiền cần kiểm tra",
        tone: "danger",
      };
    }
    if (key === "orders" && pendingOrdersCount > 0) {
      return { count: pendingOrdersCount, label: "đơn hàng chờ xử lý", tone: "danger" };
    }
    if (key === "media" && missingImageCount > 0) {
      return { count: missingImageCount, label: "sản phẩm thiếu ảnh", tone: "warning" };
    }
    return null;
  };
  const safeStorefrontUrl = resolveSafeStorefrontOrigin(
    overview?.storefront_app_origin,
  );

  return (
    <div className="flex flex-col gap-5 lg:flex-row lg:items-start">
      {cskhToast ? (
        <div
          role="status"
          aria-live="polite"
          data-testid="wa-cskh-realtime-toast"
          className="fixed top-4 right-4 z-[60] w-[calc(100vw-2rem)] max-w-md rounded-2xl border border-[#86EFAC] bg-white p-4 shadow-xl ring-1 ring-[#15803D]/15"
        >
          <div className="flex items-start gap-3">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#15803D] text-white">
              <MessageSquare className="h-5 w-5" aria-hidden="true" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-xs font-bold text-[#0B5329]">
                Khách hàng {cskhToast.customerName}
                {cskhToast.contactPhone ? ` (${cskhToast.contactPhone})` : ""} vừa gửi phản hồi hỗ trợ mới
              </p>
              <p className="mt-0.5 truncate text-xs text-[#475569]">
                {cskhToast.subject}
              </p>
              <div className="mt-2.5 flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setActiveTicketId(cskhToast.conversationId);
                    setSection("cskh");
                    setCskhTab("cskh");
                    setCskhToast(null);
                  }}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#15803D] px-3 py-1.5 text-xs font-bold text-white transition hover:bg-[#0B5329]"
                >
                  <Phone className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Xem &amp; Liên hệ ngay</span>
                </button>
                <button
                  type="button"
                  onClick={() => setCskhToast(null)}
                  className="cursor-pointer rounded-lg px-2 py-1 text-xs font-medium text-[#64748B] hover:bg-[#F1F5F9]"
                >
                  Để sau
                </button>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setCskhToast(null)}
              aria-label="Đóng thông báo"
              className="shrink-0 cursor-pointer rounded-lg p-1 text-[#64748B] hover:bg-[#F1F5F9]"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      ) : null}

      {/* Mobile & Portrait-iPad quick ops rail + full section selector */}
      <div className="space-y-2 lg:hidden">
        <div
          role="navigation"
          aria-label="Lối tắt nghiệp vụ trang bán hàng"
          data-testid="wa-mobile-quick-rail"
          className="no-scrollbar flex items-center gap-1.5 overflow-x-auto pb-0.5"
        >
          {(
            [
              ["overview", "Tổng quan", LayoutDashboard],
              ["orders", "Đơn hàng", ShoppingBag],
              ["payments", "Đối soát", CreditCard],
              ["cskh", "CSKH", MessageSquare],
              ["vouchers", "Voucher", Ticket],
              ["products", "Sản phẩm", Package],
              ["promotions", "Khuyến mãi", Percent],
            ] as const
          ).map(([key, shortLabel, Icon]) => {
            const active = section === key;
            const badgeMeta = getSectionBadgeMeta(key);
            return (
              <button
                key={key}
                type="button"
                onClick={() => setSection(key)}
                className={`inline-flex min-h-[38px] shrink-0 items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-bold whitespace-nowrap transition ${
                  active
                    ? "border-[#15803D] bg-[#15803D] text-white shadow-2xs"
                    : "border-[#DCECE2] bg-white text-[#1E3A2B] hover:border-[#15803D]/50"
                }`}
              >
                <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{shortLabel}</span>
                {badgeMeta ? (
                  <CountBadge
                    count={badgeMeta.count}
                    label={badgeMeta.label}
                    tone={badgeMeta.tone}
                    size="xs"
                  />
                ) : null}
              </button>
            );
          })}
        </div>

        <div>
          <label className="sr-only" htmlFor="wa-section-select">
            Chọn khu vực quản trị
          </label>
          <select
            id="wa-section-select"
            value={section}
            onChange={(e) => setSection(e.target.value as SectionKey)}
            className="h-10 w-full rounded-xl border border-[#CBD5E1] bg-white px-3 text-base font-semibold text-[#0E2419] focus:border-[#15803D] focus:outline-none sm:text-sm"
          >
            {SECTIONS.map((s) => {
              const meta = getSectionBadgeMeta(s.key);
              const suffix = meta ? ` (${meta.count > 99 ? "99+" : meta.count})` : "";
              return (
                <option key={s.key} value={s.key}>
                  {s.label}
                  {suffix}
                </option>
              );
            })}
          </select>
        </div>
      </div>

      {/* Desktop 240px white navigation rail */}
      <aside className="hidden w-60 shrink-0 rounded-2xl border border-[#E3EDE7] bg-white p-2.5 lg:sticky lg:top-[82px] lg:block">
        <nav aria-label="Điều hướng quản trị trang bán hàng" className="space-y-1">
          {SECTIONS.map((item) => {
            const Icon = item.icon;
            const active = section === item.key;
            const badgeMeta = getSectionBadgeMeta(item.key);
            return (
              <button
                key={item.key}
                type="button"
                data-testid={`wa-nav-${item.key}`}
                onClick={() => setSection(item.key)}
                className={`flex w-full cursor-pointer items-center justify-between gap-1.5 rounded-xl px-2.5 py-2 text-left text-xs font-semibold outline-none transition focus-visible:ring-2 focus-visible:ring-[#15803D] ${
                  active
                    ? "bg-[#15803D] text-white shadow-xs"
                    : "text-[#334155] hover:bg-[#F1F5F9] hover:text-[#0E2419]"
                }`}
              >
                <span className="flex min-w-0 items-center gap-2">
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span className="truncate whitespace-nowrap">{item.label}</span>
                </span>
                {badgeMeta ? (
                  <CountBadge
                    count={badgeMeta.count}
                    label={badgeMeta.label}
                    tone={badgeMeta.tone}
                    size="sm"
                    testId={`wa-nav-badge-${item.key}`}
                  />
                ) : null}
              </button>
            );
          })}
        </nav>

        {safeStorefrontUrl ? (
          <div className="mt-3 border-t border-[#E3EDE7] pt-3">
            <a
              href={safeStorefrontUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="flex w-full items-center justify-center gap-1.5 rounded-xl border border-[#15803D]/30 bg-[#E9F7EE] px-3 py-2 text-xs font-semibold text-[#15803D] transition hover:bg-[#15803D] hover:text-white"
            >
              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
              Mở cửa hàng
            </a>
          </div>
        ) : null}
      </aside>

      {/* Main content area */}
      <div className="min-w-0 flex-1">
        {loading && !overview ? (
          <div className="rounded-2xl border border-[#E3EDE7] bg-white p-12 text-center text-sm text-[#64748B]">
            Đang tải dữ liệu quản trị trang bán hàng…
          </div>
        ) : error && !overview ? (
          <div className="rounded-2xl border border-[#FECACA] bg-[#FEF2F2] p-6 text-sm text-[#B91C1C]">
            <p>{error}</p>
            <button
              type="button"
              onClick={() => void loadOverview()}
              className="mt-3 rounded-lg bg-white px-3 py-1.5 text-xs font-semibold text-[#991B1B]"
            >
              Thử lại
            </button>
          </div>
        ) : overview ? (
          <>
            {section === "overview" ? (
              <div className="space-y-4 sm:space-y-5">
                <div className="grid grid-cols-2 gap-2.5 sm:gap-3.5 xl:grid-cols-4">
                  <div className="rounded-2xl border border-[#E3EDE7] bg-white p-3.5 sm:p-5">
                    <p className="text-[11px] font-medium text-[#64748B] sm:text-xs">Sản phẩm đang mở bán</p>
                    <p className="mt-1 text-xl font-bold tabular-nums text-[#15803D] sm:text-2xl">
                      {health?.published_products_count ?? overview.published_products_count}
                      <span className="ml-1 text-xs font-normal text-[#64748B] sm:text-sm">
                        / {health?.total_active_products ?? "—"}
                      </span>
                    </p>
                    <p className="mt-1 text-[11px] text-[#64748B] sm:text-xs">
                      {health?.categories_count ?? 0} danh mục đang hiển thị
                    </p>
                  </div>

                  <div className="rounded-2xl border border-[#E3EDE7] bg-white p-3.5 sm:p-5">
                    <p className="text-[11px] font-medium text-[#64748B] sm:text-xs">Cảnh báo thiếu ảnh</p>
                    <p
                      className={`mt-1 text-xl font-bold tabular-nums sm:text-2xl ${
                        (health?.missing_image_published_count ?? 0) > 0
                          ? "text-[#B91C1C]"
                          : "text-[#047857]"
                      }`}
                    >
                      {health?.missing_image_published_count ?? 0}
                    </p>
                    <button
                      type="button"
                      onClick={() => setSection("media")}
                      className="mt-1 text-xs font-semibold text-[#15803D] hover:underline"
                    >
                      Mở kiểm tra ảnh →
                    </button>
                  </div>

                  <div className="col-span-2 rounded-2xl border border-[#E3EDE7] bg-white p-3.5 sm:col-span-1 sm:p-5">
                    <p className="text-[11px] font-medium text-[#64748B] sm:text-xs">Chuyển khoản chờ đối soát</p>
                    <p
                      className={`mt-1 text-xl font-bold tabular-nums sm:text-2xl ${
                        (health?.pending_bank_transfers_count ?? 0) > 0
                          ? "text-[#B45309]"
                          : "text-[#0E2419]"
                      }`}
                    >
                      {health?.pending_bank_transfers_count ?? 0}
                    </p>
                    <button
                      type="button"
                      onClick={() => setSection("payments")}
                      className="mt-1 text-xs font-semibold text-[#15803D] hover:underline"
                    >
                      Mở hàng chờ xác minh →
                    </button>
                  </div>

                  <div className="col-span-2 rounded-2xl border border-[#E3EDE7] bg-white p-3.5 sm:col-span-1 sm:p-5">
                    <p className="text-[11px] font-medium text-[#64748B] sm:text-xs">Tiền đã xác nhận thu</p>
                    <p className="mt-1 text-xl font-bold tabular-nums text-[#0E2419] sm:text-2xl">
                      {formatVnd(overview.kpis.net_collected_vnd ?? overview.kpis.paid_collected_vnd)}
                    </p>
                    <p className="mt-1 text-xs text-[#64748B]">
                      {overview.kpis.orders_paid_count ?? 0} đơn đã thanh toán
                      {(overview.kpis.orders_unpaid_pending_count ?? 0) > 0
                        ? ` · ${overview.kpis.orders_unpaid_pending_count} chờ thanh toán`
                        : ""}
                      {(overview.kpis.orders_cancelled_count ?? 0) > 0
                        ? ` · ${overview.kpis.orders_cancelled_count} đã hủy`
                        : ""}
                    </p>
                  </div>
                </div>

                <div className="grid gap-4 lg:grid-cols-2">
                  <div className="rounded-2xl border border-[#E3EDE7] bg-white p-5">
                    <h2 className="text-sm font-bold text-[#0E2419]">Chỉ số đơn &amp; nghĩa vụ hàng</h2>
                    <dl className="mt-3 space-y-2 text-xs text-[#475569]">
                      <div className="flex justify-between">
                        <dt>Đơn đã thu / Chờ xử lý</dt>
                        <dd className="font-semibold whitespace-nowrap tabular-nums text-[#0E2419]">
                          {overview.kpis.orders_paid_count ?? 0} / {overview.kpis.orders_unpaid_pending_count ?? 0}
                        </dd>
                      </div>
                      <div className="flex justify-between">
                        <dt>Nghĩa vụ hàng chờ giao/nhận</dt>
                        <dd className="font-semibold whitespace-nowrap tabular-nums text-[#B45309]">
                          {formatVnd(overview.kpis.pending_fulfillment_liability_vnd)}
                        </dd>
                      </div>
                      <div className="flex justify-between">
                        <dt>Doanh thu hoàn tất</dt>
                        <dd className="font-semibold whitespace-nowrap tabular-nums text-[#047857]">
                          {formatVnd(overview.kpis.completed_revenue_vnd)}
                        </dd>
                      </div>
                      <div className="flex justify-between">
                        <dt>Tổng hoàn tiền / Ngoại lệ mở</dt>
                        <dd className="font-semibold whitespace-nowrap tabular-nums text-[#0E2419]">
                          {formatVnd(overview.kpis.refunded_total_vnd)} · {overview.kpis.open_exceptions_count}
                        </dd>
                      </div>
                    </dl>
                  </div>

                  <div className="rounded-2xl border border-[#E3EDE7] bg-white p-5">
                    <div className="flex items-center justify-between gap-2">
                      <h2 className="text-sm font-bold text-[#0E2419]">Trạng thái thanh toán &amp; đồng bộ</h2>
                      <button
                        type="button"
                        onClick={() => setShowFullBankAccount((prev) => !prev)}
                        className="text-[11px] font-semibold text-[#15803D] hover:underline"
                      >
                        {showFullBankAccount ? "Ẩn STK" : "Hiện STK"}
                      </button>
                    </div>
                    <div className="mt-3 space-y-2 text-xs text-[#475569]">
                      {(overview.payment_methods?.methods ?? []).map((pm) => {
                        const acc = pm.bank_info?.account_number ?? "";
                        const maskedAcc =
                          showFullBankAccount || acc.length <= 6
                            ? acc
                            : `${acc.slice(0, 4)}****${acc.slice(-4)}`;
                        return (
                          <div key={pm.code} className="flex items-start gap-2">
                            {pm.enabled ? (
                              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#047857]" aria-hidden="true" />
                            ) : (
                              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#B45309]" aria-hidden="true" />
                            )}
                            <div>
                              <p className="font-semibold text-[#0E2419]">
                                {pm.label_vi}{" "}
                                <span className="font-normal text-[#64748B]">
                                  ({pm.enabled ? "Đang bật" : "Chưa bật"})
                                </span>
                              </p>
                              {pm.bank_info ? (
                                <p className="text-[11px] text-[#64748B]">
                                  {normalizeBankNameVi(pm.bank_info.bank_name)} · STK {maskedAcc} ·{" "}
                                  {pm.bank_info.account_name}
                                </p>
                              ) : null}
                            </div>
                          </div>
                        );
                      })}
                      <p className="border-t border-[#F1F5F9] pt-2 text-[11px] text-[#64748B]">
                        Sự kiện đồng bộ chờ xử lý: <strong>{overview.outbox.pending_count}</strong> · Lỗi cần rà soát:{" "}
                        <strong>{overview.outbox.dead_letter_count}</strong>
                      </p>
                    </div>
                  </div>
                </div>
              </div>
            ) : null}

            {section === "products" ? (
              <ProductsPanel
                key={jumpQuery}
                overview={overview}
                initialQuery={jumpQuery}
                onOverviewRefresh={() => void loadOverview()}
              />
            ) : null}

            {section === "promotions" ? (
              <PromotionsPanel
                overview={overview}
                onOverviewRefresh={() => void loadOverview(true)}
                onOpenVouchers={() => setSection("vouchers")}
              />
            ) : null}

            {section === "vouchers" ? (
              <VouchersPanel
                overview={overview}
                onOverviewRefresh={() => void loadOverview(true)}
                onOpenPromotions={() => setSection("promotions")}
              />
            ) : null}

            {section === "recommendations" ? (
              <RecommendationsPanel overview={overview} />
            ) : null}

            {section === "customers" ? <CustomersPanel overview={overview} /> : null}
            {section === "closed_loop" ? <ClosedLoopPanel overview={overview} /> : null}
            {section === "customer_analytics" ? <CustomerAnalyticsPanel overview={overview} /> : null}

            {section === "media" ? (
              <MediaAuditPanel
                overview={overview}
                onJumpToProduct={(sku) => {
                  setJumpQuery(sku);
                  setSection("products");
                }}
              />
            ) : null}

            {section === "stores" ? <StoresPanel overview={overview} /> : null}
            {section === "orders" ? (
              <OrdersPanel
                key={activeOrderId ?? "orders-default"}
                overview={overview}
                initialOrderId={activeOrderId}
              />
            ) : null}
            {section === "payments" ? <PaymentsReturnsPanel overview={overview} /> : null}
            {section === "cms" ? <CmsPanel overview={overview} /> : null}

            {section === "cskh" ? (
              <div className="space-y-4">
                <div className="inline-flex rounded-xl border border-[#CBD5E1] bg-white p-1 text-xs font-semibold">
                  <button
                    type="button"
                    data-testid="wa-subtab-cskh"
                    onClick={() => setCskhTab("cskh")}
                    className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3.5 py-1.5 transition ${
                      cskhTab === "cskh" ? "bg-[#15803D] text-white" : "text-[#475569]"
                    }`}
                  >
                    <span>Hội thoại CSKH</span>
                    {cskhUnreadCount > 0 ? (
                      <CountBadge
                        count={cskhUnreadCount}
                        label="tin nhắn CSKH chưa đọc"
                        tone="danger"
                        size="xs"
                        testId="wa-subtab-cskh-badge"
                      />
                    ) : null}
                  </button>
                  <button
                    type="button"
                    data-testid="wa-subtab-reviews"
                    onClick={() => setCskhTab("reviews")}
                    className={`cursor-pointer rounded-lg px-3.5 py-1.5 transition ${
                      cskhTab === "reviews" ? "bg-[#15803D] text-white" : "text-[#475569]"
                    }`}
                  >
                    Đánh giá &amp; Phễu chuyển đổi
                  </button>
                </div>
                <CskhReviewsPanel
                  overview={overview}
                  subView={cskhTab}
                  streamTick={cskhStreamTick}
                  initialTicketId={activeTicketId}
                  onUnreadChanged={() => void loadOverview(true)}
                  onJumpToOrder={(oid) => {
                    setActiveOrderId(oid);
                    setSection("orders");
                  }}
                />
              </div>
            ) : null}

            {section === "config" ? (
              <div className="grid gap-4 lg:grid-cols-2">
                <section className="space-y-3 rounded-2xl border border-[#E3EDE7] bg-white p-5 text-xs">
                  <h2 className="flex items-center gap-1.5 text-sm font-bold text-[#0E2419]">
                    <ShieldCheck className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
                    Phạm vi &amp; quyền thao tác hiện tại
                  </h2>
                  <p className="text-[#475569]">
                    Phạm vi dữ liệu:{" "}
                    <strong className="text-[#0E2419]">
                      {overview.scope.has_all_access
                        ? "Toàn chuỗi cửa hàng"
                        : `${overview.scope.allowed_location_ids.length} chi nhánh được giao`}
                    </strong>
                  </p>
                  <ul className="grid gap-2 sm:grid-cols-2">
                    {[
                      ["Quản lý toàn chuỗi & xuất bản sản phẩm", overview.capabilities.can_manage_chain],
                      ["Cấu hình chi nhánh phụ trách", overview.capabilities.can_manage_branch],
                      ["Xử lý giao nhận & mã nhận hàng", overview.capabilities.can_fulfill_orders],
                      ["Đối soát chuyển khoản & thanh toán", overview.capabilities.can_reconcile],
                      ["Duyệt hoàn tiền", overview.capabilities.can_approve_refund],
                      ["Quản lý toàn bộ hội thoại CSKH", overview.capabilities.can_cskh_manage_all],
                    ].map(([label, ok]) => (
                      <li
                        key={String(label)}
                        className={`flex items-center gap-2 rounded-xl border px-3 py-2 font-medium ${
                          ok
                            ? "border-[#B7E4C7] bg-[#E9F7EE] text-[#15803D]"
                            : "border-[#E3EDE7] bg-[#F7FAF8] text-[#64748B]"
                        }`}
                      >
                        {ok ? (
                          <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        ) : (
                          <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        )}
                        {label}
                      </li>
                    ))}
                  </ul>
                </section>

                <section className="space-y-3 rounded-2xl border border-[#E3EDE7] bg-white p-5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="text-sm font-bold text-[#0E2419]">Phương thức thanh toán (chỉ xem)</h2>
                    <button
                      type="button"
                      onClick={() => setShowFullBankAccount((prev) => !prev)}
                      className="text-[11px] font-semibold text-[#15803D] hover:underline"
                    >
                      {showFullBankAccount ? "Ẩn STK" : "Hiện STK"}
                    </button>
                  </div>
                  <p className="text-[#64748B]">
                    Tài khoản ngân hàng và mã QR được khóa bảo vệ ở tầng máy chủ.
                  </p>
                  <div className="space-y-2">
                    {(overview.payment_methods?.methods ?? []).map((pm) => {
                      const acc = pm.bank_info?.account_number ?? "";
                      const maskedAcc =
                        showFullBankAccount || acc.length <= 6
                          ? acc
                          : `${acc.slice(0, 4)}****${acc.slice(-4)}`;
                      return (
                        <div key={pm.code} className="rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] p-3">
                          <p className="font-semibold text-[#0E2419]">
                            {pm.label_vi} — {pm.enabled ? "Đang bật" : "Chưa bật"}
                          </p>
                          <p className="mt-0.5 text-[#475569]">{pm.description_vi}</p>
                          {pm.bank_info ? (
                            <p className="mt-1 font-mono text-[11px] text-[#15803D]">
                              {pm.bank_info.bank_short_name} · STK {maskedAcc} ·{" "}
                              {pm.bank_info.account_name}
                            </p>
                          ) : null}
                        </div>
                      );
                    })}
                  </div>
                  <p className="text-[11px] text-[#64748B]">
                    Cổng VNPAY đối soát: <strong>{overview.vnpay.sandbox_configured ? "Đã cấu hình" : "Chưa cấu hình"}</strong>{" "}
                    · Cổng thanh toán trực tuyến:{" "}
                    <strong>
                      {overview.vnpay.live_enabled && overview.vnpay.live_configured
                        ? "Đang bật"
                        : "Đang khóa an toàn"}
                    </strong>
                  </p>
                </section>
              </div>
            ) : null}
          </>
        ) : null}
      </div>
    </div>
  );
}
