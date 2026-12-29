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
    timeZone: "Asia/Ho_Chi_Minh",
  });
}

export const ORDER_STATUS_VI: Record<string, string> = {
  DRAFT_PREORDER: "Chờ cửa hàng báo lịch hẹn",
  AWAITING_CUSTOMER_ACCEPT: "Chờ khách xác nhận lịch",
  AWAITING_PAYMENT: "Chờ thanh toán",
  PAYMENT_PENDING: "Chờ xác minh chuyển khoản",
  PAID: "Đã thanh toán",
  CONFIRMED: "Đã xác nhận",
  COMPLETED: "Hoàn tất",
  CANCELLED: "Đã hủy",
  EXPIRED: "Hết hạn thanh toán",
  OUT_OF_STOCK: "Đã hết hàng",
  EXCEPTION_REVIEW: "Cần đối soát ngoại lệ",
};

export const PAYMENT_STATUS_VI: Record<string, string> = {
  NOT_PAYABLE_YET: "Chưa đến bước thanh toán",
  UNPAID: "Chưa thanh toán",
  PENDING: "Chờ xác minh chuyển khoản",
  PAID: "Đã thu tiền",
  FAILED: "Thanh toán thất bại",
  EXPIRED: "Hết hạn giữ hàng",
  RECONCILIATION_REQUIRED: "Cần đối soát",
  OVERPAID_REVIEW: "Cần đối soát khoản chuyển thừa",
  LATE_PAYMENT_EXCEPTION: "Đơn bị ảnh hưởng do thanh toán đến muộn",
  REFUND_PENDING: "Đang chờ hoàn tiền",
  PARTIALLY_REFUNDED: "Hoàn một phần",
  REFUNDED: "Đã hoàn tiền",
};

export const FULFILLMENT_STATUS_VI: Record<string, string> = {
  AWAITING_CONFIRMATION: "Đang chờ đóng gói",
  WAITING_STOCK_TRANSFER: "Chờ hàng chuyển về",
  WAITING_PREORDER_SUPPLY: "Chờ hàng nhập về",
  PENDING: "Đang chờ đóng gói",
  PREPARING: "Đang đóng gói hàng",
  TRANSFER_PENDING: "Đang điều chuyển kho",
  READY_FOR_PICKUP: "Sẵn sàng nhận tại quầy",
  PICKUP_OVERDUE: "Quá hạn nhận tại quầy",
  PACKED_READY_TO_SHIP: "Đã đóng gói",
  READY_TO_SHIP: "Đã đóng gói",
  HANDED_TO_CARRIER: "Đang giao hàng",
  OUT_FOR_DELIVERY: "Đang giao hàng",
  IN_TRANSIT: "Đang giao hàng",
  DELIVERED: "Khách đã nhận hàng",
  PICKED_UP: "Đã nhận tại quầy",
  DELIVERY_FAILED: "Giao thất bại — chờ kiểm hàng",
  RETURN_REQUESTED: "Đang xử lý hoàn/trả",
  RETURNED: "Đã hoàn trả kho",
  CANCELLED: "Đã hủy",
};

export const FULFILLMENT_MODE_VI: Record<string, string> = {
  PICKUP_IN_STOCK: "Nhận tại quầy (có sẵn)",
  TRANSFER_PICKUP: "Chuyển về cửa hàng khách chọn",
  PREORDER_PICKUP: "Đặt trước",
  DELIVERY: "Giao hàng tận nơi",
};

export const TICKET_STATUS_VI: Record<string, string> = {
  OPEN: "Mới tiếp nhận",
  IN_PROGRESS: "Đang xử lý",
  WAITING_CUSTOMER: "Chờ khách phản hồi",
  RESOLVED: "Đã giải quyết",
};

export const TICKET_PRIORITY_VI: Record<string, string> = {
  NORMAL: "Thường",
  HIGH: "Cao",
  URGENT: "Khẩn",
};

export const TICKET_TOPIC_VI: Record<string, string> = {
  ORDER_DELIVERY: "Đơn hàng & Giao nhận",
  PRODUCT_QUALITY: "Chất lượng & Đổi trả",
  RETURN_REFUND: "Hoàn tiền & Đối soát",
  PAYMENT_VOUCHER: "Thanh toán & Ưu đãi",
  GENERAL: "Tư vấn & Góp ý chung",
};

export const RETURN_STATUS_VI: Record<string, string> = {
  REQUESTED: "Chờ kiểm tra",
  APPROVED: "Đã duyệt chờ hoàn tiền",
  APPROVED_AWAITING_RETURN: "Đã duyệt, chờ nhận lại hàng",
  QC_COMPLETED: "Đã kiểm hàng",
  REJECTED: "Từ chối",
  CANCELLED: "Đã đóng theo đơn hủy",
  CLOSED: "Đã đóng",
  QC_PASSED: "Đạt kiểm hàng",
  QC_FAILED: "Không đạt kiểm hàng",
};

export const RETURN_TYPE_VI: Record<string, string> = {
  CANCEL_BEFORE_SHIP: "Yêu cầu hủy đơn",
  RETURN_AFTER_DELIVERY: "Yêu cầu trả hàng",
  PICKUP_NO_SHOW: "Khách không đến nhận",
  DELIVERY_FAILED_RETURN: "Giao không thành công",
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
  HERO_BANNERS: "Ảnh bìa nổi bật",
  POLICY_PAGE: "Trang chính sách",
  NAV_MENU: "Thanh điều hướng",
  BRANCH_LOCAL_NOTICE: "Thông báo chi nhánh",
};

export function labelOrFallback(map: Record<string, string>, code: string | null | undefined): string {
  if (!code) return "—";
  return map[code] ?? "Đang cập nhật";
}

export function normalizeBankNameVi(rawName?: string | null, bankBin?: string | null): string {
  const cleaned = (rawName ?? "").trim();
  if (!cleaned) {
    return (bankBin ?? "").trim() === "970422" ? "Ngân hàng TMCP Quân Đội (MB)" : "";
  }
  if (cleaned.includes("Ă") || cleaned.includes("á»") || cleaned.includes("Ä")) {
    if ((bankBin ?? "").trim() === "970422" || cleaned.includes("(MB)")) {
      return "Ngân hàng TMCP Quân Đội (MB)";
    }
  }
  return cleaned;
}
