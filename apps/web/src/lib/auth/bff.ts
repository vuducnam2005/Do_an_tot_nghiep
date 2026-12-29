export const SESSION_COOKIE_NAME = "retail_decision_session";
export const HOST_SESSION_COOKIE_NAME = "__Host-retail_decision_session";
export const MFA_CHALLENGE_COOKIE_NAME = "retail_decision_mfa_challenge";
export const HOST_MFA_CHALLENGE_COOKIE_NAME = "__Host-retail_decision_mfa_challenge";

export function resolveSessionCookieName(options?: {
  requestOrigin?: string;
  env?: NodeJS.ProcessEnv;
}): string {
  return shouldUseSecureCookie(options) ? HOST_SESSION_COOKIE_NAME : SESSION_COOKIE_NAME;
}

export function resolveMfaChallengeCookieName(options?: {
  requestOrigin?: string;
  env?: NodeJS.ProcessEnv;
}): string {
  return shouldUseSecureCookie(options)
    ? HOST_MFA_CHALLENGE_COOKIE_NAME
    : MFA_CHALLENGE_COOKIE_NAME;
}

export function readSessionTokenFromCookies(cookieStore: {
  get(name: string): { value: string } | undefined;
}): string | undefined {
  return (
    cookieStore.get(HOST_SESSION_COOKIE_NAME)?.value ??
    cookieStore.get(SESSION_COOKIE_NAME)?.value
  );
}

export function readMfaChallengeFromCookies(cookieStore: {
  get(name: string): { value: string } | undefined;
}): string | undefined {
  return (
    cookieStore.get(HOST_MFA_CHALLENGE_COOKIE_NAME)?.value ??
    cookieStore.get(MFA_CHALLENGE_COOKIE_NAME)?.value
  );
}
export const MAX_BFF_JSON_BODY_BYTES = 65_536;
export const MAX_SALES_PREVIEW_BODY_BYTES = 3_000_000;
export const DEFAULT_BFF_UPSTREAM_TIMEOUT_MS = 60_000;
export const AI_BFF_UPSTREAM_TIMEOUT_MS = 90_000;

const DEFAULT_INTERNAL_API_BASE_URL = "http://127.0.0.1:8000";
const DEFAULT_ALLOWED_ORIGINS = [
  "http://127.0.0.1:3000",
  "http://localhost:3000",
] as const;

