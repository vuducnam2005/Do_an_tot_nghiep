"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowDown,
  ArrowRight,
  ArrowUp,
  MoreHorizontal,
  Package,
  Trophy,
} from "lucide-react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { formatCurrency, formatNumberVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import { buildSalesDrilldownHref } from "@/types/analytics-deep";
import type { TopProductItem } from "@/types/dashboard";

type ProductSortField = "revenue" | "units_sold";
type SortDirection = "desc" | "asc";

interface TopProductsTableProps {
  products: TopProductItem[];
  totalPeriodRevenue?: number;
  currency: string;
  selectedProductId?: string;
  onSelectProduct?: (productId: string) => void;
  analyticsHref?: string;
  reportsHref?: string;
  buildProductAnalyticsHref?: (productId: string) => string;
  buildProductScenarioHref?: (productId: string, productName: string) => string;
  canViewSales?: boolean;
  startDate?: string;
  endDate?: string;
  channel?: string;
}

function getRankBadgeClass(rank: number): string {
  if (rank === 1) {
    return "bg-primary text-on-primary shadow-xs";
  }
  if (rank === 2) {
    return "bg-secondary text-on-secondary shadow-xs";
  }
  if (rank === 3) {
    return "bg-warning-bg text-warning-text ring-1 ring-warning-border";
  }
  return "bg-surface-subtle text-text-secondary";
}

function getBarColorClass(rank: number): string {
  if (rank === 1) {
    return "bg-primary";
  }
  if (rank === 2) {
    return "bg-secondary";
  }
  if (rank === 3) {
    return "bg-chart-accent";
  }
  return "bg-primary/55";
}

