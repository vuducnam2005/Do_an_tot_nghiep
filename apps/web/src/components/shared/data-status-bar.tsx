"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Clock3, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  clearInFlightGetRequests,
  fetchReportDataStatus,
  requestReportDataRefresh,
} from "@/lib/api/client";
import { formatDateTimeVi, formatDateVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { ReportDataState, ReportDataStatus } from "@/types/report-status";

const POLL_WHILE_UPDATING_MS = 4_000;
const POLL_IDLE_MS = 60_000;

const LOOK: Record<ReportDataState, { box: string; icon: string; Icon: typeof CheckCircle2 }> = {
  UP_TO_DATE: { box: "border-border bg-surface", icon: "text-success-text", Icon: CheckCircle2 },
  UPDATING: { box: "border-primary/25 bg-primary-soft", icon: "text-primary", Icon: RefreshCw },
  INCOMPLETE: { box: "border-warning-border bg-warning-bg", icon: "text-warning-text", Icon: Clock3 },
  FAILED: { box: "border-danger-border bg-danger-bg", icon: "text-danger-text", Icon: AlertTriangle },
};

/**
 * Tells how current the figures on the page are. Calls onNewFigures once whenever a newer set of figures
 * comes into use, so the page can reload without the person pressing anything.
 */
export function DataStatusBar({
  onNewFigures,
  className,
  quiet = false,
}: {
  onNewFigures?: (status: ReportDataStatus) => void;
  className?: string;
  /** Show nothing while the figures are current; keep checking in the background. */
  quiet?: boolean;
}) {
  const [status, setStatus] = useState<ReportDataStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const snapshotRef = useRef<string | null>(null);
  const onNewFiguresRef = useRef(onNewFigures);

  useEffect(() => {
    onNewFiguresRef.current = onNewFigures;
  }, [onNewFigures]);

  const accept = useCallback((next: ReportDataStatus) => {
    const before = snapshotRef.current;
    snapshotRef.current = next.snapshot_id;
    setStatus(next);
    if (before !== null && next.snapshot_id !== null && before !== next.snapshot_id) {
      clearInFlightGetRequests();
      onNewFiguresRef.current?.(next);
    }
  }, []);

  const updating = status?.state === "UPDATING";
  useEffect(() => {
    const controller = new AbortController();
    const check = async () => {
      if (document.visibilityState === "hidden") return;
      try {
        accept(await fetchReportDataStatus(controller.signal));
      } catch {
        // The page keeps its figures; the next check tries again.
      }
    };
    const first = window.setTimeout(() => void check(), 0);
    const timer = window.setInterval(
      () => void check(),
      updating ? POLL_WHILE_UPDATING_MS : POLL_IDLE_MS,
    );
    return () => {
      controller.abort();
      window.clearTimeout(first);
      window.clearInterval(timer);
    };
  }, [accept, updating]);

  if (!status || (quiet && status.state === "UP_TO_DATE")) return null;
  const isCurrent = status.state === "UP_TO_DATE";

  const refresh = async () => {
    setBusy(true);
    setError(null);
    try {
      accept(await requestReportDataRefresh());
    } catch (err) {
      setError(formatUserFacingError(err, "Chưa gửi được yêu cầu cập nhật. Vui lòng thử lại."));
    } finally {
      setBusy(false);
    }
  };

  const { box, icon, Icon } = LOOK[status.state];
  const canRefresh = status.can_refresh && (status.state === "INCOMPLETE" || status.state === "FAILED");

  return (
    <section
      aria-label="Tình trạng cập nhật số liệu"
      data-testid="report-data-status"
      data-state={status.state}
      className={cn(
        "flex flex-col gap-2 text-xs sm:flex-row sm:items-center sm:justify-between print:hidden",
        isCurrent ? "px-0.5" : cn("rounded-xl border px-3.5 py-2.5", box),
        className,
      )}
    >
      <div className="flex min-w-0 items-start gap-2">
        <Icon
          className={cn("mt-0.5 h-4 w-4 shrink-0", icon, status.state === "UPDATING" && "motion-safe:animate-spin")}
          aria-hidden="true"
        />
        <div className="min-w-0 space-y-0.5">
          <p className="leading-5 text-text-secondary tabular-nums">
            <strong className="font-semibold text-on-surface" role="status">
              {status.title_vi}
            </strong>
            {status.data_updated_at ? <> · Số liệu lúc {formatDateTimeVi(status.data_updated_at)}</> : null}
            {status.latest_data_date ? <> · Bán hàng đến ngày {formatDateVi(status.latest_data_date)}</> : null}
            {status.latest_return_date && status.latest_return_date > (status.latest_data_date ?? "") ? (
              <> · Trả hàng đến ngày {formatDateVi(status.latest_return_date)}</>
            ) : null}
          </p>
          {status.state !== "UP_TO_DATE" && status.message_vi ? (
            <p className="text-text-secondary">{status.message_vi}</p>
          ) : null}
          {error ? (
            <p role="alert" className="font-medium text-danger-text">
              {error}
            </p>
          ) : null}
        </div>
      </div>
      {canRefresh ? (
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => void refresh()}
          disabled={busy}
          data-testid="report-data-refresh"
          className="shrink-0 self-start bg-surface sm:self-auto"
        >
          <RefreshCw className={cn("h-3.5 w-3.5", busy && "motion-safe:animate-spin")} aria-hidden="true" />
          <span>{status.state === "FAILED" ? "Thử cập nhật lại" : "Cập nhật báo cáo"}</span>
        </Button>
      ) : null}
    </section>
  );
}
