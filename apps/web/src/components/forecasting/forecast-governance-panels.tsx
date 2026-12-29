"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  Clock,
  GitCompare,
  History,
  Info,
  Play,
  RefreshCw,
  RotateCcw,
  Scale,
  ShieldCheck,
  SlidersHorizontal,
  XCircle,
} from "lucide-react";
import {
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchForecastMonitoring,
  fetchForecastRegistry,
  fetchForecastRegistryComparison,
  fetchHistoricalForecastLedger,
  promoteForecastSuiteRun,
  rejectForecastSuiteRun,
  rollbackForecastSuiteRun,
  triggerScopedForecastTrain,
  updateForecastMonitoringPolicy,
  upsertForecastRetrainSchedule,
} from "@/lib/api/client";
import {
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import {
  formatUserFacingError,
  sanitizeBusinessNote,
} from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { cn } from "@/lib/utils";
import type {
  ForecastHorizon,
  ForecastMonitoringResponse,
  ForecastScopeType,
  ForecastTargetMetric,
  HistoricalForecastLedgerResponse,
  MlRegistryWorkspaceResponse,
  MlRunComparisonResponse,
  MlSuiteRunItem,
} from "@/types/forecasting";
import {
  extractDqScenarioMetrics,
  extractDqStratumMetrics,
  extractHistoricalBatchMetrics,
  extractMonitoringErrorMetrics,
  extractRunSummaryErrorRatios,
  extractSlotComparisonMetrics,
  formatCoveragePercent,
  formatForecastAxisTickVi,
  formatForecastSnapshotLabelVi,
  formatForecastValueVi,
  formatShortSuiteCode,
  formatSignedBiasPctVi,
  formatSignedPointsDeltaVi,
  formatWapePercent,
  mapApprovalStatusLabelVi,
  mapDriftLevelDisplayVi,
  mapForecastMethodLabelVi,
  mapGovernanceEventTypeVi,
  mapLifecycleStatusDisplayVi,
  mapMonitoringHealthDisplayVi,
  mapPromotionDecisionDisplayVi,
  mapSourceAlignmentDisplayVi,
  mapTriggerTypeLabelVi,
} from "./forecast-helpers";

function isAbortErr(err: unknown): boolean {
  return err instanceof DOMException && err.name === "AbortError";
}

export interface ForecastRegistryPanelProps {
  canManageForecastRegistry: boolean;
  canManageForecastJobs: boolean;
  scopeType: ForecastScopeType;
  selectedCategory: string;
  selectedProductId: string;
  selectedLocationId: string;
  targetMetric: ForecastTargetMetric;
  horizon: ForecastHorizon;
  onActivePointerChanged: () => void;
}

export function ForecastRegistryPanel({
  canManageForecastRegistry,
  canManageForecastJobs,
  scopeType,
  selectedCategory,
  selectedProductId,
  selectedLocationId,
  targetMetric,
  horizon,
  onActivePointerChanged,
}: ForecastRegistryPanelProps) {
  const [status, setStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [workspace, setWorkspace] =
    useState<MlRegistryWorkspaceResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState("");

  const [selectedCompareId, setSelectedCompareId] = useState<string>("");
  const [compareStatus, setCompareStatus] = useState<
    "idle" | "loading" | "ready" | "error"
  >("idle");
  const [comparison, setComparison] = useState<MlRunComparisonResponse | null>(
    null,
  );
  const [compareError, setCompareError] = useState("");

  const [actionModal, setActionModal] = useState<{
    kind: "promote" | "reject" | "rollback";
    targetRunId: string;
  } | null>(null);
  const [actionReason, setActionReason] = useState("");
  const [acknowledgeRegression, setAcknowledgeRegression] = useState(false);
  const [isSubmittingAction, setIsSubmittingAction] = useState(false);
  const [isStagingCandidate, setIsStagingCandidate] = useState(false);
  const [feedback, setFeedback] = useState<{
    tone: "success" | "error";
    text: string;
  } | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const compareAbortRef = useRef<AbortController | null>(null);

  const loadRegistry = useCallback(async (showSkeleton = true) => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    if (showSkeleton) {
      setStatus("loading");
    }
    setErrorMessage("");
    try {
      const res = await fetchForecastRegistry(controller.signal);
      if (controller.signal.aborted) return;
      setWorkspace(res);
      setStatus("ready");

      const firstComparable = res.runs.find(
        (r) =>
          r.lifecycle_status === "CANDIDATE" ||
          r.suite_run_id !== res.active_suite_run?.suite_run_id,
      );
      if (firstComparable) {
        setSelectedCompareId((prev) => prev || firstComparable.suite_run_id);
      } else if (res.active_suite_run) {
        setSelectedCompareId(
          (prev) => prev || res.active_suite_run!.suite_run_id,
        );
      }
    } catch (err) {
      if (isAbortErr(err) || controller.signal.aborted) return;
      setErrorMessage(
        formatUserFacingError(
          err,
          "Không thể tải sổ đăng ký phiên bản dự báo lúc này.",
        ),
      );
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadRegistry(true);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      abortRef.current?.abort();
      compareAbortRef.current?.abort();
    };
  }, [loadRegistry]);

  useRealtimeDomains(
    ["decisions_alerts", "org_ops", "sales"],
    useCallback(() => {
      if (actionModal || isSubmittingAction || isStagingCandidate) return;
      void loadRegistry(false);
    }, [actionModal, isStagingCandidate, isSubmittingAction, loadRegistry]),
  );

  const loadComparison = useCallback(
    async (candidateRunId: string) => {
      if (!candidateRunId) return;
      compareAbortRef.current?.abort();
      const controller = new AbortController();
      compareAbortRef.current = controller;
      setCompareStatus("loading");
      setCompareError("");
      try {
        const res = await fetchForecastRegistryComparison(
          {
            candidateRunId,
            scopeType,
            category: scopeType === "category" ? selectedCategory : undefined,
            productId: scopeType === "product" ? selectedProductId : undefined,
            locationId:
              scopeType === "location" ? selectedLocationId : undefined,
            targetMetric,
            horizon,
          },
          controller.signal,
        );
        if (controller.signal.aborted) return;
        setComparison(res);
        setCompareStatus("ready");
      } catch (err) {
        if (isAbortErr(err) || controller.signal.aborted) return;
        setCompareError(
          formatUserFacingError(
            err,
            "Không thể đối chiếu giao thức giữa hai phiên dự báo.",
          ),
        );
        setCompareStatus("error");
      }
    },
    [
      horizon,
      scopeType,
      selectedCategory,
      selectedLocationId,
      selectedProductId,
      targetMetric,
    ],
  );

  useEffect(() => {
    if (status !== "ready" || !selectedCompareId) {
      return;
    }
    const timer = window.setTimeout(() => {
      void loadComparison(selectedCompareId);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [loadComparison, selectedCompareId, status]);

  const handleStageCandidate = async () => {
    setIsStagingCandidate(true);
    setFeedback(null);
    try {
      const res = await triggerScopedForecastTrain({
        scopes: ["overall", "category", "product", "location"],
        horizons: [7, 14, 30],
        targets: ["revenue", "quantity", "order_count"],
        stage_as_candidate: true,
      });
      setFeedback({
        tone: "success",
        text: `${sanitizeBusinessNote(res.message_vi)} (Mã tác vụ: ${res.job_id}). Phiên mới sẽ lưu ở trạng thái chờ duyệt, không tự ghi đè bản chính thức.`,
      });
    } catch (err) {
      setFeedback({
        tone: "error",
        text: formatUserFacingError(
          err,
          "Không thể khởi tạo tác vụ huấn luyện bản ứng viên lúc này.",
        ),
      });
    } finally {
      setIsStagingCandidate(false);
    }
  };

  const handleConfirmAction = async () => {
    if (!actionModal) return;
    const trimmed = actionReason.trim();
    if (trimmed.length < 4) {
      setFeedback({
        tone: "error",
        text: "Vui lòng nhập lý do quản trị tối thiểu 4 ký tự để lưu vào nhật ký kiểm toán.",
      });
      return;
    }
    setIsSubmittingAction(true);
    setFeedback(null);
    try {
      let successMsg = "";
      if (actionModal.kind === "promote") {
        const res = await promoteForecastSuiteRun(actionModal.targetRunId, {
          reason: trimmed,
          acknowledge_cv_regression: acknowledgeRegression,
        });
        successMsg = `Đã phê duyệt và kích hoạt nguyên tử ${formatShortSuiteCode(res.affected_suite_run_id)} làm bản chính thức.`;
        onActivePointerChanged();
      } else if (actionModal.kind === "reject") {
        const res = await rejectForecastSuiteRun(actionModal.targetRunId, {
          reason: trimmed,
        });
        successMsg = `Đã từ chối ${formatShortSuiteCode(res.affected_suite_run_id)} và lưu giữ hồ sơ đối chứng lịch sử.`;
      } else {
        const res = await rollbackForecastSuiteRun({
          target_suite_run_id: actionModal.targetRunId || null,
          reason: trimmed,
        });
        successMsg = `Đã khôi phục nguyên tử về ${formatShortSuiteCode(res.active_suite_run_id)} (bảo toàn hồ sơ ${formatShortSuiteCode(res.affected_suite_run_id)} và nhật ký kiểm toán).`;
        onActivePointerChanged();
      }
      await loadRegistry(false);
      if (selectedCompareId) {
        await loadComparison(selectedCompareId);
      }
      setActionModal(null);
      setActionReason("");
      setAcknowledgeRegression(false);
      setFeedback({
        tone: "success",
        text: successMsg,
      });
    } catch (err) {
      setFeedback({
        tone: "error",
        text: formatUserFacingError(
          err,
          "Thao tác chuyển đổi phiên bản bị từ chối theo quy tắc an toàn.",
        ),
      });
    } finally {
      setIsSubmittingAction(false);
    }
  };

  if (status === "loading") {
    return (
      <div
        className="space-y-4"
        aria-label="Đang tải sổ đăng ký phiên bản dự báo"
      >
        <Skeleton className="h-36 w-full rounded-xl" />
        <Skeleton className="h-72 w-full rounded-xl" />
      </div>
    );
  }

  if (status === "error") {
    return (
      <Card className="border-danger-border bg-danger-bg/60" role="alert">
        <CardContent className="p-5">
          <div className="flex items-start gap-3">
            <AlertCircle
              className="mt-0.5 h-5 w-5 shrink-0 text-danger-text"
              aria-hidden="true"
            />
            <div className="space-y-2">
              <p className="text-sm font-semibold text-danger-text">
                {errorMessage}
              </p>
              <Button
                variant="outline"
                size="sm"
                onClick={() => void loadRegistry(true)}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
    );
  }

  const activeRun = workspace?.active_suite_run ?? null;
  const activeMetrics = activeRun
    ? extractRunSummaryErrorRatios(activeRun)
    : null;
  const runs = workspace?.runs ?? [];
  const rollbackCandidates = runs.filter(
    (r) =>
      r.suite_run_id !== activeRun?.suite_run_id &&
      (r.lifecycle_status === "SUPERSEDED" ||
        r.lifecycle_status === "ROLLED_BACK") &&
      r.source_alignment === "ALIGNED" &&
      r.checksum_status === "VERIFIED",
  );

  const defaultRollbackTarget =
    (workspace?.rollback_target_run_id &&
    rollbackCandidates.some(
      (r) => r.suite_run_id === workspace.rollback_target_run_id,
    )
      ? workspace.rollback_target_run_id
      : rollbackCandidates[0]?.suite_run_id) ?? "";

  const decisionDisplay = comparison
    ? mapPromotionDecisionDisplayVi(comparison.promotion_decision)
    : null;

  return (
    <div className="min-w-0 space-y-6" data-testid="forecast-registry-panel">
      {/* Active Champion & Governance Guard Banner */}
      <Card className="min-w-0">
        <CardContent className="min-w-0 space-y-4 p-5">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
            <div className="min-w-0 space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="success">
                  <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>
                    {activeRun
                      ? `Bản chính thức: ${formatShortSuiteCode(activeRun.suite_run_id)}`
                      : "Chưa kích hoạt phiên chính thức"}
                  </span>
                </Badge>
                {(workspace?.pending_candidate_count ?? 0) > 0 && (
                  <Badge
                    variant="warning"
                    data-testid="registry-pending-candidates-badge"
                  >
                    {formatNumberVi(workspace?.pending_candidate_count ?? 0)}{" "}
                    ứng viên chờ phê duyệt
                  </Badge>
                )}
                {activeRun && (
                  <Badge
                    variant={
                      mapSourceAlignmentDisplayVi(activeRun.source_alignment)
                        .variant
                    }
                  >
                    {
                      mapSourceAlignmentDisplayVi(activeRun.source_alignment)
                        .label
                    }
                  </Badge>
                )}
              </div>
              <h3 className="text-base font-semibold text-on-surface">
                Quản lý phiên bản, đối chiếu công bằng &amp; phê duyệt kích hoạt
              </h3>
              <p className="text-xs leading-relaxed text-text-secondary">
                Mọi phiên dự báo mới do lịch tự động hoặc huấn luyện thử nghiệm
                đều được lưu bất biến kèm mã kiểm tra toàn vẹn và giữ ở trạng
                thái ứng viên. Hệ thống chỉ chuyển đổi con trỏ chính thức khi
                người phụ trách xác nhận đạt chuẩn kiểm chứng lùi đa cửa sổ.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => void loadRegistry(false)}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Làm mới sổ</span>
              </Button>
              {canManageForecastJobs && (
                <Button
                  variant="outline"
                  size="sm"
                  data-testid="registry-stage-candidate-btn"
                  disabled={isStagingCandidate}
                  onClick={() => void handleStageCandidate()}
                >
                  <Play className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>
                    {isStagingCandidate
                      ? "Đang xếp hàng..."
                      : "Tạo bản ứng viên chờ duyệt"}
                  </span>
                </Button>
              )}
              {canManageForecastRegistry && rollbackCandidates.length > 0 && (
                <Button
                  variant="primary"
                  size="sm"
                  data-testid="registry-open-rollback-btn"
                  onClick={() => {
                    setActionModal({
                      kind: "rollback",
                      targetRunId: defaultRollbackTarget,
                    });
                    setActionReason("");
                    setAcknowledgeRegression(false);
                  }}
                >
                  <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Khôi phục phiên trước</span>
                </Button>
              )}
            </div>
          </div>

          {feedback && (
            <div
              role="status"
              data-testid="registry-action-feedback"
              className={cn(
                "rounded-lg border px-3.5 py-2.5 text-xs",
                feedback.tone === "success"
                  ? "border-secondary/30 bg-secondary/10 text-on-surface"
                  : "border-danger-border bg-danger-bg/60 text-danger-text",
              )}
            >
              {feedback.text}
            </div>
          )}

          {/* Action Confirmation Box (Promote / Reject / Rollback) */}
          {actionModal && canManageForecastRegistry && (
            <div
              data-testid="registry-action-confirm-box"
              className="space-y-3 rounded-xl border border-primary/30 bg-neutral/80 p-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="text-sm font-semibold text-on-surface">
                  {actionModal.kind === "promote"
                    ? `Xác nhận phê duyệt & kích hoạt ${formatShortSuiteCode(actionModal.targetRunId)}`
                    : actionModal.kind === "reject"
                      ? `Từ chối phiên ứng viên ${formatShortSuiteCode(actionModal.targetRunId)}`
                      : "Khôi phục nguyên tử con trỏ dự báo về phiên lịch sử"}
                </h4>
                <Badge variant="teal">Ghi nhật ký kiểm toán bất biến</Badge>
              </div>

              {actionModal.kind === "rollback" && (
                <div className="space-y-1">
                  <label
                    htmlFor="rollback-target-select"
                    className="block text-xs font-medium text-text-secondary"
                  >
                    Chọn phiên lịch sử khớp nguồn hiện hành
                  </label>
                  <select
                    id="rollback-target-select"
                    data-testid="registry-rollback-select"
                    value={actionModal.targetRunId}
                    onChange={(e) =>
                      setActionModal({
                        ...actionModal,
                        targetRunId: e.target.value,
                      })
                    }
                    className="h-9 w-full max-w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    {rollbackCandidates.map((r) => (
                      <option key={r.suite_run_id} value={r.suite_run_id}>
                        {formatShortSuiteCode(r.suite_run_id)} ·{" "}
                        {formatNumberVi(r.ready_slots_count)} chuỗi sẵn sàng ·
                        Tạo lúc {formatDateTimeVi(r.trained_at)}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div className="space-y-1">
                <label
                  htmlFor="registry-action-reason"
                  className="block text-xs font-medium text-text-secondary"
                >
                  Lý do phê duyệt / thu hồi (bắt buộc lưu hồ sơ)
                </label>
                <input
                  id="registry-action-reason"
                  data-testid="registry-action-reason-input"
                  type="text"
                  value={actionReason}
                  onChange={(e) => setActionReason(e.target.value)}
                  placeholder="Nhập căn cứ đối chiếu hoặc lý do vận hành..."
                  className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>

              {actionModal.kind === "promote" &&
                comparison?.candidate_run.suite_run_id ===
                  actionModal.targetRunId &&
                comparison.promotion_decision ===
                  "NOT_RECOMMENDED_CV_REGRESSION" && (
                  <label className="flex items-start gap-2 rounded-lg border border-warning-border bg-warning-bg/60 p-2.5 text-xs text-warning-text">
                    <input
                      type="checkbox"
                      checked={acknowledgeRegression}
                      onChange={(e) =>
                        setAcknowledgeRegression(e.target.checked)
                      }
                      className="mt-0.5 rounded border-border"
                    />
                    <span>
                      Tôi xác nhận ghi đè có chủ đích dù sai số kiểm chứng lùi
                      của bản ứng viên cao hơn trên đa số chuỗi.
                    </span>
                  </label>
                )}

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="primary"
                  size="sm"
                  data-testid="registry-confirm-submit-btn"
                  disabled={isSubmittingAction}
                  onClick={() => void handleConfirmAction()}
                >
                  <span>
                    {isSubmittingAction ? "Đang xử lý..." : "Xác nhận thực thi"}
                  </span>
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={isSubmittingAction}
                  onClick={() => setActionModal(null)}
                >
                  <span>Hủy</span>
                </Button>
              </div>
            </div>
          )}

          {/* Active Suite Summary Tiles */}
          {activeRun && activeMetrics && (
            <div className="grid grid-cols-1 gap-3 border-t border-border pt-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="min-w-0 rounded-lg border border-border bg-neutral/50 p-3">
                <p className="text-xs text-text-muted">
                  Tổ hợp dự báo sẵn sàng
                </p>
                <p className="mt-1 text-lg font-bold text-on-surface tabular-nums">
                  {formatNumberVi(activeRun.ready_slots_count)} chuỗi
                </p>
                <p className="mt-0.5 text-[11px] text-text-secondary">
                  Học máy thắng {formatNumberVi(activeMetrics.mlSlots)} · Cơ sở{" "}
                  {formatNumberVi(activeMetrics.baselineSlots)}
                </p>
              </div>
              <div className="min-w-0 rounded-lg border border-border bg-neutral/50 p-3">
                <p className="text-xs text-text-muted">
                  Sai số kiểm chứng lùi (toàn hệ thống 7N)
                </p>
                <p className="mt-1 text-lg font-bold text-on-surface tabular-nums">
                  {formatWapePercent(activeMetrics.overall7dBacktestError)}
                </p>
                <p className="mt-0.5 text-[11px] text-text-secondary">
                  Trung vị toàn bộ chuỗi:{" "}
                  {formatWapePercent(activeMetrics.medianBacktestError)}
                </p>
              </div>
              <div className="min-w-0 rounded-lg border border-border bg-neutral/50 p-3">
                <p className="text-xs text-text-muted">
                  Mốc ngày chốt dữ liệu huấn luyện
                </p>
                <p className="mt-1 text-lg font-bold text-on-surface tabular-nums">
                  {activeRun.store_period_end
                    ? formatDateVi(activeRun.store_period_end)
                    : "—"}
                </p>
                <p className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
                  Quan sát {formatNumberVi(activeRun.store_observed_days)} ngày
                </p>
              </div>
              <div className="min-w-0 rounded-lg border border-border bg-neutral/50 p-3">
                <p className="text-xs text-text-muted">
                  Toàn vẹn hồ sơ &amp; nguồn gốc
                </p>
                <p className="mt-1 text-sm font-semibold text-secondary">
                  {activeRun.checksum_status === "VERIFIED"
                    ? "Đã xác minh toàn vẹn tệp"
                    : "Cảnh báo sai lệch tệp"}
                </p>
                <p
                  title={activeRun.snapshot_id}
                  className="mt-1 truncate text-[11px] text-text-muted tabular-nums"
                >
                  {formatForecastSnapshotLabelVi(activeRun.snapshot_id)}
                </p>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Suite Runs Table */}
      <Card className="min-w-0">
        <CardContent className="min-w-0 space-y-3 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h4 className="text-sm font-semibold text-on-surface">
                Danh mục các phiên dự báo đã lưu trữ ({formatNumberVi(runs.length)})
              </h4>
              <p className="text-xs text-text-muted">
                Không xóa âm thầm các phiên lịch sử; mọi lần chuyển đổi đều bảo
                toàn nguyên vẹn hồ sơ đối chứng.
              </p>
            </div>
          </div>

          {runs.length === 0 ? (
            <div className="rounded-lg border border-dashed border-border bg-neutral p-6 text-center text-xs text-text-secondary">
              Chưa có phiên dự báo nào được ghi nhận trong sổ đăng ký.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table
                data-testid="registry-runs-table"
                className="w-full min-w-[760px] border-collapse text-left text-xs"
              >
                <thead>
                  <tr className="border-b border-border text-text-muted">
                    <th className="py-2.5 pr-3 font-medium">Phiên dự báo</th>
                    <th className="px-3 py-2.5 font-medium">Vòng đời</th>
                    <th className="px-3 py-2.5 font-medium">Khớp nguồn</th>
                    <th className="px-3 py-2.5 text-right font-medium">
                      Chuỗi sẵn sàng
                    </th>
                    <th className="px-3 py-2.5 text-right font-medium">
                      Sai số kiểm chứng (7N)
                    </th>
                    <th className="px-3 py-2.5 font-medium">Thời điểm tạo</th>
                    <th className="py-2.5 pl-3 text-right font-medium">
                      Thao tác quản trị
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/70">
                  {runs.map((run: MlSuiteRunItem) => {
                    const life = mapLifecycleStatusDisplayVi(
                      run.lifecycle_status,
                    );
                    const align = mapSourceAlignmentDisplayVi(
                      run.source_alignment,
                    );
                    const ratios = extractRunSummaryErrorRatios(run);
                    const isSelectedCompare =
                      selectedCompareId === run.suite_run_id;
                    const canPromoteThis =
                      canManageForecastRegistry &&
                      run.lifecycle_status !== "ACTIVE_CHAMPION" &&
                      run.lifecycle_status !== "REJECTED" &&
                      run.source_alignment === "ALIGNED" &&
                      run.checksum_status === "VERIFIED";

                    return (
                      <tr
                        key={run.suite_run_id}
                        className={cn(
                          "transition-colors hover:bg-neutral/50",
                          isSelectedCompare && "bg-primary/5",
                        )}
                      >
                        <td className="py-3 pr-3 align-top">
                          <p className="font-semibold text-on-surface">
                            {formatShortSuiteCode(run.suite_run_id)}
                          </p>
                          <p className="mt-0.5 text-[11px] text-text-muted">
                            {mapTriggerTypeLabelVi(run.trigger_type)} ·{" "}
                            {mapApprovalStatusLabelVi(run.approval_status)}
                          </p>
                        </td>
                        <td className="px-3 py-3 align-top">
                          <Badge variant={life.variant}>{life.label}</Badge>
                        </td>
                        <td className="px-3 py-3 align-top">
                          <Badge variant={align.variant}>{align.label}</Badge>
                          <p className="mt-0.5 text-[11px] text-text-muted tabular-nums">
                            Chốt:{" "}
                            {run.store_period_end
                              ? formatDateVi(run.store_period_end)
                              : "—"}
                          </p>
                        </td>
                        <td className="px-3 py-3 text-right align-top font-medium text-on-surface tabular-nums">
                          {formatNumberVi(run.ready_slots_count)}
                        </td>
                        <td className="px-3 py-3 text-right align-top tabular-nums">
                          <span className="font-semibold text-on-surface">
                            {formatWapePercent(ratios.overall7dBacktestError)}
                          </span>
                          <p className="mt-0.5 text-[11px] text-text-muted">
                            Trung vị:{" "}
                            {formatWapePercent(ratios.medianBacktestError)}
                          </p>
                        </td>
                        <td className="px-3 py-3 align-top text-text-secondary tabular-nums">
                          {formatDateTimeVi(run.trained_at)}
                        </td>
                        <td className="py-3 pl-3 text-right align-top">
                          <div className="inline-flex flex-wrap justify-end gap-1.5">
                            <Button
                              variant={
                                isSelectedCompare ? "primary" : "outline"
                              }
                              size="sm"
                              data-testid={`registry-compare-${run.suite_run_id}`}
                              onClick={() =>
                                setSelectedCompareId(run.suite_run_id)
                              }
                            >
                              <GitCompare
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                              <span>Đối chiếu</span>
                            </Button>
                            {canPromoteThis && (
                              <Button
                                variant="primary"
                                size="sm"
                                data-testid={`registry-promote-${run.suite_run_id}`}
                                onClick={() => {
                                  setSelectedCompareId(run.suite_run_id);
                                  setActionModal({
                                    kind: "promote",
                                    targetRunId: run.suite_run_id,
                                  });
                                  setActionReason("");
                                  setAcknowledgeRegression(false);
                                }}
                              >
                                <CheckCircle2
                                  className="h-3.5 w-3.5"
                                  aria-hidden="true"
                                />
                                <span>Phê duyệt</span>
                              </Button>
                            )}
                            {canManageForecastRegistry &&
                              run.lifecycle_status === "CANDIDATE" && (
                                <Button
                                  variant="outline"
                                  size="sm"
                                  data-testid={`registry-reject-${run.suite_run_id}`}
                                  onClick={() => {
                                    setActionModal({
                                      kind: "reject",
                                      targetRunId: run.suite_run_id,
                                    });
                                    setActionReason("");
                                  }}
                                >
                                  <XCircle
                                    className="h-3.5 w-3.5"
                                    aria-hidden="true"
                                  />
                                  <span>Từ chối</span>
                                </Button>
                              )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Fair Protocol Comparison Panel */}
      <Card className="min-w-0" data-testid="registry-comparison-panel">
        <CardContent className="min-w-0 space-y-4 p-5">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0 space-y-1">
              <h4 className="flex items-center gap-2 text-sm font-semibold text-on-surface">
                <Scale className="h-4 w-4 text-primary" aria-hidden="true" />
                <span>
                  Bảng đối chiếu công bằng giữa bản chính thức và bản đang xét
                </span>
              </h4>
              <p className="text-xs text-text-secondary">
                Chỉ so sánh khi hai phiên dùng chung đơn vị đo, kỳ hạn và cửa sổ
                đánh giá; tiêu chuẩn duyệt dựa trên kiểm chứng lùi đa cửa sổ,
                không quyết định theo tập kiểm tra cuối kỳ.
              </p>
            </div>
            {decisionDisplay && (
              <Badge variant={decisionDisplay.variant}>
                {decisionDisplay.label}
              </Badge>
            )}
          </div>

          {compareStatus === "loading" ? (
            <Skeleton className="h-40 w-full rounded-lg" />
          ) : compareStatus === "error" ? (
            <div className="rounded-lg border border-danger-border bg-danger-bg/60 p-3 text-xs text-danger-text">
              {compareError}
            </div>
          ) : comparison ? (
            <div className="space-y-4">
              <div className="rounded-lg border border-border bg-neutral/60 p-3.5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-on-surface">
                    Gốc: {formatShortSuiteCode(comparison.base_run.suite_run_id)}{" "}
                    → Xét duyệt:{" "}
                    {formatShortSuiteCode(
                      comparison.candidate_run.suite_run_id,
                    )}
                  </span>
                  <span className="text-text-secondary tabular-nums">
                    Chuỗi cùng sẵn sàng:{" "}
                    <strong>
                      {formatNumberVi(comparison.comparable_ready_slots)}
                    </strong>{" "}
                    (Giữ vững/tốt hơn:{" "}
                    <strong className="text-secondary">
                      {formatNumberVi(
                        comparison.candidate_cv_better_or_equal_slots,
                      )}
                    </strong>{" "}
                    · Cao hơn:{" "}
                    <strong className="text-warning-text">
                      {formatNumberVi(comparison.candidate_cv_worse_slots)}
                    </strong>
                    )
                  </span>
                </div>
                <p className="mt-1.5 leading-relaxed text-text-secondary">
                  {sanitizeBusinessNote(comparison.promotion_reason_vi)}
                </p>
              </div>

              {comparison.sample_slot_comparisons.length > 0 && (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[680px] border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-border text-text-muted">
                        <th className="py-2 pr-3 font-medium">
                          Phạm vi &amp; kỳ hạn
                        </th>
                        <th className="px-3 py-2 font-medium">
                          Phương pháp được chọn
                        </th>
                        <th className="px-3 py-2 text-right font-medium">
                          Sai số kiểm chứng lùi (gốc → mới)
                        </th>
                        <th className="px-3 py-2 text-right font-medium">
                          Chênh lệch chuẩn duyệt
                        </th>
                        <th className="py-2 pl-3 text-right font-medium">
                          Kiểm tra độc lập cuối kỳ (tham khảo)
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/70">
                      {comparison.sample_slot_comparisons.map((slot) => {
                        const sm = extractSlotComparisonMetrics(slot);
                        return (
                          <tr
                            key={`${slot.scope_type}-${slot.segment_key}-${slot.target_metric}-${slot.horizon}`}
                          >
                            <td className="py-2.5 pr-3">
                              <p className="font-medium text-on-surface">
                                {slot.segment_label_vi}
                              </p>
                              <p className="text-[11px] text-text-muted">
                                {slot.target_metric === "quantity"
                                  ? "Sản lượng"
                                  : slot.target_metric === "order_count"
                                    ? "Số đơn"
                                    : "Doanh thu"}{" "}
                                · {slot.horizon} ngày ·{" "}
                                {slot.same_eval_window
                                  ? "Cùng cửa sổ đánh giá"
                                  : "Khác ngày chốt"}
                              </p>
                            </td>
                            <td className="px-3 py-2.5 text-text-secondary">
                              {mapForecastMethodLabelVi(slot.base_model_type)} →{" "}
                              <span className="font-medium text-on-surface">
                                {mapForecastMethodLabelVi(
                                  slot.candidate_model_type,
                                )}
                              </span>
                            </td>
                            <td className="px-3 py-2.5 text-right tabular-nums">
                              {formatWapePercent(sm.baseBacktestError)} →{" "}
                              <span className="font-semibold text-on-surface">
                                {formatWapePercent(sm.candidateBacktestError)}
                              </span>
                            </td>
                            <td
                              className={cn(
                                "px-3 py-2.5 text-right font-medium tabular-nums",
                                sm.backtestImprovedOrEqual
                                  ? "text-secondary"
                                  : "text-warning-text",
                              )}
                            >
                              {formatSignedPointsDeltaVi(sm.backtestDelta)}
                            </td>
                            <td className="py-2.5 pl-3 text-right text-text-secondary tabular-nums">
                              {formatWapePercent(sm.baseFinalTestError)} →{" "}
                              {formatWapePercent(sm.candidateFinalTestError)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          ) : null}
        </CardContent>
      </Card>

      {/* Immutable Governance Audit Trail */}
      <Card className="min-w-0">
        <CardContent className="min-w-0 space-y-3 p-5">
          <h4 className="flex items-center gap-2 text-sm font-semibold text-on-surface">
            <History className="h-4 w-4 text-primary" aria-hidden="true" />
            <span>Nhật ký kiểm toán vòng đời phiên bản</span>
          </h4>
          {(workspace?.governance_events.length ?? 0) === 0 ? (
            <p className="text-xs text-text-muted">
              Chưa phát sinh sự kiện chuyển đổi phiên bản thủ công.
            </p>
          ) : (
            <div
              data-testid="registry-events-list"
              className="divide-y divide-border/70 rounded-lg border border-border"
            >
              {workspace!.governance_events.slice(0, 12).map((evt) => (
                <div
                  key={evt.event_id}
                  className="flex flex-col gap-1 px-3.5 py-2.5 text-xs sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0 space-y-0.5">
                    <p className="font-semibold text-on-surface">
                      {mapGovernanceEventTypeVi(evt.event_type)}
                      {evt.suite_run_id
                        ? ` · ${formatShortSuiteCode(evt.suite_run_id)}`
                        : ""}
                    </p>
                    {evt.reason && (
                      <p className="text-text-secondary">
                        {sanitizeBusinessNote(evt.reason)}
                      </p>
                    )}
                  </div>
                  <div className="shrink-0 text-[11px] text-text-muted tabular-nums">
                    {evt.actor_username
                      ? `Thực hiện: ${evt.actor_username} · `
                      : ""}
                    {formatDateTimeVi(evt.created_at)}
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export interface ForecastMonitoringPanelProps {
  scopeType: ForecastScopeType;
  selectedCategory: string;
  selectedProductId: string;
  selectedLocationId: string;
  targetMetric: ForecastTargetMetric;
  horizon: ForecastHorizon;
  currency: string;
}

export function ForecastMonitoringPanel({
  scopeType,
  selectedCategory,
  selectedProductId,
  selectedLocationId,
  targetMetric,
  horizon,
  currency,
}: ForecastMonitoringPanelProps) {
  const [status, setStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [monitoring, setMonitoring] =
    useState<ForecastMonitoringResponse | null>(null);
  const [ledger, setLedger] = useState<HistoricalForecastLedgerResponse | null>(
    null,
  );
  const [errorMessage, setErrorMessage] = useState("");
  const abortRef = useRef<AbortController | null>(null);

  const loadMonitoringData = useCallback(async (showSkeleton = true) => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    if (showSkeleton) {
      setStatus("loading");
    }
    setErrorMessage("");

    const query = {
      scopeType,
      category: scopeType === "category" ? selectedCategory : undefined,
      productId: scopeType === "product" ? selectedProductId : undefined,
      locationId: scopeType === "location" ? selectedLocationId : undefined,
      targetMetric,
      horizon,
    };

    try {
      const [monRes, histRes] = await Promise.all([
        fetchForecastMonitoring(
          { ...query, includeDqSensitivity: true },
          controller.signal,
        ),
        fetchHistoricalForecastLedger(
          { ...query, limit: 8 },
          controller.signal,
        ),
      ]);
      if (controller.signal.aborted) return;
      setMonitoring(monRes);
      setLedger(histRes);
      setStatus("ready");
    } catch (err) {
      if (isAbortErr(err) || controller.signal.aborted) return;
      setErrorMessage(
        formatUserFacingError(
          err,
          "Không thể tải dữ liệu giám sát sai số dự báo thực tế.",
        ),
      );
      setStatus("error");
    }
  }, [
    horizon,
    scopeType,
    selectedCategory,
    selectedLocationId,
    selectedProductId,
    targetMetric,
  ]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadMonitoringData(true);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      abortRef.current?.abort();
    };
  }, [loadMonitoringData]);

  useRealtimeDomains(
    ["decisions_alerts", "org_ops", "sales"],
    useCallback(() => {
      void loadMonitoringData(false);
    }, [loadMonitoringData]),
  );

  if (status === "loading") {
    return (
      <div
        className="space-y-4"
        aria-label="Đang tải bảng giám sát sai số dự báo"
      >
        <Skeleton className="h-40 w-full rounded-xl" />
        <Skeleton className="h-72 w-full rounded-xl" />
      </div>
    );
  }

  if (status === "error" || !monitoring) {
    return (
      <Card className="border-danger-border bg-danger-bg/60" role="alert">
        <CardContent className="p-5">
          <div className="flex items-start gap-3">
            <AlertCircle
              className="mt-0.5 h-5 w-5 shrink-0 text-danger-text"
              aria-hidden="true"
            />
            <div className="space-y-2">
              <p className="text-sm font-semibold text-danger-text">
                {errorMessage || "Chưa thể lấy báo cáo giám sát."}
              </p>
              <Button
                variant="outline"
                size="sm"
                onClick={() => void loadMonitoringData()}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
    );
  }

  const healthDisplay = mapMonitoringHealthDisplayVi(monitoring.health_status);
  const monMetrics = extractMonitoringErrorMetrics(monitoring);
  const dq = monitoring.dq_sensitivity;
  const drift = monitoring.data_drift;
  const driftDisplay = drift ? mapDriftLevelDisplayVi(drift.drift_level) : null;

  const chartPoints = monitoring.live_comparison_points.map((pt) => ({
    date: pt.target_date,
    label: formatDateVi(pt.target_date),
    actual: pt.actual_value,
    predicted: pt.predicted_value,
  }));

  return (
    <div className="min-w-0 space-y-6" data-testid="forecast-monitoring-panel">
      {/* 4-Way Causal Health Banner */}
      <Card className="min-w-0" data-testid="monitoring-health-banner">
        <CardContent className="min-w-0 space-y-4 p-5">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="min-w-0 space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={healthDisplay.badgeVariant}>
                  <Activity className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{healthDisplay.shortLabel}</span>
                </Badge>
                <Badge variant="neutral">
                  Phạm vi: {monitoring.segment_label_vi} · {monitoring.horizon}N
                </Badge>
                {monitoring.active_suite_run_id && (
                  <Badge variant="neutral">
                    {formatShortSuiteCode(monitoring.active_suite_run_id)}
                  </Badge>
                )}
              </div>
              <h3 className="text-base font-semibold text-on-surface">
                {sanitizeBusinessNote(monitoring.health_headline_vi)}
              </h3>
              <p className="text-xs leading-relaxed text-text-secondary">
                {sanitizeBusinessNote(monitoring.health_detail_vi)}
              </p>
              <p className="text-xs font-medium text-primary">
                Khuyến nghị vận hành:{" "}
                {sanitizeBusinessNote(monitoring.recommended_action_vi)}
              </p>
            </div>

            <Button
              variant="outline"
              size="sm"
              onClick={() => void loadMonitoringData()}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Kiểm tra lại</span>
            </Button>
          </div>

          {/* 4 Diagnostic Separation Tiles */}
          <div className="grid grid-cols-1 gap-3 border-t border-border pt-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="min-w-0 rounded-lg border border-border bg-neutral/50 p-3">
              <p className="text-xs text-text-muted">
                Mốc chốt dự báo &amp; độ mới nguồn
              </p>
              <p className="mt-1 text-base font-bold text-on-surface tabular-nums">
                {monitoring.model_cutoff_date
                  ? formatDateVi(monitoring.model_cutoff_date)
                  : "—"}
              </p>
              <p className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
                Dữ liệu mới nhất:{" "}
                {monitoring.active_snapshot_max_date
                  ? formatDateVi(monitoring.active_snapshot_max_date)
                  : "—"}
              </p>
            </div>

            <div className="min-w-0 rounded-lg border border-border bg-neutral/50 p-3">
              <p className="text-xs text-text-muted">
                Cửa sổ thực tế sau ngày chốt
              </p>
              <p className="mt-1 text-base font-bold text-on-surface tabular-nums">
                {formatNumberVi(monitoring.matched_post_cutoff_days)} /{" "}
                {formatNumberVi(monitoring.min_required_live_days)} ngày
              </p>
              <p className="mt-0.5 text-[11px] text-text-secondary">
                {monitoring.sufficient_live_window
                  ? "Đủ cửa sổ tối thiểu để kết luận"
                  : "Chưa đủ ngày thực tế phát sinh"}
              </p>
            </div>

            <div className="min-w-0 rounded-lg border border-border bg-neutral/50 p-3">
              <p className="text-xs text-text-muted">
                Tỷ lệ sai lệch thực tế sau ngày chốt
              </p>
              <p className="mt-1 text-base font-bold text-on-surface tabular-nums">
                {monitoring.matched_post_cutoff_days > 0
                  ? formatWapePercent(monMetrics.liveErrorRatio)
                  : "Chờ số thực tế"}
              </p>
              <p className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
                Mức tham chiếu kiểm tra:{" "}
                {formatWapePercent(monMetrics.refFinalTestError)}
              </p>
            </div>

            <div className="min-w-0 rounded-lg border border-border bg-neutral/50 p-3">
              <p className="text-xs text-text-muted">
                Độ chệch một chiều &amp; độ phủ khoảng
              </p>
              <p className="mt-1 text-sm font-bold text-on-surface tabular-nums">
                {monitoring.matched_post_cutoff_days > 0
                  ? formatSignedBiasPctVi(monMetrics.liveBiasPct)
                  : "Chờ số thực tế"}
              </p>
              <p className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
                Độ phủ khoảng dự kiến:{" "}
                {monitoring.matched_post_cutoff_days > 0
                  ? formatCoveragePercent(monMetrics.liveCoverage)
                  : formatCoveragePercent(monMetrics.refCoverage)}
              </p>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Post-Cutoff Realized Actuals vs Issued Forecast */}
      <Card className="min-w-0" data-testid="monitoring-live-comparison">
        <CardContent className="min-w-0 space-y-4 p-5">
          <div>
            <h4 className="text-sm font-semibold text-on-surface">
              Đối chiếu thực tế phát sinh với bản dự báo đã phát hành trước ngày
              mục tiêu
            </h4>
            <p className="text-xs text-text-muted">
              Quy tắc chống rò rỉ tương lai: mỗi ngày thực tế chỉ được ghép với
              bản dự báo có ngày chốt nhỏ hơn nghiêm ngặt ngày giao dịch đó.
            </p>
          </div>

          {chartPoints.length === 0 ? (
            <div className="flex items-start gap-2.5 rounded-lg border border-dashed border-border bg-neutral p-4 text-xs text-text-secondary">
              <Clock
                className="mt-0.5 h-4 w-4 shrink-0 text-primary"
                aria-hidden="true"
              />
              <p className="leading-relaxed">
                Phiên dự báo hiện hành được chốt đến hết ngày{" "}
                <strong>
                  {monitoring.model_cutoff_date
                    ? formatDateVi(monitoring.model_cutoff_date)
                    : "gần nhất"}
                </strong>{" "}
                và kho phân tích chưa có ngày bán hàng mới hơn mốc này. Khi nhập
                thêm đơn hàng của các ngày kế tiếp, bảng và biểu đồ sai lệch
                thực tế sẽ tự động cập nhật tại đây.
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                  <ComposedChart
                    data={chartPoints}
                    margin={{ top: 8, right: 12, left: 4, bottom: 4 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis
                      dataKey="label"
                      tick={{ fontSize: 11, fill: "#64748B" }}
                    />
                    <YAxis
                      tick={{ fontSize: 11, fill: "#64748B" }}
                      tickFormatter={(v) =>
                        formatForecastAxisTickVi(
                          Number(v),
                          targetMetric,
                          currency,
                        )
                      }
                    />
                    <Tooltip
                      formatter={(val, name) => [
                        formatForecastValueVi(
                          Number(val ?? 0),
                          targetMetric,
                          currency,
                        ),
                        name === "actual" ? "Số thực tế" : "Mức đã dự báo",
                      ]}
                    />
                    <Line
                      type="monotone"
                      dataKey="actual"
                      name="actual"
                      stroke="#1E3A8A"
                      strokeWidth={2.25}
                      dot={{ r: 3 }}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="predicted"
                      name="predicted"
                      stroke="#0F766E"
                      strokeWidth={2}
                      strokeDasharray="5 4"
                      dot={{ r: 3 }}
                      isAnimationActive={false}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-border text-text-muted">
                      <th className="py-2 pr-3 font-medium">Ngày mục tiêu</th>
                      <th className="px-3 py-2 font-medium">
                        Ngày chốt phát hành
                      </th>
                      <th className="px-3 py-2 text-right font-medium">
                        Mức dự báo
                      </th>
                      <th className="px-3 py-2 text-right font-medium">
                        Thực tế phát sinh
                      </th>
                      <th className="px-3 py-2 text-right font-medium">
                        Sai lệch tuyệt đối
                      </th>
                      <th className="py-2 pl-3 text-right font-medium">
                        Trong khoảng dự kiến
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/70">
                    {monitoring.live_comparison_points.map((pt) => (
                      <tr key={pt.target_date}>
                        <td className="py-2 pr-3 font-medium text-on-surface tabular-nums">
                          {formatDateVi(pt.target_date)} (Bước +{pt.step})
                        </td>
                        <td className="px-3 py-2 text-text-secondary tabular-nums">
                          {formatDateVi(pt.cutoff_date)}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">
                          {formatForecastValueVi(
                            pt.predicted_value,
                            targetMetric,
                            currency,
                          )}
                        </td>
                        <td className="px-3 py-2 text-right font-medium text-on-surface tabular-nums">
                          {formatForecastValueVi(
                            pt.actual_value,
                            targetMetric,
                            currency,
                          )}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">
                          {formatForecastValueVi(
                            pt.abs_error,
                            targetMetric,
                            currency,
                          )}
                        </td>
                        <td className="py-2 pl-3 text-right">
                          {pt.within_interval === null ? (
                            "—"
                          ) : pt.within_interval ? (
                            <Badge variant="success">Nằm trong khoảng</Badge>
                          ) : (
                            <Badge variant="warning">Ngoài khoảng</Badge>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Input Distribution Shift Check */}
      {drift && driftDisplay && (
        <Card className="min-w-0" data-testid="monitoring-data-drift">
          <CardContent className="min-w-0 space-y-3 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="text-sm font-semibold text-on-surface">
                Kiểm tra dịch chuyển phân phối nhu cầu đầu vào (
                {formatNumberVi(drift.window_days)} ngày gần nhất)
              </h4>
              <Badge variant={driftDisplay.variant}>{driftDisplay.label}</Badge>
            </div>
            <p className="text-xs text-text-secondary">
              {sanitizeBusinessNote(drift.summary_vi)}
            </p>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="rounded-lg border border-border bg-neutral/50 p-3 text-xs">
                <p className="text-text-muted">Mức trung bình nền lịch sử</p>
                <p className="mt-1 font-semibold text-on-surface tabular-nums">
                  {formatForecastValueVi(
                    drift.reference_mean,
                    targetMetric,
                    currency,
                  )}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-neutral/50 p-3 text-xs">
                <p className="text-text-muted">
                  Mức trung bình {formatNumberVi(drift.window_days)} ngày gần
                  nhất
                </p>
                <p className="mt-1 font-semibold text-on-surface tabular-nums">
                  {formatForecastValueVi(
                    drift.recent_mean,
                    targetMetric,
                    currency,
                  )}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-neutral/50 p-3 text-xs">
                <p className="text-text-muted">Chênh lệch tỷ lệ ngày 0 đơn</p>
                <p className="mt-1 font-semibold text-on-surface tabular-nums">
                  {formatSignedPointsDeltaVi(drift.zero_ratio_delta)}
                </p>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* F10-09: Data Quality vs Forecast Error Sensitivity */}
      {dq && (
        <Card className="min-w-0" data-testid="monitoring-dq-sensitivity">
          <CardContent className="min-w-0 space-y-4 p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0 space-y-1">
                <h4 className="text-sm font-semibold text-on-surface">
                  Đánh giá độ nhạy chất lượng dữ liệu đối với sai số dự báo
                </h4>
                <p className="text-xs text-text-secondary">
                  {sanitizeBusinessNote(dq.protocol_note_vi)}
                </p>
              </div>
              {dq.same_batch_quality_score_pct !== null && (
                <Badge variant="teal">
                  Điểm chất lượng nguồn:{" "}
                  {dq.same_batch_quality_score_pct.toLocaleString("vi-VN", {
                    minimumFractionDigits: 1,
                    maximumFractionDigits: 2,
                  })}
                  % · Cách ly {formatNumberVi(dq.same_batch_rejected_rows)} dòng
                </Badge>
              )}
            </div>

            {dq.strata.length > 0 && (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                {dq.strata.map((st) => {
                  const stm = extractDqStratumMetrics(st);
                  return (
                    <div
                      key={st.stratum_code}
                      className="min-w-0 rounded-lg border border-border bg-neutral/50 p-3 text-xs"
                    >
                      <p className="font-semibold text-on-surface">
                        {st.stratum_label_vi}
                      </p>
                      <p className="mt-1 text-text-secondary tabular-nums">
                        Số chuỗi: <strong>{formatNumberVi(st.slot_count)}</strong>
                      </p>
                      <p className="mt-0.5 text-text-secondary tabular-nums">
                        Sai số kiểm chứng trung vị:{" "}
                        <strong>
                          {formatWapePercent(stm.medianBacktestError)}
                        </strong>
                      </p>
                    </div>
                  );
                })}
              </div>
            )}

            {dq.perturbation_scenarios.length > 0 && (
              <div className="overflow-x-auto">
                <table
                  data-testid="monitoring-dq-scenarios-table"
                  className="w-full min-w-[660px] border-collapse text-left text-xs"
                >
                  <thead>
                    <tr className="border-b border-border text-text-muted">
                      <th className="py-2 pr-3 font-medium">
                        Kịch bản kiểm định chất lượng dữ liệu đầu vào
                      </th>
                      <th className="px-3 py-2 text-right font-medium">
                        Sai lệch tuyệt đối
                      </th>
                      <th className="px-3 py-2 text-right font-medium">
                        Tỷ lệ sai lệch
                      </th>
                      <th className="px-3 py-2 text-right font-medium">
                        Mức tăng sai lệch so với bản sạch
                      </th>
                      <th className="py-2 pl-3 text-right font-medium">
                        Độ chệch một chiều
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/70">
                    {dq.perturbation_scenarios.map((sc) => {
                      const scm = extractDqScenarioMetrics(sc);
                      const isClean = sc.scenario_code === "clean_baseline";
                      return (
                        <tr
                          key={sc.scenario_code}
                          className={cn(isClean && "bg-secondary/5")}
                        >
                          <td className="py-2.5 pr-3">
                            <p className="font-medium text-on-surface">
                              {sc.scenario_label_vi}
                            </p>
                            <p className="text-[11px] text-text-muted">
                              {sanitizeBusinessNote(sc.perturbation_rule_vi)}
                            </p>
                          </td>
                          <td className="px-3 py-2.5 text-right tabular-nums">
                            {formatForecastValueVi(
                              scm.absError,
                              targetMetric,
                              currency,
                            )}
                          </td>
                          <td className="px-3 py-2.5 text-right font-semibold text-on-surface tabular-nums">
                            {formatWapePercent(scm.errorRatio)}
                          </td>
                          <td
                            className={cn(
                              "px-3 py-2.5 text-right font-medium tabular-nums",
                              isClean
                                ? "text-secondary"
                                : "text-warning-text",
                            )}
                          >
                            {isClean
                              ? "Mốc chuẩn (0,0 điểm %)"
                              : formatSignedPointsDeltaVi(scm.errorDeltaVsClean)}
                          </td>
                          <td className="py-2.5 pl-3 text-right text-text-secondary tabular-nums">
                            {formatSignedBiasPctVi(scm.signedBiasPct)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Historical Forecast Ledger */}
      {ledger && (
        <Card className="min-w-0" data-testid="monitoring-historical-ledger">
          <CardContent className="min-w-0 space-y-3 p-5">
            <div>
              <h4 className="text-sm font-semibold text-on-surface">
                Sổ lưu trữ các kỳ dự báo đã phát hành theo thời điểm chốt
              </h4>
              <p className="text-xs text-text-muted">
                {sanitizeBusinessNote(ledger.strict_cutoff_join_rule_vi)}
              </p>
            </div>
            {ledger.batches.length === 0 ? (
              <p className="text-xs text-text-muted">
                Chưa có bản ghi phát hành lịch sử cho tổ hợp đang chọn.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-border text-text-muted">
                      <th className="py-2 pr-3 font-medium">Phiên phát hành</th>
                      <th className="px-3 py-2 font-medium">Ngày chốt</th>
                      <th className="px-3 py-2 font-medium">Kỳ dự kiến</th>
                      <th className="px-3 py-2 text-right font-medium">
                        Tổng dự kiến
                      </th>
                      <th className="px-3 py-2 text-right font-medium">
                        Ngày đã có thực tế
                      </th>
                      <th className="py-2 pl-3 text-right font-medium">
                        Tỷ lệ sai lệch thực tế
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/70">
                    {ledger.batches.map((b) => {
                      const bm = extractHistoricalBatchMetrics(b);
                      return (
                        <tr key={b.issue_id}>
                          <td className="py-2.5 pr-3">
                            <p className="font-semibold text-on-surface">
                              {formatShortSuiteCode(b.suite_run_id)}
                            </p>
                            <p className="text-[11px] text-text-muted">
                              {mapForecastMethodLabelVi(b.model_type)}
                            </p>
                          </td>
                          <td className="px-3 py-2.5 tabular-nums">
                            {formatDateVi(b.cutoff_date)}
                          </td>
                          <td className="px-3 py-2.5 text-text-secondary tabular-nums">
                            {formatDateVi(b.forecast_start_date)} –{" "}
                            {formatDateVi(b.forecast_end_date)}
                          </td>
                          <td className="px-3 py-2.5 text-right font-medium text-on-surface tabular-nums">
                            {formatForecastValueVi(
                              b.total_predicted_value,
                              targetMetric,
                              currency,
                            )}
                          </td>
                          <td className="px-3 py-2.5 text-right tabular-nums">
                            {formatNumberVi(b.realized_days_count)} /{" "}
                            {formatNumberVi(b.horizon)}
                          </td>
                          <td className="py-2.5 pl-3 text-right font-semibold tabular-nums">
                            {b.realized_days_count > 0
                              ? formatWapePercent(bm.realizedErrorRatio)
                              : "Chờ thực tế"}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}

export interface ForecastSchedulesPolicyPanelProps {
  canManageForecastRegistry: boolean;
}

export function ForecastSchedulesPolicyPanel({
  canManageForecastRegistry,
}: ForecastSchedulesPolicyPanelProps) {
  const [status, setStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [workspace, setWorkspace] =
    useState<MlRegistryWorkspaceResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState("");

  const [schedName, setSchedName] = useState(
    "Huấn luyện dự báo ứng viên định kỳ hằng ngày",
  );
  const [schedIntervalMinutes, setSchedIntervalMinutes] = useState(1440);
  const [schedEnabled, setSchedEnabled] = useState(true);
  const [isSavingSchedule, setIsSavingSchedule] = useState(false);

  const [minSampleDays, setMinSampleDays] = useState(7);
  const [ratioThreshold, setRatioThreshold] = useState(1.35);
  const [deltaThresholdPct, setDeltaThresholdPct] = useState(5);
  const [biasThresholdPct, setBiasThresholdPct] = useState(20);
  const [freshnessMaxDays, setFreshnessMaxDays] = useState(3);
  const [isSavingPolicy, setIsSavingPolicy] = useState(false);

  const [notice, setNotice] = useState<{
    tone: "success" | "error";
    text: string;
  } | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const formDirtyRef = useRef(false);

  const loadData = useCallback(
    async (showSkeleton = true, preserveDraft = false) => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      if (showSkeleton) {
        setStatus("loading");
      }
      try {
        const res = await fetchForecastRegistry(controller.signal);
        if (controller.signal.aborted) return;
        setWorkspace(res);
        if (!preserveDraft || !formDirtyRef.current) {
          setMinSampleDays(res.monitoring_policy.min_live_sample_days);
          setRatioThreshold(
            res.monitoring_policy.degradation_wape_ratio_threshold,
          );
          setDeltaThresholdPct(
            Math.round(
              res.monitoring_policy.degradation_wape_delta_threshold * 100,
            ),
          );
          setBiasThresholdPct(
            Math.round(res.monitoring_policy.bias_alert_pct_threshold * 100),
          );
          setFreshnessMaxDays(res.monitoring_policy.freshness_max_age_days);
          if (res.retrain_schedules[0]) {
            setSchedName(res.retrain_schedules[0].name);
            setSchedIntervalMinutes(res.retrain_schedules[0].interval_minutes);
            setSchedEnabled(res.retrain_schedules[0].is_enabled);
          }
        }
        setStatus("ready");
      } catch (err) {
        if (isAbortErr(err) || controller.signal.aborted) return;
        if (showSkeleton) {
          setErrorMessage(
            formatUserFacingError(
              err,
              "Không thể tải cấu hình lịch huấn luyện và ngưỡng giám sát.",
            ),
          );
          setStatus("error");
        }
      }
    },
    [],
  );

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadData(true);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      abortRef.current?.abort();
    };
  }, [loadData]);

  useRealtimeDomains(
    ["decisions_alerts", "org_ops"],
    useCallback(() => {
      if (isSavingSchedule || isSavingPolicy) return;
      void loadData(false, true);
    }, [isSavingPolicy, isSavingSchedule, loadData]),
  );

  const handleSaveSchedule = async () => {
    setIsSavingSchedule(true);
    setNotice(null);
    try {
      await upsertForecastRetrainSchedule({
        name: schedName.trim(),
        description:
          "Lịch tự động tạo phiên dự báo ứng viên chờ quản trị viên đối chiếu và phê duyệt.",
        interval_minutes: schedIntervalMinutes,
        is_enabled: schedEnabled,
        scopes: ["overall", "category", "product", "location"],
        horizons: [7, 14, 30],
        targets: ["revenue", "quantity", "order_count"],
      });
      formDirtyRef.current = false;
      await loadData(false);
      setNotice({
        tone: "success",
        text: "Đã lưu lịch huấn luyện định kỳ ở chế độ bắt buộc xét duyệt thủ công trước khi kích hoạt.",
      });
    } catch (err) {
      setNotice({
        tone: "error",
        text: formatUserFacingError(err, "Không thể lưu lịch huấn luyện lại."),
      });
    } finally {
      setIsSavingSchedule(false);
    }
  };

  const handleSavePolicy = async () => {
    setIsSavingPolicy(true);
    setNotice(null);
    try {
      await updateForecastMonitoringPolicy({
        min_live_sample_days: minSampleDays,
        degradation_wape_ratio_threshold: ratioThreshold,
        degradation_wape_delta_threshold: Math.max(
          0.01,
          deltaThresholdPct / 100,
        ),
        bias_alert_pct_threshold: Math.max(0.05, biasThresholdPct / 100),
        freshness_max_age_days: freshnessMaxDays,
      });
      formDirtyRef.current = false;
      await loadData(false);
      setNotice({
        tone: "success",
        text: "Đã cập nhật ngưỡng cảnh báo giám sát sai số, độ chệch và cửa sổ mẫu thực tế tối thiểu.",
      });
    } catch (err) {
      setNotice({
        tone: "error",
        text: formatUserFacingError(
          err,
          "Không thể cập nhật chính sách ngưỡng giám sát.",
        ),
      });
    } finally {
      setIsSavingPolicy(false);
    }
  };

  if (status === "loading") {
    return (
      <div className="space-y-4" aria-label="Đang tải cấu hình lịch và ngưỡng">
        <Skeleton className="h-48 w-full rounded-xl" />
        <Skeleton className="h-48 w-full rounded-xl" />
      </div>
    );
  }

  if (status === "error" || !workspace) {
    return (
      <Card className="border-danger-border bg-danger-bg/60" role="alert">
        <CardContent className="p-5">
          <div className="flex items-start gap-3">
            <AlertTriangle
              className="mt-0.5 h-5 w-5 shrink-0 text-danger-text"
              aria-hidden="true"
            />
            <div className="space-y-2">
              <p className="text-sm font-semibold text-danger-text">
                {errorMessage}
              </p>
              <Button
                variant="outline"
                size="sm"
                onClick={() => void loadData(true)}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="min-w-0 space-y-6" data-testid="forecast-schedules-panel">
      {notice && (
        <div
          role="status"
          data-testid="schedules-action-feedback"
          className={cn(
            "rounded-lg border px-3.5 py-2.5 text-xs",
            notice.tone === "success"
              ? "border-secondary/30 bg-secondary/10 text-on-surface"
              : "border-danger-border bg-danger-bg/60 text-danger-text",
          )}
        >
          {notice.text}
        </div>
      )}

      {/* Scheduled Retrain with Mandatory Human Review */}
      <Card className="min-w-0" data-testid="schedules-retrain-card">
        <CardContent className="min-w-0 space-y-4 p-5">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0 space-y-1">
              <h3 className="flex items-center gap-2 text-base font-semibold text-on-surface">
                <CalendarClock
                  className="h-4 w-4 text-primary"
                  aria-hidden="true"
                />
                <span>Lịch huấn luyện dự báo định kỳ có bước xét duyệt</span>
              </h3>
              <p className="text-xs leading-relaxed text-text-secondary">
                Dự báo đang dùng được làm mới mỗi đêm khi có dữ liệu mới. Lịch đặt ở đây
                chỉ tạo thêm bản để so sánh, muốn dùng phải duyệt.
              </p>
            </div>
            <Badge variant="teal">Cần người duyệt</Badge>
          </div>

          {workspace.retrain_schedules.length === 0 ? (
            <div className="rounded-lg border border-dashed border-border bg-neutral p-4 text-xs text-text-secondary">
              Hiện chưa bật lịch huấn luyện dự báo tự động nào cho nguồn dữ liệu
              này.
            </div>
          ) : (
            <div className="space-y-2">
              {workspace.retrain_schedules.map((sch) => (
                <div
                  key={sch.schedule_id}
                  data-testid={`retrain-schedule-item-${sch.schedule_id}`}
                  className="flex flex-col gap-2 rounded-lg border border-border bg-neutral/50 p-3.5 text-xs sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-on-surface">
                        {sch.name}
                      </span>
                      <Badge variant={sch.is_enabled ? "success" : "neutral"}>
                        {sch.is_enabled ? "Đang bật" : "Tạm dừng"}
                      </Badge>
                      <Badge variant="warning">Tạo ứng viên chờ duyệt</Badge>
                    </div>
                    <p className="text-text-secondary tabular-nums">
                      Chu kỳ: Mỗi {formatNumberVi(sch.interval_minutes)} phút ·
                      Kỳ hạn: {sch.horizons.map((h) => `${h}N`).join(", ")}
                    </p>
                  </div>
                  <div className="shrink-0 text-[11px] text-text-muted tabular-nums">
                    {sch.next_run_at
                      ? `Lượt kế tiếp: ${formatDateTimeVi(sch.next_run_at)}`
                      : "Chưa xếp lượt kế tiếp"}
                  </div>
                </div>
              ))}
            </div>
          )}

          {canManageForecastRegistry && (
            <div className="grid grid-cols-1 gap-3 border-t border-border pt-4 md:grid-cols-12">
              <div className="space-y-1 md:col-span-6">
                <label
                  htmlFor="retrain-sched-name"
                  className="block text-xs font-medium text-text-secondary"
                >
                  Tên lịch huấn luyện
                </label>
                <input
                  id="retrain-sched-name"
                  data-testid="retrain-schedule-name-input"
                  type="text"
                  value={schedName}
                  onChange={(e) => {
                    formDirtyRef.current = true;
                    setSchedName(e.target.value);
                  }}
                  className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>
              <div className="space-y-1 md:col-span-3">
                <label
                  htmlFor="retrain-sched-interval"
                  className="block text-xs font-medium text-text-secondary"
                >
                  Chu kỳ chạy lại
                </label>
                <select
                  id="retrain-sched-interval"
                  data-testid="retrain-schedule-interval-select"
                  value={schedIntervalMinutes}
                  onChange={(e) => {
                    formDirtyRef.current = true;
                    setSchedIntervalMinutes(Number(e.target.value));
                  }}
                  className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <option value={360}>Mỗi 6 giờ (360 phút)</option>
                  <option value={720}>Mỗi 12 giờ (720 phút)</option>
                  <option value={1440}>Hằng ngày (1.440 phút)</option>
                  <option value={10080}>Hằng tuần (10.080 phút)</option>
                </select>
              </div>
              <div className="flex items-end gap-2 md:col-span-3">
                <label className="inline-flex items-center gap-1.5 text-xs text-on-surface">
                  <input
                    type="checkbox"
                    checked={schedEnabled}
                    onChange={(e) => {
                      formDirtyRef.current = true;
                      setSchedEnabled(e.target.checked);
                    }}
                    className="rounded border-border"
                  />
                  <span>Kích hoạt</span>
                </label>
                <Button
                  variant="primary"
                  size="sm"
                  data-testid="retrain-schedule-save-btn"
                  disabled={isSavingSchedule}
                  onClick={() => void handleSaveSchedule()}
                >
                  <span>{isSavingSchedule ? "Đang lưu..." : "Lưu lịch"}</span>
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Monitoring Threshold Policy */}
      <Card className="min-w-0" data-testid="schedules-policy-card">
        <CardContent className="min-w-0 space-y-4 p-5">
          <div className="space-y-1">
            <h3 className="flex items-center gap-2 text-base font-semibold text-on-surface">
              <SlidersHorizontal
                className="h-4 w-4 text-primary"
                aria-hidden="true"
              />
              <span>Ngưỡng cảnh báo sai số thực tế &amp; cửa sổ mẫu tối thiểu</span>
            </h3>
            <p className="text-xs text-text-secondary">
              Tránh báo động giả khi mới có 1–2 ngày biến động ngẫu nhiên: hệ
              thống chỉ phát cảnh báo suy giảm khi đã tích lũy đủ số ngày thực
              tế tối thiểu sau ngày chốt.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="space-y-1">
              <label
                htmlFor="pol-min-days"
                className="block text-xs font-medium text-text-secondary"
              >
                Số ngày thực tế tối thiểu (≥ 5)
              </label>
              <input
                id="pol-min-days"
                data-testid="policy-min-days-input"
                type="number"
                min={5}
                max={60}
                disabled={!canManageForecastRegistry}
                value={minSampleDays}
                onChange={(e) => {
                  formDirtyRef.current = true;
                  setMinSampleDays(Number(e.target.value));
                }}
                className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface tabular-nums disabled:opacity-60"
              />
            </div>
            <div className="space-y-1">
              <label
                htmlFor="pol-ratio"
                className="block text-xs font-medium text-text-secondary"
              >
                Hệ số tăng sai lệch cảnh báo (lần)
              </label>
              <input
                id="pol-ratio"
                type="number"
                step="0.05"
                min={1.05}
                max={5}
                disabled={!canManageForecastRegistry}
                value={ratioThreshold}
                onChange={(e) => {
                  formDirtyRef.current = true;
                  setRatioThreshold(Number(e.target.value));
                }}
                className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface tabular-nums disabled:opacity-60"
              />
            </div>
            <div className="space-y-1">
              <label
                htmlFor="pol-delta-pct"
                className="block text-xs font-medium text-text-secondary"
              >
                Mức vượt sai lệch tối thiểu (điểm %)
              </label>
              <input
                id="pol-delta-pct"
                type="number"
                min={1}
                max={50}
                disabled={!canManageForecastRegistry}
                value={deltaThresholdPct}
                onChange={(e) => {
                  formDirtyRef.current = true;
                  setDeltaThresholdPct(Number(e.target.value));
                }}
                className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface tabular-nums disabled:opacity-60"
              />
            </div>
            <div className="space-y-1">
              <label
                htmlFor="pol-bias-pct"
                className="block text-xs font-medium text-text-secondary"
              >
                Ngưỡng lệch một chiều (%)
              </label>
              <input
                id="pol-bias-pct"
                type="number"
                min={5}
                max={80}
                disabled={!canManageForecastRegistry}
                value={biasThresholdPct}
                onChange={(e) => {
                  formDirtyRef.current = true;
                  setBiasThresholdPct(Number(e.target.value));
                }}
                className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface tabular-nums disabled:opacity-60"
              />
            </div>
          </div>

          {canManageForecastRegistry ? (
            <div className="flex justify-end">
              <Button
                variant="primary"
                size="sm"
                data-testid="policy-save-btn"
                disabled={isSavingPolicy}
                onClick={() => void handleSavePolicy()}
              >
                <span>
                  {isSavingPolicy ? "Đang cập nhật..." : "Cập nhật ngưỡng giám sát"}
                </span>
              </Button>
            </div>
          ) : (
            <div className="flex items-center gap-2 rounded-lg border border-border bg-neutral/60 px-3 py-2 text-xs text-text-muted">
              <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>
                Tài khoản hiện tại có quyền xem cấu hình ngưỡng giám sát; thao
                tác chỉnh sửa dành cho Quản trị viên hoặc Quản lý chuỗi.
              </span>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
