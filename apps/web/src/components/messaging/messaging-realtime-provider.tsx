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
import { userHasPermission } from "@/components/settings/user-role-helpers";
import {
  fetchConversations,
  postPresenceHeartbeat,
} from "@/lib/api/messaging-client";
import { AUTH_REDIRECT_EVENT } from "@/lib/api/client";
import type { AuthUserPublic } from "@/types/auth";

export type MessagingConnectionState =
  | "CONNECTED"
  | "CONNECTING"
  | "RECONNECTING"
  | "OFFLINE";

export interface MessagingRealtimeEvent {
  id: number;
  eventType: string;
  payload: Record<string, unknown>;
  receivedAt: number;
}

type RealtimeListener = (ev: MessagingRealtimeEvent) => void;

interface MessagingRealtimeContextValue {
  enabled: boolean;
  connectionState: MessagingConnectionState;
  unreadMessagesCount: number;
  unreadConversationsCount: number;
  unackedAnnouncementsCount: number;
  latestEventId: number;
  browserNotificationsEnabled: boolean;
  setBrowserNotificationsEnabled: (next: boolean) => Promise<void>;
  refreshCounts: () => Promise<void>;
  subscribe: (listener: RealtimeListener) => () => void;
}

const MessagingRealtimeContext = createContext<MessagingRealtimeContextValue>({
  enabled: false,
  connectionState: "OFFLINE",
  unreadMessagesCount: 0,
  unreadConversationsCount: 0,
  unackedAnnouncementsCount: 0,
  latestEventId: 0,
  browserNotificationsEnabled: false,
  setBrowserNotificationsEnabled: async () => {},
  refreshCounts: async () => {},
  subscribe: () => () => {},
});

const BROWSER_NOTIFY_STORAGE_PREFIX = "rda.msg.browser-notify.v1.";
const SSE_EVENT_TYPES = [
  "MESSAGE_CREATED",
  "MESSAGE_EDITED",
  "MESSAGE_RECALLED",
  "REACTION_UPDATED",
  "READ_UPDATED",
  "DELIVERED_UPDATED",
  "PIN_UPDATED",
  "CONVERSATION_UPDATED",
  "PARTICIPANT_UPDATED",
  "TYPING",
  "POLICY_ISSUED",
  "POLICY_CONFIRMED",
] as const;

export function useMessagingRealtime(): MessagingRealtimeContextValue {
  return useContext(MessagingRealtimeContext);
}

