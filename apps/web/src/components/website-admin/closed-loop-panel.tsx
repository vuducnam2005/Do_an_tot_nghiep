"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  Bell,
  CalendarClock,
  CheckCircle2,
  Loader2,
  PackageSearch,
  RefreshCw,
  SearchX,
  Sparkles,
  Tag,
  XCircle,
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
import { formatVnd } from "./labels";

export interface BackInStockSignalItem {
  product_id: string;
  sku: string;
  product_name: string;
  category_name: string | null;
  location_id: string;
  location_code: string;
  location_name: string;
  waiting_customers: number;
  branch_available_qty: number;
  donor_location_id: string | null;
  donor_location_name: string | null;
  donor_available_qty: number;
  recommended_action: "TRANSFER" | "RESTOCK_PO";
  action_summary_vi: string;
  action_href: string;
  latest_request_at: string | null;
}

export interface SearchMissSignalItem {
  query_normalized: string;
  query_display: string;
  miss_count: number;
  last_seen_date: string | null;
}

export interface FunnelTouchpointItem {
  stage: string;
  label_vi: string;
  events: number;
}

export interface DemandSignalsResponse {
  window_days: number;
  back_in_stock_signals: BackInStockSignalItem[];
  search_miss_signals: SearchMissSignalItem[];
  funnel_touchpoints: FunnelTouchpointItem[];
  summary: {
    total_waiting_alerts: number;
    distinct_oos_products: number;
    total_search_misses: number;
    distinct_missed_queries: number;
    proposed_expiry_offers: number;
    active_expiry_offers: number;
    expiry_estimated_salvage_vnd: number;
    online_orders_window: number;
    online_revenue_window_vnd: number;
  };
}

export interface ExpiryMarkdownOfferItem {
  offer_id: string;
  status: "PROPOSED" | "APPROVED" | "ACTIVE" | "ENDED";
  product_id: string;
  sku: string;
  product_name: string;
  location_id: string;
  location_code: string;
  location_name: string;
  lot_id: string | null;
  lot_code: string;
  expiry_date: string;
  expiry_date_display: string;
  days_until_expiry: number;
  remaining_qty: number;
  discount_pct: number;
  original_price_vnd: number;
  markdown_price_vnd: number;
  estimated_salvage_vnd: number;
  campaign_id: string | null;
  campaign_code: string | null;
  campaign_status: string | null;
  note_vi: string | null;
  approved_at: string | null;
  created_at: string;
}

export interface ExpiryMarkdownListResponse {
  items: ExpiryMarkdownOfferItem[];
  summary: {
    proposed_count: number;
    active_count: number;
    eligible_unproposed_lots: number;
    total_estimated_salvage_vnd: number;
  };
}

const OFFER_STATUS_VI: Record<ExpiryMarkdownOfferItem["status"], { label: string; cls: string }> = {
  PROPOSED: {
    label: "Chờ duyệt xuất bản",
    cls: "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]",
  },
  APPROVED: {
    label: "Đã duyệt",
    cls: "border-[#BFDBFE] bg-[#EFF6FF] text-[#1D4ED8]",
  },
  ACTIVE: {
    label: "Đang mở bán xả lô",
    cls: "border-[#86EFAC] bg-[#ECFDF5] text-[#15803D]",
  },
  ENDED: {
    label: "Đã kết thúc",
    cls: "border-[#CBD5E1] bg-[#F8FAFC] text-[#64748B]",
  },
};

