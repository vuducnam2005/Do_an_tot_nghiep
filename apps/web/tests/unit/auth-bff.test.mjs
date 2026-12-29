import assert from "node:assert/strict";
import test from "node:test";
import {
  AI_BFF_UPSTREAM_TIMEOUT_MS,
  buildClearSessionCookieOptions,
  buildMfaChallengeCookieOptions,
  buildSessionCookieOptions,
  buildUpstreamUrl,
  DEFAULT_BFF_UPSTREAM_TIMEOUT_MS,
  getAllowedOrigins,
  getInternalApiBaseUrl,
  getMaxBodyBytesForPath,
  getUpstreamTimeoutMsForPath,
  isBinaryDownloadRoute,
  isJsonContentType,
  MAX_BFF_JSON_BODY_BYTES,
  MAX_SALES_PREVIEW_BODY_BYTES,
  MFA_CHALLENGE_COOKIE_NAME,
  readBoundedRequestBody,
  resolveEffectiveRequestOrigin,
  sanitizeAttachmentContentDisposition,
  SESSION_COOKIE_NAME,
  shouldUseSecureCookie,
  stripAccessTokenForBrowser,
  stripMfaChallengeForBrowser,
  validateMutationOrigin,
} from "../../src/lib/auth/bff.ts";
import { sanitizeInternalRedirect } from "../../src/lib/auth/redirect.ts";

test("sanitizeInternalRedirect allows whitelisted business paths and blocks open redirects", () => {
  assert.equal(sanitizeInternalRedirect("/dashboard"), "/dashboard");
  assert.equal(sanitizeInternalRedirect("/products"), "/products");
  assert.equal(
    sanitizeInternalRedirect("/analytics?category=Coffee"),
    "/analytics?category=Coffee",
  );
  assert.equal(sanitizeInternalRedirect("/decisions"), "/decisions");
  assert.equal(sanitizeInternalRedirect("/anomalies"), "/anomalies");
  assert.equal(
    sanitizeInternalRedirect("/anomalies?view=evaluation"),
    "/anomalies?view=evaluation",
  );
  assert.equal(sanitizeInternalRedirect("/alerts"), "/alerts");
  assert.equal(
    sanitizeInternalRedirect("/alerts?tab=tasks"),
    "/alerts?tab=tasks",
  );
  assert.equal(sanitizeInternalRedirect("/organization"), "/organization");
  assert.equal(sanitizeInternalRedirect("/sources"), "/sources");
  assert.equal(sanitizeInternalRedirect("/jobs"), "/jobs");
  assert.equal(sanitizeInternalRedirect("/lakehouse"), "/lakehouse");
  assert.equal(
    sanitizeInternalRedirect("/lakehouse?tab=snapshots"),
    "/lakehouse?tab=snapshots",
  );
  assert.equal(sanitizeInternalRedirect("/knowledge"), "/knowledge");
  assert.equal(
    sanitizeInternalRedirect("/knowledge?doc=kdoc_0123456789abcdef01"),
    "/knowledge?doc=kdoc_0123456789abcdef01",
  );
  assert.equal(sanitizeInternalRedirect("/inventory"), "/inventory");
  assert.equal(
    sanitizeInternalRedirect("/purchasing?tab=receipts"),
    "/purchasing?tab=receipts",
  );
  assert.equal(sanitizeInternalRedirect("/finance"), "/finance");
  assert.equal(
    sanitizeInternalRedirect("/finance?tab=returns&sale_id=opso_0123456789abcdef0123"),
    "/finance?tab=returns&sale_id=opso_0123456789abcdef0123",
  );
  assert.equal(sanitizeInternalRedirect("/replenishment"), "/replenishment");
  assert.equal(
    sanitizeInternalRedirect("/replenishment?plan_id=rpln_0123456789abcdef0123"),
    "/replenishment?plan_id=rpln_0123456789abcdef0123",
  );
  // Retired out-of-focus routes redirect safely to /dashboard
  assert.equal(sanitizeInternalRedirect("/customers"), "/dashboard");
  assert.equal(sanitizeInternalRedirect("/marketing"), "/dashboard");
  assert.equal(sanitizeInternalRedirect("/product-recommendations"), "/dashboard");
  assert.equal(sanitizeInternalRedirect("/experiments"), "/dashboard");

  for (const unsafe of [
    undefined,
    null,
    "",
    "   ",
    "https://evil.example/dashboard",
    "http://127.0.0.1:3000/dashboard",
    "//evil.example/dashboard",
    "///evil.example",
    "/\\evil.example",
    "/%2fdashboard",
    "/%2f/evil.example",
    "/login",
    "/change-password",
    "/api/v1/auth/me",
    "/unknown-page",
    "javascript:alert(1)",
  ]) {
    assert.equal(
      sanitizeInternalRedirect(unsafe),
      "/dashboard",
      `Expected unsafe target ${String(unsafe)} to fall back to /dashboard`,
    );
  }
});

