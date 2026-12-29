import assert from "node:assert/strict";
import test from "node:test";

import {
  UNKNOWN_REFUND_TEXT,
  buildRefundKey,
  describeRefundStatus,
  getRefundActions,
  isRefundOutcomeUnclear,
} from "../../src/components/website-admin/refund-helpers.ts";

const sent = { is_sending: false, payment_reference: "ONL-1", sent_at: "2026-12-22T00:00:00Z", status_note_vi: null };

test("a refund that already left is never offered for sending again", () => {
  assert.deepEqual(getRefundActions({ ...sent, status: "APPROVED_PENDING_PROVIDER" }), ["SEND", "DROP"]);
  assert.deepEqual(getRefundActions({ ...sent, status: "APPROVED_PENDING_PROVIDER", payment_reference: null }), ["DROP"]);
  for (const status of ["PROVIDER_UNKNOWN", "PROVIDER_PROCESSING"]) {
    assert.deepEqual(getRefundActions({ ...sent, status }), ["CHECK", "SETTLE"]);
  }
  assert.deepEqual(getRefundActions({ ...sent, status: "PROVIDER_UNKNOWN", is_sending: true }), ["CHECK"]);
  for (const status of ["REFUNDED", "REJECTED_BY_PROVIDER", "FAILED"]) {
    assert.deepEqual(getRefundActions({ ...sent, status }), []);
  }
});

test("an unknown result is not called a failure", () => {
  const unknown = describeRefundStatus({ ...sent, status: "PROVIDER_UNKNOWN" });
  assert.deepEqual(unknown, { label: UNKNOWN_REFUND_TEXT, tone: "warning" });
  const lost = { ...sent, status: "PROVIDER_UNKNOWN", is_sending: true, status_note_vi: "Không trả lời" };
  assert.equal(describeRefundStatus(lost).label, UNKNOWN_REFUND_TEXT);
  assert.match(describeRefundStatus({ ...lost, status_note_vi: null }).label, /^Đang gửi/);
  assert.equal(describeRefundStatus({ ...sent, status: "FAILED", sent_at: null }).label, "Đã hủy trước khi gửi");
  assert.equal(describeRefundStatus({ ...sent, status: "SOMETHING_NEW" }).tone, "warning");
});

test("the key stays the same until the server has saved a refund", () => {
  const id = "cret_0123456789abcdef0123";
  assert.equal(buildRefundKey(id, 0), buildRefundKey(id, 0));
  assert.notEqual(buildRefundKey(id, 0), buildRefundKey(id, 1));
  assert.match(buildRefundKey(id, 12), /^[A-Za-z0-9._:-]{8,64}$/);
});

test("only a refusal from our own API is a clear outcome", () => {
  assert.equal(isRefundOutcomeUnclear(null), true);
  assert.equal(isRefundOutcomeUnclear(504), true);
  assert.equal(isRefundOutcomeUnclear(409), false);
  assert.equal(isRefundOutcomeUnclear(401), false);
});
