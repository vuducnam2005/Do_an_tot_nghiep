"use client";

import Link from "next/link";
import { Bar, BarChart, CartesianGrid, Tooltip, XAxis, YAxis } from "recharts";
import {
  buildForecastingHrefFromAdvisor,
  describeExpiry,
} from "@/components/advisor/advisor-helpers";
import type { AdvisorScope } from "@/components/advisor/advisor-scope";
import type { AdvisorAccess } from "@/components/advisor/advisor-view";
import {
  AXIS_TICK,
  BAR_RADIUS,
  ChartFrame,
  ChartTip,
  GRID,
  HOVER_FILL,
} from "@/components/charts/chart-parts";
import { buildDecisionsHref, formatCover } from "@/components/decisions/policy-helpers";
import { ChangeBadge } from "@/components/shared/change-badge";
import { LoadError } from "@/components/shared/load-state";
import { SideDrawer } from "@/components/ui/side-drawer";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchAdvisorItemDetail } from "@/lib/api/advisor-client";
import {
  formatCompactVnd,
  formatCurrencyVnd,
  formatDateVi,
  formatNumberVi,
  formatPercentVi,
} from "@/lib/formatters/retail";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import type { AdvisorItemDetailResponse, AdvisorTrendPoint } from "@/types/advisor";

function DayTip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: readonly { payload?: AdvisorTrendPoint }[];
}) {
  const day = active ? payload?.[0]?.payload : undefined;
  if (!day) return null;
  return (
    <ChartTip
      title={formatDateVi(day.bucket_start)}
      rows={[
        { label: "Doanh thu", value: formatCurrencyVnd(day.revenue_vnd ?? 0), strong: true },
        { label: "Đã bán", value: formatNumberVi(day.units_sold ?? 0) },
      ]}
    />
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-border px-3 py-2.5">
      <dt className="text-xs text-text-secondary">{label}</dt>
      <dd className="mt-0.5 flex flex-wrap items-center gap-x-2 text-base font-bold text-on-surface tabular-nums">
        {children}
      </dd>
    </div>
  );
}

function ItemBody({ detail }: { detail: AdvisorItemDetailResponse }) {
  const { sales, stock, profitability } = detail;
  const unit = sales.unit ? ` ${sales.unit}` : "";
  return (
    <div className="space-y-5">
      <dl className="grid grid-cols-2 gap-2.5">
        <Fact label="Doanh thu trong kỳ">
          {formatCurrencyVnd(sales.revenue_vnd)}
          <ChangeBadge value={sales.revenue_growth_pct} />
        </Fact>
        <Fact label="Đã bán">
          {formatNumberVi(sales.units_sold)}
          {unit}
          <span className="text-xs font-medium text-text-secondary">
            {formatNumberVi(sales.distinct_orders)} đơn
          </span>
        </Fact>
        <Fact label="Còn bán được">
          {stock ? `${formatNumberVi(stock.sellable_quantity)}${unit}` : "—"}
        </Fact>
        <Fact label="Đủ bán khoảng">
          {stock?.estimated_days_of_cover == null
            ? "Chưa bán trong kỳ"
            : formatCover(stock.estimated_days_of_cover)}
        </Fact>
        {profitability ? (
          <>
            <Fact label="Lãi gộp trong kỳ">
              {profitability.period_gross_profit_vnd === null
                ? "Chưa có giá vốn"
                : formatCurrencyVnd(profitability.period_gross_profit_vnd)}
            </Fact>
            <Fact label="Biên lãi gộp">
              {formatPercentVi(profitability.period_gross_margin_pct)}
              <ChangeBadge value={profitability.margin_delta_pp} unit="points" />
            </Fact>
          </>
        ) : null}
      </dl>
      {sales.units_sold > 0 ? (
        <section>
          <h3 className="mb-2 text-sm font-semibold text-on-surface">Doanh thu từng ngày</h3>
          <ChartFrame height={190} label={`Doanh thu từng ngày của ${sales.product_name}`}>
            <BarChart data={detail.daily_trend} margin={{ top: 4, right: 4, left: 0, bottom: 0 }}>
              <CartesianGrid {...GRID} />
              <XAxis
                dataKey="label"
                tick={AXIS_TICK}
                tickLine={false}
                axisLine={{ stroke: "var(--color-border-strong)" }}
                minTickGap={24}
              />
              <YAxis
                tick={AXIS_TICK}
                tickLine={false}
                axisLine={false}
                width={58}
                tickFormatter={formatCompactVnd}
              />
              <Tooltip cursor={HOVER_FILL} content={<DayTip />} />
              <Bar
                dataKey="revenue_vnd"
                fill="var(--chart-revenue)"
                radius={BAR_RADIUS}
                maxBarSize={18}
                isAnimationActive={false}
              />
            </BarChart>
          </ChartFrame>
        </section>
      ) : null}
      {detail.lots.length > 0 ? (
        <section>
          <h3 className="mb-1 text-sm font-semibold text-on-surface">Lô hàng và hạn dùng</h3>
          <ul className="divide-y divide-border">
            {detail.lots.map((lot) => {
              const expiry = describeExpiry(lot.days_until_expiry);
              return (
                <li
                  key={lot.public_id}
                  className="flex items-center justify-between gap-3 py-2.5 text-sm"
                >
                  <span className="min-w-0">
                    <span className="block font-medium text-on-surface">Lô {lot.lot_code}</span>
                    <span className="block text-xs text-text-secondary">
                      {lot.location_name}
                      {lot.expiry_date ? ` · HSD ${formatDateVi(lot.expiry_date)}` : ""}
                    </span>
                  </span>
                  <span className="shrink-0 text-right tabular-nums">
                    <span className="block font-bold text-on-surface">
                      {formatNumberVi(lot.remaining_quantity)}
                      {unit}
                    </span>
                    <span
                      className={`tone-${expiry.tone} block text-xs font-semibold text-[var(--tone-text)]`}
                    >
                      {expiry.text}
                    </span>
                  </span>
                </li>
              );
            })}
          </ul>
        </section>
      ) : null}
    </div>
  );
}

