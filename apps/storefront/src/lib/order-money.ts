/** Giải thích tiền của một đơn bằng lời, khi số đã chuyển khác số phải trả. Số liệu do máy chủ tính. */

export interface OrderMoney {
  order_status: string;
  payment_status: string;
  paid_amount_vnd: number;
  missing_amount_vnd?: number;
  refund_due_vnd?: number;
  refund_in_progress_vnd?: number;
}

export interface MoneyNotice {
  kind: "SHORT" | "CHECKING" | "PAID" | "RETURNING";
  badge: string;
  title: string;
  text: string;
}

const PAID = ["PAID", "OVERPAID_REVIEW", "PARTIALLY_REFUNDED", "REFUND_PENDING"];
const vnd = (amount: number) => `${Math.round(amount).toLocaleString("vi-VN")} ₫`;

/** Đơn đã được nhận tiền và vẫn đi tiếp, kể cả khi phần thừa còn đang trả lại. */
export function isPaidOrder(order: Pick<OrderMoney, "order_status" | "payment_status">): boolean {
  return PAID.includes(order.payment_status) && ["CONFIRMED", "COMPLETED"].includes(order.order_status);
}

export function describeOrderMoney(order: OrderMoney): MoneyNotice | null {
  const missing = order.missing_amount_vnd ?? 0;
  const back = (order.refund_due_vnd ?? 0) + (order.refund_in_progress_vnd ?? 0);
  if (isPaidOrder(order)) {
    return back > 0
      ? {
          kind: "PAID",
          badge: "Đã thanh toán",
          title: `Cửa hàng sẽ hoàn lại bạn ${vnd(back)}`,
          text: "Đơn hàng vẫn được chuẩn bị và giao bình thường trong lúc hoàn tiền.",
        }
      : null;
  }
  if (order.order_status === "CANCELLED" || order.order_status === "EXPIRED") {
    return back > 0
      ? { kind: "RETURNING", badge: "Đang hoàn tiền", title: `Cửa hàng sẽ hoàn lại bạn ${vnd(back)}`, text: "Đơn đã đóng và không giao hàng." }
      : null;
  }
  if (order.paid_amount_vnd > 0 && missing > 0) {
    return order.order_status === "AWAITING_PAYMENT" || order.order_status === "PAYMENT_PENDING"
      ? {
          kind: "SHORT",
          badge: "Còn thiếu tiền",
          title: `Bạn cần chuyển thêm ${vnd(missing)}`,
          text: `Cửa hàng đã nhận ${vnd(order.paid_amount_vnd)}. Vui lòng chuyển phần còn thiếu với đúng nội dung chuyển khoản bên dưới trước khi hết thời gian giữ hàng.`,
        }
      : {
          kind: "CHECKING",
          badge: "Chờ cửa hàng xử lý",
          title: "Đã hết thời gian giữ hàng",
          text: `Cửa hàng đã nhận ${vnd(order.paid_amount_vnd)}, còn thiếu ${vnd(missing)}. Bạn không cần chuyển thêm. Cửa hàng sẽ liên hệ và hoàn lại số tiền đã nhận nếu đơn không tiếp tục.`,
        };
  }
  if (
    order.order_status === "EXCEPTION_REVIEW" ||
    ["RECONCILIATION_REQUIRED", "OVERPAID_REVIEW", "LATE_PAYMENT_EXCEPTION"].includes(order.payment_status)
  ) {
    return {
      kind: "CHECKING",
      badge: "Chờ cửa hàng xác nhận",
      title: order.paid_amount_vnd > 0 ? `Cửa hàng đã nhận ${vnd(order.paid_amount_vnd)}` : "Cửa hàng đang kiểm tra khoản thanh toán",
      text: "Số tiền hoặc thời điểm chuyển chưa khớp với đơn. Cửa hàng sẽ xác nhận đơn hoặc hoàn lại tiền cho bạn.",
    };
  }
  return null;
}
