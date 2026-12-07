import type {
  CustomerRefundMethod,
  CustomerRefundStatus,
  OriginalCostBasisStatus,
  ProfitabilityCostCoverageStatus,
  ReturnItemCondition,
  ReturnReasonCategory,
} from "@/types/finance";

export type FinanceBadgeVariant =
  | "default"
  | "teal"
  | "success"
  | "warning"
  | "danger"
  | "neutral";

export type FinanceTab = "profitability" | "returns" | "valuation";

export const FINANCE_TABS: readonly {
  id: FinanceTab;
  label: string;
  requiresSalesView?: boolean;
}[] = [
  { id: "profitability", label: "Lợi nhuận gộp & độ phủ giá vốn" },
  {
    id: "returns",
    label: "Khách trả hàng & hoàn tiền",
    requiresSalesView: true,
  },
  { id: "valuation", label: "Định giá tồn kho & mở sổ" },
] as const;

export function normalizeFinanceTab(
  raw: string | null | undefined,
  canViewSales = true,
): FinanceTab {
  if (raw === "returns" && canViewSales) {
    return "returns";
  }
  if (raw === "valuation") {
    return "valuation";
  }
  return "profitability";
}

/**
 * Formats an integer/decimal VND string safely without float rounding.
 * CRITICAL INVARIANT: null/undefined/blank NEVER renders as "0 ₫"!
 */
export function formatSignedVndString(raw: string): string {
  const trimmed = raw.trim();
  if (!trimmed) {
    return "0 ₫";
  }
  const isNeg = trimmed.startsWith("-");
  const clean = isNeg ? trimmed.slice(1) : trimmed;
  const intPart = clean.split(".")[0] || "0";
  if (!/^\d+$/.test(intPart)) {
    return `${trimmed} ₫`;
  }
  const grouped = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  if (grouped === "0") {
    return "0 ₫";
  }
  return isNeg ? `-${grouped} ₫` : `${grouped} ₫`;
}

export function formatNullableVndOrUnknown(
  raw: string | null | undefined,
  unknownLabel = "Chưa xác định giá vốn",
): string {
  if (raw === null || raw === undefined || raw.trim() === "") {
    return unknownLabel;
  }
  return formatSignedVndString(raw);
}

export function formatMarginPctVi(
  pct: number | null | undefined,
  unknownLabel = "Chưa đủ giá vốn",
): string {
  if (pct === null || pct === undefined || !Number.isFinite(pct)) {
    return unknownLabel;
  }
  return `${pct.toLocaleString("vi-VN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}%`;
}

export function formatCoveragePctVi(
  pct: number | null | undefined,
  status: ProfitabilityCostCoverageStatus,
): string {
  if (status === "NO_SALES_ACTIVITY" || pct === null || pct === undefined) {
    return "Chưa phát sinh";
  }
  return `${pct.toLocaleString("vi-VN", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })}%`;
}

export function getProfitabilityCoverageMeta(
  status: ProfitabilityCostCoverageStatus,
): {
  label: string;
  shortLabel: string;
  variant: FinanceBadgeVariant;
} {
  switch (status) {
    case "FULL_VERIFIED":
      return {
        label: "Đủ 100% giá vốn nhập xác thực",
        shortLabel: "Đủ giá vốn (100%)",
        variant: "success",
      };
    case "PARTIAL_VERIFIED":
      return {
        label: "Một phần giao dịch chưa rõ giá vốn",
        shortLabel: "Phủ một phần giá vốn",
        variant: "warning",
      };
    case "NO_VERIFIED_COST":
      return {
        label: "Chưa có giá vốn nhập xác thực",
        shortLabel: "Chưa rõ giá vốn",
        variant: "neutral",
      };
    case "NO_SALES_ACTIVITY":
      return {
        label: "Chưa phát sinh giao dịch trong kỳ",
        shortLabel: "Chưa phát sinh",
        variant: "default",
      };
  }
}

