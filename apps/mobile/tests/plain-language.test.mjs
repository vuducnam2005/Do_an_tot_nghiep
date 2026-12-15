import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const BANNED_UI_PATTERNS = [
  /\bdemo\b/i,
  /giả lập/i,
  /dữ liệu mẫu/i,
  /\bsynthetic\b/i,
  /\bmock\b/i,
  /\bDuckDB\b/,
  /\bParquet\b/,
  /\bPostgreSQL\b/,
  /\bBronze\b/,
  /\bSilver\b/,
  /\bGold\b/,
  /\bHoldout\b/i,
  /\bWAPE\b/,
  /\bMAE\b/,
  /\bRMSE\b/,
  /\bFastAPI\b/,
  /\bBackend\b/,
];

const UI_FILES = [
  "App.tsx",
  "src/screens/LoginScreen.tsx",
  "src/screens/DashboardScreen.tsx",
  "src/screens/ReportsScreen.tsx",
  "src/screens/ForecastScreen.tsx",
  "src/screens/AlertsScreen.tsx",
  "src/screens/DecisionsScreen.tsx",
  "src/screens/OrdersFulfillmentScreen.tsx",
  "src/screens/SupportInboxScreen.tsx",
  "src/screens/AssistantScreen.tsx",
  "src/screens/DeviceSecurityScreen.tsx",
  "src/utils/plainLanguage.ts",
];

test("Mobile UI copy contains zero banned demo or technical jargon", () => {
  const root = path.resolve(import.meta.dirname, "..");
  for (const rel of UI_FILES) {
    const content = fs.readFileSync(path.join(root, rel), "utf-8");
    // Strip code comments and check user-facing string literals in JSX/TS
    const stringLiterals = [...content.matchAll(/"([^"\n]{2,200})"/g)].map((m) => m[1]);
    for (const lit of stringLiterals) {
      if (
        lit.startsWith("./") ||
        lit.startsWith("../") ||
        lit.startsWith("/api/") ||
        lit.startsWith("http") ||
        lit.startsWith("retaildecision://") ||
        lit.includes("_")
      ) {
        continue;
      }
      for (const re of BANNED_UI_PATTERNS) {
        assert.equal(
          re.test(lit),
          false,
          `Found banned UI wording ${re} in ${rel}: "${lit}"`,
        );
      }
    }
  }
});
