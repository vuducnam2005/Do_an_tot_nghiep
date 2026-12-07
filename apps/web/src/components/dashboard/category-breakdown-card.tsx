"use client";

import { useMemo, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import {
  ArrowRight,
  ChevronDown,
  PieChart as PieChartIcon,
  Table2,
} from "lucide-react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import {
  buildReconciledCategorySlices,
  type ReconciledCategorySlice,
} from "@/components/dashboard/dashboard-helpers";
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
  formatNumberVi,
} from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { CategoryBreakdownItem } from "@/types/dashboard";

const CATEGORY_COLORS = [
  "#2457D6",
  "#0F766E",
  "#B45309",
  "#1B3A5C",
  "#047857",
  "#475569",
] as const;

interface CategoryBreakdownCardProps {
  categories: CategoryBreakdownItem[];
  totalRevenue: number;
  currency: string;
  selectedCategory: string;
  onSelectCategory: (category: string) => void;
  analyticsHref?: string;
  decompositionHref?: string;
}

function emptySubscribe(): () => void {
  return () => {};
}

interface DonutTooltipProps {
  active?: boolean;
  payload?: readonly { payload?: ReconciledCategorySlice }[];
  currency: string;
}

function CategoryDonutTooltip({ active, payload, currency }: DonutTooltipProps) {
  const item = payload?.[0]?.payload;
  if (!active || !item) {
    return null;
  }
  return (
    <div className="min-w-[180px] rounded-lg border border-border-strong bg-surface px-3 py-2 text-xs shadow-lg">
      <p className="font-semibold text-on-surface">{item.category}</p>
      <div className="mt-1 space-y-0.5 text-text-secondary">
        <p className="flex items-center justify-between gap-3 tabular-nums">
          <span>Doanh thu:</span>
          <strong className="text-on-surface">
            {formatCurrency(item.revenue, currency)}
          </strong>
        </p>
        <p className="flex items-center justify-between gap-3 tabular-nums">
          <span>Tỷ trọng:</span>
          <strong className="text-primary">
            {item.share_percent.toLocaleString("vi-VN", {
              minimumFractionDigits: 1,
              maximumFractionDigits: 1,
            })}
            %
          </strong>
        </p>
        <p className="flex items-center justify-between gap-3 tabular-nums">
          <span>Đơn hàng:</span>
          <span>{formatNumberVi(item.orders_count)}</span>
        </p>
      </div>
      {item.isOtherGroup ? (
        <p className="mt-1 border-t border-border pt-1 text-[10px] text-text-muted">
          Nhấn để mở danh sách nhóm con
        </p>
      ) : null}
    </div>
  );
}

