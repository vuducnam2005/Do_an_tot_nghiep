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
  isBinaryCsvDownloadRoute,
  isBinaryDownloadRoute,
  isJsonContentType,
  MAX_BFF_JSON_BODY_BYTES,
  MAX_SALES_PREVIEW_BODY_BYTES,
  MFA_CHALLENGE_COOKIE_NAME,
  readBoundedRequestBody,
  resolveAllowedBffRoute,
  resolveEffectiveRequestOrigin,
  sanitizeAttachmentContentDisposition,
  sanitizeCsvContentDisposition,
  SESSION_COOKIE_NAME,
  shouldUseSecureCookie,
  stripAccessTokenForBrowser,
  stripMfaChallengeForBrowser,
  validateMutationOrigin,
} from "../../src/lib/auth/bff.ts";
import { sanitizeInternalRedirect } from "../../src/lib/auth/redirect.ts";

test("VNPAY BFF exposes only authenticated operator routes; callbacks use a dedicated public handler", () => {
  assert.equal(resolveAllowedBffRoute("GET", ["payments", "vnpay", "status"]).ok, true);
  assert.equal(resolveAllowedBffRoute("POST", ["payments", "vnpay", "attempts"]).ok, true);
  const path = ["payments", "vnpay", "attempts", "vpa_0123456789abcdef0123"];
  assert.equal(resolveAllowedBffRoute("GET", path).ok, true);
  assert.equal(resolveAllowedBffRoute("POST", path).ok, false);
  assert.equal(resolveAllowedBffRoute("GET", ["payments", "vnpay", "ipn"]).ok, false);
  assert.equal(resolveAllowedBffRoute("GET", ["payments", "vnpay", "return"]).ok, false);
});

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

