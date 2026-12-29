import test from "node:test";
import assert from "node:assert/strict";
import { describeAddressLookupError } from "../../src/lib/map-errors.ts";

test("rate limit, timeout and backend outage are distinguished and retryable", () => {
  const rateLimited = describeAddressLookupError("MAP_RATE_LIMITED", "SUGGEST");
  assert.equal(rateLimited.retryable, true);
  assert.match(rateLimited.message, /bận/i);

  const timeout = describeAddressLookupError("MAP_TIMEOUT", "REVERSE");
  assert.equal(timeout.retryable, true);
  assert.match(timeout.message, /chậm/i);

  const backend = describeAddressLookupError("BACKEND_UNREACHABLE", "PLACE");
  assert.equal(backend.retryable, true);
  assert.match(backend.message, /máy chủ/i);
});

test("address not found and invalid coords are user-actionable and non-retryable", () => {
  const nf = describeAddressLookupError("MAP_ADDRESS_NOT_FOUND", "SUGGEST");
  assert.equal(nf.retryable, false);
  assert.equal(nf.serviceUnavailable, false);
  assert.match(nf.message, /bản đồ/i);

  const badCoord = describeAddressLookupError("MAP_INVALID_COORDINATES", "REVERSE");
  assert.equal(badCoord.retryable, false);
  assert.match(badCoord.message, /Hà Nội/i);
});

test("unknown codes fall back to a step-specific message without leaking raw code", () => {
  const res = describeAddressLookupError("SOME_INTERNAL_500", "ROUTE");
  assert.equal(res.retryable, true);
  assert.ok(!res.message.includes("SOME_INTERNAL_500"));
  assert.match(res.message, /tuyến đường/i);
});
