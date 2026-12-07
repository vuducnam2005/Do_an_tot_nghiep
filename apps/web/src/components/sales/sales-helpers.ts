import type {
  CostBasisStatusAtIssue,
  ManualPaymentMethod,
  ManualPaymentStatus,
  OperationalPublishStatus,
  OperationalSaleStatus,
  PriceSourceSnapshot,
  SalesImportBatchSummary,
  SalesImportStatus,
  SalesOrderAction,
  SalesOrderOrigin,
  SalesPublishStatus,
} from "@/types/sales";

export const MAX_CSV_UPLOAD_BYTES = 2 * 1024 * 1024;
export const MAX_XLSX_UPLOAD_BYTES = 1_572_864;
export const POLL_BACKOFF_DELAYS_MS = [500, 800, 1200, 1800, 2500, 3000] as const;

const vndIntegerFormatter = new Intl.NumberFormat("vi-VN");

export function formatDecimalVnd(rawAmount: string, currency = "VND"): string {
  const trimmed = rawAmount.trim();
  if (!/^-?\d+$/.test(trimmed)) {
    return `${rawAmount} ${currency}`;
  }
  const formatted = vndIntegerFormatter.format(BigInt(trimmed));
  return currency.toUpperCase() === "VND"
    ? `${formatted} ₫`
    : `${formatted} ${currency.toUpperCase()}`;
}


export function validateCsvFileCandidate(file: {
  name: string;
  size: number;
}): string | null {
  const lower = file.name.trim().toLowerCase();
  if (!lower.endsWith(".csv")) {
    return "Chỉ hỗ trợ tệp định dạng .csv (mã hóa UTF-8).";
  }
  if (file.size <= 0) {
    return "Tệp CSV đang trống, không có dữ liệu để kiểm tra.";
  }
  if (file.size > MAX_CSV_UPLOAD_BYTES) {
    return "Kích thước tệp vượt quá giới hạn tối đa 2 MiB.";
  }
  return null;
}

export function validateSalesFileCandidate(file: {
  name: string;
  size: number;
}): string | null {
  const lower = file.name.trim().toLowerCase();
  if (lower.endsWith(".xlsm") || lower.endsWith(".xlsb") || lower.endsWith(".xls")) {
    return "Không hỗ trợ tệp chứa macro (.xlsm) hoặc định dạng Excel cũ (.xls). Vui lòng dùng .xlsx hoặc .csv.";
  }
  const isCsv = lower.endsWith(".csv");
  const isXlsx = lower.endsWith(".xlsx");
  if (!isCsv && !isXlsx) {
    return "Chỉ hỗ trợ tệp định dạng .csv (UTF-8) hoặc Excel .xlsx.";
  }
  if (file.size <= 0) {
    return "Tệp đang trống, không có dữ liệu để kiểm tra.";
  }
  if (isXlsx && file.size > MAX_XLSX_UPLOAD_BYTES) {
    return "Kích thước tệp Excel (.xlsx) vượt quá giới hạn tối đa 1,5 MiB.";
  }
  if (isCsv && file.size > MAX_CSV_UPLOAD_BYTES) {
    return "Kích thước tệp CSV vượt quá giới hạn tối đa 2 MiB.";
  }
  return null;
}

export async function readBrowserFileAsBase64(file: File): Promise<string> {
  const buffer = await file.arrayBuffer();
  const bytes = new Uint8Array(buffer);
  const chunkSize = 0x8000;
  const parts: string[] = [];
  for (let i = 0; i < bytes.length; i += chunkSize) {
    const slice = bytes.subarray(i, i + chunkSize);
    parts.push(String.fromCharCode(...slice));
  }
  return btoa(parts.join(""));
}

export type SalesBadgeVariant =
  | "default"
  | "teal"
  | "warning"
  | "success"
  | "danger"
  | "neutral";

export function getImportStatusMeta(status: SalesImportStatus): {
  label: string;
  variant: SalesBadgeVariant;
} {
  switch (status) {
    case "PREVIEW_VALID":
      return { label: "Hợp lệ, chờ xác nhận", variant: "default" };
    case "PREVIEW_INVALID":
      return { label: "Có lỗi / xung đột", variant: "danger" };
    case "QUEUED":
      return { label: "Đang xếp hàng", variant: "neutral" };
    case "COMMITTING":
      return { label: "Đang lưu giao dịch", variant: "warning" };
    case "COMMITTED":
      return { label: "Đã lưu giao dịch", variant: "success" };
    case "FAILED_COMMIT":
      return { label: "Lưu giao dịch thất bại", variant: "danger" };
  }
}

export function getPublishStatusMeta(status: SalesPublishStatus): {
  label: string;
  variant: SalesBadgeVariant;
} {
  switch (status) {
    case "NOT_STARTED":
      return { label: "Chưa cập nhật báo cáo", variant: "neutral" };
    case "PENDING":
      return { label: "Chờ cập nhật báo cáo", variant: "warning" };
    case "PUBLISHING":
      return { label: "Đang tổng hợp báo cáo", variant: "default" };
    case "PUBLISHED":
      return { label: "Đã cập nhật báo cáo", variant: "teal" };
    case "FAILED_PUBLISH":
      return { label: "Lỗi cập nhật báo cáo", variant: "danger" };
  }
}

