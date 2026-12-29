"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  CalendarClock,
  Check,
  Clock,
  Edit3,
  ImagePlus,
  Layers,
  Loader2,
  Package,
  Pause,
  Percent,
  Play,
  Plus,
  Search,
  Sparkles,
  Square,
  Store,
  Tag,
  Ticket,
  Upload,
  X,
  Zap,
} from "lucide-react";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import {
  adminFetch,
  type AdminOverviewData,
  type AdminProductRow,
  type AdminProductsResponse,
} from "./api";
import { formatVnd } from "./labels";

type VoucherIconKey =
  | "emerald-percent"
  | "gold-cash"
  | "flash-lightning"
  | "fresh-basket"
  | "vip-crown"
  | "freeship-truck"
  | "custom";

type VoucherTargetScope = "ALL_CATALOG" | "CATEGORY" | "PRODUCT";

interface VoucherIconPreset {
  key: Exclude<VoucherIconKey, "custom">;
  label_vi: string;
  subtitle_vi: string;
  url: string;
}

interface VoucherLocation {
  location_id: string;
  location_code: string;
  location_name: string;
}

interface VoucherTargetProduct {
  product_id: string;
  sku: string;
  product_code?: string | null;
  product_name: string;
  selling_price_vnd: number;
  thumbnail_url?: string | null;
}

interface AdminVoucherItem {
  coupon_id: string;
  campaign_id: string;
  coupon_code: string;
  title: string;
  description: string | null;
  campaign_type: "PERCENT_DISCOUNT" | "FIXED_AMOUNT_DISCOUNT";
  discount_value: number;
  discount_badge_vi: string;
  max_discount_amount_vnd: number | null;
  min_order_subtotal_vnd: number;
  total_claim_limit: number | null;
  claimed_count: number;
  remaining_claim_count: number | null;
  redeemed_count: number;
  in_pending_orders_count: number;
  starts_at: string;
  ends_at: string;
  icon_key: VoucherIconKey;
  icon_url: string;
  custom_icon_url: string | null;
  is_public_listed: boolean;
  is_flash: boolean;
  conflict_policy: "EXCLUSIVE_NO_STACK" | "BEST_DISCOUNT_WINS" | "STACKABLE_CAPPED";
  status: string;
  runtime_state: "RUNNING" | "SCHEDULED" | "EXHAUSTED" | "EXPIRED" | "ENDED" | "PAUSED";
  location_scope_mode: "ALL_LOCATIONS" | "SELECTED_LOCATIONS";
  locations: VoucherLocation[];
  target_scope_mode?: VoucherTargetScope;
  target_categories?: string[];
  target_products?: VoucherTargetProduct[];
  created_at: string;
  updated_at: string;
}

interface AdminVoucherListResp {
  items: AdminVoucherItem[];
  total: number;
  page: number;
  page_size: number;
  summary: {
    total: number;
    running: number;
    scheduled: number;
    exhausted: number;
    expired: number;
    paused: number;
    total_claimed: number;
    total_redeemed: number;
  };
  icon_presets: VoucherIconPreset[];
  server_now: string;
}

interface StoreOption {
  location_id: string;
  location_code: string;
  location_name: string;
}

const SHORT_ICON_LABELS: Record<Exclude<VoucherIconKey, "custom">, string> = {
  "emerald-percent": "Giảm %",
  "gold-cash": "Tiền mặt",
  "flash-lightning": "Giờ vàng",
  "fresh-basket": "Thực phẩm",
  "vip-crown": "Đặc quyền",
  "freeship-truck": "Giao hàng",
};

const DEFAULT_ICON_PRESETS: VoucherIconPreset[] = [
  {
    key: "emerald-percent",
    label_vi: "Giảm %",
    subtitle_vi: "Giảm theo % giá trị sản phẩm",
    url: "/images/voucher-icons/emerald-percent.webp",
  },
  {
    key: "gold-cash",
    label_vi: "Tiền mặt",
    subtitle_vi: "Giảm tiền mặt trực tiếp",
    url: "/images/voucher-icons/gold-cash.webp",
  },
  {
    key: "flash-lightning",
    label_vi: "Giờ vàng",
    subtitle_vi: "Khung giờ giới hạn",
    url: "/images/voucher-icons/flash-lightning.webp",
  },
  {
    key: "fresh-basket",
    label_vi: "Thực phẩm",
    subtitle_vi: "Ưu đãi đơn bách hóa",
    url: "/images/voucher-icons/fresh-basket.webp",
  },
  {
    key: "vip-crown",
    label_vi: "Đặc quyền",
    subtitle_vi: "Khách hàng thân thiết",
    url: "/images/voucher-icons/vip-crown.webp",
  },
  {
    key: "freeship-truck",
    label_vi: "Giao hàng",
    subtitle_vi: "Ưu đãi đơn giao hàng",
    url: "/images/voucher-icons/freeship-truck.webp",
  },
];

const PERCENT_QUICK_CHIPS = [5, 10, 15, 20, 25, 30, 50] as const;
const FIXED_QUICK_CHIPS = [15000, 25000, 35000, 50000, 100000] as const;

const RUNTIME_BADGES: Record<string, { label: string; cls: string }> = {
  RUNNING: { label: "Đang phát hành", cls: "bg-[#E9F7EE] text-[#15803D] border-[#B7E4C7]" },
  SCHEDULED: { label: "Sắp mở", cls: "bg-sky-50 text-sky-800 border-sky-200" },
  EXHAUSTED: { label: "Đã hết mã", cls: "bg-orange-50 text-orange-800 border-orange-200" },
  EXPIRED: { label: "Đã hết hạn", cls: "bg-stone-100 text-stone-600 border-stone-200" },
  ENDED: { label: "Đã kết thúc", cls: "bg-stone-100 text-stone-600 border-stone-200" },
  PAUSED: { label: "Tạm dừng", cls: "bg-amber-50 text-amber-800 border-amber-200" },
};

