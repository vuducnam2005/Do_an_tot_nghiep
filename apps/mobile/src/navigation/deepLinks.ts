export type MobileTabKey =
  | "dashboard"
  | "reports"
  | "forecast"
  | "alerts"
  | "decisions"
  | "orders"
  | "support"
  | "assistant"
  | "security";

export interface ParsedMobileDeepLink {
  valid: boolean;
  tab: MobileTabKey;
  targetId: string | null;
  query: Record<string, string>;
  reasonVi: string | null;
}

const ALLOWED_SCHEMES = new Set(["retaildecision", "exp+retail-decision-mobile"]);
const SAFE_ID_RE = /^[A-Za-z0-9_-]{3,48}$/;

export const TAB_REQUIRED_PERMISSION: Record<MobileTabKey, string> = {
  dashboard: "dashboard:view",
  reports: "analytics:view",
  forecast: "forecasting:view",
  alerts: "alerts:view",
  decisions: "decisions:view",
  assistant: "assistant:use",
  orders: "commerce_orders:view",
  support: "cskh:use",
  security: "dashboard:view",
};

export function userCanAccessTab(permissions: readonly string[], tab: MobileTabKey): boolean {
  const req = TAB_REQUIRED_PERMISSION[tab];
  return permissions.includes(req);
}

export function parseMobileDeepLink(
  rawUrl: string,
  userPermissions?: readonly string[],
): ParsedMobileDeepLink {
  const trimmed = rawUrl.trim();
  const schemeSep = trimmed.indexOf("://");
  if (schemeSep <= 0) {
    return {
      valid: false,
      tab: "dashboard",
      targetId: null,
      query: {},
      reasonVi: "Liên kết sâu thiếu giao thức hợp lệ.",
    };
  }

  const scheme = trimmed.slice(0, schemeSep).toLowerCase();
  if (!ALLOWED_SCHEMES.has(scheme)) {
    return {
      valid: false,
      tab: "dashboard",
      targetId: null,
      query: {},
      reasonVi: "Giao thức liên kết không thuộc ứng dụng Retail Decision AI.",
    };
  }

  const rest = trimmed.slice(schemeSep + 3);
  if (rest.includes("..") || rest.includes("\\") || rest.includes("@")) {
    return {
      valid: false,
      tab: "dashboard",
      targetId: null,
      query: {},
      reasonVi: "Đường dẫn liên kết chứa ký tự không an toàn.",
    };
  }

  const [pathPart, queryPart = ""] = rest.split("?", 2);
  const segments = pathPart.split("/").filter(Boolean);
  const route = (segments[0] ?? "dashboard").toLowerCase() as MobileTabKey;

  if (!(route in TAB_REQUIRED_PERMISSION)) {
    return {
      valid: false,
      tab: "dashboard",
      targetId: null,
      query: {},
      reasonVi: "Màn hình đích không tồn tại trong ứng dụng di động.",
    };
  }

  let targetId: string | null = null;
  if (segments.length > 1) {
    if (segments.length > 2 || !SAFE_ID_RE.test(segments[1])) {
      return {
        valid: false,
        tab: "dashboard",
        targetId: null,
        query: {},
        reasonVi: "Mã đối tượng trong liên kết không hợp lệ.",
      };
    }
    targetId = segments[1];
  }

  if (userPermissions && !userCanAccessTab(userPermissions, route)) {
    return {
      valid: false,
      tab: "dashboard",
      targetId: null,
      query: {},
      reasonVi: "Tài khoản hiện tại không có quyền mở màn hình được yêu cầu.",
    };
  }

  const query: Record<string, string> = {};
  if (queryPart) {
    const params = new URLSearchParams(queryPart);
    params.forEach((v, k) => {
      if (/^[A-Za-z0-9_]{1,32}$/.test(k) && v.length <= 64) {
        query[k] = v;
      }
    });
  }

  return {
    valid: true,
    tab: route,
    targetId,
    query,
    reasonVi: null,
  };
}

export function buildMobileDeepLink(tab: MobileTabKey, targetId?: string | null): string {
  if (targetId && SAFE_ID_RE.test(targetId)) {
    return `retaildecision://${tab}/${targetId}`;
  }
  return `retaildecision://${tab}`;
}
