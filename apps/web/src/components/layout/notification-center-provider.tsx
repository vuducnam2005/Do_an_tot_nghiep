"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  clearSeenPulseSignaturesForUser,
  evaluateAlertPulseTransition,
  readSeenPulseSignature,
  writeSeenPulseSignature,
  type AlertPulseLevel,
  type AlertPulseSnapshot,
} from "@/components/alerts/alert-pulse";
import { API_STATUS_REFRESH_EVENT } from "@/components/layout/api-status-badge";
import { useMessagingRealtime } from "@/components/messaging/messaging-realtime-provider";
import {
  AUTH_REDIRECT_EVENT,
  fetchNavigationNotificationSummary,
  NOTIFICATIONS_REFRESH_EVENT,
} from "@/lib/api/client";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import type { AuthUserPublic } from "@/types/auth";
import type { NavigationNotificationSummaryResponse } from "@/types/alerts";

export type NotificationSyncStatus = "IDLE" | "SYNCED" | "SYNCING" | "DEGRADED";

export interface NotificationCenterContextValue {
  summary: NavigationNotificationSummaryResponse | null;
  syncStatus: NotificationSyncStatus;
  /** Active gentle pulse level for newly arrived unread unacknowledged alerts. */
  alertPulseLevel: AlertPulseLevel;
  /** Stable key identifying the active alert pulse episode (prevents re-render restarts). */
  alertPulseKey: string | null;
  /** Effective unread internal messages count (synced with SSE + summary). */
  unreadMessagesCount: number;
  unreadConversationsCount: number;
  unackedAnnouncementsCount: number;
  /** Refresh authoritative counts from Backend and notify sibling tabs of the same user. */
  refreshSummary: (options?: { broadcast?: boolean }) => Promise<void>;
  /** Broadcast a lightweight sync hint to other tabs of the same user after mutations. */
  broadcastMutation: (domain?: string) => void;
}

const DEFAULT_CONTEXT: NotificationCenterContextValue = {
  summary: null,
  syncStatus: "IDLE",
  alertPulseLevel: "none",
  alertPulseKey: null,
  unreadMessagesCount: 0,
  unreadConversationsCount: 0,
  unackedAnnouncementsCount: 0,
  refreshSummary: async () => {},
  broadcastMutation: () => {},
};

const NotificationCenterContext =
  createContext<NotificationCenterContextValue>(DEFAULT_CONTEXT);

const CROSS_TAB_CHANNEL = "rda.notifications.sync.v1";
const CROSS_TAB_STORAGE_KEY = "rda.notifications.ping.v1";
const BASE_POLL_MS = 45_000;
const MAX_BACKOFF_MS = 180_000;
const PULSE_CYCLE_SETTLE_MS = 6_200;

// Shared in-tab store keyed by userId so separate Next.js route-layout AppShell mounts
// never flash stale badge counts when navigating between routes (cleared immediately on logout/switch).
interface SharedUserNotificationCache {
  userId: number;
  summary: NavigationNotificationSummaryResponse;
}
let sharedNotificationCache: SharedUserNotificationCache | null = null;
const sharedStoreListeners = new Set<
  (next: NavigationNotificationSummaryResponse | null, userId: number) => void
>();

export function clearNotificationCenterMemoryCache(): void {
  sharedNotificationCache = null;
  sharedStoreListeners.forEach((fn) => {
    try {
      fn(null, -1);
    } catch {
      // isolate listener errors
    }
  });
}

function writeSharedNotificationCache(
  userId: number,
  summary: NavigationNotificationSummaryResponse,
): void {
  sharedNotificationCache = { userId, summary };
  sharedStoreListeners.forEach((fn) => {
    try {
      fn(summary, userId);
    } catch {
      // isolate listener errors
    }
  });
}

interface CrossTabPing {
  userId: number;
  domain: string;
  ts: number;
  senderId: string;
}

function toPulseSnapshot(
  summary: NavigationNotificationSummaryResponse | null,
): AlertPulseSnapshot | null {
  if (!summary || !summary.alerts.can_view) {
    return null;
  }
  const a = summary.alerts;
  return {
    unreadCount: a.unread_count,
    unreadCriticalCount: a.unread_critical_count,
    unreadWarningCount: a.unread_warning_count,
    activeOpenCount: a.active_open_count,
    highestUnreadSeverity: a.highest_unread_severity,
    latestUnreadAlertId: a.latest_unread_alert_id,
    latestUnreadAlertAt: a.latest_unread_alert_at,
  };
}

