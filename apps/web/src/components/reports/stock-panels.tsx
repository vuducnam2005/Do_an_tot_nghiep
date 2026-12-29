"use client";

import Link from "next/link";
import { ArrowRight, Boxes, CheckCircle2, TrendingUp, TriangleAlert, Warehouse } from "lucide-react";
import { Panel } from "@/components/charts/chart-parts";
import { RankedBars } from "@/components/charts/ranked-bars";
import { RevenueProfitTrend } from "@/components/charts/revenue-profit-trend";
import { ProductThumb } from "@/components/products/product-thumb";
import { stockTone } from "@/components/products/stock-look";
import { FigureCard, FigureRow } from "@/components/shared/figure-card";
import { LoadError } from "@/components/shared/load-state";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchProducts, fetchScopedForecastLatest } from "@/lib/api/client";
import {
  formatCompactVnd,
  formatCurrencyVnd,
  formatNumberVi,
  formatForecastDateRangeVi,
} from "@/lib/formatters/retail";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import type { ProfitPoint } from "@/types/profit";

const STOCK_FAILED = "Chưa tải được tồn kho. Vui lòng thử lại.";
const RECENT_DAYS = 14;

/** Stock of the warehouse and the stores beside the coming week's expected revenue. */
export function StockAndForecast({
  points,
  canViewForecast,
}: {
  points: readonly ProfitPoint[];
  canViewForecast: boolean;
}) {
  const stock = useRequest(
    "chain",
    (signal) => fetchProducts({ pageSize: 1 }, signal),
    STOCK_FAILED,
  );
  const forecast = useRequest(
    canViewForecast ? "chain" : null,
    (signal) => fetchScopedForecastLatest({ scopeType: "overall" }, signal),
    "Chưa tải được dự báo. Vui lòng thử lại.",
  );
  useRealtimeDomains(
    ["inventory", "products_pricing", "sales", "commerce_orders", "purchasing_finance", "decisions_alerts"],
    () => {
      stock.reload({ silent: true });
      forecast.reload({ silent: true });
    },
    { debounceMs: 300 },
  );
  const summary = stock.data?.summary;
  const stores = stock.data?.stores ?? [];
  const coming = forecast.data?.status === "READY" ? forecast.data.predictions : [];
  const expected = coming.reduce((sum, point) => sum + point.predicted_value, 0);
  const waiting = !summary;
  if (stock.error && !stock.data) return <LoadError message={stock.error} onRetry={stock.reload} />;
  return (
    <div className="space-y-4">
      <FigureRow label="Tồn kho và dự báo">
        <FigureCard
          label="Tồn tại Kho tổng"
          tone="blue"
          icon={Warehouse}
          loading={waiting}
          value={
            summary?.central_sellable_units == null
              ? "—"
              : formatNumberVi(summary.central_sellable_units)
          }
          note="Đơn vị có thể chuyển đi"
        />
        <FigureCard
          label={`Tồn tại ${stores.length || 5} cơ sở`}
          tone="teal"
          icon={Boxes}
          loading={waiting}
          value={summary ? formatNumberVi(summary.store_sellable_units) : null}
          note="Đơn vị đang bán được"
        />
        <FigureCard
          label="Mặt hàng sắp hết / hết hàng"
          tone="red"
          strong
          icon={TriangleAlert}
          loading={waiting}
          value={summary ? formatNumberVi(summary.short_at_stores_count) : null}
          note="Tại ít nhất một cơ sở"
        />
        {canViewForecast ? (
          <FigureCard
            label={`Dự báo ${coming.length || 7} ngày tới`}
            tone="violet"
            icon={TrendingUp}
            loading={!forecast.data && !forecast.error}
            value={coming.length > 0 ? formatCurrencyVnd(Math.round(expected)) : "—"}
            note={
              coming.length > 0
                ? `${formatForecastDateRangeVi(coming[0].date, coming[coming.length - 1].date)}, khoảng ${formatCompactVnd(expected / coming.length)}/ngày`
                : "Chưa có dự báo cho kỳ này"
            }
          />
        ) : null}
      </FigureRow>
      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Tồn kho từng cơ sở">
          {waiting ? (
            <Skeleton className="h-64 rounded-lg" />
          ) : (
            <RankedBars
              label="Tồn kho từng cơ sở"
              color="var(--chart-forecast)"
              bars={[...stores]
                .sort((a, b) => b.units - a.units)
                .map((store) => ({
                  id: store.location_id,
                  label: store.location_name,
                  value: store.units,
                  valueText: formatNumberVi(store.units),
                  note:
                    store.short_count > 0
                      ? `${formatNumberVi(store.short_count)} mặt hàng sắp hết`
                      : "Đủ hàng",
                }))}
            />
          )}
        </Panel>
        {canViewForecast ? (
          <Panel title="Doanh thu gần đây & dự báo">
            {forecast.error && !forecast.data ? (
              <LoadError message={forecast.error} onRetry={forecast.reload} />
            ) : (
              <RevenueProfitTrend
                points={points.slice(-RECENT_DAYS)}
                forecast={coming}
                showProfit={false}
                height={260}
              />
            )}
          </Panel>
        ) : null}
      </div>
    </div>
  );
}

