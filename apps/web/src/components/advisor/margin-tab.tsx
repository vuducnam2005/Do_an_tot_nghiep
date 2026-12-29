"use client";

import { CircleCheck, TriangleAlert } from "lucide-react";
import type { AdvisorAccess } from "@/components/advisor/advisor-view";
import { ProductRankList } from "@/components/analytics/product-rank-list";
import { MarginCard, ProfitCard, RevenueCard } from "@/components/analytics/profit-tab";
import { Panel } from "@/components/charts/chart-parts";
import { RankedBars } from "@/components/charts/ranked-bars";
import { buildDecisionsHref } from "@/components/decisions/policy-helpers";
import { FigureCard, FigureRow } from "@/components/shared/figure-card";
import { EmptyNote } from "@/components/shared/load-state";
import { formatCompactVnd, formatNumberVi, formatPercentVi } from "@/lib/formatters/retail";
import type { ProfitOverview } from "@/types/profit";

const TOP = 6;

/** Which categories and products bring the money in, and which let it leak away. */
export function MarginTab({
  overview,
  access,
}: {
  overview: ProfitOverview;
  access: AdvisorAccess;
}) {
  const poor = overview.needs_attention;
  const locationId = overview.selected?.location_id ?? null;
  const categories = overview.categories
    .filter((row) => row.gross_profit !== null)
    .sort((a, b) => (b.gross_profit ?? 0) - (a.gross_profit ?? 0));
  return (
    <div className="space-y-4">
      <FigureRow label="Lãi gộp trong kỳ">
        <RevenueCard overview={overview} />
        <ProfitCard overview={overview} />
        <MarginCard overview={overview} />
        <FigureCard
          testId="margin-poor"
          label="Mặt hàng biên mỏng / lỗ gộp"
          tone={overview.needs_attention_count > 0 ? "red" : "green"}
          strong
          icon={TriangleAlert}
          value={formatNumberVi(overview.needs_attention_count)}
          note={
            overview.needs_attention_count > 0 ? "Cần xem lại giá bán" : "Không có mặt hàng đáng lo"
          }
        />
      </FigureRow>
      <Panel
        testId="advisor-category-profit"
        title="Lãi gộp & Biên lãi theo nhóm hàng"
        note="Xanh là lãi, đỏ là lỗ"
      >
        {categories.length === 0 ? (
          <EmptyNote title="Chưa có giá vốn để tính lãi gộp" />
        ) : (
          <RankedBars
            label="Lãi gộp theo nhóm hàng"
            color="var(--chart-profit)"
            limit={10}
            bars={categories.map((row) => ({
              id: row.category,
              label: row.category,
              value: row.gross_profit ?? 0,
              valueText: formatCompactVnd(row.gross_profit ?? 0),
              note: `Biên ${formatPercentVi(row.gross_margin_pct)}`,
            }))}
          />
        )}
      </Panel>
      <div className="grid gap-4 xl:grid-cols-2">
        <Panel
          testId="advisor-earners"
          title="Mặt hàng sinh lời nhiều nhất"
          className="border-t-4 border-t-success"
        >
          {overview.top_profit.length === 0 ? (
            <EmptyNote title="Chưa có mặt hàng nào có lãi gộp" />
          ) : (
            <RankedBars
              label="Lãi gộp của mặt hàng sinh lời nhất"
              color="var(--chart-profit)"
              bars={overview.top_profit.slice(0, TOP).map((item) => ({
                id: item.product_id,
                label: item.product_name,
                value: item.gross_profit ?? 0,
                valueText: formatCompactVnd(item.gross_profit ?? 0),
                note: `Biên ${formatPercentVi(item.gross_margin_pct)}`,
              }))}
            />
          )}
        </Panel>
        <Panel
          testId="advisor-leaks"
          title="Mặt hàng ăn mòn lợi nhuận"
          className="border-t-4 border-t-danger"
          note={
            overview.needs_attention_count > TOP
              ? `${TOP} mặt hàng đáng lo nhất trong ${formatNumberVi(overview.needs_attention_count)}`
              : undefined
          }
        >
          {poor.length === 0 ? (
            <p className="flex items-center gap-2 py-6 text-sm text-text-secondary">
              <CircleCheck className="h-5 w-5 text-success-text" aria-hidden="true" />
              Không có mặt hàng nào bán lỗ hoặc lãi quá mỏng.
            </p>
          ) : (
            <ProductRankList
              products={poor.slice(0, TOP)}
              measure="margin"
              action={
                access.canViewDecisions
                  ? {
                      label: "Điều chỉnh giá hoặc dừng nhập",
                      href: (product) =>
                        buildDecisionsHref({ locationId, productId: product.product_id }),
                    }
                  : undefined
              }
            />
          )}
        </Panel>
      </div>
    </div>
  );
}