export function useNotificationCenter(): NotificationCenterContextValue {
  return useContext(NotificationCenterContext);
}

export function NotificationCenterProvider({
  user,
  children,
}: {
  user: AuthUserPublic;
  children: React.ReactNode;
}) {
  const messaging = useMessagingRealtime();
  const [summary, setSummary] =
    useState<NavigationNotificationSummaryResponse | null>(() =>
      sharedNotificationCache && sharedNotificationCache.userId === user.id
        ? sharedNotificationCache.summary
        : null,
    );
  const [syncStatus, setSyncStatus] = useState<NotificationSyncStatus>(() =>
    sharedNotificationCache && sharedNotificationCache.userId === user.id
      ? "SYNCED"
      : "IDLE",
  );
  const [alertPulseLevel, setAlertPulseLevel] =
    useState<AlertPulseLevel>("none");
  const [alertPulseKey, setAlertPulseKey] = useState<string | null>(null);

  const tabSenderIdRef = useRef<string>("");
  const activeUserIdRef = useRef<number>(user.id);
  const inFlightAbortRef = useRef<AbortController | null>(null);
  const pollTimerRef = useRef<number | null>(null);
  const pulseSettleTimerRef = useRef<number | null>(null);
  const failureCountRef = useRef<number>(0);
  const seenPulseSigRef = useRef<string | null>(null);
  const lastNamespaceRef = useRef<string>("default");
  const channelRef = useRef<BroadcastChannel | null>(null);

  const clearPulseTimer = useCallback(() => {
    if (pulseSettleTimerRef.current !== null) {
      window.clearTimeout(pulseSettleTimerRef.current);
      pulseSettleTimerRef.current = null;
    }
  }, []);

  const broadcastMutation = useCallback(
    (domain = "all") => {
      if (typeof window === "undefined") {
        return;
      }
      const ping: CrossTabPing = {
        userId: activeUserIdRef.current,
        domain,
        ts: Date.now(),
        senderId: tabSenderIdRef.current,
      };
      try {
        channelRef.current?.postMessage(ping);
      } catch {
        // Ignore closed BroadcastChannel errors.
      }
      try {
        window.localStorage.setItem(CROSS_TAB_STORAGE_KEY, JSON.stringify(ping));
      } catch {
        // Ignore private-mode storage failures.
      }
    },
    [],
  );

  const applyPulseEvaluation = useCallback(
    (next: NavigationNotificationSummaryResponse) => {
      const ns = next.source_namespace || "default";
      lastNamespaceRef.current = ns;
      const storedSeen =
        seenPulseSigRef.current ?? readSeenPulseSignature(next.user_id, ns);
      const decision = evaluateAlertPulseTransition(
        storedSeen,
        toPulseSnapshot(next),
      );

      if (!decision.signature) {
        // Alert was read, acknowledged, snoozed, or resolved -> stop pulsing immediately!
        clearPulseTimer();
        seenPulseSigRef.current = null;
        writeSeenPulseSignature(next.user_id, ns, null);
        setAlertPulseLevel("none");
        setAlertPulseKey(null);
        return;
      }

      if (decision.shouldTrigger) {
        seenPulseSigRef.current = decision.nextSeenSignature;
        writeSeenPulseSignature(next.user_id, ns, decision.nextSeenSignature);
        setAlertPulseLevel(decision.pulseLevel);
        setAlertPulseKey(decision.signature);
        clearPulseTimer();
        // After 3 soft cycles (~5.4s-6s), settle to static red badge to prevent eye fatigue.
        pulseSettleTimerRef.current = window.setTimeout(() => {
          pulseSettleTimerRef.current = null;
          setAlertPulseLevel("none");
        }, PULSE_CYCLE_SETTLE_MS);
      } else {
        seenPulseSigRef.current = decision.nextSeenSignature;
      }
    },
    [clearPulseTimer],
  );

  const fetchSummaryInternal = useCallback(
    async (options?: { broadcast?: boolean }) => {
      const targetUserId = user.id;
      inFlightAbortRef.current?.abort();
      const controller = new AbortController();
      inFlightAbortRef.current = controller;
      setSyncStatus((prev) => (prev === "IDLE" ? "SYNCING" : prev));

      try {
        const res = await fetchNavigationNotificationSummary(controller.signal);
        if (controller.signal.aborted || activeUserIdRef.current !== targetUserId) {
          return;
        }
        // Strict user-isolation guard: ignore mismatched user payload on fast account swap.
        if (res.user_id !== targetUserId) {
          return;
        }
        failureCountRef.current = 0;
        writeSharedNotificationCache(targetUserId, res);
        setSummary(res);
        setSyncStatus("SYNCED");
        applyPulseEvaluation(res);
        if (options?.broadcast) {
          broadcastMutation("summary");
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        if (activeUserIdRef.current !== targetUserId) {
          return;
        }
        // Offline / transient network error: NEVER reset existing counts to 0!
        failureCountRef.current += 1;
        setSyncStatus("DEGRADED");
      }
    },
    [applyPulseEvaluation, broadcastMutation, user.id],
  );

  // Lifecycle effect (provider is keyed by user.id in AppShell for clean reset on user switch)
  useEffect(() => {
    if (!tabSenderIdRef.current) {
      tabSenderIdRef.current = `tab_${Math.random().toString(36).slice(2, 10)}`;
    }
    activeUserIdRef.current = user.id;
    inFlightAbortRef.current?.abort();
    clearPulseTimer();
    failureCountRef.current = 0;
    seenPulseSigRef.current = null;

    let disposed = false;

    const scheduleNextPoll = () => {
      if (pollTimerRef.current !== null) {
        window.clearTimeout(pollTimerRef.current);
        pollTimerRef.current = null;
      }
      if (disposed || document.visibilityState !== "visible") {
        return;
      }
      const backoffFactor = Math.pow(2, Math.min(failureCountRef.current, 2));
      const delayMs = Math.min(MAX_BACKOFF_MS, BASE_POLL_MS * backoffFactor);
      pollTimerRef.current = window.setTimeout(() => {
        pollTimerRef.current = null;
        if (!disposed && document.visibilityState === "visible") {
          void fetchSummaryInternal().finally(() => {
            if (!disposed) {
              scheduleNextPoll();
            }
          });
        }
      }, delayMs);
    };

    // Initial load (deferred microtask avoids synchronous setState inside effect body)
    void Promise.resolve()
      .then(() => fetchSummaryInternal())
      .finally(() => {
        if (!disposed) {
          scheduleNextPoll();
        }
      });

    const onLocalRefresh = () => {
      if (disposed) {
        return;
      }
      void fetchSummaryInternal({ broadcast: true }).finally(() => {
        if (!disposed) {
          scheduleNextPoll();
        }
      });
    };

    const onVisibility = () => {
      if (disposed) {
        return;
      }
      if (document.visibilityState === "visible") {
        void fetchSummaryInternal().finally(() => {
          if (!disposed) {
            scheduleNextPoll();
          }
        });
      } else if (pollTimerRef.current !== null) {
        // Pause background polling when tab is hidden to save CPU & battery.
        window.clearTimeout(pollTimerRef.current);
        pollTimerRef.current = null;
      }
    };

    const onOnline = () => {
      if (!disposed) {
        failureCountRef.current = 0;
        void fetchSummaryInternal().finally(() => {
          if (!disposed) {
            scheduleNextPoll();
          }
        });
      }
    };

    const onSessionReset = () => {
      inFlightAbortRef.current?.abort();
      clearPulseTimer();
      clearNotificationCenterMemoryCache();
      clearSeenPulseSignaturesForUser(user.id);
      seenPulseSigRef.current = null;
      setSummary(null);
      setAlertPulseLevel("none");
      setAlertPulseKey(null);
      setSyncStatus("IDLE");
    };

    const onSharedStoreUpdate = (
      nextSummary: NavigationNotificationSummaryResponse | null,
      uid: number,
    ) => {
      if (disposed) {
        return;
      }
      if (nextSummary === null) {
        setSummary(null);
        setAlertPulseLevel("none");
        setAlertPulseKey(null);
        return;
      }
      if (uid === user.id) {
        setSummary(nextSummary);
        setSyncStatus("SYNCED");
        applyPulseEvaluation(nextSummary);
      }
    };
    sharedStoreListeners.add(onSharedStoreUpdate);

    const handleCrossTabPing = (ping: CrossTabPing | null) => {
      if (
        disposed ||
        !ping ||
        ping.senderId === tabSenderIdRef.current ||
        ping.userId !== user.id
      ) {
        return;
      }
      void fetchSummaryInternal();
      if (ping.domain === "messages" || ping.domain === "all") {
        void messaging.refreshCounts();
      }
    };

    let bc: BroadcastChannel | null = null;
    if (typeof BroadcastChannel !== "undefined") {
      try {
        bc = new BroadcastChannel(CROSS_TAB_CHANNEL);
        channelRef.current = bc;
        bc.onmessage = (ev: MessageEvent) => {
          handleCrossTabPing((ev.data ?? null) as CrossTabPing | null);
        };
      } catch {
        bc = null;
        channelRef.current = null;
      }
    }

    const onStorage = (ev: StorageEvent) => {
      if (ev.key !== CROSS_TAB_STORAGE_KEY || !ev.newValue) {
        return;
      }
      try {
        handleCrossTabPing(JSON.parse(ev.newValue) as CrossTabPing);
      } catch {
        // Ignore malformed storage payload.
      }
    };

    window.addEventListener(NOTIFICATIONS_REFRESH_EVENT, onLocalRefresh);
    window.addEventListener(API_STATUS_REFRESH_EVENT, onLocalRefresh);
    window.addEventListener("online", onOnline);
    window.addEventListener("storage", onStorage);
    window.addEventListener(AUTH_REDIRECT_EVENT, onSessionReset);
    document.addEventListener("visibilitychange", onVisibility);

    return () => {
      disposed = true;
      inFlightAbortRef.current?.abort();
      clearPulseTimer();
      if (pollTimerRef.current !== null) {
        window.clearTimeout(pollTimerRef.current);
        pollTimerRef.current = null;
      }
      if (bc) {
        bc.close();
        if (channelRef.current === bc) {
          channelRef.current = null;
        }
      }
      sharedStoreListeners.delete(onSharedStoreUpdate);
      window.removeEventListener(NOTIFICATIONS_REFRESH_EVENT, onLocalRefresh);
      window.removeEventListener(API_STATUS_REFRESH_EVENT, onLocalRefresh);
      window.removeEventListener("online", onOnline);
      window.removeEventListener("storage", onStorage);
      window.removeEventListener(AUTH_REDIRECT_EVENT, onSessionReset);
      document.removeEventListener("visibilitychange", onVisibility);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user.id, fetchSummaryInternal, clearPulseTimer]);

  // A directive that arrives on the stream rings the bell and the sidebar at once.
  const subscribeRealtime = messaging.subscribe;
  useEffect(
    () =>
      subscribeRealtime((event) => {
        if (event.eventType === "POLICY_ISSUED" || event.eventType === "POLICY_CONFIRMED") {
          void fetchSummaryInternal();
        }
      }),
    [subscribeRealtime, fetchSummaryInternal],
  );

  // Unified singleton System Pulse SSE keeps all sidebar badges & notification bell synced in < 1s
  // across decisions/alerts, directives, CSKH, online orders, branch ops, sales, inventory, and finance.
  useRealtimeDomains(
    [
      "decisions_alerts",
      "messages_directives",
      "cskh",
      "commerce_orders",
      "org_ops",
      "sales",
      "inventory",
      "purchasing_finance",
      "promotions_vouchers",
      "customers_reviews",
    ],
    useCallback(
      (changed) => {
        void fetchSummaryInternal();
        if (changed.includes("messages_directives")) {
          void messaging.refreshCounts();
        }
      },
      [fetchSummaryInternal, messaging],
    ),
    { debounceMs: 250 },
  );

  // Prefer live SSE messaging count when SSE is enabled/connected; fall back to summary count.
  const effectiveUnreadMessages = messaging.enabled
    ? Math.max(
        messaging.unreadMessagesCount,
        summary?.messages.can_use && messaging.connectionState === "OFFLINE"
          ? summary.messages.unread_messages_count
          : messaging.unreadMessagesCount,
      )
    : (summary?.messages.unread_messages_count ?? 0);

  const effectiveUnreadConvs = messaging.enabled
    ? messaging.unreadConversationsCount
    : (summary?.messages.unread_conversations_count ?? 0);

  const effectiveUnackedAnn = messaging.enabled
    ? messaging.unackedAnnouncementsCount
    : (summary?.messages.unacked_announcements_count ?? 0);

  const value = useMemo<NotificationCenterContextValue>(
    () => ({
      summary,
      syncStatus,
      alertPulseLevel,
      alertPulseKey,
      unreadMessagesCount: effectiveUnreadMessages,
      unreadConversationsCount: effectiveUnreadConvs,
      unackedAnnouncementsCount: effectiveUnackedAnn,
      refreshSummary: fetchSummaryInternal,
      broadcastMutation,
    }),
    [
      summary,
      syncStatus,
      alertPulseLevel,
      alertPulseKey,
      effectiveUnreadMessages,
      effectiveUnreadConvs,
      effectiveUnackedAnn,
      fetchSummaryInternal,
      broadcastMutation,
    ],
  );

  return (
    <NotificationCenterContext.Provider value={value}>
      {children}
    </NotificationCenterContext.Provider>
  );
}
