/** Hai hình thức nhận tại cửa hàng cần hẹn ngày trước khi thanh toán. */
export type ScheduledPickupMode = "TRANSFER_PICKUP" | "PREORDER_PICKUP";

export interface ScheduleOffer {
  schedule_id: string;
  version_no: number;
  proposed_ready_at: string;
  respond_by: string | null;
  can_respond: boolean;
  reason_vi: string;
  customer_decision: string;
}

export interface ScheduledOrder {
  fulfillment_mode: string;
  order_status: string;
  payment_status: string;
  fulfillment_status: string;
}

export const SCHEDULED_PICKUP_COPY: Record<ScheduledPickupMode, { title: string; description: string }> = {
  TRANSFER_PICKUP: {
    title: "Chuyển về cửa hàng bạn chọn",
    description: "Hàng còn ở nơi khác. Cửa hàng báo ngày nhận, bạn đồng ý rồi mới thanh toán.",
  },
  PREORDER_PICKUP: {
    title: "Đặt trước",
    description: "Hàng đang tạm hết. Cửa hàng báo ngày dự kiến có hàng, bạn đồng ý rồi mới thanh toán.",
  },
};

export function isScheduledPickup(mode: string): mode is ScheduledPickupMode {
  return mode === "TRANSFER_PICKUP" || mode === "PREORDER_PICKUP";
}

/** Đơn còn ở bước hẹn ngày: chưa có gì để thanh toán. */
export function isWaitingForSchedule(order: Pick<ScheduledOrder, "order_status">): boolean {
  return order.order_status === "DRAFT_PREORDER" || order.order_status === "AWAITING_CUSTOMER_ACCEPT";
}

export type StepState = "done" | "current" | "todo";

const CLOSED = ["CANCELLED", "EXPIRED", "EXCEPTION_REVIEW"];

/** Các bước khách nhìn thấy. Trả về rỗng khi đơn đã dừng, vì lúc đó không còn bước nào sắp tới. */
export function scheduledPickupSteps(order: ScheduledOrder): { label: string; state: StepState }[] {
  if (!isScheduledPickup(order.fulfillment_mode) || CLOSED.includes(order.order_status)) return [];
  const labels = [
    "Cửa hàng báo ngày nhận",
    "Bạn đồng ý ngày nhận",
    "Thanh toán",
    order.fulfillment_mode === "TRANSFER_PICKUP" ? "Hàng chuyển về cửa hàng" : "Hàng về cửa hàng",
    "Chuẩn bị hàng",
    "Nhận tại cửa hàng",
  ];
  let current = 5;
  if (order.order_status === "COMPLETED") current = labels.length;
  else if (order.order_status === "DRAFT_PREORDER") current = 0;
  else if (order.order_status === "AWAITING_CUSTOMER_ACCEPT") current = 1;
  else if (order.order_status !== "CONFIRMED") current = 2;
  else if (order.fulfillment_status.startsWith("WAITING_")) current = 3;
  else if (order.fulfillment_status === "PREPARING") current = 4;
  return labels.map((label, i) => ({ label, state: i < current ? "done" : i === current ? "current" : "todo" }));
}

export function describeOfferDecision(decision: string): string {
  switch (decision) {
    case "ACCEPTED":
      return "Bạn đã đồng ý";
    case "DECLINED":
      return "Bạn chọn chờ ngày khác";
    case "CANCEL_REQUESTED":
      return "Bạn yêu cầu hủy đơn";
    case "SUPERSEDED":
      return "Đã thay bằng ngày mới";
    case "EXPIRED":
      return "Quá hạn trả lời";
    default:
      return "Đã đóng";
  }
}
