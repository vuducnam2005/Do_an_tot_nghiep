"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Database,
  History,
  Loader2,
  RefreshCw,
  RotateCcw,
  Scale,
  SearchCheck,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import {
  CDC_EVENT_STATUS_META_VI,
  CDC_OPERATION_LABELS_VI,
  CONNECTOR_TYPE_LABELS_VI,
  DLQ_STAGE_LABELS_VI,
  DLQ_STATUS_META_VI,
  formatObservedLagVi,
  formatObservedLatencyVi,
  isPullConnectorType,
  RECONCILIATION_STATUS_META_VI,
  SCHEMA_DRIFT_POLICY_LABELS_VI,
  SCHEMA_DRIFT_STATUS_META_VI,
} from "@/components/sources/connect-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  acknowledgeSourceSchemaDrift,
  discoverDataSourceSchema,
  fetchSourceGovernance,
  resolveSourceDeadLetter,
  triggerDataSourceBackfill,
  triggerSourceReconciliation,
} from "@/lib/api/client";
import {
  formatCurrencyVnd,
  formatDateTimeVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import {
  formatUserFacingError,
  sanitizeBusinessNote,
} from "@/lib/plain-language";
import type {
  DataSourcePublic,
  SourceDeadLetterItem,
  SourceGovernanceResponse,
  SourceSchemaSnapshotItem,
} from "@/types/sources";

interface SourceGovernancePanelProps {
  source: DataSourcePublic;
  canManageSources: boolean;
  onRefreshParent: () => Promise<void>;
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

export function SourceGovernancePanel({
  source,
  canManageSources,
  onRefreshParent,
}: SourceGovernancePanelProps) {
  const [governance, setGovernance] = useState<SourceGovernanceResponse | null>(
    null,
  );
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [actionBusy, setActionBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<{
    kind: "success" | "error";
    text: string;
  } | null>(null);

  const [windowStart, setWindowStart] = useState("");
  const [windowEnd, setWindowEnd] = useState("");
  const [preserveWatermark, setPreserveWatermark] = useState(true);

  const loadGovernance = useCallback(
    async (signal?: AbortSignal) => {
      setIsLoading(true);
      setLoadError("");
      try {
        const res = await fetchSourceGovernance(source.source_id, signal);
        if (signal?.aborted) {
          return;
        }
        setGovernance(res);
      } catch (error) {
        if (isAbortError(error) || signal?.aborted) {
          return;
        }
        setLoadError(
          formatUserFacingError(
            error,
            "Không thể tải thông tin quản trị và đối soát của nguồn dữ liệu này.",
          ),
        );
      } finally {
        if (!signal?.aborted) {
          setIsLoading(false);
        }
      }
    },
    [source.source_id],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadGovernance(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadGovernance]);

  const handleDiscover = async () => {
    if (!canManageSources || actionBusy) {
      return;
    }
    setActionBusy("discover");
    setNotice(null);
    try {
      const res = await discoverDataSourceSchema(source.source_id);
      setNotice({
        kind: res.drift_blocked ? "error" : "success",
        text: sanitizeBusinessNote(
          `${res.message} (Độ trễ thực đo: ${formatObservedLatencyVi(res.observed_latency_ms)}).`,
        ),
      });
      await Promise.all([loadGovernance(), onRefreshParent()]);
    } catch (error) {
      setNotice({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể khảo sát cấu trúc cột từ nguồn dữ liệu lúc này.",
        ),
      });
    } finally {
      setActionBusy(null);
    }
  };

  const handleAcknowledgeDrift = async (snap: SourceSchemaSnapshotItem) => {
    if (!canManageSources || actionBusy) {
      return;
    }
    setActionBusy(`ack-${snap.snapshot_id}`);
    setNotice(null);
    try {
      await acknowledgeSourceSchemaDrift(
        source.source_id,
        snap.snapshot_id,
        "Đã kiểm tra và xác nhận cấu trúc cột mới.",
      );
      setNotice({
        kind: "success",
        text: `Đã xác nhận thay đổi cấu trúc phiên bản #${formatNumberVi(snap.schema_version)} và mở khóa đồng bộ.`,
      });
      await Promise.all([loadGovernance(), onRefreshParent()]);
    } catch (error) {
      setNotice({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể xác nhận thay đổi cấu trúc cột.",
        ),
      });
    } finally {
      setActionBusy(null);
    }
  };

  const handleBackfill = async () => {
    if (!canManageSources || actionBusy) {
      return;
    }
    if (!windowStart || !windowEnd) {
      setNotice({
        kind: "error",
        text: "Vui lòng chọn đầy đủ ngày bắt đầu và ngày kết thúc để chạy kéo bù kỳ cũ.",
      });
      return;
    }
    setActionBusy("backfill");
    setNotice(null);
    try {
      const run = await triggerDataSourceBackfill(source.source_id, {
        window_start: windowStart,
        window_end: windowEnd,
        preserve_watermark: preserveWatermark,
      });
      setNotice({
        kind: "success",
        text: `Đã kéo bù kỳ cũ: đọc ${formatNumberVi(run.records_fetched)} dòng, ghi nhận ${formatNumberVi(run.records_committed)} đơn mới, bỏ qua ${formatNumberVi(run.skipped_duplicates)} trùng lặp.`,
      });
      await Promise.all([loadGovernance(), onRefreshParent()]);
    } catch (error) {
      setNotice({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Kéo bù kỳ cũ không thành công; dấu mốc đồng bộ hiện tại được giữ nguyên.",
        ),
      });
    } finally {
      setActionBusy(null);
    }
  };

  const handleReconcile = async () => {
    if (!canManageSources || actionBusy) {
      return;
    }
    setActionBusy("reconcile");
    setNotice(null);
    try {
      const res = await triggerSourceReconciliation(source.source_id, {
        window_start: windowStart || null,
        window_end: windowEnd || null,
      });
      const meta = RECONCILIATION_STATUS_META_VI[res.reconciliation_status];
      setNotice({
        kind: res.reconciliation_status === "MATCHED" ? "success" : "error",
        text: `Đối soát hoàn tất (${meta.label}): nguồn ${formatNumberVi(res.source_record_count)} đơn · nền tảng ${formatNumberVi(res.platform_record_count)} đơn · thiếu ${formatNumberVi(res.missing_in_platform_count)} đơn.`,
      });
      await Promise.all([loadGovernance(), onRefreshParent()]);
    } catch (error) {
      setNotice({
        kind: "error",
        text: formatUserFacingError(error, "Không thể chạy đối soát nguồn lúc này."),
      });
    } finally {
      setActionBusy(null);
    }
  };

  const handleResolveDlq = async (
    item: SourceDeadLetterItem,
    action: "REPLAY" | "DISMISS",
  ) => {
    if (!canManageSources || actionBusy) {
      return;
    }
    setActionBusy(`dlq-${action}-${item.dlq_id}`);
    setNotice(null);
    try {
      const res = await resolveSourceDeadLetter(source.source_id, item.dlq_id, {
        action,
        note:
          action === "REPLAY"
            ? "Phát lại bản ghi lỗi từ màn hình quản trị kết nối."
            : "Đã rà soát đối soát và đóng bản ghi theo quy trình.",
      });
      setNotice({
        kind: "success",
        text: sanitizeBusinessNote(res.message),
      });
      await Promise.all([loadGovernance(), onRefreshParent()]);
    } catch (error) {
      setNotice({
        kind: "error",
        text: formatUserFacingError(
          error,
          action === "REPLAY"
            ? "Không thể phát lại bản ghi lỗi này."
            : "Không thể đóng bản ghi đối soát.",
        ),
      });
    } finally {
      setActionBusy(null);
    }
  };

  const activeSource = governance?.source ?? source;
  const isPull = isPullConnectorType(activeSource.connector_type);

  return (
    <div className="space-y-5" data-testid="source-governance-panel">
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <Database className="h-4 w-4 text-primary" aria-hidden="true" />
                <span>Quản trị &amp; đối soát: {activeSource.name}</span>
              </CardTitle>
              <CardDescription className="mt-0.5">
                {CONNECTOR_TYPE_LABELS_VI[activeSource.connector_type]} · Chính
                sách thay đổi cột:{" "}
                {SCHEMA_DRIFT_POLICY_LABELS_VI[activeSource.schema_drift_policy]}
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {activeSource.schema_drift_blocked ? (
                <Badge variant="danger">Đang khóa do đổi cấu trúc cột</Badge>
              ) : (
                <Badge variant="success">Cấu trúc hợp lệ</Badge>
              )}
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={isLoading || Boolean(actionBusy)}
                onClick={() => void loadGovernance()}
              >
                <RefreshCw
                  className={isLoading ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"}
                  aria-hidden="true"
                />
                <span>Tải lại</span>
              </Button>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-2 gap-3 rounded-xl border border-border bg-neutral/50 p-3.5 text-xs sm:grid-cols-4">
            <div>
              <p className="text-text-muted">Độ trễ đồng bộ thực đo</p>
              <p className="mt-0.5 font-semibold text-on-surface tabular-nums">
                {formatObservedLatencyVi(activeSource.observed_latency_ms)}
              </p>
            </div>
            <div>
              <p className="text-text-muted">Độ trễ dữ liệu từ nguồn</p>
              <p className="mt-0.5 font-semibold text-on-surface tabular-nums">
                {formatObservedLagVi(activeSource.observed_lag_seconds)}
              </p>
            </div>
            <div>
              <p className="text-text-muted">Ngưỡng mục tiêu</p>
              <p className="mt-0.5 font-semibold text-on-surface tabular-nums">
                {activeSource.sla_target_seconds
                  ? formatObservedLagVi(activeSource.sla_target_seconds)
                  : "Chưa đặt ngưỡng"}
              </p>
            </div>
            <div>
              <p className="text-text-muted">Bản ghi chờ khôi phục</p>
              <p className="mt-0.5 font-semibold text-on-surface tabular-nums">
                {formatNumberVi(activeSource.pending_dead_letters_count)} bản ghi
              </p>
            </div>
          </div>

          {notice ? (
            <div
              role={notice.kind === "error" ? "alert" : "status"}
              className={
                notice.kind === "error"
                  ? "flex items-start gap-2 rounded-lg border border-danger-border bg-danger-bg/60 px-3 py-2.5 text-xs text-danger-text"
                  : "flex items-start gap-2 rounded-lg border border-success-border bg-success-bg/70 px-3 py-2.5 text-xs text-success-text"
              }
            >
              {notice.kind === "error" ? (
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              ) : (
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              )}
              <span>{notice.text}</span>
            </div>
          ) : null}

          {canManageSources ? (
            <div className="space-y-3 rounded-xl border border-border bg-surface p-3.5 text-xs">
              <p className="font-semibold text-on-surface">
                Thao tác khảo sát cột, kéo bù kỳ cũ và đối soát số liệu
              </p>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <label
                    htmlFor="gov-win-start"
                    className="mb-1 block text-[11px] text-text-muted"
                  >
                    Từ ngày (kéo bù / đối soát)
                  </label>
                  <input
                    id="gov-win-start"
                    type="date"
                    value={windowStart}
                    onChange={(e) => setWindowStart(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                  />
                </div>
                <div>
                  <label
                    htmlFor="gov-win-end"
                    className="mb-1 block text-[11px] text-text-muted"
                  >
                    Đến ngày (kéo bù / đối soát)
                  </label>
                  <input
                    id="gov-win-end"
                    type="date"
                    value={windowEnd}
                    onChange={(e) => setWindowEnd(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                  />
                </div>
                {isPull ? (
                  <div className="flex items-end sm:col-span-2">
                    <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-border bg-neutral/40 px-3 py-2 text-xs text-on-surface">
                      <input
                        type="checkbox"
                        checked={preserveWatermark}
                        onChange={(e) => setPreserveWatermark(e.target.checked)}
                        className="h-4 w-4 rounded border-border text-primary"
                      />
                      <span>Giữ nguyên dấu mốc hiện tại khi kéo bù kỳ cũ</span>
                    </label>
                  </div>
                ) : null}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {isPull ? (
                  <>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={Boolean(actionBusy)}
                      onClick={() => void handleDiscover()}
                    >
                      {actionBusy === "discover" ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                      ) : (
                        <SearchCheck className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      <span>Khảo sát cấu trúc cột</span>
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={Boolean(actionBusy)}
                      onClick={() => void handleBackfill()}
                    >
                      {actionBusy === "backfill" ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                      ) : (
                        <History className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      <span>Chạy kéo bù kỳ cũ</span>
                    </Button>
                  </>
                ) : null}
                <Button
                  type="button"
                  size="sm"
                  disabled={Boolean(actionBusy)}
                  onClick={() => void handleReconcile()}
                >
                  {actionBusy === "reconcile" ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <Scale className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  <span>Chạy đối soát số liệu</span>
                </Button>
              </div>
            </div>
          ) : null}
        </CardContent>
      </Card>

      {isLoading && !governance ? (
        <div className="space-y-3" aria-label="Đang tải chi tiết quản trị nguồn">
          <Skeleton className="h-32 w-full rounded-xl" />
          <Skeleton className="h-36 w-full rounded-xl" />
        </div>
      ) : loadError ? (
        <Card>
          <CardContent className="py-6 text-center text-xs text-danger-text">
            <ShieldAlert className="mx-auto h-7 w-7" aria-hidden="true" />
            <p className="mt-2 font-medium">{loadError}</p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="mt-3"
              onClick={() => void loadGovernance()}
            >
              Thử lại
            </Button>
          </CardContent>
        </Card>
      ) : governance ? (
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
          {/* Watermarks */}
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Activity className="h-4 w-4 text-primary" aria-hidden="true" />
                <span>Dấu mốc đồng bộ tăng dần</span>
              </CardTitle>
              <CardDescription>
                Chỉ tiến lên sau khi giao dịch ghi nhận đơn hàng hoàn tất an toàn.
              </CardDescription>
            </CardHeader>
            <CardContent className="text-xs">
              {governance.watermarks.length === 0 ? (
                <p className="rounded-lg border border-dashed border-border bg-neutral/50 py-5 text-center text-text-muted">
                  Chưa phát sinh dấu mốc đồng bộ cho nguồn này.
                </p>
              ) : (
                <div className="space-y-2.5">
                  {governance.watermarks.map((wm) => (
                    <div
                      key={wm.watermark_id}
                      className="rounded-lg border border-border bg-neutral/40 p-3"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-on-surface">
                          Luồng: {wm.stream_name}
                        </span>
                        <span className="text-[11px] text-text-muted tabular-nums">
                          Cập nhật: {formatDateTimeVi(wm.updated_at)}
                        </span>
                      </div>
                      <div className="mt-2 grid grid-cols-2 gap-2 text-[11px] text-text-secondary">
                        <p className="truncate">
                          Mốc hiện tại:{" "}
                          <strong className="font-mono text-on-surface">
                            {wm.watermark_value ?? "Chưa có"}
                          </strong>
                        </p>
                        <p className="tabular-nums">
                          Độ trễ quan sát:{" "}
                          <strong className="text-on-surface">
                            {formatObservedLagVi(wm.observed_lag_seconds)}
                          </strong>
                        </p>
                        <p className="tabular-nums">
                          Sự kiện đến trễ:{" "}
                          <strong className="text-on-surface">
                            {formatNumberVi(wm.late_events_total)}
                          </strong>
                        </p>
                        <p className="tabular-nums">
                          Sai thứ tự:{" "}
                          <strong className="text-on-surface">
                            {formatNumberVi(wm.out_of_order_total)}
                          </strong>
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Schema Snapshots & Drift */}
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm">
                <ShieldCheck className="h-4 w-4 text-secondary" aria-hidden="true" />
                <span>Ảnh chụp cấu trúc cột &amp; biến động</span>
              </CardTitle>
              <CardDescription>
                Chỉ khảo sát trong đúng bảng hoặc đường dẫn được cấp phép.
              </CardDescription>
            </CardHeader>
            <CardContent className="text-xs">
              {governance.schema_snapshots.length === 0 ? (
                <p className="rounded-lg border border-dashed border-border bg-neutral/50 py-5 text-center text-text-muted">
                  Chưa có ảnh chụp cấu trúc cột nào. Hãy bấm Khảo sát cấu trúc cột.
                </p>
              ) : (
                <div className="space-y-2.5">
                  {governance.schema_snapshots.slice(0, 5).map((snap) => {
                    const meta = SCHEMA_DRIFT_STATUS_META_VI[snap.drift_status];
                    return (
                      <div
                        key={snap.snapshot_id}
                        className="rounded-lg border border-border bg-neutral/40 p-3"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-on-surface tabular-nums">
                            Phiên bản #{formatNumberVi(snap.schema_version)} ·{" "}
                            {formatNumberVi(snap.columns.length)} cột
                          </span>
                          <Badge variant={meta.variant}>{meta.label}</Badge>
                        </div>
                        <p className="mt-1 text-[11px] text-text-muted tabular-nums">
                          Phát hiện lúc {formatDateTimeVi(snap.detected_at)}
                          {snap.acknowledged_by_username
                            ? ` · Đã xác nhận bởi ${snap.acknowledged_by_username}`
                            : ""}
                        </p>
                        {snap.drift_summary.removed_columns.length > 0 ||
                        snap.drift_summary.type_changed_columns.length > 0 ||
                        snap.drift_summary.added_columns.length > 0 ? (
                          <div className="mt-1.5 space-y-0.5 text-[11px] text-text-secondary">
                            {snap.drift_summary.added_columns.length > 0 ? (
                              <p>
                                Cột thêm mới:{" "}
                                {snap.drift_summary.added_columns.join(", ")}
                              </p>
                            ) : null}
                            {snap.drift_summary.removed_columns.length > 0 ? (
                              <p className="text-danger-text">
                                Cột bị xóa:{" "}
                                {snap.drift_summary.removed_columns.join(", ")}
                              </p>
                            ) : null}
                            {snap.drift_summary.type_changed_columns.length > 0 ? (
                              <p className="text-danger-text">
                                Cột đổi kiểu:{" "}
                                {snap.drift_summary.type_changed_columns.join(", ")}
                              </p>
                            ) : null}
                          </div>
                        ) : null}
                        {canManageSources &&
                        snap.drift_status === "BREAKING" &&
                        !snap.acknowledged_at ? (
                          <div className="mt-2">
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              disabled={Boolean(actionBusy)}
                              onClick={() => void handleAcknowledgeDrift(snap)}
                            >
                              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Xác nhận cấu trúc &amp; mở khóa</span>
                            </Button>
                          </div>
                        ) : null}
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Dead-letter recovery queue */}
          <Card className="xl:col-span-2">
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm">
                <RotateCcw className="h-4 w-4 text-tertiary" aria-hidden="true" />
                <span>Hàng đợi khôi phục bản ghi lỗi &amp; cách ly đối soát</span>
              </CardTitle>
              <CardDescription>
                Bản ghi xung đột, đến trễ hoặc yêu cầu xóa lịch sử được giữ lại an
                toàn để phát lại hoặc đối soát có kiểm toán.
              </CardDescription>
            </CardHeader>
            <CardContent className="text-xs">
              {governance.dead_letters.length === 0 ? (
                <p className="rounded-lg border border-dashed border-border bg-neutral/50 py-5 text-center text-text-muted">
                  Không có bản ghi lỗi hay mục cách ly nào đang chờ xử lý.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[700px] border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-border text-text-muted">
                        <th className="py-2 pr-3 font-medium">Mã sự kiện</th>
                        <th className="py-2 pr-3 font-medium">Nhóm nguyên nhân</th>
                        <th className="py-2 pr-3 font-medium">Chi tiết xử lý</th>
                        <th className="py-2 pr-3 font-medium">Trạng thái</th>
                        {canManageSources ? (
                          <th className="py-2 text-right font-medium">Thao tác</th>
                        ) : null}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {governance.dead_letters.map((item) => {
                        const statusMeta = DLQ_STATUS_META_VI[item.status];
                        const canReplay =
                          item.status === "PENDING" &&
                          item.failure_stage !== "TOMBSTONE" &&
                          item.failure_stage !== "SCHEMA_DRIFT";
                        return (
                          <tr key={item.dlq_id}>
                            <td className="py-2.5 pr-3 font-mono text-[11px] text-on-surface">
                              {item.event_key}
                            </td>
                            <td className="py-2.5 pr-3 text-text-secondary">
                              {DLQ_STAGE_LABELS_VI[item.failure_stage]}
                            </td>
                            <td className="max-w-xs py-2.5 pr-3 text-text-secondary">
                              <p>{sanitizeBusinessNote(item.error_message)}</p>
                              {item.resolved_note ? (
                                <p className="mt-0.5 text-[11px] text-text-muted">
                                  Ghi chú: {sanitizeBusinessNote(item.resolved_note)}
                                </p>
                              ) : null}
                            </td>
                            <td className="py-2.5 pr-3">
                              <Badge variant={statusMeta.variant}>
                                {statusMeta.label}
                              </Badge>
                            </td>
                            {canManageSources ? (
                              <td className="py-2.5 text-right">
                                {item.status === "PENDING" ? (
                                  <div className="inline-flex flex-wrap justify-end gap-1.5">
                                    {canReplay ? (
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="outline"
                                        disabled={Boolean(actionBusy)}
                                        onClick={() =>
                                          void handleResolveDlq(item, "REPLAY")
                                        }
                                      >
                                        <RotateCcw
                                          className="h-3.5 w-3.5"
                                          aria-hidden="true"
                                        />
                                        <span>Phát lại</span>
                                      </Button>
                                    ) : null}
                                    <Button
                                      type="button"
                                      size="sm"
                                      variant="outline"
                                      disabled={Boolean(actionBusy)}
                                      onClick={() =>
                                        void handleResolveDlq(item, "DISMISS")
                                      }
                                    >
                                      <XCircle
                                        className="h-3.5 w-3.5"
                                        aria-hidden="true"
                                      />
                                      <span>Đóng đối soát</span>
                                    </Button>
                                  </div>
                                ) : (
                                  <span className="text-[11px] text-text-muted">
                                    {item.resolved_at
                                      ? formatDateTimeVi(item.resolved_at)
                                      : "—"}
                                  </span>
                                )}
                              </td>
                            ) : null}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Reconciliation history */}
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Scale className="h-4 w-4 text-primary" aria-hidden="true" />
                <span>Lịch sử đối soát liên hệ thống</span>
              </CardTitle>
              <CardDescription>
                So khớp số lượng đơn hàng và doanh thu giữa nguồn và sổ bán hàng.
              </CardDescription>
            </CardHeader>
            <CardContent className="text-xs">
              {governance.reconciliations.length === 0 ? (
                <p className="rounded-lg border border-dashed border-border bg-neutral/50 py-5 text-center text-text-muted">
                  Chưa có lượt đối soát nào được thực hiện.
                </p>
              ) : (
                <div className="space-y-2.5">
                  {governance.reconciliations.slice(0, 6).map((rec) => {
                    const meta =
                      RECONCILIATION_STATUS_META_VI[rec.reconciliation_status];
                    return (
                      <div
                        key={rec.reconciliation_id}
                        className="rounded-lg border border-border bg-neutral/40 p-3"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-on-surface tabular-nums">
                            Nguồn {formatNumberVi(rec.source_record_count)} · Nền
                            tảng {formatNumberVi(rec.platform_record_count)} đơn
                          </span>
                          <Badge variant={meta.variant}>{meta.label}</Badge>
                        </div>
                        <p className="mt-1 text-[11px] text-text-secondary tabular-nums">
                          Thiếu: {formatNumberVi(rec.missing_in_platform_count)} ·
                          Chờ xử lý:{" "}
                          {formatNumberVi(rec.quarantined_or_dlq_count)}
                          {rec.revenue_delta !== null
                            ? ` · Chênh doanh thu: ${formatCurrencyVnd(rec.revenue_delta)}`
                            : ""}
                        </p>
                        <p className="mt-0.5 text-[11px] text-text-muted tabular-nums">
                          {formatDateTimeVi(rec.created_at)}
                        </p>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Recent CDC events */}
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Activity className="h-4 w-4 text-secondary" aria-hidden="true" />
                <span>Nhật ký sự kiện biến động gần đây</span>
              </CardTitle>
              <CardDescription>
                Chống trùng lặp theo mã sự kiện và đánh dấu sự kiện đến trễ hoặc
                lệch thứ tự.
              </CardDescription>
            </CardHeader>
            <CardContent className="text-xs">
              {governance.recent_cdc_events.length === 0 ? (
                <p className="rounded-lg border border-dashed border-border bg-neutral/50 py-5 text-center text-text-muted">
                  Chưa có sự kiện biến động dữ liệu nào được tiếp nhận.
                </p>
              ) : (
                <div className="space-y-2">
                  {governance.recent_cdc_events.slice(0, 8).map((evt) => {
                    const meta = CDC_EVENT_STATUS_META_VI[evt.status];
                    return (
                      <div
                        key={evt.cdc_event_id}
                        className="rounded-lg border border-border bg-neutral/40 px-3 py-2"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono text-[11px] font-medium text-on-surface">
                            {evt.event_id} ·{" "}
                            {CDC_OPERATION_LABELS_VI[evt.operation]}
                          </span>
                          <Badge variant={meta.variant}>{meta.label}</Badge>
                        </div>
                        <p className="mt-1 text-[11px] text-text-muted tabular-nums">
                          Nhận lúc {formatDateTimeVi(evt.received_at)} · Trễ{" "}
                          {formatObservedLagVi(evt.observed_lag_seconds)}
                          {evt.is_late_event ? " · Đến trễ" : ""}
                          {evt.is_out_of_order ? " · Sai thứ tự" : ""}
                        </p>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      ) : null}
    </div>
  );
}