test("BFF cookie attributes keep HttpOnly host-only Lax Path=/ and Secure outside local HTTP", () => {
  const nowMs = Date.parse("2026-11-22T10:00:00Z");
  const expiresAt = "2026-11-22T18:00:00Z";

  const localOpts = buildSessionCookieOptions(expiresAt, {
    requestOrigin: "http://127.0.0.1:3000",
    env: { NODE_ENV: "production" },
    nowMs,
  });
  assert.equal(SESSION_COOKIE_NAME, "retail_decision_session");
  assert.equal(localOpts.httpOnly, true);
  assert.equal(localOpts.sameSite, "lax");
  assert.equal(localOpts.path, "/");
  assert.equal(localOpts.secure, false);
  assert.equal(localOpts.maxAge, 8 * 3600);
  assert.equal("domain" in localOpts, false);

  const httpsOpts = buildSessionCookieOptions(expiresAt, {
    requestOrigin: "https://retail.example.com",
    env: { NODE_ENV: "production", APP_ORIGIN: "https://retail.example.com" },
    nowMs,
  });
  assert.equal(httpsOpts.secure, true);
  assert.equal(shouldUseSecureCookie({ requestOrigin: "http://localhost:3000", env: {} }), false);
  assert.equal(
    shouldUseSecureCookie({
      requestOrigin: "http://127.0.0.1:3000",
      env: { APP_ORIGIN: "https://retail.example.com,http://127.0.0.1:3000" },
    }),
    false,
  );
  assert.equal(
    shouldUseSecureCookie({
      env: { APP_ORIGIN: "https://retail.example.com" },
    }),
    true,
  );

  const clearOpts = buildClearSessionCookieOptions({
    requestOrigin: "http://127.0.0.1:3000",
    env: {},
  });
  assert.equal(clearOpts.maxAge, 0);
  assert.equal(clearOpts.httpOnly, true);
  assert.equal(clearOpts.path, "/");
});

test("BFF CSRF Origin and Content-Type checks reject cross-origin or missing Origin", () => {
  const allowed = getAllowedOrigins({
    APP_ORIGIN: "http://127.0.0.1:3000,http://localhost:3000",
  });
  assert.equal(validateMutationOrigin("http://127.0.0.1:3000", allowed), true);
  assert.equal(validateMutationOrigin("http://localhost:3000", allowed), true);
  assert.equal(validateMutationOrigin("http://127.0.0.1:3001", allowed), false);
  assert.equal(validateMutationOrigin("https://evil.example", allowed), false);
  assert.equal(validateMutationOrigin(null, allowed), false);
  assert.equal(validateMutationOrigin("", allowed), false);

  assert.equal(isJsonContentType("application/json"), true);
  assert.equal(isJsonContentType("application/json; charset=utf-8"), true);
  assert.equal(isJsonContentType("application/x-www-form-urlencoded"), false);
  assert.equal(isJsonContentType("text/plain"), false);
  assert.equal(isJsonContentType(null), false);
});

test("the proxy only ever talks to the configured server", () => {
  const base = getInternalApiBaseUrl({
    API_INTERNAL_BASE_URL: "http://127.0.0.1:8000/",
  });
  assert.equal(base, "http://127.0.0.1:8000");
  assert.equal(
    buildUpstreamUrl(base, "/api/v1/dashboard/summary", "?top_limit=5"),
    "http://127.0.0.1:8000/api/v1/dashboard/summary?top_limit=5",
  );
  assert.throws(() =>
    getInternalApiBaseUrl({ API_INTERNAL_BASE_URL: "file:///etc/passwd" }),
  );
});