const ALLOWED_UPSTREAM_ROUTES: Readonly<Record<string, readonly string[]>> = {
  "auth/login": ["POST"],
  "payments/vnpay/status": ["GET"],
  "payments/vnpay/attempts": ["POST"],
  "auth/public-options": ["GET"],
  "auth/register": ["POST"],
  "auth/recovery/request": ["POST"],
  "auth/recovery/confirm": ["POST"],
  "auth/me": ["GET"],
  "auth/logout": ["POST"],
  "auth/change-password": ["POST"],
  "auth/users": ["GET", "POST"],
  "identity/me/workspace": ["GET"],
  "identity/me/profile": ["PATCH"],
  "identity/mfa/enroll/start": ["POST"],
  "identity/mfa/enroll/confirm": ["POST"],
  "identity/mfa/disable": ["POST"],
  "identity/mfa/verify-login": ["POST"],
  "identity/admin/workspace": ["GET"],
  "dashboard/data-status": ["GET"],
  "dashboard/data-status/refresh": ["POST"],
  "dashboard/live-today": ["GET"],
  "dashboard/profit-overview": ["GET"],
  "health-analytics/overview": ["GET"],
  "advisor/overview": ["GET"],
  "advisor/sales-trend": ["GET"],
  "advisor/inventory-expiry": ["GET"],
  "advisor/actions": ["GET"],
  "advisor/actions/handoff": ["POST"],
  "reports/export.xlsx": ["GET"],
  "reports/workspace": ["GET"],
  "ai/conversations": ["GET"],
  "forecast/scoped/latest": ["GET"],
  "forecast/scoped/choices": ["GET"],
  "forecast/scoped/evaluation": ["GET"],
  "forecast/scoped/train": ["POST"],
  "forecast/registry": ["GET"],
  "forecast/registry/compare": ["GET"],
  "forecast/registry/rollback": ["POST"],
  "forecast/registry/retrain-schedules": ["POST"],
  "forecast/historical": ["GET"],
  "forecast/monitoring": ["GET"],
  "forecast/monitoring/policy": ["PUT"],
  "forecast/research/workspace": ["GET"],
  "forecast/research/run": ["POST"],
  "alerts/inbox/summary": ["GET"],
  "alerts/navigation-summary": ["GET"],
  "alerts/workspace": ["GET"],
  "alerts/evaluate": ["POST"],
  "alerts/inbox/read-all": ["POST"],
  "alerts/tasks": ["POST"],
  "alerts/channels/preferences": ["PUT"],
  "alerts/channels/test-dispatch": ["POST"],
  "decisions/workspace": ["GET"],
  "decisions/proposals": ["POST"],
  "decisions/policy-board": ["GET"],
  "decisions/policy-board/evidence": ["GET"],
  "decisions/policy-board/pipeline": ["GET"],
  "decisions/policy-board/approve": ["POST"],
  "decisions/policy-board/submit": ["POST"],
  "decisions/policy-board/revert-price": ["POST"],
  "decisions/policy-board/optimize-batch": ["POST"],
  "decisions/policy-board/execute-batch": ["POST"],
  "decisions/policy-board/auto-outcomes": ["GET"],
  "replenishment/workspace": ["GET"],
  "replenishment/preview": ["POST"],
  "replenishment/plans": ["GET", "POST"],
  "scenarios/workspace": ["GET"],
  "scenarios/overview-selection": ["GET", "PUT"],
  "scenarios/preview": ["POST"],
  scenarios: ["POST"],
  "scenarios/compare": ["POST"],
  "scenarios/explain": ["POST"],
  "simulation/workspace": ["GET"],
  "simulation/monte-carlo/preview": ["POST"],
  "simulation/optimization/preview": ["POST"],
  "simulation/studies": ["POST"],
  "simulation/comparisons": ["POST"],
  "simulation/explain": ["POST"],
  "sales/orders": ["GET"],
  "sales/operational-workspace": ["GET"],
  "sales/operational-orders/quote": ["POST"],
  "sales/operational-orders": ["GET", "POST"],
  "sales/imports": ["GET"],
  "sales/imports/inspect": ["POST"],
  "sales/imports/mapping-profiles": ["GET", "POST"],
  "sales/imports/suggest-mapping": ["POST"],
  "sales/imports/preview": ["POST"],
  "sales/imports/batch-commit": ["POST"],
  "products": ["GET", "POST"],
  "products/export.csv": ["GET"],
  "products/export.xlsx": ["GET"],
  "products/categories": ["GET", "POST"],
  "products/price-lists": ["GET", "POST"],
  "products/preview": ["POST"],
  "inventory/export.xlsx": ["GET"],
  "inventory/workspace": ["GET"],
  "inventory/balances": ["GET"],
  "inventory/movements": ["GET"],
  "inventory/cutover": ["GET"],
  "inventory/cutover/stage": ["POST"],
  "inventory/reconcile": ["GET"],
  "inventory/stocktakes": ["GET", "POST"],
  "inventory/transfers": ["GET", "POST"],
  "inventory/transfers/quick-execute": ["POST"],
  "inventory/documents": ["GET", "POST"],
  "inventory/lots": ["GET", "POST"],
  "purchasing/workspace": ["GET"],
  "purchasing/suppliers": ["GET", "POST"],
  "purchasing/terms": ["GET", "POST"],
  "purchasing/orders": ["GET", "POST"],
  "purchasing/receipts": ["GET"],
  "purchasing/quick-receipts": ["POST"],
  "purchasing/disbursements": ["GET"],
  "purchasing/cashflow-summary": ["GET"],
  "purchasing/vendor-returns": ["GET"],
  "purchasing/cost-snapshots": ["GET"],
  "finance/profitability": ["GET"],
  "finance/cost-coverage": ["GET"],
  "finance/cost-declarations": ["GET", "POST"],
  "finance/cost-declarations/template.xlsx": ["GET"],
  "finance/cost-declarations/file-preview": ["POST"],
  "finance/cost-declarations/batch": ["POST"],
  "finance/returnable-sales": ["GET"],
  "finance/returns/quote": ["POST"],
  "finance/returns": ["GET", "POST"],
  "org/network": ["GET"],
  "org/locations": ["GET", "POST"],
  "branch-ops/closings": ["GET", "POST"],
  "branch-ops/closings/preview": ["POST"],
  "branch-ops/requests": ["GET", "POST"],
  "branch-ops/staff": ["GET", "POST"],
  "messages/directives": ["GET", "POST"],
  "messages/directory": ["GET"],
  "messages/presence/heartbeat": ["POST"],
  "messages/conversations": ["GET"],
  "messages/conversations/direct": ["POST"],
  "messages/conversations/group": ["POST"],
  "messages/conversations/work-thread": ["POST"],
  jobs: ["POST"],
  "ops/key-data": ["GET"],
  "ops/stock-reconciliation": ["GET"],
  "commerce/admin/overview": ["GET"],
  "commerce/admin/products": ["GET"],
  "commerce/admin/products/bulk-action": ["POST"],
  "commerce/admin/promotions": ["GET", "POST"],
  "commerce/admin/promotions/preview": ["POST"],
  "commerce/admin/vouchers": ["GET", "POST"],
  "commerce/admin/vouchers/icon-upload": ["POST"],
  "commerce/admin/recommendations/rules": ["GET", "POST"],
  "commerce/admin/recommendations/preview": ["GET"],
  "commerce/admin/demand-signals": ["GET"],
  "commerce/admin/expiry-markdowns": ["GET"],
  "commerce/admin/expiry-markdowns/propose": ["POST"],
  "commerce/admin/customers": ["GET"],
  "commerce/admin/customers/analytics": ["GET"],
  "commerce/admin/customers/export.csv": ["GET"],
  "commerce/admin/media-audit": ["GET"],
  "commerce/admin/stores": ["GET"],
  "commerce/admin/maps/status": ["GET"],
  "commerce/admin/shipping-policy": ["GET", "PUT"],
  "commerce/admin/shipping-policy/simulate": ["POST"],
  "commerce/admin/cms/versions": ["GET"],
  "commerce/admin/cms/drafts": ["POST"],
  "commerce/admin/orders": ["GET"],
  "commerce/admin/orders/fulfillment-summary": ["GET"],
  "commerce/admin/bank-transfers": ["GET"],
  "commerce/admin/payments": ["GET"],
  "commerce/admin/reconciliation-exceptions": ["GET"],
  "commerce/admin/money-decisions": ["GET"],
  "commerce/admin/returns": ["GET"],
  "commerce/admin/refunds": ["GET"],
  "commerce/admin/reviews": ["GET"],
  "commerce/admin/service-reviews": ["GET"],
  "commerce/admin/analytics/funnel": ["GET"],
  "cskh/staff/tickets": ["GET"],
};

