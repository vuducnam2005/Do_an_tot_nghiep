"use client";

import { useEffect, useRef } from "react";
import {
  AUTH_REDIRECT_EVENT,
  handleCentralizedAuthRedirect,
  invalidateShortGetCache,
} from "@/lib/api/client";
import { invalidateRuntimeCachesForDomains } from "@/lib/api/runtime-cache";

export type RealtimeDomain =
  | "sales"
  | "commerce_orders"
  | "inventory"
  | "products_pricing"
  | "purchasing_finance"
  | "promotions_vouchers"
  | "customers_reviews"
  | "decisions_alerts"
  | "cskh"
  | "messages_directives"
  | "org_ops"
  | "cms_storefront";

export type SystemPulseStatus = "connecting" | "live" | "reconnecting" | "offline";

export const ALL_REALTIME_DOMAINS: readonly RealtimeDomain[] = [
  "sales",
  "commerce_orders",
  "inventory",
  "products_pricing",
  "purchasing_finance",
  "promotions_vouchers",
  "customers_reviews",
  "decisions_alerts",
  "cskh",
  "messages_directives",
  "org_ops",
  "cms_storefront",
] as const;

const VALID_DOMAIN_SET = new Set<string>(ALL_REALTIME_DOMAINS);
const PULSE_BROADCAST_CHANNEL = "rda.system.pulse.v1";
const PULSE_STORAGE_KEY = "rda.system.pulse.ping.v1";
const TEARDOWN_GRACE_MS = 2_500;
const FALLBACK_POLL_MS = 12_000;

interface DomainPulseEventPayload {
  seq?: number;
  changed_domains?: string[];
  watermarks?: Record<string, string>;
  ts?: string;
}

interface CrossTabPulsePing {
  senderId: string;
  domains: RealtimeDomain[];
  ts: number;
}

interface PulseSubscriber {
  domains: ReadonlySet<RealtimeDomain>;
  onPulse: (changed: RealtimeDomain[]) => void;
  onStatus?: (status: SystemPulseStatus) => void;
}

interface SingletonPulseState {
  subscribers: Set<PulseSubscriber>;
  status: SystemPulseStatus;
  es: EventSource | null;
  reconnectTimer: number | null;
  teardownTimer: number | null;
  fallbackTimer: number | null;
  attempt: number;
  lastSeq: number;
  lastWatermarks: Record<string, string>;
  senderId: string;
  bc: BroadcastChannel | null;
  hiddenSince: number | null;
  missedWhileHidden: Set<RealtimeDomain>;
  listenersAttached: boolean;
}

const singleton: SingletonPulseState = {
  subscribers: new Set(),
  status: "connecting",
  es: null,
  reconnectTimer: null,
  teardownTimer: null,
  fallbackTimer: null,
  attempt: 0,
  lastSeq: 0,
  lastWatermarks: {},
  senderId: "",
  bc: null,
  hiddenSince: null,
  missedWhileHidden: new Set(),
  listenersAttached: false,
};

function ensureSenderId(): string {
  if (!singleton.senderId) {
    singleton.senderId = `webtab_${Math.random().toString(36).slice(2, 10)}`;
  }
  return singleton.senderId;
}

function setPulseStatus(next: SystemPulseStatus): void {
  if (singleton.status === next) return;
  singleton.status = next;
  singleton.subscribers.forEach((sub) => {
    try {
      sub.onStatus?.(next);
    } catch {
      // Isolate subscriber errors
    }
  });
}

function sanitizeDomains(raw: readonly string[]): RealtimeDomain[] {
  const out: RealtimeDomain[] = [];
  const seen = new Set<string>();
  for (const item of raw) {
    if (VALID_DOMAIN_SET.has(item) && !seen.has(item)) {
      seen.add(item);
      out.push(item as RealtimeDomain);
    }
  }
  return out;
}

