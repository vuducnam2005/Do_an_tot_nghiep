"use client";

import { useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Building2,
  CalendarClock,
  CheckCircle2,
  ClipboardList,
  Clock,
  Info,
  PackageX,
  RefreshCw,
  Sparkles,
  TrendingDown,
  Trophy,
  Warehouse,
} from "lucide-react";
import { buildAdvisorHref } from "@/components/advisor/advisor-helpers";
import type { DashboardFilterState } from "@/components/dashboard/dashboard-helpers";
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
  formatCompactVnd,
  formatCurrency,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type {
  AdvisorOverviewResponse,
  AdvisorSalesProductItem,
} from "@/types/advisor";
import type { TopProductItem } from "@/types/dashboard";
import type { BranchPerformanceResponse } from "@/types/organization";

function formatPctVi(value: number): string {
  return `${value.toLocaleString("vi-VN", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })}%`;
}

function formatSignedGrowthVi(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toLocaleString("vi-VN", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })}%`;
}

// ============================================================================
// SECTION E1: Product Drivers (Top Contributors vs Declining / Slow-Moving)
// ============================================================================
export interface ExecutiveProductDriversCardProps {
  topProducts: TopProductItem[];
  slowOrDeclining: AdvisorSalesProductItem[];
  advisorLoading: boolean;
  totalPeriodRevenue: number;
  currency: string;
  appliedFilters: DashboardFilterState;
  selectedProductId: string;
  onSelectProduct: (productId: string) => void;
}

export function ExecutiveProductDriversCard({
  topProducts,
  slowOrDeclining,
  advisorLoading,
  totalPeriodRevenue,
  currency,
  appliedFilters,
  selectedProductId,
  onSelectProduct,
}: ExecutiveProductDriversCardProps) {
  const [tab, setTab] = useState<"top" | "slow">("top");
  const [expanded, setExpanded] = useState(false);

  const visibleTop = expanded ? topProducts.slice(0, 10) : topProducts.slice(0, 6);
  const visibleSlow = expanded
    ? slowOrDeclining.slice(0, 10)
    : slowOrDeclining.slice(0, 6);

  const allSalesAdvisorHref = buildAdvisorHref({
    advisorTab: "sales",
    startDate: appliedFilters.startDate,
    endDate: appliedFilters.endDate,
    locationId: appliedFilters.locationId,
    category: appliedFilters.category,
  });

  const maxTopRev = visibleTop.reduce((m, p) => (p.revenue > m ? p.revenue : m), 0);

  return (
    <Card data-testid="dashboard-d07-top-products-card" className="h-full">
      <CardHeader className="flex flex-col gap-2 pb-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <CardTitle className="flex items-center gap-2 text-[15px]">
            {tab === "top" ? (
              <Trophy className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
            ) : (
              <TrendingDown
                className="h-4 w-4 shrink-0 text-warning-text"
                aria-hidden="true"
              />
            )}
            <span>Động lực sản phẩm</span>
          </CardTitle>
          <CardDescription className="text-xs">
            {tab === "top"
              ? "Tỷ trọng tính trên tổng doanh thu toàn phạm vi sau lọc"
              : "Mặt hàng giảm mạnh so kỳ trước hoặc bán chậm cần xem xét"}
          </CardDescription>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2 sm:flex-nowrap">
          <div
            role="tablist"
            aria-label="Chế độ xem sản phẩm"
            className="inline-flex rounded-lg border border-border bg-neutral p-0.5 text-[11px]"
          >
            <button
              type="button"
              role="tab"
              aria-selected={tab === "top"}
              data-testid="dashboard-drivers-tab-top"
              onClick={() => setTab("top")}
              className={cn(
                "cursor-pointer rounded-md px-2.5 py-1 font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                tab === "top"
                  ? "bg-surface font-semibold text-navy-900 shadow-2xs"
                  : "text-text-secondary hover:text-on-surface",
              )}
            >
              Đóng góp cao
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === "slow"}
              data-testid="dashboard-drivers-tab-slow"
              onClick={() => setTab("slow")}
              className={cn(
                "cursor-pointer rounded-md px-2.5 py-1 font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                tab === "slow"
                  ? "bg-surface font-semibold text-navy-900 shadow-2xs"
                  : "text-text-secondary hover:text-on-surface",
              )}
            >
              Giảm / Bán chậm
            </button>
          </div>

          <Link
            href={allSalesAdvisorHref}
            prefetch={false}
            className="inline-flex items-center gap-1 rounded text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>Xem tất cả</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      </CardHeader>

      <CardContent className="space-y-2.5">
        {tab === "top" ? (
          visibleTop.length === 0 ? (
            <div className="flex h-[240px] flex-col items-center justify-center rounded-lg border border-dashed border-border bg-neutral px-4 text-center text-xs text-text-muted">
              Chưa có dữ liệu sản phẩm phát sinh trong kỳ đang lọc.
            </div>
          ) : (
            <>
              <div className="overflow-x-auto rounded-lg border border-border">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="bg-neutral font-semibold text-text-secondary">
                    <tr className="border-b border-border">
                      <th scope="col" className="w-8 px-2.5 py-2 text-center">
                        #
                      </th>
                      <th scope="col" className="px-2 py-2">
                        Mặt hàng
                      </th>
                      <th scope="col" className="hidden px-2 py-2 text-right sm:table-cell">
                        SL bán
                      </th>
                      <th scope="col" className="px-2.5 py-2 text-right">
                        Doanh thu · Tỷ trọng
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border bg-surface">
                    {visibleTop.map((item, idx) => {
                      const sharePct =
                        totalPeriodRevenue > 0
                          ? (item.revenue / totalPeriodRevenue) * 100
                          : null;
                      const barPct =
                        maxTopRev > 0
                          ? Math.max(5, Math.min(100, (item.revenue / maxTopRev) * 100))
                          : 0;
                      const isSelected = selectedProductId === item.product_id;

                      return (
                        <tr
                          key={item.product_id}
                          className={cn(
                            "transition-colors",
                            isSelected
                              ? "bg-primary-soft/60"
                              : "hover:bg-neutral/70",
                          )}
                        >
                          <td className="px-2.5 py-2 text-center font-semibold text-text-secondary tabular-nums">
                            {idx + 1}
                          </td>
                          <td className="max-w-[240px] px-2 py-2">
                            <button
                              type="button"
                              onClick={() =>
                                onSelectProduct(isSelected ? "" : item.product_id)
                              }
                              className="block w-full cursor-pointer text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                            >
                              <span className="block truncate font-semibold text-on-surface hover:text-primary">
                                {item.product_name}
                              </span>
                              <span className="mt-0.5 block truncate text-[11px] text-text-muted">
                                {item.product_id} · {item.category}
                              </span>
                              <div
                                className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-surface-subtle"
                                aria-hidden="true"
                              >
                                <div
                                  className="h-full rounded-full bg-primary/80"
                                  style={{ width: `${barPct.toFixed(1)}%` }}
                                />
                              </div>
                            </button>
                          </td>
                          <td className="hidden px-2 py-2 text-right text-text-secondary tabular-nums sm:table-cell">
                            {formatNumberVi(item.units_sold)}
                          </td>
                          <td className="px-2.5 py-2 text-right tabular-nums whitespace-nowrap">
                            <p className="font-semibold text-navy-900">
                              {formatCurrency(item.revenue, currency)}
                            </p>
                            {sharePct !== null ? (
                              <p className="text-[11px] text-text-muted">
                                {formatPctVi(sharePct)} toàn phạm vi
                              </p>
                            ) : null}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              <div className="flex items-center justify-between text-[11px] text-text-muted">
                <span>Nhấn tên mặt hàng để lọc nhanh</span>
                {topProducts.length > 6 ? (
                  <button
                    type="button"
                    data-testid="dashboard-d07-expand-toggle"
                    onClick={() => setExpanded((prev) => !prev)}
                    className="cursor-pointer font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                  >
                    {expanded
                      ? "Thu gọn Top 6"
                      : `Xem Top ${Math.min(10, topProducts.length)}`}
                  </button>
                ) : null}
              </div>
            </>
          )
        ) : advisorLoading && slowOrDeclining.length === 0 ? (
          <div className="space-y-2 py-2">
            <Skeleton className="h-11 w-full rounded-lg" />
            <Skeleton className="h-11 w-full rounded-lg" />
            <Skeleton className="h-11 w-full rounded-lg" />
            <Skeleton className="h-11 w-full rounded-lg" />
          </div>
        ) : visibleSlow.length === 0 ? (
          <div className="flex h-[240px] flex-col items-center justify-center rounded-lg border border-dashed border-border bg-neutral px-4 text-center text-xs text-text-secondary">
            <CheckCircle2 className="h-7 w-7 text-success-text" aria-hidden="true" />
            <p className="mt-2 font-medium text-on-surface">
              Chưa ghi nhận mặt hàng giảm mạnh hoặc bán chậm nổi bật
            </p>
            <p className="mt-1 text-text-muted">
              Bật đối chiếu kỳ liền trước hoặc mở Cố vấn kinh doanh để rà soát toàn bộ danh mục.
            </p>
          </div>
        ) : (
          <>
            <div className="overflow-x-auto rounded-lg border border-border">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="bg-neutral font-semibold text-text-secondary">
                  <tr className="border-b border-border">
                    <th scope="col" className="px-2.5 py-2">
                      Mặt hàng
                    </th>
                    <th scope="col" className="px-2 py-2">
                      Trạng thái
                    </th>
                    <th scope="col" className="px-2 py-2 text-right">
                      So kỳ trước
                    </th>
                    <th scope="col" className="px-2.5 py-2 text-right">
                      Doanh thu
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border bg-surface">
                  {visibleSlow.map((item) => {
                    const isDeclining =
                      item.revenue_growth_pct !== null &&
                      item.revenue_growth_pct <= -10;
                    return (
                      <tr key={item.product_id} className="hover:bg-neutral/70">
                        <td className="max-w-[200px] px-2.5 py-2">
                          <Link
                            href={buildAdvisorHref({
                              advisorTab: "sales",
                              startDate: appliedFilters.startDate,
                              endDate: appliedFilters.endDate,
                              locationId: appliedFilters.locationId,
                              category: appliedFilters.category,
                              search: item.product_id,
                            })}
                            prefetch={false}
                            className="block truncate font-semibold text-on-surface hover:text-primary"
                          >
                            {item.product_name}
                          </Link>
                          <span className="block truncate text-[11px] text-text-muted">
                            {item.product_id} · {item.category}
                          </span>
                        </td>
                        <td className="px-2 py-2">
                          <Badge
                            variant={
                              item.sales_tier === "NO_SALES_IN_PERIOD"
                                ? "danger"
                                : "warning"
                            }
                          >
                            {item.sales_tier_label_vi}
                          </Badge>
                        </td>
                        <td className="px-2 py-2 text-right font-semibold tabular-nums whitespace-nowrap">
                          <span
                            className={cn(
                              isDeclining
                                ? "text-danger-text"
                                : "text-text-secondary",
                            )}
                          >
                            {formatSignedGrowthVi(item.revenue_growth_pct)}
                          </span>
                        </td>
                        <td className="px-2.5 py-2 text-right font-medium text-on-surface tabular-nums whitespace-nowrap">
                          {formatCurrency(item.revenue_vnd, currency)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="flex items-center justify-between text-[11px] text-text-muted">
              <span>Nhấn vào sản phẩm để mở phân tích chi tiết</span>
              {slowOrDeclining.length > 6 ? (
                <button
                  type="button"
                  onClick={() => setExpanded((prev) => !prev)}
                  className="cursor-pointer font-semibold text-primary hover:underline rounded"
                >
                  {expanded
                    ? "Thu gọn 6 dòng"
                    : `Xem ${Math.min(10, slowOrDeclining.length)} dòng`}
                </button>
              ) : null}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}

// ============================================================================
// SECTION E2: Compact Branch Highlights (5-10 rows when canViewOrg)
// ============================================================================
export interface ExecutiveBranchHighlightsCardProps {
  status: WidgetStatus;
  data: BranchPerformanceResponse | null;
  errorMessage?: string;
  onRetry: () => void;
  selectedLocationId: string;
  onSelectLocation: (locationId: string) => void;
  reportsHref: string;
}

export function ExecutiveBranchHighlightsCard({
  status,
  data,
  errorMessage,
  onRetry,
  selectedLocationId,
  onSelectLocation,
  reportsHref,
}: ExecutiveBranchHighlightsCardProps) {
  if (status === "loading") {
    return (
      <Card className="h-full">
        <CardHeader className="pb-3">
          <Skeleton className="h-5 w-44" />
        </CardHeader>
        <CardContent className="space-y-2.5">
          <Skeleton className="h-12 w-full rounded-lg" />
          <Skeleton className="h-12 w-full rounded-lg" />
          <Skeleton className="h-12 w-full rounded-lg" />
          <Skeleton className="h-12 w-full rounded-lg" />
        </CardContent>
      </Card>
    );
  }

  if (status === "error") {
    return (
      <Card className="h-full border-danger-border bg-danger-bg/50">
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center gap-2 text-[15px]">
            <Building2 className="h-4 w-4 text-primary" aria-hidden="true" />
            <span>Chi nhánh nổi bật</span>
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center justify-between gap-2 text-xs text-danger-text">
          <span>{errorMessage || "Không thể tải hiệu suất chi nhánh."}</span>
          <Button type="button" size="sm" variant="outline" onClick={onRetry}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Thử lại</span>
          </Button>
        </CardContent>
      </Card>
    );
  }

  const branches = data?.branches.slice(0, 6) ?? [];

  return (
    <Card className="h-full" data-testid="dashboard-branch-highlights-card">
      <CardHeader className="flex flex-row items-start justify-between gap-2 pb-3">
        <div className="min-w-0">
          <CardTitle className="flex items-center gap-2 text-[15px]">
            <Building2 className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
            <span>Chi nhánh đóng góp chính</span>
          </CardTitle>
          <CardDescription className="text-xs">
            {data?.status === "APPLICABLE"
              ? `Đối chiếu ${formatPctVi(data.coverage_pct)} doanh thu gắn chi nhánh`
              : "Tỷ trọng theo từng điểm bán trong phạm vi được phép"}
          </CardDescription>
        </div>

        <Link
          href={reportsHref}
          prefetch={false}
          className="inline-flex shrink-0 items-center gap-1 rounded text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <span>Xem tất cả</span>
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </CardHeader>

      <CardContent className="space-y-2">
        {!data || data.status !== "APPLICABLE" || branches.length === 0 ? (
          <div className="rounded-lg border border-dashed border-border bg-neutral/70 p-4 text-xs text-text-secondary">
            <div className="flex items-start gap-2">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
              <div className="space-y-1">
                <p className="font-medium text-on-surface">
                  Chưa đủ dữ liệu phân bổ theo chi nhánh vật lý
                </p>
                <p className="text-text-muted">
                  {data?.reason ||
                    "Dữ liệu bán hàng hiện chưa gắn mã chi nhánh hoặc chỉ gồm một điểm bán."}
                </p>
              </div>
            </div>
          </div>
        ) : (
          <>
            {branches.map((branch) => {
              const isSelected = selectedLocationId === branch.location_id;
              return (
                <button
                  key={branch.location_id}
                  type="button"
                  onClick={() =>
                    onSelectLocation(isSelected ? "" : branch.location_id)
                  }
                  className={cn(
                    "block w-full cursor-pointer rounded-lg border px-3 py-2 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    isSelected
                      ? "border-primary bg-primary-soft/50"
                      : "border-border/80 bg-surface hover:bg-neutral",
                  )}
                >
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className="truncate font-semibold text-navy-900">
                      {branch.location_name}
                    </span>
                    <span className="shrink-0 font-semibold text-navy-900 tabular-nums">
                      {formatCompactVnd(branch.revenue)}
                    </span>
                  </div>
                  <div className="mt-1 flex items-center justify-between gap-2 text-[11px] text-text-muted tabular-nums">
                    <span>
                      {formatNumberVi(branch.orders_count)} đơn ·{" "}
                      {formatNumberVi(branch.units_sold)} sản phẩm
                    </span>
                    <span className="font-semibold text-primary">
                      {formatPctVi(branch.share_pct)}
                    </span>
                  </div>
                  <div
                    className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-surface-subtle"
                    aria-hidden="true"
                  >
                    <div
                      className="h-full rounded-full bg-secondary"
                      style={{
                        width: `${Math.min(100, Math.max(4, branch.share_pct))}%`,
                      }}
                    />
                  </div>
                </button>
              );
            })}

            {data.unknown_bucket && data.unmapped_revenue > 0 ? (
              <div className="flex items-center justify-between rounded-lg border border-dashed border-border bg-neutral/60 px-3 py-1.5 text-[11px] text-text-secondary tabular-nums">
                <span>Chưa gán chi nhánh</span>
                <span className="font-medium text-on-surface">
                  {formatCompactVnd(data.unmapped_revenue)} (
                  {formatPctVi(data.unknown_bucket.share_pct)})
                </span>
              </div>
            ) : null}
          </>
        )}
      </CardContent>
    </Card>
  );
}

// ============================================================================
// SECTION F: Unified Risks & Priority Actions (Zero duplicate alerts!)
// ============================================================================
export interface UnifiedRisksActionsCardProps {
  advisorOverview: AdvisorOverviewResponse | null;
  status: WidgetStatus;
  errorMessage?: string;
  onRetry: () => void;
  appliedFilters: DashboardFilterState;
  canViewInventory: boolean;
  canViewCost: boolean;
  canViewDecisions: boolean;
}

export function UnifiedRisksActionsCard({
  advisorOverview,
  status,
  errorMessage,
  onRetry,
  appliedFilters,
  canViewInventory,
  canViewCost,
  canViewDecisions,
}: UnifiedRisksActionsCardProps) {
  const inventoryAsOf = advisorOverview?.scope.inventory_as_of_date ?? null;
  const stockShortageCount = advisorOverview
    ? advisorOverview.out_of_stock_products_count +
      advisorOverview.low_stock_products_count
    : 0;
  const slowOrOverstockCount = advisorOverview
    ? (advisorOverview.overstock_products_count ?? 0) +
      advisorOverview.unsold_in_stock_count
    : 0;
  const expiryRiskCount = advisorOverview
    ? advisorOverview.expired_or_near_7d_lots_count +
      advisorOverview.near_30d_lots_count
    : 0;
  const hasLotData = advisorOverview?.has_lot_data ?? false;
  const marginRiskCount =
    canViewCost && advisorOverview
      ? (advisorOverview.loss_making_products_count ?? 0) +
        (advisorOverview.low_margin_products_count ?? 0)
      : null;

  const actions = advisorOverview?.priority_actions.slice(0, 5) ?? [];

  const invShortageHref = buildAdvisorHref({
    advisorTab: "inventory",
    startDate: appliedFilters.startDate,
    endDate: appliedFilters.endDate,
    locationId: appliedFilters.locationId,
    category: appliedFilters.category,
  });
  const profitRiskHref = buildAdvisorHref({
    advisorTab: "profit",
    startDate: appliedFilters.startDate,
    endDate: appliedFilters.endDate,
    locationId: appliedFilters.locationId,
    category: appliedFilters.category,
  });
  const actionsAllHref = buildAdvisorHref({
    advisorTab: "actions",
    startDate: appliedFilters.startDate,
    endDate: appliedFilters.endDate,
    locationId: appliedFilters.locationId,
    category: appliedFilters.category,
  });

  return (
    <Card data-testid="dashboard-unified-risks-actions-card">
      <CardHeader className="flex flex-col gap-2 pb-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <CardTitle className="flex items-center gap-2 text-[15px]">
            <ClipboardList
              className="h-4 w-4 shrink-0 text-primary"
              aria-hidden="true"
            />
            <span>Rủi ro &amp; Việc cần xử lý ưu tiên</span>
          </CardTitle>
          <CardDescription className="text-xs">
            Tổng hợp các cảnh báo tồn kho, hạn dùng, biên lãi và đầu việc cần quyết định trước.
          </CardDescription>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2 sm:flex-nowrap">
          {inventoryAsOf && canViewInventory ? (
            <span
              data-testid="dashboard-inventory-asof-badge"
              className="inline-flex items-center gap-1 rounded-md border border-border bg-neutral px-2 py-1 text-[11px] font-medium text-text-secondary tabular-nums"
              title="Tồn kho và hạn dùng phản ánh trạng thái hiện tại, tách biệt với kỳ doanh thu đang lọc"
            >
              <CalendarClock className="h-3.5 w-3.5 text-secondary" aria-hidden="true" />
              <span>Tồn &amp; hạn tại {formatDateVi(inventoryAsOf)}</span>
            </span>
          ) : null}

          <Link
            href={actionsAllHref}
            prefetch={false}
            className="inline-flex items-center gap-1 rounded text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>Mở danh sách việc</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {status === "loading" && !advisorOverview ? (
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
              <Skeleton className="h-[74px] rounded-lg" />
              <Skeleton className="h-[74px] rounded-lg" />
              <Skeleton className="h-[74px] rounded-lg" />
              <Skeleton className="h-[74px] rounded-lg" />
            </div>
            <Skeleton className="h-14 w-full rounded-lg" />
            <Skeleton className="h-14 w-full rounded-lg" />
          </div>
        ) : status === "error" && !advisorOverview ? (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-danger-border bg-danger-bg/60 px-3.5 py-2.5 text-xs text-danger-text">
            <span className="inline-flex items-center gap-1.5">
              <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                {errorMessage || "Không thể tải tóm tắt rủi ro và việc ưu tiên."}
              </span>
            </span>
            <Button type="button" size="sm" variant="outline" onClick={onRetry}>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Thử lại</span>
            </Button>
          </div>
        ) : (
          <>
            {/* Compact Non-Duplicated Risk Tiles */}
            {canViewInventory || canViewCost ? (
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                {canViewInventory ? (
                  <Link
                    href={invShortageHref}
                    prefetch={false}
                    className="group flex flex-col justify-between rounded-xl border border-border bg-surface p-3 transition-colors hover:border-primary/40 hover:bg-neutral/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <div className="flex items-center justify-between text-xs text-text-secondary">
                      <span>Thiếu / hết hàng</span>
                      <PackageX
                        className={cn(
                          "h-4 w-4",
                          stockShortageCount > 0
                            ? "text-danger-text"
                            : "text-text-muted",
                        )}
                        aria-hidden="true"
                      />
                    </div>
                    <div className="mt-1.5 flex items-baseline justify-between gap-2">
                      <span
                        className={cn(
                          "text-lg font-bold tabular-nums",
                          stockShortageCount > 0
                            ? "text-danger-text"
                            : "text-navy-900",
                        )}
                      >
                        {formatNumberVi(stockShortageCount)}
                      </span>
                      <span className="text-[11px] text-text-muted">
                        {advisorOverview
                          ? `${advisorOverview.out_of_stock_products_count} hết · ${advisorOverview.low_stock_products_count} thấp`
                          : "Mặt hàng"}
                      </span>
                    </div>
                  </Link>
                ) : null}

                {canViewInventory ? (
                  <Link
                    href={invShortageHref}
                    prefetch={false}
                    className="group flex flex-col justify-between rounded-xl border border-border bg-surface p-3 transition-colors hover:border-primary/40 hover:bg-neutral/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <div className="flex items-center justify-between text-xs text-text-secondary">
                      <span>Dư tồn / không bán</span>
                      <Warehouse
                        className={cn(
                          "h-4 w-4",
                          slowOrOverstockCount > 0
                            ? "text-warning-text"
                            : "text-text-muted",
                        )}
                        aria-hidden="true"
                      />
                    </div>
                    <div className="mt-1.5 flex items-baseline justify-between gap-2">
                      <span className="text-lg font-bold text-navy-900 tabular-nums">
                        {formatNumberVi(slowOrOverstockCount)}
                      </span>
                      <span className="text-[11px] text-text-muted">
                        Còn tồn / bán chậm
                      </span>
                    </div>
                  </Link>
                ) : null}

                {canViewInventory ? (
                  <Link
                    href={invShortageHref}
                    prefetch={false}
                    className="group flex flex-col justify-between rounded-xl border border-border bg-surface p-3 transition-colors hover:border-primary/40 hover:bg-neutral/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <div className="flex items-center justify-between text-xs text-text-secondary">
                      <span>Cận hạn / quá hạn</span>
                      <Clock
                        className={cn(
                          "h-4 w-4",
                          hasLotData && expiryRiskCount > 0
                            ? "text-danger-text"
                            : "text-text-muted",
                        )}
                        aria-hidden="true"
                      />
                    </div>
                    <div className="mt-1.5 flex items-baseline justify-between gap-2">
                      {hasLotData ? (
                        <>
                          <span
                            className={cn(
                              "text-lg font-bold tabular-nums",
                              expiryRiskCount > 0
                                ? "text-danger-text"
                                : "text-navy-900",
                            )}
                          >
                            {formatNumberVi(expiryRiskCount)}
                          </span>
                          <span className="text-[11px] text-text-muted">
                            Lô trong 30 ngày
                          </span>
                        </>
                      ) : (
                        <span className="text-xs font-semibold text-warning-text">
                          Chưa có dữ liệu lô
                        </span>
                      )}
                    </div>
                  </Link>
                ) : null}

                {canViewCost ? (
                  <Link
                    href={profitRiskHref}
                    prefetch={false}
                    className="group flex flex-col justify-between rounded-xl border border-border bg-surface p-3 transition-colors hover:border-primary/40 hover:bg-neutral/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <div className="flex items-center justify-between text-xs text-text-secondary">
                      <span>Biên lãi thấp / âm</span>
                      <AlertTriangle
                        className={cn(
                          "h-4 w-4",
                          (marginRiskCount ?? 0) > 0
                            ? "text-danger-text"
                            : "text-text-muted",
                        )}
                        aria-hidden="true"
                      />
                    </div>
                    <div className="mt-1.5 flex items-baseline justify-between gap-2">
                      {advisorOverview?.gross_margin_pct !== null &&
                      advisorOverview?.gross_margin_pct !== undefined ? (
                        <>
                          <span
                            className={cn(
                              "text-lg font-bold tabular-nums",
                              (advisorOverview.loss_making_products_count ?? 0) > 0
                                ? "text-danger-text"
                                : "text-navy-900",
                            )}
                          >
                            {formatNumberVi(marginRiskCount ?? 0)}
                          </span>
                          <span className="text-[11px] text-text-muted">
                            {advisorOverview.loss_making_products_count ?? 0} âm ·{" "}
                            {advisorOverview.low_margin_products_count ?? 0} thấp
                          </span>
                        </>
                      ) : (
                        <span className="text-xs font-semibold text-text-secondary">
                          Chưa đủ giá vốn
                        </span>
                      )}
                    </div>
                  </Link>
                ) : null}
              </div>
            ) : null}

            {/* Deduplicated Priority Actions List */}
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-text-secondary">
                  Việc nên xử lý trước
                </h3>
                {canViewDecisions ? (
                  <Link
                    href="/decisions"
                    prefetch={false}
                    className="text-xs font-medium text-text-secondary hover:text-primary hover:underline"
                  >
                    Mở quản lý quyết định
                  </Link>
                ) : null}
              </div>

              {actions.length === 0 ? (
                <div className="rounded-lg border border-dashed border-border bg-neutral/60 px-4 py-5 text-center text-xs text-text-secondary">
                  Chưa có đầu việc ưu tiên phát sinh trong phạm vi lọc hiện tại.
                </div>
              ) : (
                <div className="divide-y divide-border rounded-xl border border-border bg-surface">
                  {actions.map((action) => (
                    <div
                      key={action.action_key}
                      className="flex flex-col gap-2 px-3.5 py-2.5 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="min-w-0 space-y-0.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge
                            variant={
                              action.priority_level === "HIGH"
                                ? "danger"
                                : action.priority_level === "MEDIUM"
                                  ? "warning"
                                  : "neutral"
                            }
                          >
                            {action.priority_level === "HIGH"
                              ? "Ưu tiên cao"
                              : action.priority_level === "MEDIUM"
                                ? "Cần xem xét"
                                : "Theo dõi"}
                          </Badge>
                          <span className="text-xs font-semibold text-navy-900">
                            {action.action_label_vi}
                          </span>
                          <span className="text-xs text-text-secondary">
                            — {action.product_name}
                          </span>
                          {action.location_name ? (
                            <span className="text-[11px] text-text-muted">
                              ({action.location_name})
                            </span>
                          ) : null}
                        </div>
                        <p className="text-xs text-text-secondary">
                          {action.summary_reason_vi}
                        </p>
                      </div>

                      <Link
                        href={buildAdvisorHref({
                          advisorTab: "actions",
                          startDate: appliedFilters.startDate,
                          endDate: appliedFilters.endDate,
                          locationId: appliedFilters.locationId,
                          category: appliedFilters.category,
                          search: action.product_id,
                        })}
                        prefetch={false}
                        className="inline-flex h-8 shrink-0 items-center gap-1 self-start rounded-lg border border-border bg-neutral/70 px-2.5 text-xs font-medium text-primary transition-colors hover:bg-primary-soft/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:self-center"
                      >
                        <span>Xem căn cứ</span>
                        <ArrowRight className="h-3 w-3" aria-hidden="true" />
                      </Link>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}

// ============================================================================
// SECTION G: Compact Grounded AI Trigger Strip (Zero Passive LLM Calls!)
// ============================================================================
export interface DashboardAiTriggerBarProps {
  canViewCost: boolean;
  onOpenAi: (presetQuestion?: string) => void;
}

export function DashboardAiTriggerBar({
  canViewCost,
  onOpenAi,
}: DashboardAiTriggerBarProps) {
  const quickQuestions = [
    "Vì sao kỳ này doanh thu biến động và nhóm nào kéo chính?",
    "Hàng nào tồn nhiều nhưng bán chậm cần xử lý trước?",
    ...(canViewCost
      ? ["Mặt hàng nào doanh thu cao nhưng lãi gộp thấp?"]
      : ["Tôi nên ưu tiên nhập mặt hàng nào, vì sao?"]),
  ];

  return (
    <section
      aria-label="Hỏi trợ lý AI về tình hình kinh doanh"
      data-testid="dashboard-ai-trigger-bar"
      className="flex flex-col gap-3 rounded-xl border border-primary/25 bg-gradient-to-r from-primary-soft/50 via-surface to-secondary-soft/40 px-4 py-3.5 lg:flex-row lg:items-center lg:justify-between"
    >
      <div className="flex items-start gap-2.5">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary text-white shadow-xs">
          <Sparkles className="h-4 w-4" aria-hidden="true" />
        </div>
        <div className="min-w-0">
          <h2 className="text-sm font-semibold text-navy-900">
            Giải thích tình hình kinh doanh
          </h2>
          <p className="mt-0.5 text-xs text-text-secondary">
            Hỏi nhanh theo đúng kỳ dữ liệu, chi nhánh và quyền đang áp dụng trên màn hình. Trợ lý chỉ phân tích khi bạn bấm hỏi.
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {quickQuestions.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => onOpenAi(q)}
                className="cursor-pointer rounded-full border border-border bg-surface px-2.5 py-1 text-[11px] font-medium text-on-surface transition-colors hover:border-primary/45 hover:bg-primary-soft/50 hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                {q}
              </button>
            ))}
          </div>
        </div>
      </div>

      <Button
        type="button"
        variant="primary"
        size="sm"
        data-testid="dashboard-open-ai-panel-btn"
        onClick={() => onOpenAi()}
        className="h-9 shrink-0 self-start px-3.5 lg:self-center"
      >
        <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
        <span>Giải thích ngay</span>
      </Button>
    </section>
  );
}
