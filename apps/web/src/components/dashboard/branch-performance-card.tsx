"use client";

import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Building2,
  CheckCircle2,
  Info,
  RefreshCw,
} from "lucide-react";
import type { WidgetStatus } from "@/components/dashboard/dashboard-side-widgets";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatCurrency, formatNumberVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { BranchPerformanceResponse } from "@/types/organization";

export interface BranchPerformanceCardProps {
  status: WidgetStatus;
  data: BranchPerformanceResponse | null;
  errorMessage?: string;
  onRetry: () => void;
  canViewOrg?: boolean;
  selectedLocationId?: string;
  onSelectLocation?: (locationId: string) => void;
  availableChannels?: string[];
  selectedChannel?: string;
  filteredChannelRevenue?: number | null;
  onSelectChannel?: (channel: string) => void;
  analyticsHref?: string;
  reportsHref?: string;
}

function formatPctVi(value: number): string {
  return `${value.toLocaleString("vi-VN", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })}%`;
}

export function BranchPerformanceCard({
  status,
  data,
  errorMessage,
  onRetry,
  canViewOrg = false,
  selectedLocationId = "",
  onSelectLocation,
  availableChannels = [],
  selectedChannel = "",
  filteredChannelRevenue = null,
  onSelectChannel,
  analyticsHref = "/analytics",
  reportsHref = "/reports?report_type=store_performance",
}: BranchPerformanceCardProps) {
  if (status === "loading") {
    return (
      <Card>
        <CardHeader>
          <Skeleton className="h-5 w-48" />
        </CardHeader>
        <CardContent className="space-y-3">
          <Skeleton className="h-16 w-full rounded-lg" />
          <Skeleton className="h-24 w-full rounded-lg" />
        </CardContent>
      </Card>
    );
  }

  if (status === "error") {
    return (
      <Card className="border-danger-border bg-danger-bg">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base font-semibold text-navy-900">
            <Building2 className="h-4 w-4 text-primary" />
            Hiệu suất theo chi nhánh
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-2 text-sm text-danger-text">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-danger-text" />
            <span>
              {errorMessage || "Không thể tải bảng đối chiếu hiệu suất chi nhánh."}
            </span>
          </div>
          <Button type="button" size="sm" variant="outline" onClick={onRetry}>
            <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
            Thử lại
          </Button>
        </CardContent>
      </Card>
    );
  }

  if (!data) {
    return null;
  }

  const isApplicable = data.status === "APPLICABLE";
  const hasChannelFilter =
    Boolean(selectedChannel) && typeof filteredChannelRevenue === "number";

  return (
    <Card className="@container border-border bg-surface">
      <CardHeader className="flex flex-col gap-2 pb-3 @lg:flex-row @lg:items-start @lg:justify-between">
        <div className="min-w-0 space-y-0.5">
          <div className="flex flex-wrap items-center gap-2">
            <Building2 className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
            <CardTitle className="text-base font-semibold text-navy-900">
              Hiệu suất chi nhánh &amp; kênh
            </CardTitle>
            {isApplicable ? (
              <Badge variant={data.coverage_pct >= 95 ? "success" : "warning"}>
                Phủ {formatPctVi(data.coverage_pct)}
              </Badge>
            ) : (
              <Badge variant="neutral">Chưa ánh xạ</Badge>
            )}
          </div>
          <p className="text-xs text-text-muted">
            {isApplicable
              ? "Doanh thu từng chi nhánh đối chiếu đủ tổng kỳ phân tích."
              : "Tỷ lệ phủ 0,0% do dữ liệu lịch sử chưa gắn mã chi nhánh vật lý."}
          </p>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-x-2.5 gap-y-1">
          <Link
            href={reportsHref}
            data-testid="dashboard-d09-report-link"
            className="inline-flex items-center gap-1 rounded text-xs font-medium text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>Báo cáo</span>
          </Link>
          {canViewOrg ? (
            <Link
              href="/organization"
              className="inline-flex items-center gap-1 rounded text-xs font-medium text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span>Ánh xạ</span>
            </Link>
          ) : null}
          <Link
            href={analyticsHref}
            className="inline-flex items-center gap-1 rounded text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>Chi tiết</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {!isApplicable ? (
          <div className="rounded-xl border border-border bg-surface-subtle p-4">
            <div className="flex items-start gap-3">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
              <div className="space-y-2 text-sm">
                <p className="font-medium text-navy-900">
                  Trạng thái đối chiếu: Chưa áp dụng ({formatPctVi(data.coverage_pct)})
                </p>
                <p className="text-xs leading-relaxed text-text-secondary">
                  {data.reason}
                </p>
                <div className="flex flex-wrap gap-x-6 gap-y-1 pt-1 text-xs text-on-surface tabular-nums">
                  {hasChannelFilter ? (
                    <>
                      <span>
                        Doanh thu kênh {selectedChannel}:{" "}
                        <strong className="text-primary">
                          {formatCurrency(filteredChannelRevenue ?? 0, data.currency)}
                        </strong>
                      </span>
                      <span>
                        Tổng toàn chuỗi:{" "}
                        <strong className="text-navy-900">
                          {formatCurrency(data.total_revenue, data.currency)}
                        </strong>
                      </span>
                      <span>
                        Chưa gắn chi nhánh ({selectedChannel}):{" "}
                        <strong className="text-navy-900">
                          {formatCurrency(filteredChannelRevenue ?? 0, data.currency)}
                        </strong>
                      </span>
                    </>
                  ) : (
                    <>
                      <span>
                        Tổng doanh thu kỳ:{" "}
                        <strong className="text-navy-900">
                          {formatCurrency(data.total_revenue, data.currency)}
                        </strong>
                      </span>
                      <span>
                        Chưa gắn chi nhánh:{" "}
                        <strong className="text-navy-900">
                          {formatCurrency(data.unmapped_revenue, data.currency)}
                        </strong>
                      </span>
                    </>
                  )}
                </div>
                {availableChannels.length > 0 && onSelectChannel ? (
                  <div
                    data-testid="dashboard-d09-channel-chips"
                    className="mt-2.5 border-t border-border/70 pt-2.5"
                  >
                    <p className="text-[11px] font-medium text-text-secondary">
                      Lọc nhanh theo kênh bán hàng (không thay thế mã chi nhánh vật lý):
                    </p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                      <button
                        type="button"
                        aria-pressed={!selectedChannel}
                        onClick={() => onSelectChannel("")}
                        className={cn(
                          "cursor-pointer rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                          !selectedChannel
                            ? "border-primary bg-primary-soft text-primary"
                            : "border-border bg-surface text-on-surface hover:bg-neutral",
                        )}
                      >
                        Tất cả kênh
                      </button>
                      {availableChannels.map((channel) => {
                        const active = selectedChannel === channel;
                        return (
                          <button
                            key={channel}
                            type="button"
                            aria-pressed={active}
                            onClick={() => onSelectChannel(active ? "" : channel)}
                            className={cn(
                              "cursor-pointer rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                              active
                                ? "border-primary bg-primary-soft text-primary"
                                : "border-border bg-surface text-on-surface hover:bg-neutral",
                            )}
                          >
                            {channel}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ) : null}
              </div>
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            {data.branches.map((branch) => {
              const isSelected = selectedLocationId === branch.location_id;
              return (
                <button
                  key={branch.location_id}
                  type="button"
                  onClick={() =>
                    onSelectLocation?.(isSelected ? "" : branch.location_id)
                  }
                  disabled={!onSelectLocation}
                  className={cn(
                    "w-full rounded-xl border p-3 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    isSelected
                      ? "border-primary bg-primary-soft/60"
                      : "border-border bg-surface hover:bg-neutral",
                  )}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-navy-900">
                        {branch.location_name}
                      </span>
                      <span className="font-mono text-xs text-text-muted">
                        {branch.location_code}
                      </span>
                    </div>
                    <div className="flex items-center gap-3 tabular-nums">
                      <span className="text-xs text-text-secondary">
                        {formatNumberVi(branch.orders_count)} đơn ·{" "}
                        {formatNumberVi(branch.units_sold)} sản phẩm
                      </span>
                      <span className="font-semibold text-navy-900">
                        {formatCurrency(branch.revenue, data.currency)}
                      </span>
                      <Badge variant="default">{formatPctVi(branch.share_pct)}</Badge>
                    </div>
                  </div>
                  <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-surface-subtle">
                    <div
                      className="h-full rounded-full bg-primary transition-all"
                      style={{
                        width: `${Math.min(100, Math.max(0, branch.share_pct))}%`,
                      }}
                    />
                  </div>
                </button>
              );
            })}

            {data.unknown_bucket && data.unmapped_revenue > 0 ? (
              <div className="rounded-xl border border-dashed border-border bg-surface-subtle p-3">
                <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                  <div className="flex items-center gap-2">
                    <span className="font-medium text-on-surface">
                      {data.unknown_bucket.location_name}
                    </span>
                    <Badge variant="neutral">Chưa gắn chi nhánh</Badge>
                  </div>
                  <div className="flex items-center gap-3 tabular-nums">
                    <span className="text-xs text-text-secondary">
                      {formatNumberVi(data.unknown_bucket.orders_count)} đơn
                    </span>
                    <span className="font-medium text-navy-900">
                      {formatCurrency(data.unknown_bucket.revenue, data.currency)}
                    </span>
                    <Badge variant="neutral">
                      {formatPctVi(data.unknown_bucket.share_pct)}
                    </Badge>
                  </div>
                </div>
              </div>
            ) : null}

            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-surface-subtle px-3.5 py-2.5 text-xs text-on-surface tabular-nums">
              <div className="flex items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 text-success-text" />
                <span>
                  Đã đối soát:{" "}
                  <strong className="text-navy-900">
                    {formatCurrency(data.mapped_revenue, data.currency)}
                  </strong>
                  {" · "}Chưa phân bổ:{" "}
                  <strong className="text-navy-900">
                    {formatCurrency(data.unmapped_revenue, data.currency)}
                  </strong>
                </span>
              </div>
              <span>
                {hasChannelFilter ? (
                  <>
                    Kênh {selectedChannel}:{" "}
                    <strong className="text-primary">
                      {formatCurrency(filteredChannelRevenue ?? 0, data.currency)}
                    </strong>
                    {" · "}
                  </>
                ) : null}
                Tổng cộng:{" "}
                <strong className="text-navy-900">
                  {formatCurrency(data.total_revenue, data.currency)}
                </strong>
              </span>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
