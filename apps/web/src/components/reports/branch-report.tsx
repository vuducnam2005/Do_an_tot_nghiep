"use client";

import { BadgePercent, Boxes, Coins, ReceiptText, ShoppingBasket, Undo2, Wallet } from "lucide-react";
import { ProductsTab } from "@/components/analytics/products-tab";
import { ProfitTab } from "@/components/analytics/profit-tab";
import { Panel } from "@/components/charts/chart-parts";
import { DecisionList } from "@/components/decisions/decision-list";
import { StoreStockPanel } from "@/components/reports/stock-panels";
import { ChangeBadge } from "@/components/shared/change-badge";
import { FigureCard, FigureRow } from "@/components/shared/figure-card";
import {
  formatCompactVnd,
  formatCurrencyVnd,
  formatNumberVi,
  formatPercentVi,
} from "@/lib/formatters/retail";
import type { ProfitGrain, ProfitOverview } from "@/types/profit";

function BranchFigures({ overview }: { overview: ProfitOverview }) {
  const { totals, previous } = overview;
  const profit = totals.gross_profit;
  const loss = profit !== null && profit < 0;
  return (
    <FigureRow label="Số liệu chính của cơ sở" five>
      <FigureCard
        hero
        testId="branch-revenue"
        label="Doanh thu thuần"
        icon={Wallet}
        value={formatCurrencyVnd(totals.net_revenue)}
        change={<ChangeBadge value={previous?.net_revenue_growth_pct} />}
        note={previous ? `Kỳ trước ${formatCompactVnd(previous.net_revenue)}` : undefined}
      />
      {overview.can_view_cost ? (
        <>
          <FigureCard
            testId="branch-profit"
            tone={loss ? "red" : "green"}
            strong={profit !== null}
            label={loss ? "Lỗ gộp" : "Lãi gộp"}
            icon={Coins}
            value={profit === null ? "—" : formatCurrencyVnd(Math.abs(profit))}
            change={<ChangeBadge value={previous?.gross_profit_growth_pct} />}
          />
          <FigureCard
            testId="branch-margin"
            tone="violet"
            label="Biên lãi"
            icon={BadgePercent}
            value={formatPercentVi(totals.gross_margin_pct)}
            change={<ChangeBadge value={previous?.margin_change_points} unit="points" />}
          />
        </>
      ) : (
        <>
          <FigureCard
            tone="teal"
            label="Sản lượng bán ra"
            icon={Boxes}
            value={formatNumberVi(totals.units_sold)}
          />
          <FigureCard
            tone="violet"
            label="Trung bình mỗi đơn"
            icon={ShoppingBasket}
            value={totals.aov ? formatCurrencyVnd(Math.round(totals.aov)) : "—"}
          />
        </>
      )}
      <FigureCard
        testId="branch-orders"
        tone="blue"
        label="Số đơn"
        icon={ReceiptText}
        value={formatNumberVi(totals.orders_count)}
        change={<ChangeBadge value={previous?.orders_growth_pct} />}
      />
      <FigureCard
        testId="branch-returns"
        tone="orange"
        label="Tỷ lệ hoàn trả"
        icon={Undo2}
        value={formatPercentVi(totals.return_rate_pct)}
        note={
          totals.returned_revenue ? `Trả ${formatCompactVnd(totals.returned_revenue)}` : undefined
        }
      />
    </FigureRow>
  );
}

/** Everything about one store on one page, in the order a manager reads it. */
export function BranchReport({
  overview,
  canViewStock,
  canViewDecisions,
  onGrain,
}: {
  overview: ProfitOverview;
  canViewStock: boolean;
  canViewDecisions: boolean;
  onGrain: (grain: ProfitGrain) => void;
}) {
  const store = overview.selected;
  if (!store) return null;
  return (
    <div className="space-y-4" data-testid="branch-report">
      <BranchFigures overview={overview} />
      <ProfitTab overview={overview} onGrain={onGrain} />
      <div className="grid gap-4 xl:grid-cols-2">
        {canViewDecisions ? (
          <Panel testId="branch-decisions" title="Việc cần quyết định tại cơ sở">
            <DecisionList
              locationId={store.location_id}
              size={6}
              calm={`${store.location_name} không có việc nào cần quyết định.`}
            />
          </Panel>
        ) : null}
        {canViewStock ? (
          <StoreStockPanel storeId={store.location_id} storeName={store.location_name} />
        ) : null}
      </div>
      <ProductsTab overview={overview} canViewDecisions={canViewDecisions} />
    </div>
  );
}