const ALLOWED_DYNAMIC_UPSTREAM_ROUTES: readonly {
  pattern: RegExp;
  methods: readonly string[];
}[] = [
  {
    pattern: /^payments\/vnpay\/attempts\/vpa_[0-9a-f]{20}$/,
    methods: ["GET"],
  },
  {
    pattern: /^commerce\/admin\/products\/[A-Za-z0-9._:-]{1,128}$/,
    methods: ["DELETE"],
  },
  {
    pattern: /^commerce\/admin\/products\/[A-Za-z0-9._:-]{1,128}\/core$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^commerce\/admin\/products\/[A-Za-z0-9._:-]{1,128}\/history$/,
    methods: ["GET"],
  },
  {
    pattern: /^commerce\/admin\/products\/[A-Za-z0-9._:-]{1,128}\/profile$/,
    methods: ["PUT"],
  },
  {
    pattern: /^commerce\/admin\/promotions\/[A-Za-z0-9._:-]{1,128}$/,
    methods: ["PATCH", "DELETE"],
  },
  {
    pattern: /^commerce\/admin\/promotions\/[A-Za-z0-9._:-]{1,128}\/status$/,
    methods: ["POST"],
  },
  {
    pattern: /^commerce\/admin\/vouchers\/[A-Za-z0-9._:-]{1,128}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^commerce\/admin\/vouchers\/[A-Za-z0-9._:-]{1,128}\/status$/,
    methods: ["POST"],
  },
  {
    pattern: /^commerce\/admin\/recommendations\/rules\/[A-Za-z0-9._:-]{1,128}$/,
    methods: ["PATCH", "DELETE"],
  },
  {
    pattern: /^commerce\/admin\/expiry-markdowns\/[A-Za-z0-9._:-]{4,64}\/(?:approve|end)$/,
    methods: ["POST"],
  },
  {
    pattern: /^commerce\/admin\/customers\/[A-Za-z0-9._:-]{1,128}$/,
    methods: ["GET"],
  },
  {
    pattern: /^commerce\/admin\/customers\/[A-Za-z0-9._:-]{1,128}\/status$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^commerce\/admin\/products\/[A-Za-z0-9._:-]{1,128}\/media\/reorder$/,
    methods: ["PUT"],
  },
  {
    pattern: /^commerce\/admin\/products\/[A-Za-z0-9._:-]{1,128}\/media\/cmed_[0-9a-f]{16,24}$/,
    methods: ["PATCH", "DELETE"],
  },
  {
    pattern: /^commerce\/admin\/stores\/[A-Za-z0-9._:-]{1,128}\/config$/,
    methods: ["PUT"],
  },
  {
    pattern: /^commerce\/admin\/stores\/[A-Za-z0-9._:-]{1,128}\/location-geo$/,
    methods: ["PUT"],
  },
  {
    pattern: /^commerce\/admin\/stores\/[A-Za-z0-9._:-]{1,128}\/verify-geo$/,
    methods: ["POST"],
  },
  {
    pattern: /^commerce\/admin\/stores\/[A-Za-z0-9._:-]{1,128}\/listings$/,
    methods: ["GET"],
  },
  {
    pattern: /^commerce\/admin\/stores\/[A-Za-z0-9._:-]{1,128}\/listings\/[A-Za-z0-9._:-]{1,128}$/,
    methods: ["PUT"],
  },
  {
    pattern: /^commerce\/admin\/cms\/versions\/cms_[0-9a-f]{16,24}\/(?:publish|rollback)$/,
    methods: ["POST"],
  },
  {
    pattern: /^commerce\/admin\/orders\/[A-Za-z0-9._:-]{1,128}$/,
    methods: ["GET"],
  },
  {
    pattern: /^commerce\/admin\/orders\/[A-Za-z0-9._:-]{1,128}\/(?:fulfillment|verify-pickup|refunds|money-decision)$/,
    methods: ["POST"],
  },
  {
    pattern: /^commerce\/admin\/payments\/cpay_[0-9a-f]{16,24}\/querydr$/,
    methods: ["POST"],
  },
  {
    pattern: /^commerce\/admin\/bank-transfers\/btr_[0-9a-f]{16,24}\/verify$/,
    methods: ["POST"],
  },
  {
    pattern: /^commerce\/admin\/refunds\/cref_[0-9a-f]{16,24}\/(?:confirm-manual-payout|send|check|reconcile)$/,
    methods: ["POST"],
  },
  {
    pattern: /^commerce\/admin\/reconciliation-exceptions\/rexc_[0-9a-f]{16,24}\/resolve$/,
    methods: ["POST"],
  },
  {
    pattern: /^commerce\/admin\/returns\/cret_[0-9a-f]{16,24}\/qc$/,
    methods: ["POST"],
  },
  {
    pattern: /^commerce\/admin\/reviews\/crev_[0-9a-f]{16,24}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^commerce\/admin\/service-reviews\/osrv_[0-9a-f]{16,24}\/reply$/,
    methods: ["POST"],
  },
  {
    pattern: /^cskh\/staff\/tickets\/[A-Za-z0-9._:-]{4,64}$/,
    methods: ["GET"],
  },
  {
    pattern: /^cskh\/staff\/tickets\/[A-Za-z0-9._:-]{4,64}\/(?:messages|assign|ai-suggest)$/,
    methods: ["POST"],
  },
  {
    pattern: /^cskh\/staff\/tickets\/[A-Za-z0-9._:-]{4,64}\/status$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^sales\/orders\/ord_[0-9a-f]{16,24}$/,
    methods: ["GET"],
  },
  {
    pattern: /^sales\/operational-orders\/opso_[0-9a-f]{16,24}$/,
    methods: ["GET", "PATCH"],
  },
  {
    pattern: /^sales\/operational-orders\/opso_[0-9a-f]{16,24}\/(?:confirm|cancel|publish)$/,
    methods: ["POST"],
  },
  {
    pattern: /^sales\/operational-orders\/opso_[0-9a-f]{16,24}\/collections(?:\/opsc_[0-9a-f]{16}\/reverse)?$/,
    methods: ["POST"],
  },
  {
    pattern: /^sales\/operational-orders\/opso_[0-9a-f]{16,24}\/receipt$/,
    methods: ["GET"],
  },
  {
    pattern: /^sales\/imports\/imp_[0-9a-f]{16,24}$/,
    methods: ["GET"],
  },
  {
    pattern: /^sales\/imports\/imp_[0-9a-f]{16,24}\/errors$/,
    methods: ["GET"],
  },
  {
    pattern: /^sales\/imports\/imp_[0-9a-f]{16,24}\/errors\.csv$/,
    methods: ["GET"],
  },
  {
    pattern: /^sales\/imports\/imp_[0-9a-f]{16,24}\/commit$/,
    methods: ["POST"],
  },
  {
    pattern: /^sales\/imports\/imp_[0-9a-f]{16,24}\/retry$/,
    methods: ["POST"],
  },
  {
    pattern: /^products\/preview\/pip_[0-9a-f]{16,24}\/commit$/,
    methods: ["POST"],
  },
  {
    pattern: /^products\/preview\/pip_[0-9a-f]{16,24}\/errors$/,
    methods: ["GET"],
  },
  {
    pattern: /^products\/categories\/cat_[0-9a-f]{16,20}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^products\/price-lists\/prl_[0-9a-f]{16,20}\/items$/,
    methods: ["POST"],
  },
  {
    pattern: /^products\/price-lists\/prl_[0-9a-f]{16,20}\/items\/pli_[0-9a-f]{16,20}\/(?:replace|end)$/,
    methods: ["POST"],
  },
  {
    pattern: /^products\/(?!preview$|categories$|price-lists$|export\.csv$)[A-Za-z0-9._:-]{1,128}$/,
    methods: ["GET", "PATCH"],
  },
  {
    pattern: /^inventory\/balances\/loc_[0-9a-f]{12,24}\/[A-Za-z0-9._:-]{1,128}$/,
    methods: ["GET"],
  },
  {
    pattern: /^inventory\/cutover\/scut_[0-9a-f]{16,24}\/apply$/,
    methods: ["POST"],
  },
  {
    pattern: /^inventory\/stocktakes\/stk_[0-9a-f]{16,24}$/,
    methods: ["GET"],
  },
  {
    pattern: /^inventory\/stocktakes\/stk_[0-9a-f]{16,24}\/post$/,
    methods: ["POST"],
  },
  {
    pattern: /^inventory\/transfers\/trf_[0-9a-f]{16,24}\/(?:dispatch|receive|cancel)$/,
    methods: ["POST"],
  },
  {
    pattern: /^inventory\/transfers\/trf_[0-9a-f]{16,24}(?:\/lot-options)?$/,
    methods: ["GET"],
  },
  {
    pattern: /^inventory\/documents\/sdoc_[0-9a-f]{16,24}\/reverse$/,
    methods: ["POST"],
  },
  {
    pattern: /^inventory\/lots\/lot_[0-9a-f]{16,24}\/status$/,
    methods: ["POST"],
  },
  {
    pattern: /^advisor\/items\/[A-Za-z0-9._:-]{1,128}$/,
    methods: ["GET"],
  },
  {
    pattern: /^purchasing\/orders\/po_[0-9a-f]{16,24}$/,
    methods: ["GET"],
  },
  {
    pattern: /^purchasing\/orders\/po_[0-9a-f]{16,24}\/(?:submit|approve|close|cancel)$/,
    methods: ["POST"],
  },
  {
    pattern: /^purchasing\/orders\/po_[0-9a-f]{16,24}\/receipts$/,
    methods: ["POST"],
  },
  {
    pattern: /^purchasing\/receipts\/grn_[0-9a-f]{16,24}\/payments$/,
    methods: ["POST"],
  },
  {
    pattern: /^purchasing\/receipts\/grn_[0-9a-f]{16,24}\/vendor-returns$/,
    methods: ["POST"],
  },
  {
    pattern: /^finance\/returns\/cret_[0-9a-f]{16,24}$/,
    methods: ["GET"],
  },
  {
    pattern: /^finance\/cost-declarations\/scd_[0-9a-f]{16}\/void$/,
    methods: ["POST"],
  },
  {
    pattern: /^finance\/returns\/cret_[0-9a-f]{16,24}\/refund$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^replenishment\/plans\/rpln_[0-9a-f]{16,24}$/,
    methods: ["GET"],
  },
  {
    pattern: /^replenishment\/plans\/rpln_[0-9a-f]{16,24}\/(?:adjust|submit|approve|reject|create-drafts|evaluate-outcome)$/,
    methods: ["POST"],
  },
  {
    pattern: /^auth\/users\/[1-9]\d{0,17}$/,
    methods: ["PATCH", "DELETE"],
  },
  {
    pattern: /^auth\/users\/[1-9]\d{0,17}\/revoke-sessions$/,
    methods: ["POST"],
  },
  {
    pattern: /^auth\/sessions\/ses_[0-9a-f]{16,32}\/revoke$/,
    methods: ["POST"],
  },
  {
    pattern: /^org\/locations\/loc_[0-9a-f]{16}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^branch-ops\/closings\/bdc_[0-9a-f]{16,24}\/review$/,
    methods: ["POST"],
  },
  {
    pattern: /^branch-ops\/requests\/breq_[0-9a-f]{16,24}\/decide$/,
    methods: ["POST"],
  },
  {
    pattern: /^branch-ops\/requests\/breq_[0-9a-f]{16,24}\/execution$/,
    methods: ["POST"],
  },
  {
    pattern: /^messages\/directives\/mdir_[0-9a-f]{16,24}\/confirm$/,
    methods: ["POST"],
  },
  {
    pattern: /^messages\/conversations\/mconv_[0-9a-f]{16,24}\/messages$/,
    methods: ["GET", "POST"],
  },
  {
    pattern: /^messages\/conversations\/mconv_[0-9a-f]{16,24}\/(?:read|delivered|members|typing|share-report)$/,
    methods: ["POST"],
  },
  {
    pattern: /^messages\/items\/mmsg_[0-9a-f]{16,24}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^messages\/items\/mmsg_[0-9a-f]{16,24}\/recall$/,
    methods: ["POST"],
  },
  {
    pattern: /^branch-ops\/staff\/[1-9]\d{0,17}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^forecast\/registry\/runs\/[A-Za-z0-9._-]{4,96}\/(promote|reject)$/,
    methods: ["POST"],
  },
  {
    pattern: /^alerts\/events\/alrt_[0-9a-f]{16,24}\/(read|snooze|triage)$/,
    methods: ["POST"],
  },
  {
    pattern: /^alerts\/tasks\/otask_[0-9a-f]{16,24}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^alerts\/tasks\/otask_[0-9a-f]{16,24}\/notes$/,
    methods: ["POST"],
  },
  {
    pattern: /^alerts\/rules\/[A-Z0-9_]{3,48}$/,
    methods: ["PUT"],
  },
  {
    pattern: /^ai\/conversations\/aconv_[0-9a-f]{16,24}$/,
    methods: ["GET", "DELETE"],
  },
  {
    pattern: /^reports\/exports\/rexp_[0-9a-f]{16,24}\/download$/,
    methods: ["GET"],
  },
  {
    pattern: /^scenarios\/scen_[0-9a-f]{16,24}$/,
    methods: ["GET", "PUT", "DELETE"],
  },
  {
    pattern: /^scenarios\/scen_[0-9a-f]{16,24}\/share$/,
    methods: ["PUT"],
  },
  {
    pattern: /^simulation\/studies\/sstd_[0-9a-f]{16,24}$/,
    methods: ["GET", "PUT", "DELETE"],
  },
  {
    pattern: /^simulation\/studies\/sstd_[0-9a-f]{16,24}\/share$/,
    methods: ["PUT"],
  },
  {
    pattern: /^simulation\/studies\/sstd_[0-9a-f]{16,24}\/propose-decision$/,
    methods: ["POST"],
  },
  {
    pattern: /^decisions\/proposals\/dprop_[0-9a-f]{16,24}$/,
    methods: ["GET"],
  },
  {
    pattern: /^decisions\/proposals\/dprop_[0-9a-f]{16,24}\/(versions|submit|approve|reject|assign|execute-action)$/,
    methods: ["POST"],
  },
  {
    pattern: /^decisions\/proposals\/dprop_[0-9a-f]{16,24}\/outcomes\/evaluate$/,
    methods: ["POST"],
  },
  {
    pattern: /^identity\/access-requests\/acrq_[0-9a-f]{12,32}\/decide$/,
    methods: ["POST"],
  },
  {
    pattern: /^identity\/admin\/registrations\/reg_[0-9a-f]{12,32}\/decide$/,
    methods: ["POST"],
  },
  {
    pattern: /^identity\/admin\/users\/[1-9][0-9]{0,11}\/recovery-handoff$/,
    methods: ["POST"],
  },
];

