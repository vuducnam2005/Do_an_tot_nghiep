/** Quy tắc hiển thị của phần xử lý đơn. Việc được phép làm luôn do máy chủ trả về trong `available_actions`. */

export type OrderAction =
  | "PROPOSE_SCHEDULE"
  | "INITIATE_TRANSFER"
  | "RECHECK_HOLD"
  | "START_PREPARING"
  | "MARK_READY_FOR_PICKUP"
  | "VERIFY_PICKUP"
  | "PACK_READY_TO_SHIP"
  | "HAND_TO_CARRIER"
  | "MARK_DELIVERED"
  | "MARK_DELIVERY_FAILED"
  | "CANCEL_UNPAID"
  | "REQUEST_CANCEL";

export interface ScheduleOffer {
  schedule_id: string;
  version_no: number;
  proposed_ready_at: string;
  respond_by: string | null;
  can_respond: boolean;
  reason_vi: string;
  customer_decision: string;
}

export interface OrderSupply {
  lines: {
    sku: string;
    product_name: string;
    unit: string | null;
    needed: number;
    held_here: number;
    held_at_source: number;
    on_the_way: number;
    issued: number;
    missing: number;
    sellable_here: number;
    goods_receipts: string[];
  }[];
  transfers: {
    transfer_id: string;
    transfer_code: string;
    status: "DRAFT" | "IN_TRANSIT" | "PARTIALLY_RECEIVED" | "RECEIVED" | "CANCELLED";
    source_name: string;
    requested: number;
    dispatched: number;
    received: number;
    returned: number;
    lost: number;
  }[];
  sources: {
    location_id: string;
    location_name: string;
    covers_all: boolean;
    available: number;
    is_agreed_source: boolean;
  }[];
  schedule_overdue: boolean;
}

export interface OrderForStaff {
  fulfillment_mode: string;
  order_status: string;
  payment_status: string;
  fulfillment_status: string;
  cancel_request_status?: string | null;
  missing_amount_vnd?: number;
  refund_due_vnd?: number;
  promised_ready_at?: string | null;
  schedule_proposals?: ScheduleOffer[];
  supply?: OrderSupply | null;
}

export type StepTone = "done" | "active" | "waiting" | "warning";

export interface StepStatus {
  label: string;
  value: string;
  tone: StepTone;
}

const SCHEDULED_MODES = ["TRANSFER_PICKUP", "PREORDER_PICKUP"];
const GOODS_STILL_COMING = ["WAITING_STOCK_TRANSFER", "WAITING_PREORDER_SUPPLY"];
const HANDED_OVER = ["PICKED_UP", "DELIVERED"];

export function isScheduledMode(mode: string): boolean {
  return SCHEDULED_MODES.includes(mode);
}

/** Tiền đã đủ và hàng vẫn đi tiếp, dù phần thừa hoặc phần giảm bớt còn đang trả lại khách. */
const MONEY_IN = ["PAID", "OVERPAID_REVIEW", "PARTIALLY_REFUNDED", "REFUND_PENDING"];

export function isPaidForDelivery(order: Pick<OrderForStaff, "order_status" | "payment_status">): boolean {
  return MONEY_IN.includes(order.payment_status) && (order.order_status === "CONFIRMED" || order.order_status === "COMPLETED");
}

