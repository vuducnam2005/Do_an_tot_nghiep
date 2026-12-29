export interface RefundRow {
  refund_id: string;
  order_id: string;
  order_code: string;
  return_request_id: string | null;
  refund_type: string;
  refund_channel: string;
  amount_vnd: number;
  status: string;
  status_note_vi: string | null;
  is_sending: boolean;
  needs_attention: boolean;
  reason_vi: string;
  request_code: string;
  payment_reference: string | null;
  payment_transaction_no: string | null;
  refund_transaction_no: string | null;
  payout_reference: string | null;
  approved_by: string | null;
  order_paid_vnd: number;
  order_refunded_vnd: number;
  order_pending_vnd: number;
  order_remaining_vnd: number;
  approved_return_vnd: number | null;
  sent_at: string | null;
  checked_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  history: { summary_vi: string; created_at: string }[];
}

export type RefundTone = "success" | "warning" | "danger" | "neutral";

export const UNKNOWN_REFUND_TEXT = "Chưa xác định kết quả, đang chờ kiểm tra";

export function describeRefundStatus(
  refund: Pick<RefundRow, "status" | "is_sending" | "sent_at" | "status_note_vi">,
): { label: string; tone: RefundTone } {
  switch (refund.status) {
    case "APPROVED_PENDING_PROVIDER":
      return { label: "Đã duyệt, chưa gửi cổng thanh toán", tone: "warning" };
    case "APPROVED_PENDING_MANUAL_PAYOUT":
      return { label: "Đã duyệt, chờ chuyển trả thủ công", tone: "warning" };
    case "PROVIDER_UNKNOWN":
      return refund.is_sending && !refund.status_note_vi
        ? { label: "Đang gửi, chờ cổng thanh toán trả lời", tone: "neutral" }
        : { label: UNKNOWN_REFUND_TEXT, tone: "warning" };
    case "PROVIDER_PROCESSING":
      return { label: "Cổng thanh toán đang xử lý", tone: "neutral" };
    case "REFUNDED":
      return { label: "Đã hoàn tiền", tone: "success" };
    case "REJECTED_BY_PROVIDER":
      return { label: "Cổng thanh toán từ chối", tone: "danger" };
    case "FAILED":
      return refund.sent_at
        ? { label: "Đã đối chiếu: tiền chưa được hoàn", tone: "danger" }
        : { label: "Đã hủy trước khi gửi", tone: "neutral" };
    default:
      return { label: "Cần kiểm tra", tone: "warning" };
  }
}

export type RefundAction = "SEND" | "DROP" | "CHECK" | "SETTLE" | "CONFIRM_PAYOUT";

/** What a person can do next. A request that already left is never offered for sending again. */
export function getRefundActions(
  refund: Pick<RefundRow, "status" | "is_sending" | "payment_reference">,
): RefundAction[] {
  switch (refund.status) {
    case "APPROVED_PENDING_PROVIDER":
      return refund.payment_reference ? ["SEND", "DROP"] : ["DROP"];
    case "APPROVED_PENDING_MANUAL_PAYOUT":
      return ["CONFIRM_PAYOUT"];
    case "PROVIDER_UNKNOWN":
      // The server accepts a result only a minute after sending, so a slow gateway cannot contradict it.
      return refund.is_sending ? ["CHECK"] : ["CHECK", "SETTLE"];
    case "PROVIDER_PROCESSING":
      return ["CHECK", "SETTLE"];
    default:
      return [];
  }
}

/**
 * The key comes from what the server has already saved, so it survives closing the dialog, reloading the page and
 * pressing again. It changes only after the server has recorded a refund for this return request (or order).
 */
export function buildRefundKey(sourceId: string, savedRefunds: number): string {
  return `rf:${sourceId}:${savedRefunds}`;
}

/** Without a clear refusal from our own API nobody knows whether the refund went out. */
export function isRefundOutcomeUnclear(httpStatus: number | null): boolean {
  return httpStatus === null || httpStatus >= 500;
}
