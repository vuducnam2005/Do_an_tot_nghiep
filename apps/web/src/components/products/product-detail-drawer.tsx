"use client";

import Link from "next/link";
import { ArrowLeftRight, Lightbulb, PackagePlus, Pencil, Store, Warehouse } from "lucide-react";
import { formatCatalogPriceVi } from "@/components/products/product-helpers";
import { ProductThumb } from "@/components/products/product-thumb";
import { stockTone, stockWord } from "@/components/products/stock-look";
import { LoadError } from "@/components/shared/load-state";
import { Button } from "@/components/ui/button";
import { SideDrawer } from "@/components/ui/side-drawer";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchProductDetail } from "@/lib/api/client";
import { formatCurrencyVnd, formatDateVi, formatNumberVi, formatPercentVi } from "@/lib/formatters/retail";
import { useRequest } from "@/lib/use-request";
import { cn } from "@/lib/utils";
import type { ProductSummaryItem } from "@/types/products";

const LINK =
  "inline-flex h-11 flex-1 items-center justify-center gap-2 rounded-lg px-4 text-sm font-semibold whitespace-nowrap focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2";

function PriceCard({ item, showCost }: { item: ProductSummaryItem; showCost: boolean }) {
  const margin = item.gross_margin_pct;
  const profit = item.unit_profit != null ? Number(item.unit_profit) : null;
  const loss = item.margin_band === "LOSS" || (profit !== null && profit <= 0);
  const tone = loss ? "tone-red" : item.margin_band === "LOW_MARGIN" ? "tone-amber" : "tone-green";
  const cells: { label: string; value: string; strong?: boolean; muted?: boolean }[] = [];
  if (showCost && item.cost_price) {
    cells.push({ label: "Giá nhập (Vốn)", value: formatCatalogPriceVi(item.cost_price), muted: true });
  }
  cells.push({ label: "Giá bán", value: formatCatalogPriceVi(item.current_price) });
  if (showCost && item.cost_price && profit !== null && margin != null) {
    cells.push({
      label: loss ? "Lỗ gộp / ĐV" : "Lãi gộp / ĐV",
      value: `${profit >= 0 ? "+" : "−"}${formatCurrencyVnd(Math.abs(profit))}`,
      strong: true,
    });
    cells.push({ label: "Biên lãi (%)", value: formatPercentVi(margin), strong: true });
  }
  return (
    <section
      aria-label="Cấu trúc giá nhập, giá bán và lãi mỗi đơn vị"
      data-testid="product-price-structure-card"
      className={cn(tone, "space-y-3 rounded-xl border border-border bg-surface-subtle/40 p-4")}
    >
      <p className="text-xs font-semibold text-text-secondary">
        {showCost ? "Cấu trúc Giá nhập – Giá bán – Lãi mỗi đơn vị" : "Giá bán hiện hành"}
      </p>
      <div className={cn("grid grid-cols-2 gap-x-4 gap-y-3", showCost ? "sm:grid-cols-4" : "sm:grid-cols-2")}>
        {cells.map((cell) => (
          <div key={cell.label}>
            <p className="text-xs text-text-secondary">{cell.label}</p>
            <p
              className={cn(
                "mt-0.5 text-lg font-bold tabular-nums whitespace-nowrap",
                cell.strong
                  ? "text-[var(--tone-text)]"
                  : cell.muted
                    ? "text-slate-600"
                    : "text-on-surface",
              )}
            >
              {cell.value}
            </p>
          </div>
        ))}
      </div>
    </section>
  );
}

function StockBar({
  icon: Icon,
  name,
  units,
  unit,
  share,
  tone,
  note,
}: {
  icon: typeof Store;
  name: string;
  units: number;
  unit: string | null | undefined;
  share: number;
  tone: string;
  note: string;
}) {
  return (
    <li className={cn(`tone-${tone}`, "space-y-1.5")}>
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span className="flex min-w-0 items-center gap-2 font-medium text-on-surface">
          <Icon className="h-4 w-4 shrink-0 self-center text-text-secondary" aria-hidden="true" />
          <span className="truncate">{name}</span>
        </span>
        <span className="shrink-0 tabular-nums">
          <span className="mr-2 text-xs font-semibold text-[var(--tone-text)]">{note}</span>
          <span className="text-base font-bold text-on-surface">{formatNumberVi(units)}</span>{" "}
          <span className="text-xs text-text-secondary">{unit}</span>
        </span>
      </div>
      <div className="h-2.5 rounded-full bg-surface-subtle" aria-hidden="true">
        <div
          className="h-full rounded-full bg-[var(--tone)]"
          style={{ width: `${units > 0 ? Math.max(share * 100, 1.5) : 0}%` }}
        />
      </div>
    </li>
  );
}

