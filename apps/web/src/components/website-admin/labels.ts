export function formatVnd(amount: number | null | undefined): string {
  const num = Number(amount ?? 0);
  if (!Number.isFinite(num)) return "0 ₫";
  return `${Math.round(num).toLocaleString("vi-VN")} ₫`;
}

export function formatDateTimeVi(raw: string | null | undefined): string {
  if (!raw) return "—";
  const dt = new Date(raw);
  if (Number.isNaN(dt.getTime())) return "—";
  return dt.toLocaleString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export const ORDER_STATUS_VI: Record<string, string> = {
  DRAFT_PREORDER: "Chờ duyệt đặt trước",
  AWAITING_CUSTOMER_ACCEPT: "Chờ khách xác nhận lịch",
  AWAITING_PAYMENT: "Chờ thanh toán",
  CONFIRMED: "Đã xác nhận",
  COMPLETED: "Hoàn tất",
  CANCELLED: "Đã hủy",
  EXPIRED: "Hết hạn giữ hàng",
  EXCEPTION_REVIEW: "Cần đối soát ngoại lệ",
};

export const PAYMENT_STATUS_VI: Record<string, string> = {
  NOT_PAYABLE_YET: "Chờ xác nhận lịch",
  UNPAID: "Chưa thanh toán",
  PENDING: "Chờ xác nhận thanh toán",
  PAID: "Đã thu tiền",
  FAILED: "Thanh toán thất bại",
  EXPIRED: "Hết hạn thanh toán",
  OVERPAID_REVIEW: "Cần rà soát khoản dư",
  REFUND_PENDING: "Đang chờ hoàn tiền",
  PARTIALLY_REFUNDED: "Hoàn một phần",
  REFUNDED: "Đã hoàn tiền",
};

export const FULFILLMENT_STATUS_VI: Record<string, string> = {
  PENDING: "Chờ xử lý",
  PREPARING: "Đang chuẩn bị hàng",
  TRANSFER_PENDING: "Đang điều chuyển kho",
  READY_FOR_PICKUP: "Sẵn sàng nhận tại quầy",
  PICKUP_OVERDUE: "Quá hạn nhận tại quầy",
  READY_TO_SHIP: "Chờ bàn giao vận chuyển",
  IN_TRANSIT: "Đang giao hàng",
  DELIVERED: "Đã giao thành công",
  PICKED_UP: "Đã nhận tại quầy",
  DELIVERY_FAILED: "Giao thất bại — chờ kiểm hàng",
  CANCELLED: "Đã hủy",
};

export const FULFILLMENT_MODE_VI: Record<string, string> = {
  PICKUP_IN_STOCK: "Nhận tại quầy (có sẵn)",
  TRANSFER_PICKUP: "Điều chuyển chi nhánh",
  PREORDER_PICKUP: "Đặt trước theo lịch hẹn",
  DELIVERY: "Giao hàng tận nơi",
};

export const TICKET_STATUS_VI: Record<string, string> = {
  OPEN: "Mới tiếp nhận",
  IN_PROGRESS: "Đang xử lý",
  WAITING_CUSTOMER: "Chờ khách phản hồi",
  RESOLVED: "Đã giải quyết",
};

export const RETURN_STATUS_VI: Record<string, string> = {
  REQUESTED: "Chờ kiểm tra",
  APPROVED: "Đã duyệt chờ hoàn tiền",
  REJECTED: "Từ chối",
  QC_PASSED: "Đạt kiểm hàng",
  QC_FAILED: "Không đạt kiểm hàng",
};

export const REFUND_STATUS_VI: Record<string, string> = {
  APPROVED_PENDING_PROVIDER: "Đã duyệt — chờ kết nối cổng",
  APPROVED_PENDING_MANUAL_PAYOUT: "Đã duyệt — chờ chuyển hoàn thủ công",
  PROVIDER_PROCESSING: "Cổng thanh toán đang xử lý",
  REFUNDED: "Đã hoàn tiền thành công",
  REJECTED_BY_PROVIDER: "Cổng từ chối",
};

export const BANK_TRANSFER_STATUS_VI: Record<string, string> = {
  AWAITING_TRANSFER: "Chờ chuyển khoản",
  CUSTOMER_REPORTED: "Khách đã báo chuyển",
  VERIFIED_PAID: "Đã xác nhận nhận tiền",
  RECONCILIATION_REQUIRED: "Cần đối soát",
  REJECTED: "Chưa xác minh được",
  EXPIRED: "Đã hết hạn",
  CANCELLED: "Đã hủy",
};

export const REVIEW_STATUS_VI: Record<string, string> = {
  PUBLISHED: "Đang hiển thị",
  HIDDEN_SPAM: "Đã ẩn",
  FLAGGED: "Gắn cờ xem xét",
};

export const CONTENT_TYPE_VI: Record<string, string> = {
  HOMEPAGE_BLOCKS: "Khối nội dung trang chủ",
  HERO_BANNERS: "Banner nổi bật",
  POLICY_PAGE: "Trang chính sách",
  NAV_MENU: "Thanh điều hướng",
  BRANCH_LOCAL_NOTICE: "Thông báo chi nhánh",
};

export function labelOrFallback(map: Record<string, string>, code: string | null | undefined): string {
  if (!code) return "—";
  return map[code] ?? "Đang cập nhật";
}
