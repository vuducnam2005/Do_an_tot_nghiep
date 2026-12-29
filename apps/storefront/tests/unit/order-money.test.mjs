import assert from "node:assert/strict";
import test from "node:test";

import { describeOrderMoney, isPaidOrder } from "../../src/lib/order-money.ts";

const order = { order_status: "AWAITING_PAYMENT", payment_status: "RECONCILIATION_REQUIRED", paid_amount_vnd: 100000, missing_amount_vnd: 20000 };

test("a short payment says how much is still needed while the goods are held", () => {
  const notice = describeOrderMoney(order);
  assert.equal(notice.kind, "SHORT");
  assert.match(notice.title, /20\.000 ₫/);
});

test("nobody is asked to send more once the goods are no longer held", () => {
  const notice = describeOrderMoney({ ...order, order_status: "EXCEPTION_REVIEW" });
  assert.equal(notice.kind, "CHECKING");
  assert.match(notice.text, /không cần chuyển thêm/);
});

test("a surplus never makes a confirmed order look stopped", () => {
  const paid = { order_status: "CONFIRMED", payment_status: "OVERPAID_REVIEW", paid_amount_vnd: 150000, refund_due_vnd: 30000 };
  assert.equal(isPaidOrder(paid), true);
  assert.match(describeOrderMoney(paid).title, /30\.000 ₫/);
  assert.equal(describeOrderMoney({ ...paid, payment_status: "PAID", refund_due_vnd: 0 }), null);
  assert.equal(isPaidOrder({ order_status: "AWAITING_PAYMENT", payment_status: "OVERPAID_REVIEW" }), false);
});

test("a closed order names the money that comes back, and nothing otherwise", () => {
  const closed = { order_status: "CANCELLED", payment_status: "RECONCILIATION_REQUIRED", paid_amount_vnd: 100000, refund_due_vnd: 100000 };
  assert.equal(describeOrderMoney(closed).kind, "RETURNING");
  assert.equal(describeOrderMoney({ ...closed, refund_due_vnd: 0 }), null);
  assert.equal(describeOrderMoney({ order_status: "AWAITING_PAYMENT", payment_status: "UNPAID", paid_amount_vnd: 0, missing_amount_vnd: 0 }), null);
});