export interface SessionCookieOptions {
  httpOnly: true;
  sameSite: "lax";
  path: "/";
  secure: boolean;
  maxAge: number;
  expires?: Date;
}

export function getInternalApiBaseUrl(env: NodeJS.ProcessEnv = process.env): string {
  const raw = env.API_INTERNAL_BASE_URL?.trim() || DEFAULT_INTERNAL_API_BASE_URL;
  let parsed: URL;
  try {
    parsed = new URL(raw);
  } catch {
    throw new Error("Invalid API_INTERNAL_BASE_URL configuration.");
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new Error("API_INTERNAL_BASE_URL must use http or https.");
  }
  return parsed.origin;
}

export function getAllowedOrigins(env: NodeJS.ProcessEnv = process.env): string[] {
  const configured = env.APP_ORIGIN?.trim();
  const rawList = configured
    ? configured
        .split(",")
        .map((item) => item.trim())
        .filter(Boolean)
    : [...DEFAULT_ALLOWED_ORIGINS];

  const normalized: string[] = [];
  for (const candidate of rawList) {
    try {
      const parsed = new URL(candidate);
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        normalized.push(parsed.origin);
      }
    } catch {
      // Ignore malformed origin entries so invalid config fails closed.
    }
  }
  return normalized;
}

export function isLocalHttpOrigin(originValue: string | null | undefined): boolean {
  if (!originValue) {
    return false;
  }
  try {
    const parsed = new URL(originValue);
    return (
      parsed.protocol === "http:" &&
      (parsed.hostname === "127.0.0.1" || parsed.hostname === "localhost")
    );
  } catch {
    return false;
  }
}