export function ClosedLoopPanel({ overview }: { overview: AdminOverviewData }) {
  const [days, setDays] = useState(30);
  const [refreshTick, setRefreshTick] = useState(0);
  const [signals, setSignals] = useState<DemandSignalsResponse | null>(null);
  const [expiryData, setExpiryData] = useState<ExpiryMarkdownListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [bannerMsg, setBannerMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const canApprove = Boolean(overview.capabilities?.can_manage_chain);
  const canPropose = Boolean(
    overview.capabilities?.can_manage_chain || overview.capabilities?.can_manage_branch,
  );

  const triggerReload = useCallback((options?: { silent?: boolean } | unknown) => {
    const silent = Boolean(
      options &&
        typeof options === "object" &&
        "silent" in options &&
        (options as { silent?: boolean }).silent === true,
    );
    if (!silent) {
      setLoading(true);
      setError(null);
    }
    setRefreshTick((t) => t + 1);
  }, []);

  useRealtimeDomains(
    [
      "customers_reviews",
      "inventory",
      "promotions_vouchers",
      "decisions_alerts",
      "products_pricing",
      "commerce_orders",
    ],
    useCallback(() => {
      if (busyAction) return;
      triggerReload({ silent: true });
    }, [busyAction, triggerReload]),
  );

  useEffect(() => {
    let active = true;
    Promise.all([
      adminFetch<DemandSignalsResponse>(`/api/v1/commerce/admin/demand-signals?days=${days}`),
      adminFetch<ExpiryMarkdownListResponse>("/api/v1/commerce/admin/expiry-markdowns"),
    ])
      .then(([sigRes, expRes]) => {
        if (!active) return;
        setSignals(sigRes);
        setExpiryData(expRes);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof Error
            ? err.message
            : "Không thể tải dữ liệu tín hiệu nhu cầu và xả lô cận hạn.",
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [days, refreshTick]);

  const handleScanPropose = async () => {
    setBusyAction("propose");
    setBannerMsg(null);
    try {
      const res = await adminFetch<{ created_count: number; skipped_existing_count: number }>(
        "/api/v1/commerce/admin/expiry-markdowns/propose",
        {
          method: "POST",
          body: JSON.stringify({ max_days_to_expiry: 30 }),
        },
      );
      setBannerMsg({
        tone: "success",
        text:
          res.created_count > 0
            ? `Đã tạo ${res.created_count} đề xuất xả lô cận hạn mới.`
            : "Hiện không có lô hàng cận hạn mới nào cần tạo đề xuất thêm.",
      });
      triggerReload();
    } catch (err) {
      setBannerMsg({
        tone: "error",
        text: err instanceof Error ? err.message : "Không thể quét lô cận hạn lúc này.",
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleApproveOffer = async (offer: ExpiryMarkdownOfferItem) => {
    setBusyAction(`approve:${offer.offer_id}`);
    setBannerMsg(null);
    try {
      await adminFetch<ExpiryMarkdownOfferItem>(
        `/api/v1/commerce/admin/expiry-markdowns/${encodeURIComponent(offer.offer_id)}/approve`,
        {
          method: "POST",
          body: JSON.stringify({ discount_pct: offer.discount_pct }),
        },
      );
      setBannerMsg({
        tone: "success",
        text: `Đã duyệt xuất bản xả lô ${offer.lot_code} (-${Math.round(offer.discount_pct)}%) lên cửa hàng trực tuyến.`,
      });
      triggerReload();
    } catch (err) {
      setBannerMsg({
        tone: "error",
        text: err instanceof Error ? err.message : "Không thể duyệt đề xuất xả lô.",
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleEndOffer = async (offer: ExpiryMarkdownOfferItem) => {
    setBusyAction(`end:${offer.offer_id}`);
    setBannerMsg(null);
    try {
      await adminFetch<ExpiryMarkdownOfferItem>(
        `/api/v1/commerce/admin/expiry-markdowns/${encodeURIComponent(offer.offer_id)}/end`,
        {
          method: "POST",
          body: JSON.stringify({ reason: "Kết thúc thủ công từ bảng quản trị" }),
        },
      );
      setBannerMsg({
        tone: "success",
        text: `Đã kết thúc chiến dịch xả lô ${offer.lot_code}.`,
      });
      triggerReload();
    } catch (err) {
      setBannerMsg({
        tone: "error",
        text: err instanceof Error ? err.message : "Không thể kết thúc ưu đãi xả lô.",
      });
    } finally {
      setBusyAction(null);
    }
  };

  if (loading && !signals && !expiryData) {
    return (
      <div className="flex items-center justify-center gap-2 rounded-2xl border border-[#E3EDE7] bg-white p-12 text-sm text-[#64748B]">
        <Loader2 className="h-4 w-4 animate-spin text-[#15803D]" aria-hidden="true" />
        <span>Đang tổng hợp tín hiệu nhu cầu và lô cận hạn…</span>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#FECACA] bg-[#FEF2F2] p-5 text-sm text-[#B91C1C]">
        <div className="flex items-center gap-2">
          <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
        <button
          type="button"
          onClick={triggerReload}
          className="inline-flex items-center gap-1.5 rounded-xl border border-[#FCA5A5] bg-white px-3 py-1.5 text-xs font-semibold text-[#B91C1C] hover:bg-[#FEF2F2]"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Thử lại
        </button>
      </div>
    );
  }

  const sum = signals?.summary;
  const expSum = expiryData?.summary;

  return (
    <div data-testid="wa-closed-loop-panel" className="space-y-5">
      {/* Header Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E3EDE7] bg-white p-4">
        <div>
          <h2 className="flex items-center gap-2 text-base font-extrabold text-[#0E2419]">
            <Sparkles className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
            Trang bán hàng và quyết định bán lẻ (lô cận hạn &amp; nhu cầu bị bỏ lỡ)
          </h2>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Kết nối trực tiếp tín hiệu thiếu hàng, từ khóa tìm kiếm chưa có kết quả và duyệt xả lô cận hạn.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Khung ngày phân tích"
            value={days}
            onChange={(e) => {
              setLoading(true);
              setDays(Number(e.target.value));
            }}
            className="h-9 rounded-xl border border-[#CBD5E1] bg-white px-3 text-xs font-semibold text-[#0E2419]"
          >
            <option value={7}>7 ngày gần nhất</option>
            <option value={30}>30 ngày gần nhất</option>
            <option value={90}>90 ngày gần nhất</option>
          </select>
          {canPropose ? (
            <button
              type="button"
              disabled={busyAction === "propose"}
              data-testid="wa-scan-expiry-lots"
              onClick={() => void handleScanPropose()}
              className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-[#15803D] px-3.5 text-xs font-bold text-white transition hover:bg-[#126B32] disabled:opacity-60"
            >
              {busyAction === "propose" ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <CalendarClock className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              Quét lô cận hạn (≤ 30 ngày)
            </button>
          ) : null}
          <button
            type="button"
            disabled={loading}
            onClick={triggerReload}
            className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[#CBD5E1] bg-white px-3 text-xs font-semibold text-[#334155] hover:bg-[#F8FAFC]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
            Làm mới
          </button>
        </div>
      </div>

      {bannerMsg ? (
        <div
          className={`flex items-center gap-2 rounded-2xl border px-4 py-3 text-xs font-semibold ${
            bannerMsg.tone === "success"
              ? "border-[#86EFAC] bg-[#ECFDF5] text-[#15803D]"
              : "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]"
          }`}
        >
          {bannerMsg.tone === "success" ? (
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          ) : (
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          )}
          <span>{bannerMsg.text}</span>
        </div>
      ) : null}

      {/* KPI Strip */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
          <p className="flex items-center gap-1.5 text-xs font-semibold text-[#64748B]">
            <Bell className="h-3.5 w-3.5 text-[#D97706]" aria-hidden="true" />
            Khách chờ hàng về
          </p>
          <p className="mt-1.5 text-2xl font-extrabold text-[#0E2419] tabular-nums">
            {sum?.total_waiting_alerts ?? 0}
          </p>
          <p className="mt-0.5 text-[11px] text-[#64748B]">
            Trên {sum?.distinct_oos_products ?? 0} sản phẩm tạm hết tại chi nhánh
          </p>
        </div>

        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
          <p className="flex items-center gap-1.5 text-xs font-semibold text-[#64748B]">
            <SearchX className="h-3.5 w-3.5 text-[#B45309]" aria-hidden="true" />
            Lượt tìm không thấy hàng ({days} ngày)
          </p>
          <p className="mt-1.5 text-2xl font-extrabold text-[#0E2419] tabular-nums">
            {sum?.total_search_misses ?? 0}
          </p>
          <p className="mt-0.5 text-[11px] text-[#64748B]">
            {sum?.distinct_missed_queries ?? 0} nhóm từ khóa ẩn danh chưa có sản phẩm
          </p>
        </div>

        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
          <p className="flex items-center gap-1.5 text-xs font-semibold text-[#64748B]">
            <Tag className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
            Lô cận hạn
          </p>
          <p className="mt-1.5 text-2xl font-extrabold text-[#15803D] tabular-nums">
            {expSum?.active_count ?? 0} mở bán · {expSum?.proposed_count ?? 0} chờ duyệt
          </p>
          <p className="mt-0.5 text-[11px] text-[#64748B]">
            {expSum?.eligible_unproposed_lots ?? 0} lô cận hạn chưa tạo đề xuất
          </p>
        </div>

        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
          <p className="flex items-center gap-1.5 text-xs font-semibold text-[#64748B]">
            <PackageSearch className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
            Giá trị thu hồi lô cận hạn dự kiến
          </p>
          <p className="mt-1.5 text-2xl font-extrabold text-[#0E2419] tabular-nums">
            {formatVnd(expSum?.total_estimated_salvage_vnd ?? 0)}
          </p>
          <p className="mt-0.5 text-[11px] text-[#64748B]">
            Đơn trực tuyến {days} ngày: {sum?.online_orders_window ?? 0} đơn
          </p>
        </div>
      </div>

      {/* Funnel Chart + Anonymous Search Misses */}
      <div className="grid gap-4 lg:grid-cols-12">
        <section className="rounded-2xl border border-[#E3EDE7] bg-white p-4 lg:col-span-7">
          <h3 className="text-sm font-bold text-[#0E2419]">
            Phễu tương tác trên trang bán hàng ({days} ngày gần nhất)
          </h3>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Số liệu ghi nhận trực tiếp từ khách thật trên trang bán hàng, đã bỏ lượt truy cập của máy tự động.
          </p>
          {signals && signals.funnel_touchpoints.some((x) => x.events > 0) ? (
            <div className="mt-4 h-[230px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={signals.funnel_touchpoints} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5EFE9" />
                  <XAxis dataKey="label_vi" tick={{ fontSize: 11, fill: "#475569" }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#475569" }} />
                  <Tooltip
                    formatter={(val) => [`${Number(val ?? 0).toLocaleString("vi-VN")} lượt`, "Sự kiện"]}
                    contentStyle={{
                      borderRadius: "12px",
                      borderColor: "#CBEAD6",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="events" fill="#15803D" radius={[8, 8, 0, 0]} maxBarSize={56} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="mt-4 rounded-xl border border-dashed border-[#CBD5E1] bg-[#F8FAFC] p-8 text-center text-xs text-[#64748B]">
              Chưa có đủ sự kiện phễu trong khung {days} ngày để vẽ biểu đồ.
            </div>
          )}
        </section>

        <section className="rounded-2xl border border-[#E3EDE7] bg-white p-4 lg:col-span-5">
          <h3 className="text-sm font-bold text-[#0E2419]">
            Từ khóa khách tìm nhiều nhất nhưng chưa có hàng
          </h3>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Ghi nhận hoàn toàn ẩn danh để đề xuất mở rộng danh mục nhập hàng.
          </p>
          {signals && signals.search_miss_signals.length > 0 ? (
            <ul className="mt-3 divide-y divide-[#EDF4EF] text-xs">
              {signals.search_miss_signals.slice(0, 8).map((item) => (
                <li key={item.query_normalized} className="flex items-center justify-between gap-2 py-2.5">
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-[#0E2419]">{item.query_display}</p>
                    <p className="text-[11px] text-[#64748B]">
                      Gần nhất: {item.last_seen_date ?? "—"}
                    </p>
                  </div>
                  <span className="shrink-0 rounded-full border border-[#FDE68A] bg-[#FFFBEB] px-2.5 py-0.5 font-bold text-[#B45309] tabular-nums">
                    {item.miss_count} lượt
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <div className="mt-4 rounded-xl border border-dashed border-[#CBD5E1] bg-[#F8FAFC] p-8 text-center text-xs text-[#64748B]">
              Chưa ghi nhận truy vấn tìm kiếm trả về 0 sản phẩm trong {days} ngày qua.
            </div>
          )}
        </section>
      </div>

      {/* FEFO Expiry Markdown Approval Queue */}
      <section className="space-y-3 rounded-2xl border border-[#E3EDE7] bg-white p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-[#0E2419]">
              Duyệt xả lô cận hạn (tạo chương trình giảm giá trên trang bán hàng)
            </h3>
            <p className="text-xs text-[#64748B]">
              Khi duyệt, hệ thống tự phát hành chiến dịch giảm giá theo đúng chi nhánh và hiển thị hạn dùng minh bạch.
            </p>
          </div>
          <Link
            href="/decisions"
            className="inline-flex items-center gap-1 text-xs font-bold text-[#15803D] hover:underline"
          >
            Mở Bảng Quyết Định
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>

        {expiryData && expiryData.items.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[780px] text-left text-xs">
              <thead>
                <tr className="border-b border-[#E3EDE7] text-[11px] uppercase text-[#64748B]">
                  <th className="py-2 pr-3 font-semibold">Sản phẩm &amp; Lô</th>
                  <th className="py-2 pr-3 font-semibold">Chi nhánh</th>
                  <th className="py-2 pr-3 font-semibold">Hạn dùng</th>
                  <th className="py-2 pr-3 font-semibold text-right">Tồn lô</th>
                  <th className="py-2 pr-3 font-semibold text-right">Giá xả lô</th>
                  <th className="py-2 pr-3 font-semibold">Trạng thái</th>
                  <th className="py-2 text-right font-semibold">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EDF4EF]">
                {expiryData.items.map((offer) => {
                  const st = OFFER_STATUS_VI[offer.status];
                  const isApproving = busyAction === `approve:${offer.offer_id}`;
                  const isEnding = busyAction === `end:${offer.offer_id}`;
                  return (
                    <tr key={offer.offer_id} className="hover:bg-[#F7FAF8]">
                      <td className="py-2.5 pr-3">
                        <p className="font-semibold text-[#0E2419]">{offer.product_name}</p>
                        <p className="text-[11px] text-[#64748B]">
                          Lô {offer.lot_code}
                          {offer.campaign_code ? ` · CT: ${offer.campaign_code}` : ""}
                        </p>
                      </td>
                      <td className="py-2.5 pr-3 font-medium text-[#334155]">{offer.location_name}</td>
                      <td className="py-2.5 pr-3 tabular-nums">
                        <span className="font-semibold text-[#B45309]">{offer.expiry_date_display}</span>
                        <span className="block text-[11px] text-[#64748B]">
                          Còn {offer.days_until_expiry} ngày
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 text-right font-semibold tabular-nums text-[#0E2419]">
                        {offer.remaining_qty}
                      </td>
                      <td className="py-2.5 pr-3 text-right tabular-nums">
                        <span className="font-bold text-[#15803D]">
                          {formatVnd(offer.markdown_price_vnd)} (-{Math.round(offer.discount_pct)}%)
                        </span>
                        <span className="block text-[11px] text-[#64748B] line-through">
                          {formatVnd(offer.original_price_vnd)}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3">
                        <span className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-semibold ${st.cls}`}>
                          {st.label}
                        </span>
                      </td>
                      <td className="py-2.5 text-right">
                        {offer.status === "PROPOSED" && canApprove ? (
                          <button
                            type="button"
                            disabled={isApproving}
                            data-testid={`wa-approve-expiry-${offer.offer_id}`}
                            onClick={() => void handleApproveOffer(offer)}
                            className="inline-flex h-8 items-center gap-1 rounded-lg bg-[#15803D] px-2.5 text-[11px] font-bold text-white hover:bg-[#126B32] disabled:opacity-60"
                          >
                            {isApproving ? (
                              <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                            ) : (
                              <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                            )}
                            Duyệt xuất bản
                          </button>
                        ) : offer.status === "ACTIVE" && canApprove ? (
                          <button
                            type="button"
                            disabled={isEnding}
                            onClick={() => void handleEndOffer(offer)}
                            className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#CBD5E1] bg-white px-2.5 text-[11px] font-semibold text-[#475569] hover:border-[#FCA5A5] hover:text-[#B91C1C] disabled:opacity-60"
                          >
                            {isEnding ? (
                              <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                            ) : (
                              <XCircle className="h-3 w-3" aria-hidden="true" />
                            )}
                            Kết thúc
                          </button>
                        ) : (
                          <span className="text-[11px] text-[#94A3B8]">—</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="rounded-xl border border-dashed border-[#CBD5E1] bg-[#F8FAFC] p-6 text-center text-xs text-[#64748B]">
            Chưa có đề xuất xả lô cận hạn nào trong phạm vi quản lý. Bấm <strong>Quét lô cận hạn (≤ 30 ngày)</strong> khi kho có lô sắp hết hạn.
          </div>
        )}
      </section>

      {/* Back-in-Stock Missed Demand Signals */}
      <section className="space-y-3 rounded-2xl border border-[#E3EDE7] bg-white p-4">
        <div>
          <h3 className="text-sm font-bold text-[#0E2419]">
            Nhu cầu bị bỏ lỡ — Khách đăng ký &ldquo;Báo khi có hàng&rdquo;
          </h3>
          <p className="text-xs text-[#64748B]">
            Đối chiếu tức thì tồn kho nguồn tại kho trung tâm và chi nhánh khác để điều chuyển kịp thời.
          </p>
        </div>

        {signals && signals.back_in_stock_signals.length > 0 ? (
          <div className="space-y-2.5">
            {signals.back_in_stock_signals.map((sig) => (
              <div
                key={`${sig.location_id}-${sig.product_id}`}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] p-3 text-xs"
              >
                <div className="min-w-0 flex-1 space-y-0.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-full bg-[#FEF3C7] px-2 py-0.5 font-extrabold text-[#B45309] tabular-nums">
                      {sig.waiting_customers} khách đang chờ
                    </span>
                    <span className="font-bold text-[#0E2419]">{sig.product_name}</span>
                    <span className="text-[#64748B]">· {sig.location_name}</span>
                  </div>
                  <p className="text-[#334155]">{sig.action_summary_vi}</p>
                </div>
                <Link
                  href={sig.action_href}
                  className="inline-flex h-8 shrink-0 items-center gap-1 rounded-lg bg-[#15803D] px-3 text-[11px] font-bold text-white hover:bg-[#126B32]"
                >
                  <span>{sig.recommended_action === "TRANSFER" ? "Lập phiếu điều chuyển" : "Tạo đơn nhập hàng"}</span>
                  <ArrowRight className="h-3 w-3" aria-hidden="true" />
                </Link>
              </div>
            ))}
          </div>
        ) : (
          <div className="rounded-xl border border-dashed border-[#CBD5E1] bg-[#F8FAFC] p-6 text-center text-xs text-[#64748B]">
            Chưa có khách nào đang chờ sản phẩm hết hàng tại phạm vi chi nhánh của bạn.
          </div>
        )}
      </section>
    </div>
  );
}