export function TopProductsTable({
  products,
  totalPeriodRevenue,
  currency,
  selectedProductId = "",
  onSelectProduct,
  analyticsHref = "/analytics",
  reportsHref = "/reports?report_type=product_performance",
  buildProductAnalyticsHref,
  buildProductScenarioHref,
  canViewSales = false,
  startDate,
  endDate,
  channel,
}: TopProductsTableProps) {
  const [sortField, setSortField] = useState<ProductSortField>("revenue");
  const [sortDir, setSortDir] = useState<SortDirection>("desc");
  const [showExpanded, setShowExpanded] = useState(false);
  const [openMenuProductId, setOpenMenuProductId] = useState<string | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!openMenuProductId) {
      return;
    }
    const handlePointerDown = (event: MouseEvent) => {
      if (
        containerRef.current &&
        event.target instanceof Node &&
        !containerRef.current.contains(event.target)
      ) {
        setOpenMenuProductId(null);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpenMenuProductId(null);
      }
    };
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [openMenuProductId]);

  const sortedProducts = useMemo(() => {
    const copy = [...products];
    copy.sort((a, b) => {
      const diff =
        sortField === "revenue"
          ? a.revenue - b.revenue
          : a.units_sold - b.units_sold;
      if (diff !== 0) {
        return sortDir === "desc" ? -diff : diff;
      }
      return a.rank - b.rank;
    });
    return copy;
  }, [products, sortDir, sortField]);

  const displayedProducts = showExpanded
    ? sortedProducts.slice(0, 10)
    : sortedProducts.slice(0, 5);

  const maxMetric = useMemo(
    () =>
      displayedProducts.reduce((max, item) => {
        const val = sortField === "revenue" ? item.revenue : item.units_sold;
        return val > max ? val : max;
      }, 0),
    [displayedProducts, sortField],
  );

  const handleToggleSort = (field: ProductSortField) => {
    if (sortField === field) {
      setSortDir((prev) => (prev === "desc" ? "asc" : "desc"));
    } else {
      setSortField(field);
      setSortDir("desc");
    }
  };

  return (
    <div ref={containerRef} className="min-w-0">
      <Card data-testid="dashboard-d07-top-products-card">
      <CardHeader className="flex flex-wrap items-start justify-between gap-2 pb-3">
        <div className="min-w-0">
          <CardTitle className="flex items-center gap-2 text-base">
            <Trophy className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
            <span>Top sản phẩm bán chạy</span>
          </CardTitle>
          <CardDescription className="text-xs">
            {showExpanded
              ? `Hiển thị ${displayedProducts.length} mặt hàng dẫn đầu theo ${sortField === "revenue" ? "doanh thu" : "số lượng"}`
              : "5 sản phẩm có doanh thu cao nhất trong kỳ"}
          </CardDescription>
        </div>
        <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2">
          <Link
            href={reportsHref}
            data-testid="dashboard-d07-report-link"
            className="inline-flex items-center gap-1 rounded text-xs font-medium text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>Báo cáo</span>
          </Link>
          <Link
            href={analyticsHref}
            className="inline-flex items-center gap-1 rounded-md border border-border bg-neutral px-2 py-1 text-xs font-medium text-primary transition-colors hover:bg-primary-soft/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>Xem chi tiết</span>
            <ArrowRight className="h-3 w-3" aria-hidden="true" />
          </Link>
        </div>
      </CardHeader>

      <CardContent className="space-y-2.5">
        {displayedProducts.length === 0 ? (
          <div className="flex h-[320px] flex-col items-center justify-center rounded-lg border border-dashed border-border bg-neutral px-4 text-center">
            <Package
              className="h-8 w-8 text-text-muted"
              strokeWidth={1.5}
              aria-hidden="true"
            />
            <p className="mt-2 text-sm font-medium text-on-surface">
              Chưa có dữ liệu sản phẩm
            </p>
            <p className="mt-1 text-xs text-text-muted">
              Không có giao dịch phù hợp với bộ lọc hiện tại.
            </p>
          </div>
        ) : (
          <>
            <div className="w-full max-w-full rounded-lg border border-border">
              <table className="w-full table-fixed border-collapse text-left text-sm">
                <thead className="bg-neutral text-[11px] font-semibold text-text-secondary">
                  <tr className="border-b border-border">
                    <th
                      scope="col"
                      className="w-9 py-2.5 pl-2.5 pr-1 text-center"
                    >
                      #
                    </th>
                    <th scope="col" className="py-2.5 px-2">
                      Sản phẩm
                    </th>
                    <th
                      scope="col"
                      aria-sort={
                        sortField === "units_sold"
                          ? sortDir === "desc"
                            ? "descending"
                            : "ascending"
                          : "none"
                      }
                      className="hidden w-[78px] py-2.5 px-2 text-right whitespace-nowrap sm:table-cell"
                    >
                      <button
                        type="button"
                        onClick={() => handleToggleSort("units_sold")}
                        className="inline-flex cursor-pointer items-center gap-0.5 rounded font-semibold hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <span>SL bán</span>
                        {sortField === "units_sold" ? (
                          sortDir === "desc" ? (
                            <ArrowDown className="h-3 w-3 text-primary" aria-hidden="true" />
                          ) : (
                            <ArrowUp className="h-3 w-3 text-primary" aria-hidden="true" />
                          )
                        ) : null}
                      </button>
                    </th>
                    <th
                      scope="col"
                      aria-sort={
                        sortField === "revenue"
                          ? sortDir === "desc"
                            ? "descending"
                            : "ascending"
                          : "none"
                      }
                      className="w-[132px] py-2.5 pl-2 pr-1.5 text-right whitespace-nowrap"
                    >
                      <button
                        type="button"
                        onClick={() => handleToggleSort("revenue")}
                        className="inline-flex cursor-pointer items-center gap-0.5 rounded font-semibold hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <span>
                          {currency.toUpperCase() === "VND"
                            ? "Doanh thu"
                            : `DT (${currency.toUpperCase()})`}
                        </span>
                        {sortField === "revenue" ? (
                          sortDir === "desc" ? (
                            <ArrowDown className="h-3 w-3 text-primary" aria-hidden="true" />
                          ) : (
                            <ArrowUp className="h-3 w-3 text-primary" aria-hidden="true" />
                          )
                        ) : null}
                      </button>
                    </th>
                    <th scope="col" className="w-9 py-2.5 pr-2">
                      <span className="sr-only">Thao tác</span>
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border bg-surface">
                  {displayedProducts.map((item, idx) => {
                    const metricVal =
                      sortField === "revenue" ? item.revenue : item.units_sold;
                    const ratioPct =
                      maxMetric > 0
                        ? Math.max(5, Math.min(100, (metricVal / maxMetric) * 100))
                        : 0;
                    const sharePct =
                      totalPeriodRevenue && totalPeriodRevenue > 0
                        ? (item.revenue / totalPeriodRevenue) * 100
                        : null;
                    const isSelected = selectedProductId === item.product_id;
                    const isMenuOpen = openMenuProductId === item.product_id;
                    const displayRank =
                      sortField === "revenue" && sortDir === "desc"
                        ? item.rank
                        : idx + 1;

                    return (
                      <tr
                        key={item.product_id}
                        tabIndex={onSelectProduct ? 0 : undefined}
                        aria-selected={onSelectProduct ? isSelected : undefined}
                        onClick={
                          onSelectProduct
                            ? (event) => {
                                const target = event.target as HTMLElement | null;
                                if (target?.closest("a, button")) {
                                  return;
                                }
                                onSelectProduct(isSelected ? "" : item.product_id);
                              }
                            : undefined
                        }
                        onKeyDown={
                          onSelectProduct
                            ? (event) => {
                                if (event.target !== event.currentTarget) {
                                  return;
                                }
                                if (event.key === "Enter" || event.key === " ") {
                                  event.preventDefault();
                                  onSelectProduct(isSelected ? "" : item.product_id);
                                }
                              }
                            : undefined
                        }
                        className={cn(
                          "transition-colors duration-150",
                          onSelectProduct
                            ? "cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary"
                            : "",
                          isSelected
                            ? "bg-primary-soft/65"
                            : "hover:bg-neutral/75",
                        )}
                      >
                        <td className="py-3 pl-2.5 pr-1 text-center align-top">
                          <span
                            className={cn(
                              "inline-flex h-6 w-6 items-center justify-center rounded-full text-[11px] font-bold tabular-nums",
                              getRankBadgeClass(displayRank),
                            )}
                          >
                            {displayRank}
                          </span>
                        </td>
                        <td className="py-2.5 px-2 align-top">
                          {onSelectProduct ? (
                            <button
                              type="button"
                              onClick={() =>
                                onSelectProduct(isSelected ? "" : item.product_id)
                              }
                              aria-pressed={isSelected}
                              title={`${item.product_name} — nhấn để lọc nhanh`}
                              className="group w-full cursor-pointer rounded text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            >
                              <span className="flex items-center gap-1.5 text-[13px] font-semibold leading-snug text-on-surface group-hover:text-primary">
                                <span className="truncate">
                                  {item.product_name}
                                </span>
                                {isSelected ? (
                                  <span className="shrink-0 rounded bg-primary/15 px-1.5 py-0.5 text-[10px] font-semibold text-primary">
                                    Lọc
                                  </span>
                                ) : null}
                              </span>
                            </button>
                          ) : (
                            <p
                              title={item.product_name}
                              className="truncate text-[13px] font-semibold leading-snug text-on-surface"
                            >
                              {item.product_name}
                            </p>
                          )}
                          <p
                            title={`${item.product_id} · ${item.category}`}
                            className="mt-0.5 truncate text-[11px] text-text-muted"
                          >
                            <span className="font-mono text-[10.5px]">
                              {item.product_id}
                            </span>
                            {" · "}
                            <span>{item.category}</span>
                            <span className="sm:hidden">
                              {" · SL "}
                              {formatNumberVi(item.units_sold)}
                            </span>
                          </p>
                          {maxMetric > 0 ? (
                            <div
                              className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-surface-subtle"
                              aria-hidden="true"
                            >
                              <div
                                className={cn(
                                  "h-full rounded-full transition-[width] duration-150",
                                  getBarColorClass(displayRank),
                                )}
                                style={{ width: `${ratioPct.toFixed(1)}%` }}
                              />
                            </div>
                          ) : null}
                        </td>
                        <td className="hidden py-3 px-2 text-right align-top text-xs font-medium text-text-secondary tabular-nums whitespace-nowrap sm:table-cell">
                          {formatNumberVi(item.units_sold)}
                        </td>
                        <td className="py-2.5 pl-2 pr-1.5 text-right align-top tabular-nums whitespace-nowrap">
                          <p className="text-[12.5px] font-semibold tracking-tight text-on-surface">
                            {formatCurrency(item.revenue, currency)}
                          </p>
                          {sharePct !== null ? (
                            <p className="text-[10.5px] text-text-muted">
                              {sharePct.toLocaleString("vi-VN", {
                                minimumFractionDigits: 1,
                                maximumFractionDigits: 1,
                              })}
                              % kỳ
                            </p>
                          ) : null}
                        </td>
                        <td className="relative py-2.5 pr-2 text-right align-top">
                          <button
                            type="button"
                            data-testid={`top-product-actions-${item.product_id}`}
                            aria-label={`Thao tác chi tiết cho ${item.product_name}`}
                            aria-expanded={isMenuOpen}
                            aria-haspopup="menu"
                            onClick={() =>
                              setOpenMenuProductId((prev) =>
                                prev === item.product_id ? null : item.product_id,
                              )
                            }
                            className="inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded-md text-text-muted transition-colors hover:bg-surface-subtle hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                          >
                            <MoreHorizontal className="h-4 w-4" aria-hidden="true" />
                          </button>

                          {isMenuOpen ? (
                            <div
                              role="menu"
                              aria-label={`Liên kết chi tiết ${item.product_name}`}
                              className={cn(
                                "absolute right-2 z-40 w-44 rounded-lg border border-border-strong bg-surface p-1 text-left text-xs shadow-lg",
                                idx >= displayedProducts.length - 2 && displayedProducts.length >= 4
                                  ? "bottom-9"
                                  : "top-9",
                              )}
                            >
                              {onSelectProduct ? (
                                <button
                                  type="button"
                                  role="menuitem"
                                  onClick={() => {
                                    onSelectProduct(isSelected ? "" : item.product_id);
                                    setOpenMenuProductId(null);
                                  }}
                                  className="flex w-full cursor-pointer items-center rounded-md px-2 py-1.5 font-medium text-on-surface hover:bg-neutral"
                                >
                                  {isSelected ? "Bỏ lọc sản phẩm này" : "Lọc dashboard theo SP"}
                                </button>
                              ) : null}
                              <Link
                                href={`/products?q=${encodeURIComponent(item.product_id)}`}
                                role="menuitem"
                                onClick={() => setOpenMenuProductId(null)}
                                className="flex w-full items-center rounded-md px-2 py-1.5 font-medium text-on-surface hover:bg-neutral"
                              >
                                Mở hồ sơ sản phẩm
                              </Link>
                              <Link
                                href={
                                  buildProductAnalyticsHref
                                    ? buildProductAnalyticsHref(item.product_id)
                                    : `/analytics?product_id=${encodeURIComponent(item.product_id)}&tab=abc_xyz`
                                }
                                role="menuitem"
                                onClick={() => setOpenMenuProductId(null)}
                                className="flex w-full items-center rounded-md px-2 py-1.5 font-medium text-on-surface hover:bg-neutral"
                              >
                                Phân tích ABC/XYZ
                              </Link>
                              {canViewSales ? (
                                <Link
                                  href={buildSalesDrilldownHref({
                                    q: item.product_id,
                                    date_from: startDate,
                                    date_to: endDate,
                                    channel,
                                  })}
                                  role="menuitem"
                                  onClick={() => setOpenMenuProductId(null)}
                                  className="flex w-full items-center rounded-md px-2 py-1.5 font-medium text-on-surface hover:bg-neutral"
                                >
                                  Xem đơn hàng liên quan
                                </Link>
                              ) : null}
                              {buildProductScenarioHref ? (
                                <Link
                                  href={buildProductScenarioHref(
                                    item.product_id,
                                    item.product_name,
                                  )}
                                  role="menuitem"
                                  data-testid={`top-product-scenario-${item.product_id}`}
                                  onClick={() => setOpenMenuProductId(null)}
                                  className="flex w-full items-center rounded-md px-2 py-1.5 font-medium text-primary hover:bg-primary-soft/50"
                                >
                                  Thử phương án giá
                                </Link>
                              ) : null}
                            </div>
                          ) : null}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-text-muted">
              <span>Nhấn dòng để lọc nhanh · bấm ⋮ để mở chi tiết</span>
              {products.length > 5 ? (
                <button
                  type="button"
                  data-testid="dashboard-d07-expand-toggle"
                  onClick={() => setShowExpanded((prev) => !prev)}
                  className="cursor-pointer font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                >
                  {showExpanded
                    ? "Thu gọn Top 5"
                    : `Xem Top ${Math.min(10, products.length)}`}
                </button>
              ) : null}
            </div>
          </>
        )}
      </CardContent>
      </Card>
    </div>
  );
}
