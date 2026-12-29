"use client";

import Link from "next/link";
import { ArrowRight, CheckCircle2 } from "lucide-react";
import { ProductRankList } from "@/components/analytics/product-rank-list";
import { Panel } from "@/components/charts/chart-parts";
import { RankedBars } from "@/components/charts/ranked-bars";
import { buildDecisionsHref } from "@/components/decisions/policy-helpers";
import { formatCompactVnd, formatNumberVi, formatPercentVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { ProfitOverview } from "@/types/profit";

const NOTHING = "Chưa có mặt hàng nào bán trong kỳ này.";

/** Which goods earn the money, and which ones give it away. */
export function ProductsTab({
  overview,
  category = null,
  canViewDecisions,
  onCategory,
}: {
  overview: ProfitOverview;
  category?: string | null;
  canViewDecisions: boolean;
  /** Left out where the page has no category filter. */
  onCategory?: (category: string) => void;
}) {
  const showProfit = overview.can_view_cost;
  const calm = overview.needs_attention.length === 0;
  const locationId = overview.selected?.location_id ?? null;
  const bars = overview.categories
    .map((row) => {
      const value = (showProfit ? row.gross_profit : row.net_revenue) ?? 0;
      return {
        id: row.category,
        label: row.category,
        value,
        valueText: formatCompactVnd(value),
        note: showProfit
          ? `Biên ${formatPercentVi(row.gross_margin_pct)}`
          : formatPercentVi(row.revenue_share_pct),
      };
    })
    .sort((a, b) => b.value - a.value);
  // One chosen group leaves nothing to compare
  const categories = category ? null : (
    <Panel
      testId="category-profit"
      title={showProfit ? "Đóng góp lãi gộp theo nhóm hàng" : "Doanh thu theo nhóm hàng"}
      note={onCategory ? "Bấm một nhóm để xem riêng mặt hàng của nhóm đó" : undefined}
    >
      <RankedBars
        label={showProfit ? "Lãi gộp theo nhóm hàng" : "Doanh thu theo nhóm hàng"}
        bars={bars}
        color={showProfit ? "var(--chart-profit)" : "var(--chart-revenue)"}
        onSelect={onCategory}
      />
    </Panel>
  );

  if (!showProfit) {
    return (
      <div className="grid gap-4 xl:grid-cols-2">
        {categories}
        <Panel testId="best-sellers" title="Mặt hàng bán chạy nhất">
          {overview.best_sellers.length === 0 ? (
            <p className="text-sm text-text-secondary">{NOTHING}</p>
          ) : (
            <ProductRankList products={overview.best_sellers} measure="revenue" />
          )}
        </Panel>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      {categories}
      {calm ? (
        <p className="flex items-center gap-2 rounded-xl border border-success-border bg-success-bg px-4 py-3 text-sm font-medium text-success-text">
          <CheckCircle2 className="h-5 w-5 shrink-0" aria-hidden="true" />
          Không có mặt hàng nào bán lỗ hoặc lãi quá mỏng trong kỳ này.
        </p>
      ) : null}
      <div className={cn("grid gap-4", !calm && "xl:grid-cols-2")}>
        <Panel testId="top-profit" title="Các mặt hàng mang lại lãi gộp cao nhất">
          {overview.top_profit.length === 0 ? (
            <p className="text-sm text-text-secondary">{NOTHING}</p>
          ) : (
            <ProductRankList products={overview.top_profit} measure="profit" wide={calm} />
          )}
        </Panel>
        {calm ? null : (
          <Panel
            testId="thin-margin"
            className="border-t-4 border-t-danger"
            title="Đang bán lỗ / Biên lợi nhuận mỏng cần xử lý"
            note={
              overview.needs_attention_count > overview.needs_attention.length
                ? `${formatNumberVi(overview.needs_attention_count)} mặt hàng, xem trước ${overview.needs_attention.length} mặt hàng đáng lo nhất`
                : undefined
            }
            actions={
              canViewDecisions ? (
                <Link
                  href={buildDecisionsHref({ locationId, lane: "REVIEW_PRICE" })}
                  className="inline-flex items-center gap-1 rounded text-sm font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  Quyết định giá
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
              ) : undefined
            }
          >
            <ProductRankList
              products={overview.needs_attention}
              measure="margin"
              action={
                canViewDecisions
                  ? {
                      label: "Điều chỉnh giá hoặc dừng nhập",
                      href: (product) =>
                        buildDecisionsHref({ locationId, productId: product.product_id }),
                    }
                  : undefined
              }
            />
          </Panel>
        )}
      </div>
    </div>
  );
}