const LINK =
  "inline-flex h-10 items-center justify-center rounded-lg px-4 text-sm font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary";

/** One product in the period on screen: how it sells, how much is left, which lots expire. */
export function ItemDrawer({
  productId,
  scope,
  access,
  onClose,
}: {
  productId: string | null;
  scope: AdvisorScope;
  access: AdvisorAccess;
  onClose: () => void;
}) {
  const { data, error, reload } = useRequest(
    productId ? `${productId}|${JSON.stringify(scope)}` : null,
    (signal) => fetchAdvisorItemDetail(productId ?? "", { ...scope, category: undefined }, signal),
    "Chưa tải được mặt hàng này. Vui lòng thử lại.",
  );
  useRealtimeDomains(
    ["sales", "commerce_orders", "inventory", "products_pricing", "purchasing_finance"],
    () => reload({ silent: true }),
    { enabled: productId !== null, debounceMs: 300 },
  );
  // The last product stays in memory while the next one loads
  const detail = data?.sales.product_id === productId ? data : null;
  return (
    <SideDrawer
      open={productId !== null}
      onClose={onClose}
      testId="advisor-item"
      title={detail?.sales.product_name ?? "Chi tiết mặt hàng"}
      subtitle={
        detail
          ? [detail.sales.product_code, detail.sales.category, detail.scope.location_name]
              .filter(Boolean)
              .join(" · ")
          : undefined
      }
      footer={
        detail ? (
          <div className="flex flex-wrap justify-end gap-2">
            <Link
              href={buildForecastingHrefFromAdvisor({
                productId: detail.sales.product_id,
                locationId: scope.locationId,
              })}
              className={`${LINK} border border-border-strong text-on-surface hover:bg-surface-subtle`}
            >
              Xem dự báo
            </Link>
            {access.canViewDecisions ? (
              <Link
                href={buildDecisionsHref({
                  locationId: scope.locationId,
                  productId: detail.sales.product_id,
                })}
                className={`${LINK} bg-primary text-on-primary hover:bg-primary-hover`}
              >
                Xem quyết định
              </Link>
            ) : null}
          </div>
        ) : undefined
      }
    >
      {error && !detail ? (
        <LoadError message={error} onRetry={reload} />
      ) : detail ? (
        <ItemBody detail={detail} />
      ) : (
        <div className="space-y-3">
          <Skeleton className="h-36 rounded-lg" />
          <Skeleton className="h-48 rounded-lg" />
        </div>
      )}
    </SideDrawer>
  );
}
