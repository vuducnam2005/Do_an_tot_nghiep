import assert from "node:assert/strict";
import test from "node:test";

import {
  describeNextStep,
  describeOrderSteps,
  toVietnamInput,
  vietnamInputToIso,
} from "../../src/components/website-admin/fulfillment-helpers.ts";

const paid = {
  fulfillment_mode: "TRANSFER_PICKUP",
  order_status: "CONFIRMED",
  payment_status: "PAID",
  fulfillment_status: "WAITING_STOCK_TRANSFER",
};
const tones = (order) => describeOrderSteps(order).map((s) => s.tone);

test("money received does not count as goods prepared or handed over", () => {
  assert.deepEqual(tones(paid), ["done", "active", "waiting"]);
  assert.deepEqual(tones({ ...paid, fulfillment_status: "READY_FOR_PICKUP" }), ["done", "done", "active"]);
  assert.deepEqual(tones({ ...paid, order_status: "COMPLETED", fulfillment_status: "PICKED_UP" }), ["done", "done", "done"]);
  assert.deepEqual(tones({ ...paid, order_status: "DRAFT_PREORDER", payment_status: "NOT_PAYABLE_YET" }), ["waiting", "waiting", "waiting"]);
});

test("an order that needs its money checked is not shown as paid", () => {
  const [pay] = describeOrderSteps({ ...paid, order_status: "EXCEPTION_REVIEW", payment_status: "LATE_PAYMENT_EXCEPTION" });
  assert.deepEqual([pay.value, pay.tone], ["Cần đối soát", "warning"]);
});

test("the next step names who has to act", () => {
  assert.match(describeNextStep({ ...paid, order_status: "DRAFT_PREORDER", payment_status: "NOT_PAYABLE_YET" }, []), /gửi ngày hẹn/);
  assert.match(describeNextStep(paid, ["INITIATE_TRANSFER"]), /Lập phiếu chuyển/);
  assert.match(describeNextStep(paid, []), /trên đường/);
  assert.match(describeNextStep({ ...paid, cancel_request_status: "REQUESTED" }, ["INITIATE_TRANSFER"]), /yêu cầu hủy/);
});

test("the date field is Vietnam time whatever the computer is set to", () => {
  assert.equal(vietnamInputToIso("2027-01-05T09:30"), "2027-01-05T02:30:00.000Z");
  assert.equal(toVietnamInput(new Date("2027-01-05T20:05:00Z")), "2027-01-06T03:05");
  assert.equal(vietnamInputToIso(""), null);
});
