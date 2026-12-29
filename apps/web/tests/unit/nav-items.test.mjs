import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import {
  canUserAccessNavItem,
  EXTENSION_ROUTE_ITEMS,
  getDefaultExpandedNavSections,
  getNavItemByPath,
  NAV_ITEMS,
  NAV_SECTIONS,
} from "../../src/components/layout/nav-items.ts";
import { ALLOWED_INTERNAL_PATHS } from "../../src/lib/auth/redirect.ts";

test("NAV_ITEMS has zero duplicates, fills every menu section, and matches real routes", () => {
  const seen = new Set();
  for (const item of [...NAV_ITEMS, ...EXTENSION_ROUTE_ITEMS]) {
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
    const relSeg = item.href.replace(/^\//, "");
    const directPagePath = path.resolve(
      import.meta.dirname,
      "../../src/app",
      relSeg,
      "page.tsx",
    );
    const protectedGroupPagePath = path.resolve(
      import.meta.dirname,
      "../../src/app/(protected)",
      relSeg,
      "page.tsx",
    );
    assert.equal(
      fs.existsSync(directPagePath) || fs.existsSync(protectedGroupPagePath),
      true,
      `Nav item points to missing Next.js page.tsx: ${directPagePath} (or ${protectedGroupPagePath})`,
    );
  }

  assert.deepEqual(
    NAV_ITEMS.map((item) => item.href),
    [
      "/dashboard",
      "/decisions",
      "/messages",
      "/products",
      "/purchasing",
      "/sales",
      "/orders",
      "/analytics",
      "/forecasting",
      "/advisor",
      "/reports",
      "/assistant",
      "/organization",
      "/settings",
      "/ops",
    ],
  );
  assert.equal(EXTENSION_ROUTE_ITEMS.length, 4);

  const sections = ["dieu_hanh", "kinh_doanh", "phan_tich", "tro_ly", "quan_tri"];
  assert.deepEqual(
    NAV_SECTIONS.map((section) => section.key),
    sections,
  );
  for (const section of NAV_SECTIONS) {
    const count = NAV_ITEMS.filter((item) => item.section === section.key).length;
    assert.ok(count > 0, `Nav section ${section.key} must have at least one item`);
  }

  assert.deepEqual(getDefaultExpandedNavSections("/dashboard"), sections);
  assert.deepEqual(getDefaultExpandedNavSections("/settings"), sections);
  assert.equal(getNavItemByPath("/inventory").href, "/inventory");
  assert.equal(getNavItemByPath("/ops").href, "/ops");
  const messagesNav = getNavItemByPath("/messages");
  assert.equal(messagesNav.href, "/messages");
  assert.equal(messagesNav.section, "dieu_hanh");
  assert.equal(messagesNav.requiredPermission, "messages:use");
  const advisorNav = getNavItemByPath("/advisor");
  assert.equal(advisorNav.href, "/advisor");
  assert.equal(advisorNav.section, "phan_tich");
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

  // RBAC filtering: a report viewer only sees what they may open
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
      "/decisions",
      "/products",
      "/purchasing",
      "/analytics",
      "/forecasting",
      "/advisor",
      "/reports",
      "/settings",
    ],
  );
  const opsNav = NAV_ITEMS.find((i) => i.href === "/ops");
  assert.ok(opsNav);
  assert.equal(canUserAccessNavItem(["ops:view"], opsNav), true);
  assert.equal(canUserAccessNavItem(["audit:view"], opsNav), true);
  assert.equal(canUserAccessNavItem(["jobs:view"], opsNav), false);
  assert.equal(canUserAccessNavItem(["analytics:view"], opsNav), false);

  // A store manager closes the books and sends requests in /ops, and never sees the whole chain in /organization
  const branchMgrPerms = [
    "dashboard:view",
    "analytics:view",
    "forecasting:view",
    "decisions:view",
    "assistant:use",
    "messages:use",
    "messages:manage_groups",
    "sales:view",
    "commerce_orders:view",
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
  assert.equal(bmHrefs.includes("/purchasing"), true);
  assert.equal(bmHrefs.includes("/orders"), true);
  assert.equal(bmHrefs.includes("/advisor"), true);
  assert.equal(bmHrefs.includes("/ops"), true);
  assert.equal(bmHrefs.includes("/organization"), false);
});

test("retired screens send people to the screen that replaced them", async () => {
  const { default: config } = await import("../../next.config.ts");
  const rows = await config.redirects();
  const target = (source) => rows.filter((row) => row.source === source).map((row) => row.destination);
  for (const source of ["/audit", "/jobs", "/sources", "/lakehouse"]) {
    assert.deepEqual(target(source), ["/ops"], source);
  }
  assert.deepEqual(target("/branch-ops"), ["/settings?tab=users", "/ops"]);
  const menu = new Set([...NAV_ITEMS, ...EXTENSION_ROUTE_ITEMS].map((item) => item.href));
  for (const row of rows) {
    assert.equal(row.permanent, false, row.source);
    assert.equal(menu.has(row.destination.split("?")[0]), true, row.destination);
    assert.equal(menu.has(row.source.split("/:")[0]), false, row.source);
  }
});
