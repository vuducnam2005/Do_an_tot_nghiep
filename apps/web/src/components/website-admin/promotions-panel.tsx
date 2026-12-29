"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Eye,
  Loader2,
  Pause,
  Percent,
  Play,
  Plus,
  Search,
  Sparkles,
  Tag,
  Ticket,
  Trash2,
  X,
} from "lucide-react";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { adminFetch, type AdminOverviewData } from "./api";
import { formatVnd } from "./labels";

interface PromoLocation {
  location_id: string;
  location_code: string;
  location_name: string;
}

interface PromoProductTarget {
  product_id: string;
  sku: string;
  product_name: string;
  selling_price_vnd: number;
  override_discount_value: number | null;
}

interface PromotionItem {
  campaign_id: string;
  campaign_code: string;
  campaign_name: string;
  description: string | null;
  campaign_type: "PERCENT_DISCOUNT" | "FIXED_AMOUNT_DISCOUNT";
  status: "DRAFT" | "ACTIVE" | "PAUSED" | "ENDED" | "CANCELLED";
  runtime_state: string;
  start_date: string;
  end_date: string;
  ends_at: string;
  discount_value: number;
  min_order_subtotal_vnd: number;
  max_discount_amount_vnd: number | null;
  conflict_policy: "EXCLUSIVE_NO_STACK" | "BEST_DISCOUNT_WINS" | "STACKABLE_CAPPED";
  priority_rank: number;
  max_stack_discount_pct: number;
  usage_limit_total: number | null;
  redeemed_orders_count: number;
  per_customer_limit: number | null;
  location_scope_mode: "ALL_LOCATIONS" | "SELECTED_LOCATIONS";
  locations: PromoLocation[];
  target_scope_mode: "ALL_CATALOG" | "CATEGORY" | "PRODUCT";
  target_products: PromoProductTarget[];
  target_categories: string[];
  exposure_channel: string;
  banner_badge_text: string | null;
  sale_banner_subtitle: string | null;
  is_featured_sale: boolean;
  affected_sku_count: number;
  created_at: string;
  updated_at: string;
}

interface PromotionsListResp {
  items: PromotionItem[];
  total: number;
  page: number;
  page_size: number;
  summary: {
    total: number;
    running: number;
    scheduled: number;
    draft: number;
    paused: number;
  };
}

interface PreviewSampleItem {
  product_id: string;
  sku: string;
  product_name: string;
  category: string | null;
  original_price_vnd: number;
  campaign_discount_vnd: number;
  campaign_sale_price_vnd: number;
  effective_discount_vnd: number;
  effective_discount_pct: number;
  effective_sale_price_vnd: number;
  existing_campaign_code: string | null;
  existing_sale_price_vnd: number | null;
  conflict_status: string;
}

interface PromoPreviewResp {
  affected_sku_count: number;
  conflict_sku_count: number;
  zero_price_sku_count: number;
  conflicting_campaigns: {
    campaign_code: string;
    campaign_name: string;
    overlapping_sku_count: number;
  }[];
  warnings_vi: string[];
  sample_items: PreviewSampleItem[];
}

interface StoreOption {
  location_id: string;
  location_code: string;
  location_name: string;
}

const RUNTIME_BADGES: Record<string, { label: string; cls: string }> = {
  RUNNING: { label: "Đang chạy", cls: "bg-[#E9F7EE] text-[#15803D] border-[#B7E4C7]" },
  SCHEDULED: { label: "Chờ đến ngày", cls: "bg-sky-50 text-sky-800 border-sky-200" },
  DRAFT: { label: "Bản nháp", cls: "bg-slate-100 text-slate-700 border-slate-200" },
  PAUSED: { label: "Tạm dừng", cls: "bg-amber-50 text-amber-800 border-amber-200" },
  EXPIRED: { label: "Đã hết hạn", cls: "bg-stone-100 text-stone-600 border-stone-200" },
  EXHAUSTED: { label: "Hết lượt", cls: "bg-orange-50 text-orange-800 border-orange-200" },
  ENDED: { label: "Đã kết thúc", cls: "bg-stone-100 text-stone-600 border-stone-200" },
  CANCELLED: { label: "Đã hủy", cls: "bg-red-50 text-red-700 border-red-200" },
};

const CONFLICT_STATUS_VI: Record<string, string> = {
  OVERRIDES_EXISTING: "Ghi đè mức giảm cũ",
  BLOCKED_BY_HIGHER_PRIORITY: "Giữ chương trình ưu tiên hơn",
  STACKED: "Cộng gộp có giới hạn",
};

const CONFLICT_LABELS: Record<string, string> = {
  BEST_DISCOUNT_WINS: "Ưu tiên mức giảm tốt nhất (không cộng dồn)",
  EXCLUSIVE_NO_STACK: "Độc quyền theo thứ tự ưu tiên (không cộng dồn)",
  STACKABLE_CAPPED: "Cho phép cộng dồn có giới hạn trần %",
};

function todayIso(): string {
  const d = new Date();
  return d.toISOString().slice(0, 10);
}