export function MessagingRealtimeProvider({
  user,
  children,
}: {
  user: AuthUserPublic;
  children: React.ReactNode;
}) {
  const canUseMessaging = userHasPermission(user, "messages:use");
  const [connectionState, setConnectionState] =
    useState<MessagingConnectionState>("OFFLINE");
  const [unreadMessagesCount, setUnreadMessagesCount] = useState(0);
  const [unreadConversationsCount, setUnreadConversationsCount] = useState(0);
  const [unackedAnnouncementsCount, setUnackedAnnouncementsCount] = useState(0);
  const [latestEventId, setLatestEventId] = useState(0);
  const [browserNotificationsEnabled, setBrowserNotifState] = useState(false);

  const listenersRef = useRef<Set<RealtimeListener>>(new Set());
  const cursorRef = useRef(0);
  const seenEventIdsRef = useRef<Set<number>>(new Set());
  const userIdRef = useRef(user.id);
  const browserNotifRef = useRef(false);
  const refreshTimerRef = useRef<number | null>(null);

  useEffect(() => {
    userIdRef.current = user.id;
    cursorRef.current = 0;
    seenEventIdsRef.current.clear();
    let cancelled = false;
    Promise.resolve().then(() => {
      if (cancelled) {
        return;
      }
      try {
        const saved = window.localStorage.getItem(
          `${BROWSER_NOTIFY_STORAGE_PREFIX}${user.id}`,
        );
        const granted =
          typeof Notification !== "undefined" &&
          Notification.permission === "granted";
        const enabled = saved === "1" && granted;
        browserNotifRef.current = enabled;
        setBrowserNotifState(enabled);
      } catch {
        browserNotifRef.current = false;
      }
    });
    return () => {
      cancelled = true;
    };
  }, [user.id]);

  const setBrowserNotificationsEnabled = useCallback(
    async (next: boolean) => {
      if (!next) {
        browserNotifRef.current = false;
        setBrowserNotifState(false);
        try {
          window.localStorage.setItem(
            `${BROWSER_NOTIFY_STORAGE_PREFIX}${user.id}`,
            "0",
          );
        } catch {
          // ignore
        }
        return;
      }
      if (typeof Notification === "undefined") {
        return;
      }
      let perm = Notification.permission;
      if (perm === "default") {
        perm = await Notification.requestPermission();
      }
      const allowed = perm === "granted";
      browserNotifRef.current = allowed;
      setBrowserNotifState(allowed);
      try {
        window.localStorage.setItem(
          `${BROWSER_NOTIFY_STORAGE_PREFIX}${user.id}`,
          allowed ? "1" : "0",
        );
      } catch {
        // ignore
      }
    },
    [user.id],
  );

  const refreshCounts = useCallback(async () => {
    if (!canUseMessaging) {
      return;
    }
    try {
      const res = await fetchConversations({ limit: 50 });
      setUnreadMessagesCount(res.total_unread_messages);
      setUnreadConversationsCount(res.unread_conversations_count);
      setUnackedAnnouncementsCount(res.unacked_announcements_count);
      if (res.latest_event_id > cursorRef.current) {
        cursorRef.current = res.latest_event_id;
        setLatestEventId(res.latest_event_id);
      }
    } catch {
      // Keep non-blocking on shell
    }
  }, [canUseMessaging]);

  const scheduleCountRefresh = useCallback(() => {
    if (refreshTimerRef.current !== null) {
      window.clearTimeout(refreshTimerRef.current);
    }
    refreshTimerRef.current = window.setTimeout(() => {
      refreshTimerRef.current = null;
      void refreshCounts();
    }, 350);
  }, [refreshCounts]);

  const subscribe = useCallback((listener: RealtimeListener) => {
    listenersRef.current.add(listener);
    return () => {
      listenersRef.current.delete(listener);
    };
  }, []);

  // Single shared SSE connection + presence heartbeat per authenticated session
  useEffect(() => {
    if (!canUseMessaging) {
      return;
    }

    let disposed = false;
    let source: EventSource | null = null;
    let reconnectTimer: number | null = null;
    let attempt = 0;

    const closeStream = () => {
      if (source) {
        source.close();
        source = null;
      }
      if (reconnectTimer !== null) {
        window.clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
    };

    const connect = () => {
      if (disposed) {
        return;
      }
      closeStream();
      setConnectionState(attempt === 0 ? "CONNECTING" : "RECONNECTING");

      const qs =
        cursorRef.current > 0
          ? `?since_event_id=${encodeURIComponent(String(cursorRef.current))}`
          : "";
      const es = new EventSource(`/api/v1/messages/stream${qs}`, {
        withCredentials: true,
      });
      source = es;

      es.addEventListener("ready", (ev: MessageEvent) => {
        if (disposed) {
          return;
        }
        attempt = 0;
        setConnectionState("CONNECTED");
        try {
          const parsed = JSON.parse(String(ev.data || "{}")) as {
            cursor_id?: number;
          };
          if (
            typeof parsed.cursor_id === "number" &&
            parsed.cursor_id > cursorRef.current
          ) {
            cursorRef.current = parsed.cursor_id;
            setLatestEventId(parsed.cursor_id);
          }
        } catch {
          // ignore malformed handshake
        }
      });

      es.addEventListener("session_revoked", () => {
        closeStream();
        setConnectionState("OFFLINE");
      });

      const handleDomainEvent = (eventType: string, raw: MessageEvent) => {
        if (disposed) {
          return;
        }
        const parsedId = Number(raw.lastEventId || "0");
        if (Number.isFinite(parsedId) && parsedId > 0) {
          // Deduplicate replayed SSE events so repeated deliveries never double-notify or double-count
          if (seenEventIdsRef.current.has(parsedId)) {
            return;
          }
          seenEventIdsRef.current.add(parsedId);
          if (seenEventIdsRef.current.size > 300) {
            const first = seenEventIdsRef.current.values().next().value;
            if (typeof first === "number") {
              seenEventIdsRef.current.delete(first);
            }
          }
          if (parsedId > cursorRef.current) {
            cursorRef.current = parsedId;
            setLatestEventId(parsedId);
          }
        }
        let payload: Record<string, unknown> = {};
        try {
          const obj = JSON.parse(String(raw.data || "{}"));
          if (obj && typeof obj === "object") {
            payload = obj as Record<string, unknown>;
          }
        } catch {
          payload = {};
        }

        const evt: MessagingRealtimeEvent = {
          id: parsedId || cursorRef.current,
          eventType,
          payload,
          receivedAt: Date.now(),
        };
        listenersRef.current.forEach((fn) => {
          try {
            fn(evt);
          } catch {
            // isolate subscriber errors
          }
        });

        if (eventType !== "TYPING") {
          scheduleCountRefresh();
        }

        // Privacy-safe browser notification ONLY when user explicitly opted in and tab is hidden
        if (
          eventType === "MESSAGE_CREATED" &&
          browserNotifRef.current &&
          typeof Notification !== "undefined" &&
          Notification.permission === "granted" &&
          document.visibilityState === "hidden" &&
          payload.sender_user_id !== userIdRef.current
        ) {
          try {
            new Notification("Bán Lẻ Thông Minh — Trao đổi nội bộ", {
              body: "Bạn có tin nhắn nội bộ mới. Mở ứng dụng để xem chi tiết.",
              tag: `rda-msg-${String(payload.conversation_id || "inbox")}`,
            });
          } catch {
            // ignore notification restrictions
          }
        }
      };

      for (const et of SSE_EVENT_TYPES) {
        es.addEventListener(et, (ev) =>
          handleDomainEvent(et, ev as MessageEvent),
        );
      }

      es.onerror = () => {
        if (disposed) {
          return;
        }
        closeStream();
        attempt += 1;
        setConnectionState("RECONNECTING");
        const delayMs = Math.min(20_000, 1500 * Math.pow(2, Math.min(attempt - 1, 4)));
        reconnectTimer = window.setTimeout(() => {
          if (!disposed) {
            void refreshCounts();
            connect();
          }
        }, delayMs);
      };
    };

    // Initial counts + connect (deferred microtask keeps effect subscription clean)
    void Promise.resolve()
      .then(() => refreshCounts())
      .then(() => {
        if (!disposed) {
          connect();
        }
      });

    // Real presence heartbeat: 35s on /messages, 55s on other views while visible (server online timeout = 60s)
    const sendHeartbeat = () => {
      if (!disposed && document.visibilityState === "visible") {
        void postPresenceHeartbeat().catch(() => {});
      }
    };
    sendHeartbeat();
    const hbDelay =
      typeof window !== "undefined" &&
      window.location.pathname.startsWith("/messages")
        ? 35_000
        : 55_000;
    const hbInterval = window.setInterval(sendHeartbeat, hbDelay);
    const onVisibility = () => {
      if (document.visibilityState === "visible") {
        sendHeartbeat();
        void refreshCounts();
      }
    };
    const onPageHide = () => {
      disposed = true;
      closeStream();
    };
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("pagehide", onPageHide);

    const onSessionEnd = () => {
      closeStream();
      setConnectionState("OFFLINE");
      setUnreadMessagesCount(0);
      setUnreadConversationsCount(0);
      setUnackedAnnouncementsCount(0);
    };
    window.addEventListener(AUTH_REDIRECT_EVENT, onSessionEnd);

    return () => {
      disposed = true;
      closeStream();
      window.clearInterval(hbInterval);
      if (refreshTimerRef.current !== null) {
        window.clearTimeout(refreshTimerRef.current);
      }
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("pagehide", onPageHide);
      window.removeEventListener(AUTH_REDIRECT_EVENT, onSessionEnd);
    };
  }, [canUseMessaging, refreshCounts, scheduleCountRefresh, user.id]);

  const effectiveConnectionState: MessagingConnectionState = canUseMessaging
    ? connectionState
    : "OFFLINE";

  const value = useMemo<MessagingRealtimeContextValue>(
    () => ({
      enabled: canUseMessaging,
      connectionState: effectiveConnectionState,
      unreadMessagesCount,
      unreadConversationsCount,
      unackedAnnouncementsCount,
      latestEventId,
      browserNotificationsEnabled,
      setBrowserNotificationsEnabled,
      refreshCounts,
      subscribe,
    }),
    [
      browserNotificationsEnabled,
      canUseMessaging,
      effectiveConnectionState,
      latestEventId,
      refreshCounts,
      setBrowserNotificationsEnabled,
      subscribe,
      unackedAnnouncementsCount,
      unreadConversationsCount,
      unreadMessagesCount,
    ],
  );

  return (
    <MessagingRealtimeContext.Provider value={value}>
      {children}
    </MessagingRealtimeContext.Provider>
  );
}
