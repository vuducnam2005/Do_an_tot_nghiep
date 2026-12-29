"use client";

import {
  BadgePercent,
  Boxes,
  Coins,
  PackageMinus,
  ReceiptText,
  ShoppingBasket,
  Wallet,
} from "lucide-react";
import { Panel } from "@/components/charts/chart-parts";
import { ProfitBreakdownChart } from "@/components/charts/profit-breakdown-chart";
import { ProfitBridgeChart } from "@/components/charts/profit-bridge-chart";
import { RevenueProfitTrend } from "@/components/charts/revenue-profit-trend";
import { ChangeBadge } from "@/components/shared/change-badge";
import { FigureCard, FigureRow } from "@/components/shared/figure-card";
import { describePeriod } from "@/components/shared/period";
import { Segmented } from "@/components/ui/segmented";
import {
  formatCompactVnd,
  formatCurrencyVnd,
  formatNumberVi,
  formatPercentVi,
} from "@/lib/formatters/retail";
import type { ProfitGrain, ProfitOverview } from "@/types/profit";

const GRAINS: readonly { value: ProfitGrain; label: string }[] = [
  { value: "day", label: "Ngày" },
  { value: "week", label: "Tuần" },
  { value: "month", label: "Tháng" },
];

/** Net revenue, the first card of every money row. */
export function RevenueCard({ overview }: { overview: ProfitOverview | null }) {
  const totals = overview?.totals;
  const returned = totals?.returned_revenue ?? null;
  return (
    <FigureCard
      hero
      testId="pnl-revenue"
      label="Doanh thu thuần"
      icon={Wallet}
      loading={!totals}
      value={totals ? formatCurrencyVnd(totals.net_revenue) : null}
      change={<ChangeBadge value={overview?.previous?.net_revenue_growth_pct} />}
      note={
        returned === null || !totals
          ? "Đã trừ hàng trả và giảm trừ"
          : `Bán ${formatCompactVnd(totals.revenue)}, trừ hàng trả ${formatCompactVnd(returned)}`
      }
    />
  );
}

export function ProfitCard({ overview }: { overview: ProfitOverview | null }) {
  const profit = overview?.totals.gross_profit ?? null;
  const previous = overview?.previous;
  const loss = profit !== null && profit < 0;
  return (
    <FigureCard
      testId="pnl-profit"
      tone={loss ? "red" : "green"}
      strong={profit !== null}
      label={loss ? "Lỗ gộp thực hiện" : "Lãi gộp thực hiện"}
      icon={Coins}
      loading={!overview}
      value={profit === null ? "—" : formatCurrencyVnd(Math.abs(profit))}
      change={<ChangeBadge value={previous?.gross_profit_growth_pct} />}
      note={
        previous?.gross_profit == null
          ? "Chưa có kỳ trước để so sánh"
          : `Kỳ trước ${formatCompactVnd(previous.gross_profit)}`
      }
    />
  );
}

export function MarginCard({ overview }: { overview: ProfitOverview | null }) {
  const previous = overview?.previous;
  return (
    <FigureCard
      testId="pnl-margin"
      tone={(overview?.totals.gross_profit ?? 0) < 0 ? "red" : "violet"}
      label="Biên lợi nhuận gộp"
      icon={BadgePercent}
      loading={!overview}
      value={formatPercentVi(overview?.totals.gross_margin_pct)}
      change={<ChangeBadge value={previous?.margin_change_points} unit="points" />}
      note={
        previous?.gross_margin_pct == null
          ? undefined
          : `Kỳ trước ${formatPercentVi(previous.gross_margin_pct)}`
      }
    />
  );
}

/** The gross profit statement in four figures; without cost permission, the sales side only. */
export function ProfitFigureRow({ overview }: { overview: ProfitOverview | null }) {
  const totals = overview?.totals;
  if (overview?.can_view_cost === false) {
    return (
      <FigureRow label="Kết quả bán hàng">
        <RevenueCard overview={overview} />
        <FigureCard
          testId="sales-orders"
          tone="blue"
          label="Đơn hàng hoàn tất"
          icon={ReceiptText}
          value={formatNumberVi(overview.totals.orders_count)}
          change={<ChangeBadge value={overview.previous?.orders_growth_pct} />}
        />
        <FigureCard
          testId="sales-units"
          tone="teal"
          label="Sản lượng bán ra"
          icon={Boxes}
          value={formatNumberVi(overview.totals.units_sold)}
        />
        <FigureCard
          testId="sales-basket"
          tone="violet"
          label="Giá trị trung bình mỗi đơn"
          icon={ShoppingBasket}
          value={overview.totals.aov ? formatCurrencyVnd(Math.round(overview.totals.aov)) : "—"}
        />
      </FigureRow>
    );
  }
  const covered = totals?.cost_coverage_pct ?? null;
  return (
    <FigureRow label="Kết quả kinh doanh gộp">
      <RevenueCard overview={overview} />
      <FigureCard
        testId="pnl-cogs"
        tone="amber"
        label="Tổng giá vốn hàng bán"
        icon={PackageMinus}
        loading={!totals}
        value={totals?.cogs == null ? "—" : formatCurrencyVnd(totals.cogs)}
        note={
          covered === null
            ? "Chưa có giá vốn để tính"
            : covered >= 99.95
              ? "Đủ giá vốn cho toàn bộ hàng đã bán"
              : `Có giá vốn cho ${formatPercentVi(covered)} doanh thu`
        }
      />
      <ProfitCard overview={overview} />
      <MarginCard overview={overview} />
    </FigureRow>
  );
}

/** Money in, cost of the goods, gross profit: over time, and as one chain of steps. */
export function ProfitTab({
  overview,
  onGrain,
}: {
  overview: ProfitOverview;
  onGrain: (grain: ProfitGrain) => void;
}) {
  const place = overview.selected?.location_name ?? "Toàn chuỗi";
  const note = `${place} · ${describePeriod(overview.period)}`;
  const grains = (
    <Segmented label="Gộp theo" options={GRAINS} value={overview.grain} onChange={onGrain} />
  );
  if (!overview.can_view_cost) {
    return (
      <Panel testId="sales-trend" title="Diễn biến Doanh thu" note={note} actions={grains}>
        <RevenueProfitTrend points={overview.points} showProfit={false} height={340} />
      </Panel>
    );
  }
  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
      <Panel
        testId="profit-breakdown"
        title="Diễn biến Doanh thu, Giá vốn & Lãi gộp"
        note={note}
        actions={grains}
      >
        <ProfitBreakdownChart points={overview.points} height={330} />
      </Panel>
      <Panel
        testId="profit-bridge"
        title={
          (overview.totals.gross_profit ?? 0) < 0
            ? "Lỗ gộp kinh doanh hàng hóa"
            : "Lãi gộp kinh doanh hàng hóa"
        }
        note="Từ tiền bán hàng đến phần còn lại sau giá vốn; chưa trừ mặt bằng, lương, điện nước"
      >
        <ProfitBridgeChart totals={overview.totals} height={340} />
      </Panel>
    </div>
  );
}
