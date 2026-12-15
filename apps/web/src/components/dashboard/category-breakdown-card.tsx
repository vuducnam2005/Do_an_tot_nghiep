"use client";

import { useMemo, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import {
  ArrowRight,
  BarChart3,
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
import type {
  CategoryBreakdownItem,
  ChannelBreakdownItem,
} from "@/types/dashboard";

const STRUCTURE_COLORS = [
  "#102A43",
  "#2457D6",
  "#0F766E",
  "#1D4ED8",
  "#047857",
  "#64748B",
] as const;

type StructureDimension = "category" | "channel";
type StructureViewMode = "bars" | "donut" | "table";

interface CategoryBreakdownCardProps {
  categories: CategoryBreakdownItem[];
  channels?: ChannelBreakdownItem[];
  totalRevenue: number;
  currency: string;
  selectedCategory: string;
  selectedChannel?: string;
  onSelectCategory: (category: string) => void;
  onSelectChannel?: (channel: string) => void;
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

function StructureDonutTooltip({ active, payload, currency }: DonutTooltipProps) {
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
    </div>
  );
}

export function CategoryBreakdownCard({
  categories,
  channels = [],
  totalRevenue,
  currency,
  selectedCategory,
  selectedChannel = "",
  onSelectCategory,
  onSelectChannel,
  analyticsHref = "/analytics",
  decompositionHref,
}: CategoryBreakdownCardProps) {
  const isClient = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );
  const [dimension, setDimension] = useState<StructureDimension>("category");
  const [otherExpanded, setOtherExpanded] = useState(false);
  const [userViewMode, setUserViewMode] = useState<StructureViewMode | null>(
    null,
  );

  const hasChannels = channels.length > 0;
  const activeDimension: StructureDimension =
    dimension === "channel" && hasChannels ? "channel" : "category";

  const activeItemsAsCategoryShape: CategoryBreakdownItem[] = useMemo(() => {
    if (activeDimension === "channel") {
      return channels.map((ch) => ({
        category: ch.channel,
        revenue: ch.revenue,
        units_sold: ch.units_sold,
        orders_count: ch.orders_count,
        product_count: 0,
        share_percent: ch.share_percent,
      }));
    }
    return categories;
  }, [activeDimension, categories, channels]);

  const slices = useMemo(
    () =>
      buildReconciledCategorySlices(
        activeItemsAsCategoryShape,
        totalRevenue,
        5,
      ),
    [activeItemsAsCategoryShape, totalRevenue],
  );

  const defaultViewMode: StructureViewMode =
    activeItemsAsCategoryShape.length > 5 ? "bars" : "donut";
  const viewMode: StructureViewMode = userViewMode ?? defaultViewMode;

  const selectedValue =
    activeDimension === "channel" ? selectedChannel : selectedCategory;

  const handleSelectItem = (value: string) => {
    if (activeDimension === "channel") {
      onSelectChannel?.(value);
    } else {
      onSelectCategory(value);
    }
  };

  const otherSlice = slices.find((s) => s.isOtherGroup) ?? null;
  const isSelectedInsideOther = Boolean(
    otherSlice &&
      selectedValue &&
      otherSlice.groupedItems.some((item) => item.category === selectedValue),
  );
  const totalSliceRevenue = useMemo(
    () => slices.reduce((sum, s) => sum + s.revenue, 0),
    [slices],
  );
  const maxSliceRevenue = useMemo(
    () => slices.reduce((max, s) => (s.revenue > max ? s.revenue : max), 0),
    [slices],
  );

  return (
    <Card className="@container" data-testid="dashboard-d08-category-card">
      <CardHeader className="flex flex-col gap-2 pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-2 text-[15px]">
            <BarChart3
              className="h-4 w-4 shrink-0 text-primary"
              aria-hidden="true"
            />
            <span>Cơ cấu doanh thu</span>
          </CardTitle>

          <div className="flex shrink-0 items-center gap-1.5">
            {slices.length > 0 ? (
              <div
                role="group"
                aria-label="Kiểu hiển thị cơ cấu"
                className="inline-flex items-center rounded-lg border border-border bg-neutral/70 p-0.5"
              >
                <button
                  type="button"
                  aria-pressed={viewMode === "bars"}
                  onClick={() => setUserViewMode("bars")}
                  title="Biểu đồ thanh ngang"
                  className={cn(
                    "inline-flex h-6 cursor-pointer items-center gap-1 rounded-md px-1.5 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    viewMode === "bars"
                      ? "bg-surface text-primary shadow-2xs"
                      : "text-text-secondary hover:text-on-surface",
                  )}
                >
                  <BarChart3 className="h-3 w-3" aria-hidden="true" />
                  <span className="hidden @sm:inline">Thanh</span>
                </button>
                <button
                  type="button"
                  aria-pressed={viewMode === "donut"}
                  onClick={() => setUserViewMode("donut")}
                  title="Biểu đồ tỷ trọng"
                  className={cn(
                    "inline-flex h-6 cursor-pointer items-center gap-1 rounded-md px-1.5 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    viewMode === "donut"
                      ? "bg-surface text-primary shadow-2xs"
                      : "text-text-secondary hover:text-on-surface",
                  )}
                >
                  <PieChartIcon className="h-3 w-3" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  aria-pressed={viewMode === "table"}
                  data-testid="dashboard-d08-table-toggle"
                  onClick={() => setUserViewMode("table")}
                  title="Xem bảng số liệu"
                  className={cn(
                    "inline-flex h-6 cursor-pointer items-center gap-1 rounded-md px-1.5 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    viewMode === "table"
                      ? "bg-surface text-primary shadow-2xs"
                      : "text-text-secondary hover:text-on-surface",
                  )}
                >
                  <Table2 className="h-3 w-3" aria-hidden="true" />
                </button>
              </div>
            ) : null}

            <Link
              href={analyticsHref}
              prefetch={false}
              className="inline-flex shrink-0 items-center gap-1 rounded text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span>Chi tiết</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>

        {/* Dimension Switcher (Nhóm hàng / Kênh bán) + Subtitle */}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardDescription className="text-xs">
            {activeDimension === "channel"
              ? `Theo kênh bán (${formatNumberVi(channels.length)} kênh · đối soát 100%)`
              : `Theo nhóm hàng (${formatNumberVi(categories.length)} nhóm · đối soát 100%)`}
          </CardDescription>

          {hasChannels ? (
            <div
              role="tablist"
              aria-label="Góc nhìn cơ cấu"
              className="inline-flex rounded-lg border border-border bg-neutral p-0.5 text-[11px]"
            >
              <button
                type="button"
                role="tab"
                aria-selected={activeDimension === "category"}
                data-testid="dashboard-structure-tab-category"
                onClick={() => {
                  setDimension("category");
                  setOtherExpanded(false);
                }}
                className={cn(
                  "cursor-pointer rounded-md px-2 py-0.5 font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  activeDimension === "category"
                    ? "bg-surface font-semibold text-navy-900 shadow-2xs"
                    : "text-text-secondary hover:text-on-surface",
                )}
              >
                Nhóm hàng
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeDimension === "channel"}
                data-testid="dashboard-structure-tab-channel"
                onClick={() => {
                  setDimension("channel");
                  setOtherExpanded(false);
                }}
                className={cn(
                  "cursor-pointer rounded-md px-2 py-0.5 font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  activeDimension === "channel"
                    ? "bg-surface font-semibold text-navy-900 shadow-2xs"
                    : "text-text-secondary hover:text-on-surface",
                )}
              >
                Kênh bán
              </button>
            </div>
          ) : null}
        </div>
      </CardHeader>

      <CardContent>
        {slices.length === 0 || totalRevenue <= 0 ? (
          <div className="flex h-[240px] flex-col items-center justify-center rounded-lg border border-dashed border-border bg-neutral px-4 text-center">
            <BarChart3
              className="h-8 w-8 text-text-muted"
              strokeWidth={1.5}
              aria-hidden="true"
            />
            <p className="mt-2 text-sm font-medium text-on-surface">
              Chưa có dữ liệu cơ cấu doanh thu
            </p>
            <p className="mt-1 text-xs text-text-muted">
              Không có phát sinh doanh thu dương trong phạm vi đang lọc.
            </p>
          </div>
        ) : viewMode === "table" ? (
          <div
            className="max-h-[290px] overflow-auto rounded-lg border border-border"
            data-testid="dashboard-d08-data-table"
          >
            <table className="w-full border-collapse text-left text-xs">
              <thead className="sticky top-0 bg-neutral font-semibold text-text-secondary">
                <tr className="border-b border-border">
                  <th scope="col" className="px-2.5 py-2">
                    {activeDimension === "channel" ? "Kênh bán" : "Nhóm hàng"}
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
                {activeItemsAsCategoryShape.map((item) => {
                  const active = selectedValue === item.category;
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
                            handleSelectItem(active ? "" : item.category)
                          }
                          className="cursor-pointer rounded text-left font-medium text-on-surface hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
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
        ) : viewMode === "bars" ? (
          <div className="space-y-2.5" data-testid="dashboard-d08-horizontal-bars">
            <div className="space-y-2">
              {slices.map((item, idx) => {
                const isSelected = item.isOtherGroup
                  ? isSelectedInsideOther
                  : selectedValue === item.category;
                const barWidth =
                  maxSliceRevenue > 0
                    ? Math.max(4, Math.min(100, (item.revenue / maxSliceRevenue) * 100))
                    : 0;
                const barColor = item.isOtherGroup
                  ? STRUCTURE_COLORS[5]
                  : STRUCTURE_COLORS[idx % 5];

                return (
                  <button
                    key={item.category}
                    type="button"
                    data-testid={
                      item.isOtherGroup
                        ? "dashboard-d08-other-toggle"
                        : `dashboard-d08-slice-${idx}`
                    }
                    aria-pressed={item.isOtherGroup ? undefined : isSelected}
                    aria-expanded={item.isOtherGroup ? otherExpanded : undefined}
                    onClick={() => {
                      if (item.isOtherGroup) {
                        setOtherExpanded((prev) => !prev);
                      } else {
                        handleSelectItem(isSelected ? "" : item.category);
                      }
                    }}
                    className={cn(
                      "block w-full cursor-pointer rounded-lg border px-2.5 py-2 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      isSelected
                        ? "border-primary/45 bg-primary-soft/50"
                        : "border-transparent bg-neutral/55 hover:border-border hover:bg-neutral",
                    )}
                  >
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <span className="flex min-w-0 items-center gap-1.5">
                        <span
                          className="h-2.5 w-2.5 shrink-0 rounded-xs"
                          style={{ backgroundColor: barColor }}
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
                      <span className="shrink-0 tabular-nums whitespace-nowrap">
                        <strong className="font-semibold text-navy-900">
                          {currency.toUpperCase() === "VND"
                            ? formatCompactVnd(item.revenue)
                            : formatCurrency(item.revenue, currency)}
                        </strong>
                        <span className="ml-1.5 text-[11px] font-semibold text-primary">
                          {item.share_percent.toLocaleString("vi-VN", {
                            minimumFractionDigits: 1,
                            maximumFractionDigits: 1,
                          })}
                          %
                        </span>
                      </span>
                    </div>
                    <div
                      className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-surface-subtle"
                      aria-hidden="true"
                    >
                      <div
                        className="h-full rounded-full transition-[width] duration-150"
                        style={{
                          width: `${barWidth.toFixed(1)}%`,
                          backgroundColor: barColor,
                        }}
                      />
                    </div>
                  </button>
                );
              })}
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
                  const active = selectedValue === sub.category;
                  const subShare =
                    totalRevenue > 0 ? (sub.revenue / totalRevenue) * 100 : 0;
                  return (
                    <button
                      key={sub.category}
                      type="button"
                      onClick={() =>
                        handleSelectItem(active ? "" : sub.category)
                      }
                      aria-pressed={active}
                      className={cn(
                        "flex w-full cursor-pointer items-center justify-between gap-2 rounded-md px-2 py-1 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                        active
                          ? "bg-primary-soft font-semibold text-primary"
                          : "text-on-surface hover:bg-surface",
                      )}
                    >
                      <span className="truncate">{sub.category}</span>
                      <span className="shrink-0 text-[11px] text-text-secondary tabular-nums">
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
              <span>Nhấn vào dòng để lọc nhanh</span>
              <span>
                Tổng:{" "}
                <strong className="text-on-surface">
                  {formatCurrency(totalSliceRevenue, currency)}
                </strong>
              </span>
            </div>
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
                              Boolean(selectedValue) &&
                              ((entry.isOtherGroup && !isSelectedInsideOther) ||
                                (!entry.isOtherGroup &&
                                  selectedValue !== entry.category));
                            return (
                              <Cell
                                key={entry.category}
                                fill={
                                  entry.isOtherGroup
                                    ? STRUCTURE_COLORS[5]
                                    : STRUCTURE_COLORS[idx % 5]
                                }
                                fillOpacity={isDimmed ? 0.35 : 1}
                                stroke="#FFFFFF"
                                strokeWidth={1.5}
                                className="cursor-pointer outline-none"
                                onClick={() => {
                                  if (entry.isOtherGroup) {
                                    setOtherExpanded((prev) => !prev);
                                  } else {
                                    handleSelectItem(
                                      selectedValue === entry.category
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
                          content={<StructureDonutTooltip currency={currency} />}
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
                    : selectedValue === item.category;
                  const dotColor = item.isOtherGroup
                    ? STRUCTURE_COLORS[5]
                    : STRUCTURE_COLORS[idx % 5];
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
                          handleSelectItem(isSelected ? "" : item.category);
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

            <div className="flex items-center justify-between border-t border-border/70 pt-2 text-[11px] text-text-muted tabular-nums">
              {decompositionHref ? (
                <Link
                  href={decompositionHref}
                  prefetch={false}
                  className="font-medium text-primary hover:underline"
                >
                  Xem đóng góp chi tiết
                </Link>
              ) : (
                <span>Nhấn vào mục để lọc nhanh</span>
              )}
              <span>
                Tổng:{" "}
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