/** Ba việc tách riêng: thu tiền, chuẩn bị hàng, bàn giao. Xong việc này không có nghĩa là xong việc kia. */
export function describeOrderSteps(order: OrderForStaff): StepStatus[] {
  const { order_status: status, payment_status: payment, fulfillment_status: goods } = order;
  const closed = status === "CANCELLED" || status === "EXPIRED";
  const pay: Omit<StepStatus, "label"> =
    isPaidForDelivery(order)
      ? order.refund_due_vnd
        ? { value: "Đã thu, cần hoàn phần thừa", tone: "warning" }
        : { value: payment === "REFUND_PENDING" ? "Đã thu, đang hoàn một khoản" : "Đã thu tiền", tone: "done" }
      : order.missing_amount_vnd
        ? { value: "Mới nhận một phần", tone: "warning" }
      : closed
        ? { value: payment === "REFUNDED" ? "Đã hoàn tiền" : "Đơn đã đóng", tone: "waiting" }
        : payment === "NOT_PAYABLE_YET"
          ? { value: "Chưa đến bước thu tiền", tone: "waiting" }
          : payment === "UNPAID" || payment === "PENDING" || payment === "FAILED"
            ? { value: payment === "PENDING" ? "Chờ xác minh" : "Chờ khách trả tiền", tone: "active" }
            : { value: "Cần đối soát", tone: "warning" };

  let prepare: Omit<StepStatus, "label"> = { value: "Chưa bắt đầu", tone: "waiting" };
  let handover: Omit<StepStatus, "label"> = { value: "Chưa bàn giao", tone: "waiting" };
  if (closed) {
    prepare = handover = { value: "Không thực hiện", tone: "waiting" };
  } else if (HANDED_OVER.includes(goods)) {
    prepare = { value: "Đã chuẩn bị xong", tone: "done" };
    handover = { value: goods === "PICKED_UP" ? "Khách đã nhận" : "Đã giao tới khách", tone: "done" };
  } else if (isPaidForDelivery(order)) {
    if (GOODS_STILL_COMING.includes(goods)) {
      prepare = { value: goods === "WAITING_STOCK_TRANSFER" ? "Chờ hàng chuyển về" : "Chờ hàng nhập về", tone: "active" };
    } else if (goods === "AWAITING_CONFIRMATION" || goods === "PENDING") {
      prepare = { value: "Chờ xác nhận đóng gói", tone: "active" };
    } else if (goods === "PREPARING") {
      prepare = { value: order.fulfillment_mode === "DELIVERY" ? "Đang đóng gói" : "Đang chuẩn bị", tone: "active" };
    } else if (goods === "READY_FOR_PICKUP" || goods === "PICKUP_OVERDUE") {
      prepare = { value: "Đã sẵn sàng", tone: "done" };
      handover = goods === "PICKUP_OVERDUE" ? { value: "Khách quá hẹn", tone: "warning" } : { value: "Chờ khách đến nhận", tone: "active" };
    } else if (goods === "PACKED_READY_TO_SHIP") {
      prepare = { value: "Đã đóng gói", tone: "done" };
      handover = { value: "Sẵn sàng xuất giao", tone: "active" };
    } else if (goods === "HANDED_TO_CARRIER") {
      prepare = { value: "Đã đóng gói", tone: "done" };
      handover = { value: "Đang giao · Chờ khách xác nhận", tone: "active" };
    } else if (goods === "DELIVERY_FAILED") {
      prepare = { value: "Đã đóng gói", tone: "done" };
      handover = { value: "Giao chưa thành công", tone: "warning" };
    }
  }
  return [
    { label: "Thanh toán", ...pay },
    { label: "Chuẩn bị hàng", ...prepare },
    { label: "Bàn giao", ...handover },
  ];
}

