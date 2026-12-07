"use client";

import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  GitCompareArrows,
  Info,
  Layers,
  RefreshCw,
  Target,
} from "lucide-react";
import { getOutcomeVerdictMeta } from "@/components/decisions/decision-helpers";
import type { WidgetStatus } from "@/components/dashboard/dashboard-side-widgets";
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
  formatNumberVi,
} from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import {
  type BusinessTargetListResponse,
  type DeepAnalyticsResponse,
  getPacingBadgeVariant,
} from "@/types/analytics-deep";
import type { DecisionOverviewSummaryResponse } from "@/types/decisions-governance";
import type { MetricCompareMode } from "@/types/metrics";

function formatPctVi(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return `${value.toLocaleString("vi-VN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })}%`;
}

function formatSignedCurrencyVi(
  value: number | null | undefined,
  currency: string,
): string {
  const safeVal = value ?? 0;
  if (safeVal > 0) {
    return `+${formatCurrency(safeVal, currency)}`;
  }
  if (safeVal < 0) {
    return `-${formatCurrency(Math.abs(safeVal), currency)}`;
  }
  return formatCurrency(0, currency);
}

export interface TargetProgressCardProps {
  status: WidgetStatus;
  data: BusinessTargetListResponse | null;
  decisionOverview?: DecisionOverviewSummaryResponse | null;
  canViewDecisions?: boolean;
  errorMessage?: string;
  onRetry: () => void;
  targetsHref?: string;
  scenariosHref?: string;
  canManageTargets?: boolean;
}