test("BFF route allowlist and fixed upstream origin block open proxy and SSRF", () => {
  assert.deepEqual(resolveAllowedBffRoute("POST", ["auth", "login"]), {
    ok: true,
    upstreamPath: "/api/v1/auth/login",
  });
  assert.deepEqual(resolveAllowedBffRoute("GET", ["dashboard", "summary"]), {
    ok: true,
    upstreamPath: "/api/v1/dashboard/summary",
  });
  assert.deepEqual(resolveAllowedBffRoute("GET", ["finance", "profitability"]), {
    ok: true,
    upstreamPath: "/api/v1/finance/profitability",
  });
  assert.deepEqual(resolveAllowedBffRoute("GET", ["finance", "cost-coverage"]), {
    ok: true,
    upstreamPath: "/api/v1/finance/cost-coverage",
  });
  assert.deepEqual(resolveAllowedBffRoute("POST", ["finance", "returns", "quote"]), {
    ok: true,
    upstreamPath: "/api/v1/finance/returns/quote",
  });
  assert.deepEqual(resolveAllowedBffRoute("POST", ["finance", "returns"]), {
    ok: true,
    upstreamPath: "/api/v1/finance/returns",
  });
  assert.deepEqual(
    resolveAllowedBffRoute("PATCH", [
      "finance",
      "returns",
      "cret_0123456789abcdef0123",
      "refund",
    ]),
    {
      ok: true,
      upstreamPath: "/api/v1/finance/returns/cret_0123456789abcdef0123/refund",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("GET", ["replenishment", "workspace"]),
    {
      ok: true,
      upstreamPath: "/api/v1/replenishment/workspace",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("GET", ["replenishment", "overview-summary"]),
    {
      ok: true,
      upstreamPath: "/api/v1/replenishment/overview-summary",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["replenishment", "preview"]),
    {
      ok: true,
      upstreamPath: "/api/v1/replenishment/preview",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["replenishment", "plans"]),
    {
      ok: true,
      upstreamPath: "/api/v1/replenishment/plans",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", [
      "replenishment",
      "plans",
      "rpln_0123456789abcdef0123",
      "create-drafts",
    ]),
    {
      ok: true,
      upstreamPath:
        "/api/v1/replenishment/plans/rpln_0123456789abcdef0123/create-drafts",
    },
  );
  assert.deepEqual(resolveAllowedBffRoute("POST", ["ai", "insights"]), {
    ok: true,
    upstreamPath: "/api/v1/ai/insights",
  });
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["ai", "report-trend-analysis"]),
    {
      ok: true,
      upstreamPath: "/api/v1/ai/report-trend-analysis",
    },
  );
  assert.deepEqual(resolveAllowedBffRoute("POST", ["recommendations", "reviews"]), {
    ok: true,
    upstreamPath: "/api/v1/recommendations/reviews",
  });
  assert.deepEqual(resolveAllowedBffRoute("GET", ["simulation", "workspace"]), {
    ok: true,
    upstreamPath: "/api/v1/simulation/workspace",
  });
  assert.deepEqual(
    resolveAllowedBffRoute("GET", ["simulation", "overview-summary"]),
    {
      ok: true,
      upstreamPath: "/api/v1/simulation/overview-summary",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["simulation", "monte-carlo", "preview"]),
    {
      ok: true,
      upstreamPath: "/api/v1/simulation/monte-carlo/preview",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["simulation", "optimization", "preview"]),
    {
      ok: true,
      upstreamPath: "/api/v1/simulation/optimization/preview",
    },
  );
  assert.deepEqual(resolveAllowedBffRoute("POST", ["simulation", "studies"]), {
    ok: true,
    upstreamPath: "/api/v1/simulation/studies",
  });
  assert.deepEqual(
    resolveAllowedBffRoute("PUT", [
      "simulation",
      "studies",
      "sstd_0123456789abcdef0123",
    ]),
    {
      ok: true,
      upstreamPath: "/api/v1/simulation/studies/sstd_0123456789abcdef0123",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("PUT", [
      "simulation",
      "studies",
      "sstd_0123456789abcdef0123",
      "share",
    ]),
    {
      ok: true,
      upstreamPath:
        "/api/v1/simulation/studies/sstd_0123456789abcdef0123/share",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", [
      "simulation",
      "studies",
      "sstd_0123456789abcdef0123",
      "propose-decision",
    ]),
    {
      ok: true,
      upstreamPath:
        "/api/v1/simulation/studies/sstd_0123456789abcdef0123/propose-decision",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["simulation", "comparisons"]),
    {
      ok: true,
      upstreamPath: "/api/v1/simulation/comparisons",
    },
  );
  assert.deepEqual(resolveAllowedBffRoute("POST", ["simulation", "explain"]), {
    ok: true,
    upstreamPath: "/api/v1/simulation/explain",
  });
  assert.deepEqual(resolveAllowedBffRoute("GET", ["anomalies", "overview"]), {
    ok: true,
    upstreamPath: "/api/v1/anomalies/overview",
  });
  assert.deepEqual(resolveAllowedBffRoute("GET", ["anomalies", "evaluation"]), {
    ok: true,
    upstreamPath: "/api/v1/anomalies/evaluation",
  });
  assert.deepEqual(resolveAllowedBffRoute("POST", ["anomalies", "runs", "scan"]), {
    ok: true,
    upstreamPath: "/api/v1/anomalies/runs/scan",
  });
  assert.deepEqual(resolveAllowedBffRoute("PUT", ["anomalies", "policy"]), {
    ok: true,
    upstreamPath: "/api/v1/anomalies/policy",
  });
  assert.deepEqual(
    resolveAllowedBffRoute("GET", [
      "anomalies",
      "events",
      "aevt_0123456789abcdef0123",
    ]),
    {
      ok: true,
      upstreamPath: "/api/v1/anomalies/events/aevt_0123456789abcdef0123",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", [
      "anomalies",
      "events",
      "aevt_0123456789abcdef0123",
      "feedback",
    ]),
    {
      ok: true,
      upstreamPath:
        "/api/v1/anomalies/events/aevt_0123456789abcdef0123/feedback",
    },
  );
  assert.deepEqual(resolveAllowedBffRoute("GET", ["alerts", "inbox", "summary"]), {
    ok: true,
    upstreamPath: "/api/v1/alerts/inbox/summary",
  });
  assert.deepEqual(resolveAllowedBffRoute("GET", ["alerts", "workspace"]), {
    ok: true,
    upstreamPath: "/api/v1/alerts/workspace",
  });
  assert.deepEqual(resolveAllowedBffRoute("POST", ["alerts", "evaluate"]), {
    ok: true,
    upstreamPath: "/api/v1/alerts/evaluate",
  });
  assert.deepEqual(resolveAllowedBffRoute("POST", ["alerts", "inbox", "read-all"]), {
    ok: true,
    upstreamPath: "/api/v1/alerts/inbox/read-all",
  });
  assert.deepEqual(
    resolveAllowedBffRoute("POST", [
      "alerts",
      "events",
      "alrt_0123456789abcdef0123",
      "triage",
    ]),
    {
      ok: true,
      upstreamPath: "/api/v1/alerts/events/alrt_0123456789abcdef0123/triage",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("PATCH", [
      "alerts",
      "tasks",
      "otask_0123456789abcdef0123",
    ]),
    {
      ok: true,
      upstreamPath: "/api/v1/alerts/tasks/otask_0123456789abcdef0123",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("PUT", ["alerts", "rules", "ANOMALY_HIGH_IMPACT"]),
    {
      ok: true,
      upstreamPath: "/api/v1/alerts/rules/ANOMALY_HIGH_IMPACT",
    },
  );
  assert.equal(
    resolveAllowedBffRoute("GET", ["recommendations", "reviews"]).ok,
    false,
  );

  const badMethod = resolveAllowedBffRoute("GET", ["auth", "login"]);
  assert.equal(badMethod.ok, false);
  if (!badMethod.ok) {
    assert.equal(badMethod.status, 405);
  }

  for (const blockedSegments of [
    [],
    ["..", "health"],
    ["auth", "evil"],
    ["admin", "users"],
    ["dashboard", "summary%2f.."],
  ]) {
    const res = resolveAllowedBffRoute("GET", blockedSegments);
    assert.equal(res.ok, false);
  }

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

test("resolveAllowedBffRoute allows valid Sales routes and rejects bad IDs, methods, or traversal", () => {
  const validOrderId = "ord_0123456789abcdef0123";
  const validImportId = "imp_fedcba9876543210abcd";
  const validOpSaleId = "opso_0123456789abcdef0123";

  const allowed = [
    ["GET", ["sales", "orders"], "/api/v1/sales/orders"],
    ["GET", ["sales", "orders", validOrderId], `/api/v1/sales/orders/${validOrderId}`],
    [
      "GET",
      ["sales", "operational-workspace"],
      "/api/v1/sales/operational-workspace",
    ],
    [
      "POST",
      ["sales", "operational-orders", "quote"],
      "/api/v1/sales/operational-orders/quote",
    ],
    ["GET", ["sales", "operational-orders"], "/api/v1/sales/operational-orders"],
    ["POST", ["sales", "operational-orders"], "/api/v1/sales/operational-orders"],
    [
      "GET",
      ["sales", "operational-orders", validOpSaleId],
      `/api/v1/sales/operational-orders/${validOpSaleId}`,
    ],
    [
      "PATCH",
      ["sales", "operational-orders", validOpSaleId],
      `/api/v1/sales/operational-orders/${validOpSaleId}`,
    ],
    [
      "POST",
      ["sales", "operational-orders", validOpSaleId, "confirm"],
      `/api/v1/sales/operational-orders/${validOpSaleId}/confirm`,
    ],
    [
      "POST",
      ["sales", "operational-orders", validOpSaleId, "cancel"],
      `/api/v1/sales/operational-orders/${validOpSaleId}/cancel`,
    ],
    [
      "POST",
      ["sales", "operational-orders", validOpSaleId, "publish"],
      `/api/v1/sales/operational-orders/${validOpSaleId}/publish`,
    ],
    [
      "GET",
      ["sales", "operational-orders", validOpSaleId, "receipt"],
      `/api/v1/sales/operational-orders/${validOpSaleId}/receipt`,
    ],
    ["GET", ["sales", "imports"], "/api/v1/sales/imports"],
    ["POST", ["sales", "imports", "preview"], "/api/v1/sales/imports/preview"],
    ["GET", ["sales", "imports", validImportId], `/api/v1/sales/imports/${validImportId}`],
    [
      "GET",
      ["sales", "imports", validImportId, "errors"],
      `/api/v1/sales/imports/${validImportId}/errors`,
    ],
    [
      "POST",
      ["sales", "imports", validImportId, "commit"],
      `/api/v1/sales/imports/${validImportId}/commit`,
    ],
    [
      "POST",
      ["sales", "imports", validImportId, "retry"],
      `/api/v1/sales/imports/${validImportId}/retry`,
    ],
  ];

  for (const [method, segments, expectedPath] of allowed) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} to be allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  const wrongMethod = resolveAllowedBffRoute("POST", ["sales", "orders"]);
  assert.deepEqual(wrongMethod, {
    ok: false,
    status: 405,
    errorCode: "METHOD_NOT_ALLOWED",
    message: "Phương thức HTTP không được hỗ trợ cho endpoint này.",
  });

  const wrongPreviewMethod = resolveAllowedBffRoute("GET", ["sales", "imports", "preview"]);
  assert.equal(wrongPreviewMethod.ok, false);
  if (!wrongPreviewMethod.ok) {
    assert.equal(wrongPreviewMethod.status, 405);
  }

  const validSessionId = "ses_0123456789abcdef0123";
  const authRoutes = [
    ["GET", ["auth", "sessions"], "/api/v1/auth/sessions"],
    ["POST", ["auth", "sessions", validSessionId, "revoke"], `/api/v1/auth/sessions/${validSessionId}/revoke`],
    ["GET", ["auth", "users"], "/api/v1/auth/users"],
    ["POST", ["auth", "users"], "/api/v1/auth/users"],
    ["PATCH", ["auth", "users", "2"], "/api/v1/auth/users/2"],
    ["POST", ["auth", "users", "2", "revoke-sessions"], "/api/v1/auth/users/2/revoke-sessions"],
  ];
  for (const [method, segments, expectedPath] of authRoutes) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} to be allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  for (const [method, segments] of [
    ["DELETE", ["auth", "users", "2"]],
    ["PATCH", ["auth", "users", "0"]],
    ["PATCH", ["auth", "users", "admin"]],
    ["POST", ["auth", "sessions", "ses_UPPERCASE", "revoke"]],
    ["POST", ["auth", "sessions", "bad_id", "revoke"]],
    ["DELETE", ["org", "locations", "loc_0123456789abcdef"]],
    ["POST", ["sources", "src_0123456789abcdef", "webhook"]],
    ["DELETE", ["sources", "src_0123456789abcdef"]],
    ["GET", ["sources", "api-keys", "ikey_0123456789abcdef"]],
    ["DELETE", ["sales", "operational-orders", validOpSaleId]],
    ["POST", ["sales", "operational-orders", "opso_BAD_UPPER", "confirm"]],
    ["POST", ["sales", "operational-orders", validOpSaleId, "evil-action"]],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, false);
  }

  const sourceRoutes = [
    ["GET", ["sources"], "/api/v1/sources"],
    ["POST", ["sources"], "/api/v1/sources"],
    ["GET", ["sources", "connector-catalog"], "/api/v1/sources/connector-catalog"],
    ["GET", ["sources", "api-keys"], "/api/v1/sources/api-keys"],
    ["POST", ["sources", "api-keys"], "/api/v1/sources/api-keys"],
    ["PATCH", ["sources", "src_0123456789abcdef"], "/api/v1/sources/src_0123456789abcdef"],
    [
      "POST",
      ["sources", "src_0123456789abcdef", "test-connection"],
      "/api/v1/sources/src_0123456789abcdef/test-connection",
    ],
    [
      "POST",
      ["sources", "src_0123456789abcdef", "sync"],
      "/api/v1/sources/src_0123456789abcdef/sync",
    ],
    [
      "GET",
      ["sources", "src_0123456789abcdef", "runs"],
      "/api/v1/sources/src_0123456789abcdef/runs",
    ],
    [
      "DELETE",
      ["sources", "api-keys", "ikey_0123456789abcdef"],
      "/api/v1/sources/api-keys/ikey_0123456789abcdef",
    ],
  ];
  for (const [method, segments, expectedPath] of sourceRoutes) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} to be allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  for (const [method, segments] of [
    ["PUT", ["org", "memberships", "0"]],
  ]) {
    const blocked = resolveAllowedBffRoute(method, segments);
    assert.equal(blocked.ok, false, `Expected ${method} /${segments.join("/")} to be blocked`);
  }

  const orgRoutes = [
    ["GET", ["org", "profile"], "/api/v1/org/profile"],
    ["PATCH", ["org", "profile"], "/api/v1/org/profile"],
    ["GET", ["org", "locations"], "/api/v1/org/locations"],
    ["POST", ["org", "locations"], "/api/v1/org/locations"],
    ["PATCH", ["org", "locations", "loc_0123456789abcdef"], "/api/v1/org/locations/loc_0123456789abcdef"],
    ["GET", ["org", "calendar"], "/api/v1/org/calendar"],
    ["PUT", ["org", "calendar", "days"], "/api/v1/org/calendar/days"],
    ["DELETE", ["org", "calendar", "days", "cal_0123456789abcdef"], "/api/v1/org/calendar/days/cal_0123456789abcdef"],
    ["GET", ["org", "channel-mappings"], "/api/v1/org/channel-mappings"],
    ["PUT", ["org", "channel-mappings", "map_0123456789abcdef"], "/api/v1/org/channel-mappings/map_0123456789abcdef"],
    ["GET", ["org", "memberships"], "/api/v1/org/memberships"],
    ["PUT", ["org", "memberships", "2"], "/api/v1/org/memberships/2"],
    ["GET", ["org", "preference"], "/api/v1/org/preference"],
    ["PUT", ["org", "preference"], "/api/v1/org/preference"],
    ["GET", ["org", "branch-performance"], "/api/v1/org/branch-performance"],
    ["GET", ["forecast", "capabilities"], "/api/v1/forecast/capabilities"],
    ["GET", ["forecast", "scoped", "latest"], "/api/v1/forecast/scoped/latest"],
    ["GET", ["forecast", "scoped", "evaluation"], "/api/v1/forecast/scoped/evaluation"],
    ["POST", ["forecast", "scoped", "train"], "/api/v1/forecast/scoped/train"],
  ];
  for (const [method, segments, expectedPath] of orgRoutes) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} to be allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  const dpropId = "dprop_0123456789abcdef01";
  const decisionRoutes = [
    ["GET", ["decisions", "workspace"], "/api/v1/decisions/workspace"],
    ["GET", ["decisions", "overview-summary"], "/api/v1/decisions/overview-summary"],
    ["POST", ["decisions", "proposals"], "/api/v1/decisions/proposals"],
    ["GET", ["decisions", "proposals", dpropId], `/api/v1/decisions/proposals/${dpropId}`],
    ["POST", ["decisions", "proposals", dpropId, "versions"], `/api/v1/decisions/proposals/${dpropId}/versions`],
    ["POST", ["decisions", "proposals", dpropId, "submit"], `/api/v1/decisions/proposals/${dpropId}/submit`],
    ["POST", ["decisions", "proposals", dpropId, "approve"], `/api/v1/decisions/proposals/${dpropId}/approve`],
    ["POST", ["decisions", "proposals", dpropId, "reject"], `/api/v1/decisions/proposals/${dpropId}/reject`],
    ["POST", ["decisions", "proposals", dpropId, "assign"], `/api/v1/decisions/proposals/${dpropId}/assign`],
    ["POST", ["decisions", "proposals", dpropId, "execute-action"], `/api/v1/decisions/proposals/${dpropId}/execute-action`],
    ["POST", ["decisions", "proposals", dpropId, "outcomes", "evaluate"], `/api/v1/decisions/proposals/${dpropId}/outcomes/evaluate`],
  ];
  for (const [method, segments, expectedPath] of decisionRoutes) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} to be allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  for (const [method, segments] of [
    ["DELETE", ["decisions", "proposals", dpropId]],
    ["GET", ["decisions", "proposals", "bad_id"]],
  ]) {
    const blocked = resolveAllowedBffRoute(method, segments);
    assert.equal(blocked.ok, false, `Expected ${method} /${segments.join("/")} to be blocked`);
  }
});

