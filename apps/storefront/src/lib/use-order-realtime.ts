"use client";

import { useEffect, useRef, useState } from "react";
import { sfFetch } from "@/lib/api";
import {
  subscribeStorefrontRealtimeDomains,
  type StorefrontPulseStatus,
} from "@/lib/storefront-realtime";

export type OrderRealtimeStatus = "connecting" | "live" | "reconnecting";

export interface OrderRealtimePayload<TOrder = unknown> {
  fingerprint?: string;
  changed_order_ids?: string[];
  ts?: string;
  order?: TOrder;
}

function mapPulseStatus(status: StorefrontPulseStatus): OrderRealtimeStatus {
  if (status === "live") return "live";
  if (status === "connecting") return "connecting";
  return "reconnecting";
}

/**
 * Real-time SSE subscriber for Storefront customer orders multiplexed over the single
 * tab-wide `/api/storefront/realtime/stream` connection (`storefront-realtime.ts`).
 */
export function useOrderRealtime<TOrder = unknown>({
  enabled,
  orderId,
  onOrderSnapshot,
  onOrderListChanged,
  onFallbackPoll,
}: {
  enabled: boolean;
  orderId?: string | null;
  onOrderSnapshot?: (order: TOrder) => void;
  onOrderListChanged?: (changedOrderIds: string[]) => void;
  onFallbackPoll?: () => void;
}): { status: OrderRealtimeStatus } {
  const [status, setStatus] = useState<OrderRealtimeStatus>("connecting");
  const snapshotCbRef = useRef(onOrderSnapshot);
  const listCbRef = useRef(onOrderListChanged);
  const pollCbRef = useRef(onFallbackPoll);

  useEffect(() => {
    snapshotCbRef.current = onOrderSnapshot;
    listCbRef.current = onOrderListChanged;
    pollCbRef.current = onFallbackPoll;
  }, [onOrderSnapshot, onOrderListChanged, onFallbackPoll]);

  useEffect(() => {
    if (!enabled || typeof window === "undefined") {
      return;
    }

    let disposed = false;
    let debounceTimer: number | null = null;
    let activeAbort: AbortController | null = null;

    const triggerRefresh = () => {
      if (disposed) return;
      if (orderId && snapshotCbRef.current) {
        activeAbort?.abort();
        const ctrl = new AbortController();
        activeAbort = ctrl;
        void sfFetch<TOrder>(`orders/${encodeURIComponent(orderId)}`, {
          signal: ctrl.signal,
        })
          .then((order) => {
            if (!disposed && !ctrl.signal.aborted) {
              snapshotCbRef.current?.(order);
            }
          })
          .catch(() => {
            if (!disposed && !ctrl.signal.aborted) {
              pollCbRef.current?.();
            }
          });
      } else if (listCbRef.current) {
        listCbRef.current([]);
      } else {
        pollCbRef.current?.();
      }
    };

    const unsubscribe = subscribeStorefrontRealtimeDomains(
      ["customer_orders", "reviews_public"],
      () => {
        if (debounceTimer !== null) window.clearTimeout(debounceTimer);
        debounceTimer = window.setTimeout(() => {
          debounceTimer = null;
          triggerRefresh();
        }, 180);
      },
      (nextStatus) => {
        setStatus(mapPulseStatus(nextStatus));
      },
    );

    return () => {
      disposed = true;
      unsubscribe();
      activeAbort?.abort();
      if (debounceTimer !== null) {
        window.clearTimeout(debounceTimer);
      }
    };
  }, [enabled, orderId]);

  return { status };
}