export function getOrderActionMeta(action: SalesOrderAction): {
  label: string;
  variant: SalesBadgeVariant;
} {
  switch (action) {
    case "NEW":
      return { label: "Đơn mới", variant: "success" };
    case "DUPLICATE_SKIP":
      return { label: "Trùng khớp (bỏ qua)", variant: "neutral" };
    case "CONFLICT":
      return { label: "Xung đột dữ liệu", variant: "danger" };
  }
}

export function isImportBatchTerminal(batch: SalesImportBatchSummary): boolean {
  if (batch.import_status === "FAILED_COMMIT") {
    return true;
  }
  if (
    batch.import_status === "COMMITTED" &&
    (batch.publish_status === "PUBLISHED" || batch.publish_status === "FAILED_PUBLISH")
  ) {
    return true;
  }
  return false;
}

export function getNextPollDelayMs(attempt: number): number {
  const index = Math.min(Math.max(0, attempt), POLL_BACKOFF_DELAYS_MS.length - 1);
  return POLL_BACKOFF_DELAYS_MS[index];
}

export function getOperationalSaleStatusMeta(status: OperationalSaleStatus): {
  label: string;
  variant: SalesBadgeVariant;
} {
  switch (status) {
    case "DRAFT":
      return { label: "Đơn nháp (chưa xuất kho)", variant: "warning" };
    case "CONFIRMED":
      return { label: "Đã xác nhận & xuất kho", variant: "success" };
    case "CANCELLED":
      return { label: "Đã hủy đơn nháp", variant: "neutral" };
  }
}

export function getOperationalPublishStatusMeta(
  status: OperationalPublishStatus,
): {
  label: string;
  variant: SalesBadgeVariant;
} {
  switch (status) {
    case "NOT_APPLICABLE":
      return { label: "Chưa chốt đơn", variant: "neutral" };
    case "PENDING":
      return { label: "Chờ cập nhật Tổng quan", variant: "warning" };
    case "PUBLISHING":
      return { label: "Đang cập nhật Tổng quan", variant: "default" };
    case "PUBLISHED":
      return { label: "Đã đồng bộ Tổng quan", variant: "teal" };
    case "FAILED_PUBLISH":
      return { label: "Cần thử đồng bộ lại", variant: "danger" };
  }
}

export function getManualPaymentMethodLabel(method: ManualPaymentMethod): string {
  switch (method) {
    case "CASH_MANUAL":
      return "Tiền mặt tại quầy";
    case "BANK_TRANSFER_MANUAL":
      return "Chuyển khoản (ghi nhận thủ công)";
    case "CARD_POS_MANUAL":
      return "Thẻ quẹt tại quầy (thủ công)";
    case "EWALLET_MANUAL":
      return "Ví điện tử (ghi nhận thủ công)";
  }
}

export function getManualPaymentStatusMeta(status: ManualPaymentStatus): {
  label: string;
  variant: SalesBadgeVariant;
} {
  switch (status) {
    case "PAID_MANUAL":
      return { label: "Đã thu tiền (thủ công)", variant: "success" };
    case "UNPAID_MANUAL":
      return { label: "Chưa thu tiền", variant: "warning" };
  }
}

export function getPriceSourceLabel(source: PriceSourceSnapshot): string {
  switch (source) {
    case "LOCATION_PRICE_LIST":
      return "Bảng giá cửa hàng";
    case "CHANNEL_PRICE_LIST":
      return "Bảng giá kênh bán";
    case "GLOBAL_PRICE_LIST":
      return "Bảng giá chung";
    case "VARIANT_BASE":
      return "Giá niêm yết biến thể";
    case "PRODUCT_BASE":
      return "Giá niêm yết cơ bản";
    case "MANUAL_OVERRIDE":
      return "Giá điều chỉnh tại quầy";
  }
}

export function getCostBasisAtIssueLabel(
  status: CostBasisStatusAtIssue,
): string {
  switch (status) {
    case "VERIFIED_WEIGHTED_AVG":
      return "Giá vốn bình quân xác thực";
    case "PARTIAL_OPENING_UNVERIFIED":
      return "Còn phần mở sổ chưa có giá nhập";
    case "UNVERIFIED_OPENING_ONLY":
      return "Tồn mở sổ (chưa xác nhận giá nhập)";
    case "NOT_ISSUED":
      return "Chưa xuất kho";
  }
}

export function getOrderOriginMeta(origin?: SalesOrderOrigin): {
  label: string;
  variant: SalesBadgeVariant;
} {
  if (origin === "OPERATIONAL_POS") {
    return { label: "Đơn bán mới tại quầy", variant: "teal" };
  }
  return { label: "Tệp nhập lịch sử", variant: "neutral" };
}

export function isOperationalSalePublishTerminal(
  status: OperationalPublishStatus,
): boolean {
  return (
    status === "NOT_APPLICABLE" ||
    status === "PUBLISHED" ||
    status === "FAILED_PUBLISH"
  );
}
