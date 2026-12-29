import assert from "node:assert/strict";
import test from "node:test";
import {
  buildAlertPulseSignature,
  evaluateAlertPulseTransition,
} from "../../src/components/alerts/alert-pulse.ts";
import { resolveAllowedBffRoute } from "../../src/lib/auth/bff.ts";
import { resolveSafeStorefrontOrigin } from "../../src/components/website-admin/storefront-url.ts";

test("alert pulse triggers only on newly arrived unread CRITICAL/WARNING alerts and never restarts on same signature", () => {
  const critSnapshot = {
    unreadCount: 2,
    unreadCriticalCount: 1,
    unreadWarningCount: 1,
    activeOpenCount: 2,
    highestUnreadSeverity: "CRITICAL",
    latestUnreadAlertId: "alrt_1111222233334444",
    latestUnreadAlertAt: "2026-12-16T08:00:00Z",
  };

  // First arrival -> triggers critical pulse
  const first = evaluateAlertPulseTransition(null, critSnapshot);
  assert.equal(first.shouldTrigger, true);
  assert.equal(first.pulseLevel, "critical");
  assert.ok(first.signature);

  // Re-render / page navigation with same signature -> MUST NOT re-trigger
  const rerender = evaluateAlertPulseTransition(first.nextSeenSignature, critSnapshot);
  assert.equal(rerender.shouldTrigger, false);
  assert.equal(rerender.pulseLevel, "none");
  assert.equal(rerender.nextSeenSignature, first.nextSeenSignature);

  // New warning alert becomes highest after critical read -> triggers warning pulse
  const warnSnapshot = {
    unreadCount: 1,
    unreadCriticalCount: 0,
    unreadWarningCount: 1,
    activeOpenCount: 2,
    highestUnreadSeverity: "WARNING",
    latestUnreadAlertId: "alrt_5555666677778888",
    latestUnreadAlertAt: "2026-12-16T08:05:00Z",
  };
  const second = evaluateAlertPulseTransition(first.nextSeenSignature, warnSnapshot);
  assert.equal(second.shouldTrigger, true);
  assert.equal(second.pulseLevel, "warning");

  // Once all unread alerts are read or acknowledged -> stops immediately and resets signature
  const readAllSnapshot = {
    unreadCount: 0,
    unreadCriticalCount: 0,
    unreadWarningCount: 0,
    activeOpenCount: 2,
    highestUnreadSeverity: null,
    latestUnreadAlertId: null,
    latestUnreadAlertAt: null,
  };
  const stopped = evaluateAlertPulseTransition(second.nextSeenSignature, readAllSnapshot);
  assert.equal(stopped.shouldTrigger, false);
  assert.equal(stopped.pulseLevel, "none");
  assert.equal(stopped.signature, null);
  assert.equal(stopped.nextSeenSignature, null);
});

test("INFO-only alerts never trigger red alert pulse", () => {
  const infoSnapshot = {
    unreadCount: 3,
    unreadCriticalCount: 0,
    unreadWarningCount: 0,
    activeOpenCount: 3,
    highestUnreadSeverity: "INFO",
    latestUnreadAlertId: "alrt_aaaabbbbccccdddd",
    latestUnreadAlertAt: "2026-12-16T08:10:00Z",
  };
  assert.equal(buildAlertPulseSignature(infoSnapshot), null);
  const res = evaluateAlertPulseTransition(null, infoSnapshot);
  assert.equal(res.shouldTrigger, false);
  assert.equal(res.pulseLevel, "none");
});

test("web BFF allowlist permits GET alerts/navigation-summary and blocks mutations", () => {
  const getCheck = resolveAllowedBffRoute("GET", ["alerts", "navigation-summary"]);
  assert.equal(getCheck.ok, true);
  if (getCheck.ok) {
    assert.equal(getCheck.upstreamPath, "/api/v1/alerts/navigation-summary");
  }
  const postCheck = resolveAllowedBffRoute("POST", ["alerts", "navigation-summary"]);
  assert.equal(postCheck.ok, false);
});

test("resolveSafeStorefrontOrigin extracts first valid HTTP(S) origin from comma-separated allowlist", () => {
  assert.equal(
    resolveSafeStorefrontOrigin(
      "https://shop.ducnamdev.site,https://lite-controls-hip-decisions.trycloudflare.com,http://127.0.0.1:13200",
    ),
    "https://shop.ducnamdev.site",
  );
  assert.equal(
    resolveSafeStorefrontOrigin("  'https://shop.ducnamdev.site/' , http://localhost:3100 "),
    "https://shop.ducnamdev.site",
  );
  assert.equal(resolveSafeStorefrontOrigin("javascript:alert(1)"), null);
  assert.equal(resolveSafeStorefrontOrigin(""), null);
  assert.equal(resolveSafeStorefrontOrigin(null), null);
});
