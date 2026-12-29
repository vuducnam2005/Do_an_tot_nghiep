"use client";

import Link from "next/link";
import { PackagePlus, Warehouse } from "lucide-react";
import { formatCatalogPriceVi } from "@/components/products/product-helpers";
import { ProductThumb } from "@/components/products/product-thumb";
import {
  StockAlert,
  StoreChips,
  stockTone,
  storesInView,
} from "@/components/products/stock-look";
import { Button } from "@/components/ui/button";
import {
  formatCurrencyVnd,
  formatNumberVi,
  formatPercentVi,
  shortStoreName,
} from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { ProductStoreOption, ProductSummaryItem } from "@/types/products";

function describe(item: ProductSummaryItem): string {
  return [
    item.product_code || item.external_product_id,
    item.pack_spec || item.unit,
    item.status === "INACTIVE" ? "Ngừng bán" : null,
  ]
    .filter(Boolean)
    .join(" · ");
}

function buildQuickReceiptHref(item: ProductSummaryItem, locationId?: string | null): string {
  const sp = new URLSearchParams({
    quickReceipt: "1",
    productId: item.external_product_id,
  });
  if (locationId) sp.set("locationId", locationId);
  return `/purchasing?${sp.toString()}`;
}

function MarginCell({ item }: { item: ProductSummaryItem }) {
  if (item.cost_price == null || item.unit_profit == null || item.gross_margin_pct == null) {
    return <span className="text-xs text-text-muted">—</span>;
  }
  const profitNum = Number(item.unit_profit);
  const marginNum = Number(item.gross_margin_pct);
  const isLoss = profitNum <= 0 || item.margin_band === "LOSS";
  const isThin = !isLoss && (marginNum < 15 || item.margin_band === "LOW_MARGIN");

  const pillClass = isLoss
    ? "border-danger-border bg-danger-bg text-danger-text"
    : isThin
      ? "border-warning-border bg-warning-bg text-warning-text"
      : "border-emerald-200 bg-emerald-50 text-emerald-800";

  const amountClass = isLoss
    ? "text-danger-text"
    : isThin
      ? "text-warning-text"
      : "text-emerald-700";

  return (
    <div className="inline-flex flex-col items-end gap-0.5 whitespace-nowrap tabular-nums">
      <span className={cn("text-sm font-bold", amountClass)}>
        {profitNum >= 0 ? "+" : "−"}
        {formatCurrencyVnd(Math.abs(profitNum))}
      </span>
      <span
        className={cn(
          "inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold leading-none",
          pillClass,
        )}
      >
        {isLoss ? "Lỗ " : ""}
        {formatPercentVi(Math.abs(marginNum))}
      </span>
    </div>
  );
}

function StoreStock({
  item,
  storeId,
}: {
  item: ProductSummaryItem;
  /** The one store in view, or null for all of them. */
  storeId: string | null;
}) {
  const stocks = storesInView(item, storeId);
  const total = stocks.reduce((sum, stock) => sum + stock.units, 0);
  if (stocks.length === 1) {
    return (
      <span
        className={cn(
          `tone-${stockTone(stocks[0])}`,
          "text-base font-bold text-[var(--tone-text)] whitespace-nowrap tabular-nums",
        )}
      >
        {formatNumberVi(total)}{" "}
        <span className="text-xs font-medium text-text-secondary">{item.unit}</span>
      </span>
    );
  }
  return (
    <span className="block space-y-1">
      <span className="block text-base font-bold text-on-surface whitespace-nowrap tabular-nums">
        {formatNumberVi(total)}{" "}
        <span className="text-xs font-medium text-text-secondary">{item.unit}</span>
      </span>
      <StoreChips stocks={stocks} />
    </span>
  );
}

function CentralStock({ item }: { item: ProductSummaryItem }) {
  const units = item.central_stock_units;
  if (units === null) return <span className="text-text-secondary">—</span>;
  return (
    <span
      className={cn(
        units > 0 ? "tone-blue" : "tone-slate",
        "inline-flex items-baseline gap-1 rounded-lg bg-[var(--tone-soft)] px-2.5 py-1 text-sm font-bold text-[var(--tone-text)] whitespace-nowrap tabular-nums",
      )}
    >
      {formatNumberVi(units)}
      <span className="text-xs font-medium">{item.unit}</span>
    </span>
  );
}

