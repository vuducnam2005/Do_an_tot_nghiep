import assert from "node:assert/strict";
import test from "node:test";
import {
  generateTemporaryPassword,
  getRoleBadgeVariant,
  getRoleDescription,
  getRoleLabel,
  getRoleScopeSummary,
  isBranchScopedRole,
  USER_ROLE_OPTIONS,
  userHasPermission,
} from "../../src/components/settings/user-role-helpers.ts";

test("role labels and descriptions use plain Vietnamese without technical terms", () => {
  const banned = /(API|Backend|PostgreSQL|Argon2|endpoint|JSON|demo|mock|token)/i;
  assert.equal(isBranchScopedRole("branch_manager"), true);
  assert.equal(isBranchScopedRole("branch_staff"), true);
  assert.equal(isBranchScopedRole("admin"), false);
  for (const item of USER_ROLE_OPTIONS) {
    assert.ok(getRoleLabel(item.value).length > 0);
    assert.ok(getRoleDescription(item.value).length > 0);
    assert.ok(getRoleScopeSummary(item.value).length > 0);
    assert.ok(["default", "teal", "warning", "neutral"].includes(getRoleBadgeVariant(item.value)));
    assert.doesNotMatch(getRoleLabel(item.value), banned);
    assert.doesNotMatch(getRoleDescription(item.value), banned);
  }
});

test("userHasPermission checks explicit permission array first", () => {
  assert.equal(
    userHasPermission({ is_admin: true, permissions: ["dashboard:view", "users:manage"] }, "users:manage"),
    true,
  );
  assert.equal(
    userHasPermission({ is_admin: false, permissions: ["dashboard:view", "sales:import"] }, "sales:import"),
    true,
  );
  assert.equal(
    userHasPermission({ is_admin: false, permissions: ["dashboard:view"] }, "users:manage"),
    false,
  );
  assert.equal(userHasPermission(null, "dashboard:view"), false);
});

test("generateTemporaryPassword emits strong random >=12 char passwords with mixed classes", () => {
  const p1 = generateTemporaryPassword(14);
  const p2 = generateTemporaryPassword(14);
  assert.equal(p1.length, 14);
  assert.notEqual(p1, p2);
  assert.match(p1, /[A-Z]/);
  assert.match(p1, /[a-z]/);
  assert.match(p1, /[0-9]/);
  assert.match(p1, /[^A-Za-z0-9]/);
});
