import type {
  AdvisorActionCode,
  AdvisorPriorityLevel,
  AdvisorTabKey,
  ExpiryBucketCode,
  GrowthStatusCode,
  SalesTierCode,
} from "@/types/advisor";
import type { MetricCompareMode } from "@/types/metrics";

export interface AdvisorFilterState {
  advisorTab: AdvisorTabKey;
  periodDays: number;
  startDate: string;
  endDate: string;
  compareMode: MetricCompareMode;
  locationId: string;
  category: string;
  search: string;
}

export const DEFAULT_ADVISOR_FILTERS: AdvisorFilterState = {
  advisorTab: "overview",
  periodDays: 30,
  startDate: "",
  endDate: "",
  compareMode: "previous_period",
  locationId: "",
  category: "",
  search: "",
};

export const ADVISOR_TABS: readonly {
  key: AdvisorTabKey;
  label: string;
  shortLabel: string;
  requiresCost?: boolean;
}[] = [
  { key: "overview", label: "Tổng quan", shortLabel: "Tổng quan" },
  { key: "sales", label: "Sức bán & xu hướng", shortLabel: "Sức bán" },
  { key: "inventory", label: "Tồn kho & hạn dùng", shortLabel: "Tồn & hạn" },
  { key: "profit", label: "Lãi gộp", shortLabel: "Lãi gộp", requiresCost: true },
  { key: "actions", label: "Việc nên làm", shortLabel: "Việc nên làm" },
] as const;

export const ADVISOR_AI_PRESETS: readonly {
  id: string;
  label: string;
  question: string;
  tabHint?: AdvisorTabKey;
  requiresCost?: boolean;
}[] = [
  {
    id: "rising_items",
    label: "Mặt hàng nào đang bán tốt lên?",
    question: "Mặt hàng nào đang bán tốt lên trong kỳ này và vì sao?",
    tabHint: "sales",
  },
  {
    id: "overstock_slow",
    label: "Hàng nào tồn nhiều nhưng bán chậm?",
    question: "Hàng nào đang tồn nhiều nhưng bán chậm hoặc chưa phát sinh bán?",
    tabHint: "inventory",
  },
  {
    id: "expiry_priority",
    label: "Lô nào cần xử lý trước khi hết hạn?",
    question: "Lô nào cần xử lý trước khi hết hạn hoặc đã quá hạn?",
    tabHint: "inventory",
  },
  {
    id: "high_rev_low_margin",
    label: "Doanh thu cao nhưng lãi gộp thấp?",
    question: "Mặt hàng nào doanh thu cao nhưng lãi gộp thấp hoặc biên mỏng?",
    tabHint: "profit",
    requiresCost: true,
  },
  {
    id: "restock_check",
    label: "Nên ưu tiên nhập mặt hàng nào?",
    question: "Tôi nên ưu tiên nhập mặt hàng nào, vì sao và cần kiểm tra điều gì trước?",
    tabHint: "actions",
  },
  {
    id: "revenue_drop",
    label: "Vì sao kỳ này doanh thu thay đổi?",
    question: "Vì sao kỳ này doanh thu thay đổi so với kỳ đối chiếu và cần kiểm tra nhóm hàng nào?",
    tabHint: "overview",
  },
  {
    id: "reduce_restock_watch",
    label: "Giảm nhập nhóm này cần theo dõi gì?",
    question: "Nếu giảm nhập nhóm hàng bán chậm trong phạm vi này thì cần theo dõi điều gì?",
    tabHint: "actions",
  },
] as const;

export function parseAdvisorTabParam(raw: string | null): AdvisorTabKey {
  if (
    raw === "overview" ||
    raw === "sales" ||
    raw === "inventory" ||
    raw === "profit" ||
    raw === "actions"
  ) {
    return raw;
  }
  return "overview";
}

export function parseAdvisorPeriodDays(raw: string | null): number {
  const num = Number(raw);
  if (num === 7 || num === 30 || num === 90) {
    return num;
  }
  return 30;
}

export function parseAdvisorFiltersFromSearchParams(
  sp: URLSearchParams,
): AdvisorFilterState {
  const s = (sp.get("start_date") ?? "").trim();
  const e = (sp.get("end_date") ?? "").trim();
  const cmpRaw = (sp.get("compare_mode") ?? "").trim();
  const compareMode: MetricCompareMode =
    cmpRaw === "none" || cmpRaw === "same_period_last_year"
      ? cmpRaw
      : "previous_period";
  return {
    advisorTab: parseAdvisorTabParam(sp.get("advisor_tab")),
    periodDays: parseAdvisorPeriodDays(sp.get("period_days")),
    startDate: /^\d{4}-\d{2}-\d{2}$/.test(s) ? s : "",
    endDate: /^\d{4}-\d{2}-\d{2}$/.test(e) ? e : "",
    compareMode,
    locationId: (sp.get("location_id") ?? "").trim(),
    category: (sp.get("category") ?? "").trim(),
    search: (sp.get("q") ?? "").trim(),
  };
}

