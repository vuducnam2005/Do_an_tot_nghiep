import assert from "node:assert/strict";
import test from "node:test";
import {
  computeUsageEstimateTotalVnd,
  formatVndCurrencyVi,
  mapBillingProviderLabel,
  mapDomainStatusBadge,
  mapInvoiceStatusBadge,
  mapPlanCodeLabel,
  mapSlaStatusBadge,
} from "../../src/components/organization/saas-helpers.ts";
import {
  isBinaryDownloadRoute,
  resolveAllowedBffRoute,
  sanitizeAttachmentContentDisposition,
} from "../../src/lib/auth/bff.ts";

test("SAAS-70 helpers format VND currency and map business labels cleanly", () => {
  assert.match(formatVndCurrencyVi(1490000), /1\.490\.000\s*₫/);
  assert.equal(mapPlanCodeLabel("STANDARD_LOCAL"), "Tiêu chuẩn nội bộ");
  assert.equal(mapPlanCodeLabel("PRO"), "Chuyên nghiệp");
  assert.equal(
    mapInvoiceStatusBadge("PAID_PROVIDER_VERIFIED").variant,
    "success",
  );
  assert.equal(
    mapInvoiceStatusBadge("ISSUED_AWAITING_PROVIDER").variant,
    "warning",
  );
  assert.match(
    mapBillingProviderLabel("UNCONFIGURED"),
    /Chưa kết nối cổng thanh toán/,
  );
  assert.equal(mapDomainStatusBadge("PENDING_DNS_TXT").variant, "warning");
  assert.equal(mapSlaStatusBadge("MEETS_TARGET").variant, "success");

  const est = computeUsageEstimateTotalVnd(
    { monthly_price_vnd: 1490000, yearly_price_vnd: 14900000 },
    "MONTHLY",
    [
      {
        metric_code: "WORKSPACES",
        metric_label_vi: "Không gian",
        unit_label_vi: "không gian",
        included_units: 10,
        observed_units: 11,
        billable_extra_units: 1,
        unit_price_vnd: 150000,
        amount_vnd: 150000,
        metering_source_note_vi: "Thực tế",
      },
    ],
  );
  assert.deepEqual(est, {
    baseVnd: 1490000,
    usageVnd: 150000,
    totalVnd: 1640000,
  });
});

test("SAAS-70 BFF allowlists authenticated SaaS endpoints and blocks billing webhook callback route", () => {
  assert.equal(resolveAllowedBffRoute("GET", ["saas", "plans"]).ok, true);
  assert.equal(resolveAllowedBffRoute("GET", ["saas", "capabilities"]).ok, true);
  assert.equal(resolveAllowedBffRoute("GET", ["saas", "workspace"]).ok, true);
  assert.equal(resolveAllowedBffRoute("PUT", ["saas", "subscription"]).ok, true);
  assert.equal(
    resolveAllowedBffRoute("POST", ["saas", "usage", "meter-invoice"]).ok,
    true,
  );
  assert.equal(
    resolveAllowedBffRoute("PUT", ["saas", "billing-provider"]).ok,
    true,
  );
  assert.equal(resolveAllowedBffRoute("PUT", ["saas", "branding"]).ok, true);
  assert.equal(
    resolveAllowedBffRoute("POST", ["saas", "branding", "verify-domain-policy"])
      .ok,
    true,
  );
  assert.equal(
    resolveAllowedBffRoute("GET", ["saas", "invoices", "inv_0123abcd4567", "export"])
      .ok,
    true,
  );

  // External signed payment callbacks MUST NOT pass through browser BFF!
  const blockedWebhook = resolveAllowedBffRoute("POST", [
    "billing",
    "webhooks",
    "ten_0123abcd",
    "VNPAY_SIGNED",
  ]);
  assert.equal(blockedWebhook.ok, false);
  assert.equal(blockedWebhook.status, 404);

  assert.equal(
    isBinaryDownloadRoute("/api/v1/saas/invoices/inv_0123abcd4567/export"),
    true,
  );
  assert.equal(
    sanitizeAttachmentContentDisposition('attachment; filename="INV-202611-0001.json"'),
    'attachment; filename="INV-202611-0001.json"',
  );
});
