import type {
  BalanceStockStatus,
  LotLabel,
  StockAdjustmentDocStatus,
  StockAdjustmentDocType,
  StockCutoverReconcileStatus,
  StockCutoverStatus,
  StockLedgerMovementType,
  StocktakeConflictLine,
  StocktakeConflictResolution,
  StocktakeStatus,
  StockTransferStatus,
  TransferDiscrepancyResolution,
} from "@/types/inventory";

export type InventoryBadgeVariant =
  | "default"
  | "teal"
  | "success"
  | "warning"
  | "danger"
  | "neutral";

export function formatSignedDeltaVi(delta: number): string {
  const formatted = Math.abs(delta).toLocaleString("vi-VN");
  if (delta > 0) {
    return `+${formatted}`;
  }
  if (delta < 0) {
    return `-${formatted}`;
  }
  return "0";
}

export function formatStockoutRateVi(pct: number | null | undefined): string {
  if (pct === null || pct === undefined || !Number.isFinite(pct)) {
    return "Chưa có dữ liệu";
  }
  return `${pct.toLocaleString("vi-VN", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })}%`;
}

export function getBalanceStockStatusMeta(status: BalanceStockStatus): {
  label: string;
  variant: InventoryBadgeVariant;
} {
  switch (status) {
    case "OUT_OF_STOCK":
      return { label: "Hết hàng", variant: "danger" };
    case "LOW_STOCK":
      return { label: "Sắp hết hàng", variant: "warning" };
    case "IN_STOCK":
      return { label: "Còn hàng", variant: "success" };
    case "THRESHOLD_NOT_SET":
      return { label: "Chưa đặt ngưỡng", variant: "neutral" };
  }
}

export function getMovementTypeMeta(type: StockLedgerMovementType): {
  label: string;
  variant: InventoryBadgeVariant;
} {
  switch (type) {
    case "OPENING_CUTOVER":
      return { label: "Mở sổ đầu kỳ", variant: "teal" };
    case "STOCKTAKE_GAIN":
      return { label: "Kiểm kê thừa", variant: "success" };
    case "STOCKTAKE_LOSS":
      return { label: "Kiểm kê thiếu", variant: "warning" };
    case "TRANSFER_OUT":
      return { label: "Xuất chuyển kho", variant: "default" };
    case "TRANSFER_IN":
      return { label: "Nhận chuyển kho", variant: "success" };
    case "TRANSFER_RETURN_IN":
      return { label: "Hoàn trả kho xuất", variant: "teal" };
    case "PURCHASE_RECEIPT":
      return { label: "Nhập mua nhà cung cấp", variant: "success" };
    case "VENDOR_RETURN_OUT":
      return { label: "Xuất trả nhà cung cấp", variant: "warning" };
    case "SALE_ISSUE":
      return { label: "Xuất bán hàng", variant: "default" };
    case "CUSTOMER_RETURN_RESTOCK":
      return { label: "Nhập lại hàng khách trả", variant: "success" };
    case "CUSTOMER_RETURN_DAMAGED_IN":
      return { label: "Nhận hàng khách trả hỏng", variant: "warning" };
    case "CUSTOMER_RETURN_DAMAGE_WRITEOFF":
      return { label: "Xuất hủy hàng khách trả lỗi", variant: "danger" };
    case "DAMAGE_LOSS":
      return { label: "Xuất hủy hư hỏng", variant: "danger" };
    case "DISCREPANCY_IN":
      return { label: "Bù chênh lệch tăng", variant: "success" };
    case "DISCREPANCY_OUT":
      return { label: "Xuất chênh lệch giảm", variant: "warning" };
    case "REVERSAL_IN":
      return { label: "Đảo bút toán (tăng)", variant: "teal" };
    case "REVERSAL_OUT":
      return { label: "Đảo bút toán (giảm)", variant: "warning" };
    case "LEGACY_ADJUSTMENT":
      return { label: "Điều chỉnh danh mục", variant: "neutral" };
    case "SNAPSHOT_RECONCILE":
      return { label: "Đối soát tệp chụp tồn", variant: "neutral" };
    case "COST_DECLARATION":
      return { label: "Khai giá vốn", variant: "teal" };
  }
}

export function getTransferStatusMeta(status: StockTransferStatus): {
  label: string;
  variant: InventoryBadgeVariant;
} {
  switch (status) {
    case "DRAFT":
      return { label: "Phiếu nháp", variant: "neutral" };
    case "IN_TRANSIT":
      return { label: "Đang vận chuyển", variant: "warning" };
    case "PARTIALLY_RECEIVED":
      return { label: "Đã nhận một phần", variant: "default" };
    case "RECEIVED":
      return { label: "Đã nhận", variant: "success" };
    case "CANCELLED":
      return { label: "Đã hủy", variant: "danger" };
  }
}

