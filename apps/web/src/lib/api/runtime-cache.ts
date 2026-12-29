/**
 * Lightweight, strictly user-scoped in-memory cache for AppShell auxiliary probes
 * and Advisor tab responses. Never writes to localStorage/sessionStorage.
 * Cleared immediately on logout, auth redirect, or manual refresh.
 */

interface CacheEntry<T> {
  value: T;
  expiresAt: number;
}

const SHELL_PROBE_TTL_MS = 30_000;

const shellCache = new Map<string, CacheEntry<unknown>>();
const shellInFlight = new Map<string, Promise<unknown>>();

const advisorCache = new Map<string, CacheEntry<unknown>>();
const advisorInFlight = new Map<string, Promise<unknown>>();

export function readShellProbeCache<T>(key: string): T | null {
  if (typeof window === "undefined") return null;
  const hit = shellCache.get(key);
  if (!hit) return null;
  if (Date.now() >= hit.expiresAt) {
    shellCache.delete(key);
    return null;
  }
  return hit.value as T;
}

export function writeShellProbeCache<T>(
  key: string,
  value: T,
  ttlMs = SHELL_PROBE_TTL_MS,
): void {
  if (typeof window === "undefined") return;
  shellCache.set(key, { value, expiresAt: Date.now() + ttlMs });
}

export async function runDeduplicatedShellProbe<T>(
  key: string,
  fetcher: () => Promise<T>,
  options?: { force?: boolean; ttlMs?: number },
): Promise<T> {
  if (!options?.force) {
    const cached = readShellProbeCache<T>(key);
    if (cached !== null) {
      return cached;
    }
    const pending = shellInFlight.get(key);
    if (pending) {
      return pending as Promise<T>;
    }
  }

  const req = fetcher()
    .then((res) => {
      writeShellProbeCache(key, res, options?.ttlMs ?? SHELL_PROBE_TTL_MS);
      return res;
    })
    .finally(() => {
      shellInFlight.delete(key);
    });

  shellInFlight.set(key, req);
  return req;
}

export function invalidateShellProbeCache(prefix?: string): void {
  if (!prefix) {
    shellCache.clear();
    shellInFlight.clear();
    return;
  }
  for (const k of Array.from(shellCache.keys())) {
    if (k.startsWith(prefix)) shellCache.delete(k);
  }
  for (const k of Array.from(shellInFlight.keys())) {
    if (k.startsWith(prefix)) shellInFlight.delete(k);
  }
}

const REMEMBER_FOR_MS = 10 * 60_000;
const REMEMBER_AT_MOST = 60;
const answers = new Map<string, CacheEntry<unknown>>();

/** The last answer to the same question, to show while a newer one loads. Never kept on the server. */
export function recallAnswer<T>(key: string): T | null {
  const hit = answers.get(key);
  return hit && Date.now() < hit.expiresAt ? (hit.value as T) : null;
}

export function rememberAnswer(key: string, value: unknown): void {
  if (typeof window === "undefined") return;
  answers.delete(key);
  answers.set(key, { value, expiresAt: Date.now() + REMEMBER_FOR_MS });
  const oldest = answers.keys().next().value;
  if (answers.size > REMEMBER_AT_MOST && oldest !== undefined) answers.delete(oldest);
}

export function forgetAnswers(): void {
  answers.clear();
}

const DOMAIN_ANSWER_PREFIXES: Readonly<Record<string, readonly string[]>> = {
  sales: [
    "dashboard-",
    "operating-cashflow-strip",
    "analytics-figures",
    "advisor-",
    "report|",
    "forecast",
    "stores",
    "finance-",
    "decisions|",
  ],
  commerce_orders: [
    "dashboard-",
    "operating-cashflow-strip",
    "analytics-figures",
    "advisor-",
    "report|",
    "stores",
    "finance-",
    "decisions|",
  ],
  inventory: [
    "inventory-",
    "products|",
    "dashboard-",
    "advisor-",
    "report|",
    "finance-stock-value",
    "decisions|",
    "stores",
  ],
  products_pricing: [
    "products|",
    "inventory-",
    "advisor-",
    "finance-",
    "decisions|",
    "report|",
  ],
  purchasing_finance: [
    "purchasing-",
    "operating-cashflow-strip",
    "finance-",
    "dashboard-",
    "analytics-figures",
    "advisor-",
    "report|",
    "decisions|",
  ],
  promotions_vouchers: ["decisions|", "advisor-", "dashboard-"],
  customers_reviews: ["decisions|", "dashboard-"],
  decisions_alerts: [
    "decisions|",
    "issued-policies|",
    "dashboard-issues|",
    "advisor-decision-counts|",
    "advisor-action-",
    "advisor-pauses|",
    "advisor-overview|",
    "advisor-health|",
    "report|",
    "forecast",
    "stores-decisions|",
  ],
  cskh: [],
  messages_directives: [
    "conversations|",
    "policies|",
    "issued-policies|",
    "decisions|",
    "dashboard-issues|",
  ],
  org_ops: [
    "stores",
    "dashboard-",
    "analytics-figures",
    "advisor-",
    "report|",
    "products|",
    "inventory-",
  ],
  cms_storefront: ["products|"],
};

export function invalidateRuntimeCachesForDomains(
  domains: readonly string[],
): void {
  if (!domains.length) return;
  const prefixes = new Set<string>();
  let clearAlertsShell = false;
  let clearHealthShell = false;
  let clearAdvisor = false;

  for (const dom of domains) {
    const mapped = DOMAIN_ANSWER_PREFIXES[dom];
    if (mapped) {
      for (const p of mapped) {
        prefixes.add(p);
        if (p.startsWith("advisor-")) clearAdvisor = true;
      }
    }
    if (
      dom === "decisions_alerts" ||
      dom === "cskh" ||
      dom === "messages_directives" ||
      dom === "inventory" ||
      dom === "sales" ||
      dom === "commerce_orders"
    ) {
      clearAlertsShell = true;
    }
    if (dom === "org_ops") {
      clearHealthShell = true;
      clearAlertsShell = true;
    }
  }

  if (prefixes.size > 0) {
    const prefixArr = Array.from(prefixes);
    for (const key of Array.from(answers.keys())) {
      if (prefixArr.some((p) => key.startsWith(p))) {
        answers.delete(key);
      }
    }
  }

  if (clearAdvisor) {
    advisorCache.clear();
    advisorInFlight.clear();
  }

  if (clearAlertsShell || clearHealthShell) {
    for (const key of Array.from(shellCache.keys())) {
      if (
        (clearAlertsShell && key.includes(":alerts-inbox")) ||
        (clearHealthShell && key.startsWith("shell:health"))
      ) {
        shellCache.delete(key);
      }
    }
    for (const key of Array.from(shellInFlight.keys())) {
      if (
        (clearAlertsShell && key.includes(":alerts-inbox")) ||
        (clearHealthShell && key.startsWith("shell:health"))
      ) {
        shellInFlight.delete(key);
      }
    }
  }
}

export function clearAllClientRuntimeCaches(): void {
  forgetAnswers();
  shellCache.clear();
  shellInFlight.clear();
  advisorCache.clear();
  advisorInFlight.clear();
  if (typeof window !== "undefined") {
    try {
      const toRemove: string[] = [];
      for (let i = 0; i < window.sessionStorage.length; i += 1) {
        const key = window.sessionStorage.key(i);
        if (key && key.startsWith("rda.msg.draft.")) {
          toRemove.push(key);
        }
      }
      for (const k of toRemove) {
        window.sessionStorage.removeItem(k);
      }
    } catch {
      // Ignore storage access errors in restricted contexts.
    }
  }
}