export function getReturnConditionMeta(condition: ReturnItemCondition): {
  label: string;
  shortLabel: string;
  variant: FinanceBadgeVariant;
} {
  if (condition === "RESTOCKABLE") {
    return {
      label: "Hàng nguyên vẹn — nhập lại tồn khả dụng",
      shortLabel: "Nhập lại kho",
      variant: "success",
    };
  }
  return {
    label: "Hàng hư hỏng — xuất hủy không bán lại",
    shortLabel: "Hàng hỏng (xuất hủy)",
    variant: "danger",
  };
}

export function getReturnReasonCategoryLabel(
  cat: ReturnReasonCategory,
): string {
  switch (cat) {
    case "DEFECTIVE_PRODUCT":
      return "Lỗi chất lượng sản phẩm";
    case "WRONG_ITEM":
      return "Giao nhầm mặt hàng / quy cách";
    case "CUSTOMER_CHANGED_MIND":
      return "Khách đổi ý trả hàng nguyên vẹn";
    case "PACKAGING_DAMAGE":
      return "Bao bì móp rách khi mở hộp";
    case "EXPIRY_ISSUE":
      return "Cận hạn / quá hạn sử dụng";
    case "OTHER":
      return "Lý do vận hành khác";
  }
}

export function getCustomerRefundMethodLabel(
  method: CustomerRefundMethod,
): string {
  switch (method) {
    case "CASH_MANUAL":
      return "Tiền mặt tại quầy (thủ công)";
    case "BANK_TRANSFER_MANUAL":
      return "Chuyển khoản (ghi nhận thủ công)";
    case "CARD_POS_MANUAL":
      return "Hoàn qua máy quẹt thẻ (thủ công)";
    case "EWALLET_MANUAL":
      return "Ví điện tử (ghi nhận thủ công)";
    case "STORE_CREDIT_MANUAL":
      return "Cấn trừ phiếu mua hàng (thủ công)";
    case "NONE_UNPAID_ORDER":
      return "Không chi hoàn (đơn gốc chưa thu tiền)";
  }
}

export function getCustomerRefundStatusMeta(status: CustomerRefundStatus): {
  label: string;
  variant: FinanceBadgeVariant;
} {
  switch (status) {
    case "REFUNDED_MANUAL":
      return { label: "Đã chi hoàn (thủ công)", variant: "success" };
    case "PENDING_MANUAL":
      return { label: "Chờ chi hoàn (thủ công)", variant: "warning" };
    case "NO_REFUND_UNPAID_ORDER":
      return { label: "Không phát sinh hoàn tiền", variant: "neutral" };
  }
}

export function getOriginalCostBasisMeta(status: OriginalCostBasisStatus): {
  label: string;
  variant: FinanceBadgeVariant;
} {
  switch (status) {
    case "VERIFIED_WEIGHTED_AVG":
      return { label: "Giá vốn bình quân xác thực", variant: "success" };
    case "PARTIAL_OPENING_UNVERIFIED":
      return { label: "Lẫn tồn mở sổ chưa rõ giá vốn", variant: "warning" };
    case "UNVERIFIED_OPENING_ONLY":
      return { label: "Tồn mở sổ chưa có giá vốn", variant: "neutral" };
  }
}

export function buildFinanceDeepLink(params?: {
  tab?: FinanceTab;
  locationId?: string;
  category?: string;
  startDate?: string;
  endDate?: string;
  saleId?: string;
  returnId?: string;
}): string {
  const sp = new URLSearchParams();
  if (params?.tab) {
    sp.set("tab", params.tab);
  }
  if (params?.locationId?.trim()) {
    sp.set("location_id", params.locationId.trim());
  }
  if (params?.category?.trim()) {
    sp.set("category", params.category.trim());
  }
  if (params?.startDate?.trim()) {
    sp.set("start_date", params.startDate.trim());
  }
  if (params?.endDate?.trim()) {
    sp.set("end_date", params.endDate.trim());
  }
  if (params?.saleId?.trim()) {
    sp.set("sale_id", params.saleId.trim());
  }
  if (params?.returnId?.trim()) {
    sp.set("return_id", params.returnId.trim());
  }
  const qs = sp.toString();
  return qs ? `/finance?${qs}` : "/finance";
}
