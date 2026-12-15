"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Bell,
  CheckCheck,
  CheckCircle2,
  Clock,
  ListTodo,
  RefreshCw,
} from "lucide-react";
import {
  formatUnreadBadgeCount,
  getBellAriaLabel,
  mapAlertSeverityBadgeVariant,
} from "@/components/alerts/alert-helpers";
import { API_STATUS_REFRESH_EVENT } from "@/components/layout/api-status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ALERTS_REFRESH_EVENT,
  dispatchAlertsRefreshEvent,
  fetchAlertsInboxSummary,
  markAlertReadState,
  markAllAlertsRead,
  snoozeAlertEvent,
} from "@/lib/api/client";
import {
  invalidateShellProbeCache,
  readShellProbeCache,
  runDeduplicatedShellProbe,
} from "@/lib/api/runtime-cache";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { AlertInboxSummaryResponse } from "@/types/alerts";

export function NotificationBellMenu({
  canViewAlerts,
  userId,
}: {
  canViewAlerts: boolean;
  userId?: number;
}) {
  const cacheKey = `u:${userId ?? 0}:alerts-inbox`;
  const initialCached = readShellProbeCache<AlertInboxSummaryResponse>(cacheKey);
  const [open, setOpen] = useState(false);
  const [summary, setSummary] = useState<AlertInboxSummaryResponse | null>(
    initialCached,
  );
  const [status, setStatus] = useState<"loading" | "ready" | "error">(
    initialCached ? "ready" : "loading",
  );
  const [errorText, setErrorText] = useState("");
  const [busyActionId, setBusyActionId] = useState<string | null>(null);
  const [politeActionAnnouncement, setPoliteActionAnnouncement] = useState("");

  const containerRef = useRef<HTMLDivElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);

  const loadSummary = useCallback(
    async (silent = false, force = false) => {
      if (!canViewAlerts) {
        return;
      }
      if (!silent) {
        setStatus("loading");
      }
      try {
        const res = await runDeduplicatedShellProbe(
          cacheKey,
          () => fetchAlertsInboxSummary({ limit: 6 }),
          { force, ttlMs: 30_000 },
        );
        setSummary(res);
        setErrorText("");
        setStatus("ready");
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setErrorText(
          formatUserFacingError(
            err,
            "Chưa thể tải hộp thư thông báo lúc này.",
          ),
        );
        setStatus("error");
      }
    },
    [cacheKey, canViewAlerts],
  );

  useEffect(() => {
    if (!canViewAlerts) {
      return;
    }
    const timer = window.setTimeout(() => {
      void loadSummary(initialCached !== null, false);
    }, 0);

    const handleRefresh = () => {
      invalidateShellProbeCache(cacheKey);
      void loadSummary(true, true);
    };
    window.addEventListener(ALERTS_REFRESH_EVENT, handleRefresh);
    window.addEventListener(API_STATUS_REFRESH_EVENT, handleRefresh);

    return () => {
      window.clearTimeout(timer);
      window.removeEventListener(ALERTS_REFRESH_EVENT, handleRefresh);
      window.removeEventListener(API_STATUS_REFRESH_EVENT, handleRefresh);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cacheKey, canViewAlerts, loadSummary]);

  useEffect(() => {
    if (!open) {
      return;
    }
    const handlePointerDown = (event: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setOpen(false);
        triggerRef.current?.focus();
      }
    };
    document.addEventListener("mousedown", handlePointerDown);
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  if (!canViewAlerts) {
    return null;
  }

  const unreadCount = summary?.unread_count ?? 0;
  const unreadBadge = formatUnreadBadgeCount(unreadCount);

  const handleMarkOneRead = async (alertId: string) => {
    setBusyActionId(alertId);
    try {
      await markAlertReadState(alertId, true);
      setPoliteActionAnnouncement("Đã đánh dấu thông báo là đã đọc.");
      dispatchAlertsRefreshEvent();
    } catch {
      setPoliteActionAnnouncement("Không thể cập nhật trạng thái đọc lúc này.");
    } finally {
      setBusyActionId(null);
    }
  };

  const handleSnooze4h = async (alertId: string) => {
    setBusyActionId(alertId);
    try {
      await snoozeAlertEvent(alertId, 240, "Tạm ẩn nhanh từ thanh tiêu đề");
      setPoliteActionAnnouncement("Đã tạm ẩn thông báo trong 4 giờ.");
      dispatchAlertsRefreshEvent();
    } catch {
      setPoliteActionAnnouncement("Không thể tạm ẩn thông báo lúc này.");
    } finally {
      setBusyActionId(null);
    }
  };

  const handleMarkAllRead = async () => {
    setBusyActionId("ALL");
    try {
      const res = await markAllAlertsRead();
      setPoliteActionAnnouncement(
        `Đã đánh dấu ${res.marked_count} thông báo là đã đọc.`,
      );
      dispatchAlertsRefreshEvent();
    } catch {
      setPoliteActionAnnouncement("Không thể đánh dấu tất cả đã đọc lúc này.");
    } finally {
      setBusyActionId(null);
    }
  };

  return (
    <div ref={containerRef} className="relative">
      <span className="sr-only" role="status" aria-live="polite">
        {politeActionAnnouncement}
      </span>

      <button
        ref={triggerRef}
        type="button"
        data-testid="header-d01-notification-bell"
        aria-label={getBellAriaLabel(unreadCount)}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls="header-notification-popover"
        onClick={() => {
          const nextOpen = !open;
          setOpen(nextOpen);
          if (nextOpen) {
            void loadSummary(true, true);
          }
        }}
        className="relative inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-lg border border-border bg-neutral/60 text-on-surface transition-colors duration-150 hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:h-8 sm:w-8"
      >
        <Bell className="h-4 w-4" strokeWidth={1.85} aria-hidden="true" />
        {unreadBadge ? (
          <span
            data-testid="header-d01-unread-badge"
            aria-hidden="true"
            className="absolute -top-1.5 -right-1.5 inline-flex min-w-[18px] items-center justify-center rounded-full bg-danger-text px-1 py-0.5 text-[10px] leading-none font-bold text-white tabular-nums shadow-xs"
          >
            {unreadBadge}
          </span>
        ) : null}
      </button>

      {open ? (
        <div
          id="header-notification-popover"
          data-testid="header-d01-notification-popover"
          role="dialog"
          aria-label="Hộp thư thông báo nhanh"
          className="fixed top-16 right-3 left-3 z-40 max-h-[85vh] overflow-y-auto rounded-xl border border-border bg-surface shadow-xl sm:absolute sm:top-full sm:right-0 sm:left-auto sm:mt-2 sm:w-[400px]"
        >
          <div className="flex items-center justify-between gap-2 border-b border-border px-4 py-3">
            <div>
              <h2 className="text-sm font-semibold text-on-surface">
                Thông báo &amp; cảnh báo
              </h2>
              <p className="text-[11px] text-text-muted tabular-nums">
                Chưa đọc: {formatNumberVi(unreadCount)} · Việc giao cho tôi:{" "}
                {formatNumberVi(summary?.assigned_open_tasks_count ?? 0)}
              </p>
            </div>
            {unreadCount > 0 ? (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                data-testid="header-d01-read-all-btn"
                disabled={busyActionId === "ALL"}
                onClick={() => void handleMarkAllRead()}
                className="h-7 px-2 text-xs"
              >
                <CheckCheck className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Đọc hết</span>
              </Button>
            ) : null}
          </div>

          <div className="max-h-[360px] overflow-y-auto p-3">
            {status === "loading" && !summary ? (
              <div className="space-y-2" aria-label="Đang tải thông báo">
                <Skeleton className="h-16 w-full rounded-lg" />
                <Skeleton className="h-16 w-full rounded-lg" />
              </div>
            ) : status === "error" ? (
              <div
                role="alert"
                className="rounded-lg border border-danger-border bg-danger-bg/60 p-3 text-xs text-danger-text"
              >
                <div className="flex items-start gap-2">
                  <AlertTriangle
                    className="mt-0.5 h-4 w-4 shrink-0"
                    aria-hidden="true"
                  />
                  <p className="font-medium">{errorText}</p>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="mt-2"
                  onClick={() => void loadSummary(false, true)}
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Thử lại</span>
                </Button>
              </div>
            ) : !summary || summary.items.length === 0 ? (
              <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-border bg-neutral px-4 py-7 text-center">
                <CheckCircle2
                  className="h-7 w-7 text-success-text"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
                <p className="mt-2 text-xs font-semibold text-on-surface">
                  Không có cảnh báo đang chờ trong hộp thư
                </p>
                <p className="mt-1 text-[11px] text-text-muted">
                  Các thông báo đã xử lý hoặc đang tạm ẩn xem được trong mục
                  Hỗ trợ quyết định.
                </p>
              </div>
            ) : (
              <div className="space-y-2">
                {summary.items.map((item) => (
                  <div
                    key={item.alert_id}
                    className={cn(
                      "rounded-lg border p-2.5 transition-colors",
                      item.is_read
                        ? "border-border bg-surface"
                        : "border-primary/30 bg-primary-soft/35",
                    )}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge
                          variant={mapAlertSeverityBadgeVariant(item.severity)}
                        >
                          {item.severity_label_vi}
                        </Badge>
                        <span className="text-[11px] font-medium text-text-secondary">
                          {item.source_domain_label_vi}
                        </span>
                      </div>
                      <span className="shrink-0 text-[10px] text-text-muted tabular-nums">
                        {formatDateTimeVi(item.last_seen_at)}
                      </span>
                    </div>

                    <p className="mt-1.5 line-clamp-2 text-xs font-semibold text-on-surface">
                      {item.headline_vi}
                    </p>

                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-1.5 text-[11px]">
                      <div className="flex items-center gap-2">
                        {!item.is_read ? (
                          <button
                            type="button"
                            disabled={busyActionId === item.alert_id}
                            onClick={() => void handleMarkOneRead(item.alert_id)}
                            className="cursor-pointer font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                          >
                            Đã đọc
                          </button>
                        ) : (
                          <span className="text-text-muted">Đã đọc</span>
                        )}
                        <button
                          type="button"
                          disabled={busyActionId === item.alert_id}
                          onClick={() => void handleSnooze4h(item.alert_id)}
                          className="inline-flex cursor-pointer items-center gap-1 text-text-secondary hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                        >
                          <Clock className="h-3 w-3" aria-hidden="true" />
                          <span>Ẩn 4h</span>
                        </button>
                      </div>

                      <Link
                        href={`/decisions?tab=inbox&alert_id=${encodeURIComponent(item.alert_id)}`}
                        onClick={() => setOpen(false)}
                        className="inline-flex items-center gap-1 font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                      >
                        <span>Mở xử lý</span>
                        <ArrowRight className="h-3 w-3" aria-hidden="true" />
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="flex items-center justify-between gap-2 border-t border-border bg-surface-subtle/60 px-4 py-2.5 text-xs rounded-b-xl">
            <Link
              href="/decisions?tab=inbox&subtab=tasks"
              onClick={() => setOpen(false)}
              className="inline-flex items-center gap-1.5 font-medium text-text-secondary hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
            >
              <ListTodo className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Việc cần làm</span>
            </Link>
            <Link
              href="/decisions?tab=inbox"
              data-testid="header-d01-open-inbox-link"
              onClick={() => setOpen(false)}
              className="inline-flex items-center gap-1 font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
            >
              <span>Mở hộp thư cảnh báo</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>
      ) : null}
    </div>
  );
}