/** What one store is short of, with what the warehouse still holds of it. */
export function StoreStockPanel({ storeId, storeName }: { storeId: string; storeName: string }) {
  const { data, error, reload } = useRequest(
    storeId,
    (signal) =>
      fetchProducts(
        { locationId: storeId, stockLevel: "NEEDS_STOCK", sort: "stock_asc", pageSize: 6 },
        signal,
      ),
    STOCK_FAILED,
  );
  useRealtimeDomains(
    ["inventory", "products_pricing", "sales", "commerce_orders", "purchasing_finance"],
    () => reload({ silent: true }),
    { debounceMs: 300 },
  );
  return (
    <Panel testId="store-stock" title="Tồn kho cơ sở cạnh Kho tổng">
      {error && !data ? (
        <LoadError message={error} onRetry={reload} />
      ) : !data ? (
        <Skeleton className="h-64 rounded-lg" />
      ) : (
        <div className="space-y-3">
          <dl className="grid grid-cols-3 gap-3 text-sm">
            <div>
              <dt className="text-xs text-text-secondary">Tồn tại cơ sở</dt>
              <dd className="text-lg font-bold text-on-surface tabular-nums">
                {formatNumberVi(data.summary.store_sellable_units)}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-text-secondary">Tồn Kho tổng</dt>
              <dd className="text-lg font-bold text-on-surface tabular-nums">
                {data.summary.central_sellable_units === null
                  ? "—"
                  : formatNumberVi(data.summary.central_sellable_units)}
              </dd>
            </div>
            <div className="tone-red">
              <dt className="text-xs text-text-secondary">Sắp hết / hết hàng</dt>
              <dd className="text-lg font-bold text-[var(--tone-text)] tabular-nums">
                {formatNumberVi(data.summary.short_at_stores_count)}
              </dd>
            </div>
          </dl>
          {data.items.length === 0 ? (
            <p className="flex items-center gap-2 text-sm text-text-secondary">
              <CheckCircle2 className="h-5 w-5 text-success-text" aria-hidden="true" />
              {storeName} không thiếu mặt hàng nào.
            </p>
          ) : (
            <table className="w-full text-sm">
              <thead className="border-b border-border text-xs text-text-secondary">
                <tr>
                  <th className="py-2 pr-2 text-left font-semibold">Mặt hàng sắp hết</th>
                  <th className="w-20 py-2 pl-2 text-right font-semibold">Cơ sở</th>
                  <th className="w-20 py-2 pl-2 text-right font-semibold">Kho tổng</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {data.items.map((item) => {
                  const own = item.store_stock.find((stock) => stock.location_id === storeId);
                  return (
                    <tr key={item.product_id}>
                      <td className="py-2 pr-2">
                        <span className="flex items-center gap-2.5">
                          <ProductThumb url={item.primary_thumbnail_url} alt="" size="sm" />
                          <span className="line-clamp-2 leading-5 text-on-surface">
                            {item.product_name}
                          </span>
                        </span>
                      </td>
                      <td
                        className={`tone-${own ? stockTone(own) : "slate"} py-2 pl-2 text-right font-bold text-[var(--tone-text)] tabular-nums`}
                      >
                        {own ? formatNumberVi(own.units) : "—"}
                      </td>
                      <td className="py-2 pl-2 text-right text-on-surface tabular-nums">
                        {item.central_stock_units === null
                          ? "—"
                          : formatNumberVi(item.central_stock_units)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
          <Link
            href={`/products?location_id=${encodeURIComponent(storeId)}`}
            className="inline-flex items-center gap-1.5 rounded text-sm font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            Xem toàn bộ tồn kho
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      )}
    </Panel>
  );
}
