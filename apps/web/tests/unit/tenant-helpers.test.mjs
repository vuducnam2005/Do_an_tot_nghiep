import assert from "node:assert/strict";
import test from "node:test";
import {
  computeQuotaUtilizationPercent,
  getQuotaBarSeverity,
  mapIsolationModeLabel,
  mapTenantRoleLabel,
  mapTenantStatusLabel,
  mapTenantTierLabel,
  mapWorkspaceTypeLabel,
} from "../../src/components/organization/tenant-helpers.ts";

test("tenant labels map cleanly to Vietnamese business copy without jargon", () => {
  assert.equal(mapTenantTierLabel("PRO"), "Mở rộng nhiều đơn vị");
  assert.equal(mapTenantStatusLabel("SUSPENDED"), "Đang tạm khóa");
  assert.equal(mapTenantRoleLabel("TENANT_OWNER"), "Chủ sở hữu tổ chức");
  assert.equal(mapWorkspaceTypeLabel("SANDBOX"), "Thử nghiệm tách biệt");
  assert.match(
    mapIsolationModeLabel("SHARED_SCHEMA_TENANT_SCOPED"),
    /Tách phạm vi/,
  );
});

test("quota utilization calculation clamps safely between 0 and 100 and derives severity", () => {
  assert.equal(computeQuotaUtilizationPercent(0, 10), 0);
  assert.equal(computeQuotaUtilizationPercent(4, 5), 80);
  assert.equal(computeQuotaUtilizationPercent(15, 10), 100);
  assert.equal(computeQuotaUtilizationPercent(1, 0), 0);

  assert.equal(getQuotaBarSeverity(3, 10), "normal");
  assert.equal(getQuotaBarSeverity(8, 10), "warning");
  assert.equal(getQuotaBarSeverity(10, 10), "critical");
});
