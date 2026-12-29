import type {
  CashflowPeriodPreset,
  DisbursementPaymentMethod,
  PaymentSettlementStatus,
  PurchaseOrderStatus,
  SupplierStatus,
} from "@/types/purchasing";

export type PurchasingTab = "receipts" | "disbursements" | "suppliers";

export const PURCHASING_TABS: readonly {
  id: PurchasingTab;
  label: string;
}[] = [
  { id: "receipts", label: "Phiếu nhập kho & Thanh toán" },
  { id: "disbursements", label: "Sổ phiếu chi tiền nhập hàng" },
  { id: "suppliers", label: "Nhà cung cấp & Đơn đặt hàng (PO)" },
] as const;

export const CASHFLOW_PERIOD_OPTIONS: readonly {
  value: Exclude<CashflowPeriodPreset, "all">;
  label: string;
}[] = [
  { value: "today", label: "Hôm nay" },
  { value: "7d", label: "7 ngày" },
  { value: "30d", label: "30 ngày" },
  { value: "mtd", label: "Tháng này" },
  { value: "custom", label: "Tùy chọn" },
] as const;

export function normalizePurchasingTab(
  raw: string | null | undefined,
): PurchasingTab {
  switch ((raw ?? "").trim().toLowerCase()) {
    case "disbursements":
    case "cashout":
      return "disbursements";
    case "suppliers":
    case "orders":
    case "costs":
      return "suppliers";
    case "receipts":
    default:
      return "receipts";
  }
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

export function getPaymentSettlementMeta(
  status: PaymentSettlementStatus | string | null | undefined,
): {
  label: string;
  variant: "success" | "warning" | "danger" | "neutral";
} {
  switch (status) {
    case "PAID":
      return { label: "Đã thanh toán đủ", variant: "success" };
    case "PARTIALLY_PAID":
      return { label: "Trả một phần", variant: "warning" };
    case "UNPAID":
      return { label: "Đang nợ NCC", variant: "danger" };
    case "UNTRACKED_NO_AP_SCOPE":
    default:
      return { label: "Chưa theo dõi TT", variant: "neutral" };
  }
}

export function getPaymentSettlementLabelVi(
  status: PaymentSettlementStatus | string | null | undefined,
): string {
  return getPaymentSettlementMeta(status).label;
}

export function getPaymentMethodLabelVi(
  method: DisbursementPaymentMethod | string | null | undefined,
): string {
  if (method === "CASH") return "Tiền mặt";
  if (method === "BANK_TRANSFER") return "Chuyển khoản";
  return String(method ?? "—");
}

export function suggestReasonableSellingPrice(costVnd: number): number | null {
  if (!Number.isFinite(costVnd) || costVnd <= 0) return null;
  const raw = costVnd / 0.76;
  const step = raw >= 20000 ? 500 : 100;
  const rounded = Math.ceil(raw / step) * step;
  return rounded > costVnd ? rounded : costVnd + step;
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

export interface ReceiptLotDraft {
  lot_code: string;
  quantity: string;
  manufactured_date: string;
  expiry_date: string;
  expiry_date_type: "EXPIRY" | "BEST_BEFORE";
}

export function getReceiptLotErrors(params: {
  accepted: number;
  lots: ReceiptLotDraft[];
  expiryRequired: boolean;
}): {
  line: string;
  lots: { lot_code?: string; quantity?: string; expiry_date?: string }[];
} {
  const { accepted, lots, expiryRequired } = params;
  const codes = lots.map((lot) => lot.lot_code.trim().toLowerCase());
  const lotErrors = lots.map((lot, index) => {
    const quantity = Number(lot.quantity);
    const errors: { lot_code?: string; quantity?: string; expiry_date?: string } = {};
    if (!codes[index]) {
      errors.lot_code = "Nhập mã lô.";
    } else if (codes.indexOf(codes[index]) !== index) {
      errors.lot_code = "Mã lô bị lặp.";
    }
    if (!Number.isInteger(quantity) || quantity <= 0) {
      errors.quantity = "Nhập số nguyên lớn hơn 0.";
    }
    if (expiryRequired && !lot.expiry_date) {
      errors.expiry_date = "Sản phẩm này bắt buộc có hạn dùng.";
    } else if (
      lot.expiry_date &&
      lot.manufactured_date &&
      lot.manufactured_date > lot.expiry_date
    ) {
      errors.expiry_date = "Hạn dùng phải sau ngày sản xuất.";
    }
    return errors;
  });
  const total = lots.reduce((sum, lot) => sum + (Number(lot.quantity) || 0), 0);
  let line = "";
  if (total > accepted) {
    line = `Các lô cộng lại là ${total.toLocaleString("vi-VN")}, vượt số thực nhận ${accepted.toLocaleString("vi-VN")}.`;
  } else if (expiryRequired && total < accepted) {
    line = `Cần ghi lô và hạn dùng cho đủ ${accepted.toLocaleString("vi-VN")} đơn vị.`;
  }
  return { line, lots: lotErrors };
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