test("getMaxBodyBytesForPath and readBoundedRequestBody enforce streaming size caps", async () => {
  assert.equal(MAX_BFF_JSON_BODY_BYTES, 65_536);
  assert.equal(MAX_SALES_PREVIEW_BODY_BYTES, 3_000_000);
  assert.equal(
    getMaxBodyBytesForPath("/api/v1/sales/imports/preview"),
    MAX_SALES_PREVIEW_BODY_BYTES,
  );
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

test("PRODUCTS-17 routes are strictly allowlisted in Same-Origin BFF", () => {
  assert.deepEqual(resolveAllowedBffRoute("GET", ["products"]), {
    ok: true,
    upstreamPath: "/api/v1/products",
  });
  assert.deepEqual(resolveAllowedBffRoute("POST", ["products"]), {
    ok: true,
    upstreamPath: "/api/v1/products",
  });
  assert.deepEqual(resolveAllowedBffRoute("POST", ["products", "preview"]), {
    ok: true,
    upstreamPath: "/api/v1/products/preview",
  });
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["products", "preview", "pip_0123456789abcdef", "commit"]),
    {
      ok: true,
      upstreamPath: "/api/v1/products/preview/pip_0123456789abcdef/commit",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("GET", ["products", "preview", "pip_0123456789abcdef", "errors"]),
    {
      ok: true,
      upstreamPath: "/api/v1/products/preview/pip_0123456789abcdef/errors",
    },
  );
  assert.deepEqual(resolveAllowedBffRoute("GET", ["products", "prd_0123456789abcdef"]), {
    ok: true,
    upstreamPath: "/api/v1/products/prd_0123456789abcdef",
  });
  assert.deepEqual(resolveAllowedBffRoute("PATCH", ["products", "prd_0123456789abcdef"]), {
    ok: true,
    upstreamPath: "/api/v1/products/prd_0123456789abcdef",
  });
  assert.deepEqual(resolveAllowedBffRoute("GET", ["inventory"]), {
    ok: true,
    upstreamPath: "/api/v1/inventory",
  });
  assert.deepEqual(resolveAllowedBffRoute("POST", ["inventory", "adjustments"]), {
    ok: true,
    upstreamPath: "/api/v1/inventory/adjustments",
  });
  assert.deepEqual(resolveAllowedBffRoute("POST", ["inventory", "imports", "preview"]), {
    ok: true,
    upstreamPath: "/api/v1/inventory/imports/preview",
  });
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["inventory", "imports", "iib_0123456789abcdef", "commit"]),
    {
      ok: true,
      upstreamPath: "/api/v1/inventory/imports/iib_0123456789abcdef/commit",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("GET", ["inventory", "imports", "iib_0123456789abcdef", "errors"]),
    {
      ok: true,
      upstreamPath: "/api/v1/inventory/imports/iib_0123456789abcdef/errors",
    },
  );
  assert.equal(
    getMaxBodyBytesForPath("/api/v1/inventory/imports/preview"),
    MAX_SALES_PREVIEW_BODY_BYTES,
  );
  assert.deepEqual(
    resolveAllowedBffRoute("GET", ["inventory", "prd_0123456789abcdef", "history"]),
    {
      ok: true,
      upstreamPath: "/api/v1/inventory/prd_0123456789abcdef/history",
    },
  );

  // STOCK-28 routes strictly allowlisted + dynamic history conflict guarded
  for (const [method, segments, expected] of [
    ["GET", ["inventory", "workspace"], "/api/v1/inventory/workspace"],
    ["GET", ["inventory", "overview-summary"], "/api/v1/inventory/overview-summary"],
    ["GET", ["inventory", "balances"], "/api/v1/inventory/balances"],
    [
      "GET",
      ["inventory", "balances", "loc_0123456789abcdef", "SP-001"],
      "/api/v1/inventory/balances/loc_0123456789abcdef/SP-001",
    ],
    ["GET", ["inventory", "movements"], "/api/v1/inventory/movements"],
    ["GET", ["inventory", "cutover"], "/api/v1/inventory/cutover"],
    ["POST", ["inventory", "cutover", "stage"], "/api/v1/inventory/cutover/stage"],
    [
      "POST",
      ["inventory", "cutover", "scut_0123456789abcdef", "apply"],
      "/api/v1/inventory/cutover/scut_0123456789abcdef/apply",
    ],
    ["GET", ["inventory", "reconcile"], "/api/v1/inventory/reconcile"],
    ["GET", ["inventory", "stocktakes"], "/api/v1/inventory/stocktakes"],
    ["POST", ["inventory", "stocktakes"], "/api/v1/inventory/stocktakes"],
    [
      "GET",
      ["inventory", "stocktakes", "stk_0123456789abcdef"],
      "/api/v1/inventory/stocktakes/stk_0123456789abcdef",
    ],
    [
      "POST",
      ["inventory", "stocktakes", "stk_0123456789abcdef", "post"],
      "/api/v1/inventory/stocktakes/stk_0123456789abcdef/post",
    ],
    ["GET", ["inventory", "transfers"], "/api/v1/inventory/transfers"],
    ["POST", ["inventory", "transfers"], "/api/v1/inventory/transfers"],
    [
      "GET",
      ["inventory", "transfers", "trf_0123456789abcdef"],
      "/api/v1/inventory/transfers/trf_0123456789abcdef",
    ],
    [
      "POST",
      ["inventory", "transfers", "trf_0123456789abcdef", "dispatch"],
      "/api/v1/inventory/transfers/trf_0123456789abcdef/dispatch",
    ],
    [
      "POST",
      ["inventory", "transfers", "trf_0123456789abcdef", "receive"],
      "/api/v1/inventory/transfers/trf_0123456789abcdef/receive",
    ],
    ["GET", ["inventory", "documents"], "/api/v1/inventory/documents"],
    ["POST", ["inventory", "documents"], "/api/v1/inventory/documents"],
    [
      "POST",
      ["inventory", "documents", "sdoc_0123456789abcdef", "reverse"],
      "/api/v1/inventory/documents/sdoc_0123456789abcdef/reverse",
    ],
  ]) {
    assert.deepEqual(resolveAllowedBffRoute(method, segments), {
      ok: true,
      upstreamPath: expected,
    });
  }
  for (const [method, segments] of [
    ["GET", ["inventory", "transfers", "history"]],
    ["DELETE", ["inventory", "transfers", "trf_0123456789abcdef"]],
    ["POST", ["inventory", "balances", "loc_0123456789abcdef", "SP-001"]],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, segments).ok, false);
  }

  // Disallow GET on products/preview (never treated as {product_id}) and disallow DELETE
  const previewGet = resolveAllowedBffRoute("GET", ["products", "preview"]);
  assert.equal(previewGet.ok, false);
  if (!previewGet.ok) {
    assert.equal(previewGet.status, 405);
  }
  const productDelete = resolveAllowedBffRoute("DELETE", ["products", "prd_0123456789abcdef"]);
  assert.equal(productDelete.ok, false);
  const badImportCommit = resolveAllowedBffRoute("POST", [
    "products",
    "preview",
    "imp_0123456789abcdef",
    "commit",
  ]);
  assert.equal(badImportCommit.ok, false);
  assert.equal(getMaxBodyBytesForPath("/api/v1/products/preview"), MAX_SALES_PREVIEW_BODY_BYTES);
});

test("BFF report preview & binary CSV download routes enforce strict whitelist and safe Content-Disposition", () => {
  assert.equal(sanitizeInternalRedirect("/reports"), "/reports");
  assert.deepEqual(resolveAllowedBffRoute("GET", ["reports", "preview"]), {
    ok: true,
    upstreamPath: "/api/v1/reports/preview",
  });
  assert.deepEqual(resolveAllowedBffRoute("GET", ["reports", "export.csv"]), {
    ok: true,
    upstreamPath: "/api/v1/reports/export.csv",
  });

  const postCsv = resolveAllowedBffRoute("POST", ["reports", "export.csv"]);
  assert.equal(postCsv.ok, false);
  if (!postCsv.ok) {
    assert.equal(postCsv.status, 405);
  }

  assert.equal(isBinaryCsvDownloadRoute("/api/v1/reports/export.csv"), true);
  assert.equal(isBinaryCsvDownloadRoute("/api/v1/reports/preview"), false);
  assert.equal(isBinaryCsvDownloadRoute("/api/v1/auth/login"), false);

  assert.equal(
    sanitizeCsvContentDisposition('attachment; filename="bao-cao-doanh-thu-theo-ngay-20261124.csv"'),
    'attachment; filename="bao-cao-doanh-thu-theo-ngay-20261124.csv"',
  );
  assert.equal(
    sanitizeCsvContentDisposition('attachment; filename="../secret.csv"\r\nX-Inject: 1'),
    'attachment; filename="bao-cao.csv"',
  );
  assert.equal(sanitizeCsvContentDisposition(null), 'attachment; filename="bao-cao.csv"');
});

test("BFF semantic metric endpoints are strictly allowlisted by HTTP method", () => {
  assert.deepEqual(resolveAllowedBffRoute("GET", ["metrics", "definitions"]), {
    ok: true,
    upstreamPath: "/api/v1/metrics/definitions",
  });
  assert.deepEqual(resolveAllowedBffRoute("POST", ["metrics", "query"]), {
    ok: true,
    upstreamPath: "/api/v1/metrics/query",
  });

  const wrongDefMethod = resolveAllowedBffRoute("POST", ["metrics", "definitions"]);
  assert.equal(wrongDefMethod.ok, false);
  if (!wrongDefMethod.ok) {
    assert.equal(wrongDefMethod.status, 405);
  }

  const wrongQueryMethod = resolveAllowedBffRoute("GET", ["metrics", "query"]);
  assert.equal(wrongQueryMethod.ok, false);
  if (!wrongQueryMethod.ok) {
    assert.equal(wrongQueryMethod.status, 405);
  }

  const unknownSub = resolveAllowedBffRoute("POST", ["metrics", "eval"]);
  assert.equal(unknownSub.ok, false);
});

test("BFF catalog tree, variants, price lists, and products CSV export routes enforce allowlist", () => {
  assert.deepEqual(resolveAllowedBffRoute("GET", ["products", "export.csv"]), {
    ok: true,
    upstreamPath: "/api/v1/products/export.csv",
  });
  assert.equal(isBinaryCsvDownloadRoute("/api/v1/products/export.csv"), true);
  assert.equal(resolveAllowedBffRoute("POST", ["products", "export.csv"]).ok, false);

  assert.deepEqual(resolveAllowedBffRoute("GET", ["products", "categories"]), {
    ok: true,
    upstreamPath: "/api/v1/products/categories",
  });
  assert.deepEqual(
    resolveAllowedBffRoute("PATCH", ["products", "categories", "cat_0123456789abcdef"]),
    {
      ok: true,
      upstreamPath: "/api/v1/products/categories/cat_0123456789abcdef",
    },
  );
  assert.equal(resolveAllowedBffRoute("PATCH", ["products", "categories", "bad_id"]).ok, false);

  assert.deepEqual(resolveAllowedBffRoute("POST", ["products", "price-lists"]), {
    ok: true,
    upstreamPath: "/api/v1/products/price-lists",
  });
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["products", "price-lists", "prl_0123456789abcdef", "items"]),
    {
      ok: true,
      upstreamPath: "/api/v1/products/price-lists/prl_0123456789abcdef/items",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["products", "SP-001", "variants"]),
    {
      ok: true,
      upstreamPath: "/api/v1/products/SP-001/variants",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("PATCH", ["products", "SP-001", "variants", "var_0123456789abcdef"]),
    {
      ok: true,
      upstreamPath: "/api/v1/products/SP-001/variants/var_0123456789abcdef",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("GET", ["products", "SP-001", "effective-price"]),
    {
      ok: true,
      upstreamPath: "/api/v1/products/SP-001/effective-price",
    },
  );
});

