"use client";

export type StorefrontRealtimeDomain =
  | "catalog_stock"
  | "vouchers_promos"
  | "stores_cms"
  | "reviews_public"
  | "customer_cart"
  | "customer_orders"
  | "customer_vouchers_loyalty"
  | "customer_cskh";

export type StorefrontPulseStatus =
  | "connecting"
  | "live"
  | "reconnecting"
  | "offline";

export const ALL_STOREFRONT_REALTIME_DOMAINS: readonly StorefrontRealtimeDomain[] = [
  "catalog_stock",
  "vouchers_promos",
  "stores_cms",
  "reviews_public",
  "customer_cart",
  "customer_orders",
  "customer_vouchers_loyalty",
  "customer_cskh",
];

const VALID_DOMAIN_SET = new Set<string>(ALL_STOREFRONT_REALTIME_DOMAINS);
const STREAM_URL = "/api/storefront/realtime/stream";
const BC_CHANNEL_NAME = "sf.realtime.pulse.v1";
const STORAGE_PING_KEY = "sf.realtime.pulse.ping.v1";
const GRACE_DISCONNECT_MS = 2_500;

interface StorefrontPulseEventPayload {
  seq?: number;
  changed_domains?: string[];
  watermarks?: Record<string, string>;
  authenticated?: boolean;
  session_expired?: boolean;
  ts?: string;
}

interface CrossTabPulsePing {
  senderId: string;
  authKey: string;
  domains: StorefrontRealtimeDomain[];
  seq: number;
  ts: number;
}

interface DomainSubscriber {
  id: number;
  domains: ReadonlySet<StorefrontRealtimeDomain>;
  onInvalidate: (changed: StorefrontRealtimeDomain[]) => void;
  onStatusChange?: (status: StorefrontPulseStatus) => void;
}

interface SingletonState {
  tabId: string;
  authKey: string;
  es: EventSource | null;
  status: StorefrontPulseStatus;
  attempt: number;
  lastSeq: number;
  lastWatermarks: Record<string, string>;
  subscribers: Map<number, DomainSubscriber>;
  sessionExpireListeners: Set<() => void>;
  nextSubId: number;
  reconnectTimer: number | null;
  graceCloseTimer: number | null;
  fallbackPollTimer: number | null;
  bc: BroadcastChannel | null;
  globalsBound: boolean;
  hiddenSince: number | null;
  missedWhileHidden: Set<StorefrontRealtimeDomain>;
  beforeInvalidateHooks: Set<(domains: ReadonlySet<StorefrontRealtimeDomain>) => void>;
}

const singleton: SingletonState = {
  tabId: `sfrt_${Math.random().toString(36).slice(2, 10)}`,
  authKey: "__boot__",
  es: null,
  status: "offline",
  attempt: 0,
  lastSeq: 0,
  lastWatermarks: {},
  subscribers: new Map(),
  sessionExpireListeners: new Set(),
  nextSubId: 1,
  reconnectTimer: null,
  graceCloseTimer: null,
  fallbackPollTimer: null,
  bc: null,
  globalsBound: false,
  hiddenSince: null,
  missedWhileHidden: new Set(),
  beforeInvalidateHooks: new Set(),
};

function setStatus(next: StorefrontPulseStatus): void {
  if (singleton.status === next) return;
  singleton.status = next;
  for (const sub of singleton.subscribers.values()) {
    sub.onStatusChange?.(next);
  }
}

function normalizeDomains(raw: readonly string[]): StorefrontRealtimeDomain[] {
  const out: StorefrontRealtimeDomain[] = [];
  const seen = new Set<StorefrontRealtimeDomain>();
  for (const item of raw) {
    if (VALID_DOMAIN_SET.has(item)) {
      const d = item as StorefrontRealtimeDomain;
      if (!seen.has(d)) {
        seen.add(d);
        out.push(d);
      }
    }
  }
  return out;
}

export function registerStorefrontCacheInvalidator(
  fn: (domains: ReadonlySet<StorefrontRealtimeDomain>) => void,
): () => void {
  singleton.beforeInvalidateHooks.add(fn);
  return () => {
    singleton.beforeInvalidateHooks.delete(fn);
  };
}

export function subscribeStorefrontSessionExpired(listener: () => void): () => void {
  singleton.sessionExpireListeners.add(listener);
  return () => {
    singleton.sessionExpireListeners.delete(listener);
  };
}

function notifySessionExpired(): void {
  for (const fn of singleton.sessionExpireListeners) {
    try {
      fn();
    } catch {
      // Isolate listener errors
    }
  }
}

