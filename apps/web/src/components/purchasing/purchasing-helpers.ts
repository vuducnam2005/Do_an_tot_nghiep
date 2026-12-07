import type {
  PaymentSettlementStatus,
  PurchaseOrderStatus,
  SupplierStatus,
} from "@/types/purchasing";

export type PurchasingTab = "orders" | "receipts" | "suppliers" | "costs";

export const PURCHASING_TABS: readonly {
  id: PurchasingTab;
  label: string;
}[] = [
  { id: "orders", label: "Đơn mua hàng" },
  { id: "receipts", label: "Phiếu nhận & trả NCC" },
  { id: "suppliers", label: "Nhà cung cấp & điều khoản" },
  { id: "costs", label: "Lịch sử giá nhập" },
] as const;

export function normalizePurchasingTab(
  raw: string | null | undefined,
): PurchasingTab {
  switch ((raw ?? "").trim().toLowerCase()) {
    case "receipts":
      return "receipts";
    case "suppliers":
      return "suppliers";
    case "costs":
      return "costs";
    default:
      return "orders";
  }
}

export function buildPurchasingDeepLink(params?: {
  tab?: PurchasingTab;
  status?: string;
  locationId?: string;
  supplierId?: string;
  poId?: string;
}): string {
  const search = new URLSearchParams();
  if (params?.tab && params.tab !== "orders") {
    search.set("tab", params.tab);
  }
  if (params?.status) {
    search.set("status", params.status);
  }
  if (params?.locationId) {
    search.set("locationId", params.locationId);
  }
  if (params?.supplierId) {
    search.set("supplierId", params.supplierId);
  }
  if (params?.poId) {
    search.set("poId", params.poId);
  }
  const query = search.toString();
  return query ? `/purchasing?${query}` : "/purchasing";
}

export function getPoStatusMeta(status: PurchaseOrderStatus | string): {
  label: string;
  variant:
    | "default"
    | "teal"
    | "success"
    | "warning"
    | "danger"
    | "neutral";
} {
  switch (status) {
    case "DRAFT":
      return { label: "Bản nháp", variant: "neutral" };
    case "SUBMITTED":
      return { label: "Chờ duyệt đặt", variant: "warning" };
    case "APPROVED":
      return { label: "Đã duyệt đặt", variant: "teal" };
    case "PARTIALLY_RECEIVED":
      return { label: "Nhận một phần", variant: "warning" };
    case "RECEIVED":
      return { label: "Đã nhận đủ", variant: "success" };
    case "CLOSED":
      return { label: "Đã đóng phần thiếu", variant: "default" };
    case "CANCELLED":
      return { label: "Đã hủy", variant: "danger" };
    default:
      return { label: status, variant: "neutral" };
  }
}

export function getSupplierStatusMeta(status: SupplierStatus | string): {
  label: string;
  variant: "success" | "neutral";
} {
  if (status === "ACTIVE") {
    return { label: "Đang hợp tác", variant: "success" };
  }
  return { label: "Ngừng giao dịch", variant: "neutral" };
}

export function getPaymentSettlementLabelVi(
  status: PaymentSettlementStatus | string | null | undefined,
): string {
  if (status === "UNTRACKED_NO_AP_SCOPE" || !status) {
    return "Chưa theo dõi thanh toán";
  }
  return String(status);
}

export function getCostSnapshotEventLabelVi(
  eventType: "RECEIPT_COSTED" | "VENDOR_RETURN_COST_REVERSAL" | string,
): {
  label: string;
  variant: "success" | "warning" | "neutral";
} {
  if (eventType === "RECEIPT_COSTED") {
    return { label: "Ghi nhận giá nhập kho", variant: "success" };
  }
  if (eventType === "VENDOR_RETURN_COST_REVERSAL") {
    return { label: "Hoàn trừ giá xuất trả", variant: "warning" };
  }
  return { label: eventType, variant: "neutral" };
}

export interface PurchaseLinePreviewResult {
  orderedBaseQty: number;
  contractBaseUnitCost: number;
  lineOrderedAmount: number;
  validationErrorVi: string | null;
}

export function previewPurchaseLineConversion(params: {
  orderedPurchaseQty: number;
  conversionFactor: number;
  unitPricePurchase: number;
  moqPurchaseUnits: number;
  orderMultiplePurchaseUnits: number;
}): PurchaseLinePreviewResult {
  const qty = Number.isFinite(params.orderedPurchaseQty)
    ? Math.trunc(params.orderedPurchaseQty)
    : 0;
  const factor = Math.max(1, Math.trunc(params.conversionFactor || 1));
  const unitPrice = Number.isFinite(params.unitPricePurchase)
    ? Math.max(0, params.unitPricePurchase)
    : 0;
  const moq = Math.max(1, Math.trunc(params.moqPurchaseUnits || 1));
  const multiple = Math.max(
    1,
    Math.trunc(params.orderMultiplePurchaseUnits || 1),
  );

  const orderedBaseQty = Math.max(0, qty) * factor;
  const contractBaseUnitCost = factor > 0 ? unitPrice / factor : 0;
  const lineOrderedAmount = Math.max(0, qty) * unitPrice;

  let validationErrorVi: string | null = null;
  if (qty < 1) {
    validationErrorVi = "Số lượng đặt mua phải từ 1 trở lên.";
  } else if (qty < moq) {
    validationErrorVi = `Số lượng đặt (${qty}) nhỏ hơn mức đặt tối thiểu (${moq}).`;
  } else if (multiple > 1 && qty % multiple !== 0) {
    validationErrorVi = `Số lượng đặt (${qty}) phải là bội số của ${multiple}.`;
  }

  return {
    orderedBaseQty,
    contractBaseUnitCost,
    lineOrderedAmount,
    validationErrorVi,
  };
}

export function previewReceiptEffectiveUnitCost(params: {
  acceptedBaseQty: number;
  conversionFactor: number;
  actualUnitPricePurchase: number;
  landedExtraCostAmount: number;
}): {
  totalLineCost: number;
  effectiveUnitCost: number;
} {
  const accepted = Math.max(0, Math.trunc(params.acceptedBaseQty || 0));
  const factor = Math.max(1, Math.trunc(params.conversionFactor || 1));
  const purchasePrice = Number.isFinite(params.actualUnitPricePurchase)
    ? Math.max(0, params.actualUnitPricePurchase)
    : 0;
  const extraCost = Number.isFinite(params.landedExtraCostAmount)
    ? Math.max(0, params.landedExtraCostAmount)
    : 0;

  if (accepted <= 0) {
    return {
      totalLineCost: extraCost,
      effectiveUnitCost: 0,
    };
  }

  const basePurchaseCost = (accepted * purchasePrice) / factor;
  const totalLineCost = Math.round((basePurchaseCost + extraCost) * 100) / 100;
  const effectiveUnitCost = Math.round((totalLineCost / accepted) * 100) / 100;

  return {
    totalLineCost,
    effectiveUnitCost,
  };
}