function dispatchChangedDomains(rawDomains: readonly string[]): void {
  const domains = sanitizeDomains(rawDomains);
  if (domains.length === 0) return;

  // Always clear stale 10-min runtime caches & 15s shortGetCache BEFORE waking UI hooks!
  invalidateRuntimeCachesForDomains(domains);
  invalidateShortGetCache();

  if (typeof document !== "undefined" && document.visibilityState === "hidden") {
    for (const d of domains) singleton.missedWhileHidden.add(d);
    return;
  }

  singleton.subscribers.forEach((sub) => {
    const matched = domains.filter((d) => sub.domains.has(d));
    if (matched.length > 0) {
      try {
        sub.onPulse(matched);
      } catch {
        // Isolate subscriber errors
      }
    }
  });
}

function stopFallbackTimer(): void {
  if (singleton.fallbackTimer !== null) {
    window.clearInterval(singleton.fallbackTimer);
    singleton.fallbackTimer = null;
  }
}

function startFallbackTimer(): void {
  if (singleton.fallbackTimer !== null || typeof window === "undefined") return;
  singleton.fallbackTimer = window.setInterval(() => {
    if (document.visibilityState === "hidden" || singleton.subscribers.size === 0) return;
    dispatchChangedDomains(ALL_REALTIME_DOMAINS);
  }, FALLBACK_POLL_MS);
}

function closeEventSourceOnly(): void {
  if (singleton.es) {
    singleton.es.close();
    singleton.es = null;
  }
  if (singleton.reconnectTimer !== null) {
    window.clearTimeout(singleton.reconnectTimer);
    singleton.reconnectTimer = null;
  }
}

function connectSingletonStream(): void {
  if (
    typeof window === "undefined" ||
    typeof EventSource === "undefined" ||
    singleton.subscribers.size === 0 ||
    singleton.es !== null
  ) {
    return;
  }

  if (singleton.reconnectTimer !== null) {
    window.clearTimeout(singleton.reconnectTimer);
    singleton.reconnectTimer = null;
  }

  setPulseStatus(singleton.attempt === 0 ? "connecting" : "reconnecting");
  const source = new EventSource("/api/v1/realtime/pulse/stream", {
    withCredentials: true,
  });
  singleton.es = source;

  source.addEventListener("ready", (ev: MessageEvent) => {
    if (singleton.es !== source) return;
    singleton.attempt = 0;
    stopFallbackTimer();
    setPulseStatus("live");
    try {
      const parsed = JSON.parse(String(ev.data || "{}")) as DomainPulseEventPayload;
      if (typeof parsed.seq === "number") singleton.lastSeq = parsed.seq;
      if (parsed.watermarks && typeof parsed.watermarks === "object") {
        // If reconnecting and watermarks moved while disconnected, dispatch delta immediately!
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
      // Ignore malformed handshake JSON
    }
  });

  source.addEventListener("domain_pulse", (ev: MessageEvent) => {
    if (singleton.es !== source) return;
    singleton.attempt = 0;
    stopFallbackTimer();
    setPulseStatus("live");
    try {
      const parsed = JSON.parse(String(ev.data || "{}")) as DomainPulseEventPayload;
      if (typeof parsed.seq === "number") singleton.lastSeq = parsed.seq;
      if (parsed.watermarks && typeof parsed.watermarks === "object") {
        singleton.lastWatermarks = { ...parsed.watermarks };
      }
      if (Array.isArray(parsed.changed_domains) && parsed.changed_domains.length > 0) {
        dispatchChangedDomains(parsed.changed_domains);
      }
    } catch {
      dispatchChangedDomains(ALL_REALTIME_DOMAINS);
    }
  });

  source.addEventListener("session_revoked", () => {
    if (singleton.es !== source) return;
    closeEventSourceOnly();
    stopFallbackTimer();
    setPulseStatus("offline");
    singleton.lastWatermarks = {};
    handleCentralizedAuthRedirect(401, "AUTHENTICATION_REQUIRED");
  });

  source.onerror = () => {
    if (singleton.es !== source) return;
    closeEventSourceOnly();
    if (singleton.subscribers.size === 0) return;
    singleton.attempt += 1;
    setPulseStatus("reconnecting");
    startFallbackTimer();
    const base = Math.min(20_000, 1_200 * Math.pow(1.7, Math.min(singleton.attempt - 1, 5)));
    const delayMs = Math.round(base * 0.75 + Math.random() * base * 0.25);
    singleton.reconnectTimer = window.setTimeout(() => {
      singleton.reconnectTimer = null;
      connectSingletonStream();
    }, delayMs);
  };
}

function handleVisibilityChange(): void {
  if (typeof document === "undefined") return;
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
    dispatchChangedDomains(missed);
  } else if (hiddenDuration > 20_000) {
    dispatchChangedDomains(ALL_REALTIME_DOMAINS);
  }
}

