"use client";

import { useSyncExternalStore } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Lightbulb,
  Radar,
  RefreshCw,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import { Area, AreaChart, ResponsiveContainer, Tooltip } from "recharts";
import {
  buildCreateTaskHref,
  mapTaskPriorityBadgeVariant,
  mapTaskStatusBadgeVariant,
  selectActiveDashboardTasks,
} from "@/components/alerts/alert-helpers";
import {
  formatSignedAnomalyDeltaVi,
  mapGateBadgeVariant,
  mapSeverityBadgeVariant,
} from "@/components/anomalies/anomaly-helpers";
import {
  formatForecastWindowRange,
  getQualitySummaryDisplay,
  mapDashboardMonitoringHealthBadge,
  selectTopPriorityRecommendations,
} from "@/components/dashboard/dashboard-helpers";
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
  formatCurrency,
  formatDateTimeVi,
  formatDateVi,
  formatForecastDateRangeVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { sanitizeBusinessNote } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { LakehouseStatusResponse } from "@/types/dashboard";
import type { OperationalTaskListResponse } from "@/types/alerts";
import type { AnomalyOverviewResponse } from "@/types/anomalies";
import type {
  ForecastHorizon,
  ForecastMonitoringResponse,
  ForecastResearchOverviewSummaryResponse,
  ForecastResponse,
  ForecastStatusResponse,
  ScopedForecastResponse,
} from "@/types/forecasting";
import {
  getFreshnessSlaDisplay,
  type QualityOverviewResponse,
} from "@/types/quality";
import {
  getPriorityTierMeta,
  getProposalStatusMeta,
} from "@/components/decisions/decision-helpers";
import {
  getEligibilityMeta,
  getPriorityMeta as getReplenishmentPriorityMeta,
} from "@/components/replenishment/replenishment-helpers";
import type { DecisionOverviewSummaryResponse } from "@/types/decisions-governance";
import type { LakehouseOverviewSummaryResponse } from "@/types/lakehouse";
import type { RecommendationsOverviewResponse } from "@/types/recommendations";
import type { ReplenishmentOverviewSummaryResponse } from "@/types/replenishment";
import { getRestoreStatusMetaVi } from "@/components/lakehouse/lakehouse-lifecycle-helpers";

export type WidgetStatus = "loading" | "ready" | "error";

function emptySubscribe(): () => void {
  return () => {};
}

interface PriorityRecommendationsCardProps {
  status: WidgetStatus;
  data: RecommendationsOverviewResponse | null;
  tasksData?: OperationalTaskListResponse | null;
  decisionOverview?: DecisionOverviewSummaryResponse | null;
  replenishmentOverview?: ReplenishmentOverviewSummaryResponse | null;
  canViewAlerts?: boolean;
  canManageAlerts?: boolean;
  canViewDecisions?: boolean;
  canViewInventory?: boolean;
  suppressGlobalAlerts?: boolean;
  selectedLocationId?: string;
  scenariosHref?: string;
  errorMessage: string;
  onRetry: () => void;
}