/** Expiry in words, so the colour is never the only signal. */
export function getLotExpiryMeta(
  lot: Pick<LotLabel, "expiry_date" | "expiry_date_type" | "days_until_expiry">,
): { label: string; variant: InventoryBadgeVariant } {
  if (!lot.expiry_date) {
    return { label: "Chưa có hạn dùng", variant: "neutral" };
  }
  const days = lot.days_until_expiry ?? 0;
  const label = `${lot.expiry_date_type === "BEST_BEFORE" ? "Dùng tốt nhất trước" : "HSD"} ${lot.expiry_date.split("-").reverse().join("/")}`;
  if (days < 0) {
    return { label: `${label} · đã hết hạn`, variant: "danger" };
  }
  if (days === 0) {
    return { label: `${label} · hết hạn hôm nay`, variant: "danger" };
  }
  if (days <= 30) {
    return { label: `${label} · còn ${days} ngày`, variant: "warning" };
  }
  return { label, variant: "success" };
}

export function getDiscrepancyResolutionLabel(
  resolution: TransferDiscrepancyResolution | null | undefined,
): string {
  switch (resolution) {
    case "WRITE_OFF_TRANSIT_LOSS":
      return "Hủy hao hụt đường đi";
    case "RETURN_TO_SOURCE":
      return "Hoàn trả kho xuất";
    default:
      return "Không chênh lệch";
  }
}

/** Stock on the shelf after posting with this choice; null while nothing is chosen. */
export function stocktakeQuantityAfter(
  line: Pick<StocktakeConflictLine, "quantity_if_keep_difference" | "quantity_if_keep_count">,
  choice: StocktakeConflictResolution | null,
): number | null {
  if (choice === null) return null;
  return choice === "KEEP_DIFFERENCE"
    ? line.quantity_if_keep_difference
    : line.quantity_if_keep_count;
}

export function getStocktakeStatusMeta(status: StocktakeStatus): {
  label: string;
  variant: InventoryBadgeVariant;
} {
  switch (status) {
    case "DRAFT":
      return { label: "Đang đếm (nháp)", variant: "warning" };
    case "POSTED":
      return { label: "Đã chốt sổ", variant: "success" };
    case "CANCELLED":
      return { label: "Đã hủy", variant: "danger" };
  }
}

export function getAdjustmentDocTypeMeta(type: StockAdjustmentDocType): {
  label: string;
  variant: InventoryBadgeVariant;
} {
  switch (type) {
    case "DAMAGE_WRITE_OFF":
      return { label: "Xuất hủy / hư hỏng", variant: "danger" };
    case "DISCREPANCY_ADJUSTMENT":
      return { label: "Xử lý chênh lệch", variant: "warning" };
    case "TRANSIT_DISCREPANCY_WRITE_OFF":
      return { label: "Hủy hao hụt đường đi", variant: "danger" };
    case "REVERSAL":
      return { label: "Chứng từ đảo bút toán", variant: "teal" };
  }
}

export function getAdjustmentDocStatusMeta(status: StockAdjustmentDocStatus): {
  label: string;
  variant: InventoryBadgeVariant;
} {
  if (status === "REVERSED") {
    return { label: "Đã đảo bút toán", variant: "neutral" };
  }
  return { label: "Đã ghi sổ", variant: "success" };
}

export function getCutoverStatusMeta(status: StockCutoverStatus): {
  label: string;
  variant: InventoryBadgeVariant;
} {
  switch (status) {
    case "STAGED":
      return { label: "Đã đối soát nháp", variant: "warning" };
    case "APPLIED":
      return { label: "Đã áp dụng mở sổ", variant: "success" };
    case "CANCELLED":
      return { label: "Đã hủy bỏ", variant: "danger" };
  }
}

export function getCutoverReconcileMeta(
  status: StockCutoverReconcileStatus,
): {
  label: string;
  variant: InventoryBadgeVariant;
} {
  if (status === "RECONCILED_OK") {
    return { label: "Khớp hoàn toàn", variant: "success" };
  }
  return { label: "Chênh lệch — bị chặn mở sổ", variant: "danger" };
}

export function getCostCoverageMeta(status: string | null | undefined): {
  label: string;
  variant: InventoryBadgeVariant;
} {
  switch (status) {
    case "FULL_VERIFIED":
      return { label: "Đủ giá nhập xác thực", variant: "success" };
    case "PARTIAL_OPENING_UNVERIFIED":
      return { label: "Một phần mở sổ chưa giá", variant: "warning" };
    case "ZERO_ON_HAND":
    case "ZERO_STOCK":
      return { label: "Tồn bằng 0", variant: "default" };
    default:
      return { label: "Tồn mở sổ chưa giá", variant: "neutral" };
  }
}

