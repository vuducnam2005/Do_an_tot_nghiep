"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { fetchDashboardLiveToday } from "@/lib/api/profit-client";
import { formatUserFacingError } from "@/lib/plain-language";
import {
  subscribeRealtimeDomains,
  type RealtimeDomain,
  type SystemPulseStatus,
} from "@/lib/realtime/system-pulse-client";
import type { LatestSalePulse, ProfitOverview } from "@/types/profit";

export type LiveConnectionState = "live" | "reconnecting" | "offline";

export interface LiveGainState {
  pulseKey: number;
  revenueDelta: number;
  profitDelta: number;
  ordersDelta: number;
  branchDeltas: Record<string, number>;
  lastEvent: LatestSalePulse | null;
}

const EMPTY_GAIN: LiveGainState = {
  pulseKey: 0,
  revenueDelta: 0,
  profitDelta: 0,
  ordersDelta: 0,
  branchDeltas: {},
  lastEvent: null,
};

const LIVE_TODAY_DOMAINS: readonly RealtimeDomain[] = [
  "sales",
  "commerce_orders",
  "purchasing_finance",
  "inventory",
  "org_ops",
];

const PULSE_DEBOUNCE_MS = 220;
const GAIN_BADGE_HOLD_MS = 3_200;

function mapPulseStatus(status: SystemPulseStatus): LiveConnectionState {
  if (status === "offline") return "offline";
  if (status === "reconnecting") return "reconnecting";
  return "live";
}

/**
 * Real-time Today ("Hôm nay") revenue hook multiplexed onto the tab-wide singleton
 * `/api/v1/realtime/pulse/stream` SSE connection (zero extra HTTP/1.1 streaming sockets).
 * Never clears existing figures or flashes Skeletons on incoming updates.
 */
