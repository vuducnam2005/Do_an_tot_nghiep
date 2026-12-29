"use client";

import { useState } from "react";
import { Boxes, TrendingDown, TrendingUp, Wallet } from "lucide-react";
import { LOAD_FAILED, type AdvisorScope } from "@/components/advisor/advisor-scope";
import type { AdvisorAccess } from "@/components/advisor/advisor-view";
import { ItemDrawer } from "@/components/advisor/item-drawer";
import { Panel } from "@/components/charts/chart-parts";
import { PeriodCompareChart } from "@/components/charts/period-compare-chart";
import { RankedBars } from "@/components/charts/ranked-bars";
import { ChangeBadge } from "@/components/shared/change-badge";
import { FigureCard, FigureRow, type Tone } from "@/components/shared/figure-card";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import { describePeriod } from "@/components/shared/period";
import { SearchBox } from "@/components/shared/search-box";
import { Pager } from "@/components/ui/pager";
import { PillTabs } from "@/components/ui/pill-tabs";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchAdvisorSalesTrend } from "@/lib/api/advisor-client";
import {
  formatCompactVnd,
  formatCurrencyVnd,
  formatNumberVi,
  formatPercentVi,
} from "@/lib/formatters/retail";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { useUrlParams } from "@/lib/use-url-params";
import { cn } from "@/lib/utils";
import type { AdvisorSalesProductItem, AdvisorSalesViewMode, SalesTierCode } from "@/types/advisor";
import type { ProfitOverview } from "@/types/profit";

const TIERS: Record<SalesTierCode, { word: string; tone: Tone }> = {
  BEST_SELLER: { word: "Bán tốt", tone: "green" },
  STEADY: { word: "Ổn định", tone: "blue" },
  SLOW_MOVING: { word: "Bán chậm", tone: "amber" },
  NO_SALES_IN_PERIOD: { word: "Chưa bán được", tone: "red" },
  OUT_OF_STOCK_NO_SALES: { word: "Hết hàng", tone: "red" },
  NEW_PRODUCT_OBSERVING: { word: "Hàng mới", tone: "slate" },
  DISCONTINUED: { word: "Ngừng bán", tone: "slate" },
};

/** What the figures say about one product: a clear rise or fall first, else how well it sells. */
export function judgeProduct(item: AdvisorSalesProductItem): { word: string; tone: Tone } {
  const growth = item.revenue_growth_pct;
  const known = item.sales_tier === "BEST_SELLER" || item.sales_tier === "STEADY";
  if (known && growth !== null && growth <= -20) return { word: "Đang giảm", tone: "orange" };
  if (item.sales_tier === "STEADY" && growth !== null && growth >= 20) {
    return { word: "Đang tăng", tone: "teal" };
  }
  return TIERS[item.sales_tier];
}

function Verdict({ item }: { item: AdvisorSalesProductItem }) {
  const { word, tone } = judgeProduct(item);
  return (
    <span
      className={`tone-${tone} inline-flex rounded-full bg-[var(--tone-soft)] px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap text-[var(--tone-text)]`}
    >
      {word}
    </span>
  );
}

const VIEWS: readonly { id: AdvisorSalesViewMode; label: string }[] = [
  { id: "all", label: "Tất cả" },
  { id: "best_sellers", label: "Bán chạy" },
  { id: "rising", label: "Đang tăng" },
  { id: "declining", label: "Đang giảm" },
  { id: "slow_movers", label: "Bán chậm" },
];
const PAGE_SIZE = 10;

function units(item: AdvisorSalesProductItem): string {
  return `${formatNumberVi(item.units_sold)}${item.unit ? ` ${item.unit}` : ""}`;
}