function handleOnline(): void {
  if (singleton.subscribers.size === 0) return;
  if (!singleton.es) {
    if (singleton.reconnectTimer !== null) {
      window.clearTimeout(singleton.reconnectTimer);
      singleton.reconnectTimer = null;
    }
    singleton.attempt = 0;
    connectSingletonStream();
  }
}

function handleCrossTabMessage(ping: CrossTabPulsePing | null): void {
  if (!ping || ping.senderId === ensureSenderId() || !Array.isArray(ping.domains)) {
    return;
  }
  dispatchChangedDomains(ping.domains);
}

function handleStoragePing(ev: StorageEvent): void {
  if (ev.key !== PULSE_STORAGE_KEY || !ev.newValue) return;
  try {
    handleCrossTabMessage(JSON.parse(ev.newValue) as CrossTabPulsePing);
  } catch {
    // Ignore malformed storage payload
  }
}

function teardownSingletonCompletely(): void {
  if (singleton.teardownTimer !== null) {
    window.clearTimeout(singleton.teardownTimer);
    singleton.teardownTimer = null;
  }
  closeEventSourceOnly();
  stopFallbackTimer();
  singleton.attempt = 0;
  singleton.lastWatermarks = {};
  singleton.missedWhileHidden.clear();
  if (singleton.bc) {
    try {
      singleton.bc.close();
    } catch {
      // Ignore
    }
    singleton.bc = null;
  }
  if (singleton.listenersAttached && typeof window !== "undefined") {
    singleton.listenersAttached = false;
    document.removeEventListener("visibilitychange", handleVisibilityChange);
    window.removeEventListener("online", handleOnline);
    window.removeEventListener("storage", handleStoragePing);
    window.removeEventListener(AUTH_REDIRECT_EVENT, teardownSingletonCompletely);
    window.removeEventListener("pagehide", teardownSingletonCompletely);
  }
  setPulseStatus("connecting");
}

function attachGlobalListeners(): void {
  if (singleton.listenersAttached || typeof window === "undefined") return;
  singleton.listenersAttached = true;
  ensureSenderId();

  if (typeof BroadcastChannel !== "undefined" && !singleton.bc) {
    try {
      const bc = new BroadcastChannel(PULSE_BROADCAST_CHANNEL);
      bc.onmessage = (ev: MessageEvent) => {
        handleCrossTabMessage((ev.data ?? null) as CrossTabPulsePing | null);
      };
      singleton.bc = bc;
    } catch {
      singleton.bc = null;
    }
  }

  document.addEventListener("visibilitychange", handleVisibilityChange);
  window.addEventListener("online", handleOnline);
  window.addEventListener("storage", handleStoragePing);
  window.addEventListener(AUTH_REDIRECT_EVENT, teardownSingletonCompletely);
  window.addEventListener("pagehide", teardownSingletonCompletely);
}

/**
 * Subscribe imperatively to the tab-wide singleton `/api/v1/realtime/pulse/stream` connection.
 */
