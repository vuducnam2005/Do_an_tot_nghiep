export const DEFAULT_AUTHENTICATED_PATH = "/dashboard";

export const ALLOWED_INTERNAL_PATHS: ReadonlySet<string> = new Set([
  "/dashboard",
  "/messages",
  "/advisor",
  "/analytics",
  "/reports",
  "/data-quality",
  "/forecasting",
  "/anomalies",
  "/alerts",
  "/assistant",
  "/knowledge",
  "/decisions",
  "/replenishment",
  "/scenarios",
  "/sales",
  "/orders",
  "/finance",
  "/products",
  "/inventory",
  "/purchasing",
  "/organization",
  "/branch-ops",
  "/sources",
  "/jobs",
  "/lakehouse",
  "/audit",
  "/ops",
  "/website-admin",
  "/account",
  "/settings",
]);

const UNSAFE_CHAR_RE = /[\u0000-\u001f\u007f\\]/;

export function sanitizeInternalRedirect(
  rawNext: string | null | undefined,
  fallback = DEFAULT_AUTHENTICATED_PATH,
): string {
  if (typeof rawNext !== "string") {
    return fallback;
  }

  const trimmed = rawNext.trim();
  if (!trimmed || !trimmed.startsWith("/") || trimmed.startsWith("//")) {
    return fallback;
  }

  if (UNSAFE_CHAR_RE.test(trimmed)) {
    return fallback;
  }

  let decoded: string;
  try {
    decoded = decodeURIComponent(trimmed);
  } catch {
    return fallback;
  }

  if (
    !decoded.startsWith("/") ||
    decoded.startsWith("//") ||
    UNSAFE_CHAR_RE.test(decoded) ||
    decoded.includes("://")
  ) {
    return fallback;
  }

  let parsed: URL;
  try {
    parsed = new URL(trimmed, "http://127.0.0.1");
  } catch {
    return fallback;
  }

  if (parsed.origin !== "http://127.0.0.1") {
    return fallback;
  }

  if (!trimmed.startsWith(parsed.pathname)) {
    return fallback;
  }

  if (!ALLOWED_INTERNAL_PATHS.has(parsed.pathname)) {
    return fallback;
  }

  return `${parsed.pathname}${parsed.search}`;
}
