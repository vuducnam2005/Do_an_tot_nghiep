/**
 * Lightweight, strictly user-scoped in-memory cache for AppShell auxiliary probes
 * and Advisor tab responses. Never writes to localStorage/sessionStorage.
 * Cleared immediately on logout, auth redirect, tenant switch, or manual refresh.
 */

interface CacheEntry<T> {
  value: T;
  expiresAt: number;
}

const SHELL_PROBE_TTL_MS = 30_000;
const ADVISOR_CACHE_TTL_MS = 45_000;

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

export function readAdvisorCache<T>(key: string): T | null {
  if (typeof window === "undefined") return null;
  const hit = advisorCache.get(key);
  if (!hit) return null;
  if (Date.now() >= hit.expiresAt) {
    advisorCache.delete(key);
    return null;
  }
  return hit.value as T;
}

export function writeAdvisorCache<T>(
  key: string,
  value: T,
  ttlMs = ADVISOR_CACHE_TTL_MS,
): void {
  if (typeof window === "undefined") return;
  if (advisorCache.size > 60) {
    const oldestKey = advisorCache.keys().next().value;
    if (oldestKey) advisorCache.delete(oldestKey);
  }
  advisorCache.set(key, { value, expiresAt: Date.now() + ttlMs });
}

export function runDeduplicatedAdvisorFetch<T>(
  key: string,
  fetcher: () => Promise<T>,
  options?: { force?: boolean; ttlMs?: number; signal?: AbortSignal },
): Promise<T> {
  if (!options?.force) {
    const cached = readAdvisorCache<T>(key);
    if (cached !== null) {
      return Promise.resolve(cached);
    }
    const pending = advisorInFlight.get(key);
    if (pending) {
      return pending as Promise<T>;
    }
  }

  const req = fetcher()
    .then((res) => {
      writeAdvisorCache(key, res, options?.ttlMs ?? ADVISOR_CACHE_TTL_MS);
      return res;
    })
    .finally(() => {
      if (advisorInFlight.get(key) === req) {
        advisorInFlight.delete(key);
      }
    });

  advisorInFlight.set(key, req);
  if (options?.signal) {
    options.signal.addEventListener(
      "abort",
      () => {
        if (advisorInFlight.get(key) === req) {
          advisorInFlight.delete(key);
        }
      },
      { once: true },
    );
  }
  return req;
}

export function invalidateAdvisorCache(): void {
  advisorCache.clear();
  advisorInFlight.clear();
}

export function clearAllClientRuntimeCaches(): void {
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