function dispatchChangedDomains(
  rawDomains: readonly string[],
  options?: { fromCrossTab?: boolean },
): void {
  const changed = normalizeDomains(rawDomains);
  if (changed.length === 0) return;

  const domainSet = new Set<StorefrontRealtimeDomain>(changed);
  for (const hook of singleton.beforeInvalidateHooks) {
    try {
      hook(domainSet);
    } catch {
      // Never block subscribers if a cache invalidator throws
    }
  }

  if (typeof document !== "undefined" && document.visibilityState === "hidden") {
    for (const d of changed) {
      singleton.missedWhileHidden.add(d);
    }
  }

  for (const sub of singleton.subscribers.values()) {
    const matched = changed.filter((d) => sub.domains.has(d));
    if (matched.length > 0) {
      try {
        sub.onInvalidate(matched);
      } catch {
        // Isolate subscriber callback errors
      }
    }
  }

  if (!options?.fromCrossTab && typeof window !== "undefined") {
    const ping: CrossTabPulsePing = {
      senderId: singleton.tabId,
      authKey: singleton.authKey,
      domains: changed,
      seq: singleton.lastSeq,
      ts: Date.now(),
    };
    try {
      singleton.bc?.postMessage(ping);
    } catch {
      // Ignore closed BroadcastChannel
    }
    try {
      window.localStorage.setItem(STORAGE_PING_KEY, JSON.stringify(ping));
    } catch {
      // Ignore private storage quota
    }
  }
}

function closeEventSourceOnly(): void {
  if (singleton.es) {
    singleton.es.close();
    singleton.es = null;
  }
  if (singleton.reconnectTimer !== null && typeof window !== "undefined") {
    window.clearTimeout(singleton.reconnectTimer);
    singleton.reconnectTimer = null;
  }
}

function stopFallbackTimer(): void {
  if (singleton.fallbackPollTimer !== null && typeof window !== "undefined") {
    window.clearInterval(singleton.fallbackPollTimer);
    singleton.fallbackPollTimer = null;
  }
}

function startFallbackTimer(): void {
  if (typeof window === "undefined" || singleton.fallbackPollTimer !== null) return;
  singleton.fallbackPollTimer = window.setInterval(() => {
    if (typeof document !== "undefined" && document.visibilityState === "hidden") return;
    if (singleton.subscribers.size === 0) {
      stopFallbackTimer();
      return;
    }
    dispatchChangedDomains(ALL_STOREFRONT_REALTIME_DOMAINS, { fromCrossTab: true });
  }, 15_000);
}

function connectSingletonStream(): void {
  if (typeof window === "undefined" || typeof EventSource === "undefined") return;
  if (singleton.subscribers.size === 0) return;
  if (singleton.es) return;

  if (singleton.reconnectTimer !== null) {
    window.clearTimeout(singleton.reconnectTimer);
    singleton.reconnectTimer = null;
  }

  setStatus(singleton.attempt === 0 ? "connecting" : "reconnecting");
  const source = new EventSource(STREAM_URL, { withCredentials: true });
  singleton.es = source;

  source.addEventListener("ready", (ev: MessageEvent) => {
    if (singleton.es !== source) return;
    singleton.attempt = 0;
    stopFallbackTimer();
    setStatus("live");
    try {
      const parsed = JSON.parse(String(ev.data || "{}")) as StorefrontPulseEventPayload;
      if (typeof parsed.seq === "number") singleton.lastSeq = parsed.seq;
      if (parsed.session_expired && singleton.authKey !== "__guest__" && singleton.authKey !== "__boot__") {
        notifySessionExpired();
      }
      if (parsed.watermarks && typeof parsed.watermarks === "object") {
        const prev = singleton.lastWatermarks;
        const hadPrev = Object.keys(prev).length > 0;
        const drifted: string[] = [];
        if (hadPrev) {
          for (const [dom, wm] of Object.entries(parsed.watermarks)) {
            if (prev[dom] && prev[dom] !== wm) {
              drifted.push(dom);
            }
          }
        }
        singleton.lastWatermarks = { ...parsed.watermarks };
        if (drifted.length > 0) {
          dispatchChangedDomains(drifted);
        }
      }
    } catch {
      // Ignore malformed ready payload
    }
  });

  source.addEventListener("domain_pulse", (ev: MessageEvent) => {
    if (singleton.es !== source) return;
    singleton.attempt = 0;
    stopFallbackTimer();
    setStatus("live");
    try {
      const parsed = JSON.parse(String(ev.data || "{}")) as StorefrontPulseEventPayload;
      if (typeof parsed.seq === "number") singleton.lastSeq = parsed.seq;
      if (parsed.watermarks && typeof parsed.watermarks === "object") {
        singleton.lastWatermarks = { ...parsed.watermarks };
      }
      if (Array.isArray(parsed.changed_domains) && parsed.changed_domains.length > 0) {
        dispatchChangedDomains(parsed.changed_domains);
      }
    } catch {
      dispatchChangedDomains(ALL_STOREFRONT_REALTIME_DOMAINS);
    }
  });

  source.addEventListener("session_revoked", () => {
    if (singleton.es !== source) return;
    closeEventSourceOnly();
    singleton.lastWatermarks = {};
    notifySessionExpired();
    // Reconnect immediately as anonymous guest so public catalog/voucher SSE continues seamlessly
    singleton.authKey = "__guest__";
    if (singleton.subscribers.size > 0) {
      singleton.reconnectTimer = window.setTimeout(() => {
        singleton.reconnectTimer = null;
        connectSingletonStream();
      }, 150);
    }
  });

  source.onerror = () => {
    if (singleton.es !== source) return;
    closeEventSourceOnly();
    if (singleton.subscribers.size === 0) return;
    singleton.attempt += 1;
    setStatus("reconnecting");
    startFallbackTimer();
    const base = Math.min(20_000, 1_200 * Math.pow(1.7, Math.min(singleton.attempt - 1, 5)));
    const delayMs = Math.round(base * 0.75 + Math.random() * base * 0.25);
    singleton.reconnectTimer = window.setTimeout(() => {
      singleton.reconnectTimer = null;
      connectSingletonStream();
    }, delayMs);
  };
}

