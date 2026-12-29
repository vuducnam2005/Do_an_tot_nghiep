"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Bell,
  Check,
  CheckCheck,
  CheckCircle2,
  Headphones,
  ListTodo,
  RefreshCw,
} from "lucide-react";
import { getBellAriaLabel } from "@/components/alerts/alert-helpers";
import { API_STATUS_REFRESH_EVENT } from "@/components/layout/api-status-badge";
import { useNotificationCenter } from "@/components/layout/notification-center-provider";
import {
  getAlertHref,
  groupBellAlerts,
  shortHeadline,
} from "@/components/layout/notification-groups";
import { Button } from "@/components/ui/button";
import { CountBadge } from "@/components/ui/count-badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ALERTS_REFRESH_EVENT,
  dispatchAlertsRefreshEvent,
  fetchAlertsInboxSummary,
  markAlertReadState,
  markAllAlertsRead,
} from "@/lib/api/client";
import {
  invalidateShellProbeCache,
  readShellProbeCache,
  runDeduplicatedShellProbe,
} from "@/lib/api/runtime-cache";
import { formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { cn } from "@/lib/utils";
import type { AlertInboxSummaryResponse } from "@/types/alerts";

export function NotificationBellMenu({
  canViewAlerts,
  userId,
}: {
  canViewAlerts: boolean;
  userId?: number;
}) {
  const {
    summary: navSummary,
    syncStatus,
    alertPulseLevel,
    alertPulseKey,
  } = useNotificationCenter();

  const cacheKey = `u:${userId ?? 0}:alerts-inbox`;
  const initialCached = readShellProbeCache<AlertInboxSummaryResponse>(cacheKey);
  const [open, setOpen] = useState(false);
  const [detailSummary, setDetailSummary] =
    useState<AlertInboxSummaryResponse | null>(initialCached);
  const [status, setStatus] = useState<"loading" | "ready" | "error">(
    initialCached ? "ready" : "loading",
  );
  const [errorText, setErrorText] = useState("");
  const [busyActionId, setBusyActionId] = useState<string | null>(null);
  const [politeActionAnnouncement, setPoliteActionAnnouncement] = useState("");

  const containerRef = useRef<HTMLDivElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);

  const loadDetailFeed = useCallback(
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
          () => fetchAlertsInboxSummary({ limit: 25 }),
          { force, ttlMs: 15_000 },
        );
        setDetailSummary(res);
        setErrorText("");
        setStatus("ready");
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setErrorText(
          formatUserFacingError(
            err,
            "Chưa thể tải danh sách thông báo lúc này.",
          ),
        );
        setStatus("error");
      }
    },
    [cacheKey, canViewAlerts],
  );

  // Only refresh the detailed popover list on demand or when open + refresh event fires.
  useEffect(() => {
    if (!canViewAlerts) {
      return;
    }
    const handleRefresh = () => {
      invalidateShellProbeCache(cacheKey);
      if (open) {
        void loadDetailFeed(true, true);
      }
    };
    window.addEventListener(ALERTS_REFRESH_EVENT, handleRefresh);
    window.addEventListener(API_STATUS_REFRESH_EVENT, handleRefresh);
    return () => {
      window.removeEventListener(ALERTS_REFRESH_EVENT, handleRefresh);
      window.removeEventListener(API_STATUS_REFRESH_EVENT, handleRefresh);
    };
  }, [cacheKey, canViewAlerts, loadDetailFeed, open]);

  useRealtimeDomains(
    ["decisions_alerts", "inventory", "sales", "commerce_orders", "org_ops", "cskh", "messages_directives"],
    useCallback(() => {
      invalidateShellProbeCache(cacheKey);
      if (open) {
        void loadDetailFeed(true, true);
      }
    }, [cacheKey, loadDetailFeed, open]),
    { enabled: canViewAlerts && open, debounceMs: 300 },
  );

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

  const canUseCskh = Boolean(navSummary?.website_admin?.can_cskh);
  const cskhUnreadTickets = canUseCskh
    ? (navSummary?.website_admin?.cskh_unread_tickets_count ?? 0)
    : 0;
  const cskhUnreadMessages = canUseCskh
    ? (navSummary?.website_admin?.cskh_unread_messages_count ?? 0)
    : 0;

  if (!canViewAlerts && !navSummary?.policies?.can_view && !canUseCskh) {
    return null;
  }

  const navAlerts = navSummary?.alerts;
  const alertUnreadCount = navAlerts?.can_view
    ? navAlerts.unread_count
    : (detailSummary?.unread_count ?? 0);
  const unreadCount =
    (navSummary?.policies?.unconfirmed_count ?? 0) +
    alertUnreadCount +
    cskhUnreadTickets;
  const unresolvedCount =
    navAlerts?.can_view
      ? navAlerts.unresolved_count
      : (detailSummary?.unresolved_count ??
        (detailSummary
          ? detailSummary.active_open_count + detailSummary.acknowledged_count
          : 0));
  const unreadCritical =
    navAlerts?.can_view
      ? navAlerts.unread_critical_count
      : (detailSummary?.unread_critical_count ?? 0);

  const decisions = navSummary?.decisions;
  const pendingApprovals = decisions?.can_approve
    ? decisions.pending_proposals_count + (decisions.pending_plans_count ?? 0)
    : 0;
  const directives = navSummary?.policies;
  const waitingDirectives = directives?.unconfirmed_count ?? 0;
  const groups = groupBellAlerts(detailSummary?.items ?? [], {
    stockout: navAlerts?.stockout_open_count,
    surge: navAlerts?.surge_open_count,
    other: navAlerts
      ? navAlerts.active_open_count -
        (navAlerts.stockout_open_count ?? 0) -
        (navAlerts.surge_open_count ?? 0)
      : undefined,
  });

  const badgeTone = unreadCritical > 0 ? "critical" : "danger";
  const bellSurfacePulseClass =
    alertPulseLevel === "critical"
      ? "rda-alert-surface-pulse-critical border-danger-border bg-danger-bg/60 text-danger-text"
      : alertPulseLevel === "warning"
        ? "rda-alert-surface-pulse-warning border-warning-border bg-warning-bg/60 text-warning-text"
        : "";

  const bellAriaLabel =
    unreadCount > 0
      ? `${getBellAriaLabel(unreadCount)}${unresolvedCount > unreadCount ? `, ${unresolvedCount} cảnh báo chưa xử lý` : ""}`
      : unresolvedCount > 0
        ? `Hộp thư thông báo (không có thông báo chưa đọc, ${unresolvedCount} cảnh báo chưa xử lý xong)`
        : getBellAriaLabel(0);

  const syncAfterMutation = async () => {
    invalidateShellProbeCache(cacheKey);
    dispatchAlertsRefreshEvent();
    await loadDetailFeed(true, true);
  };

  const handleMarkOneRead = async (alertId: string) => {
    setBusyActionId(alertId);
    try {
      await markAlertReadState(alertId, true);
      setPoliteActionAnnouncement(
        "Đã đánh dấu thông báo là đã đọc. Trạng thái xử lý cảnh báo vẫn được giữ nguyên.",
      );
      await syncAfterMutation();
    } catch {
      setPoliteActionAnnouncement("Không thể cập nhật trạng thái đọc lúc này.");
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
      await syncAfterMutation();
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
        data-alert-pulse={alertPulseLevel}
        aria-label={bellAriaLabel}
        title={bellAriaLabel}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls="header-notification-popover"
        onClick={() => {
          const nextOpen = !open;
          setOpen(nextOpen);
          if (nextOpen) {
            void loadDetailFeed(detailSummary !== null, true);
          }
        }}
        className={cn(
          "relative inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-lg border border-border bg-neutral/60 text-on-surface transition-colors duration-150 hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:h-8 sm:w-8",
          bellSurfacePulseClass,
        )}
      >
        <Bell className="h-4 w-4" strokeWidth={1.85} aria-hidden="true" />
        {unreadCount > 0 ? (
          <CountBadge
            count={unreadCount}
            label="thông báo chưa đọc"
            tone={badgeTone}
            size="xs"
            pulse={alertPulseLevel}
            pulseKey={alertPulseKey}
            decorative
            testId="header-d01-unread-badge"
            className="absolute -top-1.5 -right-1.5 ring-2 ring-surface"
          />
        ) : unresolvedCount > 0 ? (
          <span
            data-testid="header-d01-unresolved-indicator"
            aria-hidden="true"
            title={`${unresolvedCount} cảnh báo đã đọc nhưng chưa đóng xử lý`}
            className="absolute -top-0.5 -right-0.5 h-2.5 w-2.5 rounded-full bg-[var(--badge-count-warning-bg)] ring-2 ring-surface"
          />
        ) : null}
      </button>

      {open ? (
        <div
          id="header-notification-popover"
          data-testid="header-d01-notification-popover"
          role="dialog"
          aria-label="Hộp thư thông báo nhanh"
          className="fixed top-16 right-3 left-3 z-40 max-h-[85vh] overflow-y-auto rounded-xl border border-border bg-surface shadow-xl sm:absolute sm:top-full sm:right-0 sm:left-auto sm:mt-2 sm:w-[420px]"
        >
          <div className="flex items-start justify-between gap-2 border-b border-border px-4 py-3">
            <div className="min-w-0">
              <h2 className="text-sm font-semibold text-on-surface">
                Cần chú ý{" "}
                <span className="font-normal text-text-secondary tabular-nums">
                  · {formatNumberVi(unreadCount)} chưa đọc
                </span>
              </h2>
              {syncStatus === "DEGRADED" ? (
                <p className="mt-0.5 text-[10.5px] font-medium text-warning-text">
                  Đang đồng bộ lại kết nối, giữ nguyên số đếm gần nhất.
                </p>
              ) : null}
            </div>
            {alertUnreadCount > 0 ? (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                data-testid="header-d01-read-all-btn"
                disabled={busyActionId === "ALL"}
                onClick={() => void handleMarkAllRead()}
                className="h-7 shrink-0 px-2 text-xs"
              >
                <CheckCheck className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Đọc hết</span>
              </Button>
            ) : null}
          </div>

          {canUseCskh && (cskhUnreadTickets > 0 || cskhUnreadMessages > 0) ? (
            <section
              data-testid="bell-group-cskh"
              className="mx-3 mt-3 rounded-lg border border-emerald-200 bg-emerald-50/90 px-3 py-2.5"
            >
              <Link
                href="/website-admin?section=cskh"
                onClick={() => setOpen(false)}
                className="flex items-center justify-between gap-3 rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <div className="flex min-w-0 items-start gap-2.5">
                  <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[#15803D] text-white">
                    <Headphones className="h-3.5 w-3.5" aria-hidden="true" />
                  </span>
                  <div className="min-w-0">
                    <p className="text-[13px] font-semibold text-[#0B5329]">
                      Phản hồi &amp; Hỗ trợ khách hàng
                    </p>
                    <p className="mt-0.5 text-xs text-[#166534] tabular-nums">
                      Có {formatNumberVi(cskhUnreadTickets || cskhUnreadMessages)} yêu cầu hỗ trợ khách hàng chưa đọc
                      {cskhUnreadMessages > cskhUnreadTickets
                        ? ` (${formatNumberVi(cskhUnreadMessages)} tin mới)`
                        : ""}
                    </p>
                  </div>
                </div>
                <ArrowRight className="h-4 w-4 shrink-0 text-[#15803D]" aria-hidden="true" />
              </Link>
            </section>
          ) : null}

          {pendingApprovals > 0 ? (
            <Link
              href="/decisions?tab=proposals"
              data-testid="bell-group-approvals"
              onClick={() => setOpen(false)}
              className="mx-3 mt-3 flex items-center justify-between gap-3 rounded-lg border border-warning-border bg-warning-bg px-3 py-2.5 text-[13px] font-semibold text-warning-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span>Chờ phê duyệt: {formatNumberVi(pendingApprovals)} đề xuất</span>
              <ArrowRight className="h-4 w-4 shrink-0" aria-hidden="true" />
            </Link>
          ) : null}
          {waitingDirectives > 0 ? (
            <section data-testid="bell-group-policies" className="mx-3 mt-3 rounded-lg border border-danger-border bg-danger-bg/50 px-3 py-2.5">
              <Link
                href="/messages?tab=policies&show=UNCONFIRMED"
                onClick={() => setOpen(false)}
                className="flex items-center justify-between gap-3 rounded text-[13px] font-semibold text-danger-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <span>{formatNumberVi(waitingDirectives)} chính sách chờ bạn xác nhận</span>
                <ArrowRight className="h-4 w-4 shrink-0" aria-hidden="true" />
              </Link>
              <ul className="mt-1 space-y-0.5">
                {directives?.newest.map((item) => (
                  <li key={item.directive_id}>
                    <Link
                      href={`/messages?tab=policies&directive=${encodeURIComponent(item.directive_id)}`}
                      onClick={() => setOpen(false)}
                      className="block truncate rounded py-0.5 text-[13px] text-on-surface hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      {item.title}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
          <div className="max-h-[420px] overflow-y-auto p-3">
            {status === "loading" && !detailSummary ? (
              <div className="space-y-2" aria-label="Đang tải thông báo">
                <Skeleton className="h-16 w-full rounded-lg" />
                <Skeleton className="h-16 w-full rounded-lg" />
              </div>
            ) : status === "error" && !detailSummary ? (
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
                  onClick={() => void loadDetailFeed(false, true)}
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Thử lại</span>
                </Button>
              </div>
            ) : !detailSummary || detailSummary.items.length === 0 ? (
              <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-border bg-neutral px-4 py-7 text-center">
                <CheckCircle2
                  className="h-7 w-7 text-success-text"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
                <p className="mt-2 text-xs font-semibold text-on-surface">
                  Không có cảnh báo nào đang chờ
                </p>
              </div>
            ) : (
              <div className="space-y-4">
                {groups.map((group) => (
                  <section key={group.id} data-testid={`bell-group-${group.id}`}>
                    <h3 className="flex items-center gap-2 px-1 text-xs font-semibold text-on-surface">
                      <span
                        aria-hidden="true"
                        className={cn(
                          "h-2 w-2 rounded-full",
                          group.id === "stockout"
                            ? "bg-[var(--badge-count-bg)]"
                            : group.id === "surge"
                              ? "bg-tertiary"
                              : "bg-border-strong",
                        )}
                      />
                      {group.title}
                      <span className="font-normal text-text-secondary tabular-nums">
                        {formatNumberVi(group.total)}
                      </span>
                    </h3>
                    <ul className="mt-1">
                      {group.items.map((item) => (
                        <li
                          key={item.alert_id}
                          data-testid={`bell-alert-item-${item.alert_id}`}
                          className="group/item flex items-center gap-1 rounded-lg hover:bg-surface-subtle"
                        >
                          <Link
                            href={getAlertHref(item)}
                            onClick={() => {
                              setOpen(false);
                              if (!item.is_read) void handleMarkOneRead(item.alert_id);
                            }}
                            className="min-w-0 flex-1 rounded-lg px-2 py-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                          >
                            <span
                              className={cn(
                                "block truncate text-[13px] text-on-surface",
                                item.is_read ? "font-normal" : "font-semibold",
                              )}
                            >
                              {shortHeadline(item.headline_vi)}
                            </span>
                            <span className="block truncate text-xs text-text-secondary">
                              {item.summary_vi}
                            </span>
                          </Link>
                          {!item.is_read ? (
                            <button
                              type="button"
                              data-testid={`bell-mark-read-${item.alert_id}`}
                              aria-label="Đánh dấu đã đọc"
                              title="Đánh dấu đã đọc"
                              disabled={busyActionId === item.alert_id}
                              onClick={() => void handleMarkOneRead(item.alert_id)}
                              className="inline-flex h-9 w-9 shrink-0 cursor-pointer items-center justify-center rounded-lg text-text-muted hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            >
                              <Check className="h-4 w-4" aria-hidden="true" />
                            </button>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                    {group.allHref ? (
                      <Link
                        href={group.allHref}
                        onClick={() => setOpen(false)}
                        className="ml-2 inline-block rounded py-1 text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        Xem tất cả {formatNumberVi(group.total)}
                      </Link>
                    ) : null}
                  </section>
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
