import type {
  CostBasisStatusAtIssue,
  ManualPaymentMethod,
  ManualPaymentStatus,
  OperationalPublishStatus,
  OperationalSaleOrderSummaryItem,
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
    return "Kích thước tệp Excel (.xlsx) vượt quá giới hạn tối đa 1,5 MB.";
  }
  if (isCsv && file.size > MAX_CSV_UPLOAD_BYTES) {
    return "Kích thước tệp CSV vượt quá giới hạn tối đa 2 MB.";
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

/** The customer's own name, or "" for the wording the system fills in when nobody typed one. */
export function getTypedCustomerName(label: string): string {
  const name = label.normalize("NFC").trim();
  const isFilledIn = /^(khách lẻ( tại quầy)?$|khách mã )/i.test(name);
  return isFilledIn || !/\p{L}/u.test(name) ? "" : name;
}

/** An unpaid sale must say who owes the money. The server checks again. */
export function getCustomerNameProblem(
  paymentStatus: ManualPaymentStatus,
  label: string,
): string | null {
  return paymentStatus === "UNPAID_MANUAL" && !getTypedCustomerName(label)
    ? "Vui lòng nhập tên khách hàng khi bán chưa thu tiền."
    : null;
}

/** The server's refusal of a nameless unpaid sale, to be shown at the field; null for any other error. */
export function readCustomerNameProblem(error: unknown): string | null {
  const { errorCode, message } = (error ?? {}) as { errorCode?: unknown; message?: unknown };
  return errorCode === "CUSTOMER_NAME_REQUIRED" && typeof message === "string" ? message : null;
}

/** Payment badge of a counter sale, receipts included. */
export function getSaleCollectionMeta(
  sale: Pick<OperationalSaleOrderSummaryItem, "status" | "payment_status" | "collection_status">,
): { label: string; variant: SalesBadgeVariant } {
  if (sale.status === "CONFIRMED" && sale.collection_status === "PARTIAL") {
    return { label: "Mới thu một phần", variant: "warning" };
  }
  if (sale.status === "CONFIRMED" && sale.collection_status === "NOTHING_DUE") {
    return { label: "Không còn phải thu", variant: "neutral" };
  }
  return getManualPaymentStatusMeta(sale.payment_status);
}

/** Why this amount cannot be recorded, or null when it can. The server checks again against the live balance. */
export function getReceiptAmountProblem(amount: string, outstanding: string): string | null {
  const typed = amount.trim();
  if (!/^\d+$/.test(typed) || BigInt(typed) === BigInt(0)) {
    return "Vui lòng nhập số tiền là số nguyên lớn hơn 0.";
  }
  return BigInt(typed) > BigInt(outstanding)
    ? `Khách chỉ còn nợ ${formatDecimalVnd(outstanding)}. Vui lòng nhập số tiền không lớn hơn mức này.`
    : null;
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
      return "Giá của quy cách";
    case "PRODUCT_BASE":
      return "Giá đơn vị gốc";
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

/** Orders keep the channel as a store name or, for the online shop, as a code. */
export function getSalesChannelLabel(channel: string): string {
  if (channel === "ONLINE_STOREFRONT") return "Cửa hàng trực tuyến";
  if (channel === "ONLINE_SANDBOX_TEST") return "Đơn thử trực tuyến";
  return channel;
}

export function getOrderOriginMeta(origin?: SalesOrderOrigin): {
  label: string;
  variant: SalesBadgeVariant;
} {
  if (origin === "OPERATIONAL_POS") {
    return { label: "Đơn bán mới tại quầy", variant: "teal" };
  }
  if (origin === "ONLINE_STOREFRONT") {
    return { label: "Cửa hàng trực tuyến", variant: "default" };
  }
  return { label: "Tệp nhập lịch sử", variant: "neutral" };
}

export function getUnifiedOrderStatusMeta(status?: string | null): {
  label: string;
  variant: SalesBadgeVariant;
} | null {
  if (!status) return null;
  switch (status.toUpperCase()) {
    case "DRAFT":
      return { label: "Đơn nháp", variant: "warning" };
    case "CONFIRMED":
      return { label: "Đã xác nhận", variant: "success" };
    case "COMPLETED":
    case "DELIVERED":
      return { label: "Hoàn tất", variant: "success" };
    case "PENDING_CONFIRMATION":
    case "NEW":
      return { label: "Chờ xác nhận", variant: "warning" };
    case "PACKING":
    case "READY_TO_SHIP":
    case "SHIPPING":
      return { label: "Đang giao hàng", variant: "default" };
    case "CANCELLED":
      return { label: "Đã hủy", variant: "neutral" };
    case "RETURNED":
    case "REFUNDED":
      return { label: "Hoàn / trả", variant: "warning" };
    default:
      return { label: "Đã ghi nhận", variant: "neutral" };
  }
}

export function getUnifiedPaymentStatusMeta(status?: string | null): {
  label: string;
  variant: SalesBadgeVariant;
} | null {
  if (!status) return null;
  switch (status.toUpperCase()) {
    case "PAID_MANUAL":
      return { label: "Đã thu (thủ công)", variant: "success" };
    case "UNPAID_MANUAL":
      return { label: "Chưa thu tiền", variant: "warning" };
    case "PAID":
    case "PAID_VERIFIED":
      return { label: "Đã thanh toán (xác nhận)", variant: "success" };
    case "PENDING":
    case "PENDING_PAYMENT":
    case "UNPAID":
      return { label: "Chờ thanh toán", variant: "warning" };
    case "COD_PENDING":
      return { label: "Thu hộ khi giao", variant: "neutral" };
    case "FAILED":
    case "EXPIRED":
      return { label: "Thanh toán lỗi", variant: "danger" };
    case "REFUNDED":
      return { label: "Đã hoàn tiền", variant: "neutral" };
    default:
      return null;
  }
}

export function getUnifiedStockIssueMeta(status?: string | null): {
  label: string;
  variant: SalesBadgeVariant;
} | null {
  if (!status) return null;
  switch (status.toUpperCase()) {
    case "ISSUED":
      return { label: "Đã xuất kho", variant: "teal" };
    case "NOT_ISSUED":
      return { label: "Chưa xuất kho", variant: "neutral" };
    case "RESERVED":
      return { label: "Đã giữ hàng", variant: "warning" };
    case "PENDING_ALLOCATION":
      return { label: "Chờ xuất kho", variant: "warning" };
    default:
      return null;
  }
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

/** Where a sale date stands against the server's Vietnam day; ISO days compare as text. */
export type SaleDateState = "today" | "future" | "allowed" | "denied";

export interface SaleDateProblem {
  field: "date" | "reason";
  message: string;
}

export function getSaleDateState(
  saleDate: string,
  businessDate: string,
  canBackdate: boolean,
): SaleDateState {
  if (saleDate === businessDate) return "today";
  if (saleDate > businessDate) return "future";
  return canBackdate ? "allowed" : "denied";
}

/** What stops the confirmation, checked before asking the server (which decides on its own clock). */
export function getSaleDateProblem(
  state: SaleDateState,
  reason: string,
): SaleDateProblem | null {
  if (state === "future") {
    return { field: "date", message: "Không thể xác nhận đơn cho ngày trong tương lai." };
  }
  if (state === "denied") {
    return { field: "date", message: "Bạn không có quyền ghi lùi ngày bán." };
  }
  if (state === "allowed" && !reason.trim()) {
    return { field: "reason", message: "Vui lòng nhập lý do ghi lùi ngày." };
  }
  return null;
}

/** The server's refusal of a sale date, to be shown next to the field; null for any other error. */
export function readSaleDateProblem(error: unknown): SaleDateProblem | null {
  const { errorCode, message } = (error ?? {}) as { errorCode?: unknown; message?: unknown };
  if (typeof message !== "string") return null;
  if (errorCode === "SALE_DATE_IN_FUTURE" || errorCode === "BACKDATE_NOT_ALLOWED") {
    return { field: "date", message };
  }
  return errorCode === "BACKDATE_REASON_REQUIRED" ? { field: "reason", message } : null;
}
