import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import {
  ACCOUNT_ROUTE_ITEMS,
  canUserAccessNavItem,
  EXTENSION_ROUTE_ITEMS,
  getDefaultExpandedNavSections,
  getNavItemByPath,
  NAV_GROUPS,
  NAV_ITEMS,
  NAV_SECTIONS,
} from "../../src/components/layout/nav-items.ts";
import { ALLOWED_INTERNAL_PATHS } from "../../src/lib/auth/redirect.ts";

test("NAV_ITEMS has zero duplicates, populates all 6 thesis groups, and matches real routes", () => {
  const seen = new Set();
  for (const item of [...NAV_ITEMS, ...EXTENSION_ROUTE_ITEMS, ...ACCOUNT_ROUTE_ITEMS]) {
    assert.equal(
      seen.has(item.href),
      false,
      `Duplicate nav href detected: ${item.href}`,
    );
    seen.add(item.href);
    assert.equal(item.implemented, true, `Nav item must be implemented: ${item.href}`);
    assert.equal(
      ALLOWED_INTERNAL_PATHS.has(item.href),
      true,
      `Nav item missing from ALLOWED_INTERNAL_PATHS: ${item.href}`,
    );
    assert.ok(
      item.pageTitle.length <= 28,
      `Header pageTitle should stay concise (<= 28 chars) to avoid h1 truncation on 1280px/1440px: ${item.href} -> "${item.pageTitle}"`,
    );
    const pagePath = path.resolve(
      import.meta.dirname,
      "../../src/app",
      item.href.replace(/^\//, ""),
      "page.tsx",
    );
    assert.equal(
      fs.existsSync(pagePath),
      true,
      `Nav item points to missing Next.js page.tsx: ${pagePath}`,
    );
  }

  assert.equal(NAV_ITEMS.length, 16);
  assert.equal(EXTENSION_ROUTE_ITEMS.length, 5);
  assert.equal(ACCOUNT_ROUTE_ITEMS.length, 1);
  assert.equal(NAV_GROUPS.length, 6);
  for (const group of NAV_GROUPS) {
    const count = NAV_ITEMS.filter((item) => item.group === group.key).length;
    assert.ok(count > 0, `Nav group ${group.key} must have at least one item`);
  }

  assert.equal(NAV_SECTIONS.length, 6);
  assert.deepEqual(
    NAV_SECTIONS.map((section) => section.key),
    [
      "tong_quan",
      "du_lieu_san_pham",
      "phan_tich_bao_cao",
      "du_bao_quyet_dinh",
      "tro_ly_ai",
      "quan_tri",
    ],
  );
  for (const section of NAV_SECTIONS) {
    const count = NAV_ITEMS.filter((item) => item.section === section.key).length;
    assert.ok(count > 0, `Nav section ${section.key} must have at least one item`);
  }

  assert.deepEqual(getDefaultExpandedNavSections("/dashboard"), [
    "tong_quan",
    "du_lieu_san_pham",
    "phan_tich_bao_cao",
    "du_bao_quyet_dinh",
    "tro_ly_ai",
  ]);
  assert.deepEqual(getDefaultExpandedNavSections("/settings"), [
    "tong_quan",
    "du_lieu_san_pham",
    "phan_tich_bao_cao",
    "du_bao_quyet_dinh",
    "tro_ly_ai",
    "quan_tri",
  ]);
  assert.equal(getNavItemByPath("/inventory").href, "/inventory");
  assert.equal(getNavItemByPath("/ops").href, "/ops");
  assert.equal(getNavItemByPath("/account").href, "/account");
  assert.equal(getNavItemByPath("/account").pageTitle, "Quản lý tài khoản");
  const messagesNav = getNavItemByPath("/messages");
  assert.equal(messagesNav.href, "/messages");
  assert.equal(messagesNav.section, "tong_quan");
  assert.equal(messagesNav.pinToBottom, undefined);
  assert.equal(messagesNav.requiredPermission, "messages:use");
  assert.equal(NAV_ITEMS[1].href, "/messages");
  const advisorNav = getNavItemByPath("/advisor");
  assert.equal(advisorNav.href, "/advisor");
  assert.equal(advisorNav.section, "du_bao_quyet_dinh");
  assert.equal(advisorNav.subItems?.length, 5);
  assert.deepEqual(
    advisorNav.subItems?.map((s) => s.tabKey),
    ["overview", "sales", "inventory", "profit", "actions"],
  );
  assert.equal(
    advisorNav.subItems?.find((s) => s.tabKey === "inventory")?.requiredPermission,
    "inventory:view",
  );
  assert.equal(
    advisorNav.subItems?.find((s) => s.tabKey === "profit")?.requiredPermission,
    "finance:view_cost",
  );

  // RBAC filtering: viewer sees focused subset; admin sees all 13 primary items
  const viewerPerms = [
    "dashboard:view",
    "analytics:view",
    "forecasting:view",
    "decisions:view",
    "products:view",
    "inventory:view",
    "org:view",
  ];
  const viewerItems = NAV_ITEMS.filter((item) =>
    canUserAccessNavItem(viewerPerms, item),
  );
  assert.deepEqual(
    viewerItems.map((i) => i.href),
    [
      "/dashboard",
      "/products",
      "/analytics",
      "/reports",
      "/advisor",
      "/forecasting",
      "/decisions",
      "/settings",
    ],
  );
  const opsNav = NAV_ITEMS.find((i) => i.href === "/ops");
  assert.ok(opsNav);
  assert.equal(canUserAccessNavItem(["jobs:view"], opsNav), true);
  assert.equal(canUserAccessNavItem(["analytics:view"], opsNav), false);

  // V5-P3 branch_manager sees /branch-ops and /messages and NEVER sees /organization, /ops, /audit
  const branchMgrPerms = [
    "dashboard:view",
    "analytics:view",
    "forecasting:view",
    "decisions:view",
    "assistant:use",
    "messages:use",
    "messages:manage_groups",
    "sales:view",
    "products:view",
    "inventory:view",
    "data_quality:view",
    "branch_closing:submit",
    "branch_requests:create",
    "branch_users:manage_own",
  ];
  const bmHrefs = NAV_ITEMS.filter((item) =>
    canUserAccessNavItem(branchMgrPerms, item),
  ).map((i) => i.href);
  assert.equal(bmHrefs.includes("/messages"), true);
  assert.equal(bmHrefs.includes("/advisor"), true);
  assert.equal(bmHrefs.includes("/branch-ops"), true);
  assert.equal(bmHrefs.includes("/organization"), false);
  assert.equal(bmHrefs.includes("/ops"), false);
  assert.equal(bmHrefs.includes("/audit"), false);
});