export function shouldUseSecureCookie(options?: {
  requestOrigin?: string | null;
  env?: NodeJS.ProcessEnv;
}): boolean {
  const env = options?.env ?? process.env;
  const requestOrigin = options?.requestOrigin?.trim();

  if (requestOrigin) {
    try {
      const parsed = new URL(requestOrigin);
      if (parsed.protocol === "https:") {
        return true;
      }
      if (isLocalHttpOrigin(parsed.origin)) {
        return false;
      }
      if (parsed.protocol === "http:") {
        return true;
      }
    } catch {
      // Fall back to APP_ORIGIN / NODE_ENV when requestOrigin is malformed.
    }
  }

  const configuredAppOrigin = env.APP_ORIGIN?.trim();
  if (configuredAppOrigin) {
    const entries = configuredAppOrigin
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
    if (entries.length === 0) {
      return env.NODE_ENV === "production";
    }
    if (entries.some((entry) => entry.startsWith("https://"))) {
      return true;
    }
    if (entries.every((entry) => isLocalHttpOrigin(entry))) {
      return false;
    }
    return true;
  }

  return env.NODE_ENV === "production";
}

export function resolveEffectiveRequestOrigin(options: {
  originHeader?: string | null;
  forwardedProtoHeader?: string | null;
  forwardedHostHeader?: string | null;
  hostHeader?: string | null;
  nextUrlOrigin: string;
  allowedOrigins: readonly string[];
}): string {
  const rawOrigin = options.originHeader?.trim();
  if (rawOrigin) {
    try {
      const parsed = new URL(rawOrigin);
      if (
        (parsed.protocol === "http:" || parsed.protocol === "https:") &&
        options.allowedOrigins.includes(parsed.origin)
      ) {
        return parsed.origin;
      }
    } catch {
      // Ignore malformed Origin header and fall through.
    }
  }

  const forwardedProto = options.forwardedProtoHeader
    ?.split(",")[0]
    ?.trim()
    .toLowerCase();
  if (forwardedProto === "https") {
    const candidateHost = (
      options.forwardedHostHeader?.split(",")[0]?.trim() ||
      options.hostHeader?.split(",")[0]?.trim() ||
      ""
    );
    if (candidateHost && !/[\/\\@\s]/.test(candidateHost)) {
      try {
        const reconstructed = new URL(`https://${candidateHost}`);
        if (
          reconstructed.host.toLowerCase() === candidateHost.toLowerCase() &&
          options.allowedOrigins.includes(reconstructed.origin)
        ) {
          return reconstructed.origin;
        }
      } catch {
        // Fall through to nextUrlOrigin if host header cannot form a valid URL.
      }
    }
  }

  return options.nextUrlOrigin;
}

