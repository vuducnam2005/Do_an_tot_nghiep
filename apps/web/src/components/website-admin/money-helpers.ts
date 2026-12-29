/** Không phụ thuộc tệp khác để kiểm thử chạy thẳng bằng Node. */
const formatVnd = (value: number) => `${value.toLocaleString("vi-VN")} ₫`;

export type MoneyDecision = "CONFIRM_ORDER" | "WAIT_FOR_REST" | "CANCEL_ORDER";

export interface MoneyDecisionRow {
  order_id: string;
  order_code: string;
  location_name: string;
  environment_mode: string;
  order_status: string;
  lifecycle_label_vi: string;
  total_payable_vnd: number;
  paid_amount_vnd: number;
  refunded_amount_vnd: number;
  missing_amount_vnd: number;
  refund_due_vnd: number;
  refund_in_progress_vnd: number;
  refund_count: number;
  hold_until: string | null;
  customer_reported_at: string | null;
  cancel_requested: boolean;
  summary_vi: string | null;
  /** Máy chủ quyết định việc nào làm được lúc này. */
  decisions: MoneyDecision[];
}

export const DECISION_BUTTON: Record<MoneyDecision, string> = {
  CONFIRM_ORDER: "Nhận đơn và giao",
  WAIT_FOR_REST: "Chờ khách chuyển bù",
  CANCEL_ORDER: "Hủy đơn, hoàn tiền",
};

/** Một câu nói rõ tiền đang lệch thế nào và cần ai làm gì. */
export function describeMoneyGap(row: MoneyDecisionRow): string {
  if (row.cancel_requested) return "Đang có yêu cầu hủy. Duyệt hoặc từ chối yêu cầu ở mục bên dưới trước.";
  if (row.missing_amount_vnd > 0 && row.paid_amount_vnd > 0) {
    return row.hold_until
      ? `Khách chuyển thiếu ${formatVnd(row.missing_amount_vnd)}. Hàng vẫn đang được giữ.`
      : `Khách chuyển thiếu ${formatVnd(row.missing_amount_vnd)} và đã hết thời gian giữ hàng.`;
  }
  if (row.refund_due_vnd > 0) {
    return row.order_status === "CONFIRMED" || row.order_status === "COMPLETED"
      ? `Khách chuyển thừa ${formatVnd(row.refund_due_vnd)}. Đơn vẫn được xử lý bình thường.`
      : `Đơn đã đóng, cần trả lại khách ${formatVnd(row.refund_due_vnd)}.`;
  }
  if (row.decisions.includes("CONFIRM_ORDER")) {
    const surplus = row.paid_amount_vnd - row.total_payable_vnd;
    return surplus > 0
      ? `Tiền đã đủ, thừa ${formatVnd(surplus)}. Chưa xác nhận đơn nên chưa giao hàng.`
      : "Tiền đã đủ nhưng đơn chưa được xác nhận.";
  }
  return row.paid_amount_vnd > 0 ? "Đơn đã hủy trước khi tiền đến. Đóng đơn rồi hoàn tiền cho khách." : "Đơn chưa nhận được tiền hợp lệ.";
}

/** Nói trước điều sẽ xảy ra, để người bấm biết tiền và hàng đi đâu. */
export function describeDecision(row: MoneyDecisionRow, decision: MoneyDecision): string {
  switch (decision) {
    case "CONFIRM_ORDER": {
      const surplus = row.paid_amount_vnd - row.total_payable_vnd;
      return surplus > 0
        ? `Đơn chuyển sang chuẩn bị hàng. Phần thừa ${formatVnd(surplus)} sẽ nằm trong danh sách cần hoàn.`
        : "Đơn chuyển sang chuẩn bị hàng như đơn đã thanh toán đủ.";
    }
    case "WAIT_FOR_REST":
      return `Tiếp tục giữ hàng thêm một thời gian để khách chuyển ${formatVnd(row.missing_amount_vnd)} còn thiếu. Khách nhìn thấy số tiền này trong đơn.`;
    case "CANCEL_ORDER":
      return row.paid_amount_vnd > row.refunded_amount_vnd
        ? `Đơn đóng ngay, hàng trở lại kệ bán. Sau đó cần hoàn ${formatVnd(row.paid_amount_vnd - row.refunded_amount_vnd)} cho khách.`
        : "Đơn đóng ngay, hàng trở lại kệ bán.";
  }
}
