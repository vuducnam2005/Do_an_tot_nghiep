"use client";

import Link from "next/link";
import { Activity, AlertTriangle, ArrowRight, Sparkles } from "lucide-react";
import {
  clampScoreWidthPct,
  formatHealthScore,
  getHealthGradeMeta,
  PILLAR_SHORT_LABELS_VI,
} from "@/components/health/health-helpers";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import type { BusinessHealthOverviewResponse } from "@/types/health";

export interface BusinessHealthSummaryCardProps {
  data: BusinessHealthOverviewResponse | null;
  loading?: boolean;
  errorMessage?: string | null;
  canUseAi?: boolean;
  className?: string;
}

export function BusinessHealthSummaryCard({
  data,
  loading = false,
  errorMessage = null,
  canUseAi = false,
  className,
}: BusinessHealthSummaryCardProps) {
  if (loading && !data) {
    return (
      <Card
        data-testid="business-health-summary-card"
        className={cn("border-border bg-surface", className)}
      >
        <CardHeader className="pb-3">
          <Skeleton className="h-5 w-48" />
          <Skeleton className="mt-1 h-3.5 w-64" />
        </CardHeader>
        <CardContent className="space-y-3">
          <Skeleton className="h-16 w-full rounded-xl" />
          <div className="grid grid-cols-2 gap-2">
            <Skeleton className="h-8 rounded-lg" />
            <Skeleton className="h-8 rounded-lg" />
            <Skeleton className="h-8 rounded-lg" />
            <Skeleton className="h-8 rounded-lg" />
          </div>
        </CardContent>
      </Card>
    );
  }

  if (errorMessage && !data) {
    return (
      <Card
        data-testid="business-health-summary-card"
        className={cn("border-danger-border bg-danger-bg/60", className)}
      >
        <CardContent className="flex items-start gap-2.5 p-4 text-xs text-danger-text">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-semibold">Chưa tải được điểm sức khỏe doanh nghiệp</p>
            <p className="mt-0.5">{errorMessage}</p>
          </div>
        </CardContent>
      </Card>
    );
  }

  if (!data) {
    return null;
  }

  const gradeMeta = getHealthGradeMeta(data.health_grade);
  const locationQuery = data.selected_location_id
    ? `&location_id=${encodeURIComponent(data.selected_location_id)}`
    : "";
  const detailHref = `/analytics?tab=health&window_days=${data.window_days}${locationQuery}`;
  const aiHref = `${detailHref}#ai-diagnosis`;

  return (
    <Card
      data-testid="business-health-summary-card"
      className={cn("border-border bg-surface shadow-xs", className)}
    >
      <CardHeader className="flex flex-row items-start justify-between gap-3 pb-3">
        <div className="min-w-0">
          <CardTitle className="flex items-center gap-2 text-sm font-semibold text-on-surface">
            <Activity className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
            <span>Sức khỏe doanh nghiệp</span>
          </CardTitle>
          <CardDescription className="mt-0.5 text-xs">
            {data.scope_label_vi} · Cửa sổ {data.window_days} ngày
          </CardDescription>
        </div>
        <Badge variant={gradeMeta.badgeVariant}>{data.health_grade_label_vi}</Badge>
      </CardHeader>

      <CardContent className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border/80 bg-neutral/60 p-3">
          <div className="flex items-baseline gap-1.5 tabular-nums">
            <span
              className={cn("text-3xl font-bold tracking-tight", gradeMeta.scoreTextClass)}
              data-testid="health-summary-score"
            >
              {formatHealthScore(data.overall_score)}
            </span>
            <span className="text-xs font-medium text-text-muted">/ 100 điểm</span>
          </div>
          <div className="flex items-center gap-1.5 text-xs">
            <Badge variant={data.red_flags.length > 0 ? "warning" : "success"}>
              {data.red_flags.length > 0
                ? `${data.red_flags.length} tín hiệu cần chú ý`
                : "Chưa có rủi ro nổi bật"}
            </Badge>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {data.pillars.map((pillar) => {
            const pMeta = getHealthGradeMeta(pillar.status);
            return (
              <div
                key={pillar.pillar_key}
                className="rounded-lg border border-border/70 bg-surface px-2.5 py-2"
              >
                <div className="flex items-center justify-between gap-2 text-[11px]">
                  <span className="truncate font-medium text-on-surface">
                    {PILLAR_SHORT_LABELS_VI[pillar.pillar_key]}
                  </span>
                  <span className="shrink-0 font-semibold text-on-surface tabular-nums">
                    {formatHealthScore(pillar.score)}
                  </span>
                </div>
                <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-surface-subtle">
                  <div
                    className={cn("h-full rounded-full transition-all", pMeta.barClass)}
                    style={{ width: `${clampScoreWidthPct(pillar.score)}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2 pt-0.5">
          <Link
            href={detailHref}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-surface px-3 text-xs font-medium text-on-surface transition-colors hover:border-border-strong hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>Xem 6 trụ cột</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
          {canUseAi ? (
            <Link
              href={aiHref}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-primary px-3 text-xs font-semibold text-on-primary shadow-xs transition-colors hover:bg-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              <span>AI chẩn đoán sức khỏe</span>
            </Link>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}