test("stripAccessTokenForBrowser removes access_token and token_type from browser payload", () => {
  const stripped = stripAccessTokenForBrowser({
    access_token: "super-secret-bearer-token",
    token_type: "bearer",
    expires_at: "2026-11-22T18:00:00Z",
    user: {
      id: 1,
      username: "admin",
      display_name: "Admin",
      is_admin: true,
      must_change_password: true,
    },
  });
  assert.ok(stripped);
  assert.equal("access_token" in stripped, false);
  assert.equal("token_type" in stripped, false);
  assert.equal(stripped.expires_at, "2026-11-22T18:00:00Z");
  assert.deepEqual(stripped.user, {
    id: 1,
    username: "admin",
    display_name: "Admin",
    is_admin: true,
    must_change_password: true,
  });
  assert.equal(stripAccessTokenForBrowser({ user: {} }), null);
});

test("getMaxBodyBytesForPath and readBoundedRequestBody enforce streaming size caps", async () => {
  assert.equal(MAX_BFF_JSON_BODY_BYTES, 65_536);
  assert.equal(MAX_SALES_PREVIEW_BODY_BYTES, 3_000_000);
  for (const path of [
    "sales/imports/preview",
    "sales/imports/inspect",
    "products/preview",
    "finance/cost-declarations/file-preview",
  ]) {
    assert.equal(getMaxBodyBytesForPath(`/api/v1/${path}`), MAX_SALES_PREVIEW_BODY_BYTES);
  }
  assert.equal(getMaxBodyBytesForPath("/api/v1/finance/cost-declarations/batch"), 524_288);
  assert.equal(
    getMaxBodyBytesForPath("/api/v1/sales/imports/imp_0123456789abcdef0123/commit"),
    MAX_BFF_JSON_BODY_BYTES,
  );

  const validReq = new Request("http://127.0.0.1:3000/api/v1/sales/imports/preview", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ filename: "ok.csv", csv_text: "a,b\n1,2" }),
  });
  const okResult = await readBoundedRequestBody(validReq, 1024);
  assert.equal(okResult.ok, true);

  const oversizedHeaderReq = new Request("http://127.0.0.1:3000/api/v1/sales/imports/preview", {
    method: "POST",
    headers: { "content-length": String(2048) },
    body: "small",
  });
  const headerRejected = await readBoundedRequestBody(oversizedHeaderReq, 1024);
  assert.deepEqual(headerRejected, {
    ok: false,
    status: 413,
    errorCode: "PAYLOAD_TOO_LARGE",
    message: "Dung lượng yêu cầu vượt quá giới hạn an toàn cho phép.",
  });

  const badLengthReq = new Request("http://127.0.0.1:3000/api/v1/sales/imports/preview", {
    method: "POST",
    headers: { "content-length": "-5" },
  });
  const invalidLength = await readBoundedRequestBody(badLengthReq, 1024);
  assert.equal(invalidLength.ok, false);
  if (!invalidLength.ok) {
    assert.equal(invalidLength.status, 400);
    assert.equal(invalidLength.errorCode, "INVALID_CONTENT_LENGTH");
  }

  // Simulate chunked streaming body exceeding limit without reliable Content-Length
  const chunkStream = new ReadableStream({
    start(controller) {
      controller.enqueue(new Uint8Array(600).fill(65));
      controller.enqueue(new Uint8Array(600).fill(66));
      controller.close();
    },
  });
  const streamingReq = new Request("http://127.0.0.1:3000/api/v1/sales/imports/preview", {
    method: "POST",
    body: chunkStream,
    duplex: "half",
  });
  const streamRejected = await readBoundedRequestBody(streamingReq, 1024);
  assert.equal(streamRejected.ok, false);
  if (!streamRejected.ok) {
    assert.equal(streamRejected.status, 413);
    assert.equal(streamRejected.errorCode, "PAYLOAD_TOO_LARGE");
  }
});