export function buildAdvisorHref(
  filters: Partial<AdvisorFilterState>,
): string {
  const sp = new URLSearchParams();
  if (filters.advisorTab && filters.advisorTab !== "overview") {
    sp.set("advisor_tab", filters.advisorTab);
  }
  if (filters.periodDays && filters.periodDays !== 30) {
    sp.set("period_days", String(filters.periodDays));
  }
  if (filters.startDate) sp.set("start_date", filters.startDate);
  if (filters.endDate) sp.set("end_date", filters.endDate);
  if (filters.compareMode && filters.compareMode !== "previous_period") {
    sp.set("compare_mode", filters.compareMode);
  }
  if (filters.locationId) sp.set("location_id", filters.locationId);
  if (filters.category) sp.set("category", filters.category);
  if (filters.search) sp.set("q", filters.search);
  const qs = sp.toString();
  return qs ? `/advisor?${qs}` : "/advisor";
}

export function formatGrowthDisplayVi(
  pct: number | null,
  status: GrowthStatusCode,
): {
  text: string;
  tone: "positive" | "negative" | "neutral" | "warning";
} {
  if (status === "NO_COMPARISON") {
    return { text: "Chưa so kỳ", tone: "neutral" };
  }
  if (status === "ZERO_PREVIOUS_PERIOD") {
    return { text: "Kỳ trước bằng 0", tone: "neutral" };
  }
  if (status === "NEGATIVE_BASE") {
    return { text: "Nền kỳ trước âm", tone: "warning" };
  }
  if (pct === null || !Number.isFinite(pct)) {
    return { text: "—", tone: "neutral" };
  }
  const sign = pct > 0 ? "+" : "";
  const formatted = `${sign}${pct.toFixed(1).replace(".", ",")}%`;
  const suffix = status === "PARTIAL_PERIOD" ? " (kỳ chưa trọn)" : "";
  return {
    text: `${formatted}${suffix}`,
    tone: pct > 0 ? "positive" : pct < 0 ? "negative" : "neutral",
  };
}

export function formatMarginDeltaPpVi(deltaPp: number | null): {
  text: string;
  tone: "positive" | "negative" | "neutral";
} {
  if (deltaPp === null || !Number.isFinite(deltaPp)) {
    return { text: "Chưa có đối chiếu", tone: "neutral" };
  }
  const sign = deltaPp > 0 ? "+" : "";
  return {
    text: `${sign}${deltaPp.toFixed(2).replace(".", ",")} điểm %`,
    tone: deltaPp > 0 ? "positive" : deltaPp < 0 ? "negative" : "neutral",
  };
}

export function getSalesTierBadgeVariant(
  tier: SalesTierCode,
): "success" | "teal" | "warning" | "danger" | "neutral" {
  switch (tier) {
    case "BEST_SELLER":
      return "success";
    case "STEADY":
      return "teal";
    case "SLOW_MOVING":
    case "NO_SALES_IN_PERIOD":
      return "warning";
    case "OUT_OF_STOCK_NO_SALES":
      return "danger";
    default:
      return "neutral";
  }
}

export function getExpiryBucketTone(
  bucket: ExpiryBucketCode,
): "danger" | "warning" | "success" | "neutral" {
  switch (bucket) {
    case "EXPIRED":
    case "EXPIRING_TODAY":
      return "danger";
    case "EXPIRING_7D":
    case "EXPIRING_30D":
      return "warning";
    case "HEALTHY":
      return "success";
    default:
      return "neutral";
  }
}

export function getActionBadgeVariant(
  code: AdvisorActionCode,
): "danger" | "warning" | "teal" | "success" | "neutral" {
  switch (code) {
    case "CHECK_EXPIRY_OR_DATA":
      return "danger";
    case "CONSIDER_RESTOCK":
      return "teal";
    case "ADJUST_SELLING_OR_PRICE":
    case "PAUSE_RESTOCK":
    case "REVIEW_DISCONTINUE":
      return "warning";
    case "CONTINUE_SELL":
      return "success";
    default:
      return "neutral";
  }
}

export function getPriorityBadgeLabelVi(level: AdvisorPriorityLevel): {
  label: string;
  variant: "danger" | "warning" | "neutral";
} {
  if (level === "HIGH") return { label: "Ưu tiên cao", variant: "danger" };
  if (level === "MEDIUM") return { label: "Ưu tiên vừa", variant: "warning" };
  return { label: "Theo dõi", variant: "neutral" };
}
