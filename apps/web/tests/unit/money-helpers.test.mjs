import assert from "node:assert/strict";
import test from "node:test";

import { resolveAllowedBffRoute } from "../../src/lib/auth/bff.ts";
import { describeNextStep, describeOrderSteps } from "../../src/components/website-admin/fulfillment-helpers.ts";
import { describeDecision, describeMoneyGap } from "../../src/components/website-admin/money-helpers.ts";

const row = {
  order_id: "cord_1", order_code: "ONL-1", location_name: "Cửa hàng", environment_mode: "SANDBOX_TEST",
  order_status: "AWAITING_PAYMENT", lifecycle_label_vi: "", total_payable_vnd: 120000, paid_amount_vnd: 100000,
  refunded_amount_vnd: 0, missing_amount_vnd: 20000, refund_due_vnd: 0, refund_in_progress_vnd: 0, refund_count: 0,
  hold_until: "2026-12-23T10:00:00Z", customer_reported_at: null, cancel_requested: false, summary_vi: null,
  decisions: ["WAIT_FOR_REST", "CANCEL_ORDER"],
};
const paid = { fulfillment_mode: "PICKUP_IN_STOCK", order_status: "CONFIRMED", payment_status: "OVERPAID_REVIEW", fulfillment_status: "PREPARING" };

test("each kind of money gap is named with its amount", () => {
  assert.match(describeMoneyGap(row), /thiếu 20\.000 ₫\. Hàng vẫn/);
  assert.match(describeMoneyGap({ ...row, order_status: "EXCEPTION_REVIEW", hold_until: null }), /hết thời gian giữ hàng/);
  const over = { ...row, paid_amount_vnd: 150000, missing_amount_vnd: 0, decisions: ["CONFIRM_ORDER", "CANCEL_ORDER"] };
  assert.match(describeMoneyGap(over), /thừa 30\.000 ₫/);
  assert.match(describeDecision(over, "CONFIRM_ORDER"), /Phần thừa 30\.000 ₫/);
  assert.match(describeDecision(over, "CANCEL_ORDER"), /hoàn 150\.000 ₫/);
  assert.match(describeMoneyGap({ ...over, order_status: "CONFIRMED", refund_due_vnd: 30000, decisions: [] }), /vẫn được xử lý/);
  assert.match(describeMoneyGap({ ...over, order_status: "CANCELLED", refund_due_vnd: 150000, decisions: [] }), /Đơn đã đóng/);
  assert.match(describeMoneyGap({ ...row, cancel_requested: true }), /yêu cầu hủy/);
});

test("a surplus or a part refund does not make a confirmed order look unpaid", () => {
  assert.deepEqual(describeOrderSteps({ ...paid, refund_due_vnd: 30000 }).map((s) => s.tone), ["warning", "active", "waiting"]);
  assert.deepEqual(describeOrderSteps({ ...paid, payment_status: "PARTIALLY_REFUNDED" }).map((s) => s.tone), ["done", "active", "waiting"]);
  assert.match(describeNextStep(paid, []), /Soạn xong hàng/);
  assert.match(describeNextStep({ ...paid, payment_status: "REFUNDED" }, []), /không giao hàng/);
});

test("an order short of money is never shown as ready to prepare", () => {
  const short = { ...paid, order_status: "AWAITING_PAYMENT", payment_status: "RECONCILIATION_REQUIRED", missing_amount_vnd: 20000 };
  assert.deepEqual(describeOrderSteps(short).map((s) => s.value), ["Mới nhận một phần", "Chưa bắt đầu", "Chưa bàn giao"]);
  assert.match(describeNextStep(short, []), /mới chuyển một phần/);
  assert.match(describeNextStep({ ...short, payment_status: "OVERPAID_REVIEW", missing_amount_vnd: 0 }, []), /chưa khớp đơn/);
  assert.match(describeNextStep({ ...short, order_status: "CANCELLED", refund_due_vnd: 100000 }, []), /trả lại khách/);
});

test("the browser may reach only the decision routes that exist", () => {
  const allowed = (method, ...path) => resolveAllowedBffRoute(method, ["commerce", "admin", ...path]).ok;
  assert.equal(allowed("GET", "money-decisions"), true);
  assert.equal(allowed("POST", "orders", "cord_abc123", "money-decision"), true);
  assert.equal(allowed("GET", "orders", "cord_abc123", "money-decision"), false);
  assert.equal(allowed("POST", "money-decisions"), false);
});