export function PriorityRecommendationsCard({
  status,
  data,
  tasksData = null,
  decisionOverview = null,
  replenishmentOverview = null,
  canViewAlerts = false,
  canManageAlerts = false,
  canViewDecisions = true,
  canViewInventory = true,
  suppressGlobalAlerts = false,
  selectedLocationId = "",
  scenariosHref,
  errorMessage,
  onRetry,
}: PriorityRecommendationsCardProps) {
  const items = data
    ? selectTopPriorityRecommendations(data, 3, {
        includeInventoryAlerts: canViewInventory && !suppressGlobalAlerts,
        suppressAll: suppressGlobalAlerts,
      })
    : [];
  const activeTasks = tasksData
    ? selectActiveDashboardTasks(tasksData.items, 3)
    : [];
  const topProposals = decisionOverview
    ? decisionOverview.top_proposals.slice(0, 3)
    : [];
  const topReplenishment =
    canViewInventory && replenishmentOverview
      ? replenishmentOverview.top_candidates.slice(0, 3)
      : [];
  const hasReplenishmentSummary = Boolean(
    canViewInventory &&
      replenishmentOverview &&
      (topReplenishment.length > 0 ||
        replenishmentOverview.pending_approval_plans_count > 0 ||
        replenishmentOverview.approved_plans_count > 0 ||
        replenishmentOverview.drafts_created_plans_count > 0),
  );
  const hasEnrichedSections =
    activeTasks.length > 0 ||
    topProposals.length > 0 ||
    hasReplenishmentSummary;
  const hasAnyContent = hasEnrichedSections || items.length > 0;

  return (
    <Card data-testid="dashboard-d10-priority-card">
      <CardHeader className="flex flex-row items-start justify-between gap-3">
        <div>
          <CardTitle className="flex items-center gap-2">
            <Lightbulb className="h-4 w-4 text-primary" aria-hidden="true" />
            <span>Việc cần ưu tiên</span>
          </CardTitle>
          <CardDescription>
            Công việc đang giao xử lý, quy tắc vận hành và tồn kho 7 ngày gần nhất
          </CardDescription>
        </div>
        <div className="flex flex-wrap items-center justify-end gap-x-3 gap-y-1">
          {canViewAlerts ? (
            <Link
              href={
                selectedLocationId
                  ? `/decisions?tab=inbox&subtab=tasks&location_id=${encodeURIComponent(selectedLocationId)}`
                  : "/decisions?tab=inbox&subtab=tasks"
              }
              data-testid="dashboard-d10-tasks-link"
              className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
            >
              <span>Danh sách việc</span>
            </Link>
          ) : null}
          <Link
            href="/decisions"
            className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
          >
            <span>Xem tất cả</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      </CardHeader>

      <CardContent>
        {status === "loading" && !hasEnrichedSections ? (
          <div className="space-y-2.5" aria-label="Đang tải khuyến nghị ưu tiên">
            <Skeleton className="h-14 w-full rounded-lg" />
            <Skeleton className="h-14 w-full rounded-lg" />
            <Skeleton className="h-14 w-full rounded-lg" />
          </div>
        ) : status === "error" && !hasEnrichedSections ? (
          <div
            role="alert"
            className="rounded-lg border border-danger-border bg-danger-bg/60 p-4 text-xs text-danger-text"
          >
            <p className="font-medium">{errorMessage}</p>
            <Button
              variant="outline"
              size="sm"
              className="mt-2.5"
              onClick={onRetry}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Thử lại</span>
            </Button>
          </div>
        ) : !hasAnyContent ? (
          <div className="flex h-[200px] flex-col items-center justify-center rounded-lg border border-dashed border-border bg-neutral px-4 text-center">
            <CheckCircle2
              className="h-8 w-8 text-secondary"
              strokeWidth={1.75}
              aria-hidden="true"
            />
            <p className="mt-2 text-sm font-medium text-on-surface">
              Chưa có công việc mở hoặc cảnh báo ưu tiên cao
            </p>
            <p className="mt-1 text-xs text-text-muted">
              Các chỉ số kiểm tra trong kỳ hiện tại ở trạng thái ổn định.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {canViewDecisions && decisionOverview && topProposals.length > 0 ? (
              <div
                data-testid="dashboard-d10-proposals-section"
                className="space-y-2"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-subtle px-3 py-1.5 text-[11px] text-text-secondary tabular-nums">
                  <span>
                    Chờ duyệt:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(decisionOverview.pending_approval_count)}
                    </strong>
                    {" · "}Đã duyệt:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(decisionOverview.approved_count)}
                    </strong>
                    {decisionOverview.stale_pending_count > 0 ? (
                      <span className="ml-1.5 font-semibold text-warning-text">
                        · Cần đồng bộ: {formatNumberVi(decisionOverview.stale_pending_count)}
                      </span>
                    ) : null}
                  </span>
                  <Link
                    href="/decisions?tab=proposals"
                    className="font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                  >
                    Đề xuất &amp; Duyệt →
                  </Link>
                </div>

                {topProposals.map((prop) => {
                  const stMeta = getProposalStatusMeta(prop.status);
                  const tierMeta = getPriorityTierMeta(prop.priority_tier);
                  return (
                    <Link
                      key={prop.proposal_id}
                      href={`/decisions?tab=proposals&proposal_id=${encodeURIComponent(prop.proposal_id)}`}
                      data-testid={`dashboard-d10-proposal-${prop.proposal_id}`}
                      className="block rounded-lg border border-border bg-surface p-3 transition-colors duration-150 hover:bg-neutral/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <p className="text-xs font-semibold text-on-surface">
                          {prop.title}
                        </p>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge variant={stMeta.variant}>{stMeta.label}</Badge>
                          <Badge variant={tierMeta.variant}>
                            {tierMeta.label} ({prop.priority_score.toFixed(0)})
                          </Badge>
                        </div>
                      </div>
                      <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-text-secondary">
                        <span>
                          Phụ trách:{" "}
                          <strong className="text-on-surface">
                            {prop.assignee_display_name ?? "Chưa phân công"}
                          </strong>
                          {prop.location_name ? ` · ${prop.location_name}` : ""}
                        </span>
                        <span className="tabular-nums">v{prop.current_version}</span>
                      </div>
                    </Link>
                  );
                })}
              </div>
            ) : null}

            {canViewDecisions && replenishmentOverview && hasReplenishmentSummary ? (
              <div
                data-testid="dashboard-d10-replenishment-section"
                className="space-y-2"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-subtle px-3 py-1.5 text-[11px] text-text-secondary tabular-nums">
                  <span>
                    Bổ sung khả thi:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(
                        replenishmentOverview.actionable_candidates_count,
                      )}
                    </strong>
                    {" · "}Chờ duyệt:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(
                        replenishmentOverview.pending_approval_plans_count,
                      )}
                    </strong>
                    {replenishmentOverview.drafts_created_plans_count > 0 ? (
                      <span>
                        {" · "}Nháp đã sinh:{" "}
                        <strong className="text-primary">
                          {formatNumberVi(
                            replenishmentOverview.drafts_created_plans_count,
                          )}
                        </strong>
                      </span>
                    ) : null}
                  </span>
                  <Link
                    href={
                      selectedLocationId
                        ? `/replenishment?location_id=${encodeURIComponent(selectedLocationId)}`
                        : "/replenishment"
                    }
                    data-testid="dashboard-d10-replenishment-link"
                    className="font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                  >
                    Đề xuất bổ sung →
                  </Link>
                </div>

                {topReplenishment.length > 0 ? (
                  topReplenishment.map((cand) => {
                    const eligMeta = getEligibilityMeta(cand.eligibility_status);
                    const prioMeta = getReplenishmentPriorityMeta(
                      cand.priority_tier,
                    );
                    return (
                      <Link
                        key={`${cand.destination_location_id}-${cand.external_product_id}`}
                        href={`/replenishment?location_id=${encodeURIComponent(cand.destination_location_id)}`}
                        data-testid={`dashboard-d10-replenish-${cand.external_product_id}`}
                        className="block rounded-lg border border-border bg-surface p-3 transition-colors duration-150 hover:bg-neutral/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <p className="text-xs font-semibold text-on-surface">
                            {cand.product_name} · {cand.destination_location_name}
                          </p>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Badge variant={eligMeta.variant}>
                              {eligMeta.label}
                            </Badge>
                            <Badge variant={prioMeta.variant}>
                              {prioMeta.label} ({cand.priority_score.toFixed(0)})
                            </Badge>
                          </div>
                        </div>
                        <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-text-secondary tabular-nums">
                          <span>
                            {(cand.recommended_transfer_base_qty ?? 0) > 0
                              ? `Chuyển ${formatNumberVi(cand.recommended_transfer_base_qty ?? 0)} ${cand.base_unit}`
                              : ""}
                            {(cand.recommended_transfer_base_qty ?? 0) > 0 &&
                            (cand.recommended_buy_purchase_qty ?? 0) > 0
                              ? " · "
                              : ""}
                            {(cand.recommended_buy_purchase_qty ?? 0) > 0
                              ? `Mua ${formatNumberVi(cand.recommended_buy_purchase_qty ?? 0)} ${cand.purchase_unit || cand.base_unit}`
                              : ""}
                          </span>
                          {cand.estimated_buy_cost_vnd &&
                          Number(cand.estimated_buy_cost_vnd) > 0 ? (
                            <span className="font-semibold text-on-surface">
                              {formatCurrency(
                                Number(cand.estimated_buy_cost_vnd),
                                "VND",
                              )}
                            </span>
                          ) : null}
                        </div>
                      </Link>
                    );
                  })
                ) : (
                  <div className="rounded-lg border border-dashed border-border bg-neutral/60 px-3 py-2 text-[11px] leading-relaxed text-text-secondary">
                    {sanitizeBusinessNote(replenishmentOverview.status_note_vi)}
                  </div>
                )}
              </div>
            ) : null}

            {tasksData &&
            (tasksData.total_open_count > 0 ||
              tasksData.total_in_progress_count > 0) ? (
              <div
                data-testid="dashboard-d10-tasks-section"
                className="space-y-2"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-subtle px-3 py-1.5 text-[11px] text-text-secondary tabular-nums">
                  <span>
                    Việc đang theo dõi:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(
                        tasksData.total_open_count +
                          tasksData.total_in_progress_count,
                      )}
                    </strong>
                    {tasksData.overdue_count > 0 ? (
                      <span className="ml-1.5 font-semibold text-danger-text">
                        · Quá hạn: {formatNumberVi(tasksData.overdue_count)}
                      </span>
                    ) : null}
                  </span>
                  <Link
                    href="/decisions?tab=inbox&subtab=tasks"
                    className="font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                  >
                    Mở giao việc →
                  </Link>
                </div>

                {activeTasks.map((task) => (
                  <Link
                    key={task.task_id}
                    href={`/decisions?tab=inbox&subtab=tasks&task_id=${encodeURIComponent(task.task_id)}`}
                    className="block rounded-lg border border-primary/25 bg-primary-soft/30 p-3 transition-colors duration-150 hover:bg-primary-soft/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <p className="text-xs font-semibold text-on-surface">
                        {task.title}
                      </p>
                      <div className="flex items-center gap-1.5">
                        {task.is_overdue ? (
                          <Badge variant="danger">Quá hạn</Badge>
                        ) : null}
                        <Badge variant={mapTaskStatusBadgeVariant(task.status)}>
                          {task.status_label_vi}
                        </Badge>
                        <Badge
                          variant={mapTaskPriorityBadgeVariant(task.priority)}
                        >
                          {task.priority_label_vi}
                        </Badge>
                      </div>
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-text-secondary">
                      <span>
                        Phụ trách:{" "}
                        <strong>
                          {task.assignee_display_name ?? "Chưa phân công"}
                        </strong>
                        {task.location_name ? ` · ${task.location_name}` : ""}
                      </span>
                      {task.due_date ? (
                        <span className="tabular-nums">
                          Hạn: {formatDateVi(task.due_date)}
                        </span>
                      ) : null}
                    </div>
                  </Link>
                ))}
              </div>
            ) : null}

            {items.length > 0 ? (
              <div className="space-y-2">
                {items.map((item) => (
                  <div
                    key={item.id}
                    className="rounded-lg border border-border bg-neutral/50 p-3 transition-colors duration-150 hover:bg-neutral"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <Link
                        href={item.href}
                        className="text-xs font-semibold text-on-surface hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                      >
                        {item.title}
                      </Link>
                      <Badge variant={item.badgeVariant} className="shrink-0">
                        {item.priorityLabel}
                      </Badge>
                    </div>
                    <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-text-secondary">
                      {item.subtitle}
                    </p>
                    {canManageAlerts || scenariosHref ? (
                      <div className="mt-2 flex flex-wrap items-center justify-end gap-3 border-t border-border/60 pt-1.5">
                        {scenariosHref ? (
                          <Link
                            href={scenariosHref}
                            data-testid="priority-rec-try-scenario-link"
                            className="text-[11px] font-semibold text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                          >
                            Thử phương án →
                          </Link>
                        ) : null}
                        {canManageAlerts ? (
                          <Link
                            href={buildCreateTaskHref({
                              title: `Xử lý: ${item.title}`,
                              sourcePath: item.href,
                              sourceModule: "DECISIONS",
                              locationId: selectedLocationId || undefined,
                            })}
                            className="text-[11px] font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                          >
                            Giao việc xử lý →
                          </Link>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            ) : null}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function formatQualityPctVi(
  value: number | null | undefined,
  digits = 2,
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "Chưa xác định";
  }
  return `${value.toLocaleString("vi-VN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })}%`;
}

interface DataQualitySummaryCardProps {
  status: WidgetStatus;
  data: LakehouseStatusResponse | null;
  qualityOverview?: QualityOverviewResponse | null;
  lakehouseOverview?: LakehouseOverviewSummaryResponse | null;
  canViewLakehouse?: boolean;
  reportsHref?: string;
  errorMessage: string;
  onRetry: () => void;
}

export function DataQualitySummaryCard({
  status,
  data,
  qualityOverview = null,
  lakehouseOverview = null,
  canViewLakehouse = false,
  reportsHref = "/reports?report_type=data_quality_governance",
  errorMessage,
  onRetry,
}: DataQualitySummaryCardProps) {
  const summary = data ? getQualitySummaryDisplay(data) : null;
  const scorePct =
    qualityOverview?.score.status === "COMPUTED"
      ? qualityOverview.score.overall_score_pct
      : null;
  const slaDisplay = qualityOverview
    ? getFreshnessSlaDisplay(qualityOverview.freshness.sla_status)
    : null;
  const hasContractDrift = qualityOverview
    ? qualityOverview.contract_evaluations.some(
        (item) =>
          item.compliance_status === "DRIFT_DETECTED" ||
          item.compliance_status === "THRESHOLD_BREACHED",
      )
    : false;
  const sameBatchInputCount = qualityOverview
    ? qualityOverview.same_batch_input_rows
    : (summary?.inputCount ?? 0);
  const sameBatchValidCount = qualityOverview
    ? qualityOverview.same_batch_valid_rows
    : (summary?.validCount ?? 0);
  const sameBatchRejectedCount = qualityOverview
    ? qualityOverview.same_batch_rejected_rows
    : (summary?.rejectedCount ?? 0);
  const sameBatchPassRateText = qualityOverview
    ? qualityOverview.same_batch_pass_rate_pct !== null
      ? formatQualityPctVi(qualityOverview.same_batch_pass_rate_pct, 1)
      : "Chưa xác định"
    : (summary?.passRatePercentText ?? "Chưa xác định");
  const gatePassed = qualityOverview
    ? qualityOverview.quality_gate_passed
    : (summary?.gatePassed ?? false);
  const checkedAtIso =
    qualityOverview?.freshness.quality_checked_at ??
    qualityOverview?.freshness.snapshot_published_at ??
    summary?.checkedAt ??
    null;

  return (
    <Card data-testid="dashboard-d11-quality-card">
      <CardHeader className="flex flex-col gap-2 pb-3">
        <div>
          <CardTitle className="flex items-center gap-2">
            <ShieldCheck
              className="h-4 w-4 text-secondary"
              aria-hidden="true"
            />
            <span>Chất lượng dữ liệu</span>
          </CardTitle>
          <CardDescription>
            {qualityOverview?.active_snapshot_version
              ? `Điểm 4 tiêu chí cùng phiên chụp #${formatNumberVi(qualityOverview.active_snapshot_version)}`
              : "Kiểm tra hợp lệ ở đợt xử lý đang hiệu lực"}
          </CardDescription>
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <Link
            href={reportsHref}
            data-testid="dashboard-d11-report-link"
            className="inline-flex items-center gap-1 text-xs font-medium text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
          >
            <span>Báo cáo chất lượng</span>
          </Link>
          {canViewLakehouse ? (
            <Link
              href="/ops?section=lakehouse&tab=snapshots"
              data-testid="dashboard-quality-lakehouse-link"
              className="inline-flex items-center gap-1 text-xs font-medium text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
            >
              <span>Phiên chụp &amp; từ điển</span>
            </Link>
          ) : null}
          <Link
            href="/data-quality"
            data-testid="dashboard-d11-detail-link"
            className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
          >
            <span>Chi tiết</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      </CardHeader>

      <CardContent>
        {status === "loading" ? (
          <div className="space-y-2.5" aria-label="Đang tải tóm tắt chất lượng dữ liệu">
            <Skeleton className="h-12 w-full rounded-lg" />
            <Skeleton className="h-6 w-2/3 rounded" />
          </div>
        ) : status === "error" ? (
          <div
            role="alert"
            className="rounded-lg border border-danger-border bg-danger-bg/60 p-3 text-xs text-danger-text"
          >
            <p className="font-medium">{errorMessage}</p>
            <Button
              variant="outline"
              size="sm"
              className="mt-2"
              onClick={onRetry}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Thử lại</span>
            </Button>
          </div>
        ) : !summary && !qualityOverview ? (
          <div className="rounded-lg border border-dashed border-border bg-neutral p-4 text-center text-xs text-text-muted">
            Chưa có báo cáo kiểm tra chất lượng dữ liệu.
          </div>
        ) : (
          <div className="space-y-3">
            {qualityOverview ? (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-subtle/60 px-3 py-2">
                <div>
                  <p className="text-[11px] text-text-muted">
                    Điểm chất lượng tổng hợp
                  </p>
                  <p
                    className="mt-0.5 text-lg font-bold text-on-surface tabular-nums"
                    data-testid="dashboard-d11-score"
                  >
                    {scorePct !== null
                      ? formatQualityPctVi(scorePct, 2)
                      : "Chưa đủ mẫu số"}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  {slaDisplay ? (
                    <Badge
                      variant={slaDisplay.variant}
                      className="max-w-full whitespace-normal"
                    >
                      Độ mới: {slaDisplay.shortLabel}
                    </Badge>
                  ) : null}
                  <Badge
                    variant={hasContractDrift ? "danger" : "success"}
                    className="max-w-full whitespace-normal"
                  >
                    {hasContractDrift ? "Lệch hợp đồng" : "Tuân thủ hợp đồng"}
                  </Badge>
                </div>
              </div>
            ) : null}

            <div className="grid grid-cols-2 gap-2.5">
              <div className="rounded-lg border border-border bg-neutral/60 px-3 py-2">
                <p className="text-[11px] text-text-muted">Bản ghi hợp lệ</p>
                <p
                  className="mt-0.5 text-base font-bold text-on-surface tabular-nums"
                  data-testid="dashboard-d11-valid-rows"
                >
                  {formatNumberVi(sameBatchValidCount)}
                </p>
                <p className="text-[11px] font-medium text-success-text tabular-nums">
                  Đạt {sameBatchPassRateText}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-neutral/60 px-3 py-2">
                <p className="text-[11px] text-text-muted">Bản ghi loại bỏ</p>
                <p
                  className="mt-0.5 text-base font-bold text-on-surface tabular-nums"
                  data-testid="dashboard-d11-rejected-rows"
                >
                  {formatNumberVi(sameBatchRejectedCount)}
                </p>
                <p className="text-[11px] text-text-secondary tabular-nums">
                  Trên {formatNumberVi(sameBatchInputCount)} dòng cùng đợt
                </p>
              </div>
            </div>

            {qualityOverview?.halted_batch_alert ? (
              <div
                data-testid="dashboard-d11-halted-note"
                className="rounded-lg border border-warning-border bg-warning-bg/60 px-2.5 py-1.5 text-[11px] text-warning-text"
              >
                Đã chặn 1 đợt nhập vượt ngưỡng lỗi (
                {formatNumberVi(
                  qualityOverview.halted_batch_alert.rejected_row_count,
                )}
                /
                {formatNumberVi(
                  qualityOverview.halted_batch_alert.input_row_count,
                )}{" "}
                dòng) và giữ nguyên phiên đang hoạt động.
              </div>
            ) : null}

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge
                  variant={gatePassed ? "success" : "danger"}
                  className="max-w-full whitespace-normal"
                >
                  {gatePassed ? "Đạt chuẩn" : "Cần rà soát"}
                </Badge>
                {summary ? (
                  <Badge
                    variant={summary.operationalDbVariant}
                    className="max-w-full whitespace-normal"
                  >
                    Sổ đơn: {summary.operationalDbLabel}
                  </Badge>
                ) : null}
              </div>
              {checkedAtIso ? (
                <span className="text-[11px] text-text-muted tabular-nums">
                  {formatDateTimeVi(checkedAtIso)}
                </span>
              ) : null}
            </div>

            {canViewLakehouse && lakehouseOverview ? (
              <div
                data-testid="dashboard-lake72-lifecycle"
                className="rounded-lg border border-border bg-neutral/50 px-3 py-2 text-[11px] text-text-secondary space-y-1"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-on-surface">
                    {lakehouseOverview.active_engine_label_vi}
                  </span>
                  <Badge
                    variant={
                      getRestoreStatusMetaVi(
                        lakehouseOverview.latest_restore_status,
                      ).variant
                    }
                    className="max-w-full whitespace-normal"
                  >
                    {
                      getRestoreStatusMetaVi(
                        lakehouseOverview.latest_restore_status,
                      ).label
                    }
                  </Badge>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 tabular-nums">
                  <span>
                    Ngữ nghĩa v{formatNumberVi(lakehouseOverview.semantics_version)} ·{" "}
                    {formatNumberVi(lakehouseOverview.partition_count)} phân vùng ·{" "}
                    {formatNumberVi(lakehouseOverview.protected_snapshots_count)} phiên bảo vệ
                    {lakehouseOverview.compaction_runs_count > 0
                      ? ` · ${formatNumberVi(lakehouseOverview.compaction_runs_count)} lần nén gộp`
                      : ""}
                  </span>
                  <Link
                    href="/ops?section=lakehouse&tab=lifecycle"
                    data-testid="dashboard-lake72-link"
                    className="inline-flex items-center gap-1 font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                  >
                    <span>Vòng đời kho</span>
                    <ArrowRight className="h-3 w-3" aria-hidden="true" />
                  </Link>
                </div>
              </div>
            ) : null}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

interface ForecastSummaryCardProps {
  status: WidgetStatus;
  forecastStatus: ForecastStatusResponse | null;
  forecast: ForecastResponse | null;
  scopedForecast?: ScopedForecastResponse | null;
  monitoring?: ForecastMonitoringResponse | null;
  selectedHorizon?: ForecastHorizon;
  onHorizonChange?: (horizon: ForecastHorizon) => void;
  selectedCategory?: string;
  selectedProductLabel?: string;
  selectedLocationLabel?: string;
  isCategoryFiltered: boolean;
  isUnsupportedSubFilter?: boolean;
  unsupportedReasonVi?: string;
  forecastingHref?: string;
  monitoringHref?: string;
  researchHref?: string;
  researchSummary?: ForecastResearchOverviewSummaryResponse | null;
  reportsHref?: string;
  errorMessage: string;
  onRetry: () => void;
}

export function ForecastSummaryCard({
  status,
  forecastStatus,
  forecast,
  scopedForecast = null,
  monitoring = null,
  selectedHorizon = 7,
  onHorizonChange,
  selectedCategory = "",
  selectedProductLabel = "",
  selectedLocationLabel = "",
  isCategoryFiltered,
  isUnsupportedSubFilter = false,
  unsupportedReasonVi,
  forecastingHref = "/forecasting",
  monitoringHref = "/forecasting?view=monitoring",
  researchHref = "/forecasting?view=research",
  researchSummary = null,
  reportsHref = "/reports?report_type=revenue_forecast_7d",
  errorMessage,
  onRetry,
}: ForecastSummaryCardProps) {
  const isClient = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );

  const matchingScoped =
    scopedForecast !== null && scopedForecast.horizon === selectedHorizon
      ? scopedForecast
      : null;
  const useScoped = matchingScoped !== null && !isUnsupportedSubFilter;
  const scopedReady =
    useScoped &&
    matchingScoped.status === "READY" &&
    matchingScoped.predictions.length > 0 &&
    matchingScoped.total_predicted_value !== null;

  const legacyReady =
    !useScoped &&
    selectedHorizon === 7 &&
    !isCategoryFiltered &&
    !isUnsupportedSubFilter &&
    forecastStatus !== null &&
    forecastStatus.status !== "SOURCE_MISMATCH" &&
    forecastStatus.model_status !== "NOT_TRAINED" &&
    forecastStatus.data_readiness === "READY" &&
    forecast !== null &&
    forecast.predictions.length > 0;

  const isAvailable = scopedReady || legacyReady;
  const effectiveHorizon = useScoped
    ? matchingScoped.horizon
    : selectedHorizon;

  const scopeLabel = selectedLocationLabel.trim()
    ? `Chi nhánh: ${selectedLocationLabel.trim()}`
    : selectedProductLabel.trim()
      ? `Mặt hàng: ${selectedProductLabel.trim()}`
      : selectedCategory.trim()
        ? `Danh mục: ${selectedCategory.trim()}`
        : "Tổng doanh thu toàn hệ thống";

  const forecastRangeShort =
    scopedReady &&
    matchingScoped.forecast_start_date &&
    matchingScoped.forecast_end_date
      ? formatForecastDateRangeVi(
          matchingScoped.forecast_start_date,
          matchingScoped.forecast_end_date,
        )
      : legacyReady && forecast
        ? formatForecastDateRangeVi(
            forecast.forecast_start_date,
            forecast.forecast_end_date,
          )
        : "";

  const windowSubtitle =
    scopedReady &&
    matchingScoped.forecast_start_date &&
    matchingScoped.forecast_end_date
      ? `${scopeLabel} · ${formatDateVi(matchingScoped.forecast_start_date)} – ${formatDateVi(matchingScoped.forecast_end_date)}`
      : legacyReady && forecast
        ? `Kỳ ${formatForecastWindowRange(forecast)}`
        : scopeLabel;

  const totalRevenue = scopedReady
    ? (matchingScoped.total_predicted_value as number)
    : (forecast?.total_forecast_revenue ?? 0);
  const currency = scopedReady
    ? matchingScoped.currency
    : (forecast?.currency ?? "VND");
  const confLevel = scopedReady
    ? matchingScoped.predictions[0]?.confidence_level ?? null
    : (forecast?.predictions[0]?.confidence_level ?? null);
  const intervalCalibrated = scopedReady
    ? matchingScoped.interval_status === "CALIBRATED"
    : forecast?.interval_status === "CALIBRATED";

  const sparklineData = scopedReady
    ? matchingScoped.predictions.map((p) => ({
        date: p.date,
        value: p.predicted_value,
      }))
    : (forecast?.predictions ?? []).map((p) => ({
        date: p.date,
        value: p.predicted_revenue,
      }));

  return (
    <Card>
      <CardHeader className="flex flex-col gap-2 pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2">
              <TrendingUp className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>
                {forecastRangeShort
                  ? `Dự báo cho ${forecastRangeShort}`
                  : `Dự báo ${effectiveHorizon} ngày`}
              </span>
            </CardTitle>
            <CardDescription>{windowSubtitle}</CardDescription>
          </div>

          {onHorizonChange ? (
            <div
              role="group"
              aria-label="Chọn kỳ hạn dự báo"
              className="inline-flex shrink-0 items-center rounded-lg border border-border bg-neutral p-0.5"
            >
              {([7, 14, 30] as const).map((hz) => (
                <button
                  key={hz}
                  type="button"
                  data-testid={`dashboard-d12-horizon-${hz}`}
                  aria-pressed={selectedHorizon === hz}
                  onClick={() => onHorizonChange(hz)}
                  className={cn(
                    "cursor-pointer rounded-md px-2 py-0.5 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    selectedHorizon === hz
                      ? "bg-surface text-primary shadow-xs"
                      : "text-text-secondary hover:text-on-surface",
                  )}
                >
                  {hz}N
                </button>
              ))}
            </div>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <Link
            href={reportsHref}
            data-testid="dashboard-d12-report-link"
            className="inline-flex items-center gap-1 text-xs font-medium text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
          >
            <span>Báo cáo dự báo</span>
          </Link>
          <Link
            href={monitoringHref}
            data-testid="dashboard-d12-monitoring-link"
            className="inline-flex items-center gap-1 text-xs font-medium text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
          >
            <span>Giám sát &amp; phiên bản</span>
          </Link>
          <Link
            href={researchHref}
            data-testid="dashboard-d12-research-link"
            className="inline-flex items-center gap-1 text-xs font-medium text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
          >
            <span>Đối chiếu &amp; thực nghiệm</span>
          </Link>
          <Link
            href={forecastingHref}
            data-testid="dashboard-d12-detail-link"
            className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
          >
            <span>Chi tiết</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      </CardHeader>

      <CardContent>
        {status === "loading" ? (
          <div className="space-y-2.5" aria-label="Đang tải tóm tắt dự báo">
            <Skeleton className="h-9 w-2/3 rounded-lg" />
            <Skeleton className="h-14 w-full rounded-lg" />
          </div>
        ) : status === "error" ? (
          <div
            role="alert"
            className="rounded-lg border border-danger-border bg-danger-bg/60 p-3 text-xs text-danger-text"
          >
            <p className="font-medium">{errorMessage}</p>
            <Button
              variant="outline"
              size="sm"
              className="mt-2"
              onClick={onRetry}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Thử lại</span>
            </Button>
          </div>
        ) : !isAvailable ? (
          <div className="flex items-start gap-2.5 rounded-lg border border-dashed border-border bg-neutral p-3.5 text-xs text-text-secondary">
            <AlertTriangle
              className="mt-0.5 h-4 w-4 shrink-0 text-warning-text"
              aria-hidden="true"
            />
            <p className="leading-relaxed">
              {isUnsupportedSubFilter
                ? (unsupportedReasonVi ??
                  "Dự báo áp dụng theo ngày cho một phạm vi độc lập (toàn hệ thống, một danh mục, một mặt hàng hoặc một chi nhánh).")
                : matchingScoped?.status === "INSUFFICIENT_DATA"
                  ? sanitizeBusinessNote(matchingScoped.readiness_message_vi)
                  : matchingScoped?.status === "SOURCE_MISMATCH" ||
                      forecastStatus?.status === "SOURCE_MISMATCH"
                    ? "Dữ liệu bán hàng hoặc ánh xạ chi nhánh vừa thay đổi; cần cập nhật lại bản dự báo tương ứng."
                    : "Chưa đủ dữ liệu hoặc chưa có kết quả dự báo sẵn sàng."}
            </p>
          </div>
        ) : (
          <div className="space-y-2.5">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <p className="text-xl font-bold text-on-surface tabular-nums">
                {formatCurrency(totalRevenue, currency)}
              </p>
              <div className="flex flex-wrap items-center gap-1.5">
                {monitoring ? (
                  <Badge
                    variant={
                      mapDashboardMonitoringHealthBadge(
                        monitoring.health_status,
                      ).badgeVariant
                    }
                    data-testid="dashboard-d12-health-badge"
                  >
                    {
                      mapDashboardMonitoringHealthBadge(
                        monitoring.health_status,
                      ).label
                    }
                  </Badge>
                ) : null}
                {intervalCalibrated && confLevel ? (
                  <Badge variant="default">
                    Khoảng {Math.round(confLevel * 100)}%
                  </Badge>
                ) : null}
              </div>
            </div>

            {(scopedReady && matchingScoped.cutoff_date) ||
            (monitoring && monitoring.pending_candidate_count > 0) ? (
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-text-muted tabular-nums">
                <span>
                  Chốt đến{" "}
                  {formatDateVi(
                    monitoring?.model_cutoff_date ??
                      matchingScoped?.cutoff_date ??
                      "",
                  )}
                </span>
                {monitoring && monitoring.pending_candidate_count > 0 ? (
                  <span className="font-medium text-warning-text">
                    {formatNumberVi(monitoring.pending_candidate_count)} ứng viên
                    chờ duyệt
                  </span>
                ) : null}
              </div>
            ) : null}

            {isClient ? (
              <div className="h-[68px] w-full">
                <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                  <AreaChart
                    data={sparklineData}
                    margin={{ top: 4, right: 4, left: 4, bottom: 2 }}
                  >
                    <defs>
                      <linearGradient id="forecastMiniFill" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#0F766E" stopOpacity={0.25} />
                        <stop offset="95%" stopColor="#0F766E" stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <Tooltip
                      wrapperStyle={{ zIndex: 30 }}
                      contentStyle={{ fontVariantNumeric: "tabular-nums" }}
                      formatter={(val) =>
                        formatCurrency(Number(val ?? 0), currency)
                      }
                      labelFormatter={(label) => formatDateVi(String(label ?? ""))}
                    />
                    <Area
                      type="monotone"
                      dataKey="value"
                      stroke="#0F766E"
                      strokeWidth={2}
                      fill="url(#forecastMiniFill)"
                      isAnimationActive={false}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <Skeleton className="h-[68px] w-full rounded-lg" />
            )}

            {researchSummary ? (
              <div
                data-testid="dashboard-d12-capability-box"
                className="space-y-1 rounded-lg border border-border bg-surface-subtle px-2.5 py-2 text-[11px] text-text-secondary"
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge
                    variant={
                      researchSummary.coherence_status === "COHERENT_RECONCILED"
                        ? "success"
                        : "neutral"
                    }
                  >
                    {researchSummary.coherence_label_vi}
                  </Badge>
                  <Badge
                    variant={
                      researchSummary.probabilistic_status ===
                      "QUANTILE_MONOTONE_VALIDATED"
                        ? "teal"
                        : "warning"
                    }
                  >
                    {researchSummary.probabilistic_label_vi}
                  </Badge>
                </div>
                {researchSummary.top_predictive_driver_label_vi ? (
                  <p className="leading-relaxed">
                    Biến nhạy nhất:{" "}
                    <strong className="text-on-surface">
                      {researchSummary.top_predictive_driver_label_vi}
                    </strong>{" "}
                    · Tương quan lịch sử, không phải nhân quả.
                  </p>
                ) : (
                  <p className="leading-relaxed">
                    {sanitizeBusinessNote(researchSummary.non_causal_note_vi)}
                  </p>
                )}
              </div>
            ) : null}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export interface AnomalySummaryCardProps {
  status: WidgetStatus;
  data: AnomalyOverviewResponse | null;
  anomaliesHref: string;
  decisionsHref?: string;
  canViewDecisions?: boolean;
  canViewAlerts?: boolean;
  errorMessage?: string;
  onRetry: () => void;
}

export function AnomalySummaryCard({
  status,
  data,
  anomaliesHref,
  decisionsHref = "/decisions",
  canViewDecisions = false,
  canViewAlerts = false,
  errorMessage,
  onRetry,
}: AnomalySummaryCardProps) {
  return (
    <Card
      className="@container flex flex-col"
      data-testid="dashboard-d13-anomaly-card"
    >
      <CardHeader className="flex flex-col gap-2 pb-3 @md:flex-row @md:items-start @md:justify-between">
        <div className="space-y-1">
          <CardTitle className="flex items-center gap-2 text-base">
            <Radar
              className="h-4 w-4 text-primary"
              strokeWidth={1.75}
              aria-hidden="true"
            />
            <span>Bất thường & sự kiện nổi bật</span>
          </CardTitle>
          <CardDescription>
            Biến động vượt ngưỡng mùa vụ đã qua cổng chất lượng dữ liệu và lịch
            nghỉ cửa hàng.
          </CardDescription>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {data?.pipeline_gate ? (
            <Badge variant={mapGateBadgeVariant(data.pipeline_gate.gate_status)}>
              {data.pipeline_gate.gate_label_vi}
            </Badge>
          ) : null}
          <Link
            href={anomaliesHref}
            data-testid="dashboard-d13-open-anomalies-link"
            className="inline-flex items-center gap-1 rounded text-xs font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>Chi tiết</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      </CardHeader>

      <CardContent className="flex flex-col gap-3">
        {status === "loading" && !data ? (
          <div className="space-y-2.5">
            <Skeleton className="h-12 w-full rounded-lg" />
            <Skeleton className="h-14 w-full rounded-lg" />
            <Skeleton className="h-14 w-full rounded-lg" />
          </div>
        ) : status === "error" ? (
          <div className="flex flex-col items-center justify-center gap-2.5 rounded-lg border border-danger-border bg-danger-bg/50 p-4 text-center">
            <AlertTriangle
              className="h-6 w-6 text-danger-text"
              aria-hidden="true"
            />
            <p className="text-xs font-medium text-danger-text">
              {errorMessage || "Không thể tải tóm tắt bất thường lúc này."}
            </p>
            <Button type="button" size="sm" variant="outline" onClick={onRetry}>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Thử lại</span>
            </Button>
          </div>
        ) : !data || data.items.length === 0 ? (
          <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-border bg-neutral px-4 py-6 text-center">
            <CheckCircle2
              className="h-7 w-7 text-success-text"
              strokeWidth={1.75}
              aria-hidden="true"
            />
            <p className="mt-2 text-xs font-semibold text-on-surface">
              Chưa ghi nhận biến động bất thường trong phạm vi lọc
            </p>
            <p className="mt-1 text-[11px] text-text-muted">
              Các chỉ số đang vận hành ổn định trong vùng kỳ vọng mùa vụ.
            </p>
          </div>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-subtle px-3 py-2 text-xs">
              <span className="text-text-secondary tabular-nums">
                Phát hiện:{" "}
                <strong className="text-on-surface">
                  {formatNumberVi(data.counts.total_events)} sự kiện
                </strong>{" "}
                · Ưu tiên cao:{" "}
                <strong className="text-danger-text">
                  {formatNumberVi(data.counts.high_severity_count)}
                </strong>{" "}
                · Chờ xác nhận:{" "}
                <strong className="text-warning-text">
                  {formatNumberVi(data.counts.unreviewed_count)}
                </strong>
              </span>
              <div className="flex flex-wrap items-center gap-3">
                {canViewAlerts ? (
                  <Link
                    href="/decisions?tab=inbox&source_domain=ANOMALY"
                    data-testid="dashboard-d13-alerts-inbox-link"
                    className="text-[11px] font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                  >
                    Hộp thư cảnh báo →
                  </Link>
                ) : null}
                {canViewDecisions ? (
                  <Link
                    href={decisionsHref}
                    className="text-[11px] font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                  >
                    Hỗ trợ quyết định →
                  </Link>
                ) : null}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-2 @2xl:grid-cols-3">
              {data.items.slice(0, 3).map((item) => {
                const eventHref = `${anomaliesHref}${anomaliesHref.includes("?") ? "&" : "?"}event_id=${encodeURIComponent(item.event_id)}`;
                return (
                  <Link
                    key={item.event_id}
                    href={eventHref}
                    className="group flex flex-col justify-between rounded-xl border border-border bg-surface p-3 transition-colors hover:border-primary/50 hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <div className="space-y-1.5">
                      <div className="flex flex-wrap items-center justify-between gap-1.5">
                        <Badge variant={mapSeverityBadgeVariant(item.severity)}>
                          {item.severity_label_vi}
                        </Badge>
                        <span className="text-[11px] text-text-muted tabular-nums">
                          {formatDateVi(item.peak_date)}
                        </span>
                      </div>
                      <p className="line-clamp-2 text-xs font-semibold text-on-surface group-hover:text-primary">
                        {item.headline_vi}
                      </p>
                    </div>

                    <div className="mt-2 flex items-center justify-between gap-2 border-t border-border/70 pt-2 text-[11px]">
                      <span
                        className={cn(
                          "font-semibold tabular-nums",
                          item.direction === "SPIKE"
                            ? "text-primary"
                            : item.direction === "DROP"
                              ? "text-danger-text"
                              : "text-warning-text",
                        )}
                      >
                        {formatSignedAnomalyDeltaVi(
                          item.impact_delta,
                          item.unit_code,
                          item.impact_pct,
                        )}
                      </span>
                      <span className="text-text-muted">
                        {item.feedback
                          ? item.feedback.verdict_label_vi
                          : "Gợi ý kiểm tra"}
                      </span>
                    </div>
                  </Link>
                );
              })}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}

export interface ExecutiveActionQueueCardProps {
  showPrioritySection: boolean;
  showAnomalySection: boolean;
  showForecastSection: boolean;
  decisionsStatus: WidgetStatus;
  decisionsData: RecommendationsOverviewResponse | null;
  decisionsError: string;
  onRetryDecisions: () => void;
  tasksData?: OperationalTaskListResponse | null;
  decisionOverview?: DecisionOverviewSummaryResponse | null;
  replenishmentOverview?: ReplenishmentOverviewSummaryResponse | null;
  anomaliesStatus: WidgetStatus;
  anomaliesData: AnomalyOverviewResponse | null;
  anomaliesError: string;
  anomaliesHref: string;
  onRetryAnomalies: () => void;
  forecastStatus: WidgetStatus;
  forecastStatusData: ForecastStatusResponse | null;
  forecastData: ForecastResponse | null;
  scopedForecast?: ScopedForecastResponse | null;
  forecastMonitoring?: ForecastMonitoringResponse | null;
  selectedHorizon: ForecastHorizon;
  onHorizonChange: (horizon: ForecastHorizon) => void;
  selectedCategory?: string;
  selectedProductLabel?: string;
  selectedLocationLabel?: string;
  isCategoryFiltered: boolean;
  isUnsupportedSubFilter?: boolean;
  unsupportedReasonVi?: string;
  forecastingHref: string;
  forecastError: string;
  onRetryForecast: () => void;
  canViewAlerts?: boolean;
  canManageAlerts?: boolean;
  canViewDecisions?: boolean;
  canViewInventory?: boolean;
  suppressGlobalAlerts?: boolean;
  selectedLocationId?: string;
  scenariosHref?: string;
}

interface UnifiedActionEntry {
  key: string;
  urgencyRank: number;
  title: string;
  subtitle: string;
  badgeText: string;
  badgeVariant:
    | "danger"
    | "warning"
    | "teal"
    | "success"
    | "default"
    | "neutral";
  primaryHref: string;
  taskTitle?: string;
  allowScenarioAction?: boolean;
}

export function ExecutiveActionQueueCard({
  showPrioritySection,
  showAnomalySection,
  showForecastSection,
  decisionsStatus,
  decisionsData,
  decisionsError,
  onRetryDecisions,
  tasksData = null,
  decisionOverview = null,
  replenishmentOverview = null,
  anomaliesStatus,
  anomaliesData,
  anomaliesError,
  anomaliesHref,
  onRetryAnomalies,
  forecastStatus,
  forecastStatusData,
  forecastData,
  scopedForecast = null,
  forecastMonitoring = null,
  selectedHorizon,
  onHorizonChange,
  selectedCategory = "",
  selectedProductLabel = "",
  selectedLocationLabel = "",
  isCategoryFiltered,
  isUnsupportedSubFilter = false,
  unsupportedReasonVi,
  forecastingHref,
  forecastError,
  onRetryForecast,
  canViewAlerts = false,
  canManageAlerts = false,
  canViewDecisions = true,
  canViewInventory = false,
  suppressGlobalAlerts = false,
  selectedLocationId = "",
  scenariosHref,
}: ExecutiveActionQueueCardProps) {
  const isClient = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );

  // Build unified prioritized action queue (no duplicate noise)
  const queueEntries: UnifiedActionEntry[] = [];

  if (showPrioritySection) {
    const activeTasks = tasksData
      ? selectActiveDashboardTasks(tasksData.items, 2)
      : [];
    for (const task of activeTasks) {
      queueEntries.push({
        key: `task-${task.task_id}`,
        urgencyRank: task.is_overdue ? 0 : 1,
        title: task.title,
        subtitle: `Phụ trách: ${task.assignee_display_name ?? "Chưa phân công"}${task.location_name ? ` · ${task.location_name}` : ""}${task.due_date ? ` · Hạn ${formatDateVi(task.due_date)}` : ""}`,
        badgeText: task.is_overdue ? "Quá hạn" : task.priority_label_vi,
        badgeVariant: task.is_overdue
          ? "danger"
          : mapTaskPriorityBadgeVariant(task.priority),
        primaryHref: `/decisions?tab=inbox&subtab=tasks&task_id=${encodeURIComponent(task.task_id)}`,
      });
    }

    if (canViewDecisions && decisionOverview) {
      for (const prop of decisionOverview.top_proposals.slice(0, 2)) {
        const tierMeta = getPriorityTierMeta(prop.priority_tier);
        queueEntries.push({
          key: `prop-${prop.proposal_id}`,
          urgencyRank: prop.status === "PENDING_APPROVAL" ? 1 : 2,
          title: prop.title,
          subtitle: `${getProposalStatusMeta(prop.status).label} · Phụ trách: ${prop.assignee_display_name ?? "Chưa phân công"}${prop.location_name ? ` · ${prop.location_name}` : ""}`,
          badgeText: tierMeta.label,
          badgeVariant: tierMeta.variant,
          primaryHref: `/decisions?tab=proposals&proposal_id=${encodeURIComponent(prop.proposal_id)}`,
        });
      }
    }

    if (canViewDecisions && canViewInventory && replenishmentOverview) {
      for (const cand of replenishmentOverview.top_candidates.slice(0, 2)) {
        const prioMeta = getReplenishmentPriorityMeta(cand.priority_tier);
        const qtyParts: string[] = [];
        if ((cand.recommended_transfer_base_qty ?? 0) > 0) {
          qtyParts.push(
            `Chuyển ${formatNumberVi(cand.recommended_transfer_base_qty ?? 0)} ${cand.base_unit}`,
          );
        }
        if ((cand.recommended_buy_purchase_qty ?? 0) > 0) {
          qtyParts.push(
            `Mua ${formatNumberVi(cand.recommended_buy_purchase_qty ?? 0)} ${cand.purchase_unit || cand.base_unit}`,
          );
        }
        queueEntries.push({
          key: `repl-${cand.destination_location_id}-${cand.external_product_id}`,
          urgencyRank: cand.priority_tier === "P1_CRITICAL" ? 1 : 2,
          title: `${cand.product_name} · ${cand.destination_location_name}`,
          subtitle: qtyParts.join(" · ") || getEligibilityMeta(cand.eligibility_status).label,
          badgeText: prioMeta.label,
          badgeVariant: prioMeta.variant,
          primaryHref: `/replenishment?location_id=${encodeURIComponent(cand.destination_location_id)}`,
        });
      }
    }
  }

  if (showAnomalySection && anomaliesData) {
    for (const anom of anomaliesData.items.slice(0, 2)) {
      const eventHref = `${anomaliesHref}${anomaliesHref.includes("?") ? "&" : "?"}event_id=${encodeURIComponent(anom.event_id)}`;
      queueEntries.push({
        key: `anom-${anom.event_id}`,
        urgencyRank: anom.severity === "HIGH" ? 2 : 3,
        title: anom.headline_vi,
        subtitle: `${formatDateVi(anom.peak_date)} · ${formatSignedAnomalyDeltaVi(anom.impact_delta, anom.unit_code, anom.impact_pct)}`,
        badgeText: anom.severity_label_vi,
        badgeVariant: mapSeverityBadgeVariant(anom.severity),
        primaryHref: eventHref,
      });
    }
  }

  if (showPrioritySection && decisionsData) {
    const recItems = selectTopPriorityRecommendations(decisionsData, 3, {
      includeInventoryAlerts: canViewInventory && !suppressGlobalAlerts,
      suppressAll: suppressGlobalAlerts,
    });
    for (const item of recItems) {
      queueEntries.push({
        key: `rec-${item.id}`,
        urgencyRank: item.priorityLabel === "Ưu tiên cao" ? 2 : 4,
        title: item.title,
        subtitle: item.subtitle,
        badgeText: item.priorityLabel,
        badgeVariant: item.badgeVariant,
        primaryHref: item.href,
        taskTitle: item.title,
        allowScenarioAction: true,
      });
    }
  }

  queueEntries.sort((a, b) => a.urgencyRank - b.urgencyRank);
  const topQueue = queueEntries.slice(0, 4);

  const openTaskCount = tasksData
    ? tasksData.total_open_count + tasksData.total_in_progress_count
    : 0;
  const pendingProposalsCount = decisionOverview?.pending_approval_count ?? 0;
  const highAnomalyCount = anomaliesData?.counts.high_severity_count ?? 0;
  const totalAnomalyCount = anomaliesData?.counts.total_events ?? 0;
  const actionableReplenishCount =
    canViewInventory && replenishmentOverview
      ? replenishmentOverview.actionable_candidates_count
      : 0;

  // Forecast signal computation (D12)
  const matchingScoped =
    scopedForecast !== null && scopedForecast.horizon === selectedHorizon
      ? scopedForecast
      : null;
  const useScoped = matchingScoped !== null && !isUnsupportedSubFilter;
  const scopedReady =
    useScoped &&
    matchingScoped.status === "READY" &&
    matchingScoped.predictions.length > 0 &&
    matchingScoped.total_predicted_value !== null;
  const legacyReady =
    !useScoped &&
    selectedHorizon === 7 &&
    !isCategoryFiltered &&
    !isUnsupportedSubFilter &&
    forecastStatusData !== null &&
    forecastStatusData.status !== "SOURCE_MISMATCH" &&
    forecastStatusData.model_status !== "NOT_TRAINED" &&
    forecastStatusData.data_readiness === "READY" &&
    forecastData !== null &&
    forecastData.predictions.length > 0;
  const isForecastAvailable = scopedReady || legacyReady;
  const effectiveHorizon = useScoped
    ? matchingScoped.horizon
    : selectedHorizon;
  const totalForecastRev = scopedReady
    ? (matchingScoped.total_predicted_value as number)
    : (forecastData?.total_forecast_revenue ?? 0);
  const forecastCurrency = scopedReady
    ? matchingScoped.currency
    : (forecastData?.currency ?? "VND");
  const confLevel = scopedReady
    ? (matchingScoped.predictions[0]?.confidence_level ?? null)
    : (forecastData?.predictions[0]?.confidence_level ?? null);
  const intervalCalibrated = scopedReady
    ? matchingScoped.interval_status === "CALIBRATED"
    : forecastData?.interval_status === "CALIBRATED";
  const forecastScopeText = selectedLocationLabel.trim()
    ? `Chi nhánh ${selectedLocationLabel.trim()}`
    : selectedProductLabel.trim()
      ? `Mặt hàng ${selectedProductLabel.trim()}`
      : selectedCategory.trim()
        ? `Danh mục ${selectedCategory.trim()}`
        : "Toàn hệ thống";
  const forecastRangeShort =
    scopedReady &&
    matchingScoped.forecast_start_date &&
    matchingScoped.forecast_end_date
      ? formatForecastDateRangeVi(
          matchingScoped.forecast_start_date,
          matchingScoped.forecast_end_date,
        )
      : legacyReady && forecastData
        ? formatForecastDateRangeVi(
            forecastData.forecast_start_date,
            forecastData.forecast_end_date,
          )
        : "";
  const forecastCutoffDate =
    scopedReady && matchingScoped.cutoff_date
      ? formatDateVi(matchingScoped.cutoff_date)
      : legacyReady && forecastData?.cutoff_date
        ? formatDateVi(forecastData.cutoff_date)
        : "";
  const forecastDateWindow =
    scopedReady &&
    matchingScoped.forecast_start_date &&
    matchingScoped.forecast_end_date
      ? `${formatDateVi(matchingScoped.forecast_start_date)} – ${formatDateVi(matchingScoped.forecast_end_date)}`
      : legacyReady && forecastData
        ? formatForecastWindowRange(forecastData)
        : "";
  const sparklineData = scopedReady
    ? matchingScoped.predictions.map((p) => ({
        date: p.date,
        value: p.predicted_value,
      }))
    : (forecastData?.predictions ?? []).map((p) => ({
        date: p.date,
        value: p.predicted_revenue,
      }));

  const isQueueLoading =
    topQueue.length === 0 &&
    ((showPrioritySection && decisionsStatus === "loading") ||
      (showAnomalySection && anomaliesStatus === "loading"));
  const queueError =
    topQueue.length === 0
      ? showPrioritySection && decisionsStatus === "error"
        ? decisionsError
        : showAnomalySection && anomaliesStatus === "error"
          ? anomaliesError
          : ""
      : "";

  return (
    <Card data-testid="dashboard-d10-priority-card">
      <CardHeader className="flex flex-col gap-2 pb-2.5">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <CardTitle className="flex items-center gap-2 text-base">
              <Lightbulb className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
              <span>Việc cần xử lý &amp; Tín hiệu dự báo</span>
            </CardTitle>
            <CardDescription className="text-xs">
              Hàng đợi hành động theo mức độ ưu tiên và dự báo theo dữ liệu đã chốt
            </CardDescription>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-2.5">
            {canViewAlerts ? (
              <Link
                href={
                  selectedLocationId
                    ? `/decisions?tab=inbox&subtab=tasks&location_id=${encodeURIComponent(selectedLocationId)}`
                    : "/decisions?tab=inbox&subtab=tasks"
                }
                data-testid="dashboard-d10-tasks-link"
                className="inline-flex items-center gap-1 rounded text-xs font-medium text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <span>Giao việc</span>
              </Link>
            ) : null}
            {canViewDecisions ? (
              <Link
                href="/decisions"
                className="inline-flex items-center gap-1 rounded text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <span>Quyết định</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            ) : null}
          </div>
        </div>

        {/* Live Action Signal Strip */}
        {showPrioritySection || showAnomalySection ? (
          <div className="flex flex-wrap items-center gap-1.5 text-[11px] tabular-nums">
            {openTaskCount > 0 ? (
              <Link
                href="/decisions?tab=inbox&subtab=tasks"
                className="inline-flex items-center gap-1 rounded-md border border-border bg-neutral px-2 py-0.5 font-medium text-on-surface hover:border-primary/40 hover:text-primary"
              >
                <span>Việc mở:</span>
                <strong>{formatNumberVi(openTaskCount)}</strong>
              </Link>
            ) : null}
            {pendingProposalsCount > 0 ? (
              <Link
                href="/decisions?tab=proposals"
                className="inline-flex items-center gap-1 rounded-md border border-border bg-neutral px-2 py-0.5 font-medium text-on-surface hover:border-primary/40 hover:text-primary"
              >
                <span>Chờ duyệt:</span>
                <strong>{formatNumberVi(pendingProposalsCount)}</strong>
              </Link>
            ) : null}
            {actionableReplenishCount > 0 ? (
              <Link
                href={
                  selectedLocationId
                    ? `/replenishment?location_id=${encodeURIComponent(selectedLocationId)}`
                    : "/replenishment"
                }
                data-testid="dashboard-d10-replenishment-link"
                className="inline-flex items-center gap-1 rounded-md border border-border bg-neutral px-2 py-0.5 font-medium text-on-surface hover:border-primary/40 hover:text-primary"
              >
                <span>Bổ sung hàng:</span>
                <strong className="text-primary">
                  {formatNumberVi(actionableReplenishCount)}
                </strong>
              </Link>
            ) : null}
            {showAnomalySection && totalAnomalyCount > 0 ? (
              <Link
                href={anomaliesHref}
                data-testid="dashboard-d13-open-anomalies-link"
                className="inline-flex items-center gap-1 rounded-md border border-border bg-neutral px-2 py-0.5 font-medium text-on-surface hover:border-primary/40 hover:text-primary"
              >
                <span>Bất thường:</span>
                <strong>{formatNumberVi(totalAnomalyCount)}</strong>
                {highAnomalyCount > 0 ? (
                  <span className="font-semibold text-danger-text">
                    ({formatNumberVi(highAnomalyCount)} cao)
                  </span>
                ) : null}
              </Link>
            ) : null}
          </div>
        ) : null}
      </CardHeader>

      <CardContent className="space-y-3">
        {/* Section A: Unified Action Queue */}
        {showPrioritySection || showAnomalySection ? (
          isQueueLoading ? (
            <div className="space-y-2" aria-label="Đang tải danh sách việc cần xử lý">
              <Skeleton className="h-14 w-full rounded-lg" />
              <Skeleton className="h-14 w-full rounded-lg" />
              <Skeleton className="h-14 w-full rounded-lg" />
            </div>
          ) : queueError ? (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-danger-border bg-danger-bg/60 p-3 text-xs text-danger-text"
            >
              <span className="font-medium">{queueError}</span>
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  onRetryDecisions();
                  onRetryAnomalies();
                }}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          ) : topQueue.length === 0 ? (
            <div className="flex items-center gap-2.5 rounded-lg border border-dashed border-border bg-neutral px-3.5 py-3 text-xs">
              <CheckCircle2
                className="h-5 w-5 shrink-0 text-secondary"
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <div>
                <p className="font-semibold text-on-surface">
                  Chưa có công việc mở hoặc cảnh báo ưu tiên cao
                </p>
                <p className="text-[11px] text-text-muted">
                  Các chỉ số kiểm tra trong phạm vi hiện tại đang ổn định.
                </p>
              </div>
            </div>
          ) : (
            <div className="space-y-2">
              {topQueue.map((entry) => (
                <div
                  key={entry.key}
                  className="rounded-lg border border-border bg-neutral/45 px-3 py-2.5 transition-colors duration-150 hover:bg-neutral"
                >
                  <div className="flex items-start justify-between gap-2">
                    <Link
                      href={entry.primaryHref}
                      className="line-clamp-1 text-xs font-semibold text-on-surface hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                    >
                      {entry.title}
                    </Link>
                    <Badge variant={entry.badgeVariant} className="shrink-0">
                      {entry.badgeText}
                    </Badge>
                  </div>
                  <p className="mt-0.5 line-clamp-1 text-[11.5px] text-text-secondary">
                    {entry.subtitle}
                  </p>
                  {(entry.allowScenarioAction && scenariosHref) ||
                  (entry.taskTitle && canManageAlerts) ? (
                    <div className="mt-1.5 flex flex-wrap items-center justify-end gap-3 border-t border-border/60 pt-1">
                      {entry.allowScenarioAction && scenariosHref ? (
                        <Link
                          href={scenariosHref}
                          data-testid="priority-rec-try-scenario-link"
                          className="text-[11px] font-semibold text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                        >
                          Thử phương án →
                        </Link>
                      ) : null}
                      {entry.taskTitle && canManageAlerts ? (
                        <Link
                          href={buildCreateTaskHref({
                            title: `Xử lý: ${entry.taskTitle}`,
                            sourcePath: entry.primaryHref,
                            sourceModule: "DECISIONS",
                            locationId: selectedLocationId || undefined,
                          })}
                          className="text-[11px] font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                        >
                          Giao việc xử lý →
                        </Link>
                      ) : null}
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          )
        ) : null}

        {/* Section B: Compact Integrated Forecast Signal (D12) */}
        {showForecastSection ? (
          <div
            data-testid="dashboard-d12-inline-signal"
            className={cn(
              "space-y-2 rounded-xl border border-border bg-surface-subtle/55 p-3",
              (showPrioritySection || showAnomalySection) && "mt-1",
            )}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5">
                <TrendingUp
                  className="h-3.5 w-3.5 shrink-0 text-secondary"
                  aria-hidden="true"
                />
                <span className="text-xs font-semibold text-on-surface">
                  {forecastRangeShort
                    ? `Dự báo cho ${forecastRangeShort}`
                    : `Dự báo ${effectiveHorizon} ngày sau mốc chốt`}
                </span>
              </div>

              <div className="flex items-center gap-2">
                <div
                  role="group"
                  aria-label="Chọn kỳ hạn dự báo"
                  className="inline-flex shrink-0 items-center rounded-lg border border-border bg-surface p-0.5"
                >
                  {([7, 14, 30] as const).map((hz) => (
                    <button
                      key={hz}
                      type="button"
                      data-testid={`dashboard-d12-horizon-${hz}`}
                      aria-pressed={selectedHorizon === hz}
                      onClick={() => onHorizonChange(hz)}
                      className={cn(
                        "cursor-pointer rounded-md px-1.5 py-0.5 text-[10.5px] font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                        selectedHorizon === hz
                          ? "bg-primary text-white shadow-xs"
                          : "text-text-secondary hover:text-on-surface",
                      )}
                    >
                      {hz}N
                    </button>
                  ))}
                </div>

                <Link
                  href={forecastingHref}
                  data-testid="dashboard-d12-detail-link"
                  className="inline-flex items-center gap-0.5 rounded text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <span>Chi tiết</span>
                  <ArrowRight className="h-3 w-3" aria-hidden="true" />
                </Link>
              </div>
            </div>

            {forecastStatus === "loading" ? (
              <Skeleton className="h-12 w-full rounded-lg" />
            ) : forecastStatus === "error" ? (
              <div className="flex items-center justify-between gap-2 text-xs text-danger-text">
                <span>{forecastError || "Không thể tải tín hiệu dự báo."}</span>
                <Button variant="outline" size="sm" onClick={onRetryForecast}>
                  Thử lại
                </Button>
              </div>
            ) : !isForecastAvailable ? (
              <p className="text-[11.5px] leading-relaxed text-text-secondary">
                {isUnsupportedSubFilter
                  ? (unsupportedReasonVi ??
                    "Dự báo áp dụng theo ngày cho một phạm vi độc lập.")
                  : matchingScoped?.status === "INSUFFICIENT_DATA"
                    ? sanitizeBusinessNote(matchingScoped.readiness_message_vi)
                    : "Chưa có bản dự báo sẵn sàng cho phạm vi đang chọn."}
              </p>
            ) : (
              <div className="grid grid-cols-12 items-center gap-2">
                <div className="col-span-7 min-w-0 space-y-0.5">
                  <p className="truncate text-base font-bold text-on-surface tabular-nums">
                    {formatCurrency(totalForecastRev, forecastCurrency)}
                  </p>
                  <p className="truncate text-[11px] text-text-muted tabular-nums">
                    {forecastScopeText}
                    {forecastCutoffDate
                      ? ` · Chốt ${forecastCutoffDate}`
                      : forecastDateWindow
                        ? ` · ${forecastDateWindow}`
                        : ""}
                  </p>
                  <div className="flex flex-wrap items-center gap-1 pt-0.5">
                    {forecastMonitoring ? (
                      <Badge
                        variant={
                          mapDashboardMonitoringHealthBadge(
                            forecastMonitoring.health_status,
                          ).badgeVariant
                        }
                        data-testid="dashboard-d12-health-badge"
                      >
                        {
                          mapDashboardMonitoringHealthBadge(
                            forecastMonitoring.health_status,
                          ).label
                        }
                      </Badge>
                    ) : null}
                    {intervalCalibrated && confLevel ? (
                      <Badge variant="default">
                        Khoảng {Math.round(confLevel * 100)}%
                      </Badge>
                    ) : null}
                  </div>
                </div>

                <div className="col-span-5 h-[52px] w-full">
                  {isClient && sparklineData.length > 0 ? (
                    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                      <AreaChart
                        data={sparklineData}
                        margin={{ top: 2, right: 2, left: 2, bottom: 2 }}
                      >
                        <defs>
                          <linearGradient
                            id="execActionForecastSpark"
                            x1="0"
                            y1="0"
                            x2="0"
                            y2="1"
                          >
                            <stop
                              offset="5%"
                              stopColor="#0F766E"
                              stopOpacity={0.26}
                            />
                            <stop
                              offset="95%"
                              stopColor="#0F766E"
                              stopOpacity={0.02}
                            />
                          </linearGradient>
                        </defs>
                        <Area
                          type="monotone"
                          dataKey="value"
                          stroke="#0F766E"
                          strokeWidth={2}
                          fill="url(#execActionForecastSpark)"
                          isAnimationActive={false}
                        />
                      </AreaChart>
                    </ResponsiveContainer>
                  ) : null}
                </div>
              </div>
            )}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