export function CategoryBreakdownCard({
  categories,
  totalRevenue,
  currency,
  selectedCategory,
  onSelectCategory,
  analyticsHref = "/analytics",
  decompositionHref,
}: CategoryBreakdownCardProps) {
  const isClient = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );
  const [otherExpanded, setOtherExpanded] = useState(false);
  const [showTable, setShowTable] = useState(false);

  const slices = useMemo(
    () => buildReconciledCategorySlices(categories, totalRevenue, 5),
    [categories, totalRevenue],
  );
  const otherSlice = slices.find((s) => s.isOtherGroup) ?? null;
  const isSelectedInsideOther = Boolean(
    otherSlice &&
      selectedCategory &&
      otherSlice.groupedItems.some((item) => item.category === selectedCategory),
  );
  const totalSliceRevenue = useMemo(
    () => slices.reduce((sum, s) => sum + s.revenue, 0),
    [slices],
  );

  return (
    <Card className="@container" data-testid="dashboard-d08-category-card">
      <CardHeader className="flex flex-col gap-1.5 pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-2 text-[15px]">
            <PieChartIcon
              className="h-4 w-4 shrink-0 text-primary"
              aria-hidden="true"
            />
            <span>Phân bổ theo danh mục</span>
          </CardTitle>
          <div className="flex shrink-0 items-center gap-2">
            {slices.length > 0 ? (
              <button
                type="button"
                aria-pressed={showTable}
                data-testid="dashboard-d08-table-toggle"
                onClick={() => setShowTable((prev) => !prev)}
                className={cn(
                  "inline-flex h-7 cursor-pointer items-center gap-1 rounded-md border px-2 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  showTable
                    ? "border-primary/40 bg-primary-soft text-primary"
                    : "border-border bg-neutral text-text-secondary hover:text-on-surface",
                )}
              title={showTable ? "Chuyển về biểu đồ" : "Xem dạng bảng số liệu"}
            >
              <Table2 className="h-3 w-3" aria-hidden="true" />
              <span className="hidden @xs:inline">
                {showTable ? "Biểu đồ" : "Bảng"}
              </span>
            </button>
          ) : null}
          {decompositionHref ? (
            <Link
              href={decompositionHref}
              className="hidden items-center gap-1 rounded text-xs font-medium text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary @md:inline-flex"
            >
              <span>Đóng góp</span>
            </Link>
          ) : null}
          <Link
            href={analyticsHref}
            className="inline-flex shrink-0 items-center gap-1 rounded text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>Chi tiết</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
          </div>
        </div>
        <CardDescription className="text-xs">
          Tỷ trọng doanh thu ({formatNumberVi(categories.length)} danh mục · đối soát 100%)
        </CardDescription>
      </CardHeader>

      <CardContent>
        {slices.length === 0 || totalRevenue <= 0 ? (
          <div className="flex h-[220px] flex-col items-center justify-center rounded-lg border border-dashed border-border bg-neutral px-4 text-center">
            <PieChartIcon
              className="h-8 w-8 text-text-muted"
              strokeWidth={1.5}
              aria-hidden="true"
            />
            <p className="mt-2 text-sm font-medium text-on-surface">
              Chưa có dữ liệu phân bổ danh mục
            </p>
            <p className="mt-1 text-xs text-text-muted">
              Không có phát sinh doanh thu dương trong phạm vi hiện tại.
            </p>
          </div>
        ) : showTable ? (
          <div
            className="max-h-[250px] overflow-auto rounded-lg border border-border"
            data-testid="dashboard-d08-data-table"
          >
            <table className="w-full border-collapse text-left text-xs">
              <thead className="sticky top-0 bg-neutral font-semibold text-text-secondary">
                <tr className="border-b border-border">
                  <th scope="col" className="px-2.5 py-2">
                    Danh mục
                  </th>
                  <th scope="col" className="px-2 py-2 text-right">
                    Đơn
                  </th>
                  <th scope="col" className="px-2 py-2 text-right">
                    Doanh thu
                  </th>
                  <th scope="col" className="px-2.5 py-2 text-right">
                    Tỷ trọng
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border bg-surface tabular-nums">
                {categories.map((item) => {
                  const active = selectedCategory === item.category;
                  const share =
                    totalRevenue > 0 ? (item.revenue / totalRevenue) * 100 : 0;
                  return (
                    <tr
                      key={item.category}
                      className={cn(
                        "transition-colors hover:bg-neutral/70",
                        active && "bg-primary-soft/60",
                      )}
                    >
                      <td className="px-2.5 py-1.5">
                        <button
                          type="button"
                          onClick={() =>
                            onSelectCategory(active ? "" : item.category)
                          }
                          className="cursor-pointer text-left font-medium text-on-surface hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                        >
                          {item.category}
                        </button>
                      </td>
                      <td className="px-2 py-1.5 text-right text-text-secondary">
                        {formatNumberVi(item.orders_count)}
                      </td>
                      <td className="px-2 py-1.5 text-right font-medium text-on-surface whitespace-nowrap">
                        {formatCurrency(item.revenue, currency)}
                      </td>
                      <td className="px-2.5 py-1.5 text-right font-semibold text-primary">
                        {share.toLocaleString("vi-VN", {
                          minimumFractionDigits: 1,
                          maximumFractionDigits: 1,
                        })}
                        %
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="space-y-2.5">
            <div className="grid grid-cols-1 items-center gap-3 @lg:grid-cols-12">
              <div className="relative mx-auto h-[176px] w-full max-w-[192px] @lg:col-span-5">
                <div className="pointer-events-none absolute inset-0 z-0 flex flex-col items-center justify-center px-4 text-center">
                  <span className="text-[10px] font-medium text-text-muted">
                    Tổng kỳ
                  </span>
                  <span className="text-[13px] font-bold leading-tight text-on-surface tabular-nums">
                    {currency.toUpperCase() === "VND"
                      ? formatCompactVnd(totalRevenue)
                      : formatCurrency(totalRevenue, currency)}
                  </span>
                </div>
                {!isClient ? (
                  <Skeleton className="relative z-10 h-full w-full rounded-full" />
                ) : (
                  <div className="relative z-10 h-full w-full">
                    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                      <PieChart>
                        <Pie
                          data={slices}
                          dataKey="revenue"
                          nameKey="category"
                          cx="50%"
                          cy="50%"
                          innerRadius={50}
                          outerRadius={76}
                          paddingAngle={2}
                          isAnimationActive={false}
                        >
                          {slices.map((entry, idx) => {
                            const isDimmed =
                              Boolean(selectedCategory) &&
                              ((entry.isOtherGroup && !isSelectedInsideOther) ||
                                (!entry.isOtherGroup &&
                                  selectedCategory !== entry.category));
                            return (
                              <Cell
                                key={entry.category}
                                fill={
                                  entry.isOtherGroup
                                    ? CATEGORY_COLORS[5]
                                    : CATEGORY_COLORS[idx % 5]
                                }
                                fillOpacity={isDimmed ? 0.35 : 1}
                                stroke="#FFFFFF"
                                strokeWidth={1.5}
                                className="cursor-pointer outline-none"
                                onClick={() => {
                                  if (entry.isOtherGroup) {
                                    setOtherExpanded((prev) => !prev);
                                  } else {
                                    onSelectCategory(
                                      selectedCategory === entry.category
                                        ? ""
                                        : entry.category,
                                    );
                                  }
                                }}
                              />
                            );
                          })}
                        </Pie>
                        <Tooltip
                          offset={24}
                          wrapperStyle={{ zIndex: 40, pointerEvents: "none" }}
                          content={<CategoryDonutTooltip currency={currency} />}
                        />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>

              <div className="space-y-1 @lg:col-span-7">
                {slices.map((item, idx) => {
                  const isSelected = item.isOtherGroup
                    ? isSelectedInsideOther
                    : selectedCategory === item.category;
                  const dotColor = item.isOtherGroup
                    ? CATEGORY_COLORS[5]
                    : CATEGORY_COLORS[idx % 5];
                  return (
                    <button
                      key={item.category}
                      type="button"
                      data-testid={
                        item.isOtherGroup
                          ? "dashboard-d08-other-toggle"
                          : `dashboard-d08-slice-${idx}`
                      }
                      onClick={() => {
                        if (item.isOtherGroup) {
                          setOtherExpanded((prev) => !prev);
                        } else {
                          onSelectCategory(isSelected ? "" : item.category);
                        }
                      }}
                      aria-pressed={item.isOtherGroup ? undefined : isSelected}
                      aria-expanded={
                        item.isOtherGroup ? otherExpanded : undefined
                      }
                      className={cn(
                        "flex w-full cursor-pointer items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-left text-xs transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                        isSelected
                          ? "bg-primary-soft text-primary"
                          : "hover:bg-neutral",
                      )}
                    >
                      <span className="flex min-w-0 items-center gap-2">
                        <span
                          className="h-2.5 w-2.5 shrink-0 rounded-full"
                          style={{ backgroundColor: dotColor }}
                          aria-hidden="true"
                        />
                        <span
                          className="truncate font-medium text-on-surface"
                          title={item.category}
                        >
                          {item.category}
                        </span>
                        {item.isOtherGroup ? (
                          <ChevronDown
                            className={cn(
                              "h-3 w-3 shrink-0 text-text-muted transition-transform duration-150",
                              otherExpanded && "rotate-180",
                            )}
                            aria-hidden="true"
                          />
                        ) : null}
                      </span>
                      <span className="shrink-0 font-semibold text-on-surface tabular-nums">
                        {item.share_percent.toLocaleString("vi-VN", {
                          minimumFractionDigits: 1,
                          maximumFractionDigits: 1,
                        })}
                        %
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            {otherSlice && (otherExpanded || isSelectedInsideOther) ? (
              <div
                data-testid="dashboard-d08-other-detail"
                className="space-y-1 rounded-lg border border-border bg-neutral/70 p-2.5 text-xs"
              >
                <div className="flex items-center justify-between text-[11px] font-semibold text-text-secondary">
                  <span>Chi tiết nhóm Khác</span>
                  <span className="tabular-nums">
                    {formatCurrency(otherSlice.revenue, currency)}
                  </span>
                </div>
                {otherSlice.groupedItems.map((sub) => {
                  const active = selectedCategory === sub.category;
                  const subShare =
                    totalRevenue > 0 ? (sub.revenue / totalRevenue) * 100 : 0;
                  return (
                    <button
                      key={sub.category}
                      type="button"
                      onClick={() =>
                        onSelectCategory(active ? "" : sub.category)
                      }
                      aria-pressed={active}
                      className={cn(
                        "flex w-full cursor-pointer items-center justify-between gap-2 rounded-md px-2 py-1 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                        active
                          ? "bg-primary-soft font-semibold text-primary"
                          : "hover:bg-surface text-on-surface",
                      )}
                    >
                      <span className="truncate">{sub.category}</span>
                      <span className="shrink-0 text-[11px] tabular-nums text-text-secondary">
                        {formatCompactVnd(sub.revenue)} ·{" "}
                        <strong className="text-on-surface">
                          {subShare.toLocaleString("vi-VN", {
                            minimumFractionDigits: 1,
                            maximumFractionDigits: 1,
                          })}
                          %
                        </strong>
                      </span>
                    </button>
                  );
                })}
              </div>
            ) : null}

            <div className="flex items-center justify-between border-t border-border/70 pt-2 text-[11px] text-text-muted tabular-nums">
              <span>Nhấn danh mục để lọc nhanh</span>
              <span>
                Tổng đối soát:{" "}
                <strong className="text-on-surface">
                  {formatCurrency(totalSliceRevenue, currency)}
                </strong>
              </span>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