export function getUpstreamTimeoutMsForPath(upstreamPath: string): number {
  if (
    upstreamPath.startsWith("/api/v1/ai/") ||
    upstreamPath === "/api/v1/products/export.xlsx" ||
    upstreamPath === "/api/v1/inventory/export.xlsx" ||
    upstreamPath === "/api/v1/reports/export.xlsx"
  ) {
    return AI_BFF_UPSTREAM_TIMEOUT_MS;
  }
  return DEFAULT_BFF_UPSTREAM_TIMEOUT_MS;
}

export function buildSessionCookieOptions(
  expiresAtIso: string,
  options?: {
    requestOrigin?: string | null;
    env?: NodeJS.ProcessEnv;
    nowMs?: number;
  },
): SessionCookieOptions {
  const nowMs = options?.nowMs ?? Date.now();
  const parsedExpiryMs = Date.parse(expiresAtIso);
  const maxAge = Number.isFinite(parsedExpiryMs)
    ? Math.max(0, Math.floor((parsedExpiryMs - nowMs) / 1000))
    : 8 * 60 * 60;

  return {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    secure: shouldUseSecureCookie(options),
    maxAge,
    ...(Number.isFinite(parsedExpiryMs) ? { expires: new Date(parsedExpiryMs) } : {}),
  };
}