function SalesTable({
  scope,
  onOpen,
}: {
  scope: AdvisorScope;
  onOpen: (productId: string) => void;
}) {
  const [params, update] = useUrlParams();
  const search = params.get("q");
  const [view, setView] = useState<AdvisorSalesViewMode>("all");
  const base = JSON.stringify([scope, view, search]);
  const [paging, setPaging] = useState({ base, page: 1 });
  // A new filter starts at its first page
  const page = paging.base === base ? paging.page : 1;
  const { data, error, loading, reload } = useRequest(
    `${base}|${page}`,
    (signal) =>
      fetchAdvisorSalesTrend(
        { ...scope, viewMode: view, search: search ?? undefined, page, pageSize: PAGE_SIZE },
        signal,
      ),
    LOAD_FAILED,
    "advisor-sales",
  );
  useRealtimeDomains(
    ["sales", "commerce_orders", "purchasing_finance", "products_pricing", "org_ops"],
    () => reload({ silent: true }),
    { debounceMs: 300 },
  );
  const head = "px-3 py-2.5 font-semibold whitespace-nowrap";
  return (
    <Panel testId="advisor-sales-table" title="Tra cứu mặt hàng">
      <div className="flex flex-wrap items-center gap-3">
        <PillTabs
          label="Nhóm mặt hàng"
          active={view}
          onSelect={setView}
          tabs={VIEWS.map((option) => {
            const count = data?.view_mode_counts?.[option.id];
            return {
              id: option.id,
              label:
                count === undefined ? option.label : `${option.label} (${formatNumberVi(count)})`,
            };
          })}
        />
        <SearchBox
          className="grow basis-60 sm:max-w-xs sm:ml-auto"
          value={search}
          onCommit={(q) => update({ q })}
          placeholder="Tìm tên hoặc mã hàng"
        />
      </div>
      {error ? <LoadError className="mt-3" message={error} onRetry={reload} /> : null}
      {!data ? (
        error ? null : (
          <Skeleton className="mt-3 h-80 rounded-lg" />
        )
      ) : data.items.length === 0 ? (
        <EmptyNote className="mt-3" title="Không có mặt hàng nào phù hợp" />
      ) : (
        <div className={cn("mt-2 transition-opacity", loading && "opacity-60")}>
          <div className="rda-table-container hidden md:block">
            <div className="rda-table-scroll">
              <table className="rda-table w-full text-left text-sm">
                <thead className="border-b border-border text-xs text-text-secondary">
                  <tr>
                    <th className={cn(head, "col-fluid")}>Sản phẩm</th>
                    <th className={cn(head, "col-hug text-right")}>Doanh thu</th>
                    <th className={cn(head, "col-hug text-right")}>Lượng bán</th>
                    <th className={cn(head, "col-hug text-right")}>So với kỳ trước</th>
                    <th className={cn(head, "col-hug")}>Nhận định</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border tabular-nums">
                  {data.items.map((item) => (
                    <tr key={item.product_id} className="hover:bg-surface-subtle">
                      <td className="col-fluid px-3 py-2.5">
                        <button
                          type="button"
                          onClick={() => onOpen(item.product_id)}
                          className="block w-full cursor-pointer rounded text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          <span className="line-clamp-2 font-semibold text-on-surface hover:text-primary">
                            {item.product_name}
                          </span>
                          <span className="block text-xs text-text-secondary">
                            {[item.product_code, item.category].filter(Boolean).join(" · ")}
                          </span>
                        </button>
                      </td>
                      <td className="col-hug px-3 py-2.5 text-right font-semibold text-on-surface">
                        {formatCurrencyVnd(item.revenue_vnd)}
                      </td>
                      <td className="col-hug px-3 py-2.5 text-right text-on-surface">{units(item)}</td>
                      <td className="col-hug px-3 py-2.5 text-right">
                        {item.revenue_growth_pct === null ? (
                          <span className="text-text-secondary">—</span>
                        ) : (
                          <ChangeBadge value={item.revenue_growth_pct} />
                        )}
                      </td>
                      <td className="col-hug px-3 py-2.5">
                        <Verdict item={item} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          <ul className="divide-y divide-border md:hidden">
            {data.items.map((item) => (
              <li key={item.product_id}>
                <button
                  type="button"
                  onClick={() => onOpen(item.product_id)}
                  className="w-full cursor-pointer space-y-1.5 px-1 py-3 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <span className="block text-sm leading-5 font-semibold text-on-surface">
                    {item.product_name}
                  </span>
                  <span className="flex flex-wrap items-center gap-2 text-sm tabular-nums">
                    <span className="font-bold text-on-surface">
                      {formatCurrencyVnd(item.revenue_vnd)}
                    </span>
                    <ChangeBadge value={item.revenue_growth_pct} />
                    <span className="text-xs text-text-secondary">{units(item)}</span>
                    <span className="ml-auto">
                      <Verdict item={item} />
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <Pager
            page={data.page}
            pages={data.total_pages}
            onPage={(next) => setPaging({ base, page: next })}
          />
        </div>
      )}
    </Panel>
  );
}

/** What sells, what slows down, and how this period compares with the one before. */
export function SalesTab({
  scope,
  overview,
  access,
}: {
  scope: AdvisorScope;
  overview: ProfitOverview;
  access: AdvisorAccess;
}) {
  const [openId, setOpenId] = useState<string | null>(null);
  const { data, error, reload } = useRequest(
    JSON.stringify(scope),
    (signal) => fetchAdvisorSalesTrend({ ...scope, pageSize: 1 }, signal),
    LOAD_FAILED,
    "advisor-sales-summary",
  );
  useRealtimeDomains(
    ["sales", "commerce_orders", "purchasing_finance", "products_pricing", "org_ops"],
    () => reload({ silent: true }),
    { debounceMs: 300 },
  );
  const counts = data?.view_mode_counts;
  const totals = overview.totals;
  return (
    <div className="space-y-4">
      <FigureRow label="Sức bán trong kỳ">
        <FigureCard
          hero
          label="Doanh thu trong kỳ"
          icon={Wallet}
          value={formatCurrencyVnd(totals.net_revenue)}
          change={<ChangeBadge value={overview.previous?.net_revenue_growth_pct} />}
          note={describePeriod(overview.period)}
        />
        <FigureCard
          label="Tổng sản lượng bán"
          tone="blue"
          icon={Boxes}
          value={formatNumberVi(totals.units_sold)}
          note={`Trong ${formatNumberVi(totals.orders_count)} đơn hàng`}
        />
        <FigureCard
          label="Mặt hàng tăng trưởng"
          tone="green"
          strong
          icon={TrendingUp}
          loading={!data && !error}
          value={counts ? formatNumberVi(counts.rising) : "—"}
          note="Doanh thu cao hơn kỳ trước"
        />
        <FigureCard
          label="Mặt hàng sụt giảm"
          tone="orange"
          strong
          icon={TrendingDown}
          loading={!data && !error}
          value={counts ? formatNumberVi(counts.declining) : "—"}
          note={counts ? `Thêm ${formatNumberVi(counts.slow_movers)} mặt hàng bán chậm` : undefined}
        />
      </FigureRow>

      <Panel
        testId="advisor-sales-compare"
        title="Nhịp bán kỳ này so với kỳ trước"
        note={
          overview.comparison_period
            ? `Kỳ trước: ${describePeriod(overview.comparison_period)}`
            : "Chưa có kỳ trước để so sánh"
        }
      >
        <PeriodCompareChart points={overview.points} />
      </Panel>

      {error && !data ? <LoadError message={error} onRetry={reload} /> : null}
      <div className="grid gap-4 xl:grid-cols-2">
        <Panel testId="advisor-best" title="8 mặt hàng bán chạy nhất, dẫn dắt doanh thu">
          {data ? (
            <RankedBars
              label="Mặt hàng bán chạy"
              onSelect={setOpenId}
              bars={data.top_chart_items.slice(0, 8).map((item) => ({
                id: item.product_id,
                label: item.product_name,
                value: item.revenue_vnd,
                valueText: formatCompactVnd(item.revenue_vnd),
                note: units(item),
              }))}
            />
          ) : (
            <Skeleton className="h-80 rounded-lg" />
          )}
        </Panel>
        <Panel
          testId="advisor-drops"
          title="8 mặt hàng giảm mạnh nhất, cần chú ý"
          note="Xếp theo số tiền giảm so với kỳ trước"
        >
          {!data ? (
            <Skeleton className="h-80 rounded-lg" />
          ) : data.largest_drops.length === 0 ? (
            <EmptyNote title="Không có mặt hàng nào giảm so với kỳ trước" />
          ) : (
            <RankedBars
              label="Mặt hàng giảm doanh thu"
              color="var(--chart-cogs)"
              onSelect={setOpenId}
              bars={data.largest_drops.map((item) => {
                const lost = (item.previous_revenue_vnd ?? 0) - item.revenue_vnd;
                return {
                  id: item.product_id,
                  label: item.product_name,
                  value: lost,
                  valueText: `−${formatCompactVnd(lost)}`,
                  note:
                    item.revenue_growth_pct === null
                      ? undefined
                      : `Giảm ${formatPercentVi(Math.abs(item.revenue_growth_pct))}`,
                };
              })}
            />
          )}
        </Panel>
      </div>

      <SalesTable scope={scope} onOpen={setOpenId} />
      <ItemDrawer
        productId={openId}
        scope={scope}
        access={access}
        onClose={() => setOpenId(null)}
      />
    </div>
  );
}
