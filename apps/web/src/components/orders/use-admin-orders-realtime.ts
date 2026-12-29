"use client";

import { useEffect, useRef, useState } from "react";
import {
  subscribeRealtimeDomains,
  type SystemPulseStatus,
} from "@/lib/realtime/system-pulse-client";

export type AdminOrdersRealtimeStatus = "connecting" | "live" | "reconnecting";

function mapPulseStatus(status: SystemPulseStatus): AdminOrdersRealtimeStatus {
  if (status === "live") return "live";
  if (status === "connecting") return "connecting";
  return "reconnecting";
}

/**
 * Multiplexed SSE listener for Admin Shop & Retail Orders powered by the tab-wide
 * singleton `/api/v1/realtime/pulse/stream` connection (`system-pulse-client.ts`),
 * ensuring zero duplicate EventSource connections per tab.
 */
export function useAdminOrdersRealtime({
  enabled = true,
  locationId,
  onOrderUpdate,
}: {
  enabled?: boolean;
  locationId?: string | null;
  onOrderUpdate: (changedOrderIds: string[]) => void;
}): {
  status: AdminOrdersRealtimeStatus;
  recentlyUpdatedIds: ReadonlySet<string>;
} {
  const [status, setStatus] = useState<AdminOrdersRealtimeStatus>("connecting");
  const [recentlyUpdatedIds] = useState<Set<string>>(() => new Set());
  const cbRef = useRef(onOrderUpdate);
  void locationId;

  useEffect(() => {
    cbRef.current = onOrderUpdate;
  }, [onOrderUpdate]);

  useEffect(() => {
    if (!enabled || typeof window === "undefined") {
      return;
    }

    let debounceTimer: number | null = null;
    const unsubscribe = subscribeRealtimeDomains(
      ["commerce_orders", "purchasing_finance", "customers_reviews", "sales"],
      () => {
        if (debounceTimer !== null) window.clearTimeout(debounceTimer);
        debounceTimer = window.setTimeout(() => {
          debounceTimer = null;
          cbRef.current([]);
        }, 200);
      },
      (nextStatus) => {
        setStatus(mapPulseStatus(nextStatus));
      },
    );

    return () => {
      unsubscribe();
      if (debounceTimer !== null) {
        window.clearTimeout(debounceTimer);
      }
    };
  }, [enabled]);

  return { status, recentlyUpdatedIds };
}