export function subscribeRealtimeDomains(
  domains: readonly RealtimeDomain[],
  onPulse: (changed: RealtimeDomain[]) => void,
  onStatus?: (status: SystemPulseStatus) => void,
): () => void {
  if (typeof window === "undefined") {
    return () => {};
  }

  if (singleton.teardownTimer !== null) {
    window.clearTimeout(singleton.teardownTimer);
    singleton.teardownTimer = null;
  }

  const subscriber: PulseSubscriber = {
    domains: new Set(domains),
    onPulse,
    onStatus,
  };
  singleton.subscribers.add(subscriber);
  subscriber.onStatus?.(singleton.status);
  attachGlobalListeners();
  connectSingletonStream();

  return () => {
    singleton.subscribers.delete(subscriber);
    if (singleton.subscribers.size === 0 && singleton.teardownTimer === null) {
      // Keep the single SSE socket warm across fast client-side route transitions
      singleton.teardownTimer = window.setTimeout(() => {
        singleton.teardownTimer = null;
        if (singleton.subscribers.size === 0) {
          teardownSingletonCompletely();
        }
      }, TEARDOWN_GRACE_MS);
    }
  };
}

/**
 * Broadcast an immediate local & cross-tab domain mutation hint after a user action in this tab.
 */
export function notifyLocalRealtimeMutation(
  domains: readonly RealtimeDomain[],
): void {
  if (typeof window === "undefined") return;
  const clean = sanitizeDomains(domains);
  if (clean.length === 0) return;

  dispatchChangedDomains(clean);

  const ping: CrossTabPulsePing = {
    senderId: ensureSenderId(),
    domains: clean,
    ts: Date.now(),
  };
  try {
    singleton.bc?.postMessage(ping);
  } catch {
    // Ignore closed channel
  }
  try {
    window.localStorage.setItem(PULSE_STORAGE_KEY, JSON.stringify(ping));
  } catch {
    // Ignore storage quota/privacy restrictions
  }
}

export interface UseRealtimeDomainsOptions {
  enabled?: boolean;
  /** Trailing coalescing window in ms (default: 300ms) so bursts merge into 1 silent refresh. */
  debounceMs?: number;
}

/**
 * React hook subscribing to one or more RealtimeDomains over the tab's single shared SSE stream,
 * with automatic 300ms trailing burst coalescing and zero skeleton flashes.
 */
export function useRealtimeDomains(
  domains: readonly RealtimeDomain[],
  onPulse: (changed: RealtimeDomain[]) => void,
  options?: UseRealtimeDomainsOptions,
): void {
  const enabled = options?.enabled ?? true;
  const debounceMs = options?.debounceMs ?? 300;
  const cbRef = useRef(onPulse);
  const domainsKey = domains.slice().sort().join(",");

  useEffect(() => {
    cbRef.current = onPulse;
  }, [onPulse]);

  useEffect(() => {
    if (!enabled || !domainsKey) return;
    const domainList = domainsKey.split(",").filter(Boolean) as RealtimeDomain[];
    const pending = new Set<RealtimeDomain>();
    let timerId: number | null = null;

    const flush = () => {
      timerId = null;
      if (pending.size === 0) return;
      const batch = Array.from(pending);
      pending.clear();
      cbRef.current(batch);
    };

    const unsubscribe = subscribeRealtimeDomains(domainList, (changed) => {
      for (const d of changed) pending.add(d);
      if (debounceMs <= 0) {
        flush();
        return;
      }
      if (timerId !== null) {
        window.clearTimeout(timerId);
      }
      timerId = window.setTimeout(flush, debounceMs);
    });

    return () => {
      unsubscribe();
      if (timerId !== null) {
        window.clearTimeout(timerId);
        timerId = null;
      }
      pending.clear();
    };
  }, [enabled, domainsKey, debounceMs]);
}
