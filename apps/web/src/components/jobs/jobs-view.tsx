"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  CalendarClock,
  Check,
  CheckCircle2,
  Download,
  Layers,
  ListChecks,
  Loader2,
  PauseCircle,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Unlock,
  XCircle,
} from "lucide-react";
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
  cancelPlatformJob,
  createJobSchedule,
  downloadJobArtifactCsv,
  enqueuePlatformJob,
  fetchJobsOverview,
  fetchOrgLocations,
  fetchSourcesOverview,
  reopenIngestionWatermark,
  retryPlatformJob,
  triggerJobScheduleNow,
  updateIngestionPolicy,
  updateJobSchedule,
} from "@/lib/api/client";
import {
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  JobStatus,
  JobsOverviewResponse,
  LateArrivalAction,
  ReportSnapshotTarget,
  ScheduleJobType,
  UnifiedTaskCategory,
} from "@/types/jobs";
import type { OrgLocationItem } from "@/types/organization";
import type { DataSourcePublic } from "@/types/sources";

export interface JobsViewProps {
  canManageJobs?: boolean;
  canViewSources?: boolean;
  canViewOrg?: boolean;
}

type JobsTabKey = "tasks" | "schedules" | "watermark";

const TASK_CATEGORY_LABELS: Readonly<Record<UnifiedTaskCategory, string>> = {
  SOURCE_SYNC: "Đồng bộ nguồn ngoài",
  SALES_IMPORT_PUBLISH: "Nhập & cập nhật dữ liệu bán hàng",
  REPORT_SNAPSHOT: "Bản chụp báo cáo bảng tính",
  ML_FORECAST_RETRAIN: "Cập nhật dự báo doanh thu",
  ALERT_EVALUATION: "Quét quy tắc & cập nhật hộp thư cảnh báo",
};

const JOB_STATUS_META: Readonly<
  Record<
    JobStatus,
    { label: string; variant: "success" | "warning" | "danger" | "default" | "neutral" }
  >
> = {
  QUEUED: { label: "Đang chờ", variant: "warning" },
  RUNNING: { label: "Đang xử lý", variant: "default" },
  SUCCEEDED: { label: "Hoàn thành", variant: "success" },
  FAILED: { label: "Thất bại", variant: "danger" },
  CANCELLED: { label: "Đã hủy", variant: "neutral" },
};

const POLICY_ACTION_LABELS: Readonly<Record<LateArrivalAction, string>> = {
  ACCEPT_AND_REPUBLISH: "Chấp nhận dữ liệu trễ và cập nhật lại báo cáo",
  REQUIRE_REOPEN: "Chặn kỳ cũ nếu chưa có lệnh mở khóa",
  REJECT_LATE: "Từ chối toàn bộ dữ liệu trễ quá hạn",
};

const REPORT_TARGET_LABELS: Readonly<Record<ReportSnapshotTarget, string>> = {
  executive_overview: "Báo cáo tổng quan kinh doanh (Excel)",
  multi_branch_consolidated: "Tổng hợp đa chi nhánh",
  branch_profitability: "Lợi nhuận theo sản phẩm & chi nhánh",
  daily_revenue: "Doanh thu theo ngày",
  period_revenue: "Doanh thu theo tuần / tháng",
  product_performance: "Hiệu quả sản phẩm",
  store_performance: "Hiệu suất theo chi nhánh",
  variance_comparison: "Đối chiếu biến động hai kỳ",
  data_quality_governance: "Độ tin cậy & hợp đồng dữ liệu",
  current_inventory: "Tồn kho hiện tại",
  revenue_forecast_7d: "Dự báo doanh thu 7 ngày",
};

const REOPEN_EVENT_LABELS: Readonly<Record<string, string>> = {
  POLICY_UPDATED: "Cập nhật chính sách",
  WINDOW_REOPENED: "Mở khóa kỳ cũ",
  LATE_ARRIVAL_ACCEPTED: "Tiếp nhận dữ liệu trễ",
  LATE_ARRIVAL_BLOCKED: "Từ chối dữ liệu trễ",
};

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

function formatDurationVi(ms: number | null): string {
  if (ms === null || ms < 0) {
    return "—";
  }
  if (ms < 1000) {
    return `${formatNumberVi(ms)} ms`;
  }
  return `${(ms / 1000).toFixed(1)} giây`;
}

function formatIntervalVi(minutes: number): string {
  if (minutes < 60) {
    return `Mỗi ${minutes} phút`;
  }
  if (minutes % 1440 === 0) {
    const days = minutes / 1440;
    return days === 1 ? "Hàng ngày" : `Mỗi ${days} ngày`;
  }
  if (minutes % 60 === 0) {
    return `Mỗi ${minutes / 60} giờ`;
  }
  return `Mỗi ${minutes} phút`;
}

