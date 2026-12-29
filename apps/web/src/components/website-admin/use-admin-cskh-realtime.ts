"use client";

import { useEffect, useRef } from "react";

export interface AdminCskhRealtimePayload {
  conversation_id?: string;
  subject?: string;
  customer_display_name?: string;
  contact_phone?: string | null;
  topic_category?: string;
  sender_type?: string;
  visibility?: string;
  seq?: number;
  ticket_status?: string;
  reader_type?: string;
}

export interface AdminCskhRealtimeEvent {
  eventId: number;
  eventType: string;
  payload: AdminCskhRealtimePayload;
}

type CskhEventListener = (event: AdminCskhRealtimeEvent) => void;

interface SharedCskhStream {
  listeners: Set<CskhEventListener>;
  es: EventSource | null;
  reconnectTimer: number | null;
  cursorId: number;
  seenIds: Set<number>;
  attempt: number;
  closed: boolean;
  onVisibility: () => void;
  onOnline: () => void;
}

let sharedStream: SharedCskhStream | null = null;

const CSKH_EVENT_TYPES = [
  "ticket_created",
  "message_created",
  "read_updated",
  "assignment_changed",
  "ticket_assigned",
  "status_changed",
  "status_updated",
  "internal_note_created",
] as const;

function notifyListeners(stream: SharedCskhStream, ev: AdminCskhRealtimeEvent) {
  stream.listeners.forEach((fn) => {
    try {
      fn(ev);
    } catch {
      // Isolate individual listener errors
    }
  });
}

function closeEventSource(stream: SharedCskhStream) {
  if (stream.es) {
    stream.es.close();
    stream.es = null;
  }
  if (stream.reconnectTimer !== null) {
    window.clearTimeout(stream.reconnectTimer);
    stream.reconnectTimer = null;
  }
}

function connectSharedCskhStream(stream: SharedCskhStream) {
  if (stream.closed || stream.listeners.size === 0) return;
  closeEventSource(stream);
  const qs =
    stream.cursorId > 0
      ? `?since_event_id=${encodeURIComponent(String(stream.cursorId))}`
      : "";
  const source = new EventSource(`/api/v1/cskh/staff/stream${qs}`, {
    withCredentials: true,
  });
  stream.es = source;

  source.addEventListener("ready", (ev: MessageEvent) => {
    if (stream.closed) return;
    stream.attempt = 0;
    try {
      const parsed = JSON.parse(String(ev.data || "{}")) as { cursor_id?: number };
      if (typeof parsed.cursor_id === "number" && parsed.cursor_id > stream.cursorId) {
        stream.cursorId = parsed.cursor_id;
      }
    } catch {
      // Ignore malformed handshake payload
    }
  });

  source.addEventListener("session_revoked", () => {
    stream.closed = true;
    closeEventSource(stream);
  });

  const handleRawEvent = (eventType: string, raw: MessageEvent) => {
    if (stream.closed) return;
    const parsedId = Number(raw.lastEventId || "0");
    if (Number.isFinite(parsedId) && parsedId > 0) {
      if (stream.seenIds.has(parsedId)) {
        return;
      }
      stream.seenIds.add(parsedId);
      if (stream.seenIds.size > 300) {
        const first = stream.seenIds.values().next().value;
        if (typeof first === "number") stream.seenIds.delete(first);
      }
      if (parsedId > stream.cursorId) {
        stream.cursorId = parsedId;
      }
    }
    let payload: AdminCskhRealtimePayload = {};
    try {
      payload = JSON.parse(String(raw.data || "{}")) as AdminCskhRealtimePayload;
    } catch {
      payload = {};
    }
    notifyListeners(stream, {
      eventId: Number.isFinite(parsedId) ? parsedId : 0,
      eventType,
      payload,
    });
  };

  for (const evType of CSKH_EVENT_TYPES) {
    source.addEventListener(evType, (ev) => handleRawEvent(evType, ev as MessageEvent));
  }

  source.onerror = () => {
    if (stream.closed) return;
    closeEventSource(stream);
    stream.attempt += 1;
    const delayMs = Math.min(25_000, 2_000 * Math.pow(2, Math.min(stream.attempt - 1, 4)));
    stream.reconnectTimer = window.setTimeout(() => {
      stream.reconnectTimer = null;
      if (!stream.closed) {
        connectSharedCskhStream(stream);
      }
    }, delayMs);
  };
}

function acquireSharedCskhStream(
  listener: CskhEventListener,
  initialCursorId?: number,
): () => void {
  if (!sharedStream) {
    const onVisibility = () => {
      if (!sharedStream || sharedStream.closed) return;
      if (document.visibilityState === "visible") {
        notifyListeners(sharedStream, {
          eventId: 0,
          eventType: "visibility_sync",
          payload: {},
        });
      }
    };
    const onOnline = () => {
      if (!sharedStream || sharedStream.closed) return;
      notifyListeners(sharedStream, {
        eventId: 0,
        eventType: "online_sync",
        payload: {},
      });
      if (!sharedStream.es && sharedStream.reconnectTimer === null) {
        sharedStream.attempt = 0;
        connectSharedCskhStream(sharedStream);
      }
    };
    sharedStream = {
      listeners: new Set(),
      es: null,
      reconnectTimer: null,
      cursorId: initialCursorId && initialCursorId > 0 ? initialCursorId : 0,
      seenIds: new Set(),
      attempt: 0,
      closed: false,
      onVisibility,
      onOnline,
    };
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("online", onOnline);
    sharedStream.listeners.add(listener);
    connectSharedCskhStream(sharedStream);
  } else {
    if (initialCursorId && initialCursorId > sharedStream.cursorId) {
      sharedStream.cursorId = initialCursorId;
    }
    sharedStream.listeners.add(listener);
  }

  return () => {
    if (!sharedStream) return;
    sharedStream.listeners.delete(listener);
    if (sharedStream.listeners.size === 0) {
      const closing = sharedStream;
      sharedStream = null;
      closing.closed = true;
      closeEventSource(closing);
      document.removeEventListener("visibilitychange", closing.onVisibility);
      window.removeEventListener("online", closing.onOnline);
    }
  };
}

/**
 * Multiplexed tab-wide SSE subscription to /api/v1/cskh/staff/stream.
 * Shared between NotificationCenterProvider and WebsiteAdminWorkspace so
 * multiple mounts reuse ONE EventSource connection cleanly.
 */
export function useAdminCskhRealtime({
  enabled,
  initialCursorId,
  onEvent,
}: {
  enabled: boolean;
  initialCursorId?: number;
  onEvent: (event: AdminCskhRealtimeEvent) => void;
}) {
  const cbRef = useRef(onEvent);
  useEffect(() => {
    cbRef.current = onEvent;
  }, [onEvent]);

  useEffect(() => {
    if (!enabled || typeof window === "undefined" || typeof EventSource === "undefined") {
      return;
    }
    const release = acquireSharedCskhStream(
      (ev) => cbRef.current(ev),
      initialCursorId,
    );
    return () => {
      release();
    };
  }, [enabled, initialCursorId]);
}
