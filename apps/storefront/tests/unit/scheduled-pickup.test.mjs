import assert from "node:assert/strict";
import test from "node:test";

import { isWaitingForSchedule, scheduledPickupSteps } from "../../src/lib/scheduled-pickup.ts";

const base = {
  fulfillment_mode: "TRANSFER_PICKUP",
  order_status: "CONFIRMED",
  payment_status: "PAID",
  fulfillment_status: "WAITING_STOCK_TRANSFER",
};
const currentStep = (order) => scheduledPickupSteps(order).findIndex((s) => s.state === "current");

test("each stage of the order points at the step the customer is waiting for", () => {
  assert.equal(currentStep({ ...base, order_status: "DRAFT_PREORDER", payment_status: "NOT_PAYABLE_YET" }), 0);
  assert.equal(currentStep({ ...base, order_status: "AWAITING_CUSTOMER_ACCEPT", payment_status: "NOT_PAYABLE_YET" }), 1);
  assert.equal(currentStep({ ...base, order_status: "AWAITING_PAYMENT", payment_status: "PENDING" }), 2);
  assert.equal(currentStep(base), 3);
  assert.equal(currentStep({ ...base, fulfillment_status: "PREPARING" }), 4);
  assert.equal(currentStep({ ...base, fulfillment_status: "READY_FOR_PICKUP" }), 5);
});

test("a finished order has every step done and a stopped order promises none", () => {
  const done = scheduledPickupSteps({ ...base, order_status: "COMPLETED", fulfillment_status: "PICKED_UP" });
  assert.ok(done.length === 6 && done.every((s) => s.state === "done"));
  for (const order_status of ["CANCELLED", "EXPIRED", "EXCEPTION_REVIEW"]) {
    assert.deepEqual(scheduledPickupSteps({ ...base, order_status }), []);
  }
  assert.deepEqual(scheduledPickupSteps({ ...base, fulfillment_mode: "DELIVERY" }), []);
});

test("an order without an agreed date is not payable", () => {
  assert.ok(isWaitingForSchedule({ order_status: "DRAFT_PREORDER" }));
  assert.ok(isWaitingForSchedule({ order_status: "AWAITING_CUSTOMER_ACCEPT" }));
  assert.ok(!isWaitingForSchedule({ order_status: "AWAITING_PAYMENT" }));
});