test("only known downloads are passed on as files, under a safe name", () => {
  assert.equal(isBinaryDownloadRoute("/api/v1/reports/export.xlsx"), true);
  assert.equal(
    isBinaryDownloadRoute("/api/v1/reports/exports/rexp_0123456789abcdef0123/download"),
    true,
  );
  for (const path of [
    "products/export.csv",
    "products/export.xlsx",
    "inventory/export.xlsx",
    "finance/cost-declarations/template.xlsx",
    "commerce/admin/customers/export.csv",
    "sales/imports/imp_0123456789abcdef0123/errors.csv",
  ]) {
    assert.equal(isBinaryDownloadRoute(`/api/v1/${path}`), true, path);
  }
  for (const path of ["reports/workspace", "audit/events/export", "saas/invoices/inv_1234/export"]) {
    assert.equal(isBinaryDownloadRoute(`/api/v1/${path}`), false, path);
  }

  assert.equal(
    sanitizeAttachmentContentDisposition(
      'attachment; filename="bao-cao-doanh-thu-20261125.xlsx"',
      "bao-cao.xlsx",
    ),
    'attachment; filename="bao-cao-doanh-thu-20261125.xlsx"',
  );
  assert.equal(
    sanitizeAttachmentContentDisposition(
      'attachment; filename="../evil.exe"',
      "bao-cao.xlsx",
    ),
    'attachment; filename="bao-cao.xlsx"',
  );
  assert.equal(
    sanitizeAttachmentContentDisposition('attachment; filename="../secret.csv"\r\nX-Inject: 1'),
    'attachment; filename="bao-cao.csv"',
  );
  assert.equal(
    sanitizeAttachmentContentDisposition(null),
    'attachment; filename="bao-cao.csv"',
  );
});

test("the second sign-in step keeps its secret in a cookie, never in the page", () => {
  const mfaCookieOpts = buildMfaChallengeCookieOptions(
    new Date(Date.now() + 300_000).toISOString(),
    { requestOrigin: "http://127.0.0.1:3000", env: {} },
  );
  assert.equal(MFA_CHALLENGE_COOKIE_NAME, "retail_decision_mfa_challenge");
  assert.equal(mfaCookieOpts.httpOnly, true);
  assert.equal(mfaCookieOpts.sameSite, "lax");
  assert.equal(mfaCookieOpts.secure, false);
  assert.ok(mfaCookieOpts.maxAge > 0 && mfaCookieOpts.maxAge <= 600);

  const stripped = stripMfaChallengeForBrowser({
    mfa_required: true,
    challenge_token: "mfa_chl_secret_value_never_in_browser",
    challenge_expires_at: "2026-11-27T12:00:00Z",
    factors: ["totp", "recovery_code"],
    username: "admin",
  });
  assert.deepEqual(stripped, {
    mfa_required: true,
    challenge_expires_at: "2026-11-27T12:00:00Z",
    factors: ["totp", "recovery_code"],
    username: "admin",
  });
  assert.equal("challenge_token" in (stripped ?? {}), false);
  assert.equal(stripMfaChallengeForBrowser({ mfa_required: false }), null);
});

test("shouldUseSecureCookie prioritizes requestOrigin for mixed Cloudflare Tunnel + local HTTP APP_ORIGIN", () => {
  const mixedEnv = {
    NODE_ENV: "production",
    APP_ORIGIN:
      "https://actively-beverly-officials-eve.trycloudflare.com,http://127.0.0.1:3000,http://localhost:3000",
  };

  // Local HTTP requests stay non-Secure even when APP_ORIGIN also lists a public HTTPS tunnel
  assert.equal(
    shouldUseSecureCookie({
      requestOrigin: "http://127.0.0.1:3000",
      env: mixedEnv,
    }),
    false,
  );
  assert.equal(
    shouldUseSecureCookie({
      requestOrigin: "http://localhost:3000",
      env: mixedEnv,
    }),
    false,
  );

  // Public Cloudflare Tunnel HTTPS requests receive Secure=true
  assert.equal(
    shouldUseSecureCookie({
      requestOrigin: "https://actively-beverly-officials-eve.trycloudflare.com",
      env: mixedEnv,
    }),
    true,
  );

  // Non-loopback HTTP still fails closed to Secure=true
  assert.equal(
    shouldUseSecureCookie({
      requestOrigin: "http://192.168.1.50:13100",
      env: mixedEnv,
    }),
    true,
  );

  // When requestOrigin is absent, fall back to APP_ORIGIN then NODE_ENV
  assert.equal(
    shouldUseSecureCookie({
      env: mixedEnv,
    }),
    true,
  );
  assert.equal(
    shouldUseSecureCookie({
      env: {
        NODE_ENV: "production",
        APP_ORIGIN: "http://127.0.0.1:13100,http://localhost:13100",
      },
    }),
    false,
  );
  assert.equal(
    shouldUseSecureCookie({
      env: { NODE_ENV: "production" },
    }),
    true,
  );
  assert.equal(
    shouldUseSecureCookie({
      env: { NODE_ENV: "development" },
    }),
    false,
  );
});

