import test from "node:test";
import assert from "node:assert/strict";
import {
  readCustomerTokenFromCookies,
  resolveAllowedStorefrontRoute,
  validateStorefrontOrigin,
} from "../../src/lib/bff.ts";

test("storefront BFF allowlist strictly permits /api/v1/storefront/* only", () => {
  assert.deepEqual(resolveAllowedStorefrontRoute("GET", ["homepage-feed"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/homepage-feed",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("GET", ["catalog"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/catalog",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("POST", ["checkout", "orders"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/checkout/orders",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("GET", ["payments", "vnpay", "return-status"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/payments/vnpay/return-status",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("GET", ["payment-methods"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/payment-methods",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("POST", ["orders", "cord_0123456789abcdef", "bank-transfer"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/orders/cord_0123456789abcdef/bank-transfer",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("POST", ["orders", "cord_0123456789abcdef", "bank-transfer", "report"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/orders/cord_0123456789abcdef/bank-transfer/report",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("POST", ["orders", "cord_0123456789abcdef", "confirm-received"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/orders/cord_0123456789abcdef/confirm-received",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("POST", ["orders", "cord_0123456789abcdef", "service-review"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/orders/cord_0123456789abcdef/service-review",
  });
  assert.equal(resolveAllowedStorefrontRoute("GET", ["orders", "cord_0123456789abcdef", "confirm-received"]).ok, false);
  assert.equal(resolveAllowedStorefrontRoute("GET", ["orders", "cord_0123456789abcdef", "service-review"]).ok, false);
  assert.deepEqual(resolveAllowedStorefrontRoute("GET", ["notifications", "summary"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/notifications/summary",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("GET", ["cskh", "prefill"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/cskh/prefill",
  });
  assert.equal(resolveAllowedStorefrontRoute("POST", ["cskh", "prefill"]).ok, false);
  assert.deepEqual(resolveAllowedStorefrontRoute("GET", ["maps", "config"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/maps/config",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("POST", ["stores", "nearest"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/stores/nearest",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("POST", ["checkout", "shipping-quote"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/checkout/shipping-quote",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("POST", ["cart", "merge"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/cart/merge",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("GET", ["account", "frequent-items"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/account/frequent-items",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("GET", ["account", "loyalty"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/account/loyalty",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("GET", ["vouchers"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/vouchers",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("POST", ["vouchers", "UUDAI50K", "claim"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/vouchers/UUDAI50K/claim",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("POST", ["vouchers", "claim-batch"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/vouchers/claim-batch",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("GET", ["account", "vouchers"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/account/vouchers",
  });
  assert.equal(resolveAllowedStorefrontRoute("GET", ["vouchers", "UUDAI50K", "claim"]).ok, false);
  assert.equal(resolveAllowedStorefrontRoute("DELETE", ["account", "vouchers"]).ok, false);
  assert.deepEqual(resolveAllowedStorefrontRoute("GET", ["bundles"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/bundles",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("GET", ["stores", "loc_abc12345", "time-slots"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/stores/loc_abc12345/time-slots",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("GET", ["expiry-deals"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/expiry-deals",
  });
  assert.deepEqual(resolveAllowedStorefrontRoute("POST", ["alerts", "back-in-stock"]), {
    ok: true,
    upstreamPath: "/api/v1/storefront/alerts/back-in-stock",
  });
  assert.equal(resolveAllowedStorefrontRoute("POST", ["expiry-deals"]).ok, false);
  assert.equal(resolveAllowedStorefrontRoute("GET", ["alerts", "back-in-stock"]).ok, false);
  assert.equal(resolveAllowedStorefrontRoute("POST", ["concierge", "chat", "stream"]).ok, false);
  assert.equal(resolveAllowedStorefrontRoute("POST", ["account", "loyalty"]).ok, false);
  assert.equal(resolveAllowedStorefrontRoute("POST", ["vouchers"]).ok, false);
  assert.equal(resolveAllowedStorefrontRoute("POST", ["bundles"]).ok, false);
  assert.equal(resolveAllowedStorefrontRoute("POST", ["stores", "loc_abc12345", "time-slots"]).ok, false);
  assert.equal(resolveAllowedStorefrontRoute("GET", ["cart", "merge"]).ok, false);
  assert.equal(resolveAllowedStorefrontRoute("POST", ["account", "frequent-items"]).ok, false);
  assert.equal(resolveAllowedStorefrontRoute("POST", ["notifications", "summary"]).ok, false);
  // Block admin, internal, traversal, and webhook routes
  assert.equal(resolveAllowedStorefrontRoute("GET", ["commerce", "admin", "overview"]).ok, false);
  assert.equal(resolveAllowedStorefrontRoute("GET", ["auth", "users"]).ok, false);
  assert.equal(resolveAllowedStorefrontRoute("GET", ["..", "auth", "me"]).ok, false);
  assert.equal(resolveAllowedStorefrontRoute("GET", ["cskh", "stream"]).ok, false);
});

test("storefront cookie reader strictly ignores staff Retail cookie", () => {
  const fakeCookies = {
    get(name) {
      if (name === "retail_decision_session") return { value: "staff_secret_token" };
      if (name === "__Host-retail_decision_session") return { value: "staff_host_token" };
      return undefined;
    },
  };
  assert.equal(readCustomerTokenFromCookies(fakeCookies), undefined);
});

test("storefront CSRF origin validation rejects untrusted or missing origin", () => {
  assert.equal(validateStorefrontOrigin("http://127.0.0.1:3100", ["http://127.0.0.1:3100"]), true);
  assert.equal(validateStorefrontOrigin("http://127.0.0.1:3000", ["http://127.0.0.1:3100"]), false);
  assert.equal(validateStorefrontOrigin("https://evil.example", ["http://127.0.0.1:3100"]), false);
  assert.equal(validateStorefrontOrigin(null, ["http://127.0.0.1:3100"]), false);
});