/** Một câu nói rõ đơn đang chờ ai làm gì. */
export function describeNextStep(order: OrderForStaff, actions: readonly OrderAction[]): string {
  const { order_status: status, fulfillment_mode: mode } = order;
  if (order.cancel_request_status === "REQUESTED" || order.cancel_request_status === "APPROVED_AWAITING_RETURN") {
    return "Đơn đang có yêu cầu hủy. Duyệt hoặc từ chối yêu cầu ở mục Thanh toán & Đối soát trước khi xử lý tiếp.";
  }
  if ((status === "CANCELLED" || status === "EXPIRED") && order.refund_due_vnd) {
    return "Đơn đã đóng và còn tiền phải trả lại khách. Hoàn tiền ở mục Tiền cần quyết định, trang Thanh toán & Đối soát.";
  }
  if (status === "CANCELLED") return "Đơn đã hủy, không chuẩn bị hay giao hàng.";
  if (status === "EXPIRED") return "Đơn đã hết hạn thanh toán, không chuẩn bị hay giao hàng.";
  if (status === "COMPLETED") return "Đơn đã hoàn tất, khách đã nhận hàng.";
  if (status === "EXCEPTION_REVIEW") return "Tiền của đơn cần cửa hàng quyết định. Mở mục Tiền cần quyết định ở trang Thanh toán & Đối soát.";
  if (status === "DRAFT_PREORDER") return "Kiểm tra nguồn hàng rồi gửi ngày hẹn nhận cho khách.";
  if (status === "AWAITING_CUSTOMER_ACCEPT") return "Đang chờ khách trả lời ngày hẹn. Khách chưa phải thanh toán.";
  if (order.payment_status === "REFUNDED") return "Đã hoàn hết tiền nên không giao hàng. Lập yêu cầu hủy để đưa hàng về kho.";
  if (order.missing_amount_vnd) return "Khách mới chuyển một phần. Chờ khách chuyển bù hoặc hủy đơn ở mục Tiền cần quyết định.";
  if (order.payment_status === "RECONCILIATION_REQUIRED" || (order.payment_status === "OVERPAID_REVIEW" && !isPaidForDelivery(order))) {
    return "Tiền đã về nhưng chưa khớp đơn. Xác nhận hoặc hủy đơn ở mục Tiền cần quyết định, trang Thanh toán & Đối soát.";
  }
  if (!isPaidForDelivery(order)) {
    return "Đơn chưa thanh toán. Chỉ chuẩn bị và giao hàng sau khi đã nhận đủ tiền.";
  }
  if (actions.includes("INITIATE_TRANSFER")) {
    return "Lập phiếu chuyển để kho gửi đưa hàng về cửa hàng khách chọn.";
  }
  if (order.fulfillment_status === "WAITING_STOCK_TRANSFER") {
    return "Hàng đang trên đường. Đơn tự chuyển sang chuẩn bị khi cửa hàng nhận đủ.";
  }
  if (order.fulfillment_status === "WAITING_PREORDER_SUPPLY") {
    return "Chưa đủ hàng cho đơn. Khi nhập hoặc nhận chuyển kho, hàng được giữ cho đơn này theo thứ tự.";
  }
  if (actions.includes("VERIFY_PICKUP")) return "Hỏi mã nhận hàng của khách rồi xác nhận bàn giao.";
  if (mode === "DELIVERY") {
    if (order.fulfillment_status === "AWAITING_CONFIRMATION" || order.fulfillment_status === "PENDING") {
      return "Bước 1: Bấm Xác nhận đóng gói đơn hàng để thông báo ngay cho khách.";
    }
    if (order.fulfillment_status === "PREPARING") {
      return "Bước 2: Soạn và đóng gói xong kiện hàng, sau đó bấm Đã đóng gói hàng.";
    }
    if (order.fulfillment_status === "PACKED_READY_TO_SHIP") {
      return "Bước 3: Bấm Đang giao hàng ngay khi xuất giao để khách theo dõi trực tuyến.";
    }
    if (order.fulfillment_status === "HANDED_TO_CARRIER") {
      return "Đơn đang giao — khi khách bấm 'Đã nhận được hàng', đơn sẽ tự động hoàn tất và ghi sổ doanh thu.";
    }
  }
  if (order.fulfillment_status === "PREPARING") {
    return "Soạn xong hàng thì báo sẵn sàng cho khách.";
  }
  return "Chọn việc tiếp theo bên dưới.";
}

const pad = (n: number) => String(n).padStart(2, "0");

/** Ô nhập ngày giờ luôn hiểu là giờ Việt Nam, kể cả khi máy đặt múi giờ khác. */
export function vietnamInputToIso(value: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value)) return null;
  const at = new Date(`${value}:00+07:00`);
  return Number.isNaN(at.getTime()) ? null : at.toISOString();
}

export function toVietnamInput(at: Date): string {
  const vn = new Date(at.getTime() + 7 * 3_600_000);
  return `${vn.getUTCFullYear()}-${pad(vn.getUTCMonth() + 1)}-${pad(vn.getUTCDate())}T${pad(vn.getUTCHours())}:${pad(vn.getUTCMinutes())}`;
}

export function describeOfferDecision(offer: Pick<ScheduleOffer, "customer_decision" | "can_respond">): string {
  switch (offer.customer_decision) {
    case "PENDING":
      return offer.can_respond ? "Chờ khách trả lời" : "Quá hạn trả lời";
    case "ACCEPTED":
      return "Khách đã đồng ý";
    case "DECLINED":
      return "Khách muốn ngày khác";
    case "CANCEL_REQUESTED":
      return "Khách yêu cầu hủy";
    case "SUPERSEDED":
      return "Đã thay bằng ngày mới";
    case "EXPIRED":
      return "Quá hạn trả lời";
    default:
      return "Đã đóng";
  }
}