test("BFF sales XLSX inspect, mapping profiles, batch commit, and errors.csv routes enforce allowlist and body caps", () => {
  assert.deepEqual(resolveAllowedBffRoute("POST", ["sales", "imports", "inspect"]), {
    ok: true,
    upstreamPath: "/api/v1/sales/imports/inspect",
  });
  assert.equal(
    getMaxBodyBytesForPath("/api/v1/sales/imports/inspect"),
    MAX_SALES_PREVIEW_BODY_BYTES,
  );
  assert.deepEqual(resolveAllowedBffRoute("GET", ["sales", "imports", "mapping-profiles"]), {
    ok: true,
    upstreamPath: "/api/v1/sales/imports/mapping-profiles",
  });
  assert.deepEqual(resolveAllowedBffRoute("POST", ["sales", "imports", "mapping-profiles"]), {
    ok: true,
    upstreamPath: "/api/v1/sales/imports/mapping-profiles",
  });
  assert.deepEqual(
    resolveAllowedBffRoute("PUT", ["sales", "imports", "mapping-profiles", "smp_0123456789abcdef"]),
    {
      ok: true,
      upstreamPath: "/api/v1/sales/imports/mapping-profiles/smp_0123456789abcdef",
    },
  );
  assert.deepEqual(resolveAllowedBffRoute("POST", ["sales", "imports", "suggest-mapping"]), {
    ok: true,
    upstreamPath: "/api/v1/sales/imports/suggest-mapping",
  });
  assert.deepEqual(resolveAllowedBffRoute("POST", ["sales", "imports", "batch-commit"]), {
    ok: true,
    upstreamPath: "/api/v1/sales/imports/batch-commit",
  });
  assert.deepEqual(
    resolveAllowedBffRoute("GET", ["sales", "imports", "imp_0123456789abcdef", "errors.csv"]),
    {
      ok: true,
      upstreamPath: "/api/v1/sales/imports/imp_0123456789abcdef/errors.csv",
    },
  );
  assert.equal(
    isBinaryCsvDownloadRoute("/api/v1/sales/imports/imp_0123456789abcdef/errors.csv"),
    true,
  );
  assert.equal(
    resolveAllowedBffRoute("POST", ["sales", "imports", "imp_0123456789abcdef", "errors.csv"]).ok,
    false,
  );
});

test("BFF scheduled jobs, platform task actions, policy, and artifact.csv routes enforce allowlist", () => {
  const allowedJobsRoutes = [
    ["GET", ["jobs"], "/api/v1/jobs"],
    ["POST", ["jobs"], "/api/v1/jobs"],
    ["POST", ["jobs", "schedules"], "/api/v1/jobs/schedules"],
    ["PUT", ["jobs", "policy"], "/api/v1/jobs/policy"],
    ["POST", ["jobs", "policy", "reopen"], "/api/v1/jobs/policy/reopen"],
    ["PATCH", ["jobs", "schedules", "jsch_0123456789abcdef"], "/api/v1/jobs/schedules/jsch_0123456789abcdef"],
    ["POST", ["jobs", "schedules", "jsch_0123456789abcdef", "trigger"], "/api/v1/jobs/schedules/jsch_0123456789abcdef/trigger"],
    ["POST", ["jobs", "pjob_0123456789abcdef", "retry"], "/api/v1/jobs/pjob_0123456789abcdef/retry"],
    ["POST", ["jobs", "job_0123456789abcdef", "cancel"], "/api/v1/jobs/job_0123456789abcdef/cancel"],
    ["GET", ["jobs", "pjob_0123456789abcdef", "artifact.csv"], "/api/v1/jobs/pjob_0123456789abcdef/artifact.csv"],
  ];

  for (const [method, segments, expectedPath] of allowedJobsRoutes) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} to be allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  assert.equal(
    isBinaryCsvDownloadRoute("/api/v1/jobs/pjob_0123456789abcdef/artifact.csv"),
    true,
  );
  assert.equal(resolveAllowedBffRoute("DELETE", ["jobs", "schedules", "jsch_0123456789abcdef"]).ok, false);
  assert.equal(resolveAllowedBffRoute("PATCH", ["jobs", "jsch_0123456789abcdef"]).ok, false);
  assert.equal(resolveAllowedBffRoute("GET", ["jobs", "policy"]).ok, false);
  assert.equal(resolveAllowedBffRoute("POST", ["jobs", "pjob_bad", "artifact.csv"]).ok, false);
  assert.equal(resolveAllowedBffRoute("POST", ["jobs", "pjob_0123456789abcdef", "artifact.csv"]).ok, false);
});

test("BFF lakehouse catalog, lineage, snapshot as-of/activate, retention, and governance routes enforce allowlist", () => {
  const allowedLakehouseRoutes = [
    ["GET", ["lakehouse", "catalog"], "/api/v1/lakehouse/catalog"],
    ["GET", ["lakehouse", "lineage"], "/api/v1/lakehouse/lineage"],
    ["GET", ["lakehouse", "snapshots"], "/api/v1/lakehouse/snapshots"],
    [
      "GET",
      ["lakehouse", "snapshots", "snap_ace19adddebb442dca41", "as-of"],
      "/api/v1/lakehouse/snapshots/snap_ace19adddebb442dca41/as-of",
    ],
    [
      "POST",
      ["lakehouse", "snapshots", "snap_ace19adddebb442dca41", "activate"],
      "/api/v1/lakehouse/snapshots/snap_ace19adddebb442dca41/activate",
    ],
    [
      "GET",
      ["lakehouse", "snapshots", "gold_20261123T203819603477Z_43ea0e64", "as-of"],
      "/api/v1/lakehouse/snapshots/gold_20261123T203819603477Z_43ea0e64/as-of",
    ],
    ["GET", ["lakehouse", "retention-plan"], "/api/v1/lakehouse/retention-plan"],
    ["PUT", ["lakehouse", "retention-policy"], "/api/v1/lakehouse/retention-policy"],
    ["POST", ["lakehouse", "retention-plan", "apply"], "/api/v1/lakehouse/retention-plan/apply"],
    ["GET", ["lakehouse", "governance-events"], "/api/v1/lakehouse/governance-events"],
  ];

  for (const [method, segments, expectedPath] of allowedLakehouseRoutes) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} to be allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  assert.equal(
    resolveAllowedBffRoute("DELETE", ["lakehouse", "snapshots", "snap_ace19adddebb442dca41"]).ok,
    false,
  );
  assert.equal(
    resolveAllowedBffRoute("POST", ["lakehouse", "snapshots", "../published_gold_manifest", "activate"]).ok,
    false,
  );
  assert.equal(
    resolveAllowedBffRoute("GET", ["lakehouse", "snapshots", "snap_bad", "activate"]).ok,
    false,
  );
});

test("BFF quality overview, profiling, freshness policy, contract proposals, and suggestions enforce allowlist", () => {
  const allowedQualityRoutes = [
    ["GET", ["quality", "overview"], "/api/v1/quality/overview"],
    ["GET", ["quality", "profiling"], "/api/v1/quality/profiling"],
    ["PUT", ["quality", "freshness-policy"], "/api/v1/quality/freshness-policy"],
    ["POST", ["quality", "contracts", "proposals"], "/api/v1/quality/contracts/proposals"],
    [
      "POST",
      ["quality", "contracts", "proposals", "dcon_0123456789abcdef", "review"],
      "/api/v1/quality/contracts/proposals/dcon_0123456789abcdef/review",
    ],
    ["POST", ["quality", "suggestions", "generate"], "/api/v1/quality/suggestions/generate"],
    [
      "POST",
      ["quality", "suggestions", "qsug_0123456789abcdef", "review"],
      "/api/v1/quality/suggestions/qsug_0123456789abcdef/review",
    ],
  ];

  for (const [method, segments, expectedPath] of allowedQualityRoutes) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} to be allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  assert.equal(
    resolveAllowedBffRoute("POST", ["quality", "overview"]).ok,
    false,
  );
  assert.equal(
    resolveAllowedBffRoute("GET", ["quality", "freshness-policy"]).ok,
    false,
  );
  assert.equal(
    resolveAllowedBffRoute("POST", ["quality", "contracts", "proposals", "../evil", "review"]).ok,
    false,
  );
  assert.equal(
    resolveAllowedBffRoute("DELETE", ["quality", "suggestions", "qsug_0123456789abcdef"]).ok,
    false,
  );
});

test("BFF deep analytics, business targets, and saved views enforce allowlist", () => {
  const allowedAnalyticsRoutes = [
    ["GET", ["analytics", "deep-dive"], "/api/v1/analytics/deep-dive"],
    ["GET", ["analytics", "targets"], "/api/v1/analytics/targets"],
    ["POST", ["analytics", "targets"], "/api/v1/analytics/targets"],
    [
      "PATCH",
      ["analytics", "targets", "btgt_0123456789abcdef"],
      "/api/v1/analytics/targets/btgt_0123456789abcdef",
    ],
    ["GET", ["analytics", "saved-views"], "/api/v1/analytics/saved-views"],
    ["POST", ["analytics", "saved-views"], "/api/v1/analytics/saved-views"],
    [
      "DELETE",
      ["analytics", "saved-views", "avw_0123456789abcdef"],
      "/api/v1/analytics/saved-views/avw_0123456789abcdef",
    ],
  ];

  for (const [method, segments, expectedPath] of allowedAnalyticsRoutes) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} to be allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  assert.equal(
    resolveAllowedBffRoute("POST", ["analytics", "deep-dive"]).ok,
    false,
  );
  assert.equal(
    resolveAllowedBffRoute("DELETE", ["analytics", "targets", "btgt_0123456789abcdef"]).ok,
    false,
  );
  assert.equal(
    resolveAllowedBffRoute("PATCH", ["analytics", "targets", "../evil"]).ok,
    false,
  );
  assert.equal(
    resolveAllowedBffRoute("DELETE", ["analytics", "saved-views", "../evil"]).ok,
    false,
  );
});

test("BFF REPORT-46 XLSX, templates, export history, and email governance enforce allowlist and binary rules", () => {
  const allowedReportRoutes = [
    ["GET", ["reports", "export.xlsx"], "/api/v1/reports/export.xlsx"],
    ["GET", ["reports", "workspace"], "/api/v1/reports/workspace"],
    ["POST", ["reports", "templates"], "/api/v1/reports/templates"],
    [
      "PATCH",
      ["reports", "templates", "rtpl_0123456789abcdef0123"],
      "/api/v1/reports/templates/rtpl_0123456789abcdef0123",
    ],
    [
      "DELETE",
      ["reports", "templates", "rtpl_0123456789abcdef0123"],
      "/api/v1/reports/templates/rtpl_0123456789abcdef0123",
    ],
    ["POST", ["reports", "exports"], "/api/v1/reports/exports"],
    [
      "GET",
      ["reports", "exports", "rexp_0123456789abcdef0123", "download"],
      "/api/v1/reports/exports/rexp_0123456789abcdef0123/download",
    ],
    ["PUT", ["reports", "delivery-policy"], "/api/v1/reports/delivery-policy"],
    [
      "POST",
      ["reports", "exports", "rexp_0123456789abcdef0123", "deliver"],
      "/api/v1/reports/exports/rexp_0123456789abcdef0123/deliver",
    ],
    [
      "GET",
      ["jobs", "pjob_0123456789abcdef0123", "artifact"],
      "/api/v1/jobs/pjob_0123456789abcdef0123/artifact",
    ],
  ];

  for (const [method, segments, expectedPath] of allowedReportRoutes) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} to be allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  assert.equal(isBinaryDownloadRoute("/api/v1/reports/export.xlsx"), true);
  assert.equal(
    isBinaryDownloadRoute("/api/v1/reports/exports/rexp_0123456789abcdef0123/download"),
    true,
  );
  assert.equal(
    isBinaryDownloadRoute("/api/v1/jobs/pjob_0123456789abcdef0123/artifact"),
    true,
  );
  assert.equal(isBinaryDownloadRoute("/api/v1/reports/workspace"), false);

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
});

