import assert from "node:assert/strict";
import test from "node:test";
import {
  buildCreateTaskHref,
  cleanAlertVisibleTextVi,
  formatUnreadBadgeCount,
  getBellAriaLabel,
  mapAlertLifecycleBadgeVariant,
  mapAlertSeverityBadgeVariant,
  mapDeliveryStatusBadgeVariant,
  mapTaskPriorityBadgeVariant,
  mapTaskStatusBadgeVariant,
  selectActiveDashboardTasks,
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

test("buildCreateTaskHref and selectActiveDashboardTasks format deep links and filter resolved tasks", () => {
  const href = buildCreateTaskHref({
    alertId: "alrt_0123456789abcdef0123",
    title: "Kiểm tra tồn kho gạo",
    sourcePath: "/anomalies?event_id=aevt_0123456789abcdef0123",
    sourceModule: "ANOMALY",
    locationId: "loc_q1",
  });
  assert.match(href, /^\/decisions\?/);
  assert.match(href, /tab=inbox/);
  assert.match(href, /subtab=tasks/);
  assert.match(href, /create=1/);
  assert.match(href, /alert_id=alrt_0123456789abcdef0123/);
  assert.match(href, /location_id=loc_q1/);

  const active = selectActiveDashboardTasks(
    [
      { task_id: "otask_1", status: "OPEN" },
      { task_id: "otask_2", status: "RESOLVED" },
      { task_id: "otask_3", status: "IN_PROGRESS" },
    ],
    2,
  );
  assert.deepEqual(
    active.map((t) => t.task_id),
    ["otask_1", "otask_3"],
  );

  assert.equal(
    cleanAlertVisibleTextVi(
      "Biến động doanh thu bất thường (aevt_0123456789abcdef0123) · Mã cảnh báo: alrt_9876543210fedcba",
    ),
    "Biến động doanh thu bất thường",
  );
});