export function useLiveTodayStream({
  enabled,
  locationId,
  category = null,
}: {
  enabled: boolean;
  locationId: string | null;
  category?: string | null;
}) {
  const scopeKey = `${locationId ?? ""}|${category ?? ""}`;
  const [state, setState] = useState<{
    scope: string;
    data: ProfitOverview | null;
    error: string | null;
  }>({ scope: scopeKey, data: null, error: null });
  const [connectionState, setConnectionState] = useState<LiveConnectionState>("live");
  const [liveGain, setLiveGain] = useState<LiveGainState>(EMPTY_GAIN);
  const [refreshing, setRefreshing] = useState(false);

  const prevRef = useRef<{ scope: string; overview: ProfitOverview } | null>(null);
  const pulseCounterRef = useRef(0);
  const clearGainTimerRef = useRef<number | null>(null);

  const acceptSnapshot = useCallback(
    (next: ProfitOverview) => {
      const previous = prevRef.current;
      const sameContext =
        previous !== null &&
        previous.scope === scopeKey &&
        previous.overview.period?.start_date === next.period?.start_date;

      if (sameContext) {
        const oldTotals = previous.overview.totals;
        const newTotals = next.totals;
        const revenueDelta = newTotals.net_revenue - oldTotals.net_revenue;
        const profitDelta =
          newTotals.gross_profit !== null && oldTotals.gross_profit !== null
            ? newTotals.gross_profit - oldTotals.gross_profit
            : 0;
        const ordersDelta = newTotals.orders_count - oldTotals.orders_count;

        const oldBranchMap = new Map<string, number>();
        for (const branch of previous.overview.branches) {
          if (branch.location_id) {
            oldBranchMap.set(branch.location_id, branch.net_revenue);
          }
        }
        const branchDeltas: Record<string, number> = {};
        for (const branch of next.branches) {
          if (!branch.location_id) continue;
          const diff = branch.net_revenue - (oldBranchMap.get(branch.location_id) ?? 0);
          if (diff > 0) {
            branchDeltas[branch.location_id] = diff;
          }
        }

        const eventChanged =
          next.latest_sale_event?.event_id !== previous.overview.latest_sale_event?.event_id;

        if (
          revenueDelta > 0 ||
          ordersDelta > 0 ||
          Object.keys(branchDeltas).length > 0 ||
          eventChanged
        ) {
          pulseCounterRef.current += 1;
          const nextPulseKey = pulseCounterRef.current;
          setLiveGain({
            pulseKey: nextPulseKey,
            revenueDelta: Math.max(0, revenueDelta),
            profitDelta: Math.max(0, profitDelta),
            ordersDelta: Math.max(0, ordersDelta),
            branchDeltas,
            lastEvent: next.latest_sale_event ?? previous.overview.latest_sale_event ?? null,
          });
          if (clearGainTimerRef.current !== null) {
            window.clearTimeout(clearGainTimerRef.current);
          }
          clearGainTimerRef.current = window.setTimeout(() => {
            setLiveGain((current) =>
              current.pulseKey === nextPulseKey
                ? {
                    ...current,
                    revenueDelta: 0,
                    profitDelta: 0,
                    ordersDelta: 0,
                    branchDeltas: {},
                  }
                : current,
            );
          }, GAIN_BADGE_HOLD_MS);
        }
      } else {
        setLiveGain({
          ...EMPTY_GAIN,
          lastEvent: next.latest_sale_event ?? null,
        });
      }

      prevRef.current = { scope: scopeKey, overview: next };
      setState({ scope: scopeKey, data: next, error: null });
    },
    [scopeKey],
  );

  const reload = useCallback(async () => {
    if (!enabled) return;
    setRefreshing(true);
    try {
      const fresh = await fetchDashboardLiveToday({ locationId, category });
      acceptSnapshot(fresh);
    } catch (reason) {
      setState((prev) => ({
        scope: scopeKey,
        data: prev.scope === scopeKey ? prev.data : null,
        error: formatUserFacingError(
          reason,
          "Chưa tải được doanh thu trực tiếp hôm nay. Vui lòng thử lại.",
        ),
      }));
    } finally {
      setRefreshing(false);
    }
  }, [enabled, locationId, category, scopeKey, acceptSnapshot]);

  useEffect(() => {
    if (!enabled) return;

    let cancelled = false;
    let debounceTimer: number | null = null;
    let activeFetchAbort: AbortController | null = null;
    const initialAbort = new AbortController();

    void fetchDashboardLiveToday({ locationId, category }, initialAbort.signal)
      .then((fresh) => {
        if (!cancelled) acceptSnapshot(fresh);
      })
      .catch((reason: unknown) => {
        if (cancelled || initialAbort.signal.aborted) return;
        setState((prev) => ({
          scope: scopeKey,
          data: prev.scope === scopeKey ? prev.data : null,
          error: formatUserFacingError(
            reason,
            "Chưa tải được doanh thu trực tiếp hôm nay. Vui lòng thử lại.",
          ),
        }));
      });

    const triggerSilentRefresh = () => {
      if (cancelled) return;
      activeFetchAbort?.abort();
      const ctrl = new AbortController();
      activeFetchAbort = ctrl;
      void fetchDashboardLiveToday({ locationId, category }, ctrl.signal)
        .then((fresh) => {
          if (!cancelled && !ctrl.signal.aborted) {
            acceptSnapshot(fresh);
          }
        })
        .catch(() => {
          // Keep existing figures visible on transient background refresh error.
        });
    };

    const unsubscribe = subscribeRealtimeDomains(
      LIVE_TODAY_DOMAINS,
      () => {
        if (cancelled) return;
        if (debounceTimer !== null) {
          window.clearTimeout(debounceTimer);
        }
        debounceTimer = window.setTimeout(() => {
          debounceTimer = null;
          triggerSilentRefresh();
        }, PULSE_DEBOUNCE_MS);
      },
      (status) => {
        if (!cancelled) {
          setConnectionState(mapPulseStatus(status));
        }
      },
    );

    return () => {
      cancelled = true;
      unsubscribe();
      initialAbort.abort();
      activeFetchAbort?.abort();
      if (debounceTimer !== null) {
        window.clearTimeout(debounceTimer);
      }
      if (clearGainTimerRef.current !== null) {
        window.clearTimeout(clearGainTimerRef.current);
        clearGainTimerRef.current = null;
      }
    };
  }, [enabled, locationId, category, scopeKey, acceptSnapshot]);

  const dataForScope = state.scope === scopeKey ? state.data : null;
  const errorForScope = state.scope === scopeKey ? state.error : null;

  return {
    data: dataForScope,
    initialLoading: enabled && dataForScope === null && errorForScope === null,
    refreshing,
    error: errorForScope,
    connectionState,
    liveGain,
    reload,
  };
}