test("BFF DASH-47 dashboard workspace, layouts, preferences, and ACL snapshots enforce allowlist and ID patterns", () => {
  const validLayoutId = "dlay_0123456789abcdef0123";
  const validSnapshotId = "dsnp_fedcba9876543210abcd";

  const allowedDashRoutes = [
    ["GET", ["dashboard", "workspace"], "/api/v1/dashboard/workspace"],
    ["PUT", ["dashboard", "preferences"], "/api/v1/dashboard/preferences"],
    [
      "POST",
      ["dashboard", "preferences", "reset"],
      "/api/v1/dashboard/preferences/reset",
    ],
    ["POST", ["dashboard", "layouts"], "/api/v1/dashboard/layouts"],
    [
      "PATCH",
      ["dashboard", "layouts", validLayoutId],
      `/api/v1/dashboard/layouts/${validLayoutId}`,
    ],
    [
      "DELETE",
      ["dashboard", "layouts", validLayoutId],
      `/api/v1/dashboard/layouts/${validLayoutId}`,
    ],
    ["POST", ["dashboard", "snapshots"], "/api/v1/dashboard/snapshots"],
    [
      "GET",
      ["dashboard", "snapshots", validSnapshotId],
      `/api/v1/dashboard/snapshots/${validSnapshotId}`,
    ],
    [
      "DELETE",
      ["dashboard", "snapshots", validSnapshotId],
      `/api/v1/dashboard/snapshots/${validSnapshotId}`,
    ],
    [
      "PATCH",
      ["dashboard", "snapshots", validSnapshotId, "acl"],
      `/api/v1/dashboard/snapshots/${validSnapshotId}/acl`,
    ],
  ];

  for (const [method, segments, expectedPath] of allowedDashRoutes) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(
      res.ok,
      true,
      `Expected ${method} /${segments.join("/")} to be allowed`,
    );
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  for (const [method, segments] of [
    ["POST", ["dashboard", "workspace"]],
    ["DELETE", ["dashboard", "preferences"]],
    ["GET", ["dashboard", "preferences", "reset"]],
    ["GET", ["dashboard", "layouts"]],
    ["GET", ["dashboard", "snapshots"]],
    ["PATCH", ["dashboard", "layouts", "../evil"]],
    ["GET", ["dashboard", "snapshots", "dsnp_UPPERCASE"]],
    ["GET", ["dashboard", "snapshots", validSnapshotId, "public"]],
    ["POST", ["dashboard", "snapshots", validSnapshotId, "acl"]],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, false);
  }
});

test("resolveAllowedBffRoute allows MODEL-48 forecast registry, promote/reject, rollback, and monitoring routes", () => {
  const validRunId = "suite_20261125_015345_081834_325dda";
  const allowedForecastGovernanceRoutes = [
    ["GET", ["forecast", "registry"], "/api/v1/forecast/registry"],
    [
      "GET",
      ["forecast", "registry", "compare"],
      "/api/v1/forecast/registry/compare",
    ],
    [
      "POST",
      ["forecast", "registry", "runs", validRunId, "promote"],
      `/api/v1/forecast/registry/runs/${validRunId}/promote`,
    ],
    [
      "POST",
      ["forecast", "registry", "runs", validRunId, "reject"],
      `/api/v1/forecast/registry/runs/${validRunId}/reject`,
    ],
    [
      "POST",
      ["forecast", "registry", "rollback"],
      "/api/v1/forecast/registry/rollback",
    ],
    [
      "POST",
      ["forecast", "registry", "retrain-schedules"],
      "/api/v1/forecast/registry/retrain-schedules",
    ],
    ["GET", ["forecast", "historical"], "/api/v1/forecast/historical"],
    ["GET", ["forecast", "monitoring"], "/api/v1/forecast/monitoring"],
    [
      "PUT",
      ["forecast", "monitoring", "policy"],
      "/api/v1/forecast/monitoring/policy",
    ],
  ];

  for (const [method, segments, expectedPath] of allowedForecastGovernanceRoutes) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(
      res.ok,
      true,
      `Expected ${method} /${segments.join("/")} to be allowed`,
    );
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  for (const [method, segments] of [
    ["DELETE", ["forecast", "registry"]],
    ["GET", ["forecast", "registry", "runs", validRunId, "promote"]],
    ["POST", ["forecast", "registry", "runs", "../evil", "promote"]],
    ["POST", ["forecast", "registry", "runs", validRunId, "delete"]],
    ["POST", ["forecast", "monitoring"]],
    ["DELETE", ["forecast", "monitoring", "policy"]],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, false);
  }
});