test("resolveEffectiveRequestOrigin and getUpstreamTimeoutMsForPath handle Cloudflare proxy headers and 90s AI timeout", () => {
  const allowed = getAllowedOrigins({
    APP_ORIGIN:
      "https://actively-beverly-officials-eve.trycloudflare.com,http://127.0.0.1:3000,http://localhost:3000",
  });

  // 1. Explicit allowlisted Origin header wins on both HTTPS tunnel and local HTTP
  assert.equal(
    resolveEffectiveRequestOrigin({
      originHeader: "https://actively-beverly-officials-eve.trycloudflare.com",
      forwardedProtoHeader: "https",
      forwardedHostHeader: "actively-beverly-officials-eve.trycloudflare.com",
      hostHeader: "127.0.0.1:3000",
      nextUrlOrigin: "http://127.0.0.1:3000",
      allowedOrigins: allowed,
    }),
    "https://actively-beverly-officials-eve.trycloudflare.com",
  );
  assert.equal(
    resolveEffectiveRequestOrigin({
      originHeader: "http://127.0.0.1:3000",
      nextUrlOrigin: "http://127.0.0.1:3000",
      allowedOrigins: allowed,
    }),
    "http://127.0.0.1:3000",
  );

  // 2. Missing Origin (e.g. GET / callback) reconstructs HTTPS origin from x-forwarded-proto + x-forwarded-host/host if allowlisted
  assert.equal(
    resolveEffectiveRequestOrigin({
      originHeader: null,
      forwardedProtoHeader: "https",
      forwardedHostHeader: "actively-beverly-officials-eve.trycloudflare.com",
      hostHeader: "127.0.0.1:3000",
      nextUrlOrigin: "http://127.0.0.1:3000",
      allowedOrigins: allowed,
    }),
    "https://actively-beverly-officials-eve.trycloudflare.com",
  );
  assert.equal(
    resolveEffectiveRequestOrigin({
      originHeader: null,
      forwardedProtoHeader: "https, http",
      forwardedHostHeader: null,
      hostHeader: "actively-beverly-officials-eve.trycloudflare.com",
      nextUrlOrigin: "http://127.0.0.1:3000",
      allowedOrigins: allowed,
    }),
    "https://actively-beverly-officials-eve.trycloudflare.com",
  );

  // 3. Unallowlisted or spoofed forwarded host falls back to nextUrlOrigin
  assert.equal(
    resolveEffectiveRequestOrigin({
      originHeader: null,
      forwardedProtoHeader: "https",
      forwardedHostHeader: "spoofed-attacker.trycloudflare.com",
      hostHeader: "spoofed-attacker.trycloudflare.com",
      nextUrlOrigin: "http://127.0.0.1:3000",
      allowedOrigins: allowed,
    }),
    "http://127.0.0.1:3000",
  );

  // 4. AI upstream timeout is raised to 90_000 ms while standard routes keep 60_000 ms
  assert.equal(AI_BFF_UPSTREAM_TIMEOUT_MS, 90_000);
  assert.equal(DEFAULT_BFF_UPSTREAM_TIMEOUT_MS, 60_000);
  assert.equal(
    getUpstreamTimeoutMsForPath("/api/v1/ai/conversations/aconv_0123456789abcdef/messages"),
    90_000,
  );
  assert.equal(getUpstreamTimeoutMsForPath("/api/v1/reports/export.xlsx"), 90_000);
  assert.equal(getUpstreamTimeoutMsForPath("/api/v1/health-analytics/overview"), 60_000);
  assert.equal(getUpstreamTimeoutMsForPath("/api/v1/auth/login"), 60_000);
});

test("a sign-in can return to the pages people saved, old addresses included", () => {
  for (const path of [
    "/messages",
    "/messages?conversation=mconv_0123456789abcdef01",
    "/reports",
    "/ops",
    "/audit",
    "/branch-ops",
  ]) {
    assert.equal(sanitizeInternalRedirect(path), path);
  }
});