export function buildClearSessionCookieOptions(options?: {
  requestOrigin?: string | null;
  env?: NodeJS.ProcessEnv;
}): SessionCookieOptions {
  return {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    secure: shouldUseSecureCookie(options),
    maxAge: 0,
    expires: new Date(0),
  };
}

export function buildMfaChallengeCookieOptions(
  expiresAtIso: string,
  options?: {
    requestOrigin?: string | null;
    env?: NodeJS.ProcessEnv;
    nowMs?: number;
  },
): SessionCookieOptions {
  const nowMs = options?.nowMs ?? Date.now();
  const parsedExpiryMs = Date.parse(expiresAtIso);
  const maxAge = Number.isFinite(parsedExpiryMs)
    ? Math.max(0, Math.min(600, Math.floor((parsedExpiryMs - nowMs) / 1000)))
    : 300;
  return {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    secure: shouldUseSecureCookie(options),
    maxAge,
    ...(Number.isFinite(parsedExpiryMs) ? { expires: new Date(parsedExpiryMs) } : {}),
  };
}

export function stripMfaChallengeForBrowser(payload: unknown): {
  mfa_required: true;
  challenge_expires_at: string;
  factors: unknown;
  username: string;
} | null {
  if (!payload || typeof payload !== "object") {
    return null;
  }
  const rec = payload as Record<string, unknown>;
  if (
    rec.mfa_required !== true ||
    typeof rec.challenge_token !== "string" ||
    rec.challenge_token.length === 0 ||
    typeof rec.challenge_expires_at !== "string" ||
    typeof rec.username !== "string"
  ) {
    return null;
  }
  return {
    mfa_required: true,
    challenge_expires_at: rec.challenge_expires_at,
    factors: Array.isArray(rec.factors) ? rec.factors : ["TOTP", "RECOVERY_CODE"],
    username: rec.username,
  };
}

export function validateMutationOrigin(
  originHeader: string | null | undefined,
  allowedOrigins: readonly string[],
): boolean {
  if (!originHeader) {
    return false;
  }
  try {
    const normalized = new URL(originHeader).origin;
    return allowedOrigins.includes(normalized);
  } catch {
    return false;
  }
}

export function isJsonContentType(contentTypeHeader: string | null | undefined): boolean {
  if (!contentTypeHeader) {
    return false;
  }
  const mediaType = contentTypeHeader.split(";")[0]?.trim().toLowerCase();
  return mediaType === "application/json";
}

export type RouteResolution =
  | { ok: true; upstreamPath: string }
  | { ok: false; status: 404 | 405; errorCode: string; message: string };

export function resolveAllowedBffRoute(
  method: string,
  pathSegments: readonly string[],
): RouteResolution {
  if (pathSegments.length === 0) {
    return {
      ok: false,
      status: 404,
      errorCode: "NOT_FOUND",
      message: "Đường dẫn không tồn tại.",
    };
  }

  for (const segment of pathSegments) {
    if (
      !segment ||
      segment === "." ||
      segment === ".." ||
      segment.includes("/") ||
      segment.includes("\\") ||
      segment.includes("%")
    ) {
      return {
        ok: false,
        status: 404,
        errorCode: "NOT_FOUND",
        message: "Đường dẫn không hợp lệ.",
      };
    }
  }

  const routeKey = pathSegments.join("/");
  let allowedMethods: readonly string[] | undefined =
    ALLOWED_UPSTREAM_ROUTES[routeKey];
  if (!allowedMethods) {
    const matchedDynamic = ALLOWED_DYNAMIC_UPSTREAM_ROUTES.find((entry) =>
      entry.pattern.test(routeKey),
    );
    allowedMethods = matchedDynamic?.methods;
  }
  if (!allowedMethods) {
    return {
      ok: false,
      status: 404,
      errorCode: "NOT_FOUND",
      message: "Đường dẫn này không được hỗ trợ.",
    };
  }

  const normalizedMethod = method.toUpperCase();
  if (!allowedMethods.includes(normalizedMethod)) {
    return {
      ok: false,
      status: 405,
      errorCode: "METHOD_NOT_ALLOWED",
      message: "Thao tác này không được hỗ trợ.",
    };
  }

  return {
    ok: true,
    upstreamPath: `/api/v1/${routeKey}`,
  };
}

export function getMaxBodyBytesForPath(upstreamPath: string): number {
  if (
    upstreamPath === "/api/v1/sales/imports/preview" ||
    upstreamPath === "/api/v1/sales/imports/inspect" ||
    upstreamPath === "/api/v1/products/preview" ||
    upstreamPath === "/api/v1/finance/cost-declarations/file-preview"
  ) {
    return MAX_SALES_PREVIEW_BODY_BYTES;
  }
  if (upstreamPath === "/api/v1/finance/cost-declarations/batch") {
    return 524_288;
  }
  return MAX_BFF_JSON_BODY_BYTES;
}

export type BoundedBodyResult =
  | { ok: true; bodyText: string }
  | { ok: false; status: 400 | 413; errorCode: string; message: string };