test("ASSISTANT-35 conversational AI BFF routes allow valid endpoints and block path traversal or invalid methods", () => {
  const convId = "aconv_0123456789abcdef0123";
  for (const [method, segments, expectedPath] of [
    ["GET", ["ai", "tools"], "/api/v1/ai/tools"],
    ["GET", ["ai", "retention-policy"], "/api/v1/ai/retention-policy"],
    ["PUT", ["ai", "retention-policy"], "/api/v1/ai/retention-policy"],
    ["GET", ["ai", "conversations"], "/api/v1/ai/conversations"],
    ["POST", ["ai", "conversations"], "/api/v1/ai/conversations"],
    ["POST", ["ai", "chat"], "/api/v1/ai/chat"],
    ["GET", ["ai", "conversations", convId], `/api/v1/ai/conversations/${convId}`],
    ["DELETE", ["ai", "conversations", convId], `/api/v1/ai/conversations/${convId}`],
    [
      "POST",
      ["ai", "conversations", convId, "messages"],
      `/api/v1/ai/conversations/${convId}/messages`,
    ],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  for (const [method, segments] of [
    ["POST", ["ai", "tools"]],
    ["DELETE", ["ai", "retention-policy"]],
    ["GET", ["ai", "conversations", "../evil"]],
    ["PUT", ["ai", "conversations", convId]],
    ["DELETE", ["ai", "conversations", convId, "messages"]],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, segments).ok, false);
  }
});

test("LLMOPS-60 AI governance, prompt versions, pricing, cache, feedback, and eval BFF routes enforce allowlist", () => {
  const msgId = "amsg_0123456789abcdef01";
  const promptVerId = "aprv_0123456789abcdef01";
  const fbkId = "afbk_0123456789abcdef01";
  const evalRunId = "aevr_0123456789abcdef01";
  const evalCaseId = "aevc_0123456789abcdef01";

  for (const [method, segments, expectedPath] of [
    ["GET", ["ai", "operational-summary"], "/api/v1/ai/operational-summary"],
    ["GET", ["ai", "llmops", "workspace"], "/api/v1/ai/llmops/workspace"],
    ["POST", ["ai", "llmops", "prompts"], "/api/v1/ai/llmops/prompts"],
    [
      "POST",
      ["ai", "llmops", "prompts", promptVerId, "activate"],
      `/api/v1/ai/llmops/prompts/${promptVerId}/activate`,
    ],
    ["POST", ["ai", "llmops", "pricing"], "/api/v1/ai/llmops/pricing"],
    ["PUT", ["ai", "llmops", "policy"], "/api/v1/ai/llmops/policy"],
    ["POST", ["ai", "llmops", "cache", "purge"], "/api/v1/ai/llmops/cache/purge"],
    [
      "POST",
      ["ai", "messages", msgId, "feedback"],
      `/api/v1/ai/messages/${msgId}/feedback`,
    ],
    [
      "POST",
      ["ai", "llmops", "feedback", fbkId, "review"],
      `/api/v1/ai/llmops/feedback/${fbkId}/review`,
    ],
    ["POST", ["ai", "llmops", "eval-runs"], "/api/v1/ai/llmops/eval-runs"],
    [
      "GET",
      ["ai", "llmops", "eval-runs", evalRunId],
      `/api/v1/ai/llmops/eval-runs/${evalRunId}`,
    ],
    [
      "POST",
      ["ai", "llmops", "eval-cases", evalCaseId, "review"],
      `/api/v1/ai/llmops/eval-cases/${evalCaseId}/review`,
    ],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  for (const [method, segments] of [
    ["POST", ["ai", "operational-summary"]],
    ["DELETE", ["ai", "llmops", "workspace"]],
    ["GET", ["ai", "llmops", "prompts"]],
    ["POST", ["ai", "llmops", "prompts", "../evil", "activate"]],
    ["DELETE", ["ai", "llmops", "pricing"]],
    ["GET", ["ai", "llmops", "cache", "purge"]],
    ["GET", ["ai", "messages", msgId, "feedback"]],
    ["DELETE", ["ai", "llmops", "eval-runs", evalRunId]],
    ["POST", ["ai", "llmops", "eval-cases", "bad_id", "review"]],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, segments).ok, false);
  }
});

test("KNOWLEDGE-51 BFF routes allow governed document/search/eval endpoints and block traversal", () => {
  const docId = "kdoc_0123456789abcdef01";
  const evalId = "kevr_0123456789abcdef01";

  for (const [method, segments, expectedPath] of [
    ["GET", ["knowledge", "workspace"], "/api/v1/knowledge/workspace"],
    ["GET", ["knowledge", "overview-references"], "/api/v1/knowledge/overview-references"],
    ["POST", ["knowledge", "search"], "/api/v1/knowledge/search"],
    ["POST", ["knowledge", "documents"], "/api/v1/knowledge/documents"],
    ["GET", ["knowledge", "documents", docId], `/api/v1/knowledge/documents/${docId}`],
    ["DELETE", ["knowledge", "documents", docId], `/api/v1/knowledge/documents/${docId}`],
    ["POST", ["knowledge", "documents", docId, "versions"], `/api/v1/knowledge/documents/${docId}/versions`],
    ["PUT", ["knowledge", "documents", docId, "governance"], `/api/v1/knowledge/documents/${docId}/governance`],
    ["POST", ["knowledge", "retention", "purge-expired"], "/api/v1/knowledge/retention/purge-expired"],
    ["POST", ["knowledge", "eval-runs"], "/api/v1/knowledge/eval-runs"],
    ["GET", ["knowledge", "eval-runs", evalId], `/api/v1/knowledge/eval-runs/${evalId}`],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  for (const [method, segments] of [
    ["DELETE", ["knowledge", "workspace"]],
    ["POST", ["knowledge", "documents", "../evil", "versions"]],
    ["PUT", ["knowledge", "eval-runs", evalId]],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, segments).ok, false);
  }
});

test("AGENT-61 BFF routes allow workflow workspace/runs/cancel/decisions and block invalid IDs", () => {
  const runId = "arun_0123456789abcdef0123";
  const actId = "aact_0123456789abcdef0123";

  for (const [method, segments, expectedPath] of [
    ["GET", ["ai", "agents", "workspace"], "/api/v1/ai/agents/workspace"],
    ["POST", ["ai", "agents", "runs"], "/api/v1/ai/agents/runs"],
    ["GET", ["ai", "agents", "runs", runId], `/api/v1/ai/agents/runs/${runId}`],
    ["POST", ["ai", "agents", "runs", runId, "cancel"], `/api/v1/ai/agents/runs/${runId}/cancel`],
    ["POST", ["ai", "agents", "actions", actId, "approve"], `/api/v1/ai/agents/actions/${actId}/approve`],
    ["POST", ["ai", "agents", "actions", actId, "reject"], `/api/v1/ai/agents/actions/${actId}/reject`],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  for (const [method, segments] of [
    ["POST", ["ai", "agents", "workspace"]],
    ["GET", ["ai", "agents", "runs"]],
    ["DELETE", ["ai", "agents", "runs", runId]],
    ["GET", ["ai", "agents", "actions", actId, "approve"]],
    ["POST", ["ai", "agents", "actions", "../evil", "approve"]],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, segments).ok, false);
  }
});

test("SCENARIO-37 BFF routes allow scenario workspace/preview/crud/share/compare/explain/overview and block invalid IDs", () => {
  const scenId = "scen_0123456789abcdef01";

  for (const [method, segments, expectedPath] of [
    ["GET", ["scenarios", "workspace"], "/api/v1/scenarios/workspace"],
    ["GET", ["scenarios", "overview-selection"], "/api/v1/scenarios/overview-selection"],
    ["PUT", ["scenarios", "overview-selection"], "/api/v1/scenarios/overview-selection"],
    ["POST", ["scenarios", "preview"], "/api/v1/scenarios/preview"],
    ["POST", ["scenarios"], "/api/v1/scenarios"],
    ["POST", ["scenarios", "compare"], "/api/v1/scenarios/compare"],
    ["POST", ["scenarios", "explain"], "/api/v1/scenarios/explain"],
    ["GET", ["scenarios", scenId], `/api/v1/scenarios/${scenId}`],
    ["PUT", ["scenarios", scenId], `/api/v1/scenarios/${scenId}`],
    ["DELETE", ["scenarios", scenId], `/api/v1/scenarios/${scenId}`],
    ["PUT", ["scenarios", scenId, "share"], `/api/v1/scenarios/${scenId}/share`],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  for (const [method, segments] of [
    ["POST", ["scenarios", "workspace"]],
    ["DELETE", ["scenarios", "overview-selection"]],
    ["GET", ["scenarios", "preview"]],
    ["GET", ["scenarios"]],
    ["GET", ["scenarios", "compare"]],
    ["GET", ["scenarios", "explain"]],
    ["GET", ["scenarios", "bad_id"]],
    ["PUT", ["scenarios", "../evil", "share"]],
    ["POST", ["scenarios", scenId, "share"]],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, segments).ok, false);
  }
});

test("PURCHASE-29 BFF routes allow suppliers, terms, PO lifecycle, goods receipts, vendor returns, and block invalid IDs", () => {
  const supId = "sup_0123456789abcdef";
  const sptId = "spt_0123456789abcdef";
  const poId = "po_0123456789abcdef";
  const grnId = "grn_0123456789abcdef";

  for (const [method, segments, expectedPath] of [
    ["GET", ["purchasing", "workspace"], "/api/v1/purchasing/workspace"],
    ["GET", ["purchasing", "suppliers"], "/api/v1/purchasing/suppliers"],
    ["POST", ["purchasing", "suppliers"], "/api/v1/purchasing/suppliers"],
    ["GET", ["purchasing", "suppliers", supId], `/api/v1/purchasing/suppliers/${supId}`],
    ["PATCH", ["purchasing", "suppliers", supId], `/api/v1/purchasing/suppliers/${supId}`],
    ["GET", ["purchasing", "terms"], "/api/v1/purchasing/terms"],
    ["POST", ["purchasing", "terms"], "/api/v1/purchasing/terms"],
    ["PATCH", ["purchasing", "terms", sptId], `/api/v1/purchasing/terms/${sptId}`],
    ["GET", ["purchasing", "orders"], "/api/v1/purchasing/orders"],
    ["POST", ["purchasing", "orders"], "/api/v1/purchasing/orders"],
    ["GET", ["purchasing", "orders", poId], `/api/v1/purchasing/orders/${poId}`],
    ["POST", ["purchasing", "orders", poId, "submit"], `/api/v1/purchasing/orders/${poId}/submit`],
    ["POST", ["purchasing", "orders", poId, "approve"], `/api/v1/purchasing/orders/${poId}/approve`],
    ["POST", ["purchasing", "orders", poId, "receipts"], `/api/v1/purchasing/orders/${poId}/receipts`],
    ["POST", ["purchasing", "orders", poId, "close"], `/api/v1/purchasing/orders/${poId}/close`],
    ["POST", ["purchasing", "orders", poId, "cancel"], `/api/v1/purchasing/orders/${poId}/cancel`],
    ["GET", ["purchasing", "receipts"], "/api/v1/purchasing/receipts"],
    ["GET", ["purchasing", "receipts", grnId], `/api/v1/purchasing/receipts/${grnId}`],
    [
      "POST",
      ["purchasing", "receipts", grnId, "vendor-returns"],
      `/api/v1/purchasing/receipts/${grnId}/vendor-returns`,
    ],
    ["GET", ["purchasing", "vendor-returns"], "/api/v1/purchasing/vendor-returns"],
    ["GET", ["purchasing", "cost-snapshots"], "/api/v1/purchasing/cost-snapshots"],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  for (const [method, segments] of [
    ["DELETE", ["purchasing", "orders", poId]],
    ["POST", ["purchasing", "workspace"]],
    ["GET", ["purchasing", "orders", "bad_id"]],
    ["POST", ["purchasing", "orders", "../evil", "approve"]],
    ["GET", ["purchasing", "receipts", "grn_invalid_zz", "vendor-returns"]],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, segments).ok, false);
  }
});

test("CUSTOMER-38 BFF routes allow workspace, directory, profile detail, privacy actions, retention, and block invalid IDs", () => {
  const custId = "cust_0123456789abcdef0123";
  for (const [method, segments, expectedPath] of [
    ["GET", ["customers", "workspace"], "/api/v1/customers/workspace"],
    ["GET", ["customers", "overview-summary"], "/api/v1/customers/overview-summary"],
    ["GET", ["customers"], "/api/v1/customers"],
    ["POST", ["customers"], "/api/v1/customers"],
    ["GET", ["customers", custId], `/api/v1/customers/${custId}`],
    ["PATCH", ["customers", custId], `/api/v1/customers/${custId}`],
    [
      "POST",
      ["customers", custId, "privacy-actions"],
      `/api/v1/customers/${custId}/privacy-actions`,
    ],
    ["PUT", ["customers", "privacy-policy"], "/api/v1/customers/privacy-policy"],
    [
      "POST",
      ["customers", "privacy-policy", "run-retention"],
      "/api/v1/customers/privacy-policy/run-retention",
    ],
    ["POST", ["customers", "imports", "links"], "/api/v1/customers/imports/links"],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }
  assert.equal(
    getMaxBodyBytesForPath("/api/v1/customers/imports/links"),
    MAX_SALES_PREVIEW_BODY_BYTES,
  );
  for (const [method, segments] of [
    ["DELETE", ["customers", custId]],
    ["GET", ["customers", "bad_id"]],
    ["POST", ["customers", "../evil", "privacy-actions"]],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, segments).ok, false);
  }
});

test("MARKETING-62 BFF routes allow workspace, campaigns, coupons, preview-discount, research-facts, and block invalid IDs", () => {
  const campId = "cmp_0123456789abcdef0123";
  const cpnId = "cpn_0123456789abcdef0123";
  for (const [method, segments, expectedPath] of [
    ["GET", ["marketing", "workspace"], "/api/v1/marketing/workspace"],
    ["GET", ["marketing", "overview-summary"], "/api/v1/marketing/overview-summary"],
    ["POST", ["marketing", "campaigns"], "/api/v1/marketing/campaigns"],
    ["GET", ["marketing", "campaigns", campId], `/api/v1/marketing/campaigns/${campId}`],
    ["PATCH", ["marketing", "campaigns", campId], `/api/v1/marketing/campaigns/${campId}`],
    [
      "POST",
      ["marketing", "campaigns", campId, "status"],
      `/api/v1/marketing/campaigns/${campId}/status`,
    ],
    [
      "POST",
      ["marketing", "campaigns", campId, "coupons"],
      `/api/v1/marketing/campaigns/${campId}/coupons`,
    ],
    ["PATCH", ["marketing", "coupons", cpnId], `/api/v1/marketing/coupons/${cpnId}`],
    ["POST", ["marketing", "preview-discount"], "/api/v1/marketing/preview-discount"],
    ["GET", ["marketing", "research-facts"], "/api/v1/marketing/research-facts"],
    ["POST", ["marketing", "imports", "attributions"], "/api/v1/marketing/imports/attributions"],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }
  assert.equal(
    getMaxBodyBytesForPath("/api/v1/marketing/imports/attributions"),
    MAX_SALES_PREVIEW_BODY_BYTES,
  );
  for (const [method, segments] of [
    ["DELETE", ["marketing", "campaigns", campId]],
    ["GET", ["marketing", "campaigns", "bad_id"]],
    ["POST", ["marketing", "campaigns", "../evil", "status"]],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, segments).ok, false);
  }
});

test("RECOMMEND-63 BFF routes allow product-recommender workspace, basket/personalized suggestions, evaluation, rules, feedback, and preserve DS-06 isolation", () => {
  const ruleId = "rmrl_0123456789abcdef";
  for (const [method, segments, expectedPath] of [
    ["GET", ["product-recommender", "workspace"], "/api/v1/product-recommender/workspace"],
    [
      "GET",
      ["product-recommender", "overview-summary"],
      "/api/v1/product-recommender/overview-summary",
    ],
    [
      "POST",
      ["product-recommender", "basket-suggestions"],
      "/api/v1/product-recommender/basket-suggestions",
    ],
    [
      "POST",
      ["product-recommender", "personalized-suggestions"],
      "/api/v1/product-recommender/personalized-suggestions",
    ],
    ["GET", ["product-recommender", "evaluation"], "/api/v1/product-recommender/evaluation"],
    ["POST", ["product-recommender", "evaluate"], "/api/v1/product-recommender/evaluate"],
    ["PUT", ["product-recommender", "policy"], "/api/v1/product-recommender/policy"],
    [
      "POST",
      ["product-recommender", "merchandising-rules"],
      "/api/v1/product-recommender/merchandising-rules",
    ],
    [
      "PATCH",
      ["product-recommender", "merchandising-rules", ruleId],
      `/api/v1/product-recommender/merchandising-rules/${ruleId}`,
    ],
    ["POST", ["product-recommender", "feedback"], "/api/v1/product-recommender/feedback"],
    ["GET", ["recommendations", "overview"], "/api/v1/recommendations/overview"],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }
  for (const [method, segments] of [
    ["DELETE", ["product-recommender", "merchandising-rules", ruleId]],
    ["PATCH", ["product-recommender", "merchandising-rules", "bad_rule"]],
    ["POST", ["product-recommender", "../evil"]],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, segments).ok, false);
  }
});

test("CAUSAL-64 BFF routes allow experiments workspace, overview-summary, power-check, protocols, unit import, and analyze while blocking invalid paths", () => {
  const expId = "cexp_0123456789abcdef0123";
  for (const [method, segments, expectedPath] of [
    ["GET", ["experiments", "workspace"], "/api/v1/experiments/workspace"],
    [
      "GET",
      ["experiments", "overview-summary"],
      "/api/v1/experiments/overview-summary",
    ],
    ["POST", ["experiments", "power-check"], "/api/v1/experiments/power-check"],
    ["POST", ["experiments"], "/api/v1/experiments"],
    ["GET", ["experiments", expId], `/api/v1/experiments/${expId}`],
    [
      "POST",
      ["experiments", expId, "protocols"],
      `/api/v1/experiments/${expId}/protocols`,
    ],
    [
      "POST",
      ["experiments", expId, "status"],
      `/api/v1/experiments/${expId}/status`,
    ],
    [
      "POST",
      ["experiments", expId, "assign-customers"],
      `/api/v1/experiments/${expId}/assign-customers`,
    ],
    [
      "POST",
      ["experiments", expId, "units", "import"],
      `/api/v1/experiments/${expId}/units/import`,
    ],
    [
      "POST",
      ["experiments", expId, "analyze"],
      `/api/v1/experiments/${expId}/analyze`,
    ],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }
  assert.equal(
    getMaxBodyBytesForPath(`/api/v1/experiments/${expId}/units/import`),
    MAX_SALES_PREVIEW_BODY_BYTES,
  );
  for (const [method, segments] of [
    ["DELETE", ["experiments", expId]],
    ["GET", ["experiments", "bad_id"]],
    ["POST", ["experiments", "../evil", "analyze"]],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, segments).ok, false);
  }
});


test("BFF allows FORECAST-65 research read and run routes while blocking unapproved methods", () => {
  assert.deepEqual(
    resolveAllowedBffRoute("GET", ["forecast", "research", "overview-summary"]),
    {
      ok: true,
      upstreamPath: "/api/v1/forecast/research/overview-summary",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("GET", ["forecast", "research", "workspace"]),
    {
      ok: true,
      upstreamPath: "/api/v1/forecast/research/workspace",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["forecast", "research", "run"]),
    {
      ok: true,
      upstreamPath: "/api/v1/forecast/research/run",
    },
  );
  assert.equal(
    resolveAllowedBffRoute("DELETE", ["forecast", "research", "run"]).ok,
    false,
  );
});

test("AUDIT-67 BFF routes allow audit workspace, events, export, verify-chain, access-reviews, backups, restore, and block DELETE", () => {
  const revId = "arev_0123456789abcdef0123";
  const thrtId = "thrt_0123456789abcdef0123";
  const bkupId = "bkup_0123456789abcdef0123";
  assert.equal(sanitizeInternalRedirect("/audit"), "/audit");
  assert.equal(isBinaryCsvDownloadRoute("/api/v1/audit/events/export"), true);
  for (const [method, segments, expectedPath] of [
    ["GET", ["audit", "overview-summary"], "/api/v1/audit/overview-summary"],
    ["GET", ["audit", "workspace"], "/api/v1/audit/workspace"],
    ["GET", ["audit", "events"], "/api/v1/audit/events"],
    ["GET", ["audit", "events", "export"], "/api/v1/audit/events/export"],
    ["POST", ["audit", "verify-chain"], "/api/v1/audit/verify-chain"],
    ["PATCH", ["audit", "privacy-policy"], "/api/v1/audit/privacy-policy"],
    ["POST", ["audit", "access-reviews", "run"], "/api/v1/audit/access-reviews/run"],
    ["POST", ["audit", "access-reviews", revId, "decide"], `/api/v1/audit/access-reviews/${revId}/decide`],
    ["POST", ["audit", "threat-reviews", thrtId, "verify"], `/api/v1/audit/threat-reviews/${thrtId}/verify`],
    ["POST", ["audit", "backups"], "/api/v1/audit/backups"],
    ["POST", ["audit", "backups", bkupId, "verify-restore"], `/api/v1/audit/backups/${bkupId}/verify-restore`],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }
  for (const [method, segments] of [
    ["DELETE", ["audit", "events"]],
    ["PATCH", ["audit", "events"]],
    ["POST", ["audit", "backups", "bad_id", "verify-restore"]],
    ["POST", ["audit", "access-reviews", "../evil", "decide"]],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, segments).ok, false);
  }
});

test("OPS-39 BFF routes allow ops readiness/overview/verify/deployments and block unsafe methods", () => {
  assert.equal(sanitizeInternalRedirect("/ops"), "/ops");
  for (const [method, segments, expectedPath] of [
    ["GET", ["ops", "readiness"], "/api/v1/ops/readiness"],
    ["GET", ["ops", "overview"], "/api/v1/ops/overview"],
    ["GET", ["ops", "overview-summary"], "/api/v1/ops/overview-summary"],
    ["GET", ["ops", "compat"], "/api/v1/ops/compat"],
    ["POST", ["ops", "telemetry", "flush"], "/api/v1/ops/telemetry/flush"],
    ["POST", ["ops", "verify", "security-scan"], "/api/v1/ops/verify/security-scan"],
    ["POST", ["ops", "verify", "load-baseline"], "/api/v1/ops/verify/load-baseline"],
    ["POST", ["ops", "verify", "release-repro"], "/api/v1/ops/verify/release-repro"],
    ["POST", ["ops", "deployments"], "/api/v1/ops/deployments"],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }
  for (const [method, segments] of [
    ["DELETE", ["ops", "deployments"]],
    ["GET", ["ops", "verify", "security-scan"]],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, segments).ok, false);
  }
});

test("IDENTITY-68 BFF MFA cookie, token stripping, and SSO/MFA/ABAC/access routes", () => {
  const acrqId = "acrq_0123456789abcdef0123";
  const abacId = "abac_0123456789abcdef0123";
  const regId = "reg_0123456789abcdef0123";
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

  for (const [method, segments, expectedPath] of [
    ["GET", ["auth", "public-options"], "/api/v1/auth/public-options"],
    ["POST", ["auth", "register"], "/api/v1/auth/register"],
    ["POST", ["auth", "recovery", "request"], "/api/v1/auth/recovery/request"],
    ["POST", ["auth", "recovery", "confirm"], "/api/v1/auth/recovery/confirm"],
    ["POST", ["auth", "oidc", "google", "start"], "/api/v1/auth/oidc/google/start"],
    ["POST", ["auth", "oidc", "microsoft", "callback"], "/api/v1/auth/oidc/microsoft/callback"],
    ["GET", ["identity", "me", "workspace"], "/api/v1/identity/me/workspace"],
    ["PATCH", ["identity", "me", "profile"], "/api/v1/identity/me/profile"],
    ["POST", ["identity", "mfa", "enroll", "start"], "/api/v1/identity/mfa/enroll/start"],
    ["POST", ["identity", "mfa", "enroll", "confirm"], "/api/v1/identity/mfa/enroll/confirm"],
    ["POST", ["identity", "mfa", "disable"], "/api/v1/identity/mfa/disable"],
    ["POST", ["identity", "mfa", "verify-login"], "/api/v1/identity/mfa/verify-login"],
    ["DELETE", ["identity", "oidc", "links", "google"], "/api/v1/identity/oidc/links/google"],
    ["POST", ["identity", "access-requests"], "/api/v1/identity/access-requests"],
    ["POST", ["identity", "access-requests", acrqId, "decide"], `/api/v1/identity/access-requests/${acrqId}/decide`],
    ["POST", ["identity", "access-requests", acrqId, "revoke"], `/api/v1/identity/access-requests/${acrqId}/revoke`],
    ["GET", ["identity", "admin", "workspace"], "/api/v1/identity/admin/workspace"],
    ["PUT", ["identity", "admin", "policy"], "/api/v1/identity/admin/policy"],
    ["POST", ["identity", "admin", "users", "5", "recovery-handoff"], "/api/v1/identity/admin/users/5/recovery-handoff"],
    ["POST", ["identity", "admin", "registrations", regId, "decide"], `/api/v1/identity/admin/registrations/${regId}/decide`],
    ["PUT", ["identity", "admin", "oidc", "providers", "google"], "/api/v1/identity/admin/oidc/providers/google"],
    ["POST", ["identity", "admin", "oidc", "links"], "/api/v1/identity/admin/oidc/links"],
    ["POST", ["identity", "admin", "abac", "policies"], "/api/v1/identity/admin/abac/policies"],
    ["PATCH", ["identity", "admin", "abac", "policies", abacId], `/api/v1/identity/admin/abac/policies/${abacId}`],
    ["POST", ["identity", "admin", "abac", "evaluate"], "/api/v1/identity/admin/abac/evaluate"],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }
  for (const [method, segments] of [
    ["POST", ["auth", "oidc", "github", "start"]],
    ["DELETE", ["identity", "me", "profile"]],
    ["POST", ["identity", "admin", "users", "abc", "recovery-handoff"]],
    ["PATCH", ["identity", "admin", "abac", "policies", "bad_id"]],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, segments).ok, false);
  }
});

test("TENANT-69 BFF multi-tenant isolation routes, binary portability ZIP & filename checks", () => {
  const tid = "ten_0123456789abcdef";
  const bid = "tbnd_0123456789abcdef";
  for (const [method, segments, expectedPath] of [
    ["GET", ["tenant", "context"], "/api/v1/tenant/context"],
    ["POST", ["tenant", "context", "switch"], "/api/v1/tenant/context/switch"],
    ["GET", ["tenant", "admin", "workspace"], "/api/v1/tenant/admin/workspace"],
    ["POST", ["tenant", "admin", "tenants"], "/api/v1/tenant/admin/tenants"],
    ["PATCH", ["tenant", "admin", "tenants", tid], `/api/v1/tenant/admin/tenants/${tid}`],
    ["POST", ["tenant", "admin", "tenants", tid, "workspaces"], `/api/v1/tenant/admin/tenants/${tid}/workspaces`],
    ["POST", ["tenant", "admin", "tenants", tid, "memberships"], `/api/v1/tenant/admin/tenants/${tid}/memberships`],
    ["PUT", ["tenant", "admin", "tenants", tid, "quotas"], `/api/v1/tenant/admin/tenants/${tid}/quotas`],
    ["POST", ["tenant", "admin", "tenants", tid, "retention-run"], `/api/v1/tenant/admin/tenants/${tid}/retention-run`],
    ["POST", ["tenant", "admin", "tenants", tid, "export-portability"], `/api/v1/tenant/admin/tenants/${tid}/export-portability`],
    ["GET", ["tenant", "admin", "tenants", tid, "portability", bid, "download"], `/api/v1/tenant/admin/tenants/${tid}/portability/${bid}/download`],
    ["GET", ["tenant", "cross-org", "summary"], "/api/v1/tenant/cross-org/summary"],
  ]) {
    const res = resolveAllowedBffRoute(method, segments);
    assert.equal(res.ok, true, `Expected ${method} /${segments.join("/")} allowed`);
    if (res.ok) {
      assert.equal(res.upstreamPath, expectedPath);
    }
  }

  assert.equal(
    isBinaryDownloadRoute(`/api/v1/tenant/admin/tenants/${tid}/portability/${bid}/download`),
    true,
  );
  assert.equal(
    sanitizeAttachmentContentDisposition(`attachment; filename="acme-${bid}.zip"`, "goi.zip"),
    `attachment; filename="acme-${bid}.zip"`,
  );

  for (const [method, segments] of [
    ["DELETE", ["tenant", "admin", "tenants", tid]],
    ["GET", ["tenant", "admin", "tenants", "bad_id", "portability", bid, "download"]],
    ["POST", ["tenant", "cross-org", "summary"]],
  ]) {
    assert.equal(resolveAllowedBffRoute(method, segments).ok, false);
  }
});


test("BFF allowlist exposes read-only mobile compatibility and devices while blocking browser mobile writes", () => {
  assert.deepEqual(resolveAllowedBffRoute("GET", ["mobile", "compatibility"]), {
    ok: true,
    upstreamPath: "/api/v1/mobile/compatibility",
  });
  assert.deepEqual(resolveAllowedBffRoute("GET", ["mobile", "devices"]), {
    ok: true,
    upstreamPath: "/api/v1/mobile/devices",
  });
  assert.equal(
    resolveAllowedBffRoute("POST", ["mobile", "devices", "register"]).ok,
    false,
  );
  assert.equal(
    resolveAllowedBffRoute("POST", ["mobile", "push", "test-dispatch"]).ok,
    false,
  );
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
  assert.equal(getUpstreamTimeoutMsForPath("/api/v1/ai/chat"), 90_000);
  assert.equal(
    getUpstreamTimeoutMsForPath("/api/v1/ai/conversations/aconv_0123456789abcdef/messages"),
    90_000,
  );
  assert.equal(getUpstreamTimeoutMsForPath("/api/v1/ai/insights"), 90_000);
  assert.equal(getUpstreamTimeoutMsForPath("/api/v1/dashboard/summary"), 60_000);
  assert.equal(getUpstreamTimeoutMsForPath("/api/v1/auth/login"), 60_000);
});

test("V5-P3 branch-ops BFF routes and /branch-ops redirect are allowlisted safely", () => {
  assert.equal(sanitizeInternalRedirect("/branch-ops"), "/branch-ops");
  assert.deepEqual(
    resolveAllowedBffRoute("GET", ["branch-ops", "closings"]),
    { ok: true, upstreamPath: "/api/v1/branch-ops/closings" },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["branch-ops", "closings", "preview"]),
    { ok: true, upstreamPath: "/api/v1/branch-ops/closings/preview" },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", [
      "branch-ops",
      "closings",
      "bdc_0123456789abcdef01",
      "review",
    ]),
    {
      ok: true,
      upstreamPath: "/api/v1/branch-ops/closings/bdc_0123456789abcdef01/review",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", [
      "branch-ops",
      "requests",
      "breq_0123456789abcdef01",
      "decide",
    ]),
    {
      ok: true,
      upstreamPath: "/api/v1/branch-ops/requests/breq_0123456789abcdef01/decide",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["branch-ops", "staff"]),
    { ok: true, upstreamPath: "/api/v1/branch-ops/staff" },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("PATCH", ["branch-ops", "staff", "42"]),
    { ok: true, upstreamPath: "/api/v1/branch-ops/staff/42" },
  );
  assert.equal(
    resolveAllowedBffRoute("DELETE", ["branch-ops", "staff", "42"]).ok,
    false,
  );
});

test("V5-P5 health-analytics BFF routes and AI diagnosis 90s timeout are allowlisted safely", () => {
  assert.deepEqual(
    resolveAllowedBffRoute("GET", ["health-analytics", "overview"]),
    { ok: true, upstreamPath: "/api/v1/health-analytics/overview" },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["health-analytics", "ai-diagnosis"]),
    { ok: true, upstreamPath: "/api/v1/health-analytics/ai-diagnosis" },
  );
  assert.equal(
    resolveAllowedBffRoute("POST", ["health-analytics", "overview"]).ok,
    false,
  );
  assert.equal(
    resolveAllowedBffRoute("GET", ["health-analytics", "ai-diagnosis"]).ok,
    false,
  );
  assert.equal(
    getUpstreamTimeoutMsForPath("/api/v1/health-analytics/ai-diagnosis"),
    AI_BFF_UPSTREAM_TIMEOUT_MS,
  );
  assert.equal(
    getUpstreamTimeoutMsForPath("/api/v1/health-analytics/overview"),
    DEFAULT_BFF_UPSTREAM_TIMEOUT_MS,
  );
});

test("Branch manager workspace and internal messaging BFF routes are strictly allowlisted", () => {
  assert.equal(sanitizeInternalRedirect("/messages"), "/messages");
  assert.equal(
    sanitizeInternalRedirect("/messages?conversation=mconv_0123456789abcdef01"),
    "/messages?conversation=mconv_0123456789abcdef01",
  );
  assert.deepEqual(
    resolveAllowedBffRoute("GET", ["branch-ops", "manager-workspace"]),
    { ok: true, upstreamPath: "/api/v1/branch-ops/manager-workspace" },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", [
      "branch-ops",
      "requests",
      "breq_0123456789abcdef01",
      "execution",
    ]),
    {
      ok: true,
      upstreamPath: "/api/v1/branch-ops/requests/breq_0123456789abcdef01/execution",
    },
  );
  assert.deepEqual(resolveAllowedBffRoute("GET", ["messages", "directory"]), {
    ok: true,
    upstreamPath: "/api/v1/messages/directory",
  });
  assert.deepEqual(resolveAllowedBffRoute("GET", ["messages", "conversations"]), {
    ok: true,
    upstreamPath: "/api/v1/messages/conversations",
  });
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["messages", "conversations", "direct"]),
    {
      ok: true,
      upstreamPath: "/api/v1/messages/conversations/direct",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["messages", "conversations", "group"]),
    {
      ok: true,
      upstreamPath: "/api/v1/messages/conversations/group",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["messages", "conversations", "work-thread"]),
    {
      ok: true,
      upstreamPath: "/api/v1/messages/conversations/work-thread",
    },
  );
  assert.equal(
    resolveAllowedBffRoute("POST", ["messages", "conversations"]).ok,
    false,
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", [
      "messages",
      "conversations",
      "mconv_0123456789abcdef01",
      "messages",
    ]),
    {
      ok: true,
      upstreamPath: "/api/v1/messages/conversations/mconv_0123456789abcdef01/messages",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", [
      "messages",
      "conversations",
      "mconv_0123456789abcdef01",
      "ai-assist",
    ]),
    {
      ok: true,
      upstreamPath: "/api/v1/messages/conversations/mconv_0123456789abcdef01/ai-assist",
    },
  );
  assert.equal(
    getUpstreamTimeoutMsForPath(
      "/api/v1/messages/conversations/mconv_0123456789abcdef01/ai-assist",
    ),
    AI_BFF_UPSTREAM_TIMEOUT_MS,
  );
  // Dedicated streaming/binary/multipart handlers are NOT proxied via generic JSON catch-all
  assert.equal(
    resolveAllowedBffRoute("GET", ["messages", "stream"]).ok,
    false,
  );
  assert.equal(
    resolveAllowedBffRoute("POST", ["messages", "attachments"]).ok,
    false,
  );
  // Website Admin & CSKH Staff routes allowlisted; Storefront customer & webhook IPN routes blocked from Retail JSON catch-all
  assert.deepEqual(resolveAllowedBffRoute("GET", ["commerce", "admin", "overview"]), {
    ok: true,
    upstreamPath: "/api/v1/commerce/admin/overview",
  });
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["commerce", "admin", "orders", "cord_abc123", "verify-pickup"]),
    {
      ok: true,
      upstreamPath: "/api/v1/commerce/admin/orders/cord_abc123/verify-pickup",
    },
  );
  assert.deepEqual(resolveAllowedBffRoute("GET", ["commerce", "admin", "bank-transfers"]), {
    ok: true,
    upstreamPath: "/api/v1/commerce/admin/bank-transfers",
  });
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["commerce", "admin", "bank-transfers", "btr_0123456789abcdef0123", "verify"]),
    {
      ok: true,
      upstreamPath: "/api/v1/commerce/admin/bank-transfers/btr_0123456789abcdef0123/verify",
    },
  );
  assert.deepEqual(
    resolveAllowedBffRoute("POST", ["commerce", "admin", "refunds", "cref_0123456789abcdef0123", "confirm-manual-payout"]),
    {
      ok: true,
      upstreamPath: "/api/v1/commerce/admin/refunds/cref_0123456789abcdef0123/confirm-manual-payout",
    },
  );
  assert.deepEqual(resolveAllowedBffRoute("GET", ["cskh", "staff", "tickets"]), {
    ok: true,
    upstreamPath: "/api/v1/cskh/staff/tickets",
  });
  assert.equal(resolveAllowedBffRoute("GET", ["cskh", "staff", "stream"]).ok, false);
  assert.equal(resolveAllowedBffRoute("POST", ["cskh", "staff", "attachments"]).ok, false);
  assert.equal(resolveAllowedBffRoute("GET", ["storefront", "catalog"]).ok, false);
  assert.equal(resolveAllowedBffRoute("GET", ["commerce", "payments", "vnpay", "sandbox", "ipn"]).ok, false);
});