/** Format any Date/ISO string into `YYYY-MM-DDTHH:mm` in Vietnam timezone (UTC+7). */
function toVietnamDatetimeLocal(input: Date | string): string {
  const d = typeof input === "string" ? new Date(input) : input;
  if (Number.isNaN(d.getTime())) return "";
  const vnMs = d.getTime() + 7 * 60 * 60 * 1000;
  const vn = new Date(vnMs);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${vn.getUTCFullYear()}-${pad(vn.getUTCMonth() + 1)}-${pad(vn.getUTCDate())}T${pad(vn.getUTCHours())}:${pad(vn.getUTCMinutes())}`;
}

/** Convert Vietnam datetime-local input (`YYYY-MM-DDTHH:mm`) to ISO-8601 `+07:00`. */
function fromVietnamDatetimeLocal(val: string): string {
  const cleaned = val.trim();
  if (!cleaned) return "";
  return cleaned.length === 16 ? `${cleaned}:00+07:00` : `${cleaned}+07:00`;
}

function formatVnDateTimeShort(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(d);
}

function formatVnDateTimeCompact(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(d);
}

function sanitizeCouponCode(raw: string): string {
  return raw
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/gi, "D")
    .toUpperCase()
    .replace(/[^A-Z0-9_-]/g, "")
    .slice(0, 32);
}

function formatCleanPercent(rawVal: number): string {
  const clamped = Math.min(100, Math.max(0, rawVal));
  if (Number.isInteger(clamped)) return String(clamped);
  return clamped.toFixed(2).replace(/\.?0+$/, "");
}

function formatDiscountPreviewBadge(
  type: "PERCENT_DISCOUNT" | "FIXED_AMOUNT_DISCOUNT",
  rawInput: string,
): string {
  const trimmed = rawInput.trim();
  const rawVal = Number(trimmed);
  if (!trimmed || !Number.isFinite(rawVal) || rawVal <= 0) {
    return type === "PERCENT_DISCOUNT" ? "-%" : "-0₫";
  }
  if (type === "PERCENT_DISCOUNT") {
    return `-${formatCleanPercent(rawVal)}%`;
  }
  const v = Math.round(rawVal);
  if (v >= 1_000_000 && v % 1_000_000 === 0) return `-${v / 1_000_000}Tr`;
  if (v >= 1_000 && v % 1_000 === 0) return `-${v / 1_000}K`;
  return `-${v.toLocaleString("vi-VN")}₫`;
}

export function VouchersPanel({
  overview,
  onOverviewRefresh,
  onOpenPromotions,
}: {
  overview: AdminOverviewData;
  onOverviewRefresh?: () => void;
  onOpenPromotions?: () => void;
}) {
  const canChain = overview.capabilities.can_manage_chain;
  const canBranch = overview.capabilities.can_manage_branch;

  const [data, setData] = useState<AdminVoucherListResp | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [stores, setStores] = useState<StoreOption[]>([]);
  const [categories, setCategories] = useState<string[]>([]);

  // Create / Edit modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<AdminVoucherItem | null>(null);
  const [couponCode, setCouponCode] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [campaignType, setCampaignType] = useState<"PERCENT_DISCOUNT" | "FIXED_AMOUNT_DISCOUNT">("PERCENT_DISCOUNT");
  const [discountValue, setDiscountValue] = useState("15");
  const [maxDiscount, setMaxDiscount] = useState("");
  const [minSubtotal, setMinSubtotal] = useState("0");
  const [totalClaimLimit, setTotalClaimLimit] = useState("50");
  const [startsAtLocal, setStartsAtLocal] = useState("");
  const [endsAtLocal, setEndsAtLocal] = useState("");
  const [iconKey, setIconKey] = useState<VoucherIconKey>("emerald-percent");
  const [customIconUrl, setCustomIconUrl] = useState<string | null>(null);
  const [uploadingIcon, setUploadingIcon] = useState(false);
  const [isPublicListed, setIsPublicListed] = useState(true);
  const [isFlash, setIsFlash] = useState(false);
  const [conflictPolicy, setConflictPolicy] = useState<"STACKABLE_CAPPED" | "EXCLUSIVE_NO_STACK">("STACKABLE_CAPPED");
  const [locationScope, setLocationScope] = useState<"ALL_LOCATIONS" | "SELECTED_LOCATIONS">("ALL_LOCATIONS");
  const [selectedLocIds, setSelectedLocIds] = useState<string[]>([]);
  const [targetScope, setTargetScope] = useState<VoucherTargetScope>("ALL_CATALOG");
  const [selectedCategories, setSelectedCategories] = useState<string[]>([]);
  const [selectedProducts, setSelectedProducts] = useState<VoucherTargetProduct[]>([]);
  const [prodSearchQuery, setProdSearchQuery] = useState("");
  const [prodSearchResults, setProdSearchResults] = useState<AdminProductRow[]>([]);
  const [prodSearchBusy, setProdSearchBusy] = useState(false);

  const [saving, setSaving] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const discountManuallyEditedRef = useRef(false);

  const loadVouchers = useCallback(
    async (options?: { silent?: boolean }) => {
      if (!options?.silent) {
        setLoading(true);
        setError(null);
      }
      const qs = new URLSearchParams({ status: statusFilter, page_size: "50" });
      if (q.trim()) qs.set("q", q.trim());
      try {
        const res = await adminFetch<AdminVoucherListResp>(
          `/api/v1/commerce/admin/vouchers?${qs.toString()}`,
        );
        setData(res);
      } catch (e) {
        if (!options?.silent) {
          setError(
            e instanceof Error
              ? e.message
              : "Không thể tải danh sách voucher đã phát hành.",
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

  useRealtimeDomains(
    ["promotions_vouchers", "commerce_orders", "sales"],
    useCallback(() => {
      void loadVouchers({ silent: true });
    }, [loadVouchers]),
  );

  useEffect(() => {
    let active = true;
    const qs = new URLSearchParams({ status: statusFilter, page_size: "50" });
    if (q.trim()) qs.set("q", q.trim());
    adminFetch<AdminVoucherListResp>(`/api/v1/commerce/admin/vouchers?${qs.toString()}`)
      .then((res) => {
        if (!active) return;
        setData(res);
        setError(null);
      })
      .catch((e) => {
        if (!active) return;
        setError(e instanceof Error ? e.message : "Không thể tải danh sách voucher đã phát hành.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [q, statusFilter]);

  useEffect(() => {
    Promise.all([
      adminFetch<StoreOption[]>("/api/v1/commerce/admin/stores").catch(() => []),
      adminFetch<{ categories?: string[] }>("/api/v1/commerce/admin/products?page=1&page_size=1").catch(() => ({
        categories: [],
      })),
    ]).then(([storeRes, prodMeta]) => {
      setStores(Array.isArray(storeRes) ? storeRes : []);
      setCategories(Array.isArray(prodMeta.categories) ? prodMeta.categories : []);
    });
  }, []);

  // Debounced live product search inside Modal when targetScope === "PRODUCT"
  useEffect(() => {
    if (!modalOpen || targetScope !== "PRODUCT") return;
    let active = true;
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      setProdSearchBusy(true);
      const qs = new URLSearchParams({
        page: "1",
        page_size: "12",
        published_status: "published",
      });
      if (prodSearchQuery.trim()) qs.set("q", prodSearchQuery.trim());
      adminFetch<AdminProductsResponse>(`/api/v1/commerce/admin/products?${qs.toString()}`, {
        signal: ctrl.signal,
      })
        .then((res) => {
          if (active && !ctrl.signal.aborted) {
            setProdSearchResults(Array.isArray(res.items) ? res.items : []);
          }
        })
        .catch(() => {
          if (active && !ctrl.signal.aborted) setProdSearchResults([]);
        })
        .finally(() => {
          if (active && !ctrl.signal.aborted) setProdSearchBusy(false);
        });
    }, 180);

    return () => {
      active = false;
      window.clearTimeout(timer);
      ctrl.abort();
    };
  }, [modalOpen, targetScope, prodSearchQuery]);

  const iconPresets = useMemo(() => {
    const source = data?.icon_presets?.length ? data.icon_presets : DEFAULT_ICON_PRESETS;
    return source.map((preset) => ({
      ...preset,
      label_vi: SHORT_ICON_LABELS[preset.key] ?? preset.label_vi,
    }));
  }, [data?.icon_presets]);

  const activePreviewIconUrl = useMemo(() => {
    if (iconKey === "custom" && customIconUrl) {
      return customIconUrl;
    }
    return iconPresets.find((p) => p.key === iconKey)?.url ?? DEFAULT_ICON_PRESETS[0].url;
  }, [iconKey, customIconUrl, iconPresets]);

  function switchCampaignType(nextType: "PERCENT_DISCOUNT" | "FIXED_AMOUNT_DISCOUNT") {
    setCampaignType(nextType);
    const curVal = Number(discountValue);
    if (nextType === "PERCENT_DISCOUNT") {
      if (!discountValue.trim() || !Number.isFinite(curVal) || curVal > 100) {
        setDiscountValue("15");
      }
      if (!editing && iconKey === "gold-cash") {
        setIconKey("emerald-percent");
      }
    } else {
      if (!discountValue.trim() || !Number.isFinite(curVal) || curVal <= 100) {
        setDiscountValue("30000");
      }
      if (!editing && iconKey === "emerald-percent") {
        setIconKey("gold-cash");
      }
    }
  }

  function handleSelectIconPreset(key: Exclude<VoucherIconKey, "custom">) {
    setIconKey(key);
    if (!editing) {
      if (key === "emerald-percent" && campaignType !== "PERCENT_DISCOUNT") {
        switchCampaignType("PERCENT_DISCOUNT");
      } else if (key === "gold-cash" && campaignType !== "FIXED_AMOUNT_DISCOUNT") {
        switchCampaignType("FIXED_AMOUNT_DISCOUNT");
      }
    }
  }

  function handleTitleInputChange(nextTitle: string) {
    setTitle(nextTitle);
    if (!editing) {
      const pctMatch = nextTitle.match(/(\d+(?:[.,]\d+)?)\s*%/);
      if (pctMatch) {
        const parsedPct = Number(pctMatch[1].replace(",", "."));
        if (Number.isFinite(parsedPct) && parsedPct > 0 && parsedPct <= 100) {
          setCampaignType("PERCENT_DISCOUNT");
          if (
            !discountManuallyEditedRef.current ||
            !discountValue.trim() ||
            Number(discountValue) > 100
          ) {
            setDiscountValue(formatCleanPercent(parsedPct));
          }
          if (iconKey === "gold-cash") {
            setIconKey("emerald-percent");
          }
        }
      }
    }
  }

  function toggleCategoryTarget(catName: string) {
    setSelectedCategories((prev) =>
      prev.includes(catName) ? prev.filter((c) => c !== catName) : [...prev, catName],
    );
  }

  function toggleProductTarget(row: AdminProductRow) {
    setSelectedProducts((prev) => {
      if (prev.some((p) => p.product_id === row.product_id)) {
        return prev.filter((p) => p.product_id !== row.product_id);
      }
      const primaryMedia = row.media.find((m) => m.is_primary) ?? row.media[0];
      return [
        ...prev,
        {
          product_id: row.product_id,
          sku: row.sku,
          product_code: row.product_code,
          product_name: row.product_name,
          selling_price_vnd: row.selling_price_vnd,
          thumbnail_url: primaryMedia?.thumbnail_url ?? null,
        },
      ];
    });
  }

  function openCreateModal() {
    const now = new Date();
    const plus7d = new Date(now.getTime() + 7 * 24 * 60 * 60 * 1000);
    discountManuallyEditedRef.current = false;
    setEditing(null);
    setCouponCode("");
    setTitle("");
    setDescription("");
    setCampaignType("PERCENT_DISCOUNT");
    setDiscountValue("15");
    setMaxDiscount("");
    setMinSubtotal("0");
    setTotalClaimLimit("50");
    setStartsAtLocal(toVietnamDatetimeLocal(now));
    setEndsAtLocal(toVietnamDatetimeLocal(plus7d));
    setIconKey("emerald-percent");
    setCustomIconUrl(null);
    setIsPublicListed(true);
    setIsFlash(false);
    setConflictPolicy("STACKABLE_CAPPED");
    setLocationScope(canChain ? "ALL_LOCATIONS" : "SELECTED_LOCATIONS");
    setSelectedLocIds(!canChain && stores.length > 0 ? [stores[0].location_id] : []);
    setTargetScope("ALL_CATALOG");
    setSelectedCategories([]);
    setSelectedProducts([]);
    setProdSearchQuery("");
    setModalError(null);
    setModalOpen(true);
  }

  function openEditModal(item: AdminVoucherItem) {
    discountManuallyEditedRef.current = true;
    setEditing(item);
    setCouponCode(item.coupon_code);
    setTitle(item.title);
    setDescription(item.description ?? "");
    setCampaignType(item.campaign_type);
    setDiscountValue(String(item.discount_value));
    setMaxDiscount(item.max_discount_amount_vnd != null ? String(item.max_discount_amount_vnd) : "");
    setMinSubtotal(String(item.min_order_subtotal_vnd ?? 0));
    setTotalClaimLimit(String(item.total_claim_limit ?? Math.max(10, item.claimed_count + 10)));
    setStartsAtLocal(toVietnamDatetimeLocal(item.starts_at));
    setEndsAtLocal(toVietnamDatetimeLocal(item.ends_at));
    setIconKey(item.icon_key || "emerald-percent");
    setCustomIconUrl(item.custom_icon_url);
    setIsPublicListed(item.is_public_listed);
    setIsFlash(item.is_flash);
    setConflictPolicy(item.conflict_policy === "EXCLUSIVE_NO_STACK" ? "EXCLUSIVE_NO_STACK" : "STACKABLE_CAPPED");
    setLocationScope(item.location_scope_mode);
    setSelectedLocIds(item.locations.map((l) => l.location_id));
    setTargetScope(item.target_scope_mode ?? "ALL_CATALOG");
    setSelectedCategories(item.target_categories ?? []);
    setSelectedProducts(item.target_products ?? []);
    setProdSearchQuery("");
    setModalError(null);
    setModalOpen(true);
  }

  function applyDurationPreset(hours: number, flashFlag: boolean) {
    const start = startsAtLocal ? new Date(fromVietnamDatetimeLocal(startsAtLocal)) : new Date();
    const base = Number.isNaN(start.getTime()) ? new Date() : start;
    if (!startsAtLocal) setStartsAtLocal(toVietnamDatetimeLocal(base));
    const end = new Date(base.getTime() + hours * 60 * 60 * 1000);
    setEndsAtLocal(toVietnamDatetimeLocal(end));
    setIsFlash(flashFlag);
    if (flashFlag) setIconKey("flash-lightning");
  }

  function generateQuickCode() {
    const prefix = isFlash ? "FLASH" : campaignType === "PERCENT_DISCOUNT" ? "GIAM" : "UUDAI";
    const num = Math.max(1, Math.round(Number(discountValue) || 15));
    const suffix =
      campaignType === "PERCENT_DISCOUNT"
        ? `${Math.min(100, num)}PT`
        : num >= 1000
          ? `${Math.round(num / 1000)}K`
          : `${num}`;
    const rand = Math.random().toString(36).slice(2, 5).toUpperCase();
    setCouponCode(sanitizeCouponCode(`${prefix}${suffix}${rand}`));
  }

  async function handleIconUpload(file: File) {
    setModalError(null);
    if (file.size > 2 * 1024 * 1024) {
      setModalError("Ảnh biểu tượng không được vượt quá 2 MB (PNG, JPG hoặc WebP).");
      return;
    }
    setUploadingIcon(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch("/api/v1/commerce/admin/vouchers/icon-upload", {
        method: "POST",
        credentials: "same-origin",
        body: fd,
      });
      const json = (await res.json().catch(() => null)) as { url?: string; message?: string } | null;
      if (!res.ok || !json?.url) {
        throw new Error(json?.message || "Không thể tải ảnh biểu tượng lên máy chủ.");
      }
      setCustomIconUrl(json.url);
      setIconKey("custom");
    } catch (e) {
      setModalError(e instanceof Error ? e.message : "Tải ảnh biểu tượng thất bại.");
    } finally {
      setUploadingIcon(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setModalError(null);
    const cleanedCode = sanitizeCouponCode(couponCode);
    if (!editing && cleanedCode.length < 3) {
      setModalError("Mã voucher cần tối thiểu 3 ký tự (chữ in hoa không dấu và số).");
      return;
    }
    if (title.trim().length < 3) {
      setModalError("Vui lòng nhập tiêu đề hiển thị voucher rõ ràng.");
      return;
    }
    const discVal = Number(discountValue);
    if (!Number.isFinite(discVal) || discVal <= 0) {
      setModalError("Giá trị giảm phải lớn hơn 0.");
      return;
    }
    if (campaignType === "PERCENT_DISCOUNT" && discVal > 100) {
      setModalError("Phần trăm giảm giá tối đa là 100%.");
      return;
    }
    if (targetScope === "CATEGORY" && selectedCategories.length === 0) {
      setModalError("Vui lòng chọn ít nhất một danh mục sản phẩm áp dụng.");
      return;
    }
    if (targetScope === "PRODUCT" && selectedProducts.length === 0) {
      setModalError("Vui lòng chọn ít nhất một sản phẩm cụ thể áp dụng.");
      return;
    }
    const limitVal = Math.round(Number(totalClaimLimit));
    if (!Number.isFinite(limitVal) || limitVal < 1) {
      setModalError("Số lượng mã phát hành phải là số nguyên lớn hơn hoặc bằng 1.");
      return;
    }
    const startIso = fromVietnamDatetimeLocal(startsAtLocal);
    const endIso = fromVietnamDatetimeLocal(endsAtLocal);
    if (!startIso || !endIso || new Date(endIso) <= new Date(startIso)) {
      setModalError("Thời gian kết thúc phải sau thời gian bắt đầu.");
      return;
    }
    if (locationScope === "SELECTED_LOCATIONS" && selectedLocIds.length === 0) {
      setModalError("Vui lòng chọn ít nhất một chi nhánh áp dụng.");
      return;
    }
    if (iconKey === "custom" && !customIconUrl) {
      setModalError("Vui lòng tải ảnh biểu tượng riêng hoặc chọn một biểu tượng 3D có sẵn.");
      return;
    }

    setSaving(true);
    try {
      const commonBody = {
        title: title.trim(),
        description: description.trim() || null,
        campaign_type: campaignType,
        discount_value: discVal,
        max_discount_amount_vnd:
          campaignType === "PERCENT_DISCOUNT" && maxDiscount.trim() && Number(maxDiscount) > 0
            ? Math.round(Number(maxDiscount))
            : null,
        min_order_subtotal_vnd: Math.max(0, Math.round(Number(minSubtotal) || 0)),
        total_claim_limit: limitVal,
        starts_at: startIso,
        ends_at: endIso,
        icon_key: iconKey,
        custom_icon_url: iconKey === "custom" ? customIconUrl : null,
        is_public_listed: isPublicListed,
        is_flash: isFlash,
        conflict_policy: conflictPolicy,
        location_scope_mode: locationScope,
        location_ids: locationScope === "SELECTED_LOCATIONS" ? selectedLocIds : [],
        target_scope_mode: targetScope,
        category_names: targetScope === "CATEGORY" ? selectedCategories : [],
        product_refs: targetScope === "PRODUCT" ? selectedProducts.map((p) => p.product_id) : [],
      };

      if (editing) {
        await adminFetch(`/api/v1/commerce/admin/vouchers/${encodeURIComponent(editing.coupon_id)}`, {
          method: "PATCH",
          body: JSON.stringify(commonBody),
        });
        setNotice(`Đã cập nhật voucher ${editing.coupon_code} thành công.`);
      } else {
        await adminFetch("/api/v1/commerce/admin/vouchers", {
          method: "POST",
          body: JSON.stringify({
            coupon_code: cleanedCode,
            status: "ACTIVE",
            ...commonBody,
          }),
        });
        setNotice(`Đã phát hành voucher ${cleanedCode} (${limitVal} mã) lên cửa hàng trực tuyến.`);
      }
      setModalOpen(false);
      await loadVouchers();
      onOverviewRefresh?.();
    } catch (err) {
      setModalError(err instanceof Error ? err.message : "Không thể lưu voucher.");
    } finally {
      setSaving(false);
    }
  }

  async function handleStatusAction(item: AdminVoucherItem, action: "ACTIVATE" | "PAUSE" | "END_NOW") {
    if (
      action === "END_NOW" &&
      !window.confirm(`Xác nhận kết thúc sớm voucher ${item.coupon_code}? Voucher sẽ lập tức biến mất khỏi trang bán hàng.`)
    ) {
      return;
    }
    setError(null);
    setNotice(null);
    try {
      await adminFetch(`/api/v1/commerce/admin/vouchers/${encodeURIComponent(item.coupon_id)}/status`, {
        method: "POST",
        body: JSON.stringify({ action }),
      });
      setNotice(
        action === "ACTIVATE"
          ? `Đã mở lại phát hành voucher ${item.coupon_code}.`
          : action === "PAUSE"
            ? `Đã tạm dừng voucher ${item.coupon_code} (đã ẩn khỏi trang bán hàng).`
            : `Đã kết thúc sớm voucher ${item.coupon_code}.`,
      );
      await loadVouchers();
      onOverviewRefresh?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể thay đổi trạng thái voucher.");
    }
  }

  const previewDiscountBadge = formatDiscountPreviewBadge(campaignType, discountValue);
  const previewMinVnd = Math.max(0, Math.round(Number(minSubtotal) || 0));
  const previewMaxVnd =
    campaignType === "PERCENT_DISCOUNT" && Number(maxDiscount) > 0 ? Math.round(Number(maxDiscount)) : null;
  const previewEndText = endsAtLocal
    ? formatVnDateTimeCompact(fromVietnamDatetimeLocal(endsAtLocal))
    : "28/12 23:59";

  const previewScopeSummary = useMemo(() => {
    const rawPct = Number(discountValue);
    const pctText = Number.isFinite(rawPct) && rawPct > 0 ? `${formatCleanPercent(rawPct)}%` : "%";
    const parts: string[] = [];
    if (campaignType === "PERCENT_DISCOUNT") {
      if (targetScope === "CATEGORY" && selectedCategories.length > 0) {
        parts.push(
          `Giảm ${pctText} nhóm ${selectedCategories[0]}` +
            (selectedCategories.length > 1 ? ` (+${selectedCategories.length - 1})` : ""),
        );
      } else if (targetScope === "PRODUCT") {
        parts.push(
          selectedProducts.length > 1
            ? `Giảm ${pctText} cho ${selectedProducts.length} sản phẩm áp dụng`
            : `Giảm ${pctText} cho sản phẩm áp dụng`,
        );
      } else {
        parts.push(`Giảm ${pctText} giá trị sản phẩm`);
      }
    } else if (targetScope === "CATEGORY" && selectedCategories.length > 0) {
      parts.push(
        `Áp dụng nhóm ${selectedCategories[0]}` +
          (selectedCategories.length > 1 ? ` (+${selectedCategories.length - 1})` : ""),
      );
    } else if (targetScope === "PRODUCT") {
      parts.push(
        selectedProducts.length > 0
          ? `Áp dụng ${selectedProducts.length} sản phẩm chỉ định`
          : "Áp dụng sản phẩm chỉ định",
      );
    }
    parts.push(previewMinVnd > 0 ? `Đơn từ ${formatVnd(previewMinVnd)}` : "Mọi đơn hàng");
    if (previewMaxVnd) parts.push(`Tối đa ${formatVnd(previewMaxVnd)}`);
    parts.push(`HSD ${previewEndText}`);
    return parts.join(" · ");
  }, [
    campaignType,
    discountValue,
    targetScope,
    selectedCategories,
    selectedProducts,
    previewMinVnd,
    previewMaxVnd,
    previewEndText,
  ]);

  return (
    <div className="space-y-4">
      {/* Header & Clean Separation Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-extrabold text-[#0E2419]">
            <Ticket className="h-5 w-5 text-[#15803D]" aria-hidden="true" />
            Phát hành Voucher
          </h2>
          <p className="text-xs text-[#475569]">
            Phát hành mã giảm theo % giá trị sản phẩm hoặc tiền cố định theo giới hạn số lượng &amp; khung giờ chính xác. Khách hàng chỉ thấy nút Lưu / Đã lưu / Hết lượt — tuyệt đối ẩn số lượng còn lại.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {onOpenPromotions ? (
            <button
              type="button"
              onClick={onOpenPromotions}
              className="inline-flex h-9 items-center gap-1.5 whitespace-nowrap rounded-xl border border-[#CBD5E1] bg-white px-3 text-xs font-semibold text-[#334155] transition hover:bg-[#F8FAFC]"
            >
              <Percent className="h-3.5 w-3.5 text-[#DC2626]" aria-hidden="true" />
              Giảm giá trực tiếp trên SP
            </button>
          ) : null}
          {canBranch ? (
            <button
              type="button"
              data-testid="admin-voucher-create-btn"
              onClick={openCreateModal}
              className="inline-flex h-9 items-center gap-1.5 whitespace-nowrap rounded-xl bg-[#15803D] px-3.5 text-xs font-bold text-white shadow-xs transition hover:bg-[#126B32]"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Phát hành Voucher mới
            </button>
          ) : null}
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
          <p className="text-xs font-medium text-[#64748B]">Đang phát hành</p>
          <p className="mt-1 text-2xl font-bold tabular-nums text-[#15803D]">{data?.summary.running ?? 0}</p>
          <p className="mt-0.5 text-[11px] text-[#64748B]">
            Sắp mở: {data?.summary.scheduled ?? 0} · Đã hết mã: {data?.summary.exhausted ?? 0}
          </p>
        </div>
        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
          <p className="text-xs font-medium text-[#64748B]">Tổng mã khách đã lưu</p>
          <p className="mt-1 text-2xl font-bold tabular-nums text-[#0E2419]">
            {(data?.summary.total_claimed ?? 0).toLocaleString("vi-VN")}
          </p>
          <p className="mt-0.5 text-[11px] text-[#64748B]">Chỉ hiển thị cho quản trị viên</p>
        </div>
        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
          <p className="text-xs font-medium text-[#64748B]">Đã dùng thanh toán</p>
          <p className="mt-1 text-2xl font-bold tabular-nums text-[#0F766E]">
            {(data?.summary.total_redeemed ?? 0).toLocaleString("vi-VN")}
          </p>
          <p className="mt-0.5 text-[11px] text-[#64748B]">Đơn đã xác nhận thanh toán</p>
        </div>
        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
          <p className="text-xs font-medium text-[#64748B]">Tạm dừng / Hết hạn</p>
          <p className="mt-1 text-2xl font-bold tabular-nums text-[#475569]">
            {(data?.summary.paused ?? 0) + (data?.summary.expired ?? 0)}
          </p>
          <p className="mt-0.5 text-[11px] text-[#64748B]">Đã tự gỡ khỏi trang bán hàng</p>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-[#E3EDE7] bg-white p-3">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#64748B]" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Tìm theo mã voucher hoặc tên chương trình…"
            className="h-10 w-full rounded-xl border border-[#CBD5E1] bg-white pl-8 pr-3 text-base text-[#0E2419] focus:border-[#15803D] focus:outline-none sm:h-9 sm:text-xs"
          />
        </div>
        <div className="flex flex-wrap items-center gap-1">
          {(
            [
              ["ALL", "Tất cả"],
              ["RUNNING", "Đang phát hành"],
              ["SCHEDULED", "Sắp mở"],
              ["EXHAUSTED", "Đã hết mã"],
              ["PAUSED", "Tạm dừng"],
              ["EXPIRED", "Đã hết hạn"],
            ] as const
          ).map(([val, lbl]) => (
            <button
              key={val}
              type="button"
              onClick={() => setStatusFilter(val)}
              className={`h-8 whitespace-nowrap rounded-lg px-2.5 text-xs font-semibold transition ${
                statusFilter === val
                  ? "bg-[#15803D] text-white"
                  : "border border-[#E3EDE7] bg-[#F7FAF8] text-[#334155] hover:bg-[#EFF8F2]"
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>
      </div>

      {notice ? (
        <div className="flex items-center justify-between gap-2 rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] px-4 py-2.5 text-xs font-semibold text-[#0B5329]">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} aria-label="Đóng thông báo">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      ) : null}

      {error ? (
        <div className="flex items-center gap-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs font-semibold text-[#B91C1C]">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      {/* Table (Desktop/Tablet) + Stacked Cards (Mobile < 768px) */}
      <div className="rda-table-container rounded-2xl border border-[#E3EDE7] bg-white">
        {loading && !data ? (
          <div className="flex items-center justify-center gap-2 p-10 text-xs text-[#64748B]">
            <Loader2 className="h-4 w-4 animate-spin text-[#15803D]" />
            Đang tải danh sách voucher…
          </div>
        ) : !data || data.items.length === 0 ? (
          <div className="p-10 text-center">
            <Ticket className="mx-auto h-9 w-9 text-[#94A3B8]" />
            <p className="mt-2 text-sm font-bold text-[#0E2419]">Chưa có voucher nào phù hợp bộ lọc</p>
            <p className="mt-1 text-xs text-[#64748B]">
              Tạo đợt phát hành Voucher đầu tiên với giới hạn số lượng và khung giờ chính xác để khách lưu ngay trên trang bán hàng.
            </p>
          </div>
        ) : (
          <>
            {/* Desktop / Tablet Auto-Fit Table */}
            <div className="rda-table-scroll hidden md:block">
              <table className="rda-table w-full text-left text-xs" data-testid="admin-vouchers-table">
                <thead className="border-b border-[#E3EDE7] bg-[#F7FAF8] text-[11px] font-bold text-[#475569]">
                  <tr>
                    <th className="col-hug px-3.5 py-3">Biểu tượng &amp; Mã</th>
                    <th className="col-fluid px-3.5 py-3">Chương trình &amp; Phạm vi áp dụng</th>
                    <th className="col-hug px-3.5 py-3">Mức giảm</th>
                    <th className="col-identity px-3.5 py-3">Khung thời gian</th>
                    <th className="col-identity px-3.5 py-3">Tiến độ phát hành</th>
                    <th className="col-hug px-3.5 py-3">Trạng thái</th>
                    <th className="col-hug px-3.5 py-3 text-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EEF5F0]">
                  {data.items.map((item) => {
                    const rt = RUNTIME_BADGES[item.runtime_state] ?? RUNTIME_BADGES.PAUSED;
                    const limit = item.total_claim_limit ?? 0;
                    const pct = limit > 0 ? Math.min(100, Math.round((item.claimed_count / limit) * 100)) : 0;
                    const scopeMode = item.target_scope_mode ?? "ALL_CATALOG";
                    const tCats = item.target_categories ?? [];
                    const tProds = item.target_products ?? [];

                    return (
                      <tr key={item.coupon_id} className="align-middle hover:bg-[#F7FAF8]/70">
                        <td className="col-hug px-3.5 py-3">
                          <div className="flex items-center gap-2.5">
                            <div className="product-media-stage flex h-11 w-11 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-[#DCECE2] p-1">
                              {/* eslint-disable-next-line @next/next/no-img-element */}
                              <img
                                src={item.icon_url}
                                alt={item.title}
                                className="h-full w-full object-contain"
                                loading="lazy"
                              />
                            </div>
                            <div className="min-w-0">
                              <span className="rda-pill font-mono text-xs font-extrabold tracking-wide text-[#0E2419]">
                                {item.coupon_code}
                              </span>
                              <div className="mt-0.5 flex items-center gap-1">
                                {item.is_flash ? (
                                  <span className="rda-badge bg-[#FEF3C7] text-[#92400E]">
                                    <Zap className="h-2.5 w-2.5" />
                                    Giờ vàng
                                  </span>
                                ) : null}
                                {!item.is_public_listed ? (
                                  <span className="rda-badge bg-slate-100 text-slate-600">Mã kín</span>
                                ) : null}
                              </div>
                            </div>
                          </div>
                        </td>
                        <td className="col-fluid px-3.5 py-3">
                          <p className="font-bold text-[#0E2419]">{item.title}</p>
                          <p className="mt-0.5 text-[11px] text-[#5D7367]">
                            {item.min_order_subtotal_vnd > 0
                              ? `Đơn từ ${formatVnd(item.min_order_subtotal_vnd)}`
                              : "Mọi đơn hàng"}
                            {item.max_discount_amount_vnd
                              ? ` · Tối đa ${formatVnd(item.max_discount_amount_vnd)}`
                              : item.campaign_type === "PERCENT_DISCOUNT"
                                ? " · Không trần tối đa"
                                : ""}
                          </p>
                          <div className="mt-1 flex flex-wrap gap-1">
                            {scopeMode === "CATEGORY" ? (
                              <span
                                title={tCats.join(", ")}
                                className="rda-badge border border-[#B7E4C7] bg-[#E9F7EE] text-[#0B5329]"
                              >
                                Danh mục: {tCats[0] || "Đã chọn"}
                                {tCats.length > 1 ? ` (+${tCats.length - 1})` : ""}
                              </span>
                            ) : scopeMode === "PRODUCT" ? (
                              <span
                                title={tProds.map((p) => p.product_name).join(", ")}
                                className="rda-badge border border-[#B7E4C7] bg-[#E9F7EE] text-[#0B5329]"
                              >
                                {tProds.length} sản phẩm chỉ định
                              </span>
                            ) : (
                              <span className="rda-badge border border-[#DCECE2] bg-[#F7FAF8] text-[#3E5649]">
                                Tất cả sản phẩm
                              </span>
                            )}
                            {item.location_scope_mode === "ALL_LOCATIONS" ? (
                              <span className="rda-badge border border-[#DCECE2] bg-[#F7FAF8] text-[#3E5649]">
                                Toàn chuỗi
                              </span>
                            ) : (
                              <>
                                {item.locations.slice(0, 2).map((l) => (
                                  <span
                                    key={l.location_id}
                                    className="rda-badge border border-[#DCECE2] bg-[#F7FAF8] text-[#3E5649]"
                                  >
                                    {l.location_name}
                                  </span>
                                ))}
                                {item.locations.length > 2 ? (
                                  <span
                                    title={item.locations.map((l) => l.location_name).join(", ")}
                                    className="rda-badge border border-[#B7E4C7] bg-[#E9F7EE] text-[#0B5329]"
                                  >
                                    +{item.locations.length - 2} chi nhánh
                                  </span>
                                ) : null}
                              </>
                            )}
                          </div>
                        </td>
                        <td className="col-hug px-3.5 py-3">
                          <span className="rda-badge bg-[#E9F7EE] text-xs font-extrabold text-[#0B5329]">
                            {item.discount_badge_vi}
                          </span>
                        </td>
                        <td className="col-identity px-3.5 py-3 tabular-nums">
                          <div className="whitespace-nowrap font-semibold text-[#0E2419]">
                            {formatVnDateTimeShort(item.starts_at)}
                          </div>
                          <div className="mt-0.5 whitespace-nowrap text-[11px] text-[#5D7367]">
                            → {formatVnDateTimeShort(item.ends_at)}
                          </div>
                        </td>
                        <td className="col-identity px-3.5 py-3 tabular-nums">
                          <div className="flex items-center justify-between gap-2 whitespace-nowrap text-[11px] font-bold text-[#0E2419]">
                            <span>
                              Đã lưu: {item.claimed_count} / {limit || "∞"}
                            </span>
                            {limit > 0 ? <span className="text-[#5D7367]">{pct}%</span> : null}
                          </div>
                          {limit > 0 ? (
                            <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-[#E3EDE7]">
                              <div
                                className={`h-full rounded-full transition-all ${
                                  pct >= 100 ? "bg-[#EA580C]" : "bg-[#15803D]"
                                }`}
                                style={{ width: `${pct}%` }}
                              />
                            </div>
                          ) : null}
                          <div className="mt-1 whitespace-nowrap text-[11px] text-[#5D7367]">
                            Đã thanh toán: <strong className="text-[#0F766E]">{item.redeemed_count}</strong>
                            {item.in_pending_orders_count > 0
                              ? ` · Chờ TT: ${item.in_pending_orders_count}`
                              : ""}
                          </div>
                        </td>
                        <td className="col-hug px-3.5 py-3">
                          <span className={`rda-badge border ${rt.cls}`}>{rt.label}</span>
                        </td>
                        <td className="col-hug px-3.5 py-3 text-right">
                          {canBranch ? (
                            <div className="inline-flex items-center justify-end gap-1 whitespace-nowrap">
                              <button
                                type="button"
                                onClick={() => openEditModal(item)}
                                title="Chỉnh sửa / Tăng số lượng / Gia hạn"
                                className="inline-flex h-8 items-center gap-1 whitespace-nowrap rounded-lg border border-[#CBD5E1] bg-white px-2.5 text-[11px] font-semibold text-[#334155] hover:bg-[#F8FAFC]"
                              >
                                <Edit3 className="h-3 w-3" />
                                Sửa
                              </button>
                              {item.runtime_state === "PAUSED" ? (
                                <button
                                  type="button"
                                  onClick={() => void handleStatusAction(item, "ACTIVATE")}
                                  title="Mở lại phát hành"
                                  className="inline-flex h-8 items-center gap-1 whitespace-nowrap rounded-lg border border-[#B7E4C7] bg-[#E9F7EE] px-2.5 text-[11px] font-semibold text-[#15803D] hover:bg-[#DCFCE7]"
                                >
                                  <Play className="h-3 w-3" />
                                  Mở lại
                                </button>
                              ) : item.runtime_state === "RUNNING" ||
                                item.runtime_state === "SCHEDULED" ||
                                item.runtime_state === "EXHAUSTED" ? (
                                <>
                                  <button
                                    type="button"
                                    onClick={() => void handleStatusAction(item, "PAUSE")}
                                    title="Tạm dừng"
                                    className="inline-flex h-8 items-center gap-1 whitespace-nowrap rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-2.5 text-[11px] font-semibold text-[#92400E] hover:bg-amber-100"
                                  >
                                    <Pause className="h-3 w-3" />
                                    Tạm dừng
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => void handleStatusAction(item, "END_NOW")}
                                    title="Kết thúc sớm"
                                    className="inline-flex h-8 items-center gap-1 whitespace-nowrap rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-2 text-[11px] font-semibold text-[#B91C1C] hover:bg-red-100"
                                  >
                                    <Square className="h-3 w-3" />
                                    Kết thúc
                                  </button>
                                </>
                              ) : null}
                            </div>
                          ) : (
                            <span className="text-[11px] text-[#94A3B8]">Chỉ xem</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Mobile Stacked Voucher Cards (< 768px) */}
            <div className="divide-y divide-[#EEF5F0] md:hidden">
              {data.items.map((item) => {
                const rt = RUNTIME_BADGES[item.runtime_state] ?? RUNTIME_BADGES.PAUSED;
                const limit = item.total_claim_limit ?? 0;
                return (
                  <div key={item.coupon_id} className="space-y-2.5 p-3.5 text-xs">
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <div className="product-media-stage flex h-11 w-11 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-[#DCECE2] p-1">
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img src={item.icon_url} alt={item.title} className="h-full w-full object-contain" />
                        </div>
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-mono text-xs font-extrabold text-[#0E2419]">{item.coupon_code}</span>
                            <span className="rda-badge bg-[#E9F7EE] font-extrabold text-[#0B5329]">
                              {item.discount_badge_vi}
                            </span>
                          </div>
                          <p className="mt-0.5 font-bold text-[#0E2419]">{item.title}</p>
                        </div>
                      </div>
                      <span className={`rda-badge shrink-0 border ${rt.cls}`}>{rt.label}</span>
                    </div>
                    <div className="grid grid-cols-2 gap-2 rounded-xl bg-[#F7FAF8] p-2.5 text-[11px] tabular-nums">
                      <div>
                        <span className="text-[#64748B]">Hiệu lực</span>
                        <p className="font-semibold text-[#0E2419]">{formatVnDateTimeCompact(item.starts_at)}</p>
                        <p className="text-[#5D7367]">→ {formatVnDateTimeCompact(item.ends_at)}</p>
                      </div>
                      <div>
                        <span className="text-[#64748B]">Tiến độ</span>
                        <p className="font-bold text-[#0E2419]">
                          Lưu: {item.claimed_count} / {limit || "∞"}
                        </p>
                        <p className="text-[#0F766E]">Đã TT: {item.redeemed_count}</p>
                      </div>
                    </div>
                    {canBranch ? (
                      <div className="flex flex-wrap gap-1.5">
                        <button
                          type="button"
                          onClick={() => openEditModal(item)}
                          className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#CBD5E1] bg-white px-2.5 text-[11px] font-semibold text-[#334155]"
                        >
                          <Edit3 className="h-3 w-3" /> Sửa / Gia hạn
                        </button>
                        {item.runtime_state === "PAUSED" ? (
                          <button
                            type="button"
                            onClick={() => void handleStatusAction(item, "ACTIVATE")}
                            className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#B7E4C7] bg-[#E9F7EE] px-2.5 text-[11px] font-semibold text-[#15803D]"
                          >
                            <Play className="h-3 w-3" /> Mở lại
                          </button>
                        ) : item.runtime_state === "RUNNING" || item.runtime_state === "SCHEDULED" ? (
                          <button
                            type="button"
                            onClick={() => void handleStatusAction(item, "PAUSE")}
                            className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-2.5 text-[11px] font-semibold text-[#92400E]"
                          >
                            <Pause className="h-3 w-3" /> Tạm dừng
                          </button>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          </>
        )}
      </div>

      {/* Create / Edit Voucher Modal — Mobile Bottom-Sheet + Spacious max-w-5xl on Desktop */}
      {modalOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-[#0E2419]/55 p-0 backdrop-blur-[2px] sm:items-center sm:p-5"
          role="dialog"
          aria-modal="true"
          aria-labelledby="voucher-modal-title"
          data-testid="admin-voucher-modal"
        >
          <div className="flex max-h-[94dvh] w-full max-w-5xl flex-col overflow-hidden rounded-t-2xl border border-[#DCECE2] bg-white shadow-2xl sm:max-h-[92vh] sm:rounded-2xl">
            <div className="flex shrink-0 items-center justify-between gap-3 border-b border-[#E3EDE7] bg-[#F7FAF8] px-4 py-3.5 sm:px-5">
              <div className="flex min-w-0 items-center gap-2">
                <Ticket className="h-5 w-5 shrink-0 text-[#15803D]" aria-hidden="true" />
                <h3 id="voucher-modal-title" className="truncate text-sm font-extrabold text-[#0E2419] sm:text-base">
                  {editing ? `Chỉnh sửa Voucher ${editing.coupon_code}` : "Phát hành Voucher giới hạn mới"}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-[#64748B] hover:bg-[#E3EDE7] hover:text-[#0E2419]"
                aria-label="Đóng hộp thoại"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={(e) => void handleSubmit(e)} className="flex min-h-0 flex-1 flex-col overflow-hidden">
              <div className="flex-1 overflow-y-auto p-4 sm:p-5">
                <div className="grid gap-6 lg:grid-cols-[1.45fr_0.95fr]">
                {/* Left: Configuration Inputs */}
                <div className="space-y-4 text-xs">
                  {/* 1. Visual 3D Icon Gallery Picker — Crisp 1-line non-truncated labels */}
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <label className="font-bold text-[#0E2419]">1. Chọn biểu tượng voucher 3D</label>
                      <button
                        type="button"
                        disabled={uploadingIcon}
                        onClick={() => fileInputRef.current?.click()}
                        className="inline-flex items-center gap-1 rounded-lg border border-[#B7E4C7] bg-[#E9F7EE] px-2.5 py-1 text-[11px] font-semibold text-[#15803D] hover:bg-[#DCFCE7] disabled:opacity-50"
                      >
                        {uploadingIcon ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : (
                          <Upload className="h-3 w-3" />
                        )}
                        Tải ảnh biểu tượng riêng (≤ 2 MB)
                      </button>
                      <input
                        ref={fileInputRef}
                        type="file"
                        accept="image/png,image/jpeg,image/webp"
                        className="hidden"
                        onChange={(ev) => {
                          const f = ev.target.files?.[0];
                          if (f) void handleIconUpload(f);
                        }}
                      />
                    </div>
                    <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
                      {iconPresets.map((preset) => {
                        const selected = iconKey === preset.key;
                        return (
                          <button
                            key={preset.key}
                            type="button"
                            data-testid={`admin-voucher-icon-${preset.key}`}
                            onClick={() => handleSelectIconPreset(preset.key)}
                            className={`relative flex flex-col items-center rounded-xl border px-1.5 py-2 text-center transition ${
                              selected
                                ? "border-[#15803D] bg-[#E9F7EE] ring-2 ring-[#15803D]/25"
                                : "border-[#E3EDE7] bg-white hover:border-[#B7E4C7] hover:bg-[#F7FAF8]"
                            }`}
                          >
                            {selected ? (
                              <span className="absolute right-1 top-1 flex h-4 w-4 items-center justify-center rounded-full bg-[#15803D] text-white">
                                <Check className="h-2.5 w-2.5" />
                              </span>
                            ) : null}
                            <div className="product-media-stage flex h-11 w-11 items-center justify-center overflow-hidden rounded-lg p-1">
                              {/* eslint-disable-next-line @next/next/no-img-element */}
                              <img src={preset.url} alt={preset.label_vi} className="h-full w-full object-contain" />
                            </div>
                            <span className="mt-1.5 whitespace-nowrap text-[11px] font-bold text-[#0E2419]">
                              {preset.label_vi}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                    {customIconUrl ? (
                      <button
                        type="button"
                        onClick={() => setIconKey("custom")}
                        className={`flex w-full items-center gap-2.5 rounded-xl border p-2 text-left transition ${
                          iconKey === "custom"
                            ? "border-[#15803D] bg-[#E9F7EE] ring-2 ring-[#15803D]/25"
                            : "border-[#E3EDE7] bg-white"
                        }`}
                      >
                        <div className="product-media-stage flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-lg p-1">
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img src={customIconUrl} alt="Biểu tượng riêng" className="h-full w-full object-contain" />
                        </div>
                        <div className="min-w-0 flex-1">
                          <p className="font-bold text-[#0E2419]">Biểu tượng riêng đã tải lên</p>
                          <p className="text-[11px] text-[#5D7367]">Đã kiểm tra định dạng ảnh an toàn</p>
                        </div>
                        <ImagePlus className="h-4 w-4 text-[#15803D]" />
                      </button>
                    ) : null}
                  </div>

                  {/* Code & Title */}
                  <div className="grid gap-3 sm:grid-cols-2">
                    <label className="block">
                      <span className="font-bold text-[#0E2419]">Mã Voucher *</span>
                      <div className="mt-1 flex gap-1.5">
                        <input
                          required
                          disabled={Boolean(editing)}
                          data-testid="admin-voucher-code-input"
                          value={couponCode}
                          onChange={(e) => setCouponCode(sanitizeCouponCode(e.target.value))}
                          placeholder="VD: GIAM15PT"
                          className="h-10 min-w-0 flex-1 rounded-xl border border-[#CBD5E1] px-3 font-mono text-base font-bold uppercase text-[#0E2419] focus:border-[#15803D] focus:outline-none disabled:bg-slate-100 sm:h-9 sm:text-xs"
                        />
                        {!editing ? (
                          <button
                            type="button"
                            onClick={generateQuickCode}
                            className="h-9 whitespace-nowrap rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] px-2.5 text-[11px] font-bold text-[#15803D] hover:bg-[#DCFCE7]"
                          >
                            Sinh mã
                          </button>
                        ) : null}
                      </div>
                    </label>
                    <label className="block">
                      <span className="font-bold text-[#0E2419]">Tiêu đề hiển thị *</span>
                      <input
                        required
                        data-testid="admin-voucher-title-input"
                        value={title}
                        onChange={(e) => handleTitleInputChange(e.target.value)}
                        placeholder="VD: Giảm 15% giá trị sản phẩm cho mọi đơn"
                        className="mt-1 h-10 w-full rounded-xl border border-[#CBD5E1] px-3 text-base text-[#0E2419] focus:border-[#15803D] focus:outline-none sm:h-9 sm:text-xs"
                      />
                    </label>
                  </div>

                  {/* 2. Big 50/50 Visual Discount Mode Selector + Quick Chips */}
                  <div className="space-y-3 rounded-xl border border-[#DCECE2] bg-[#FAFDFB] p-3.5">
                    <span className="block font-extrabold text-[#0E2419]">
                      2. Hình thức &amp; Mức giảm giá
                    </span>

                    <div className="grid gap-2.5 sm:grid-cols-2">
                      <button
                        type="button"
                        data-testid="admin-voucher-mode-percent"
                        aria-pressed={campaignType === "PERCENT_DISCOUNT"}
                        onClick={() => switchCampaignType("PERCENT_DISCOUNT")}
                        className={`flex items-start gap-2.5 rounded-xl border p-3 text-left transition ${
                          campaignType === "PERCENT_DISCOUNT"
                            ? "border-[#15803D] bg-[#E9F7EE] ring-2 ring-[#15803D]/20"
                            : "border-[#DCECE2] bg-white hover:border-[#B7E4C7]"
                        }`}
                      >
                        <span
                          className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-sm font-black ${
                            campaignType === "PERCENT_DISCOUNT"
                              ? "bg-[#15803D] text-white"
                              : "bg-[#F1F5F9] text-[#475569]"
                          }`}
                        >
                          %
                        </span>
                        <div className="min-w-0">
                          <p className="font-extrabold text-[#0E2419]">Giảm theo % giá trị sản phẩm</p>
                          <p className="mt-0.5 text-[11px] leading-snug text-[#4D6357]">
                            Áp theo toàn bộ SP, danh mục hoặc SP cụ thể
                          </p>
                        </div>
                      </button>

                      <button
                        type="button"
                        data-testid="admin-voucher-mode-fixed"
                        aria-pressed={campaignType === "FIXED_AMOUNT_DISCOUNT"}
                        onClick={() => switchCampaignType("FIXED_AMOUNT_DISCOUNT")}
                        className={`flex items-start gap-2.5 rounded-xl border p-3 text-left transition ${
                          campaignType === "FIXED_AMOUNT_DISCOUNT"
                            ? "border-[#15803D] bg-[#E9F7EE] ring-2 ring-[#15803D]/20"
                            : "border-[#DCECE2] bg-white hover:border-[#B7E4C7]"
                        }`}
                      >
                        <span
                          className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-sm font-black ${
                            campaignType === "FIXED_AMOUNT_DISCOUNT"
                              ? "bg-[#15803D] text-white"
                              : "bg-[#F1F5F9] text-[#475569]"
                          }`}
                        >
                          ₫
                        </span>
                        <div className="min-w-0">
                          <p className="font-extrabold text-[#0E2419]">Giảm số tiền cố định</p>
                          <p className="mt-0.5 text-[11px] leading-snug text-[#4D6357]">
                            Trừ trực tiếp khoản tiền cố định vào đơn
                          </p>
                        </div>
                      </button>
                    </div>

                    {campaignType === "PERCENT_DISCOUNT" ? (
                      <div className="space-y-3">
                        <div>
                          <label className="block font-bold text-[#0E2419]">Phần trăm giảm (%) *</label>
                          <div className="mt-1 flex flex-wrap items-center gap-2">
                            <div className="relative w-32">
                              <input
                                required
                                type="number"
                                step="0.5"
                                min={0.5}
                                max={100}
                                data-testid="admin-voucher-discount-input"
                                value={discountValue}
                                onChange={(e) => {
                                  discountManuallyEditedRef.current = true;
                                  setDiscountValue(e.target.value);
                                }}
                                className="h-9 w-full rounded-xl border border-[#CBD5E1] bg-white pl-3 pr-8 text-sm font-extrabold tabular-nums text-[#0E2419] focus:border-[#15803D] focus:outline-none"
                              />
                              <span className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-xs font-extrabold text-[#15803D]">
                                %
                              </span>
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              {PERCENT_QUICK_CHIPS.map((pct) => {
                                const active = Number(discountValue) === pct;
                                return (
                                  <button
                                    key={pct}
                                    type="button"
                                    data-testid={`admin-voucher-pct-chip-${pct}`}
                                    onClick={() => {
                                      discountManuallyEditedRef.current = true;
                                      setDiscountValue(String(pct));
                                    }}
                                    className={`h-8 rounded-lg border px-2.5 text-xs font-bold tabular-nums transition ${
                                      active
                                        ? "border-[#15803D] bg-[#15803D] text-white"
                                        : "border-[#DCECE2] bg-white text-[#2E4638] hover:border-[#15803D] hover:bg-[#E9F7EE]"
                                    }`}
                                  >
                                    {pct}%
                                  </button>
                                );
                              })}
                            </div>
                          </div>
                        </div>

                        <div className="grid gap-3 sm:grid-cols-2">
                          <label className="block">
                            <span className="font-bold text-[#0E2419]">
                              Mức giảm tối đa (₫) <span className="font-normal text-[#64748B]">(Không bắt buộc)</span>
                            </span>
                            <input
                              type="number"
                              min={0}
                              data-testid="admin-voucher-max-discount-input"
                              value={maxDiscount}
                              onChange={(e) => setMaxDiscount(e.target.value)}
                              placeholder="Bỏ trống = không giới hạn trần"
                              className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] bg-white px-3 text-xs tabular-nums text-[#0E2419] placeholder:text-[#7A8F83] focus:border-[#15803D] focus:outline-none"
                            />
                          </label>
                          <label className="block">
                            <span className="font-bold text-[#0E2419]">Đơn tối thiểu (₫)</span>
                            <input
                              type="number"
                              min={0}
                              data-testid="admin-voucher-min-subtotal-input"
                              value={minSubtotal}
                              onChange={(e) => setMinSubtotal(e.target.value)}
                              placeholder="0 = mọi đơn hàng"
                              className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] bg-white px-3 text-xs tabular-nums text-[#0E2419] focus:border-[#15803D] focus:outline-none"
                            />
                          </label>
                        </div>
                      </div>
                    ) : (
                      <div className="space-y-3">
                        <div>
                          <label className="block font-bold text-[#0E2419]">Số tiền giảm (₫) *</label>
                          <div className="mt-1 flex flex-wrap items-center gap-2">
                            <div className="relative w-40">
                              <input
                                required
                                type="number"
                                min={1000}
                                max={100000000}
                                data-testid="admin-voucher-discount-input"
                                value={discountValue}
                                onChange={(e) => {
                                  discountManuallyEditedRef.current = true;
                                  setDiscountValue(e.target.value);
                                }}
                                className="h-9 w-full rounded-xl border border-[#CBD5E1] bg-white pl-3 pr-7 text-sm font-extrabold tabular-nums text-[#0E2419] focus:border-[#15803D] focus:outline-none"
                              />
                              <span className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-xs font-extrabold text-[#15803D]">
                                ₫
                              </span>
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              {FIXED_QUICK_CHIPS.map((amt) => {
                                const active = Number(discountValue) === amt;
                                return (
                                  <button
                                    key={amt}
                                    type="button"
                                    onClick={() => {
                                      discountManuallyEditedRef.current = true;
                                      setDiscountValue(String(amt));
                                    }}
                                    className={`h-8 rounded-lg border px-2.5 text-xs font-bold tabular-nums transition ${
                                      active
                                        ? "border-[#15803D] bg-[#15803D] text-white"
                                        : "border-[#DCECE2] bg-white text-[#2E4638] hover:border-[#15803D] hover:bg-[#E9F7EE]"
                                    }`}
                                  >
                                    {formatVnd(amt)}
                                  </button>
                                );
                              })}
                            </div>
                          </div>
                        </div>

                        <label className="block">
                          <span className="font-bold text-[#0E2419]">Đơn tối thiểu (₫)</span>
                          <input
                            type="number"
                            min={0}
                            data-testid="admin-voucher-min-subtotal-input"
                            value={minSubtotal}
                            onChange={(e) => setMinSubtotal(e.target.value)}
                            className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] bg-white px-3 text-xs tabular-nums text-[#0E2419] focus:border-[#15803D] focus:outline-none"
                          />
                        </label>
                      </div>
                    )}
                  </div>

                  {/* 3. Product Target Scope Picker (ALL_CATALOG / CATEGORY / PRODUCT) */}
                  <div className="space-y-2.5 rounded-xl border border-[#DCECE2] bg-white p-3.5">
                    <span className="flex items-center gap-1.5 font-extrabold text-[#0E2419]">
                      <Tag className="h-3.5 w-3.5 text-[#15803D]" />
                      3. Phạm vi sản phẩm tính giảm giá
                    </span>

                    <div className="grid gap-2 sm:grid-cols-3">
                      {(
                        [
                          ["ALL_CATALOG", "Tất cả sản phẩm", "admin-voucher-scope-all"],
                          ["CATEGORY", "Theo danh mục", "admin-voucher-scope-category"],
                          ["PRODUCT", "Sản phẩm cụ thể", "admin-voucher-scope-product"],
                        ] as const
                      ).map(([modeKey, label, tid]) => {
                        const active = targetScope === modeKey;
                        return (
                          <button
                            key={modeKey}
                            type="button"
                            data-testid={tid}
                            aria-pressed={active}
                            onClick={() => setTargetScope(modeKey)}
                            className={`flex h-9 items-center justify-center gap-1.5 rounded-xl border px-3 text-xs font-bold transition ${
                              active
                                ? "border-[#15803D] bg-[#15803D] text-white shadow-2xs"
                                : "border-[#DCECE2] bg-[#F7FAF8] text-[#2E4638] hover:border-[#86EFAC] hover:bg-[#E9F7EE]"
                            }`}
                          >
                            {active ? <Check className="h-3.5 w-3.5 shrink-0" /> : null}
                            <span className="whitespace-nowrap">{label}</span>
                          </button>
                        );
                      })}
                    </div>

                    {targetScope === "CATEGORY" ? (
                      <div className="space-y-2 rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] p-3">
                        <p className="text-[11px] font-semibold text-[#3E5649]">
                          Chọn 1 hoặc nhiều danh mục được hưởng ưu đãi ({selectedCategories.length} đã chọn):
                        </p>
                        {categories.length === 0 ? (
                          <p className="text-[11px] text-[#64748B]">Đang tải danh mục sản phẩm…</p>
                        ) : (
                          <div className="flex flex-wrap gap-1.5">
                            {categories.map((cat) => {
                              const picked = selectedCategories.includes(cat);
                              return (
                                <button
                                  key={cat}
                                  type="button"
                                  data-testid={`admin-voucher-cat-${cat}`}
                                  onClick={() => toggleCategoryTarget(cat)}
                                  className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition ${
                                    picked
                                      ? "border-[#15803D] bg-[#15803D] text-white"
                                      : "border-[#CBD5E1] bg-white text-[#0E2419] hover:border-[#15803D] hover:bg-[#E9F7EE]"
                                  }`}
                                >
                                  {picked ? <Check className="h-3 w-3" /> : <Layers className="h-3 w-3 text-[#5D7367]" />}
                                  <span>{cat}</span>
                                </button>
                              );
                            })}
                          </div>
                        )}
                      </div>
                    ) : null}

                    {targetScope === "PRODUCT" ? (
                      <div className="space-y-2.5 rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] p-3">
                        {selectedProducts.length > 0 ? (
                          <div className="space-y-1.5">
                            <p className="text-[11px] font-bold text-[#0B5329]">
                              Đã chọn {selectedProducts.length} sản phẩm áp dụng:
                            </p>
                            <div className="flex flex-wrap gap-1.5">
                              {selectedProducts.map((p) => (
                                <span
                                  key={p.product_id}
                                  className="inline-flex max-w-full items-center gap-1.5 rounded-full border border-[#86EFAC] bg-[#E9F7EE] px-2.5 py-1 text-[11px] font-semibold text-[#0B5329]"
                                >
                                  <span className="max-w-[200px] truncate">{p.product_name}</span>
                                  <button
                                    type="button"
                                    aria-label={`Bỏ chọn ${p.product_name}`}
                                    onClick={() =>
                                      setSelectedProducts((prev) =>
                                        prev.filter((item) => item.product_id !== p.product_id),
                                      )
                                    }
                                    className="rounded-full p-0.5 hover:bg-[#15803D]/15"
                                  >
                                    <X className="h-3 w-3" />
                                  </button>
                                </span>
                              ))}
                            </div>
                          </div>
                        ) : null}

                        <div className="relative">
                          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#64748B]" />
                          <input
                            type="text"
                            data-testid="admin-voucher-product-search"
                            value={prodSearchQuery}
                            onChange={(e) => setProdSearchQuery(e.target.value)}
                            placeholder="Tìm sản phẩm theo tên hoặc mã để tích chọn áp dụng…"
                            className="h-9 w-full rounded-xl border border-[#CBD5E1] bg-white pl-8 pr-3 text-xs text-[#0E2419] focus:border-[#15803D] focus:outline-none"
                          />
                        </div>

                        <div className="max-h-48 space-y-1 overflow-y-auto rounded-xl border border-[#E3EDE7] bg-white p-1.5">
                          {prodSearchBusy ? (
                            <div className="flex items-center justify-center gap-1.5 py-4 text-[11px] text-[#64748B]">
                              <Loader2 className="h-3.5 w-3.5 animate-spin text-[#15803D]" />
                              Đang tìm sản phẩm…
                            </div>
                          ) : prodSearchResults.length === 0 ? (
                            <p className="py-4 text-center text-[11px] text-[#64748B]">
                              Không tìm thấy sản phẩm đang mở bán phù hợp.
                            </p>
                          ) : (
                            prodSearchResults.map((row) => {
                              const checked = selectedProducts.some((p) => p.product_id === row.product_id);
                              const thumb = (row.media.find((m) => m.is_primary) ?? row.media[0])?.thumbnail_url;
                              return (
                                <button
                                  key={row.product_id}
                                  type="button"
                                  data-testid={`admin-voucher-pick-prod-${row.product_id}`}
                                  onClick={() => toggleProductTarget(row)}
                                  className={`flex w-full items-center gap-2.5 rounded-lg border px-2 py-1.5 text-left transition ${
                                    checked
                                      ? "border-[#15803D] bg-[#E9F7EE]"
                                      : "border-transparent hover:bg-[#F7FAF8]"
                                  }`}
                                >
                                  <span
                                    className={`flex h-4 w-4 shrink-0 items-center justify-center rounded border ${
                                      checked
                                        ? "border-[#15803D] bg-[#15803D] text-white"
                                        : "border-[#CBD5E1] bg-white text-transparent"
                                    }`}
                                  >
                                    <Check className="h-3 w-3" />
                                  </span>
                                  <div className="product-media-stage flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-lg border border-[#E3EDE7] p-0.5">
                                    {thumb ? (
                                      // eslint-disable-next-line @next/next/no-img-element
                                      <img src={thumb} alt={row.product_name} className="h-full w-full object-contain" />
                                    ) : (
                                      <Package className="h-4 w-4 text-[#94A3B8]" />
                                    )}
                                  </div>
                                  <div className="min-w-0 flex-1">
                                    <p className="truncate text-xs font-semibold text-[#0E2419]">
                                      {row.product_name}
                                    </p>
                                    <p className="truncate text-[10.5px] text-[#5D7367]">
                                      {row.category || "Chưa phân nhóm"} · {formatVnd(row.selling_price_vnd)}
                                    </p>
                                  </div>
                                </button>
                              );
                            })
                          )}
                        </div>
                      </div>
                    ) : null}
                  </div>

                  {/* 4. Quantity Limit & Exact Time Window — Wide 2-col datetime row so minutes NEVER clip */}
                  <div className="space-y-3 rounded-xl border border-[#DCECE2] bg-[#F7FAF8] p-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="flex items-center gap-1.5 font-extrabold text-[#0E2419]">
                        <CalendarClock className="h-4 w-4 text-[#15803D]" />
                        4. Số lượng giới hạn &amp; Khung giờ hiệu lực (Giờ VN)
                      </span>
                      <div className="flex flex-wrap gap-1">
                        <button
                          type="button"
                          onClick={() => applyDurationPreset(2, true)}
                          className="rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-2 py-0.5 text-[10.5px] font-bold text-[#92400E]"
                        >
                          Giờ vàng +2 giờ
                        </button>
                        <button
                          type="button"
                          onClick={() => applyDurationPreset(24, false)}
                          className="rounded-lg border border-[#CBD5E1] bg-white px-2 py-0.5 text-[10.5px] font-semibold text-[#334155]"
                        >
                          +24 giờ
                        </button>
                        <button
                          type="button"
                          onClick={() => applyDurationPreset(24 * 7, false)}
                          className="rounded-lg border border-[#CBD5E1] bg-white px-2 py-0.5 text-[10.5px] font-semibold text-[#334155]"
                        >
                          +7 ngày
                        </button>
                      </div>
                    </div>

                    <label className="block max-w-xs">
                      <span className="font-bold text-[#0E2419]">Tổng số mã phát hành *</span>
                      <input
                        required
                        type="number"
                        min={editing ? Math.max(1, editing.claimed_count) : 1}
                        data-testid="admin-voucher-limit-input"
                        value={totalClaimLimit}
                        onChange={(e) => setTotalClaimLimit(e.target.value)}
                        className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] bg-white px-3 text-xs font-extrabold tabular-nums text-[#0E2419] focus:border-[#15803D] focus:outline-none"
                      />
                    </label>

                    <div className="grid gap-3 sm:grid-cols-2">
                      <label className="block">
                        <span className="font-bold text-[#0E2419]">Bắt đầu mở *</span>
                        <input
                          required
                          type="datetime-local"
                          data-testid="admin-voucher-starts-input"
                          value={startsAtLocal}
                          onChange={(e) => setStartsAtLocal(e.target.value)}
                          className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] bg-white px-3 text-xs tabular-nums text-[#0E2419] focus:border-[#15803D] focus:outline-none"
                        />
                      </label>
                      <label className="block">
                        <span className="font-bold text-[#0E2419]">Hết hạn (tự ẩn) *</span>
                        <input
                          required
                          type="datetime-local"
                          data-testid="admin-voucher-ends-input"
                          value={endsAtLocal}
                          onChange={(e) => setEndsAtLocal(e.target.value)}
                          className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] bg-white px-3 text-xs tabular-nums text-[#0E2419] focus:border-[#15803D] focus:outline-none"
                        />
                      </label>
                    </div>
                  </div>

                  {/* 5. Branch Scope & Stacking Policy — Full-width stacked selects so ZERO text ever clips */}
                  <div className="space-y-3">
                    <label className="block">
                      <span className="font-bold text-[#0E2419]">Phạm vi chi nhánh</span>
                      <select
                        data-testid="admin-voucher-location-scope"
                        value={locationScope}
                        onChange={(e) =>
                          setLocationScope(e.target.value as "ALL_LOCATIONS" | "SELECTED_LOCATIONS")
                        }
                        className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] bg-white px-3 text-xs font-semibold text-[#0E2419] focus:border-[#15803D] focus:outline-none"
                      >
                        {canChain ? <option value="ALL_LOCATIONS">Toàn chuỗi cửa hàng</option> : null}
                        <option value="SELECTED_LOCATIONS">Chọn chi nhánh cụ thể</option>
                      </select>
                    </label>
                    <label className="block">
                      <span className="font-bold text-[#0E2419]">Chính sách cộng dồn</span>
                      <select
                        data-testid="admin-voucher-conflict-policy"
                        value={conflictPolicy}
                        onChange={(e) =>
                          setConflictPolicy(e.target.value as "STACKABLE_CAPPED" | "EXCLUSIVE_NO_STACK")
                        }
                        className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] bg-white px-3 text-xs font-semibold text-[#0E2419] focus:border-[#15803D] focus:outline-none"
                      >
                        <option value="STACKABLE_CAPPED">Dùng được cùng sản phẩm đang giảm giá</option>
                        <option value="EXCLUSIVE_NO_STACK">Không áp dụng cùng sản phẩm đang giảm trực tiếp</option>
                      </select>
                    </label>
                  </div>

                  {locationScope === "SELECTED_LOCATIONS" ? (
                    <div className="rounded-xl border border-[#E3EDE7] bg-white p-3">
                      <p className="mb-2 flex items-center gap-1 font-bold text-[#0E2419]">
                        <Store className="h-3.5 w-3.5 text-[#15803D]" />
                        Chọn chi nhánh áp dụng:
                      </p>
                      <div className="grid gap-1.5 sm:grid-cols-2">
                        {stores.map((st) => {
                          const checked = selectedLocIds.includes(st.location_id);
                          return (
                            <label
                              key={st.location_id}
                              className="flex cursor-pointer items-center gap-2 rounded-lg border border-[#EEF5F0] px-2.5 py-1.5 hover:bg-[#F7FAF8]"
                            >
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={(e) => {
                                  if (e.target.checked) {
                                    setSelectedLocIds((prev) => [...prev, st.location_id]);
                                  } else {
                                    setSelectedLocIds((prev) => prev.filter((id) => id !== st.location_id));
                                  }
                                }}
                                className="h-3.5 w-3.5 accent-[#15803D]"
                              />
                              <span className="truncate font-medium text-[#0E2419]">{st.location_name}</span>
                            </label>
                          );
                        })}
                      </div>
                    </div>
                  ) : null}

                  <div className="flex flex-wrap gap-4 pt-1">
                    <label className="flex cursor-pointer items-center gap-2 font-semibold text-[#0E2419]">
                      <input
                        type="checkbox"
                        checked={isPublicListed}
                        onChange={(e) => setIsPublicListed(e.target.checked)}
                        className="h-4 w-4 accent-[#15803D]"
                      />
                      Hiển thị công khai trên kệ voucher của trang bán hàng
                    </label>
                    <label className="flex cursor-pointer items-center gap-2 font-semibold text-[#0E2419]">
                      <input
                        type="checkbox"
                        checked={isFlash}
                        onChange={(e) => setIsFlash(e.target.checked)}
                        className="h-4 w-4 accent-[#D97706]"
                      />
                      Gắn nhãn Ưu đãi khung giờ vàng
                    </label>
                  </div>
                </div>

                {/* Right: Live Supermarket Ticket Preview */}
                <div className="space-y-3 lg:sticky lg:top-0 lg:self-start">
                  <div className="rounded-2xl border border-[#DCECE2] bg-[#F7FAF8] p-4">
                    <p className="flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wide text-[#0B5329]">
                      <Sparkles className="h-3.5 w-3.5 text-[#15803D]" />
                      Xem trước thẻ hiển thị ngoài trang bán hàng
                    </p>
                    <p className="mt-1 text-[11px] text-[#5D7367]">
                      Người mua sẽ nhìn thấy thẻ này — số lượng phát hành được bảo mật tuyệt đối.
                    </p>

                    {/* Live Luxury Holographic Supermarket Ticket Preview */}
                    <div
                      data-testid="admin-voucher-live-preview"
                      className={`mt-3 rounded-2xl p-[1.5px] ${
                        isFlash
                          ? "rda-conic-beam-amber shadow-[0_14px_30px_-14px_rgba(245,158,11,0.52)]"
                          : "rda-conic-beam-emerald shadow-[0_14px_30px_-14px_rgba(16,185,129,0.48)]"
                      }`}
                    >
                      <div className="relative flex overflow-hidden rounded-[14.5px] bg-white">
                        {/* Holographic 115deg Foil Sweep */}
                        <span
                          aria-hidden="true"
                          className="rda-holo-foil pointer-events-none absolute inset-y-0 left-0 z-10 w-[44%]"
                        />

                        <div
                          className={`w-1.5 shrink-0 ${
                            isFlash
                              ? "bg-gradient-to-b from-[#F59E0B] via-[#EA580C] to-[#D97706]"
                              : "bg-gradient-to-b from-[#10B981] via-[#15803D] to-[#0F766E]"
                          }`}
                        />
                        <div
                          className={`relative flex w-[96px] shrink-0 flex-col items-center justify-center border-r border-dashed px-2 py-3 text-center ${
                            isFlash
                              ? "border-[#FCD34D] bg-gradient-to-b from-[#FFFDF4] to-[#FEF3C7]/45"
                              : "border-[#A7DCBA] bg-gradient-to-b from-[#F5FCF8] to-[#E9F7EE]/65"
                          }`}
                        >
                          <span className="pointer-events-none absolute -right-[7.5px] -top-[7.5px] z-20 h-3.5 w-3.5 rounded-full border border-[#DCECE2] bg-[#F7FAF8]" />
                          <span className="pointer-events-none absolute -bottom-[7.5px] -right-[7.5px] z-20 h-3.5 w-3.5 rounded-full border border-[#DCECE2] bg-[#F7FAF8]" />

                          {/* Floating 56x56 3D Icon + 3 Twinkling 4-Point Stars */}
                          <div className="relative">
                            <svg
                              viewBox="0 0 16 16"
                              fill="currentColor"
                              aria-hidden="true"
                              className="rda-star-twinkle pointer-events-none absolute -right-2 -top-1.5 z-20 h-3 w-3 text-[#F59E0B]"
                            >
                              <path d="M8 0L9.75 6.25L16 8L9.75 9.75L8 16L6.25 9.75L0 8L6.25 6.25L8 0Z" />
                            </svg>
                            <svg
                              viewBox="0 0 16 16"
                              fill="currentColor"
                              aria-hidden="true"
                              style={{ animationDelay: "0.85s" }}
                              className="rda-star-twinkle pointer-events-none absolute -left-2 top-2 z-20 h-2.5 w-2.5 text-[#10B981]"
                            >
                              <path d="M8 0L9.75 6.25L16 8L9.75 9.75L8 16L6.25 9.75L0 8L6.25 6.25L8 0Z" />
                            </svg>
                            <svg
                              viewBox="0 0 16 16"
                              fill="currentColor"
                              aria-hidden="true"
                              style={{ animationDelay: "1.6s" }}
                              className="rda-star-twinkle pointer-events-none absolute -bottom-1 -right-1.5 z-20 h-2 w-2 text-[#FBBF24]"
                            >
                              <path d="M8 0L9.75 6.25L16 8L9.75 9.75L8 16L6.25 9.75L0 8L6.25 6.25L8 0Z" />
                            </svg>
                            <div className="product-media-stage rda-float-gentle flex h-14 w-14 items-center justify-center overflow-hidden rounded-2xl border border-[#E3EDE7] p-1.5 shadow-[0_6px_14px_-6px_rgba(14,36,25,0.22)]">
                              {/* eslint-disable-next-line @next/next/no-img-element */}
                              <img
                                src={activePreviewIconUrl}
                                alt="Xem trước biểu tượng voucher"
                                className="h-full w-full object-contain"
                              />
                            </div>
                          </div>

                          <span
                            data-testid="admin-voucher-preview-badge"
                            className={`mt-2 inline-flex items-center whitespace-nowrap rounded-lg px-2 py-0.5 text-xs font-black tabular-nums ${
                              isFlash
                                ? "bg-gradient-to-r from-[#FEF3C7] to-[#FFEDD5] text-[#9A3412] ring-1 ring-[#FDBA74]/60"
                                : "bg-gradient-to-r from-[#E9F7EE] to-[#DCFCE7] text-[#0B5329] ring-1 ring-[#86EFAC]/60"
                            }`}
                          >
                            {previewDiscountBadge}
                          </span>
                        </div>
                        <div className="relative z-10 flex min-w-0 flex-1 flex-col justify-between gap-2 p-3">
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-center gap-1">
                              {isFlash ? (
                                <span className="inline-flex items-center gap-0.5 whitespace-nowrap rounded-full bg-gradient-to-r from-[#FEF3C7] to-[#FFEDD5] px-2 py-0.5 text-[10px] font-extrabold text-[#9A3412] ring-1 ring-[#FDBA74]/60">
                                  <Zap className="h-2.5 w-2.5 fill-current" />
                                  Khung giờ vàng
                                </span>
                              ) : (
                                <span className="inline-flex items-center gap-0.5 whitespace-nowrap rounded-full bg-gradient-to-r from-[#0B5329] via-[#15803D] to-[#0F766E] px-2 py-0.5 text-[10px] font-bold text-white">
                                  <Sparkles className="h-2.5 w-2.5 text-[#FDE68A]" />
                                  Ưu đãi đặc quyền
                                </span>
                              )}
                            </div>
                            <p className="mt-1 line-clamp-2 text-[13px] font-extrabold text-[#0E2419]">
                              {title.trim() ||
                                (campaignType === "PERCENT_DISCOUNT"
                                  ? `Giảm ${discountValue || "15"}% giá trị sản phẩm`
                                  : "Giảm 30.000 ₫ cho đơn thực phẩm tươi")}
                            </p>
                            <p
                              data-testid="admin-voucher-preview-summary"
                              className="mt-0.5 text-[10.5px] leading-snug text-[#5D7367]"
                            >
                              {previewScopeSummary}
                            </p>
                            {isFlash ? (
                              <div className="mt-1.5 inline-flex items-center gap-1 text-[10px] font-bold text-[#9A3412]">
                                <Clock className="h-3 w-3 text-[#D97706]" />
                                <span>Kết thúc sau</span>
                                <span className="inline-flex items-center gap-0.5 font-mono text-[10px] font-black tabular-nums">
                                  <span className="rounded border border-[#FDBA74] bg-[#FFF7ED] px-1 py-0.5">02</span>
                                  <span>:</span>
                                  <span className="rounded border border-[#FDBA74] bg-[#FFF7ED] px-1 py-0.5">00</span>
                                  <span>:</span>
                                  <span className="rounded border border-[#FDBA74] bg-[#FFF7ED] px-1 py-0.5">00</span>
                                </span>
                              </div>
                            ) : null}
                          </div>
                          <div className="flex items-center justify-between gap-2 pt-1">
                            <span className="inline-flex items-center gap-1 whitespace-nowrap font-mono text-[10.5px] font-bold text-[#3E5649]">
                              <Clock className="h-3 w-3 text-[#15803D]" />
                              {couponCode || (campaignType === "PERCENT_DISCOUNT" ? "GIAM15PT" : "UUDAI30K")}
                            </span>
                            <span className="rda-btn-sheen inline-flex h-8 shrink-0 items-center whitespace-nowrap rounded-full bg-gradient-to-r from-[#15803D] via-[#16A34A] to-[#0F766E] px-4 text-[11px] font-extrabold text-white shadow-[0_6px_16px_-6px_rgba(16,185,129,0.72)]">
                              Lưu
                            </span>
                          </div>
                        </div>
                      </div>
                    </div>

                    {/* Preview of Automatic Storefront Lifecycle */}
                    <div className="mt-3 rounded-xl border border-dashed border-[#CBD5E1] bg-white/80 p-3 text-[11px] text-[#475569]">
                      <p className="font-bold text-[#0E2419]">Tự động ngoài trang bán hàng:</p>
                      <ul className="mt-1.5 space-y-1">
                        <li>
                          • Khi còn mã &amp; còn giờ: hiện nút <strong className="text-[#15803D]">Lưu</strong> → bấm chuyển thành{" "}
                          <strong className="text-[#0B5329]">Đã lưu</strong>.
                        </li>
                        <li>
                          • Khi hết <strong>{totalClaimLimit || "N"}</strong> mã nhưng chưa hết giờ: thẻ vẫn hiển thị với nút khóa{" "}
                          <strong className="text-[#9A3412]">Hết lượt</strong>.
                        </li>
                        <li>
                          • Đúng mốc <strong>{previewEndText}</strong>: thẻ <strong>tự động biến mất</strong> ngay trên màn hình người mua.
                        </li>
                      </ul>
                    </div>
                  </div>
                </div>
              </div>

              {modalError ? (
                <div className="mt-4 flex items-center gap-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-3.5 py-2.5 text-xs font-semibold text-[#B91C1C]">
                  <AlertTriangle className="h-4 w-4 shrink-0" />
                  <span>{modalError}</span>
                </div>
              ) : null}
              </div>

              <div className="flex shrink-0 items-center justify-end gap-2 border-t border-[#E3EDE7] bg-white px-4 pb-[calc(0.75rem+env(safe-area-inset-bottom))] pt-3 sm:px-5 sm:py-3.5">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="min-h-[40px] rounded-xl border border-[#CBD5E1] bg-white px-4 text-xs font-semibold text-[#334155] hover:bg-[#F8FAFC]"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  data-testid="admin-voucher-submit-btn"
                  className="inline-flex min-h-[40px] flex-1 items-center justify-center gap-1.5 rounded-xl bg-[#15803D] px-5 text-xs font-bold text-white hover:bg-[#126B32] disabled:opacity-50 sm:flex-none"
                >
                  {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />}
                  {editing ? "Lưu thay đổi" : "Phát hành Voucher ngay"}
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </div>
  );
}
