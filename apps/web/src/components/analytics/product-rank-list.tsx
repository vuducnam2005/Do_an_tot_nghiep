"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { ProductThumb } from "@/components/products/product-thumb";
import { ChangeBadge } from "@/components/shared/change-badge";
import { formatCurrencyVnd, formatNumberVi, formatPercentVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { ProfitProduct } from "@/types/profit";

export type RankMeasure = "profit" | "margin" | "revenue";

function Figure({ product, measure }: { product: ProfitProduct; measure: RankMeasure }) {
  const profit = product.gross_profit;
  if (measure === "revenue" || profit === null) {
    return (
      <>
        <span className="block text-sm font-bold text-on-surface">
          {formatCurrencyVnd(product.net_revenue)}
        </span>
        <span className="flex items-center justify-end gap-1.5 text-xs text-text-secondary">
          {formatNumberVi(product.units_sold)} đã bán
          <ChangeBadge value={product.growth_pct} />
        </span>
      </>
    );
  }
  const loss = profit < 0;
  return (
    <>
      <span
        className={cn("block text-sm font-bold", loss ? "text-danger-text" : "text-success-text")}
      >
        {loss ? "Lỗ " : ""}
        {formatCurrencyVnd(Math.abs(profit))}
      </span>
      <span
        className={cn(
          "block text-xs",
          measure === "margin" && !loss ? "font-semibold text-warning-text" : "text-text-secondary",
        )}
      >
        Biên {formatPercentVi(product.gross_margin_pct)}
      </span>
    </>
  );
}

/** Products in order of what they earn, or of how little they earn. */
export function ProductRankList({
  products,
  measure,
  action,
  wide = false,
}: {
  products: readonly ProfitProduct[];
  measure: RankMeasure;
  /** A link per product to where it can be put right. */
  action?: { label: string; href: (product: ProfitProduct) => string };
  /** Two columns on a desktop, for a list that has the row to itself. */
  wide?: boolean;
}) {
  return (
    <ol className={cn(wide ? "gap-8 xl:columns-2" : "divide-y divide-border")}>
      {products.map((product, index) => (
        <li
          key={product.product_id}
          className={cn(
            "flex items-center gap-3 py-2.5",
            wide && "break-inside-avoid border-b border-border",
          )}
        >
          <span className="w-5 shrink-0 text-center text-xs font-bold text-text-secondary tabular-nums">
            {index + 1}
          </span>
          <ProductThumb url={product.image_url} alt="" />
          <span className="min-w-0 flex-1">
            <span className="line-clamp-2 text-sm leading-5 font-medium text-on-surface">
              {product.product_name}
            </span>
            {action ? (
              <Link
                href={action.href(product)}
                className="mt-0.5 inline-flex items-center gap-1 rounded text-xs font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                {action.label}
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            ) : (
              <span className="block text-xs text-text-secondary tabular-nums">
                {measure === "revenue"
                  ? product.category
                  : `${formatNumberVi(product.units_sold)} đã bán · Doanh thu ${formatCurrencyVnd(product.net_revenue)}`}
              </span>
            )}
          </span>
          <span className="shrink-0 text-right tabular-nums">
            <Figure product={product} measure={measure} />
          </span>
        </li>
      ))}
    </ol>
  );
}