export async function readBoundedRequestBody(
  request: Request,
  maxBytes: number,
): Promise<BoundedBodyResult> {
  const rawLength = request.headers.get("content-length");
  if (rawLength !== null) {
    const parsedLength = Number(rawLength);
    if (!Number.isFinite(parsedLength) || parsedLength < 0) {
      return {
        ok: false,
        status: 400,
        errorCode: "INVALID_CONTENT_LENGTH",
        message: "Kích thước tệp gửi lên không hợp lệ.",
      };
    }
    if (parsedLength > maxBytes) {
      return {
        ok: false,
        status: 413,
        errorCode: "PAYLOAD_TOO_LARGE",
        message: "Dung lượng yêu cầu vượt quá giới hạn an toàn cho phép.",
      };
    }
  }

  if (!request.body) {
    const buffer = await request.arrayBuffer();
    if (buffer.byteLength > maxBytes) {
      return {
        ok: false,
        status: 413,
        errorCode: "PAYLOAD_TOO_LARGE",
        message: "Dung lượng yêu cầu vượt quá giới hạn an toàn cho phép.",
      };
    }
    return {
      ok: true,
      bodyText: new TextDecoder("utf-8", { fatal: false }).decode(buffer),
    };
  }

  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let totalBytes = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) {
        break;
      }
      if (!value || value.byteLength === 0) {
        continue;
      }
      totalBytes += value.byteLength;
      if (totalBytes > maxBytes) {
        await reader.cancel();
        return {
          ok: false,
          status: 413,
          errorCode: "PAYLOAD_TOO_LARGE",
          message: "Dung lượng yêu cầu vượt quá giới hạn an toàn cho phép.",
        };
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }

  const combined = new Uint8Array(totalBytes);
  let offset = 0;
  for (const chunk of chunks) {
    combined.set(chunk, offset);
    offset += chunk.byteLength;
  }

  return {
    ok: true,
    bodyText: new TextDecoder("utf-8", { fatal: false }).decode(combined),
  };
}

export function buildUpstreamUrl(
  internalBaseUrl: string,
  upstreamPath: string,
  search: string,
): string {
  const baseOrigin = new URL(internalBaseUrl).origin;
  const target = new URL(`${upstreamPath}${search}`, baseOrigin);
  if (target.origin !== baseOrigin) {
    throw new Error("Upstream origin mismatch blocked.");
  }
  return target.toString();
}

export const XLSX_MIME_TYPE =
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

export function isBinaryDownloadRoute(upstreamPath: string): boolean {
  return (
    upstreamPath === "/api/v1/products/export.csv" ||
    upstreamPath === "/api/v1/commerce/admin/customers/export.csv" ||
    /^\/api\/v1\/sales\/imports\/imp_[0-9a-f]{16,24}\/errors\.csv$/.test(upstreamPath) ||
    upstreamPath === "/api/v1/finance/cost-declarations/template.xlsx" ||
    upstreamPath === "/api/v1/reports/export.xlsx" ||
    upstreamPath === "/api/v1/products/export.xlsx" ||
    upstreamPath === "/api/v1/inventory/export.xlsx" ||
    /^\/api\/v1\/reports\/exports\/rexp_[0-9a-f]{16,24}\/download$/.test(upstreamPath)
  );
}

export async function readBoundedRequestBytes(
  request: Request,
  maxBytes: number,
): Promise<
  | { ok: true; bytes: ArrayBuffer }
  | { ok: false; status: number; errorCode: string; message: string }
> {
  const rawLen = request.headers.get("content-length");
  if (rawLen !== null) {
    const parsedLen = Number(rawLen);
    if (!Number.isFinite(parsedLen) || parsedLen < 0 || parsedLen > maxBytes) {
      return {
        ok: false,
        status: 413,
        errorCode: "PAYLOAD_TOO_LARGE",
        message: "Dung lượng yêu cầu vượt quá giới hạn an toàn cho phép.",
      };
    }
  }
  if (!request.body) {
    return { ok: true, bytes: new ArrayBuffer(0) };
  }
  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let totalBytes = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) {
        break;
      }
      if (!value || value.byteLength === 0) {
        continue;
      }
      totalBytes += value.byteLength;
      if (totalBytes > maxBytes) {
        await reader.cancel();
        return {
          ok: false,
          status: 413,
          errorCode: "PAYLOAD_TOO_LARGE",
          message: "Dung lượng yêu cầu vượt quá giới hạn an toàn cho phép.",
        };
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const combined = new Uint8Array(totalBytes);
  let offset = 0;
  for (const chunk of chunks) {
    combined.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return { ok: true, bytes: combined.buffer as ArrayBuffer };
}

export function sanitizeAttachmentContentDisposition(
  rawHeader: string | null,
  fallbackFilename = "bao-cao.csv",
): string {
  const safeFallback = `attachment; filename="${fallbackFilename}"`;
  if (!rawHeader) {
    return safeFallback;
  }
  const match = rawHeader.match(
    /^attachment;\s*filename="([a-z0-9._-]+\.(?:csv|xlsx|zip|json|jpg|jpeg|png|webp|pdf|docx))"$/i,
  );
  if (!match) {
    return safeFallback;
  }
  return `attachment; filename="${match[1]}"`;
}

export function stripAccessTokenForBrowser(payload: unknown): {
  user: unknown;
  expires_at: string;
} | null {
  if (!payload || typeof payload !== "object") {
    return null;
  }
  const record = payload as Record<string, unknown>;
  if (
    typeof record.access_token !== "string" ||
    record.access_token.length === 0 ||
    typeof record.expires_at !== "string" ||
    !record.user ||
    typeof record.user !== "object"
  ) {
    return null;
  }
  return {
    user: record.user,
    expires_at: record.expires_at,
  };
}
