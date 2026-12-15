import test from "node:test";
import assert from "node:assert/strict";
import {
  readCustomerTokenFromCookies,
  resolveAllowedStorefrontRoute,
  validateStorefrontOrigin,
} from "../../src/lib/bff.ts";

test("storefront BFF allowlist strictly permits /api/v1/storefront/* only", () => {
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