/** What each product costs, sells for, earns per unit, and where it is stored. */
export function ProductsTable({
  items,
  stores,
  storeId,
  showCost,
  canPurchase = false,
  onOpen,
}: {
  items: readonly ProductSummaryItem[];
  stores: readonly ProductStoreOption[];
  storeId: string | null;
  showCost: boolean;
  canPurchase?: boolean;
  onOpen: (productId: string) => void;
}) {
  const only = storeId
    ? stores.find((store) => store.location_id === storeId)
    : stores.length === 1
      ? stores[0]
      : undefined;
  const storeHead = only ? `Tồn ${shortStoreName(only.location_name)}` : `Tổng tồn ${stores.length} cơ sở`;
  const head = "px-2 py-2.5 font-semibold whitespace-nowrap";

  return (
    <>
      <div className="rda-table-container hidden lg:block">
        <div className="rda-table-scroll">
          <table className="rda-table w-full text-left text-[13px]" data-testid="products-table">
            <thead className="border-b border-border text-xs text-text-secondary">
              <tr>
                <th className={cn(head, "pl-3 min-w-[190px]")}>Sản phẩm</th>
                <th className={cn(head, "hidden xl:table-cell")}>Nhóm hàng</th>
                {showCost ? (
                  <>
                    <th className={cn(head, "col-hug text-right")} data-testid="col-cost-price">
                      Giá nhập (Vốn)
                    </th>
                    <th className={cn(head, "col-hug text-right")} data-testid="col-selling-price">
                      Giá bán
                    </th>
                    <th className={cn(head, "col-hug text-right")} data-testid="col-unit-margin">
                      Lãi gộp / ĐV
                    </th>
                  </>
                ) : (
                  <th className={cn(head, "col-hug text-right")} data-testid="col-selling-price">
                    Giá bán
                  </th>
                )}
                <th className={cn(head)}>{storeHead}</th>
                <th className={cn(head, "col-hug")}>Tồn Kho tổng</th>
                <th className={cn(head, "col-hug pr-3 text-right")}>
                  <span className="sr-only">Trạng thái và thao tác</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {items.map((item) => (
                <tr key={item.product_id} className="align-middle hover:bg-surface-subtle">
                  <td className="min-w-[190px] max-w-[260px] py-2.5 pr-2 pl-3">
                    <button
                      type="button"
                      onClick={() => onOpen(item.product_id)}
                      className="flex w-full cursor-pointer items-center gap-2.5 rounded-lg text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <ProductThumb url={item.primary_thumbnail_url} alt="" />
                      <span className="min-w-0">
                        <span className="line-clamp-2 text-[13px] leading-4.5 font-semibold text-on-surface">
                          {item.product_name}
                        </span>
                        <span className="block truncate text-[11px] text-text-secondary">
                          {describe(item)}
                        </span>
                      </span>
                    </button>
                  </td>
                  <td className="hidden px-2 py-2.5 text-xs text-text-secondary xl:table-cell">
                    {item.category}
                  </td>

                  {showCost ? (
                    <>
                      <td
                        className="col-hug px-2 py-2.5 text-right font-semibold text-slate-600 whitespace-nowrap tabular-nums"
                        data-testid="cell-cost-price"
                      >
                        {item.cost_price ? formatCatalogPriceVi(item.cost_price) : "—"}
                      </td>
                      <td
                        className="col-hug px-2 py-2.5 text-right font-bold text-on-surface whitespace-nowrap tabular-nums"
                        data-testid="cell-selling-price"
                      >
                        {formatCatalogPriceVi(item.current_price)}
                      </td>
                      <td
                        className="col-hug px-2 py-2.5 text-right whitespace-nowrap tabular-nums"
                        data-testid="cell-unit-margin"
                      >
                        <MarginCell item={item} />
                      </td>
                    </>
                  ) : (
                    <td
                      className="col-hug px-2 py-2.5 text-right font-bold text-on-surface whitespace-nowrap tabular-nums"
                      data-testid="cell-selling-price"
                    >
                      {formatCatalogPriceVi(item.current_price)}
                    </td>
                  )}

                  <td className="px-2 py-2.5">
                    <StoreStock item={item} storeId={only?.location_id ?? null} />
                  </td>
                  <td className="col-hug px-2 py-2.5">
                    <CentralStock item={item} />
                  </td>
                  <td className="col-hug py-2.5 pr-3 pl-2">
                    <div className="flex items-center justify-end gap-1 whitespace-nowrap">
                      <StockAlert stocks={storesInView(item, only?.location_id ?? null)} />
                      {canPurchase ? (
                        <Link
                          href={buildQuickReceiptHref(item, only?.location_id ?? null)}
                          data-testid="product-quick-receive-link"
                          className="inline-flex h-7 items-center gap-1 rounded-md border border-primary/30 bg-primary-soft px-2 text-xs font-semibold text-primary whitespace-nowrap transition-colors hover:bg-primary hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          <PackagePlus className="h-3.5 w-3.5" aria-hidden="true" />
                          Nhập
                        </Link>
                      ) : null}
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-7 px-2 text-xs"
                        onClick={() => onOpen(item.product_id)}
                      >
                        Chi tiết
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <ul className="divide-y divide-border lg:hidden">
        {items.map((item) => (
          <li key={item.product_id} className="space-y-2.5 px-1 py-3.5">
            <button
              type="button"
              onClick={() => onOpen(item.product_id)}
              className="w-full cursor-pointer space-y-2.5 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span className="flex items-start gap-3">
                <ProductThumb url={item.primary_thumbnail_url} alt="" />
                <span className="min-w-0 flex-1">
                  <span className="block text-sm leading-5 font-semibold text-on-surface">
                    {item.product_name}
                  </span>
                  <span className="block text-xs text-text-secondary">{describe(item)}</span>
                </span>
                {!showCost ? (
                  <span className="shrink-0 text-right text-sm font-bold text-on-surface tabular-nums">
                    {formatCatalogPriceVi(item.current_price)}
                  </span>
                ) : null}
              </span>

              {showCost ? (
                <span className="grid grid-cols-3 gap-2 rounded-lg border border-border bg-surface-subtle/60 px-2.5 py-2 tabular-nums">
                  <span>
                    <span className="block text-[11px] text-text-secondary">Giá nhập</span>
                    <span className="block text-xs font-semibold text-slate-700">
                      {item.cost_price ? formatCatalogPriceVi(item.cost_price) : "—"}
                    </span>
                  </span>
                  <span>
                    <span className="block text-[11px] text-text-secondary">Giá bán</span>
                    <span className="block text-xs font-bold text-on-surface">
                      {formatCatalogPriceVi(item.current_price)}
                    </span>
                  </span>
                  <span className="text-right">
                    <span className="block text-[11px] text-text-secondary">Lãi / ĐV</span>
                    <span
                      className={cn(
                        "block text-xs font-bold",
                        item.margin_band === "LOSS"
                          ? "text-danger-text"
                          : item.margin_band === "LOW_MARGIN"
                            ? "text-warning-text"
                            : "text-emerald-700",
                      )}
                    >
                      {item.unit_profit != null && item.gross_margin_pct != null
                        ? `${Number(item.unit_profit) >= 0 ? "+" : "−"}${formatCurrencyVnd(Math.abs(Number(item.unit_profit)))} (${formatPercentVi(Math.abs(Number(item.gross_margin_pct)))})`
                        : "—"}
                    </span>
                  </span>
                </span>
              ) : null}

              <span className="grid grid-cols-[1fr_auto] gap-2">
                <span className="rounded-lg border border-border px-3 py-2">
                  <span className="block text-xs text-text-secondary">{storeHead}</span>
                  <StoreStock item={item} storeId={only?.location_id ?? null} />
                </span>
                <span className="rounded-lg border border-border px-3 py-2">
                  <span className="mb-1 flex items-center gap-1 text-xs text-text-secondary">
                    <Warehouse className="h-3.5 w-3.5" aria-hidden="true" />
                    Kho tổng
                  </span>
                  <CentralStock item={item} />
                </span>
              </span>
            </button>
            {canPurchase ? (
              <div className="flex justify-end">
                <Link
                  href={buildQuickReceiptHref(item, only?.location_id ?? null)}
                  className="inline-flex min-h-9 items-center gap-1 rounded-md border border-primary/30 bg-primary-soft px-3.5 text-xs font-semibold text-primary"
                >
                  <PackagePlus className="h-3.5 w-3.5" aria-hidden="true" />
                  + Nhập hàng
                </Link>
              </div>
            ) : null}
          </li>
        ))}
      </ul>
    </>
  );
}
