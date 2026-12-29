import assert from "node:assert/strict";
import test from "node:test";
import {
  cleanAlertVisibleTextVi,
  formatUnreadBadgeCount,
  getBellAriaLabel,
  mapAlertLifecycleBadgeVariant,
  mapAlertSeverityBadgeVariant,
  mapDeliveryStatusBadgeVariant,
  mapTaskPriorityBadgeVariant,
  mapTaskStatusBadgeVariant,
} from "../../src/components/alerts/alert-helpers.ts";

test("formatUnreadBadgeCount and getBellAriaLabel handle zero, normal, and 99+ counts", () => {
  assert.equal(formatUnreadBadgeCount(0), null);
  assert.equal(formatUnreadBadgeCount(-2), null);
  assert.equal(formatUnreadBadgeCount(null), null);
  assert.equal(formatUnreadBadgeCount(7), "7");
  assert.equal(formatUnreadBadgeCount(99), "99");
  assert.equal(formatUnreadBadgeCount(125), "99+");

  assert.equal(
    getBellAriaLabel(0),
    "Hộp thư thông báo (không có thông báo mới chưa đọc)",
  );
  assert.equal(
    getBellAriaLabel(4),
    "Hộp thư thông báo (4 thông báo chưa đọc)",
  );
});

test("alert, task, and fail-closed delivery badge mappers return consistent UI variants", () => {
  assert.equal(mapAlertSeverityBadgeVariant("CRITICAL"), "danger");
  assert.equal(mapAlertSeverityBadgeVariant("WARNING"), "warning");
  assert.equal(mapAlertSeverityBadgeVariant("INFO"), "default");

  assert.equal(mapAlertLifecycleBadgeVariant("OPEN"), "danger");
  assert.equal(mapAlertLifecycleBadgeVariant("ACKNOWLEDGED"), "warning");
  assert.equal(mapAlertLifecycleBadgeVariant("RESOLVED"), "success");

  assert.equal(mapTaskPriorityBadgeVariant("CRITICAL"), "danger");
  assert.equal(mapTaskPriorityBadgeVariant("HIGH"), "warning");
  assert.equal(mapTaskPriorityBadgeVariant("MEDIUM"), "default");
  assert.equal(mapTaskPriorityBadgeVariant("LOW"), "neutral");

  assert.equal(mapTaskStatusBadgeVariant("OPEN"), "warning");
  assert.equal(mapTaskStatusBadgeVariant("IN_PROGRESS"), "default");
  assert.equal(mapTaskStatusBadgeVariant("RESOLVED"), "success");

  assert.equal(mapDeliveryStatusBadgeVariant("DELIVERED_IN_APP"), "success");
  assert.equal(mapDeliveryStatusBadgeVariant("SENT_SMTP"), "success");
  assert.equal(mapDeliveryStatusBadgeVariant("SKIPPED_NOT_OPTED_IN"), "neutral");
  assert.equal(
    mapDeliveryStatusBadgeVariant("BLOCKED_PROVIDER_DISABLED"),
    "warning",
  );
  assert.equal(
    mapDeliveryStatusBadgeVariant("BLOCKED_NO_DEVICE_TOKEN"),
    "warning",
  );
  assert.equal(mapDeliveryStatusBadgeVariant("FAILED_TRANSPORT"), "danger");
});

test("alert codes are left out of the visible text", () => {
  assert.equal(
    cleanAlertVisibleTextVi(
      "Biến động doanh thu bất thường (aevt_0123456789abcdef0123) · Mã cảnh báo: alrt_9876543210fedcba",
    ),
    "Biến động doanh thu bất thường",
  );
});