function handleCrossTabPing(ping: CrossTabPulsePing | null): void {
  if (!ping || ping.senderId === singleton.tabId || !Array.isArray(ping.domains)) return;
  const publicOnly = ping.domains.filter(
    (d) => !d.startsWith("customer_") || ping.authKey === singleton.authKey,
  );
  if (publicOnly.length > 0) {
    dispatchChangedDomains(publicOnly, { fromCrossTab: true });
  }
}

function bindGlobalListeners(): void {
  if (singleton.globalsBound || typeof window === "undefined") return;
  singleton.globalsBound = true;

  if (typeof BroadcastChannel !== "undefined") {
    try {
      const bc = new BroadcastChannel(BC_CHANNEL_NAME);
      singleton.bc = bc;
      bc.onmessage = (ev: MessageEvent) => {
        handleCrossTabPing((ev.data ?? null) as CrossTabPulsePing | null);
      };
    } catch {
      singleton.bc = null;
    }
  }

  window.addEventListener("storage", (ev: StorageEvent) => {
    if (ev.key !== STORAGE_PING_KEY || !ev.newValue) return;
    try {
      handleCrossTabPing(JSON.parse(ev.newValue) as CrossTabPulsePing);
    } catch {
      // Ignore malformed storage JSON
    }
  });

  window.addEventListener("online", () => {
    if (singleton.subscribers.size > 0 && !singleton.es && singleton.reconnectTimer === null) {
      singleton.attempt = 0;
      connectSingletonStream();
    }
  });

  if (typeof document !== "undefined") {
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "hidden") {
        singleton.hiddenSince = Date.now();
        return;
      }
      const hiddenDuration =
        singleton.hiddenSince !== null ? Date.now() - singleton.hiddenSince : 0;
      singleton.hiddenSince = null;

      if (singleton.subscribers.size > 0 && !singleton.es && singleton.reconnectTimer === null) {
        singleton.attempt = 0;
        connectSingletonStream();
      }

      if (singleton.missedWhileHidden.size > 0) {
        const missed = Array.from(singleton.missedWhileHidden);
        singleton.missedWhileHidden.clear();
        dispatchChangedDomains(missed, { fromCrossTab: true });
      } else if (hiddenDuration > 20_000) {
        dispatchChangedDomains(ALL_STOREFRONT_REALTIME_DOMAINS, { fromCrossTab: true });
      }
    });
  }
}

/**
 * Updates the active session identity (`customer_id` or `"__guest__"`).
 * When auth transitions (login / logout), cleanly cycles the single EventSource
 * so personal `customer_*` domains immediately attach or detach.
 */
export function setStorefrontRealtimeAuthKey(nextAuthKey: string): void {
  const normalized = nextAuthKey.trim() || "__guest__";
  const prev = singleton.authKey;
  if (prev === normalized) return;
  singleton.authKey = normalized;
  if (prev === "__boot__") return;

  singleton.lastWatermarks = {};
  singleton.attempt = 0;
  closeEventSourceOnly();
  if (singleton.subscribers.size > 0) {
    connectSingletonStream();
  }
}

export function emitLocalStorefrontPulse(domains: readonly StorefrontRealtimeDomain[]): void {
  dispatchChangedDomains(domains);
}

export function subscribeStorefrontRealtimeDomains(
  domains: readonly StorefrontRealtimeDomain[],
  onInvalidate: (changed: StorefrontRealtimeDomain[]) => void,
  onStatusChange?: (status: StorefrontPulseStatus) => void,
): () => void {
  if (typeof window === "undefined") {
    return () => {};
  }
  bindGlobalListeners();
  if (singleton.graceCloseTimer !== null) {
    window.clearTimeout(singleton.graceCloseTimer);
    singleton.graceCloseTimer = null;
  }

  const id = singleton.nextSubId++;
  const domainSet = new Set<StorefrontRealtimeDomain>(domains);
  singleton.subscribers.set(id, {
    id,
    domains: domainSet,
    onInvalidate,
    onStatusChange,
  });

  onStatusChange?.(singleton.status === "offline" ? "connecting" : singleton.status);
  if (!singleton.es && singleton.reconnectTimer === null) {
    connectSingletonStream();
  }

  return () => {
    singleton.subscribers.delete(id);
    if (singleton.subscribers.size === 0 && singleton.graceCloseTimer === null) {
      singleton.graceCloseTimer = window.setTimeout(() => {
        singleton.graceCloseTimer = null;
        if (singleton.subscribers.size === 0) {
          closeEventSourceOnly();
          stopFallbackTimer();
          setStatus("offline");
        }
      }, GRACE_DISCONNECT_MS);
    }
  };
}