/** Price, and where the stock lies: the central warehouse above every store this account may see. */
export function ProductDetailDrawer({
  productId,
  storeId,
  showCost,
  canWrite,
  canTransfer,
  canPurchase = false,
  canViewDecisions,
  refresh,
  onClose,
  onEdit,
}: {
  productId: string;
  storeId: string | null;
  showCost: boolean;
  canWrite: boolean;
  canTransfer: boolean;
  canPurchase?: boolean;
  canViewDecisions: boolean;
  /** Goes up when the product was saved, so the drawer shows the new values. */
  refresh: number;
  onClose: () => void;
  onEdit: (item: ProductSummaryItem) => void;
}) {
  const { data, error, reload } = useRequest(
    `${productId}|${refresh}`,
    (signal) => fetchProductDetail(productId, signal),
    "Chưa tải được chi tiết sản phẩm. Vui lòng thử lại.",
  );
  const item = data?.product;
  const largest = item
    ? Math.max(1, item.central_stock_units ?? 0, ...item.store_stock.map((stock) => stock.units))
    : 1;
  // The store that needs the goods most, unless one is already chosen
  const target =
    storeId ??
    item?.store_stock.filter((stock) => stock.is_short).sort((a, b) => a.units - b.units)[0]
      ?.location_id;
  const query = (extra: Record<string, string | undefined>) =>
    new URLSearchParams(
      Object.entries(extra).filter((pair): pair is [string, string] => Boolean(pair[1])),
    ).toString();

  return (
    <SideDrawer
      open
      title={item?.product_name ?? "Chi tiết sản phẩm"}
      subtitle={
        item
          ? [item.product_code || item.external_product_id, item.category, item.pack_spec || item.unit]
              .filter(Boolean)
              .join(" · ")
          : undefined
      }
      onClose={onClose}
      testId="product-detail"
      footer={
        item && (canPurchase || canTransfer || canViewDecisions) ? (
          <div className="flex flex-wrap gap-2">
            {canPurchase ? (
              <Link
                href={`/purchasing?${query({
                  quickReceipt: "1",
                  productId: item.external_product_id,
                  locationId: target,
                })}`}
                data-testid="product-drawer-quick-receive"
                className={cn(LINK, "bg-primary text-on-primary hover:bg-primary-hover")}
              >
                <PackagePlus className="h-4 w-4" aria-hidden="true" />
                + Nhập hàng
              </Link>
            ) : null}
            {canTransfer ? (
              <Link
                href={`/inventory?${query({
                  tab: "transfers",
                  new: "1",
                  product_id: item.external_product_id,
                  to: target,
                })}`}
                data-testid="product-transfer"
                className={cn(
                  LINK,
                  canPurchase
                    ? "border border-border-strong bg-surface text-on-surface hover:border-primary"
                    : "bg-primary text-on-primary hover:bg-primary-hover",
                )}
              >
                <ArrowLeftRight className="h-4 w-4" aria-hidden="true" />
                Lập điều chuyển
              </Link>
            ) : null}
            {canViewDecisions ? (
              <Link
                href={`/decisions?${query({
                  product_id: item.external_product_id,
                  location_id: storeId ?? undefined,
                })}`}
                className={cn(
                  LINK,
                  canPurchase || canTransfer
                    ? "border border-border-strong bg-surface text-on-surface hover:border-primary"
                    : "bg-primary text-on-primary hover:bg-primary-hover",
                )}
              >
                <Lightbulb className="h-4 w-4" aria-hidden="true" />
                Đề xuất bổ sung hàng
              </Link>
            ) : null}
          </div>
        ) : undefined
      }
    >
      {error && !item ? (
        <LoadError message={error} onRetry={reload} />
      ) : !item || !data ? (
        <div className="space-y-4">
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-64 rounded-xl" />
        </div>
      ) : (
        <div className="space-y-5">
          <div className="flex items-center gap-4">
            <ProductThumb
              url={item.primary_image_url ?? item.primary_thumbnail_url}
              alt={item.primary_image_alt ?? item.product_name}
              size="xl"
            />
            <div className="min-w-0 flex-1 text-sm text-text-secondary">
              {item.brand_name ? <p>Thương hiệu: {item.brand_name}</p> : null}
              {item.barcode ? <p className="tabular-nums">Mã vạch: {item.barcode}</p> : null}
              <p className="tabular-nums">
                Đã bán: {formatNumberVi(data.sales_link.linked_quantity_sold)} {item.unit}
                {data.sales_link.last_sold_date
                  ? `, gần nhất ${formatDateVi(data.sales_link.last_sold_date)}`
                  : ""}
              </p>
            </div>
            {canWrite ? (
              <Button variant="outline" onClick={() => onEdit(item)} data-testid="product-edit">
                <Pencil className="h-4 w-4" aria-hidden="true" />
                Sửa
              </Button>
            ) : null}
          </div>

          <PriceCard item={item} showCost={showCost} />

          <section aria-label="Phân bổ tồn kho" className="rounded-xl border border-border p-4">
            <h3 className="mb-3.5 text-sm font-semibold text-on-surface">Phân bổ tồn kho</h3>
            <ul className="space-y-4">
              {item.central_stock_units === null ? null : (
                <StockBar
                  icon={Warehouse}
                  name={item.central_stock_name ?? "Kho tổng"}
                  units={item.central_stock_units}
                  unit={item.unit}
                  share={item.central_stock_units / largest}
                  tone="blue"
                  note={item.central_stock_units > 0 ? "" : "Hết hàng"}
                />
              )}
              {item.store_stock.map((stock) => (
                <StockBar
                  key={stock.location_id}
                  icon={Store}
                  name={stock.location_name}
                  units={stock.units}
                  unit={item.unit}
                  share={stock.units / largest}
                  tone={stockTone(stock)}
                  note={stockWord(stock)}
                />
              ))}
            </ul>
          </section>
        </div>
      )}
    </SideDrawer>
  );
}
