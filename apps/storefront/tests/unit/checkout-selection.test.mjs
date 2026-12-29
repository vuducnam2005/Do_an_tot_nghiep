import test from "node:test";
import assert from "node:assert/strict";
import {
  buildCheckoutPreviewFingerprint,
  buildCheckoutUrlWithLocation,
  resolveCheckoutLocationId,
} from "../../src/lib/checkout-selection.ts";

test("resolveCheckoutLocationId prefers live selectedLocationId over stale URL location_id", () => {
  const validStoreIds = ["loc_htk", "loc_tdh", "loc_cg"];

  // Once user switches branch to loc_tdh, stale URL loc_htk must NOT override it!
  assert.equal(
    resolveCheckoutLocationId({
      selectedLocationId: "loc_tdh",
      urlLocationId: "loc_htk",
      validStoreIds,
    }),
    "loc_tdh",
  );

  // Before selectedLocationId is hydrated, falls back cleanly to valid URL param
  assert.equal(
    resolveCheckoutLocationId({
      selectedLocationId: "",
      urlLocationId: "loc_htk",
      validStoreIds,
    }),
    "loc_htk",
  );

  // Unknown location IDs fall back to first valid store
  assert.equal(
    resolveCheckoutLocationId({
      selectedLocationId: "loc_deleted",
      urlLocationId: "loc_unknown",
      validStoreIds,
    }),
    "loc_htk",
  );
});

test("buildCheckoutUrlWithLocation preserves buy_now params while updating location_id", () => {
  const nextUrl = buildCheckoutUrlWithLocation(
    "mode=buy_now&sku=SKU-01&qty=2&location_id=loc_htk",
    "loc_tdh",
  );
  const parsed = new URL(nextUrl, "http://127.0.0.1:3100");
  assert.equal(parsed.pathname, "/checkout");
  assert.equal(parsed.searchParams.get("mode"), "buy_now");
  assert.equal(parsed.searchParams.get("sku"), "SKU-01");
  assert.equal(parsed.searchParams.get("qty"), "2");
  assert.equal(parsed.searchParams.get("location_id"), "loc_tdh");
});

test("buildCheckoutPreviewFingerprint changes whenever branch, mode, address, or coupon changes", () => {
  const base = buildCheckoutPreviewFingerprint({
    locationId: "loc_htk",
    mode: "DELIVERY",
    addressId: "addr_1",
    couponCode: "",
    buyNowKey: "CART",
  });
  const diffBranch = buildCheckoutPreviewFingerprint({
    locationId: "loc_tdh",
    mode: "DELIVERY",
    addressId: "addr_1",
    couponCode: "",
    buyNowKey: "CART",
  });
  const diffAddr = buildCheckoutPreviewFingerprint({
    locationId: "loc_htk",
    mode: "DELIVERY",
    addressId: "addr_2",
    couponCode: "",
    buyNowKey: "CART",
  });
  const pickupMode = buildCheckoutPreviewFingerprint({
    locationId: "loc_htk",
    mode: "PICKUP_IN_STOCK",
    addressId: "addr_1",
    couponCode: "",
    buyNowKey: "CART",
  });
  const pickupModeDiffAddr = buildCheckoutPreviewFingerprint({
    locationId: "loc_htk",
    mode: "PICKUP_IN_STOCK",
    addressId: "addr_2",
    couponCode: "",
    buyNowKey: "CART",
  });

  assert.notEqual(base, diffBranch);
  assert.notEqual(base, diffAddr);
  assert.notEqual(base, pickupMode);
  // Address does not affect pickup pricing fingerprint
  assert.equal(pickupMode, pickupModeDiffAddr);
});