export function TargetProgressCard({
  status,
  data,
  decisionOverview = null,
  canViewDecisions = false,
  errorMessage,
  onRetry,
  targetsHref = "/analytics?tab=targets",
  scenariosHref,
  canManageTargets = false,
}: TargetProgressCardProps) {
  if (status === "loading") {
    return (
      <Card data-testid="dashboard-d20-targets-card">
        <CardHeader>
          <Skeleton className="h-5 w-48" />
          <Skeleton className="h-4 w-64" />
        </CardHeader>
        <CardContent className="space-y-3">
          <Skeleton className="h-20 w-full rounded-lg" />
          <Skeleton className="h-16 w-full rounded-lg" />
        </CardContent>
      </Card>
    );
  }

  if (status === "error") {
    return (
      <Card
        className="border-danger-border bg-danger-bg/40"
        data-testid="dashboard-d20-targets-card"
      >
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Target className="h-4 w-4 text-primary" aria-hidden="true" />
            <span>Tiến độ mục tiêu doanh thu</span>
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-2 text-xs text-danger-text">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              {errorMessage || "Không thể tải tiến độ mục tiêu kinh doanh lúc này."}
            </span>
          </div>
          <Button type="button" size="sm" variant="outline" onClick={onRetry}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Thử lại</span>
          </Button>
        </CardContent>
      </Card>
    );
  }

  const currency = data?.currency ?? "VND";
  const activeTargets = (data?.items ?? []).slice(0, 3);

  return (
    <Card data-testid="dashboard-d20-targets-card">
      <CardHeader className="flex flex-wrap items-start justify-between gap-2 pb-3">
        <div className="min-w-0">
          <CardTitle className="flex items-center gap-2 text-base">
            <Target className="h-4 w-4 text-primary" aria-hidden="true" />
            <span>Tiến độ mục tiêu doanh thu</span>
          </CardTitle>
          <CardDescription>
            Đối chiếu doanh thu thực đạt với chỉ tiêu và nhịp độ thời gian kỳ
          </CardDescription>
        </div>
        <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2.5">
          {scenariosHref ? (
            <Link
              href={scenariosHref}
              data-testid="dashboard-targets-scenario-link"
              className="inline-flex items-center gap-1 rounded text-xs font-medium text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span>Thử phương án</span>
            </Link>
          ) : null}
          <Link
            href={targetsHref}
            className="inline-flex shrink-0 items-center gap-1 rounded text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>{canManageTargets ? "Thiết lập chỉ tiêu" : "Xem mục tiêu"}</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      </CardHeader>

      <CardContent className="space-y-3">
        {activeTargets.length === 0 ? (
          <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border bg-neutral px-4 py-7 text-center">
            <Target
              className="h-7 w-7 text-text-muted"
              strokeWidth={1.6}
              aria-hidden="true"
            />
            <p className="mt-2 text-sm font-medium text-on-surface">
              Chưa thiết lập chỉ tiêu doanh thu
            </p>
            <p className="mt-1 max-w-sm text-xs text-text-secondary">
              Chưa có mục tiêu doanh thu đang hoạt động trong kỳ lọc hiện tại.
            </p>
            <Link
              href={targetsHref}
              className="mt-3 inline-flex items-center gap-1 rounded-lg border border-border bg-surface px-3 py-1.5 text-xs font-medium text-primary hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span>
                {canManageTargets ? "Tạo mục tiêu đầu tiên" : "Mở trang mục tiêu"}
              </span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        ) : (
          <div className="space-y-2.5">
            {activeTargets.map((t) => {
              const barPct = Math.min(100, Math.max(0, t.attainment_pct));
              return (
                <div
                  key={t.target_id}
                  data-testid={`dashboard-target-item-${t.target_id}`}
                  className="rounded-xl border border-border bg-neutral/60 p-3"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-on-surface">
                        {t.title}
                      </p>
                      <p className="mt-0.5 text-xs text-text-secondary">
                        {formatDateVi(t.period_start)} – {formatDateVi(t.period_end)}
                        {" · "}
                        {t.location_name}
                        {t.category ? ` · ${t.category}` : ""}
                      </p>
                    </div>
                    <Badge
                      variant={getPacingBadgeVariant(t.pacing_status)}
                      className="max-w-full whitespace-normal"
                    >
                      {t.pacing_label_vi}
                    </Badge>
                  </div>

                  {t.pacing_status === "UNMAPPED_LOCATION" ? (
                    <p className="mt-2 text-xs text-warning-text">
                      Chi nhánh này chưa được gắn kênh bán nên chưa cộng tự động doanh thu thực tế.
                    </p>
                  ) : (
                    <>
                      <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-surface-subtle">
                        <div
                          className={cn(
                            "h-full rounded-full transition-all",
                            t.pacing_status === "ACHIEVED" ||
                              t.pacing_status === "ON_TRACK"
                              ? "bg-success-text"
                              : t.pacing_status === "SLIGHTLY_BEHIND"
                                ? "bg-warning-text"
                                : "bg-danger-text",
                          )}
                          style={{ width: `${barPct.toFixed(1)}%` }}
                        />
                      </div>
                      <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-xs tabular-nums">
                        <span className="text-text-secondary">
                          Thực đạt:{" "}
                          <strong className="text-on-surface">
                            {formatCurrency(t.achieved_revenue_vnd, currency)}
                          </strong>{" "}
                          / {formatCurrency(t.target_revenue_vnd, currency)}
                        </span>
                        <span className="font-semibold text-primary">
                          {formatPctVi(t.attainment_pct)} chỉ tiêu
                        </span>
                      </div>
                    </>
                  )}
                </div>
              );
            })}
          </div>
        )}

        {canViewDecisions && decisionOverview ? (
          <div
            data-testid="dashboard-d20-decision-linkage"
            className="mt-3 rounded-xl border border-border bg-neutral/60 p-3 text-xs"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-on-surface">
                Quyết định đã duyệt &amp; Kết quả theo dõi
              </span>
              <Link
                href={
                  decisionOverview.latest_outcome_proposal_id
                    ? `/decisions?tab=outcomes&proposal_id=${encodeURIComponent(decisionOverview.latest_outcome_proposal_id)}`
                    : "/decisions?tab=proposals"
                }
                className="inline-flex items-center gap-1 font-semibold text-primary hover:underline"
              >
                <span>Mở theo dõi quyết định</span>
                <ArrowRight className="h-3 w-3" aria-hidden="true" />
              </Link>
            </div>
            <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-text-secondary tabular-nums">
              <span>
                Đã duyệt:{" "}
                <strong className="text-on-surface">
                  {formatNumberVi(decisionOverview.approved_count)}
                </strong>
              </span>
              <span>
                Đã đánh giá trước–sau:{" "}
                <strong className="text-on-surface">
                  {formatNumberVi(decisionOverview.outcomes_recorded_count)}
                </strong>
              </span>
            </div>
            {decisionOverview.latest_outcome_proposal_title &&
            decisionOverview.latest_outcome_verdict ? (
              <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-2">
                <span className="truncate font-medium text-on-surface">
                  {decisionOverview.latest_outcome_proposal_title}
                </span>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge
                    variant={
                      getOutcomeVerdictMeta(
                        decisionOverview.latest_outcome_verdict,
                      ).variant
                    }
                  >
                    {
                      getOutcomeVerdictMeta(
                        decisionOverview.latest_outcome_verdict,
                      ).label
                    }
                  </Badge>
                  {decisionOverview.latest_outcome_at ? (
                    <span className="text-[11px] text-text-muted tabular-nums">
                      {formatDateTimeVi(decisionOverview.latest_outcome_at)}
                    </span>
                  ) : null}
                </div>
              </div>
            ) : (
              <p className="mt-1.5 text-[11px] text-text-muted">
                Chưa có kết quả theo dõi trước–sau nào được ghi nhận cho kỳ này.
              </p>
            )}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}

export interface VarianceDriversCardProps {
  status: WidgetStatus;
  data: DeepAnalyticsResponse | null;
  compareMode: MetricCompareMode;
  errorMessage?: string;
  onRetry: () => void;
  onEnableComparison?: () => void;
  decompositionHref?: string;
  abcHref?: string;
  reportsHref?: string;
  scenariosHref?: string;
}

export function VarianceDriversCard({
  status,
  data,
  compareMode,
  errorMessage,
  onRetry,
  onEnableComparison,
  decompositionHref = "/analytics?tab=decomposition",
  abcHref = "/analytics?tab=abc_xyz",
  reportsHref = "/reports?report_type=variance_comparison&compare_mode=previous_period",
  scenariosHref,
}: VarianceDriversCardProps) {
  if (status === "loading") {
    return (
      <Card data-testid="dashboard-variance-drivers-card">
        <CardHeader>
          <Skeleton className="h-5 w-52" />
          <Skeleton className="h-4 w-64" />
        </CardHeader>
        <CardContent className="space-y-3">
          <Skeleton className="h-20 w-full rounded-lg" />
          <Skeleton className="h-16 w-full rounded-lg" />
        </CardContent>
      </Card>
    );
  }

  if (status === "error") {
    return (
      <Card
        className="border-danger-border bg-danger-bg/40"
        data-testid="dashboard-variance-drivers-card"
      >
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <GitCompareArrows className="h-4 w-4 text-primary" aria-hidden="true" />
            <span>Giải thích biến động & Cấu trúc doanh thu</span>
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-2 text-xs text-danger-text">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              {errorMessage || "Không thể tải phân rã đóng góp doanh thu lúc này."}
            </span>
          </div>
          <Button type="button" size="sm" variant="outline" onClick={onRetry}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Thử lại</span>
          </Button>
        </CardContent>
      </Card>
    );
  }

  const currency = data?.currency ?? "VND";
  const vd = data?.variance_decomposition ?? null;
  const isCompareActive =
    compareMode !== "none" &&
    vd !== null &&
    (vd.status === "COMPUTED" || vd.status === "PARTIAL_COMPARISON_WARNING");

  const topGainDriver = vd?.top_positive_drivers[0] ?? null;
  const topDropDriver = vd?.top_negative_drivers[0] ?? null;

  return (
    <Card data-testid="dashboard-variance-drivers-card">
      <CardHeader className="flex flex-wrap items-start justify-between gap-2 pb-3">
        <div className="min-w-0">
          <CardTitle className="flex items-center gap-2 text-base">
            {isCompareActive ? (
              <GitCompareArrows className="h-4 w-4 text-primary" aria-hidden="true" />
            ) : (
              <Layers className="h-4 w-4 text-primary" aria-hidden="true" />
            )}
            <span>
              {isCompareActive
                ? "Giải thích chênh lệch doanh thu"
                : "Cấu trúc đóng góp Pareto & Chênh lệch"}
            </span>
          </CardTitle>
          <CardDescription>
            {isCompareActive
              ? "Phân rã số học theo sản lượng, đơn giá bán và danh mục mặt hàng"
              : "Tập trung doanh thu nhóm chủ lực và lối tắt sang cầu nối biến động"}
          </CardDescription>
        </div>

        <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2.5">
          {scenariosHref ? (
            <Link
              href={scenariosHref}
              data-testid="dashboard-variance-scenario-link"
              className="inline-flex items-center gap-1 rounded text-xs font-medium text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span>Thử phương án</span>
            </Link>
          ) : null}
          <Link
            href={reportsHref}
            data-testid="dashboard-variance-report-link"
            className="inline-flex items-center gap-1 rounded text-xs font-medium text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>Báo cáo biến động</span>
          </Link>
          <Link
            href={isCompareActive ? decompositionHref : abcHref}
            className="inline-flex items-center gap-1 rounded text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>{isCompareActive ? "Cầu nối chi tiết" : "Xem nhóm ABC/XYZ"}</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      </CardHeader>

      <CardContent className="space-y-3">
        {isCompareActive && vd ? (
          <>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <div className="rounded-lg border border-border bg-neutral p-2.5">
                <p className="text-[11px] font-medium text-text-secondary">
                  Do sản lượng
                </p>
                <p
                  className={cn(
                    "mt-0.5 text-xs font-semibold tabular-nums",
                    (vd.volume_effect_vnd ?? 0) > 0
                      ? "text-success-text"
                      : (vd.volume_effect_vnd ?? 0) < 0
                        ? "text-danger-text"
                        : "text-on-surface",
                  )}
                >
                  {formatSignedCurrencyVi(vd.volume_effect_vnd, currency)}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-neutral p-2.5">
                <p className="text-[11px] font-medium text-text-secondary">
                  Do đơn giá bán
                </p>
                <p
                  className={cn(
                    "mt-0.5 text-xs font-semibold tabular-nums",
                    (vd.price_effect_vnd ?? 0) > 0
                      ? "text-success-text"
                      : (vd.price_effect_vnd ?? 0) < 0
                        ? "text-danger-text"
                        : "text-on-surface",
                  )}
                >
                  {formatSignedCurrencyVi(vd.price_effect_vnd, currency)}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-neutral p-2.5">
                <p className="text-[11px] font-medium text-text-secondary">
                  Mặt hàng mới
                </p>
                <p className="mt-0.5 text-xs font-semibold text-success-text tabular-nums">
                  {formatSignedCurrencyVi(vd.new_items_effect_vnd, currency)}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-neutral p-2.5">
                <p className="text-[11px] font-medium text-text-secondary">
                  Ngừng phát sinh
                </p>
                <p className="mt-0.5 text-xs font-semibold text-danger-text tabular-nums">
                  {formatSignedCurrencyVi(vd.dropped_items_effect_vnd, currency)}
                </p>
              </div>
            </div>

            {topGainDriver || topDropDriver ? (
              <div className="space-y-1.5 rounded-lg border border-border bg-surface px-3 py-2 text-xs">
                {topGainDriver ? (
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-text-secondary">
                      Đóng góp tăng lớn nhất:{" "}
                      <strong className="text-on-surface">
                        {topGainDriver.display_name}
                      </strong>
                    </span>
                    <span className="font-semibold text-success-text tabular-nums">
                      {formatSignedCurrencyVi(
                        topGainDriver.delta_revenue_vnd,
                        currency,
                      )}
                    </span>
                  </div>
                ) : null}
                {topDropDriver ? (
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-text-secondary">
                      Kéo giảm lớn nhất:{" "}
                      <strong className="text-on-surface">
                        {topDropDriver.display_name}
                      </strong>
                    </span>
                    <span className="font-semibold text-danger-text tabular-nums">
                      {formatSignedCurrencyVi(
                        topDropDriver.delta_revenue_vnd,
                        currency,
                      )}
                    </span>
                  </div>
                ) : null}
              </div>
            ) : null}

            <p className="flex items-start gap-1.5 text-[11px] text-text-muted">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
              <span>
                Cầu nối kế toán số học giữa hai kỳ (khớp tổng chênh lệch{" "}
                {formatSignedCurrencyVi(vd.total_delta_vnd, currency)}), không suy diễn quan hệ nhân quả.
              </span>
            </p>
          </>
        ) : data ? (
          <div className="space-y-3">
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <div className="rounded-xl border border-border bg-neutral/60 p-3">
                <p className="text-xs font-medium text-text-secondary">
                  Nhóm A chủ lực (≤ 80% tích lũy)
                </p>
                <p className="mt-1 text-base font-bold text-on-surface tabular-nums">
                  {formatNumberVi(data.pareto_abc_xyz.class_a_count)} mặt hàng ·{" "}
                  <span className="text-primary">
                    {formatPctVi(data.pareto_abc_xyz.class_a_revenue_share_pct)}
                  </span>
                </p>
                <p className="mt-0.5 text-[11px] text-text-muted">
                  Trên tổng{" "}
                  {formatNumberVi(data.pareto_abc_xyz.total_products_in_scope)} mặt
                  hàng được đánh giá
                </p>
              </div>

              <div className="rounded-xl border border-border bg-neutral/60 p-3">
                <p className="text-xs font-medium text-text-secondary">
                  Bán chậm / chưa phát sinh
                </p>
                <p className="mt-1 text-base font-bold text-on-surface tabular-nums">
                  {formatNumberVi(data.pareto_abc_xyz.slow_moving_review_count)} mặt
                  hàng
                </p>
                <p className="mt-0.5 text-[11px] text-text-muted">
                  Không bán ra không đồng nghĩa hết hàng tại kho
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-subtle/60 px-3 py-2 text-xs">
              <span className="text-text-secondary">
                Bật đối chiếu kỳ trước để xem cầu nối Giá – Sản lượng ngay tại đây.
              </span>
              <div className="flex flex-wrap items-center gap-2">
                {onEnableComparison ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={onEnableComparison}
                  >
                    <span>So sánh kỳ trước</span>
                  </Button>
                ) : null}
                <Link
                  href={decompositionHref}
                  className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
                >
                  <span>Phân rã chi tiết</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </div>
            </div>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
