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
  "auth/sessions": ["GET"],
  "identity/me/workspace": ["GET"],
  "identity/me/profile": ["PATCH"],
  "identity/mfa/enroll/start": ["POST"],
  "identity/mfa/enroll/confirm": ["POST"],
  "identity/mfa/disable": ["POST"],
  "identity/mfa/verify-login": ["POST"],
  "identity/access-requests": ["POST"],
  "identity/admin/workspace": ["GET"],
  "identity/admin/policy": ["PUT"],
  "identity/admin/oidc/links": ["POST"],
  "identity/admin/abac/policies": ["POST"],
  "identity/admin/abac/evaluate": ["POST"],
  "dashboard/summary": ["GET"],
  "dashboard/revenue-trend": ["GET"],
  "dashboard/branch-overview": ["GET"],
  "dashboard/workspace": ["GET"],
  "dashboard/preferences": ["PUT"],
  "dashboard/preferences/reset": ["POST"],
  "dashboard/layouts": ["POST"],
  "dashboard/snapshots": ["POST"],
  "analytics/overview": ["GET"],
  "analytics/deep-dive": ["GET"],
  "analytics/targets": ["GET", "POST"],
  "analytics/saved-views": ["GET", "POST"],
  "health-analytics/overview": ["GET"],
  "health-analytics/ai-diagnosis": ["POST"],
  "advisor/overview": ["GET"],
  "advisor/sales-trend": ["GET"],
  "advisor/inventory-expiry": ["GET"],
  "advisor/profitability": ["GET"],
  "advisor/actions": ["GET"],
  "advisor/actions/handoff": ["POST"],
  "advisor/export.csv": ["GET"],
  "advisor/ai-explain": ["POST"],
  "metrics/definitions": ["GET"],
  "metrics/query": ["POST"],
  "reports/preview": ["GET"],
  "reports/export.csv": ["GET"],
  "reports/export.xlsx": ["GET"],
  "reports/workspace": ["GET"],
  "reports/templates": ["POST"],
  "reports/exports": ["POST"],
  "reports/delivery-policy": ["PUT"],
  "lakehouse/status": ["GET"],
  "lakehouse/gold/daily-revenue": ["GET"],
  "lakehouse/gold/products": ["GET"],
  "lakehouse/quality/latest": ["GET"],
  "lakehouse/catalog": ["GET"],
  "lakehouse/lineage": ["GET"],
  "lakehouse/snapshots": ["GET"],
  "lakehouse/retention-plan": ["GET"],
  "lakehouse/retention-policy": ["PUT"],
  "lakehouse/retention-plan/apply": ["POST"],
  "lakehouse/governance-events": ["GET"],
  "lakehouse/overview-summary": ["GET"],
  "lakehouse/lifecycle/workspace": ["GET"],
  "lakehouse/lifecycle/storage-targets": ["PUT"],
  "lakehouse/lifecycle/source-semantics": ["POST"],
  "lakehouse/lifecycle/schema-evolutions": ["POST"],
  "lakehouse/lifecycle/compaction-runs": ["POST"],
  "lakehouse/lifecycle/migrations": ["POST"],
  "quality/overview": ["GET"],
  "quality/profiling": ["GET"],
  "quality/freshness-policy": ["PUT"],
  "quality/contracts/proposals": ["POST"],
  "quality/suggestions/generate": ["POST"],
  "ai/status": ["GET"],
  "ai/operational-summary": ["GET"],
  "ai/tools": ["GET"],
  "ai/retention-policy": ["GET", "PUT"],
  "ai/conversations": ["GET", "POST"],
  "ai/chat": ["POST"],
  "ai/insights": ["POST"],
  "ai/report-trend-analysis": ["POST"],
  "ai/llmops/workspace": ["GET"],
  "ai/llmops/prompts": ["POST"],
  "ai/llmops/pricing": ["POST"],
  "ai/llmops/policy": ["PUT"],
  "ai/llmops/cache/purge": ["POST"],
  "ai/llmops/eval-runs": ["POST"],
  "ai/agents/workspace": ["GET"],
  "ai/agents/runs": ["POST"],
  "knowledge/workspace": ["GET"],
  "knowledge/overview-references": ["GET"],
  "knowledge/search": ["POST"],
  "knowledge/documents": ["POST"],
  "knowledge/retention/purge-expired": ["POST"],
  "knowledge/eval-runs": ["POST"],
  "forecast/status": ["GET"],
  "forecast/latest": ["GET"],
  "forecast/models": ["GET"],
  "forecast/evaluation": ["GET"],
  "forecast/capabilities": ["GET"],
  "forecast/scoped/latest": ["GET"],
  "forecast/scoped/evaluation": ["GET"],
  "forecast/scoped/train": ["POST"],
  "forecast/registry": ["GET"],
  "forecast/registry/compare": ["GET"],
  "forecast/registry/rollback": ["POST"],
  "forecast/registry/retrain-schedules": ["POST"],
  "forecast/historical": ["GET"],
  "forecast/monitoring": ["GET"],
  "forecast/monitoring/policy": ["PUT"],
  "forecast/research/overview-summary": ["GET"],
  "forecast/research/workspace": ["GET"],
  "forecast/research/run": ["POST"],
  "anomalies/overview": ["GET"],
  "anomalies/evaluation": ["GET"],
  "anomalies/runs/scan": ["POST"],
  "anomalies/policy": ["PUT"],
  "alerts/inbox/summary": ["GET"],
  "alerts/workspace": ["GET"],
  "alerts/evaluate": ["POST"],
  "alerts/inbox/read-all": ["POST"],
  "alerts/tasks": ["GET", "POST"],
  "alerts/channels/preferences": ["PUT"],
  "alerts/channels/test-dispatch": ["POST"],
  "recommendations/overview": ["GET"],
  "recommendations/reviews": ["POST"],
  "decisions/workspace": ["GET"],
  "decisions/overview-summary": ["GET"],
  "decisions/proposals": ["POST"],
  "replenishment/workspace": ["GET"],
  "replenishment/overview-summary": ["GET"],
  "replenishment/preview": ["POST"],
  "replenishment/plans": ["GET", "POST"],
  "customers/workspace": ["GET"],
  "customers/overview-summary": ["GET"],
  customers: ["GET", "POST"],
  "customers/privacy-policy": ["PUT"],
  "customers/privacy-policy/run-retention": ["POST"],
  "customers/imports/links": ["POST"],
  "marketing/workspace": ["GET"],
  "marketing/overview-summary": ["GET"],
  "marketing/campaigns": ["POST"],
  "marketing/preview-discount": ["POST"],
  "marketing/research-facts": ["GET"],
  "marketing/imports/attributions": ["POST"],
  "product-recommender/workspace": ["GET"],
  "product-recommender/overview-summary": ["GET"],
  "product-recommender/basket-suggestions": ["POST"],
  "product-recommender/personalized-suggestions": ["POST"],
  "product-recommender/evaluation": ["GET"],
  "product-recommender/evaluate": ["POST"],
  "product-recommender/policy": ["PUT"],
  "product-recommender/merchandising-rules": ["POST"],
  "product-recommender/feedback": ["POST"],
  "experiments/workspace": ["GET"],
  "experiments/overview-summary": ["GET"],
  "experiments/power-check": ["POST"],
  experiments: ["POST"],
  "scenarios/workspace": ["GET"],
  "scenarios/overview-selection": ["GET", "PUT"],
  "scenarios/preview": ["POST"],
  scenarios: ["POST"],
  "scenarios/compare": ["POST"],
  "scenarios/explain": ["POST"],
  "simulation/workspace": ["GET"],
  "simulation/overview-summary": ["GET"],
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
  "products/categories": ["GET", "POST"],
  "products/price-lists": ["GET", "POST"],
  "products/preview": ["POST"],
  "inventory": ["GET"],
  "inventory/workspace": ["GET"],
  "inventory/overview-summary": ["GET"],
  "inventory/balances": ["GET"],
  "inventory/movements": ["GET"],
  "inventory/cutover": ["GET"],
  "inventory/cutover/stage": ["POST"],
  "inventory/reconcile": ["GET"],
  "inventory/stocktakes": ["GET", "POST"],
  "inventory/transfers": ["GET", "POST"],
  "inventory/documents": ["GET", "POST"],
  "inventory/lots": ["GET", "POST"],
  "inventory/lots/import/preview": ["POST"],
  "inventory/lots/import/commit": ["POST"],
  "inventory/adjustments": ["POST"],
  "inventory/imports/preview": ["POST"],
  "purchasing/workspace": ["GET"],
  "purchasing/suppliers": ["GET", "POST"],
  "purchasing/terms": ["GET", "POST"],
  "purchasing/orders": ["GET", "POST"],
  "purchasing/receipts": ["GET"],
  "purchasing/vendor-returns": ["GET"],
  "purchasing/cost-snapshots": ["GET"],
  "finance/profitability": ["GET"],
  "finance/cost-coverage": ["GET"],
  "finance/returnable-sales": ["GET"],
  "finance/returns/quote": ["POST"],
  "finance/returns": ["GET", "POST"],
  "org/profile": ["GET", "PATCH"],
  "org/locations": ["GET", "POST"],
  "org/calendar": ["GET"],
  "org/calendar/days": ["PUT"],
  "org/channel-mappings": ["GET"],
  "org/memberships": ["GET"],
  "org/preference": ["GET", "PUT"],
  "org/branch-performance": ["GET"],
  "branch-ops/manager-workspace": ["GET"],
  "branch-ops/closings": ["GET", "POST"],
  "branch-ops/closings/preview": ["POST"],
  "branch-ops/requests": ["GET", "POST"],
  "branch-ops/staff": ["GET", "POST"],
  "messages/policy": ["GET"],
  "messages/directory": ["GET"],
  "messages/presence/heartbeat": ["POST"],
  "messages/conversations": ["GET"],
  "messages/conversations/direct": ["POST"],
  "messages/conversations/group": ["POST"],
  "messages/conversations/work-thread": ["POST"],
  "tenant/context": ["GET"],
  "tenant/context/switch": ["POST"],
  "tenant/admin/workspace": ["GET"],
  "tenant/admin/tenants": ["POST"],
  "tenant/cross-org/summary": ["GET"],
  "saas/plans": ["GET"],
  "saas/capabilities": ["GET"],
  "saas/workspace": ["GET"],
  "saas/subscription": ["PUT"],
  "saas/usage/meter-invoice": ["POST"],
  "saas/billing-provider": ["PUT"],
  "saas/branding": ["PUT"],
  "saas/branding/verify-domain-policy": ["POST"],
  sources: ["GET", "POST"],
  "sources/connector-catalog": ["GET"],
  "sources/overview-summary": ["GET"],
  "sources/api-keys": ["GET", "POST"],
  jobs: ["GET", "POST"],
  "jobs/schedules": ["POST"],
  "jobs/policy": ["PUT"],
  "jobs/policy/reopen": ["POST"],
  "audit/overview-summary": ["GET"],
  "audit/workspace": ["GET"],
  "audit/events": ["GET"],
  "audit/events/export": ["GET"],
  "audit/verify-chain": ["POST"],
  "audit/privacy-policy": ["PATCH"],
  "audit/access-reviews/run": ["POST"],
  "audit/backups": ["POST"],
  "ops/readiness": ["GET"],
  "ops/overview": ["GET"],
  "ops/overview-summary": ["GET"],
  "ops/compat": ["GET"],
  "ops/telemetry/flush": ["POST"],
  "ops/verify/security-scan": ["POST"],
  "ops/verify/load-baseline": ["POST"],
  "ops/verify/release-repro": ["POST"],
  "ops/deployments": ["POST"],
  "mobile/compatibility": ["GET"],
  "mobile/devices": ["GET"],
  "commerce/admin/overview": ["GET"],
  "commerce/admin/products": ["GET"],
  "commerce/admin/stores": ["GET"],
  "commerce/admin/cms/versions": ["GET"],
  "commerce/admin/cms/drafts": ["POST"],
  "commerce/admin/orders": ["GET"],
  "commerce/admin/bank-transfers": ["GET"],
  "commerce/admin/payments": ["GET"],
  "commerce/admin/reconciliation-exceptions": ["GET"],
  "commerce/admin/returns": ["GET"],
  "commerce/admin/refunds": ["GET"],
  "commerce/admin/reviews": ["GET"],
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
    pattern: /^commerce\/admin\/products\/[A-Za-z0-9._:-]{1,128}\/profile$/,
    methods: ["PUT"],
  },
  {
    pattern: /^commerce\/admin\/products\/[A-Za-z0-9._:-]{1,128}\/media\/cmed_[0-9a-f]{16,24}$/,
    methods: ["DELETE"],
  },
  {
    pattern: /^commerce\/admin\/stores\/[A-Za-z0-9._:-]{1,128}\/config$/,
    methods: ["PUT"],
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
    pattern: /^commerce\/admin\/orders\/[A-Za-z0-9._:-]{1,128}\/(?:fulfillment|verify-pickup|refunds)$/,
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
    pattern: /^commerce\/admin\/refunds\/cref_[0-9a-f]{16,24}\/confirm-manual-payout$/,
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
    pattern: /^sales\/imports\/mapping-profiles\/smp_[0-9a-f]{16,24}$/,
    methods: ["PUT"],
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
    pattern: /^products\/(?!preview$|categories$|price-lists$|export\.csv$)[A-Za-z0-9._:-]{1,128}\/variants$/,
    methods: ["POST"],
  },
  {
    pattern: /^products\/(?!preview$|categories$|price-lists$|export\.csv$)[A-Za-z0-9._:-]{1,128}\/variants\/var_[0-9a-f]{16,20}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^products\/(?!preview$|categories$|price-lists$|export\.csv$)[A-Za-z0-9._:-]{1,128}\/effective-price$/,
    methods: ["GET"],
  },
  {
    pattern: /^products\/(?!preview$|categories$|price-lists$|export\.csv$)[A-Za-z0-9._:-]{1,128}$/,
    methods: ["GET", "PATCH"],
  },
  {
    pattern: /^inventory\/imports\/iib_[0-9a-f]{16,24}\/commit$/,
    methods: ["POST"],
  },
  {
    pattern: /^inventory\/imports\/iib_[0-9a-f]{16,24}\/errors$/,
    methods: ["GET"],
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
    pattern: /^inventory\/transfers\/trf_[0-9a-f]{16,24}$/,
    methods: ["GET"],
  },
  {
    pattern: /^inventory\/transfers\/trf_[0-9a-f]{16,24}\/(?:dispatch|receive)$/,
    methods: ["POST"],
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
    pattern: /^inventory\/(?!(?:imports|balances|cutover|stocktakes|transfers|documents)\/)[A-Za-z0-9._:-]{1,128}\/history$/,
    methods: ["GET"],
  },
  {
    pattern: /^purchasing\/suppliers\/sup_[0-9a-f]{16,24}$/,
    methods: ["GET", "PATCH"],
  },
  {
    pattern: /^purchasing\/terms\/spt_[0-9a-f]{16,24}$/,
    methods: ["PATCH"],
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
    pattern: /^purchasing\/receipts\/grn_[0-9a-f]{16,24}$/,
    methods: ["GET"],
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
    pattern: /^customers\/cust_[0-9a-f]{16,24}$/,
    methods: ["GET", "PATCH"],
  },
  {
    pattern: /^customers\/cust_[0-9a-f]{16,24}\/privacy-actions$/,
    methods: ["POST"],
  },
  {
    pattern: /^marketing\/campaigns\/cmp_[0-9a-f]{16,24}$/,
    methods: ["GET", "PATCH"],
  },
  {
    pattern: /^marketing\/campaigns\/cmp_[0-9a-f]{16,24}\/(?:status|coupons)$/,
    methods: ["POST"],
  },
  {
    pattern: /^marketing\/coupons\/cpn_[0-9a-f]{16,24}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^product-recommender\/merchandising-rules\/rmrl_[0-9a-f]{16}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^auth\/users\/[1-9]\d{0,17}$/,
    methods: ["PATCH"],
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
    pattern: /^org\/calendar\/days\/cal_[0-9a-f]{16}$/,
    methods: ["DELETE"],
  },
  {
    pattern: /^org\/channel-mappings\/map_[0-9a-f]{16}$/,
    methods: ["PUT"],
  },
  {
    pattern: /^org\/memberships\/[1-9]\d{0,17}$/,
    methods: ["PUT"],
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
    pattern: /^messages\/conversations\/mconv_[0-9a-f]{16,24}\/messages$/,
    methods: ["GET", "POST"],
  },
  {
    pattern: /^messages\/conversations\/mconv_[0-9a-f]{16,24}\/media$/,
    methods: ["GET"],
  },
  {
    pattern: /^messages\/conversations\/mconv_[0-9a-f]{16,24}\/(?:read|delivered|ack|members|typing|share-report|ai-assist)$/,
    methods: ["POST"],
  },
  {
    pattern: /^messages\/conversations\/mconv_[0-9a-f]{16,24}\/prefs$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^messages\/conversations\/mconv_[0-9a-f]{16,24}\/pins\/mmsg_[0-9a-f]{16,24}$/,
    methods: ["POST"],
  },
  {
    pattern: /^messages\/items\/mmsg_[0-9a-f]{16,24}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^messages\/items\/mmsg_[0-9a-f]{16,24}\/(?:recall|hide|reactions|forward|create-work)$/,
    methods: ["POST"],
  },
  {
    pattern: /^branch-ops\/staff\/[1-9]\d{0,17}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^sources\/src_[0-9a-f]{16,24}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^sources\/src_[0-9a-f]{16,24}\/test-connection$/,
    methods: ["POST"],
  },
  {
    pattern: /^sources\/src_[0-9a-f]{16,24}\/sync$/,
    methods: ["POST"],
  },
  {
    pattern: /^sources\/src_[0-9a-f]{16,24}\/runs$/,
    methods: ["GET"],
  },
  {
    pattern: /^sources\/src_[0-9a-f]{16,24}\/discover$/,
    methods: ["POST"],
  },
  {
    pattern: /^sources\/src_[0-9a-f]{16,24}\/governance$/,
    methods: ["GET"],
  },
  {
    pattern: /^sources\/src_[0-9a-f]{16,24}\/backfill$/,
    methods: ["POST"],
  },
  {
    pattern: /^sources\/src_[0-9a-f]{16,24}\/reconcile$/,
    methods: ["POST"],
  },
  {
    pattern: /^sources\/src_[0-9a-f]{16,24}\/schema-snapshots\/sch_[0-9a-f]{16,24}\/acknowledge$/,
    methods: ["POST"],
  },
  {
    pattern: /^sources\/src_[0-9a-f]{16,24}\/dead-letters\/dlq_[0-9a-f]{16,24}\/replay$/,
    methods: ["POST"],
  },
  {
    pattern: /^sources\/api-keys\/ikey_[0-9a-f]{16,24}$/,
    methods: ["DELETE"],
  },
  {
    pattern: /^lakehouse\/lifecycle\/schema-evolutions\/lsev_[0-9a-f]{16,24}\/decide$/,
    methods: ["POST"],
  },
  {
    pattern: /^lakehouse\/lifecycle\/migrations\/lmig_[0-9a-f]{16,24}\/rollback$/,
    methods: ["POST"],
  },
  {
    pattern: /^jobs\/schedules\/jsch_[0-9a-f]{16,24}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^jobs\/schedules\/jsch_[0-9a-f]{16,24}\/trigger$/,
    methods: ["POST"],
  },
  {
    pattern: /^jobs\/(pjob|job)_[0-9a-f]{16,24}\/(retry|cancel)$/,
    methods: ["POST"],
  },
  {
    pattern: /^jobs\/pjob_[0-9a-f]{16,24}\/artifact$/,
    methods: ["GET"],
  },
  {
    pattern: /^jobs\/pjob_[0-9a-f]{16,24}\/artifact\.csv$/,
    methods: ["GET"],
  },
  {
    pattern: /^forecast\/registry\/runs\/[A-Za-z0-9._-]{4,96}\/(promote|reject)$/,
    methods: ["POST"],
  },
  {
    pattern: /^anomalies\/events\/aevt_[0-9a-f]{16,24}$/,
    methods: ["GET"],
  },
  {
    pattern: /^anomalies\/events\/aevt_[0-9a-f]{16,24}\/feedback$/,
    methods: ["POST"],
  },
  {
    pattern: /^alerts\/events\/alrt_[0-9a-f]{16,24}\/(read|snooze|triage)$/,
    methods: ["POST"],
  },
  {
    pattern: /^alerts\/tasks\/otask_[0-9a-f]{16,24}$/,
    methods: ["GET", "PATCH"],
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
    pattern: /^ai\/conversations\/aconv_[0-9a-f]{16,24}\/messages$/,
    methods: ["POST"],
  },
  {
    pattern: /^ai\/messages\/amsg_[0-9a-f]{16,24}\/feedback$/,
    methods: ["POST"],
  },
  {
    pattern: /^ai\/llmops\/prompts\/aprv_[0-9a-f]{16,24}\/activate$/,
    methods: ["POST"],
  },
  {
    pattern: /^ai\/llmops\/feedback\/afbk_[0-9a-f]{16,24}\/review$/,
    methods: ["POST"],
  },
  {
    pattern: /^ai\/llmops\/eval-runs\/aevr_[0-9a-f]{16,24}$/,
    methods: ["GET"],
  },
  {
    pattern: /^ai\/llmops\/eval-cases\/aevc_[0-9a-f]{16,24}\/review$/,
    methods: ["POST"],
  },
  {
    pattern: /^ai\/agents\/runs\/arun_[0-9a-f]{16,24}$/,
    methods: ["GET"],
  },
  {
    pattern: /^ai\/agents\/runs\/arun_[0-9a-f]{16,24}\/cancel$/,
    methods: ["POST"],
  },
  {
    pattern: /^ai\/agents\/actions\/aact_[0-9a-f]{16,24}\/approve$/,
    methods: ["POST"],
  },
  {
    pattern: /^ai\/agents\/actions\/aact_[0-9a-f]{16,24}\/reject$/,
    methods: ["POST"],
  },
  {
    pattern: /^knowledge\/documents\/kdoc_[0-9a-f]{16,24}$/,
    methods: ["GET", "DELETE"],
  },
  {
    pattern: /^knowledge\/documents\/kdoc_[0-9a-f]{16,24}\/versions$/,
    methods: ["POST"],
  },
  {
    pattern: /^knowledge\/documents\/kdoc_[0-9a-f]{16,24}\/governance$/,
    methods: ["PUT"],
  },
  {
    pattern: /^knowledge\/eval-runs\/kevr_[0-9a-f]{16,24}$/,
    methods: ["GET"],
  },
  {
    pattern: /^reports\/templates\/rtpl_[0-9a-f]{16,24}$/,
    methods: ["PATCH", "DELETE"],
  },
  {
    pattern: /^reports\/exports\/rexp_[0-9a-f]{16,24}\/download$/,
    methods: ["GET"],
  },
  {
    pattern: /^reports\/exports\/rexp_[0-9a-f]{16,24}\/deliver$/,
    methods: ["POST"],
  },
  {
    pattern:
      /^lakehouse\/snapshots\/(snap_[a-zA-Z0-9_-]{4,60}|gold_[0-9]{8}T[0-9]{6,15}Z_[0-9a-f]{6,16})\/as-of$/,
    methods: ["GET"],
  },
  {
    pattern:
      /^lakehouse\/snapshots\/(snap_[a-zA-Z0-9_-]{4,60}|gold_[0-9]{8}T[0-9]{6,15}Z_[0-9a-f]{6,16})\/activate$/,
    methods: ["POST"],
  },
  {
    pattern: /^quality\/contracts\/proposals\/dcon_[0-9a-f]{16,24}\/review$/,
    methods: ["POST"],
  },
  {
    pattern: /^quality\/suggestions\/qsug_[0-9a-f]{16,24}\/review$/,
    methods: ["POST"],
  },
  {
    pattern: /^analytics\/targets\/btgt_[0-9a-f]{16,24}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^analytics\/saved-views\/avw_[0-9a-f]{16,24}$/,
    methods: ["DELETE"],
  },
  {
    pattern: /^dashboard\/layouts\/dlay_[0-9a-f]{16,24}$/,
    methods: ["PATCH", "DELETE"],
  },
  {
    pattern: /^dashboard\/snapshots\/dsnp_[0-9a-f]{16,24}$/,
    methods: ["GET", "DELETE"],
  },
  {
    pattern: /^dashboard\/snapshots\/dsnp_[0-9a-f]{16,24}\/acl$/,
    methods: ["PATCH"],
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
    pattern: /^experiments\/cexp_[0-9a-f]{16,24}$/,
    methods: ["GET"],
  },
  {
    pattern:
      /^experiments\/cexp_[0-9a-f]{16,24}\/(?:protocols|status|assign-customers|units\/import|analyze)$/,
    methods: ["POST"],
  },
  {
    pattern: /^audit\/access-reviews\/arev_[0-9a-f]{16,32}\/decide$/,
    methods: ["POST"],
  },
  {
    pattern: /^audit\/threat-reviews\/thrt_[0-9a-f]{16,32}\/verify$/,
    methods: ["POST"],
  },
  {
    pattern: /^audit\/backups\/bkup_[0-9a-f]{16,32}\/verify-restore$/,
    methods: ["POST"],
  },
  {
    pattern: /^auth\/oidc\/(?:google|microsoft)\/(?:start|callback)$/,
    methods: ["POST"],
  },
  {
    pattern: /^identity\/oidc\/links\/(?:google|microsoft)$/,
    methods: ["DELETE"],
  },
  {
    pattern: /^identity\/access-requests\/acrq_[0-9a-f]{12,32}\/(?:decide|revoke)$/,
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
  {
    pattern: /^identity\/admin\/oidc\/providers\/(?:google|microsoft)$/,
    methods: ["PUT"],
  },
  {
    pattern: /^identity\/admin\/abac\/policies\/abac_[0-9a-f]{12,32}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^tenant\/admin\/tenants\/ten_[a-z0-9_]{6,28}$/,
    methods: ["PATCH"],
  },
  {
    pattern: /^tenant\/admin\/tenants\/ten_[a-z0-9_]{6,28}\/workspaces$/,
    methods: ["POST"],
  },
  {
    pattern: /^tenant\/admin\/tenants\/ten_[a-z0-9_]{6,28}\/memberships$/,
    methods: ["POST"],
  },
  {
    pattern: /^tenant\/admin\/tenants\/ten_[a-z0-9_]{6,28}\/quotas$/,
    methods: ["PUT"],
  },
  {
    pattern: /^tenant\/admin\/tenants\/ten_[a-z0-9_]{6,28}\/retention-run$/,
    methods: ["POST"],
  },
  {
    pattern: /^tenant\/admin\/tenants\/ten_[a-z0-9_]{6,28}\/export-portability$/,
    methods: ["POST"],
  },
  {
    pattern: /^tenant\/admin\/tenants\/ten_[a-z0-9_]{6,28}\/portability\/tbnd_[0-9a-f]{12,24}\/download$/,
    methods: ["GET"],
  },
  {
    pattern: /^saas\/invoices\/inv_[a-zA-Z0-9_-]{4,28}\/export$/,
    methods: ["GET"],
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
    upstreamPath === "/api/v1/ai" ||
    upstreamPath.startsWith("/api/v1/ai/") ||
    upstreamPath === "/api/v1/health-analytics/ai-diagnosis" ||
    upstreamPath === "/api/v1/advisor/ai-explain" ||
    /^\/api\/v1\/messages\/conversations\/mconv_[0-9a-f]{16,24}\/ai-assist$/.test(
      upstreamPath,
    )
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
      message: "Đường dẫn API không tồn tại.",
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
        message: "Đường dẫn API không hợp lệ.",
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
      message: "Endpoint không nằm trong danh sách được hỗ trợ.",
    };
  }

  const normalizedMethod = method.toUpperCase();
  if (!allowedMethods.includes(normalizedMethod)) {
    return {
      ok: false,
      status: 405,
      errorCode: "METHOD_NOT_ALLOWED",
      message: "Phương thức HTTP không được hỗ trợ cho endpoint này.",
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
    upstreamPath === "/api/v1/inventory/imports/preview" ||
    upstreamPath === "/api/v1/inventory/lots/import/preview" ||
    upstreamPath === "/api/v1/inventory/lots/import/commit" ||
    upstreamPath === "/api/v1/customers/imports/links" ||
    upstreamPath === "/api/v1/marketing/imports/attributions" ||
    /^\/api\/v1\/experiments\/cexp_[0-9a-f]{16,24}\/units\/import$/.test(
      upstreamPath,
    )
  ) {
    return MAX_SALES_PREVIEW_BODY_BYTES;
  }
  if (
    upstreamPath === "/api/v1/knowledge/documents" ||
    /^\/api\/v1\/knowledge\/documents\/kdoc_[0-9a-f]{16,24}\/versions$/.test(
      upstreamPath,
    )
  ) {
    return 262_144;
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
        message: "Header Content-Length không hợp lệ.",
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

export function isBinaryCsvDownloadRoute(upstreamPath: string): boolean {
  return (
    upstreamPath === "/api/v1/reports/export.csv" ||
    upstreamPath === "/api/v1/products/export.csv" ||
    upstreamPath === "/api/v1/advisor/export.csv" ||
    upstreamPath === "/api/v1/audit/events/export" ||
    /^\/api\/v1\/sales\/imports\/imp_[0-9a-f]{16,24}\/errors\.csv$/.test(upstreamPath) ||
    /^\/api\/v1\/jobs\/pjob_[0-9a-f]{16,24}\/artifact\.csv$/.test(upstreamPath)
  );
}

export function isBinaryDownloadRoute(upstreamPath: string): boolean {
  return (
    isBinaryCsvDownloadRoute(upstreamPath) ||
    upstreamPath === "/api/v1/reports/export.xlsx" ||
    /^\/api\/v1\/reports\/exports\/rexp_[0-9a-f]{16,24}\/download$/.test(upstreamPath) ||
    /^\/api\/v1\/jobs\/pjob_[0-9a-f]{16,24}\/artifact$/.test(upstreamPath) ||
    /^\/api\/v1\/tenant\/admin\/tenants\/ten_[a-z0-9_]{6,28}\/portability\/tbnd_[0-9a-f]{12,24}\/download$/.test(
      upstreamPath,
    ) ||
    /^\/api\/v1\/saas\/invoices\/inv_[a-zA-Z0-9_-]{4,28}\/export$/.test(
      upstreamPath,
    )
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

export function sanitizeCsvContentDisposition(rawHeader: string | null): string {
  return sanitizeAttachmentContentDisposition(rawHeader, "bao-cao.csv");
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