export function JobsView({
  canManageJobs = false,
  canViewSources = false,
  canViewOrg = false,
}: JobsViewProps) {
  const [activeTab, setActiveTab] = useState<JobsTabKey>("tasks");
  const [overview, setOverview] = useState<JobsOverviewResponse | null>(null);
  const [sourcesList, setSourcesList] = useState<DataSourcePublic[]>([]);
  const [orgLocations, setOrgLocations] = useState<OrgLocationItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [lastRefreshedUiAt, setLastRefreshedUiAt] = useState<string>("");
  const [feedback, setFeedback] = useState<{
    kind: "success" | "error";
    text: string;
  } | null>(null);

  // Enqueue ad-hoc task form state
  const [enqueueOpen, setEnqueueOpen] = useState(false);
  const [enqueueType, setEnqueueType] = useState<ScheduleJobType>("REPORT_SNAPSHOT");
  const [enqueueSourceId, setEnqueueSourceId] = useState("");
  const [enqueueReportType, setEnqueueReportType] =
    useState<ReportSnapshotTarget>("daily_revenue");
  const [enqueueLocationId, setEnqueueLocationId] = useState("");
  const [isEnqueueing, setIsEnqueueing] = useState(false);

  // Schedule create form state
  const [schedFormOpen, setSchedFormOpen] = useState(false);
  const [schedName, setSchedName] = useState("");
  const [schedDesc, setSchedDesc] = useState("");
  const [schedType, setSchedType] = useState<ScheduleJobType>("REPORT_SNAPSHOT");
  const [schedSourceId, setSchedSourceId] = useState("");
  const [schedReportType, setSchedReportType] =
    useState<ReportSnapshotTarget>("daily_revenue");
  const [schedLocationId, setSchedLocationId] = useState("");
  const [schedInterval, setSchedInterval] = useState(15);
  const [schedMaxRetries, setSchedMaxRetries] = useState(2);
  const [isSavingSchedule, setIsSavingSchedule] = useState(false);

  // Policy & Reopen state
  const [policyLookback, setPolicyLookback] = useState(7);
  const [policyAction, setPolicyAction] = useState<LateArrivalAction>(
    "ACCEPT_AND_REPUBLISH",
  );
  const [policyReason, setPolicyReason] = useState("");
  const [isSavingPolicy, setIsSavingPolicy] = useState(false);

  const [reopenStart, setReopenStart] = useState("");
  const [reopenEnd, setReopenEnd] = useState("");
  const [reopenHours, setReopenHours] = useState(24);
  const [reopenReason, setReopenReason] = useState("");
  const [isReopening, setIsReopening] = useState(false);

  // Action busy ID
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadAll = useCallback(
    async (signal?: AbortSignal, options?: { silent?: boolean }) => {
      const silent = options?.silent === true;
      if (!silent) {
        setIsLoading(true);
        setLoadError("");
      }
      try {
        const [jobsRes, srcRes, locRes] = await Promise.all([
          fetchJobsOverview(signal),
          canViewSources
            ? fetchSourcesOverview(signal).catch(() => null)
            : Promise.resolve(null),
          canViewOrg
            ? fetchOrgLocations(false, signal).catch(() => null)
            : Promise.resolve(null),
        ]);
        if (signal?.aborted) {
          return;
        }
        setOverview(jobsRes);
        setPolicyLookback(jobsRes.policy.late_arrival_lookback_days);
        setPolicyAction(jobsRes.policy.late_arrival_action);
        if (srcRes?.items) {
          const restOnly = srcRes.items.filter(
            (s) => s.connector_type === "REST_API_READ",
          );
          setSourcesList(restOnly);
          if (restOnly.length > 0 && !enqueueSourceId) {
            setEnqueueSourceId(restOnly[0].source_id);
          }
          if (restOnly.length > 0 && !schedSourceId) {
            setSchedSourceId(restOnly[0].source_id);
          }
        }
        if (locRes?.items) {
          setOrgLocations(locRes.items);
        }
        setLastRefreshedUiAt(new Date().toISOString());
      } catch (error) {
        if (isAbortError(error) || signal?.aborted) {
          return;
        }
        if (!silent) {
          setLoadError(
            formatUserFacingError(
              error,
              "Không thể tải thông tin hàng đợi tác vụ và lịch xử lý.",
            ),
          );
        }
      } finally {
        if (!signal?.aborted && !silent) {
          setIsLoading(false);
        }
      }
    },
    [canViewOrg, canViewSources, enqueueSourceId, schedSourceId],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadAll(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadAll]);

  const hasActiveTasks = Boolean(
    overview?.tasks.some(
      (task) => task.status === "QUEUED" || task.status === "RUNNING",
    ),
  );

  useEffect(() => {
    if (!hasActiveTasks) {
      return;
    }
    const controller = new AbortController();
    const interval = window.setInterval(() => {
      void loadAll(controller.signal, { silent: true });
    }, 1500);
    return () => {
      window.clearInterval(interval);
      controller.abort();
    };
  }, [hasActiveTasks, loadAll]);

  const handleEnqueueJob = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canManageJobs || isEnqueueing) {
      return;
    }
    setIsEnqueueing(true);
    setFeedback(null);
    try {
      const created = await enqueuePlatformJob({
        job_type: enqueueType,
        target_ref:
          enqueueType === "SOURCE_SYNC"
            ? enqueueSourceId
            : enqueueType === "REPORT_SNAPSHOT"
              ? enqueueReportType
              : "active_snapshot",
        report_type:
          enqueueType === "REPORT_SNAPSHOT" ? enqueueReportType : null,
        location_public_id:
          enqueueType !== "ML_FORECAST_RETRAIN" &&
          enqueueType !== "ALERT_EVALUATION" &&
          enqueueLocationId
            ? enqueueLocationId
            : null,
      });
      setEnqueueOpen(false);
      await loadAll(undefined, { silent: true });
      setFeedback({
        kind: "success",
        text: `Đã xếp hàng tác vụ "${TASK_CATEGORY_LABELS[created.job_type]}" (${created.job_id}) vào bộ xử lý nền.`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể xếp hàng tác vụ mới. Vui lòng kiểm tra cấu hình đầu vào.",
        ),
      });
    } finally {
      setIsEnqueueing(false);
    }
  };

  const handleCreateSchedule = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canManageJobs || isSavingSchedule || !schedName.trim()) {
      return;
    }
    setIsSavingSchedule(true);
    setFeedback(null);
    try {
      const created = await createJobSchedule({
        name: schedName.trim(),
        description: schedDesc.trim() || null,
        job_type: schedType,
        target_ref:
          schedType === "SOURCE_SYNC"
            ? schedSourceId
            : schedType === "REPORT_SNAPSHOT"
              ? schedReportType
              : "active_snapshot",
        report_type: schedType === "REPORT_SNAPSHOT" ? schedReportType : null,
        location_public_id:
          schedType !== "ML_FORECAST_RETRAIN" &&
          schedType !== "ALERT_EVALUATION" &&
          schedLocationId
            ? schedLocationId
            : null,
        interval_minutes: schedInterval,
        is_enabled: true,
        max_retries: schedMaxRetries,
      });
      setSchedFormOpen(false);
      setSchedName("");
      setSchedDesc("");
      await loadAll(undefined, { silent: true });
      setFeedback({
        kind: "success",
        text: `Đã tạo lịch "${created.name}" (${formatIntervalVi(created.interval_minutes)}).`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể lưu lịch xử lý. Vui lòng kiểm tra tên lịch hoặc phạm vi áp dụng.",
        ),
      });
    } finally {
      setIsSavingSchedule(false);
    }
  };

  const handleToggleSchedule = async (scheduleId: string, nextEnabled: boolean, name: string) => {
    if (!canManageJobs || busyId) {
      return;
    }
    setBusyId(scheduleId);
    setFeedback(null);
    try {
      await updateJobSchedule(scheduleId, { is_enabled: nextEnabled });
      await loadAll(undefined, { silent: true });
      setFeedback({
        kind: "success",
        text: nextEnabled
          ? `Đã bật lại lịch "${name}".`
          : `Đã tạm dừng lịch "${name}".`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(error, "Không thể thay đổi trạng thái lịch."),
      });
    } finally {
      setBusyId(null);
    }
  };

  const handleTriggerScheduleNow = async (scheduleId: string, name: string) => {
    if (!canManageJobs || busyId) {
      return;
    }
    setBusyId(scheduleId);
    setFeedback(null);
    try {
      const queued = await triggerJobScheduleNow(scheduleId);
      await loadAll(undefined, { silent: true });
      setFeedback({
        kind: "success",
        text: `Đã xếp hàng chạy ngay cho lịch "${name}" (${queued.job_id}).`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(error, `Không thể chạy ngay lịch "${name}".`),
      });
    } finally {
      setBusyId(null);
    }
  };

  const handleRetryTask = async (taskId: string) => {
    if (!canManageJobs || busyId) {
      return;
    }
    setBusyId(taskId);
    setFeedback(null);
    try {
      await retryPlatformJob(taskId);
      await loadAll(undefined, { silent: true });
      setFeedback({
        kind: "success",
        text: `Đã đưa tác vụ ${taskId} trở lại hàng đợi xử lý.`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(error, "Không thể thử lại tác vụ này."),
      });
    } finally {
      setBusyId(null);
    }
  };

  const handleCancelTask = async (taskId: string) => {
    if (!canManageJobs || busyId) {
      return;
    }
    setBusyId(taskId);
    setFeedback(null);
    try {
      const updated = await cancelPlatformJob(taskId);
      await loadAll(undefined, { silent: true });
      setFeedback({
        kind: "success",
        text:
          updated.status === "CANCELLED"
            ? `Đã hủy tác vụ ${taskId}.`
            : `Đã ghi nhận yêu cầu dừng an toàn cho tác vụ ${taskId}.`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(error, "Không thể hủy tác vụ này."),
      });
    } finally {
      setBusyId(null);
    }
  };

  const handleDownloadArtifact = async (taskId: string) => {
    if (busyId) {
      return;
    }
    setBusyId(taskId);
    setFeedback(null);
    try {
      const result = await downloadJobArtifactCsv(taskId);
      const url = URL.createObjectURL(result.blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = result.filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setFeedback({
        kind: "success",
        text: `Đã tải tệp báo cáo "${result.filename}".`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(error, "Không thể tải tệp báo cáo đã tạo."),
      });
    } finally {
      setBusyId(null);
    }
  };

  const handleSavePolicy = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canManageJobs || isSavingPolicy) {
      return;
    }
    setIsSavingPolicy(true);
    setFeedback(null);
    try {
      await updateIngestionPolicy({
        late_arrival_lookback_days: policyLookback,
        late_arrival_action: policyAction,
        reason: policyReason.trim() || null,
      });
      setPolicyReason("");
      await loadAll(undefined, { silent: true });
      setFeedback({
        kind: "success",
        text: "Đã cập nhật chính sách kiểm soát dữ liệu trễ hạn theo mốc ngày.",
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể lưu chính sách kiểm soát dữ liệu kỳ cũ.",
        ),
      });
    } finally {
      setIsSavingPolicy(false);
    }
  };

  const handleReopenWindow = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canManageJobs || isReopening || !reopenStart || !reopenReason.trim()) {
      return;
    }
    setIsReopening(true);
    setFeedback(null);
    try {
      await reopenIngestionWatermark({
        reopen_start_date: reopenStart,
        reopen_end_date: reopenEnd || null,
        duration_hours: reopenHours,
        reason: reopenReason.trim(),
      });
      setReopenReason("");
      await loadAll(undefined, { silent: true });
      setFeedback({
        kind: "success",
        text: `Đã mở khóa tiếp nhận bổ sung kỳ cũ trong ${reopenHours} giờ.`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(error, "Không thể mở khóa kỳ dữ liệu cũ."),
      });
    } finally {
      setIsReopening(false);
    }
  };

  const freshness = overview?.freshness;
  const schedules = overview?.schedules ?? [];
  const tasks = overview?.tasks ?? [];
  const queues = overview?.multi_file_queues ?? [];
  const policy = overview?.policy;
  const reopenEvents = overview?.reopen_events ?? [];
  const capabilities = overview?.capabilities ?? [];

  return (
    <div className="space-y-5">
      {/* Single 1-Line Tab & Primary Action Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-surface px-3 py-2 shadow-[0_1px_2px_rgba(16,42,67,0.04)]">
        <div
          role="tablist"
          aria-label="Phân mục trung tâm xử lý tác vụ"
          className="flex min-w-0 flex-1 items-center gap-1 overflow-x-auto whitespace-nowrap"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "tasks"}
            onClick={() => setActiveTab("tasks")}
            className={cn(
              "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              activeTab === "tasks"
                ? "bg-primary text-white shadow-xs"
                : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
            )}
          >
            <ListChecks className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Hàng đợi &amp; lịch sử tác vụ</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "schedules"}
            onClick={() => setActiveTab("schedules")}
            className={cn(
              "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              activeTab === "schedules"
                ? "bg-primary text-white shadow-xs"
                : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
            )}
          >
            <CalendarClock className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Lịch xử lý định kỳ</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "watermark"}
            onClick={() => setActiveTab("watermark")}
            className={cn(
              "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              activeTab === "watermark"
                ? "bg-primary text-white shadow-xs"
                : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
            )}
          >
            <Unlock className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Mốc dữ liệu &amp; mở khóa kỳ cũ</span>
          </button>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-1.5 whitespace-nowrap">
          {lastRefreshedUiAt ? (
            <span className="hidden text-[11px] text-text-muted tabular-nums xl:inline">
              Cập nhật {formatDateTimeVi(lastRefreshedUiAt)}
            </span>
          ) : null}
          <Button
            variant="outline"
            size="sm"
            onClick={() => void loadAll()}
            disabled={isLoading}
            className="h-8 px-2.5 text-xs"
          >
            <RefreshCw
              className={cn("h-3.5 w-3.5", isLoading ? "animate-spin" : "")}
              aria-hidden="true"
            />
            <span>Làm mới</span>
          </Button>
          {canManageJobs ? (
            <Button
              size="sm"
              onClick={() => {
                setActiveTab("tasks");
                setEnqueueOpen((v) => !v);
              }}
              className="h-8 px-3 text-xs"
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Chạy tác vụ ngay</span>
            </Button>
          ) : null}
        </div>
      </div>

      {/* Compact 4-Metric Freshness Strip */}
      <div className="grid grid-cols-2 gap-3 rounded-xl border border-border bg-surface px-4 py-3 sm:grid-cols-4">
        <div>
          <p className="text-xs text-text-muted">Độ tươi dữ liệu phân tích</p>
          {isLoading && !overview ? (
            <Skeleton className="mt-1 h-5 w-32 rounded" />
          ) : (
            <p className="mt-0.5 text-sm font-bold text-on-surface tabular-nums">
              {freshness?.gold_published_at
                ? formatDateTimeVi(freshness.gold_published_at)
                : "Chưa xuất bản"}
            </p>
          )}
        </div>
        <div>
          <p className="text-xs text-text-muted">Cập nhật dự báo gần nhất</p>
          {isLoading && !overview ? (
            <Skeleton className="mt-1 h-5 w-32 rounded" />
          ) : (
            <p className="mt-0.5 text-sm font-bold text-on-surface tabular-nums">
              {freshness?.forecast_generated_at
                ? formatDateTimeVi(freshness.forecast_generated_at)
                : "Chưa có bản dự báo"}
            </p>
          )}
        </div>
        <div>
          <p className="text-xs text-text-muted">Lịch đồng bộ nguồn ngoài</p>
          {isLoading && !overview ? (
            <Skeleton className="mt-1 h-5 w-28 rounded" />
          ) : (
            <p className="mt-0.5 text-sm font-semibold text-secondary tabular-nums">
              {freshness?.sync_schedule_interval_minutes
                ? formatIntervalVi(freshness.sync_schedule_interval_minutes)
                : "Chưa bật lịch định kỳ"}
            </p>
          )}
        </div>
        <div>
          <p className="text-xs text-text-muted">Hàng đợi · Chạy · Lỗi</p>
          <p className="mt-0.5 text-sm font-bold text-on-surface tabular-nums">
            {formatNumberVi(freshness?.queued_jobs_count ?? 0)} ·{" "}
            {formatNumberVi(freshness?.running_jobs_count ?? 0)} ·{" "}
            <span
              className={
                (freshness?.failed_jobs_count ?? 0) > 0
                  ? "text-danger-text"
                  : ""
              }
            >
              {formatNumberVi(freshness?.failed_jobs_count ?? 0)}
            </span>
          </p>
        </div>
      </div>

      {feedback ? (
        <div
          role={feedback.kind === "error" ? "alert" : "status"}
          className={cn(
            "flex items-start gap-2.5 rounded-xl border px-4 py-3 text-sm",
            feedback.kind === "error"
              ? "border-danger-border bg-danger-bg/60 text-danger-text"
              : "border-success-border bg-success-bg/70 text-success-text",
          )}
        >
          {feedback.kind === "error" ? (
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          ) : (
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          )}
          <p className="leading-relaxed">{feedback.text}</p>
        </div>
      ) : null}

      {isLoading && !overview ? (
        <div className="space-y-4" aria-label="Đang tải trung tâm tác vụ">
          <Skeleton className="h-32 w-full rounded-xl" />
          <Skeleton className="h-48 w-full rounded-xl" />
        </div>
      ) : loadError ? (
        <Card>
          <CardContent className="py-8 text-center">
            <ShieldAlert
              className="mx-auto h-8 w-8 text-danger-text"
              aria-hidden="true"
            />
            <p className="mt-2 text-sm font-semibold text-on-surface">
              {loadError}
            </p>
            <Button
              variant="outline"
              size="sm"
              className="mt-4"
              onClick={() => void loadAll()}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Thử lại</span>
            </Button>
          </CardContent>
        </Card>
      ) : activeTab === "tasks" ? (
        <div className="space-y-6">
          {enqueueOpen && canManageJobs ? (
            <Card>
              <CardHeader>
                <CardTitle>Đưa tác vụ mới vào hàng đợi xử lý nền</CardTitle>
                <CardDescription>
                  Chỉ hiển thị các tác vụ thuộc phân hệ đã triển khai hoàn chỉnh;
                  tác vụ nặng chạy bất đồng bộ ở nền với cơ chế giữ chỗ an toàn.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form className="space-y-4" onSubmit={handleEnqueueJob}>
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                    <div>
                      <label
                        htmlFor="enq-job-type"
                        className="mb-1.5 block text-xs font-medium text-on-surface"
                      >
                        Loại tác vụ
                      </label>
                      <select
                        id="enq-job-type"
                        value={enqueueType}
                        onChange={(e) =>
                          setEnqueueType(e.target.value as ScheduleJobType)
                        }
                        className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                      >
                        <option value="REPORT_SNAPSHOT">
                          Tạo bản chụp báo cáo bảng tính
                        </option>
                        <option value="ML_FORECAST_RETRAIN">
                          Cập nhật lại dự báo doanh thu
                        </option>
                        <option value="ALERT_EVALUATION">
                          Quét quy tắc &amp; cập nhật hộp thư cảnh báo
                        </option>
                        <option
                          value="SOURCE_SYNC"
                          disabled={sourcesList.length === 0}
                        >
                          Đồng bộ nguồn kết nối ngoài
                        </option>
                      </select>
                    </div>

                    {enqueueType === "SOURCE_SYNC" ? (
                      <div>
                        <label
                          htmlFor="enq-source"
                          className="mb-1.5 block text-xs font-medium text-on-surface"
                        >
                          Nguồn kết nối ngoài
                        </label>
                        <select
                          id="enq-source"
                          value={enqueueSourceId}
                          onChange={(e) => setEnqueueSourceId(e.target.value)}
                          required
                          className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                        >
                          {sourcesList.length === 0 ? (
                            <option value="">Chưa có nguồn đọc ngoài</option>
                          ) : null}
                          {sourcesList.map((s) => (
                            <option key={s.source_id} value={s.source_id}>
                              {s.name}
                            </option>
                          ))}
                        </select>
                      </div>
                    ) : enqueueType === "REPORT_SNAPSHOT" ? (
                      <div>
                        <label
                          htmlFor="enq-report"
                          className="mb-1.5 block text-xs font-medium text-on-surface"
                        >
                          Loại báo cáo cần xuất
                        </label>
                        <select
                          id="enq-report"
                          value={enqueueReportType}
                          onChange={(e) =>
                            setEnqueueReportType(
                              e.target.value as ReportSnapshotTarget,
                            )
                          }
                          className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                        >
                          {(
                            Object.keys(
                              REPORT_TARGET_LABELS,
                            ) as ReportSnapshotTarget[]
                          ).map((key) => (
                            <option key={key} value={key}>
                              {REPORT_TARGET_LABELS[key]}
                            </option>
                          ))}
                        </select>
                      </div>
                    ) : null}

                    {enqueueType !== "ML_FORECAST_RETRAIN" &&
                    enqueueType !== "ALERT_EVALUATION" ? (
                      <div>
                        <label
                          htmlFor="enq-location"
                          className="mb-1.5 block text-xs font-medium text-on-surface"
                        >
                          Phạm vi đơn vị (tùy chọn)
                        </label>
                        <select
                          id="enq-location"
                          value={enqueueLocationId}
                          onChange={(e) => setEnqueueLocationId(e.target.value)}
                          className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                        >
                          <option value="">Toàn hệ thống</option>
                          {orgLocations.map((loc) => (
                            <option key={loc.location_id} value={loc.location_id}>
                              {loc.location_name}
                            </option>
                          ))}
                        </select>
                      </div>
                    ) : null}
                  </div>

                  <div className="flex justify-end gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setEnqueueOpen(false)}
                    >
                      Hủy
                    </Button>
                    <Button type="submit" size="sm" disabled={isEnqueueing}>
                      {isEnqueueing ? (
                        <Loader2
                          className="h-3.5 w-3.5 animate-spin"
                          aria-hidden="true"
                        />
                      ) : (
                        <Play className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      <span>Xếp hàng thực thi</span>
                    </Button>
                  </div>
                </form>
              </CardContent>
            </Card>
          ) : null}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {capabilities.map((cap) => (
              <Card key={cap.job_type}>
                <CardContent className="space-y-1.5 py-3.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-on-surface">
                      {cap.title}
                    </span>
                    <Badge variant={cap.available ? "success" : "warning"}>
                      {cap.available ? "Sẵn sàng" : "Chưa đủ điều kiện"}
                    </Badge>
                  </div>
                  <p className="text-text-muted">
                    {cap.reason_if_unavailable ??
                      (cap.schedulable
                        ? "Hỗ trợ chạy định kỳ và chạy ngay"
                        : "Kích hoạt qua quy trình nhập tệp nhiều bước")}
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>

          {queues.length > 0 ? (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Layers className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>Hàng đợi nhập nhiều tệp theo nhóm</span>
                </CardTitle>
                <CardDescription>
                  Tiến độ tuần tự từng nhóm tệp dữ liệu bán hàng và phiên bản tổng
                  hợp mới nhất.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {queues.map((q) => (
                  <div
                    key={q.batch_group_id}
                    className="flex flex-col gap-2 rounded-lg border border-border bg-neutral/50 p-3 text-xs md:flex-row md:items-center md:justify-between"
                  >
                    <div>
                      <p className="font-semibold text-on-surface">
                        Nhóm {q.batch_group_id} · {formatNumberVi(q.total_files)} tệp
                      </p>
                      <p className="mt-0.5 text-text-secondary">
                        {q.filenames.join(", ")}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 tabular-nums">
                      <Badge variant="success">
                        Xong: {formatNumberVi(q.succeeded_count)}
                      </Badge>
                      {q.queued_count + q.running_count > 0 ? (
                        <Badge variant="default">
                          Đang chờ/chạy:{" "}
                          {formatNumberVi(q.queued_count + q.running_count)}
                        </Badge>
                      ) : null}
                      {q.failed_count > 0 ? (
                        <Badge variant="danger">
                          Lỗi: {formatNumberVi(q.failed_count)}
                        </Badge>
                      ) : null}
                      {q.cancelled_count > 0 ? (
                        <Badge variant="neutral">
                          Đã hủy: {formatNumberVi(q.cancelled_count)}
                        </Badge>
                      ) : null}
                      <span className="text-text-secondary">
                        Đã lưu {formatNumberVi(q.total_orders_committed)} đơn hàng
                      </span>
                    </div>
                  </div>
                ))}
              </CardContent>
            </Card>
          ) : null}

          <Card>
            <CardHeader>
              <CardTitle>Tác vụ gần đây &amp; trạng thái thực thi</CardTitle>
              <CardDescription>
                Bao gồm tác vụ đồng bộ nguồn, chụp báo cáo, cập nhật dự báo và
                nhập dữ liệu bán hàng với điểm kiểm tra rõ ràng.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {tasks.length === 0 ? (
                <p className="rounded-lg border border-dashed border-border bg-neutral/50 py-8 text-center text-xs text-text-muted">
                  Chưa có tác vụ nền nào được ghi nhận trong hệ thống.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[780px] border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-border text-text-muted">
                        <th className="py-2 pr-3 font-medium">Tác vụ</th>
                        <th className="py-2 pr-3 font-medium">Điểm kiểm tra</th>
                        <th className="py-2 pr-3 font-medium">Lần thử</th>
                        <th className="py-2 pr-3 font-medium">Thời lượng</th>
                        <th className="py-2 pr-3 font-medium">Thời điểm</th>
                        <th className="py-2 pr-3 font-medium">Trạng thái</th>
                        <th className="py-2 text-right font-medium">Thao tác</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {tasks.map((task) => {
                        const statusMeta = JOB_STATUS_META[task.status];
                        const isBusy = busyId === task.task_id;
                        return (
                          <tr key={task.task_id}>
                            <td className="py-2.5 pr-3">
                              <p className="font-medium text-on-surface">
                                {task.title}
                              </p>
                              <p className="font-mono text-[11px] text-text-muted">
                                {task.task_id}
                                {task.location_name ? ` · ${task.location_name}` : ""}
                              </p>
                              {task.error_message ? (
                                <p className="mt-1 text-[11px] text-danger-text">
                                  {formatUserFacingError(
                                    { message: task.error_message },
                                    "Tác vụ phát sinh lỗi trong khi chạy.",
                                  )}
                                </p>
                              ) : null}
                            </td>
                            <td className="py-2.5 pr-3 font-mono text-[11px] text-text-secondary">
                              {task.checkpoint}
                            </td>
                            <td className="py-2.5 pr-3 tabular-nums text-text-secondary">
                              {task.attempt_count} / {task.max_attempts}
                            </td>
                            <td className="py-2.5 pr-3 tabular-nums text-text-secondary">
                              {formatDurationVi(task.duration_ms)}
                            </td>
                            <td className="py-2.5 pr-3 tabular-nums text-text-secondary">
                              {formatDateTimeVi(task.created_at)}
                            </td>
                            <td className="py-2.5 pr-3">
                              <Badge variant={statusMeta.variant}>
                                {statusMeta.label}
                              </Badge>
                            </td>
                            <td className="py-2.5 text-right">
                              <div className="flex flex-wrap justify-end gap-1.5">
                                {task.has_artifact && task.task_source === "PLATFORM" ? (
                                  <Button
                                    type="button"
                                    variant="outline"
                                    size="sm"
                                    disabled={isBusy}
                                    onClick={() => void handleDownloadArtifact(task.task_id)}
                                  >
                                    <Download
                                      className="h-3.5 w-3.5"
                                      aria-hidden="true"
                                    />
                                    <span>Tải tệp</span>
                                  </Button>
                                ) : null}
                                {canManageJobs && task.can_retry ? (
                                  <Button
                                    type="button"
                                    variant="outline"
                                    size="sm"
                                    disabled={isBusy}
                                    onClick={() => void handleRetryTask(task.task_id)}
                                  >
                                    <RotateCcw
                                      className="h-3.5 w-3.5"
                                      aria-hidden="true"
                                    />
                                    <span>Thử lại</span>
                                  </Button>
                                ) : null}
                                {canManageJobs && task.can_cancel ? (
                                  <Button
                                    type="button"
                                    variant="outline"
                                    size="sm"
                                    disabled={isBusy}
                                    onClick={() => void handleCancelTask(task.task_id)}
                                  >
                                    <XCircle
                                      className="h-3.5 w-3.5"
                                      aria-hidden="true"
                                    />
                                    <span>Hủy</span>
                                  </Button>
                                ) : null}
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
        </div>
      ) : activeTab === "schedules" ? (
        <div className="space-y-6">
          {canManageJobs ? (
            <div className="flex justify-end">
              <Button size="sm" onClick={() => setSchedFormOpen((v) => !v)}>
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Tạo lịch xử lý mới</span>
              </Button>
            </div>
          ) : null}

          {schedFormOpen && canManageJobs ? (
            <Card>
              <CardHeader>
                <CardTitle>Thiết lập lịch xử lý tự động</CardTitle>
                <CardDescription>
                  Lịch chạy định kỳ tối thiểu mỗi 5 phút theo múi giờ Việt Nam
                  (Asia/Ho_Chi_Minh).
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form className="space-y-4" onSubmit={handleCreateSchedule}>
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                    <div>
                      <label
                        htmlFor="sched-name"
                        className="mb-1.5 block text-xs font-medium text-on-surface"
                      >
                        Tên lịch xử lý *
                      </label>
                      <input
                        id="sched-name"
                        type="text"
                        required
                        minLength={2}
                        maxLength={120}
                        value={schedName}
                        onChange={(e) => setSchedName(e.target.value)}
                        placeholder="Ví dụ: Đồng bộ nguồn trực tuyến mỗi 15 phút"
                        className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="sched-type"
                        className="mb-1.5 block text-xs font-medium text-on-surface"
                      >
                        Loại lịch thực thi
                      </label>
                      <select
                        id="sched-type"
                        value={schedType}
                        onChange={(e) =>
                          setSchedType(e.target.value as ScheduleJobType)
                        }
                        className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                      >
                        <option value="REPORT_SNAPSHOT">
                          Chụp nhanh báo cáo định kỳ
                        </option>
                        <option
                          value="SOURCE_SYNC"
                          disabled={sourcesList.length === 0}
                        >
                          Đồng bộ nguồn kết nối ngoài
                        </option>
                        <option value="ML_FORECAST_RETRAIN">
                          Huấn luyện lại dự báo doanh thu 7 ngày
                        </option>
                        <option value="ALERT_EVALUATION">
                          Quét quy tắc &amp; cập nhật hộp thư cảnh báo
                        </option>
                      </select>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                    <div>
                      <label
                        htmlFor="sched-interval"
                        className="mb-1.5 block text-xs font-medium text-on-surface"
                      >
                        Chu kỳ chạy định kỳ
                      </label>
                      <select
                        id="sched-interval"
                        value={schedInterval}
                        onChange={(e) => setSchedInterval(Number(e.target.value))}
                        className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                      >
                        <option value={15}>Mỗi 15 phút</option>
                        <option value={30}>Mỗi 30 phút</option>
                        <option value={60}>Mỗi 1 giờ</option>
                        <option value={360}>Mỗi 6 giờ</option>
                        <option value={1440}>Hàng ngày (24 giờ)</option>
                      </select>
                    </div>

                    {schedType === "SOURCE_SYNC" ? (
                      <div>
                        <label
                          htmlFor="sched-source"
                          className="mb-1.5 block text-xs font-medium text-on-surface"
                        >
                          Nguồn kết nối
                        </label>
                        <select
                          id="sched-source"
                          value={schedSourceId}
                          onChange={(e) => setSchedSourceId(e.target.value)}
                          required
                          className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                        >
                          {sourcesList.map((s) => (
                            <option key={s.source_id} value={s.source_id}>
                              {s.name}
                            </option>
                          ))}
                        </select>
                      </div>
                    ) : schedType === "REPORT_SNAPSHOT" ? (
                      <div>
                        <label
                          htmlFor="sched-report"
                          className="mb-1.5 block text-xs font-medium text-on-surface"
                        >
                          Loại báo cáo
                        </label>
                        <select
                          id="sched-report"
                          value={schedReportType}
                          onChange={(e) =>
                            setSchedReportType(
                              e.target.value as ReportSnapshotTarget,
                            )
                          }
                          className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                        >
                          {(
                            Object.keys(
                              REPORT_TARGET_LABELS,
                            ) as ReportSnapshotTarget[]
                          ).map((key) => (
                            <option key={key} value={key}>
                              {REPORT_TARGET_LABELS[key]}
                            </option>
                          ))}
                        </select>
                      </div>
                    ) : (
                      <div>
                        <label
                          htmlFor="sched-retries"
                          className="mb-1.5 block text-xs font-medium text-on-surface"
                        >
                          Số lần thử lại khi lỗi
                        </label>
                        <input
                          id="sched-retries"
                          type="number"
                          min={0}
                          max={5}
                          value={schedMaxRetries}
                          onChange={(e) =>
                            setSchedMaxRetries(Number(e.target.value))
                          }
                          className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                        />
                      </div>
                    )}

                    {schedType !== "ML_FORECAST_RETRAIN" &&
                    schedType !== "ALERT_EVALUATION" ? (
                      <div>
                        <label
                          htmlFor="sched-location"
                          className="mb-1.5 block text-xs font-medium text-on-surface"
                        >
                          Phạm vi đơn vị (tùy chọn)
                        </label>
                        <select
                          id="sched-location"
                          value={schedLocationId}
                          onChange={(e) => setSchedLocationId(e.target.value)}
                          className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                        >
                          <option value="">Toàn hệ thống</option>
                          {orgLocations.map((loc) => (
                            <option key={loc.location_id} value={loc.location_id}>
                              {loc.location_name}
                            </option>
                          ))}
                        </select>
                      </div>
                    ) : null}
                  </div>

                  <div>
                    <label
                      htmlFor="sched-desc"
                      className="mb-1.5 block text-xs font-medium text-on-surface"
                    >
                      Mô tả ngắn (tùy chọn)
                    </label>
                    <input
                      id="sched-desc"
                      type="text"
                      maxLength={300}
                      value={schedDesc}
                      onChange={(e) => setSchedDesc(e.target.value)}
                      placeholder="Ghi chú mục đích lịch xử lý"
                      className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                    />
                  </div>

                  <div className="flex justify-end gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setSchedFormOpen(false)}
                    >
                      Hủy
                    </Button>
                    <Button type="submit" size="sm" disabled={isSavingSchedule}>
                      {isSavingSchedule ? (
                        <Loader2
                          className="h-3.5 w-3.5 animate-spin"
                          aria-hidden="true"
                        />
                      ) : (
                        <Check className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      <span>Lưu lịch xử lý</span>
                    </Button>
                  </div>
                </form>
              </CardContent>
            </Card>
          ) : null}

          {schedules.length === 0 ? (
            <Card>
              <CardContent className="flex flex-col items-center justify-center py-10 text-center">
                <CalendarClock
                  className="h-9 w-9 text-text-muted"
                  strokeWidth={1.6}
                  aria-hidden="true"
                />
                <p className="mt-3 text-sm font-semibold text-on-surface">
                  Chưa có lịch xử lý định kỳ nào được bật
                </p>
                <p className="mt-1 max-w-md text-xs leading-relaxed text-text-secondary">
                  Hiện hệ thống chạy theo thao tác thủ công hoặc tiếp nhận sự kiện
                  từ nguồn ngoài. Bạn có thể tạo lịch định kỳ cho các tác vụ sẵn sàng.
                </p>
              </CardContent>
            </Card>
          ) : (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              {schedules.map((sched) => {
                const isBusy = busyId === sched.schedule_id;
                return (
                  <Card key={sched.schedule_id}>
                    <CardHeader className="pb-2">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <CardTitle className="text-base">{sched.name}</CardTitle>
                          <CardDescription>
                            {TASK_CATEGORY_LABELS[sched.job_type]} ·{" "}
                            {formatIntervalVi(sched.interval_minutes)}
                            {sched.target_label ? ` · ${sched.target_label}` : ""}
                          </CardDescription>
                        </div>
                        <Badge variant={sched.is_enabled ? "success" : "neutral"}>
                          {sched.is_enabled ? "Đang bật" : "Đang tắt"}
                        </Badge>
                      </div>
                    </CardHeader>

                    <CardContent className="space-y-3 text-xs">
                      <div className="grid grid-cols-2 gap-2.5 rounded-lg border border-border bg-neutral/50 p-3">
                        <div>
                          <span className="text-text-muted">Thành công gần nhất</span>
                          <p className="mt-0.5 font-medium text-on-surface tabular-nums">
                            {sched.last_success_at
                              ? formatDateTimeVi(sched.last_success_at)
                              : "Chưa có"}
                          </p>
                        </div>
                        <div>
                          <span className="text-text-muted">Lần chạy kế tiếp</span>
                          <p className="mt-0.5 font-medium text-on-surface tabular-nums">
                            {sched.next_run_at
                              ? formatDateTimeVi(sched.next_run_at)
                              : "Đang tạm dừng"}
                          </p>
                        </div>
                        <div>
                          <span className="text-text-muted">Thời lượng gần nhất</span>
                          <p className="mt-0.5 text-on-surface tabular-nums">
                            {formatDurationVi(sched.last_duration_ms)}
                          </p>
                        </div>
                        <div>
                          <span className="text-text-muted">Lỗi liên tiếp</span>
                          <p className="mt-0.5 font-semibold text-on-surface tabular-nums">
                            {formatNumberVi(sched.consecutive_failures)}
                          </p>
                        </div>
                      </div>

                      {sched.last_error_message ? (
                        <p className="rounded-lg border border-danger-border bg-danger-bg/60 px-3 py-2 text-danger-text">
                          {formatUserFacingError(
                            { message: sched.last_error_message },
                            "Lần chạy gần nhất gặp lỗi.",
                          )}
                        </p>
                      ) : null}

                      {canManageJobs ? (
                        <div className="flex flex-wrap gap-2 border-t border-border pt-3">
                          <Button
                            type="button"
                            size="sm"
                            disabled={isBusy}
                            onClick={() =>
                              void handleTriggerScheduleNow(
                                sched.schedule_id,
                                sched.name,
                              )
                            }
                          >
                            <Play className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Chạy ngay</span>
                          </Button>
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            disabled={isBusy}
                            onClick={() =>
                              void handleToggleSchedule(
                                sched.schedule_id,
                                !sched.is_enabled,
                                sched.name,
                              )
                            }
                          >
                            <PauseCircle
                              className="h-3.5 w-3.5"
                              aria-hidden="true"
                            />
                            <span>
                              {sched.is_enabled ? "Tạm tắt" : "Bật lại"}
                            </span>
                          </Button>
                        </div>
                      ) : null}
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <ShieldCheck
                    className="h-4 w-4 text-primary"
                    aria-hidden="true"
                  />
                  <span>Mốc ngày dữ liệu (Watermark) &amp; quy tắc kỳ cũ</span>
                </CardTitle>
                <CardDescription>
                  Kiểm soát dữ liệu bán hàng gửi bổ sung muộn hơn mốc ngày đã chốt
                  gần nhất.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-2 gap-3 rounded-lg border border-border bg-neutral/50 p-3 text-xs">
                  <div>
                    <span className="text-text-muted">Mốc ngày mới nhất</span>
                    <p className="mt-0.5 text-sm font-bold text-on-surface tabular-nums">
                      {policy?.watermark_date
                        ? formatDateVi(policy.watermark_date)
                        : "Chưa thiết lập"}
                    </p>
                  </div>
                  <div>
                    <span className="text-text-muted">Trạng thái mở khóa kỳ cũ</span>
                    <p className="mt-0.5 font-semibold text-on-surface">
                      {policy?.reopen_window_active
                        ? policy.reopen_expires_at
                          ? `Đang mở tới ${formatDateTimeVi(policy.reopen_expires_at)}`
                          : "Đang mở"
                        : "Đang đóng"}
                    </p>
                  </div>
                </div>

                {canManageJobs ? (
                  <form className="space-y-3" onSubmit={handleSavePolicy}>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <div>
                        <label
                          htmlFor="pol-lookback"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Số ngày cho phép nhập bổ sung
                        </label>
                        <input
                          id="pol-lookback"
                          type="number"
                          min={0}
                          max={365}
                          value={policyLookback}
                          onChange={(e) =>
                            setPolicyLookback(Number(e.target.value))
                          }
                          className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface"
                        />
                      </div>
                      <div>
                        <label
                          htmlFor="pol-action"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Hành động khi phát hiện dữ liệu trễ
                        </label>
                        <select
                          id="pol-action"
                          value={policyAction}
                          onChange={(e) =>
                            setPolicyAction(e.target.value as LateArrivalAction)
                          }
                          className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface"
                        >
                          {(
                            Object.keys(
                              POLICY_ACTION_LABELS,
                            ) as LateArrivalAction[]
                          ).map((act) => (
                            <option key={act} value={act}>
                              {POLICY_ACTION_LABELS[act]}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                    <div>
                      <label
                        htmlFor="pol-reason"
                        className="mb-1 block text-xs font-medium text-on-surface"
                      >
                        Ghi chú điều chỉnh (tùy chọn)
                      </label>
                      <input
                        id="pol-reason"
                        type="text"
                        maxLength={300}
                        value={policyReason}
                        onChange={(e) => setPolicyReason(e.target.value)}
                        placeholder="Ví dụ: Khóa số liệu đối soát tháng trước"
                        className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface"
                      />
                    </div>
                    <div className="flex justify-end">
                      <Button type="submit" size="sm" disabled={isSavingPolicy}>
                        {isSavingPolicy ? (
                          <Loader2
                            className="h-3.5 w-3.5 animate-spin"
                            aria-hidden="true"
                          />
                        ) : (
                          <Check className="h-3.5 w-3.5" aria-hidden="true" />
                        )}
                        <span>Lưu chính sách mốc dữ liệu</span>
                      </Button>
                    </div>
                  </form>
                ) : null}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Unlock className="h-4 w-4 text-secondary" aria-hidden="true" />
                  <span>Mở khóa tạm thời cho kỳ đã chốt</span>
                </CardTitle>
                <CardDescription>
                  Cấp cửa sổ thời gian có kiểm soát để nạp bổ sung hóa đơn phát
                  sinh trễ mà vẫn lưu nhật ký truy vết.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {canManageJobs ? (
                  <form className="space-y-3" onSubmit={handleReopenWindow}>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                      <div>
                        <label
                          htmlFor="reopen-start"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Từ ngày kỳ cũ *
                        </label>
                        <input
                          id="reopen-start"
                          type="date"
                          required
                          value={reopenStart}
                          onChange={(e) => setReopenStart(e.target.value)}
                          className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                        />
                      </div>
                      <div>
                        <label
                          htmlFor="reopen-end"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Đến ngày (tùy chọn)
                        </label>
                        <input
                          id="reopen-end"
                          type="date"
                          value={reopenEnd}
                          onChange={(e) => setReopenEnd(e.target.value)}
                          className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                        />
                      </div>
                      <div>
                        <label
                          htmlFor="reopen-hours"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Hiệu lực (giờ)
                        </label>
                        <input
                          id="reopen-hours"
                          type="number"
                          min={1}
                          max={168}
                          value={reopenHours}
                          onChange={(e) =>
                            setReopenHours(Number(e.target.value))
                          }
                          className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                        />
                      </div>
                    </div>
                    <div>
                      <label
                        htmlFor="reopen-reason"
                        className="mb-1 block text-xs font-medium text-on-surface"
                      >
                        Lý do mở khóa *
                      </label>
                      <input
                        id="reopen-reason"
                        type="text"
                        required
                        minLength={4}
                        maxLength={300}
                        value={reopenReason}
                        onChange={(e) => setReopenReason(e.target.value)}
                        placeholder="Ví dụ: Bổ sung hóa đơn đối soát muộn của cửa hàng"
                        className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface"
                      />
                    </div>
                    <div className="flex justify-end">
                      <Button type="submit" size="sm" disabled={isReopening}>
                        {isReopening ? (
                          <Loader2
                            className="h-3.5 w-3.5 animate-spin"
                            aria-hidden="true"
                          />
                        ) : (
                          <Unlock className="h-3.5 w-3.5" aria-hidden="true" />
                        )}
                        <span>Mở khóa tiếp nhận</span>
                      </Button>
                    </div>
                  </form>
                ) : (
                  <p className="text-xs text-text-muted">
                    Tài khoản của bạn ở chế độ chỉ xem; liên hệ quản trị viên khi
                    cần mở khóa bổ sung dữ liệu kỳ cũ.
                  </p>
                )}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Nhật ký thay đổi mốc dữ liệu &amp; dữ liệu trễ hạn</CardTitle>
            </CardHeader>
            <CardContent>
              {reopenEvents.length === 0 ? (
                <p className="rounded-lg border border-dashed border-border bg-neutral/50 py-6 text-center text-xs text-text-muted">
                  Chưa có sự kiện điều chỉnh chính sách hoặc tiếp nhận dữ liệu trễ.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[680px] border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-border text-text-muted">
                        <th className="py-2 pr-3 font-medium">Sự kiện</th>
                        <th className="py-2 pr-3 font-medium">Khoảng ngày</th>
                        <th className="py-2 pr-3 font-medium">Lý do / Ghi chú</th>
                        <th className="py-2 pr-3 font-medium">Người thao tác</th>
                        <th className="py-2 font-medium">Thời điểm</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {reopenEvents.map((ev) => (
                        <tr key={ev.event_id}>
                          <td className="py-2.5 pr-3 font-medium text-on-surface">
                            {REOPEN_EVENT_LABELS[ev.event_type] ?? ev.event_type}
                          </td>
                          <td className="py-2.5 pr-3 tabular-nums text-text-secondary">
                            {ev.min_order_date
                              ? `${formatDateVi(ev.min_order_date)} → ${formatDateVi(ev.max_order_date ?? ev.min_order_date)}`
                              : "Toàn bộ mốc hiện hành"}
                          </td>
                          <td className="py-2.5 pr-3 text-text-secondary">
                            {ev.reason}
                          </td>
                          <td className="py-2.5 pr-3 text-text-secondary">
                            {ev.actor_username ?? "Hệ thống"}
                          </td>
                          <td className="py-2.5 tabular-nums text-text-secondary">
                            {formatDateTimeVi(ev.created_at)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
