"use client";

import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Boxes,
  RefreshCw,
  RotateCcw,
  Truck,
  Warehouse,
} from "lucide-react";
import {
  buildFinanceDeepLink,
  formatCoveragePctVi,
  formatMarginPctVi,
  formatNullableVndOrUnknown,
  formatSignedVndString,
  getProfitabilityCoverageMeta,
} from "@/components/finance/finance-helpers";
import {
  buildInventoryDeepLink,
  formatStockoutRateVi,
  getBalanceStockStatusMeta,
  getTransferStatusMeta,
} from "@/components/inventory/inventory-helpers";
import { buildPurchasingDeepLink } from "@/components/purchasing/purchasing-helpers";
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
import { formatDateVi, formatNumberVi } from "@/lib/formatters/retail";
import type { DashboardInventoryOverviewSummary } from "@/types/inventory";

interface InventoryOperationsCardProps {
  status: WidgetStatus;
  data: DashboardInventoryOverviewSummary | null;
  selectedLocationId?: string;
  selectedCategory?: string;
  selectedStartDate?: string;
  selectedEndDate?: string;
  canViewSales?: boolean;
  errorMessage: string;
  onRetry: () => void;
}

export function InventoryOperationsCard({
  status,
  data,
  selectedLocationId = "",
  selectedCategory = "",
  selectedStartDate = "",
  selectedEndDate = "",
  canViewSales = false,
  errorMessage,
  onRetry,
}: InventoryOperationsCardProps) {
  const inventoryHref = buildInventoryDeepLink({
    locationId: selectedLocationId,
    category: selectedCategory,
  });
  const transfersHref = buildInventoryDeepLink({
    tab: "transfers",
    locationId: selectedLocationId,
  });
  const financeProfitHref = buildFinanceDeepLink({
    tab: "profitability",
    locationId: selectedLocationId,
    category: selectedCategory,
    startDate: selectedStartDate,
    endDate: selectedEndDate,
  });
  const financeReturnsHref = buildFinanceDeepLink({
    tab: "returns",
    locationId: selectedLocationId,
  });
  const profit = data?.profit_overview ?? null;
  const covMeta = profit
    ? getProfitabilityCoverageMeta(profit.cost_coverage_status)
    : null;

  return (
    <Card className="@container min-w-0" data-testid="dashboard-d18-inventory-card">
      <CardHeader className="flex flex-row items-start justify-between gap-3 pb-3">
        <div className="min-w-0">
          <CardTitle className="flex items-center gap-2">
            <Warehouse className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
            <span>Tồn kho, điều chuyển &amp; lợi nhuận gộp</span>
          </CardTitle>
          <CardDescription>
            {data?.cutover_snapshot_date
              ? `Số dư sổ kho, hoàn trả và lợi nhuận gộp (mốc ${formatDateVi(data.cutover_snapshot_date)})`
              : "Theo dõi hàng khả dụng, điều chuyển, hoàn trả và độ phủ giá vốn"}
          </CardDescription>
        </div>
        <Link
          href={inventoryHref}
          data-testid="dashboard-d18-inventory-link"
          className="inline-flex shrink-0 items-center gap-1 rounded text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <span>Mở sổ kho</span>
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </CardHeader>

      <CardContent>
        {status === "loading" && !data ? (
          <div className="space-y-3" aria-label="Đang tải tình trạng kho hàng">
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
              <Skeleton className="h-16 rounded-lg" />
              <Skeleton className="h-16 rounded-lg" />
              <Skeleton className="h-16 rounded-lg" />
              <Skeleton className="h-16 rounded-lg" />
            </div>
            <Skeleton className="h-24 rounded-lg" />
          </div>
        ) : status === "error" ? (
          <div
            role="alert"
            className="rounded-lg border border-danger-border bg-danger-bg/60 p-4 text-xs text-danger-text"
          >
            <p className="font-medium">{errorMessage}</p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="mt-2.5"
              onClick={onRetry}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Thử lại</span>
            </Button>
          </div>
        ) : !data || (!data.ledger_active && data.total_owned_units === 0) ? (
          <div className="flex h-[180px] flex-col items-center justify-center rounded-lg border border-dashed border-border bg-neutral px-4 text-center">
            <Boxes className="h-8 w-8 text-text-muted" aria-hidden="true" />
            <p className="mt-2 text-sm font-medium text-on-surface">
              Chưa có số dư trong phạm vi lọc hiện tại
            </p>
            <p className="mt-1 text-xs text-text-muted">
              Bạn có thể mở màn hình sổ kho để rà soát hoặc thiết lập kiểm kê.
            </p>
          </div>
        ) : (
          <div className="space-y-3.5">
            <div className="grid grid-cols-2 gap-2.5 @lg:grid-cols-4">
              <div className="rounded-lg border border-border bg-surface-subtle/60 p-2.5">
                <p className="text-[11px] text-text-muted">Tồn khả dụng</p>
                <p
                  className="mt-0.5 text-lg font-bold text-on-surface tabular-nums"
                  data-testid="d18-sellable-units"
                >
                  {formatNumberVi(data.total_sellable_units)}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-surface-subtle/60 p-2.5">
                <p className="text-[11px] text-text-muted">Đang vận chuyển</p>
                <p
                  className="mt-0.5 text-lg font-bold text-warning-text tabular-nums"
                  data-testid="d18-in-transit-units"
                >
                  {formatNumberVi(data.total_in_transit_units)}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-surface-subtle/60 p-2.5">
                <p className="text-[11px] text-text-muted">Tổng sở hữu</p>
                <p
                  className="mt-0.5 text-lg font-bold text-on-surface tabular-nums"
                  data-testid="d18-owned-units"
                >
                  {formatNumberVi(data.total_owned_units)}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-surface-subtle/60 p-2.5">
                <p className="text-[11px] text-text-muted">Tỷ lệ hết hàng</p>
                <p
                  className="mt-0.5 text-lg font-bold text-on-surface tabular-nums"
                  data-testid="d18-stockout-rate"
                >
                  {formatStockoutRateVi(data.stockout_rate_pct)}
                </p>
              </div>
            </div>

            {profit && covMeta ? (
              <div
                className="space-y-2.5 rounded-xl border border-border bg-surface-subtle/70 p-3 text-xs"
                data-testid="d18-profit-coverage-section"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <RotateCcw className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    <span className="font-semibold text-on-surface">
                      Lợi nhuận gộp vận hành &amp; độ phủ giá vốn
                    </span>
                    <Badge variant={covMeta.variant}>{covMeta.shortLabel}</Badge>
                  </div>
                  <div className="flex flex-wrap items-center gap-3">
                    <Link
                      href={financeProfitHref}
                      data-testid="d18-finance-profit-link"
                      className="font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                    >
                      Đối soát lợi nhuận →
                    </Link>
                    {canViewSales ? (
                      <Link
                        href={financeReturnsHref}
                        data-testid="d18-finance-returns-link"
                        className="font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                      >
                        Phiếu trả hàng ({formatNumberVi(profit.customer_returns_count)}) →
                      </Link>
                    ) : null}
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2 @lg:grid-cols-4">
                  <div className="rounded-lg border border-border bg-surface p-2">
                    <p className="text-[11px] text-text-muted">Doanh thu sau trả</p>
                    <p
                      className="mt-0.5 font-semibold text-on-surface tabular-nums"
                      data-testid="d18-net-revenue-after-returns"
                    >
                      {formatSignedVndString(profit.net_revenue_after_returns_vnd)}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border bg-surface p-2">
                    <p className="text-[11px] text-text-muted">
                      {profit.cost_coverage_status === "FULL_VERIFIED"
                        ? "Lợi nhuận gộp"
                        : "Lợi nhuận gộp (phần đủ giá)"}
                    </p>
                    <p
                      className="mt-0.5 font-semibold text-on-surface tabular-nums"
                      data-testid="d18-gross-profit"
                    >
                      {profit.cost_coverage_status === "FULL_VERIFIED"
                        ? formatNullableVndOrUnknown(
                            profit.total_gross_profit_vnd,
                            "Chưa đủ giá vốn",
                          )
                        : formatNullableVndOrUnknown(
                            profit.verified_gross_profit_vnd,
                            "Chưa đủ giá vốn",
                          )}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border bg-surface p-2">
                    <p className="text-[11px] text-text-muted">Độ phủ giá vốn</p>
                    <p
                      className="mt-0.5 font-semibold text-on-surface tabular-nums"
                      data-testid="d18-cost-coverage-pct"
                    >
                      {formatCoveragePctVi(
                        profit.cost_coverage_revenue_pct,
                        profit.cost_coverage_status,
                      )}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border bg-surface p-2">
                    <p className="text-[11px] text-text-muted">Tỷ lệ khách trả</p>
                    <p
                      className="mt-0.5 font-semibold text-on-surface tabular-nums"
                      data-testid="d18-return-rate"
                    >
                      {profit.return_rate_units_pct !== null
                        ? formatMarginPctVi(profit.return_rate_units_pct)
                        : "0,00%"}{" "}
                      <span className="font-normal text-text-muted">
                        ({formatNumberVi(profit.customer_returns_count)} phiếu)
                      </span>
                    </p>
                  </div>
                </div>

                <p className="text-[11px] text-text-muted">
                  Lợi nhuận gộp trước chi phí quản lý và bán hàng (không phải lợi nhuận ròng);
                  phần giao dịch thiếu giá vốn nhập giữ nguyên chưa xác định, không gán bằng 0.
                </p>
              </div>
            ) : null}

            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-neutral/60 px-3 py-2 text-xs text-text-secondary">
              <span className="tabular-nums">
                Hết hàng:{" "}
                <strong className="text-danger-text">
                  {formatNumberVi(data.out_of_stock_count)}
                </strong>{" "}
                · Sắp hết:{" "}
                <strong className="text-warning-text">
                  {formatNumberVi(data.low_stock_count)}
                </strong>{" "}
                · Kiểm kê nháp:{" "}
                <strong className="text-on-surface">
                  {formatNumberVi(data.draft_stocktakes_count)}
                </strong>{" "}
                · Chờ nhập mua:{" "}
                <strong
                  className="text-primary"
                  data-testid="d18-pending-po-units"
                >
                  {formatNumberVi(data.pending_po_inbound_units ?? 0)}
                </strong>
              </span>
              <div className="flex flex-wrap items-center gap-3">
                <Link
                  href={buildPurchasingDeepLink({ locationId: selectedLocationId })}
                  data-testid="d18-purchasing-link"
                  className="font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                >
                  {formatNumberVi(data.open_purchase_orders_count ?? 0)} đơn mua mở
                  {(data.overdue_purchase_orders_count ?? 0) > 0
                    ? ` (${formatNumberVi(data.overdue_purchase_orders_count ?? 0)} quá hạn)`
                    : ""}{" "}
                  →
                </Link>
                <Link
                  href={transfersHref}
                  className="font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                >
                  {formatNumberVi(data.in_transit_transfers_count)} phiếu đang đi
                  đường →
                </Link>
              </div>
            </div>

            {data.low_stock_items.length > 0 ? (
              <div className="space-y-1.5">
                <p className="flex items-center gap-1.5 text-xs font-semibold text-on-surface">
                  <AlertTriangle
                    className="h-3.5 w-3.5 text-warning-text"
                    aria-hidden="true"
                  />
                  <span>Mặt hàng tồn thấp tại kho/chi nhánh</span>
                </p>
                <div className="divide-y divide-border rounded-lg border border-border bg-surface text-xs">
                  {data.low_stock_items.slice(0, 4).map((item) => {
                    const stMeta = getBalanceStockStatusMeta(item.stock_status);
                    return (
                      <div
                        key={`${item.location_id}-${item.product_id}`}
                        className="flex flex-wrap items-center justify-between gap-2 px-3 py-2"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-medium text-on-surface">
                            {item.product_name}{" "}
                            <span className="font-normal text-text-muted">
                              · {item.location_name}
                            </span>
                          </p>
                          <div className="mt-0.5 flex flex-wrap items-center gap-1.5">
                            <Badge variant={stMeta.variant}>{stMeta.label}</Badge>
                            {item.inbound_in_transit_quantity > 0 ? (
                              <Badge variant="teal">
                                Đang chuyển đến:{" "}
                                {formatNumberVi(item.inbound_in_transit_quantity)}
                              </Badge>
                            ) : null}
                            {(item.pending_po_inbound_quantity ?? 0) > 0 ? (
                              <Badge variant="default">
                                Chờ nhập mua:{" "}
                                {formatNumberVi(item.pending_po_inbound_quantity ?? 0)}
                              </Badge>
                            ) : null}
                          </div>
                        </div>
                        <span className="font-mono font-semibold text-on-surface tabular-nums">
                          {formatNumberVi(item.on_hand_quantity)} /{" "}
                          {item.reorder_level !== null
                            ? formatNumberVi(item.reorder_level)
                            : "—"}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : null}

            {data.active_transfers.length > 0 ? (
              <div className="space-y-1.5">
                <p className="flex items-center gap-1.5 text-xs font-semibold text-on-surface">
                  <Truck className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                  <span>Phiếu chuyển kho đang luân chuyển</span>
                </p>
                {data.active_transfers.slice(0, 2).map((trf) => {
                  const tMeta = getTransferStatusMeta(trf.status);
                  return (
                    <Link
                      key={trf.transfer_id}
                      href={transfersHref}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface px-3 py-2 text-xs hover:bg-neutral"
                    >
                      <span className="font-medium text-on-surface">
                        <span className="font-mono font-semibold">
                          {trf.transfer_code}
                        </span>{" "}
                        · {trf.source_location_name} →{" "}
                        {trf.destination_location_name}
                      </span>
                      <Badge variant={tMeta.variant}>
                        Đang đi: {formatNumberVi(trf.total_in_transit_units)}
                      </Badge>
                    </Link>
                  );
                })}
              </div>
            ) : null}

            {(data.late_purchase_orders?.length ?? 0) > 0 ? (
              <div className="space-y-1.5" data-testid="d18-late-pos-section">
                <p className="flex items-center gap-1.5 text-xs font-semibold text-danger-text">
                  <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Đơn mua quá hạn giao hàng</span>
                </p>
                {(data.late_purchase_orders ?? []).slice(0, 2).map((po) => (
                  <Link
                    key={po.purchase_order_id}
                    href={buildPurchasingDeepLink({ poId: po.purchase_order_id })}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-danger-border bg-danger-bg/40 px-3 py-2 text-xs hover:bg-danger-bg/70"
                  >
                    <span className="font-medium text-on-surface">
                      <span className="font-mono font-semibold text-danger-text">
                        {po.po_code}
                      </span>{" "}
                      · {po.supplier_name} → {po.destination_location_name}
                    </span>
                    <Badge variant="danger">
                      Quá hạn {formatNumberVi(po.days_overdue)} ngày · chờ{" "}
                      {formatNumberVi(po.remaining_base_units)}
                    </Badge>
                  </Link>
                ))}
              </div>
            ) : null}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