function plusDaysIso(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

export function PromotionsPanel({
  overview,
  onOverviewRefresh,
  onOpenVouchers,
}: {
  overview: AdminOverviewData;
  onOverviewRefresh?: () => void;
  onOpenVouchers?: () => void;
}) {
  const canChain = overview.capabilities.can_manage_chain;
  const canBranch = overview.capabilities.can_manage_branch;

  const [data, setData] = useState<PromotionsListResp | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");

  const [categories, setCategories] = useState<string[]>([]);
  const [stores, setStores] = useState<StoreOption[]>([]);

  // Modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<PromotionItem | null>(null);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [campaignType, setCampaignType] = useState<"PERCENT_DISCOUNT" | "FIXED_AMOUNT_DISCOUNT">("PERCENT_DISCOUNT");
  const [discountValue, setDiscountValue] = useState("10");
  const [maxDiscount, setMaxDiscount] = useState("");
  const [minSubtotal, setMinSubtotal] = useState("0");
  const [startDate, setStartDate] = useState(todayIso());
  const [endDate, setEndDate] = useState(plusDaysIso(14));
  const [statusInit, setStatusInit] = useState<"DRAFT" | "ACTIVE" | "PAUSED">("ACTIVE");
  const [conflictPolicy, setConflictPolicy] = useState<"EXCLUSIVE_NO_STACK" | "BEST_DISCOUNT_WINS" | "STACKABLE_CAPPED">("BEST_DISCOUNT_WINS");
  const [priorityRank, setPriorityRank] = useState("100");
  const [usageLimit, setUsageLimit] = useState("");
  const [targetScope, setTargetScope] = useState<"ALL_CATALOG" | "CATEGORY" | "PRODUCT">("CATEGORY");
  const [selectedCats, setSelectedCats] = useState<string[]>([]);
  const [productRefsText, setProductRefsText] = useState("");
  const [locationScope, setLocationScope] = useState<"ALL_LOCATIONS" | "SELECTED_LOCATIONS">("ALL_LOCATIONS");
  const [selectedLocIds, setSelectedLocIds] = useState<string[]>([]);
  const [exposureChannel, setExposureChannel] = useState("ONLINE_STOREFRONT");
  const [badgeText, setBadgeText] = useState("");
  const [bannerSubtitle, setBannerSubtitle] = useState("");
  const [isFeaturedSale, setIsFeaturedSale] = useState(true);
  const [saving, setSaving] = useState(false);

  // Live Dry-Run Preview
  const [previewBusy, setPreviewBusy] = useState(false);
  const [previewData, setPreviewData] = useState<PromoPreviewResp | null>(null);
  const [modalError, setModalError] = useState<string | null>(null);

  const loadPromotions = useCallback(
    async (options?: { silent?: boolean }) => {
      if (!options?.silent) {
        setLoading(true);
        setError(null);
      }
      const qs = new URLSearchParams({ status: statusFilter, page_size: "50" });
      if (q.trim()) qs.set("q", q.trim());
      try {
        const res = await adminFetch<PromotionsListResp>(
          `/api/v1/commerce/admin/promotions?${qs.toString()}`,
        );
        setData(res);
      } catch (e) {
        if (!options?.silent) {
          setError(
            e instanceof Error ? e.message : "Không thể tải danh sách chương trình giảm giá.",
          );
        }
      } finally {
        if (!options?.silent) {
          setLoading(false);
        }
      }
    },
    [q, statusFilter],
  );

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadPromotions();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [loadPromotions]);

  useRealtimeDomains(
    ["promotions_vouchers", "commerce_orders", "sales", "products_pricing"],
    useCallback(() => {
      if (saving) return;
      void loadPromotions({ silent: true });
    }, [loadPromotions, saving]),
  );

  useEffect(() => {
    Promise.all([
      adminFetch<{ categories?: string[] }>("/api/v1/commerce/admin/products?page=1&page_size=1").catch(() => ({ categories: [] })),
      adminFetch<{ stores?: StoreOption[] } | StoreOption[]>("/api/v1/commerce/admin/stores").catch(() => []),
    ]).then(([prodRes, storesRes]) => {
      setCategories(prodRes.categories ?? []);
      const list = Array.isArray(storesRes) ? storesRes : (storesRes.stores ?? []);
      setStores(list);
    });
  }, []);

  function openCreate() {
    setEditing(null);
    setCode(`SALE-${new Date().getMonth() + 1}${String(new Date().getDate()).padStart(2, "0")}-${Math.floor(100 + Math.random() * 899)}`);
    setName("");
    setDescription("");
    setCampaignType("PERCENT_DISCOUNT");
    setDiscountValue("10");
    setMaxDiscount("");
    setMinSubtotal("0");
    setStartDate(todayIso());
    setEndDate(plusDaysIso(14));
    setStatusInit("ACTIVE");
    setConflictPolicy("BEST_DISCOUNT_WINS");
    setPriorityRank("100");
    setUsageLimit("");
    setTargetScope("CATEGORY");
    setSelectedCats([]);
    setProductRefsText("");
    setLocationScope(overview.scope.has_all_access ? "ALL_LOCATIONS" : "SELECTED_LOCATIONS");
    setSelectedLocIds(overview.scope.has_all_access ? [] : overview.scope.allowed_location_ids);
    setExposureChannel("ONLINE_STOREFRONT");
    setBadgeText("");
    setBannerSubtitle("");
    setIsFeaturedSale(true);
    setPreviewData(null);
    setModalError(null);
    setModalOpen(true);
  }

  function openEdit(item: PromotionItem) {
    setEditing(item);
    setCode(item.campaign_code);
    setName(item.campaign_name);
    setDescription(item.description ?? "");
    setCampaignType(item.campaign_type);
    setDiscountValue(String(item.discount_value));
    setMaxDiscount(item.max_discount_amount_vnd ? String(item.max_discount_amount_vnd) : "");
    setMinSubtotal(String(item.min_order_subtotal_vnd ?? 0));
    setStartDate(item.start_date);
    setEndDate(item.end_date);
    setConflictPolicy(item.conflict_policy);
    setPriorityRank(String(item.priority_rank));
    setUsageLimit(item.usage_limit_total ? String(item.usage_limit_total) : "");
    setTargetScope(item.target_scope_mode);
    setSelectedCats(item.target_categories);
    setProductRefsText(item.target_products.map((p) => p.sku || p.product_id).join(", "));
    setLocationScope(item.location_scope_mode);
    setSelectedLocIds(item.locations.map((l) => l.location_id));
    setExposureChannel(item.exposure_channel);
    setBadgeText(item.banner_badge_text ?? "");
    setBannerSubtitle(item.sale_banner_subtitle ?? "");
    setIsFeaturedSale(item.is_featured_sale);
    setPreviewData(null);
    setModalError(null);
    setModalOpen(true);
  }

  function buildPayload() {
    const productRefs = productRefsText
      .split(/[\n,;]+/)
      .map((s) => s.trim())
      .filter(Boolean);
    return {
      campaign_code: code.trim().toUpperCase(),
      campaign_name: name.trim(),
      description: description.trim() || null,
      campaign_type: campaignType,
      start_date: startDate,
      end_date: endDate,
      discount_value: Number(discountValue),
      min_order_subtotal_vnd: Number(minSubtotal || 0),
      max_discount_amount_vnd: maxDiscount.trim() ? Number(maxDiscount) : null,
      conflict_policy: conflictPolicy,
      priority_rank: Number(priorityRank || 100),
      usage_limit_total: usageLimit.trim() ? Number(usageLimit) : null,
      location_scope_mode: locationScope,
      location_ids: locationScope === "SELECTED_LOCATIONS" ? selectedLocIds : [],
      target_scope_mode: targetScope,
      product_refs: targetScope === "PRODUCT" ? productRefs : [],
      category_names: targetScope === "CATEGORY" ? selectedCats : [],
      exposure_channel: exposureChannel,
      banner_badge_text: badgeText.trim() || null,
      sale_banner_subtitle: bannerSubtitle.trim() || null,
      is_featured_sale: isFeaturedSale,
    };
  }

  async function runPreview() {
    setPreviewBusy(true);
    setModalError(null);
    try {
      const base = buildPayload();
      const res = await adminFetch<PromoPreviewResp>("/api/v1/commerce/admin/promotions/preview", {
        method: "POST",
        body: JSON.stringify({
          exclude_campaign_id: editing?.campaign_id ?? null,
          campaign_code: base.campaign_code || "PREVIEW",
          campaign_name: base.campaign_name || "Xem trước",
          campaign_type: base.campaign_type,
          start_date: base.start_date,
          end_date: base.end_date,
          discount_value: base.discount_value,
          min_order_subtotal_vnd: base.min_order_subtotal_vnd,
          max_discount_amount_vnd: base.max_discount_amount_vnd,
          conflict_policy: base.conflict_policy,
          priority_rank: base.priority_rank,
          location_scope_mode: base.location_scope_mode,
          location_ids: base.location_ids,
          target_scope_mode: base.target_scope_mode,
          product_refs: base.product_refs,
          category_names: base.category_names,
          exposure_channel: base.exposure_channel,
          banner_badge_text: base.banner_badge_text,
        }),
      });
      setPreviewData(res);
    } catch (e) {
      setModalError(e instanceof Error ? e.message : "Không thể xem trước giá sau giảm.");
    } finally {
      setPreviewBusy(false);
    }
  }

  async function savePromotion() {
    setSaving(true);
    setModalError(null);
    setNotice(null);
    try {
      const base = buildPayload();
      if (editing) {
        const { campaign_code: _unused, ...patchBody } = base;
        void _unused;
        await adminFetch(`/api/v1/commerce/admin/promotions/${encodeURIComponent(editing.campaign_id)}`, {
          method: "PATCH",
          body: JSON.stringify(patchBody),
        });
        setNotice(`Đã cập nhật chương trình "${base.campaign_name}" và đồng bộ giá sang trang bán hàng và trang quản lý.`);
      } else {
        await adminFetch("/api/v1/commerce/admin/promotions", {
          method: "POST",
          body: JSON.stringify({ ...base, status: statusInit }),
        });
        setNotice(`Đã tạo chương trình "${base.campaign_name}" (${statusInit === "ACTIVE" ? "đã bật trên trang bán hàng" : "lưu nháp"}).`);
      }
      setModalOpen(false);
      await loadPromotions();
      onOverviewRefresh?.();
    } catch (e) {
      setModalError(e instanceof Error ? e.message : "Không thể lưu chương trình khuyến mãi.");
    } finally {
      setSaving(false);
    }
  }

  async function toggleStatus(item: PromotionItem, nextStatus: "ACTIVE" | "PAUSED" | "ENDED") {
    setError(null);
    setNotice(null);
    try {
      await adminFetch(`/api/v1/commerce/admin/promotions/${encodeURIComponent(item.campaign_id)}/status`, {
        method: "POST",
        body: JSON.stringify({ status: nextStatus, reason: `Chuyển trạng thái sang ${nextStatus} từ trang quản trị bán hàng` }),
      });
      setNotice(
        nextStatus === "ACTIVE"
          ? `Đã kích hoạt chương trình "${item.campaign_name}" — trang bán hàng đã cập nhật nhãn giảm giá.`
          : `Đã chuyển "${item.campaign_name}" sang ${nextStatus === "PAUSED" ? "Tạm dừng" : "Kết thúc"} — trang bán hàng đã gỡ nhãn giảm giá.`,
      );
      await loadPromotions();
      onOverviewRefresh?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể cập nhật trạng thái chương trình.");
    }
  }

  async function removePromotion(item: PromotionItem) {
    if (!window.confirm(`Xác nhận xóa hoặc lưu trữ chương trình "${item.campaign_name}" (${item.campaign_code})?`)) {
      return;
    }
    setError(null);
    setNotice(null);
    try {
      const res = await adminFetch<{ message_vi: string }>(
        `/api/v1/commerce/admin/promotions/${encodeURIComponent(item.campaign_id)}`,
        { method: "DELETE" },
      );
      setNotice(res.message_vi);
      await loadPromotions();
      onOverviewRefresh?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể xóa chương trình.");
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-extrabold text-[#0E2419]">
            <Percent className="h-5 w-5 text-[#DC2626]" aria-hidden="true" />
            Chương trình giảm giá
          </h2>
          <p className="text-xs text-[#475569]">
            Giảm giá trực tiếp trên giá bán sản phẩm — đồng bộ giữa quản trị, trang bán hàng và thanh toán.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {onOpenVouchers ? (
            <button
              type="button"
              onClick={onOpenVouchers}
              className="inline-flex h-9 items-center gap-1.5 whitespace-nowrap rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] px-3 text-xs font-bold text-[#15803D] transition hover:bg-[#DCFCE7]"
            >
              <Ticket className="h-3.5 w-3.5" aria-hidden="true" />
              Phát hành Voucher
            </button>
          ) : null}
          {canBranch ? (
            <button
              type="button"
              data-testid="wa-btn-create-promo"
              onClick={openCreate}
              className="inline-flex h-9 items-center gap-1.5 whitespace-nowrap rounded-xl bg-[#15803D] px-4 text-xs font-bold text-white shadow-xs transition hover:bg-[#126B32]"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Tạo chương trình giảm giá
            </button>
          ) : null}
        </div>
      </div>

      {/* KPI summary */}
      {data ? (
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 sm:gap-3 lg:grid-cols-5">
          {[
            ["Tổng chương trình", data.summary.total, "text-[#0E2419]"],
            ["Đang giảm giá", data.summary.running, "text-[#15803D]"],
            ["Chờ đến ngày", data.summary.scheduled, "text-sky-700"],
            ["Tạm dừng", data.summary.paused, "text-amber-700"],
            ["Bản nháp", data.summary.draft, "text-[#475569]"],
          ].map(([label, val, cls], idx) => (
            <div
              key={String(label)}
              className={`rounded-2xl border border-[#E3EDE7] bg-white p-3 sm:p-4 ${
                idx === 4 ? "col-span-2 sm:col-span-1" : ""
              }`}
            >
              <p className="text-[11px] font-medium text-[#64748B]">{label}</p>
              <p className={`mt-0.5 text-xl font-extrabold tabular-nums sm:mt-1 sm:text-2xl ${cls}`}>{val}</p>
            </div>
          ))}
        </div>
      ) : null}

      {notice ? (
        <div className="flex items-center gap-2 rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] px-4 py-2.5 text-xs font-medium text-[#0B5329]">
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{notice}</span>
        </div>
      ) : null}
      {error ? (
        <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs font-medium text-red-800">
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}

      {/* Filter toolbar */}
      <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-[#E3EDE7] bg-white p-3">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#64748B]" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Tìm theo mã hoặc tên chương trình..."
            className="h-10 w-full rounded-xl border border-[#CBD5E1] bg-white pl-8 pr-3 text-base focus:border-[#15803D] focus:outline-none sm:h-9 sm:text-xs"
          />
        </div>
        <select
          aria-label="Lọc trạng thái khuyến mãi"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="h-10 min-w-0 flex-1 rounded-xl border border-[#CBD5E1] bg-white px-3 text-base focus:border-[#15803D] focus:outline-none sm:h-9 sm:flex-none sm:text-xs"
        >
          <option value="ALL">Tất cả trạng thái</option>
          <option value="ACTIVE">Đang hoạt động</option>
          <option value="DRAFT">Bản nháp</option>
          <option value="PAUSED">Tạm dừng</option>
          <option value="ENDED">Đã kết thúc</option>
          <option value="CANCELLED">Đã hủy</option>
        </select>
      </div>

      {/* Table (Desktop/Tablet) + Stacked Cards (Mobile < 768px) */}
      <div className="rda-table-container rounded-2xl border border-[#E3EDE7] bg-white">
        <div className="rda-table-scroll hidden md:block">
          <table className="rda-table w-full text-left text-xs">
            <thead className="border-b border-[#E3EDE7] bg-[#F7FAF8] text-[#475569]">
              <tr>
                <th className="col-fluid px-4 py-3 font-semibold">Chương trình &amp; Mã</th>
                <th className="col-hug px-3 py-3 font-semibold">Mức giảm</th>
                <th className="col-identity px-3 py-3 font-semibold">Phạm vi áp dụng</th>
                <th className="col-hug px-3 py-3 font-semibold">Thời gian</th>
                <th className="col-hug px-3 py-3 text-right font-semibold">Sản phẩm / Lượt dùng</th>
                <th className="col-hug px-3 py-3 font-semibold">Trạng thái</th>
                <th className="col-hug px-4 py-3 text-right font-semibold">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {loading && !data ? (
                <tr>
                  <td colSpan={7} className="px-4 py-12 text-center text-[#64748B]">
                    <Loader2 className="mx-auto mb-2 h-5 w-5 animate-spin text-[#15803D]" />
                    Đang tải chương trình khuyến mãi…
                  </td>
                </tr>
              ) : !data || data.items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-12 text-center text-[#64748B]">
                    Chưa có chương trình giảm giá nào phù hợp bộ lọc. Bấm &quot;Tạo chương trình giảm giá&quot; để khởi tạo.
                  </td>
                </tr>
              ) : (
                data.items.map((item) => {
                  const badge = RUNTIME_BADGES[item.runtime_state] ?? {
                    label: item.runtime_state,
                    cls: "bg-slate-100 text-slate-700 border-slate-200",
                  };
                  return (
                    <tr key={item.campaign_id} className="hover:bg-[#F8FBF9]">
                      <td className="col-fluid px-4 py-3">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-bold text-[#0E2419]">{item.campaign_name}</span>
                          {item.is_featured_sale ? (
                            <span className="rda-badge bg-red-50 text-[10px] font-bold text-red-700">
                              <Sparkles className="h-2.5 w-2.5" /> Nổi bật
                            </span>
                          ) : null}
                        </div>
                        <p className="mt-0.5 font-mono text-[11px] text-[#64748B]">
                          {item.campaign_code} · Ưu tiên #{item.priority_rank}
                        </p>
                      </td>
                      <td className="col-hug px-3 py-3 whitespace-nowrap">
                        <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-lg bg-red-50 px-2 py-1 font-extrabold text-red-700 tabular-nums">
                          <Tag className="h-3 w-3 shrink-0" />
                          {item.campaign_type === "PERCENT_DISCOUNT"
                            ? `Giảm ${item.discount_value}%`
                            : `Giảm ${formatVnd(item.discount_value)}`}
                        </span>
                        {item.max_discount_amount_vnd ? (
                          <p className="mt-0.5 whitespace-nowrap text-[10px] text-[#64748B]">
                            Tối đa {formatVnd(item.max_discount_amount_vnd)}
                          </p>
                        ) : null}
                      </td>
                      <td className="col-identity px-3 py-3 text-[#334155]">
                        <p className="font-medium">
                          {item.target_scope_mode === "ALL_CATALOG"
                            ? "Toàn bộ sản phẩm bán trực tuyến"
                            : item.target_scope_mode === "CATEGORY"
                              ? `Danh mục (${item.target_categories.length}): ${item.target_categories.slice(0, 2).join(", ")}${item.target_categories.length > 2 ? "…" : ""}`
                              : `Sản phẩm chỉ định (${item.target_products.length})`}
                        </p>
                        <p className="mt-0.5 text-[11px] text-[#64748B]">
                          {item.location_scope_mode === "ALL_LOCATIONS"
                            ? "Toàn chuỗi chi nhánh"
                            : `${item.locations.length} chi nhánh`}
                        </p>
                      </td>
                      <td className="col-hug px-3 py-3 whitespace-nowrap text-[#334155] tabular-nums">
                        <span className="inline-flex items-center gap-1 whitespace-nowrap">
                          <Calendar className="h-3 w-3 shrink-0 text-[#64748B]" />
                          {item.start_date} → {item.end_date}
                        </span>
                      </td>
                      <td className="col-hug px-3 py-3 text-right whitespace-nowrap tabular-nums">
                        <p className="font-bold text-[#0E2419]">{item.affected_sku_count} sản phẩm</p>
                        <p className="text-[11px] text-[#64748B]">
                          {item.redeemed_orders_count}
                          {item.usage_limit_total ? ` / ${item.usage_limit_total} lượt` : " lượt"}
                        </p>
                      </td>
                      <td className="col-hug px-3 py-3 whitespace-nowrap">
                        <span className={`rda-badge border ${badge.cls}`}>{badge.label}</span>
                      </td>
                      <td className="col-hug px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1.5 whitespace-nowrap">
                          {canBranch && item.status !== "ACTIVE" && item.status !== "CANCELLED" ? (
                            <button
                              type="button"
                              title="Bật giảm giá"
                              onClick={() => void toggleStatus(item, "ACTIVE")}
                              className="inline-flex items-center gap-1 whitespace-nowrap rounded-lg bg-[#15803D] px-2.5 py-1.5 text-[11px] font-semibold text-white hover:bg-[#126B32]"
                            >
                              <Play className="h-3 w-3" /> Bật
                            </button>
                          ) : null}
                          {canBranch && item.status === "ACTIVE" ? (
                            <button
                              type="button"
                              title="Tạm dừng"
                              onClick={() => void toggleStatus(item, "PAUSED")}
                              className="inline-flex items-center gap-1 whitespace-nowrap rounded-lg border border-amber-300 bg-amber-50 px-2.5 py-1.5 text-[11px] font-semibold text-amber-800 hover:bg-amber-100"
                            >
                              <Pause className="h-3 w-3" /> Dừng
                            </button>
                          ) : null}
                          {canBranch ? (
                            <button
                              type="button"
                              onClick={() => openEdit(item)}
                              className="whitespace-nowrap rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-[11px] font-semibold text-[#0E2419] hover:bg-[#F1F5F9]"
                            >
                              Sửa
                            </button>
                          ) : null}
                          {canChain ? (
                            <button
                              type="button"
                              title="Xóa / Lưu trữ"
                              onClick={() => void removePromotion(item)}
                              className="rounded-lg border border-red-200 bg-white p-1.5 text-red-600 hover:bg-red-50"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Mobile Stacked Cards (< 768px) */}
        <div className="divide-y divide-[#F1F5F9] md:hidden">
          {loading && !data ? (
            <div className="px-4 py-10 text-center text-xs text-[#64748B]">Đang tải chương trình khuyến mãi…</div>
          ) : !data || data.items.length === 0 ? (
            <div className="px-4 py-10 text-center text-xs text-[#64748B]">
              Chưa có chương trình giảm giá nào phù hợp bộ lọc.
            </div>
          ) : (
            data.items.map((item) => {
              const badge = RUNTIME_BADGES[item.runtime_state] ?? {
                label: item.runtime_state,
                cls: "bg-slate-100 text-slate-700 border-slate-200",
              };
              return (
                <div key={item.campaign_id} className="space-y-2 p-3.5 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-bold text-[#0E2419]">{item.campaign_name}</p>
                      <p className="font-mono text-[11px] text-[#64748B]">{item.campaign_code}</p>
                    </div>
                    <span className={`rda-badge border ${badge.cls}`}>{badge.label}</span>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-[11px] tabular-nums text-[#334155]">
                    <span className="rounded-md bg-red-50 px-2 py-0.5 font-extrabold text-red-700">
                      {item.campaign_type === "PERCENT_DISCOUNT"
                        ? `Giảm ${item.discount_value}%`
                        : `Giảm ${formatVnd(item.discount_value)}`}
                    </span>
                    <span>
                      {item.start_date} → {item.end_date}
                    </span>
                    <span className="font-semibold">{item.affected_sku_count} SP</span>
                  </div>
                  {canBranch ? (
                    <div className="flex flex-wrap gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => openEdit(item)}
                        className="inline-flex min-h-[36px] items-center rounded-lg border border-[#CBD5E1] bg-white px-3 text-xs font-semibold text-[#0E2419]"
                      >
                        Sửa
                      </button>
                      {item.status === "ACTIVE" && item.runtime_state !== "EXPIRED" ? (
                        <button
                          type="button"
                          onClick={() => void toggleStatus(item, "PAUSED")}
                          className="inline-flex min-h-[36px] items-center rounded-lg border border-amber-300 bg-amber-50 px-3 text-xs font-semibold text-amber-800"
                        >
                          Dừng
                        </button>
                      ) : item.status !== "ACTIVE" && item.status !== "CANCELLED" && item.runtime_state !== "EXPIRED" ? (
                        <button
                          type="button"
                          onClick={() => void toggleStatus(item, "ACTIVE")}
                          className="inline-flex min-h-[36px] items-center rounded-lg bg-[#15803D] px-3 text-xs font-semibold text-white"
                        >
                          Bật
                        </button>
                      ) : null}
                    </div>
                  ) : null}
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Create / Edit + Live Price Preview Modal */}
      {modalOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="flex max-h-[92vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-[#E3EDE7] bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-[#E3EDE7] px-5 py-4">
              <div>
                <h3 className="text-base font-extrabold text-[#0E2419]">
                  {editing ? `Chỉnh sửa chương trình ${editing.campaign_code}` : "Tạo chương trình giảm giá"}
                </h3>
                <p className="text-xs text-[#64748B]">
                  Xem trước giá cũ / giá mới và kiểm tra xung đột trước khi xuất bản lên trang bán hàng.
                </p>
              </div>
              <button
                type="button"
                aria-label="Đóng"
                onClick={() => setModalOpen(false)}
                className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#F1F5F9]"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto p-5 text-xs">
              {modalError ? (
                <div className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-red-800">{modalError}</div>
              ) : null}

              <div className="grid gap-3 sm:grid-cols-2">
                <label className="space-y-1">
                  <span className="font-semibold text-[#0E2419]">Mã chương trình *</span>
                  <input
                    value={code}
                    disabled={Boolean(editing)}
                    onChange={(e) => setCode(e.target.value.toUpperCase())}
                    placeholder="VD: SALE-GAO-10"
                    className="h-9 w-full rounded-xl border border-[#CBD5E1] px-3 font-mono disabled:bg-slate-100"
                  />
                </label>
                <label className="space-y-1">
                  <span className="font-semibold text-[#0E2419]">Tên chương trình *</span>
                  <input
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="VD: Siêu ưu đãi gạo & gia vị -10%"
                    className="h-9 w-full rounded-xl border border-[#CBD5E1] px-3"
                  />
                </label>
                <label className="space-y-1">
                  <span className="font-semibold text-[#0E2419]">Kiểu giảm giá *</span>
                  <select
                    value={campaignType}
                    onChange={(e) => setCampaignType(e.target.value as typeof campaignType)}
                    className="h-9 w-full rounded-xl border border-[#CBD5E1] bg-white px-3"
                  >
                    <option value="PERCENT_DISCOUNT">Giảm theo phần trăm (%)</option>
                    <option value="FIXED_AMOUNT_DISCOUNT">Giảm số tiền cố định (VND)</option>
                  </select>
                </label>
                <label className="space-y-1">
                  <span className="font-semibold text-[#0E2419]">
                    {campaignType === "PERCENT_DISCOUNT" ? "Phần trăm giảm (1 - 100%) *" : "Số tiền giảm (VND) *"}
                  </span>
                  <input
                    type="number"
                    min="1"
                    max={campaignType === "PERCENT_DISCOUNT" ? "100" : "100000000"}
                    value={discountValue}
                    onChange={(e) => setDiscountValue(e.target.value)}
                    className="h-9 w-full rounded-xl border border-[#CBD5E1] px-3 tabular-nums"
                  />
                </label>
                <label className="space-y-1">
                  <span className="font-semibold text-[#0E2419]">Ngày bắt đầu *</span>
                  <input
                    type="date"
                    value={startDate}
                    onChange={(e) => setStartDate(e.target.value)}
                    className="h-9 w-full rounded-xl border border-[#CBD5E1] px-3"
                  />
                </label>
                <label className="space-y-1">
                  <span className="font-semibold text-[#0E2419]">Ngày kết thúc *</span>
                  <input
                    type="date"
                    value={endDate}
                    onChange={(e) => setEndDate(e.target.value)}
                    className="h-9 w-full rounded-xl border border-[#CBD5E1] px-3"
                  />
                </label>
                <label className="space-y-1">
                  <span className="font-semibold text-[#0E2419]">Giảm tối đa (VND, tùy chọn)</span>
                  <input
                    type="number"
                    min="0"
                    value={maxDiscount}
                    onChange={(e) => setMaxDiscount(e.target.value)}
                    placeholder="Không giới hạn"
                    className="h-9 w-full rounded-xl border border-[#CBD5E1] px-3 tabular-nums"
                  />
                </label>
                <label className="space-y-1">
                  <span className="font-semibold text-[#0E2419]">Giới hạn lượt dùng (tùy chọn)</span>
                  <input
                    type="number"
                    min="1"
                    value={usageLimit}
                    onChange={(e) => setUsageLimit(e.target.value)}
                    placeholder="Không giới hạn"
                    className="h-9 w-full rounded-xl border border-[#CBD5E1] px-3 tabular-nums"
                  />
                </label>
                <label className="space-y-1">
                  <span className="font-semibold text-[#0E2419]">Quy tắc xử lý xung đột</span>
                  <select
                    value={conflictPolicy}
                    onChange={(e) => setConflictPolicy(e.target.value as typeof conflictPolicy)}
                    className="h-9 w-full rounded-xl border border-[#CBD5E1] bg-white px-3"
                  >
                    {Object.entries(CONFLICT_LABELS).map(([k, lbl]) => (
                      <option key={k} value={k}>
                        {lbl}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="grid grid-cols-2 gap-2">
                  <label className="space-y-1">
                    <span className="font-semibold text-[#0E2419]">Thứ tự ưu tiên</span>
                    <input
                      type="number"
                      min="1"
                      max="1000"
                      value={priorityRank}
                      onChange={(e) => setPriorityRank(e.target.value)}
                      className="h-9 w-full rounded-xl border border-[#CBD5E1] px-3 tabular-nums"
                    />
                  </label>
                  {!editing ? (
                    <label className="space-y-1">
                      <span className="font-semibold text-[#0E2419]">Trạng thái tạo</span>
                      <select
                        value={statusInit}
                        onChange={(e) => setStatusInit(e.target.value as typeof statusInit)}
                        className="h-9 w-full rounded-xl border border-[#CBD5E1] bg-white px-3"
                      >
                        <option value="ACTIVE">Kích hoạt ngay</option>
                        <option value="DRAFT">Lưu bản nháp</option>
                        <option value="PAUSED">Tạm dừng</option>
                      </select>
                    </label>
                  ) : (
                    <label className="space-y-1">
                      <span className="font-semibold text-[#0E2419]">Kênh áp dụng</span>
                      <select
                        value={exposureChannel}
                        onChange={(e) => setExposureChannel(e.target.value)}
                        className="h-9 w-full rounded-xl border border-[#CBD5E1] bg-white px-3"
                      >
                        <option value="ONLINE_STOREFRONT">Trang bán hàng trực tuyến</option>
                        <option value="OMNICHANNEL">Đa kênh (trực tuyến + tại quầy)</option>
                      </select>
                    </label>
                  )}
                </div>
              </div>

              {/* Target Scope */}
              <div className="space-y-2 rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-[#0E2419]">Phạm vi sản phẩm áp dụng</span>
                  <div className="flex gap-1.5">
                    {(
                      [
                        ["ALL_CATALOG", "Toàn bộ sản phẩm"],
                        ["CATEGORY", "Theo danh mục"],
                        ["PRODUCT", "Theo từng sản phẩm"],
                      ] as const
                    ).map(([k, lbl]) => (
                      <button
                        key={k}
                        type="button"
                        onClick={() => setTargetScope(k)}
                        className={`rounded-lg px-3 py-1 font-semibold transition ${
                          targetScope === k ? "bg-[#15803D] text-white" : "border border-[#CBD5E1] bg-white text-[#475569]"
                        }`}
                      >
                        {lbl}
                      </button>
                    ))}
                  </div>
                </div>
                {targetScope === "CATEGORY" ? (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {categories.map((cat) => {
                      const active = selectedCats.includes(cat);
                      return (
                        <button
                          key={cat}
                          type="button"
                          onClick={() =>
                            setSelectedCats((prev) =>
                              active ? prev.filter((c) => c !== cat) : [...prev, cat],
                            )
                          }
                          className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                            active
                              ? "border-[#15803D] bg-[#E9F7EE] font-bold text-[#15803D]"
                              : "border-[#CBD5E1] bg-white text-[#475569]"
                          }`}
                        >
                          {cat}
                        </button>
                      );
                    })}
                  </div>
                ) : null}
                {targetScope === "PRODUCT" ? (
                  <textarea
                    rows={2}
                    value={productRefsText}
                    onChange={(e) => setProductRefsText(e.target.value)}
                    placeholder="Nhập danh sách mã sản phẩm cách nhau bằng dấu phẩy, VD: DA22-P-0050, DA22-P-0051"
                    className="w-full rounded-xl border border-[#CBD5E1] bg-white p-2.5 font-mono text-xs"
                  />
                ) : null}
              </div>

              {/* Branch scope & Display */}
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1.5 rounded-xl border border-[#E3EDE7] p-3">
                  <span className="font-bold text-[#0E2419]">Phạm vi chi nhánh</span>
                  <select
                    disabled={!overview.scope.has_all_access}
                    value={locationScope}
                    onChange={(e) => setLocationScope(e.target.value as typeof locationScope)}
                    className="h-9 w-full rounded-xl border border-[#CBD5E1] bg-white px-3 disabled:bg-slate-100"
                  >
                    <option value="ALL_LOCATIONS">Tất cả chi nhánh</option>
                    <option value="SELECTED_LOCATIONS">Chọn chi nhánh cụ thể</option>
                  </select>
                  {locationScope === "SELECTED_LOCATIONS" ? (
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {stores.map((st) => {
                        const checked = selectedLocIds.includes(st.location_id);
                        return (
                          <button
                            key={st.location_id}
                            type="button"
                            onClick={() =>
                              setSelectedLocIds((prev) =>
                                checked ? prev.filter((id) => id !== st.location_id) : [...prev, st.location_id],
                              )
                            }
                            className={`rounded-full border px-2.5 py-0.5 text-[11px] ${
                              checked ? "border-[#15803D] bg-[#E9F7EE] font-semibold text-[#15803D]" : "border-[#CBD5E1] bg-white text-[#475569]"
                            }`}
                          >
                            {st.location_name}
                          </button>
                        );
                      })}
                    </div>
                  ) : null}
                </div>
                <div className="space-y-2 rounded-xl border border-[#E3EDE7] p-3">
                  <label className="block space-y-1">
                    <span className="font-semibold text-[#0E2419]">Nhãn hiển thị trên thẻ giảm giá (tùy chọn)</span>
                    <input
                      value={badgeText}
                      onChange={(e) => setBadgeText(e.target.value)}
                      placeholder="VD: Ưu đãi cuối tuần"
                      className="h-8 w-full rounded-lg border border-[#CBD5E1] px-2.5"
                    />
                  </label>
                  <label className="flex items-center gap-2 pt-1 font-medium text-[#0E2419]">
                    <input
                      type="checkbox"
                      checked={isFeaturedSale}
                      onChange={(e) => setIsFeaturedSale(e.target.checked)}
                      className="h-4 w-4 accent-[#15803D]"
                    />
                    Hiển thị nổi bật trên trang Khuyến mãi
                  </label>
                </div>
              </div>

              {/* Dry-run Preview Result */}
              <div className="space-y-2 rounded-2xl border border-[#C7DDD0] bg-[#F7FAF8] p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-bold text-[#0E2419]">Xem trước giá cũ / giá mới &amp; Kiểm tra xung đột</p>
                    <p className="text-[11px] text-[#475569]">
                      Kiểm tra trước giá cũ, giá sau giảm và các chương trình trùng lịch trước khi áp dụng.
                    </p>
                  </div>
                  <button
                    type="button"
                    data-testid="wa-btn-preview-promo"
                    disabled={previewBusy}
                    onClick={() => void runPreview()}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-[#15803D] bg-white px-3.5 py-1.5 font-bold text-[#15803D] hover:bg-[#E9F7EE] disabled:opacity-50"
                  >
                    {previewBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Eye className="h-3.5 w-3.5" />}
                    Chạy xem trước
                  </button>
                </div>

                {previewData ? (
                  <div className="space-y-2.5 pt-2">
                    <div className="flex flex-wrap gap-2 text-[11px]">
                      <span className="rounded-lg bg-white px-2.5 py-1 font-semibold text-[#0E2419]">
                        Ảnh hưởng: <strong>{previewData.affected_sku_count} sản phẩm</strong>
                      </span>
                      <span className="rounded-lg bg-white px-2.5 py-1 font-semibold text-amber-800">
                        Trùng chương trình khác: <strong>{previewData.conflict_sku_count} sản phẩm</strong>
                      </span>
                    </div>
                    {previewData.warnings_vi.map((w, idx) => (
                      <div key={idx} className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-900">
                        {w}
                      </div>
                    ))}
                    {previewData.sample_items.length > 0 ? (
                      <div className="max-h-52 overflow-auto rounded-xl border border-[#E3EDE7] bg-white">
                        <table className="w-full text-left text-[11px]">
                          <thead className="sticky top-0 bg-[#F7FAF8] text-[#475569]">
                            <tr>
                              <th className="px-3 py-2">Sản phẩm</th>
                              <th className="px-2 py-2 text-right">Giá gốc</th>
                              <th className="px-2 py-2 text-right">Giảm</th>
                              <th className="px-2 py-2 text-right">Giá sau giảm</th>
                              <th className="px-2 py-2">Xung đột</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[#F1F5F9]">
                            {previewData.sample_items.map((row) => (
                              <tr key={row.product_id}>
                                <td className="px-3 py-1.5 font-medium text-[#0E2419]">
                                  {row.product_name}{" "}
                                  <span className="font-mono text-[10px] text-[#64748B]">({row.sku})</span>
                                </td>
                                <td className="px-2 py-1.5 text-right text-[#64748B] line-through tabular-nums">
                                  {formatVnd(row.original_price_vnd)}
                                </td>
                                <td className="px-2 py-1.5 text-right font-bold text-red-600 tabular-nums">
                                  -{Math.round(row.effective_discount_pct)}% ({formatVnd(row.effective_discount_vnd)})
                                </td>
                                <td className="px-2 py-1.5 text-right font-extrabold text-[#15803D] tabular-nums">
                                  {formatVnd(row.effective_sale_price_vnd)}
                                </td>
                                <td className="px-2 py-1.5">
                                  {row.conflict_status === "NO_CONFLICT" ? (
                                    <span className="text-[#15803D]">Không xung đột</span>
                                  ) : (
                                    <span className="text-amber-700">
                                      {CONFLICT_STATUS_VI[row.conflict_status] ?? row.conflict_status} ({row.existing_campaign_code})
                                    </span>
                                  )}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : null}
                  </div>
                ) : null}
              </div>
            </div>

            <div className="flex items-center justify-end gap-2 border-t border-[#E3EDE7] bg-[#F7FAF8] px-5 py-3">
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="rounded-xl border border-[#CBD5E1] bg-white px-4 py-2 text-xs font-semibold text-[#334155] hover:bg-[#F1F5F9]"
              >
                Hủy
              </button>
              <button
                type="button"
                data-testid="wa-btn-save-promo"
                disabled={saving || !code.trim() || !name.trim()}
                onClick={() => void savePromotion()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#15803D] px-5 py-2 text-xs font-bold text-white hover:bg-[#126B32] disabled:opacity-50"
              >
                {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                {editing ? "Lưu thay đổi" : "Lưu & Áp dụng"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
