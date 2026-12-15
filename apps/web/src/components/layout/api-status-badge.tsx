"use client";

import { useCallback, useEffect, useState } from "react";
import { Activity, AlertCircle, AlertTriangle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { fetchHealth } from "@/lib/api/client";
import {
  invalidateShellProbeCache,
  readShellProbeCache,
  runDeduplicatedShellProbe,
} from "@/lib/api/runtime-cache";
import type { HealthResponse } from "@/types/dashboard";

type ConnectionState = "checking" | "online" | "degraded" | "offline";

export const API_STATUS_REFRESH_EVENT = "retail-decision-api-refresh";

const HEALTH_CACHE_KEY = "shell:health";

function mapHealthToState(res: HealthResponse): ConnectionState {
  if (res.readiness_status === "NOT_READY") return "offline";
  if (res.readiness_status === "DEGRADED") return "degraded";
  return "online";
}

export function ApiStatusBadge() {
  const initialCached = readShellProbeCache<HealthResponse>(HEALTH_CACHE_KEY);
  const [state, setState] = useState<ConnectionState>(
    initialCached ? mapHealthToState(initialCached) : "checking",
  );
  const [latencyMs, setLatencyMs] = useState<number | null>(
    initialCached && typeof initialCached.latency_ms === "number"
      ? initialCached.latency_ms
      : null,
  );

  const checkHealth = useCallback(async (force = false) => {
    if (force) {
      setState("checking");
    }
    try {
      const res = await runDeduplicatedShellProbe(
        HEALTH_CACHE_KEY,
        () => fetchHealth(),
        { force, ttlMs: 30_000 },
      );
      setLatencyMs(typeof res.latency_ms === "number" ? res.latency_ms : null);
      setState(mapHealthToState(res));
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      setLatencyMs(null);
      setState("offline");
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void checkHealth(false);
    }, 0);

    const handleRefresh = () => {
      invalidateShellProbeCache(HEALTH_CACHE_KEY);
      void checkHealth(true);
    };
    window.addEventListener(API_STATUS_REFRESH_EVENT, handleRefresh);

    return () => {
      window.clearTimeout(timer);
      window.removeEventListener(API_STATUS_REFRESH_EVENT, handleRefresh);
    };
  }, [checkHealth]);

  const titleDetail =
    latencyMs !== null ? `Phản hồi kiểm tra: ${latencyMs.toFixed(1)} ms` : undefined;

  if (state === "checking") {
    return (
      <span
        aria-live="polite"
        title="Đang kiểm tra kết nối hệ thống"
        data-testid="header-health-badge"
        className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border bg-surface-subtle/60 text-text-muted"
      >
        <Activity
          className="h-3.5 w-3.5 animate-pulse motion-reduce:animate-none"
          aria-hidden="true"
        />
        <span className="sr-only">Đang kiểm tra...</span>
      </span>
    );
  }

  if (state === "online") {
    return (
      <span
        aria-live="polite"
        title={
          titleDetail
            ? `Hệ thống đang hoạt động · ${titleDetail}`
            : "Hệ thống đang hoạt động ổn định"
        }
        data-testid="header-health-badge"
        className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border bg-surface-subtle/60 text-xs font-medium text-text-secondary 2xl:w-auto 2xl:gap-1.5 2xl:px-2.5"
      >
        <span
          className="h-2 w-2 shrink-0 rounded-full bg-[#10B981]"
          aria-hidden="true"
        />
        <span className="sr-only 2xl:not-sr-only">Đang hoạt động</span>
      </span>
    );
  }

  if (state === "degraded") {
    return (
      <Badge
        variant="warning"
        aria-live="polite"
        title={titleDetail}
        data-testid="header-health-badge"
        className="h-8 shrink-0 rounded-lg px-2.5 whitespace-nowrap"
      >
        <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
        <span className="sr-only sm:not-sr-only">Hoạt động suy giảm</span>
      </Badge>
    );
  }

  return (
    <Badge
      variant="danger"
      aria-live="polite"
      title={titleDetail}
      data-testid="header-health-badge"
      className="h-8 shrink-0 rounded-lg px-2.5 whitespace-nowrap"
    >
      <AlertCircle className="h-3.5 w-3.5" aria-hidden="true" />
      <span className="sr-only sm:not-sr-only">Tạm ngưng kết nối</span>
    </Badge>
  );
}
