"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { BadgePercent, Boxes, Gavel, ReceiptText, RefreshCw, Wallet } from "lucide-react";
import { BranchComparisonChart } from "@/components/charts/branch-comparison-chart";
import { Panel } from "@/components/charts/chart-parts";
import { IntradayHourlyChart } from "@/components/charts/intraday-hourly-chart";
import { RevenueProfitTrend } from "@/components/charts/revenue-profit-trend";
import { BranchCards } from "@/components/dashboard/branch-cards";
import {
  ISSUE_FILTER,
  IssueColumns,
  type IssueKey,
} from "@/components/dashboard/issue-columns";
import { LiveGainBadge, RollingNumber } from "@/components/dashboard/live-figures";
import {
  type LiveConnectionState,
  type LiveGainState,
  useLiveTodayStream,
} from "@/components/dashboard/use-live-today-stream";
import { OperatingCashflowStrip } from "@/components/purchasing/operating-cashflow-strip";
import { DataStatusBar } from "@/components/shared/data-status-bar";
import { ChangeBadge } from "@/components/shared/change-badge";
import { FigureCard, FigureRow } from "@/components/shared/figure-card";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import {
  DASHBOARD_PERIOD_PRESETS,
  describePeriod,
  PeriodPicker,
  periodQuery,
  readPeriod,
} from "@/components/shared/period";
import { StorePills } from "@/components/shared/store-pills";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchScopedForecastLatest } from "@/lib/api/client";
import { fetchPolicyBoard } from "@/lib/api/policy-client";
import { fetchProfitOverview } from "@/lib/api/profit-client";
import {
  formatCompactVnd,
  formatCurrencyVnd,
  formatDateVi,
  formatNumberVi,
  formatPercentVi,
  shortStoreName,
} from "@/lib/formatters/retail";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { useUrlParams } from "@/lib/use-url-params";
import { cn } from "@/lib/utils";
import type { ProfitOverview } from "@/types/profit";

const ISSUE_PAGE = 3;

function useIssues(key: IssueKey, locationId: string | null, enabled: boolean) {
  return useRequest(
    enabled ? `${key}|${locationId ?? ""}` : null,
    (signal) =>
      fetchPolicyBoard({ ...ISSUE_FILTER[key], locationId, pageSize: ISSUE_PAGE }, signal),
    "Chưa tải được việc cần quyết định. Vui lòng thử lại.",
    "dashboard-issues",
  );
}

function LivePulseStrip({
  connectionState,
  liveGain,
}: {
  connectionState: LiveConnectionState;
  liveGain: LiveGainState;
}) {
  const latest = liveGain.lastEvent;
  const isSale = latest?.event_kind !== "RETURN";
  const amountText = latest
    ? `${isSale ? "+" : "-"}${formatCurrencyVnd(Math.abs(latest.amount_delta_vnd))}`
    : null;

  return (
    <div
      className="flex flex-wrap items-center gap-2"
      data-testid="live-pulse-strip"
    >
      {latest && amountText ? (
        <span
          key={latest.event_id}
          data-testid="live-pulse-ticker"
          className={cn(
            "hidden max-w-[380px] truncate rounded-full border px-2.5 py-1 text-xs font-medium tabular-nums md:inline-flex md:items-center md:gap-1.5",
            isSale
              ? "border-emerald-200 bg-emerald-50/80 text-emerald-800 dark:border-emerald-500/35 dark:bg-emerald-500/15 dark:text-emerald-200"
              : "border-amber-200 bg-amber-50/80 text-amber-800 dark:border-amber-500/35 dark:bg-amber-500/15 dark:text-amber-200",
          )}
          title={`${isSale ? "Vừa cộng" : "Khách trả"} ${amountText} · ${shortStoreName(latest.location_name)} (${latest.channel_label_vi} · ${latest.occurred_time_vi})`}
        >
          <span className="font-bold">
            {isSale ? "Vừa cộng" : "Khách trả"} {amountText}
          </span>
          <span className="opacity-70">·</span>
          <span className="truncate">
            {shortStoreName(latest.location_name)} ({latest.channel_label_vi} ·{" "}
            {latest.occurred_time_vi})
          </span>
        </span>
      ) : null}

      <span
        data-testid="live-status-pill"
        data-connection={connectionState}
        className={cn(
          "inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full border px-2.5 text-xs font-semibold whitespace-nowrap",
          connectionState === "live"
            ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-300"
            : connectionState === "reconnecting"
              ? "border-warning-border bg-warning-bg text-warning-text"
              : "border-danger-border bg-danger-bg text-danger-text",
        )}
      >
        <span
          aria-hidden="true"
          className="relative inline-flex h-2 w-2 shrink-0 items-center justify-center"
        >
          {connectionState === "live" ? (
            <span className="rda-live-dot-halo absolute inset-0 rounded-full bg-emerald-500" />
          ) : null}
          <span
            className={cn(
              "relative h-2 w-2 rounded-full",
              connectionState === "live"
                ? "bg-emerald-500"
                : connectionState === "reconnecting"
                  ? "bg-amber-500"
                  : "bg-red-500",
            )}
          />
        </span>
        {connectionState === "live"
          ? "Trực tiếp"
          : connectionState === "reconnecting"
            ? "Đang nối lại..."
            : "Mất kết nối"}
      </span>
    </div>
  );
}

function HeadlineFigures({
  overview,
  loading,
  isToday,
  scopeKey,
  liveGain,
  decisions,
  onDecisions,
}: {
  overview: ProfitOverview | null;
  loading: boolean;
  isToday: boolean;
  scopeKey: string;
  liveGain: LiveGainState | null;
  decisions: { total: number; urgent: number } | null;
  onDecisions: (() => void) | null;
}) {
  const totals = overview?.totals;
  const previous = overview?.previous;
  const profit = totals?.gross_profit ?? null;
  const waiting = loading || !totals;
  const pulseKey = isToday ? (liveGain?.pulseKey ?? 0) : 0;
  const revDelta = isToday ? (liveGain?.revenueDelta ?? 0) : 0;
  const profDelta = isToday ? (liveGain?.profitDelta ?? 0) : 0;
  const ordDelta = isToday ? (liveGain?.ordersDelta ?? 0) : 0;

  const revenueComparisonLabel = previous
    ? isToday
      ? `Hôm qua ${formatCompactVnd(previous.net_revenue)}`
      : `Kỳ trước ${formatCompactVnd(previous.net_revenue)}`
    : isToday
      ? "Chưa có dữ liệu hôm qua để so sánh"
      : "Chưa có kỳ trước để so sánh";

  const profitNote =
    profit === null
      ? "Chưa có giá vốn để tính lãi"
      : isToday && totals && totals.orders_count === 0 && profit === 0
        ? "Chưa phát sinh đơn hôm nay"
        : `Biên lãi ${formatPercentVi(totals?.gross_margin_pct)}`;

  return (
    <FigureRow label="Số liệu chính">
      <FigureCard
        hero
        testId="kpi-revenue"
        label="Doanh thu thuần"
        icon={Wallet}
        loading={waiting}
        glowKey={revDelta > 0 ? pulseKey : 0}
        value={
          totals ? (
            isToday ? (
              <RollingNumber
                value={totals.net_revenue}
                scopeKey={`${scopeKey}|rev`}
                format={formatCurrencyVnd}
              />
            ) : (
              formatCurrencyVnd(totals.net_revenue)
            )
          ) : null
        }
        badge={
          isToday ? (
            <LiveGainBadge
              delta={revDelta}
              pulseKey={pulseKey}
              variant="hero"
              testId="kpi-revenue-live-gain"
            />
          ) : null
        }
        change={<ChangeBadge value={previous?.net_revenue_growth_pct} />}
        note={revenueComparisonLabel}
      />
      {overview?.can_view_cost === false ? (
        <FigureCard
          testId="kpi-units"
          tone="teal"
          label="Sản lượng bán ra"
          icon={Boxes}
          loading={waiting}
          value={
            totals ? (
              isToday ? (
                <RollingNumber
                  value={totals.units_sold}
                  scopeKey={`${scopeKey}|units`}
                  format={formatNumberVi}
                />
              ) : (
                formatNumberVi(totals.units_sold)
              )
            ) : null
          }
          note="Tổng số đơn vị sản phẩm đã bán"
        />
      ) : (
        <FigureCard
          testId="kpi-profit"
          tone={profit !== null && profit < 0 ? "red" : "green"}
          strong={profit !== null}
          label={profit !== null && profit < 0 ? "Lỗ gộp" : "Lãi gộp"}
          icon={BadgePercent}
          loading={waiting}
          glowKey={profDelta > 0 ? pulseKey : 0}
          value={
            profit === null ? (
              "—"
            ) : isToday ? (
              <RollingNumber
                value={Math.abs(profit)}
                scopeKey={`${scopeKey}|profit`}
                format={formatCurrencyVnd}
              />
            ) : (
              formatCurrencyVnd(Math.abs(profit))
            )
          }
          badge={
            isToday ? (
              <LiveGainBadge
                delta={profDelta}
                pulseKey={pulseKey}
                variant="card"
                testId="kpi-profit-live-gain"
              />
            ) : null
          }
          change={<ChangeBadge value={previous?.gross_profit_growth_pct} />}
          note={profitNote}
        />
      )}
      <FigureCard
        testId="kpi-orders"
        tone="blue"
        label="Đơn hàng hoàn tất"
        icon={ReceiptText}
        loading={waiting}
        glowKey={ordDelta > 0 ? pulseKey : 0}
        value={
          totals ? (
            isToday ? (
              <RollingNumber
                value={totals.orders_count}
                scopeKey={`${scopeKey}|orders`}
                format={formatNumberVi}
              />
            ) : (
              formatNumberVi(totals.orders_count)
            )
          ) : null
        }
        badge={
          isToday ? (
            <LiveGainBadge
              delta={ordDelta}
              pulseKey={pulseKey}
              variant="card"
              format={(delta) => `+${formatNumberVi(delta)} đơn`}
              testId="kpi-orders-live-gain"
            />
          ) : null
        }
        change={<ChangeBadge value={previous?.orders_growth_pct} />}
        note={
          totals?.aov
            ? `Trung bình ${formatCurrencyVnd(Math.round(totals.aov))}/đơn`
            : isToday
              ? "Cập nhật tức thì khi có đơn hoàn tất"
              : undefined
        }
      />
      {onDecisions ? (
        <div className="relative min-w-0">
          <FigureCard
            testId="kpi-decisions"
            tone="red"
            strong={(decisions?.total ?? 0) > 0}
            label="Việc cần quyết định ngay"
            icon={Gavel}
            loading={!decisions}
            value={decisions ? formatNumberVi(decisions.total) : null}
            note={
              decisions
                ? decisions.urgent > 0
                  ? `${formatNumberVi(decisions.urgent)} việc gấp trong hôm nay`
                  : "Không có việc gấp"
                : undefined
            }
          />
          <button
            type="button"
            aria-label="Xem việc cần quyết định"
            onClick={onDecisions}
            className="absolute inset-0 cursor-pointer rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          />
        </div>
      ) : (
        <FigureCard
          testId="kpi-sold"
          tone="teal"
          label="Sản lượng bán ra"
          icon={Boxes}
          loading={waiting}
          value={
            totals ? (
              isToday ? (
                <RollingNumber
                  value={totals.units_sold}
                  scopeKey={`${scopeKey}|sold`}
                  format={formatNumberVi}
                />
              ) : (
                formatNumberVi(totals.units_sold)
              )
            ) : null
          }
        />
      )}
    </FigureRow>
  );
}

/** The owner's first screen: how the business is doing live today, store by store, and what to decide. */
export function DashboardView({
  canViewDecisions,
  canPropose,
  canViewForecast,
  canViewCost,
  isScoped,
}: {
  canViewDecisions: boolean;
  canPropose: boolean;
  canViewForecast: boolean;
  /** Keeps the place of the cash-flow row while the figures load, so the page does not jump. */
  canViewCost: boolean;
  isScoped: boolean;
}) {
  const [params, update] = useUrlParams();
  const [cashflowReloadNonce, setCashflowReloadNonce] = useState(0);
  const issuesRef = useRef<HTMLElement>(null);
  const choice = readPeriod(params, { defaultPreset: "today" });
  const isToday = choice.preset === "today";
  const locationId = params.get("location_id") || null;
  const period = periodQuery(choice);
  const scopeKey = `${choice.preset}|${locationId ?? ""}`;

  const liveToday = useLiveTodayStream({
    enabled: isToday,
    locationId,
  });

  const historicalSales = useRequest(
    isToday ? null : JSON.stringify([period, locationId]),
    (signal) => fetchProfitOverview({ ...period, locationId }, signal),
    "Chưa tải được số liệu tổng quan. Vui lòng thử lại.",
    "dashboard-sales",
  );

  const overview = isToday ? liveToday.data : historicalSales.data;
  const salesError = isToday ? liveToday.error : historicalSales.error;
  const isInitialLoading = isToday ? liveToday.initialLoading : !historicalSales.data;
  const isRefreshing = isToday ? liveToday.refreshing : historicalSales.loading;

  const ownStore = isScoped && overview?.stores.length === 1 ? overview.stores[0].location_id : null;
  const forecastStore = locationId ?? ownStore;
  const forecast = useRequest(
    // Historical trend uses forecast continuation; Today uses intraday hourly live curve
    !isToday && canViewForecast && (overview || locationId || !isScoped)
      ? `forecast|${forecastStore ?? ""}`
      : null,
    (signal) =>
      fetchScopedForecastLatest(
        forecastStore
          ? { scopeType: "location", locationId: forecastStore }
          : { scopeType: "overall" },
        signal,
      ),
    "Chưa có dự báo.",
    "dashboard-forecast",
  );
  const issues = {
    STOCKOUT: useIssues("STOCKOUT", locationId, canViewDecisions),
    CLEAR_STOCK: useIssues("CLEAR_STOCK", locationId, canViewDecisions),
    REVIEW_PRICE: useIssues("REVIEW_PRICE", locationId, canViewDecisions),
  };
  const board =
    issues.STOCKOUT.data ?? issues.CLEAR_STOCK.data ?? issues.REVIEW_PRICE.data ?? null;
  const reload = () => {
    setCashflowReloadNonce((n) => n + 1);
    if (isToday) {
      void liveToday.reload();
    } else {
      historicalSales.reload();
      forecast.reload();
    }
    for (const issue of Object.values(issues)) issue.reload();
  };

  useRealtimeDomains(
    [
      "sales",
      "commerce_orders",
      "purchasing_finance",
      "decisions_alerts",
      "inventory",
      "org_ops",
      "messages_directives",
    ],
    (changed) => {
      if (
        changed.includes("purchasing_finance") ||
        changed.includes("sales") ||
        changed.includes("commerce_orders") ||
        changed.includes("org_ops")
      ) {
        setCashflowReloadNonce((n) => n + 1);
      }
      if (isToday) {
        if (changed.includes("purchasing_finance") || changed.includes("org_ops")) {
          void liveToday.reload();
        }
      } else if (
        changed.includes("sales") ||
        changed.includes("commerce_orders") ||
        changed.includes("purchasing_finance") ||
        changed.includes("org_ops")
      ) {
        historicalSales.reload({ silent: true });
        forecast.reload({ silent: true });
      }
      if (canViewDecisions) {
        issues.STOCKOUT.reload({ silent: true });
        issues.CLEAR_STOCK.reload({ silent: true });
        issues.REVIEW_PRICE.reload({ silent: true });
      }
    },
    { debounceMs: 300 },
  );

  const showProfit = overview?.can_view_cost ?? false;
  const compareStores = locationId === null && (overview?.can_view_all_stores ?? false);
  // The forecast continues the line only when the chosen historical period ends on the last day with sales.
  const continues =
    !isToday &&
    overview?.period?.end_date !== undefined &&
    overview.period.end_date === overview.available_range?.end_date;
  const forecastPoints =
    continues && forecast.data?.status === "READY" ? forecast.data.predictions : [];

  const todayDateLabel = overview?.period?.start_date
    ? formatDateVi(overview.period.start_date)
    : "";

  return (
    <div
      className="space-y-4"
      data-testid="dashboard"
      data-period-preset={choice.preset}
      aria-busy={isInitialLoading}
    >
      {isToday ? null : <DataStatusBar quiet onNewFigures={reload} />}
      <div className="flex flex-wrap items-center gap-2">
        <PeriodPicker
          choice={choice}
          range={overview?.available_range ?? null}
          presets={DASHBOARD_PERIOD_PRESETS}
          defaultPreset="today"
          onChange={(changes) => update(changes)}
        />
        <StorePills
          compact
          testId="dashboard-stores"
          stores={(overview?.stores ?? []).map((store) => ({
            id: store.location_id,
            code: store.location_code,
            name: store.location_name,
          }))}
          value={locationId}
          locked={isScoped && overview?.stores.length === 1}
          onChange={(id) => update({ location_id: id })}
        />
        <div
          className={cn(
            "ml-auto flex items-center gap-2",
            // The latest sale is announced here; on its own line it cannot push the page down when it appears
            isToday && !isScoped && "w-full justify-end",
          )}
        >
          {isToday ? (
            <LivePulseStrip
              connectionState={liveToday.connectionState}
              liveGain={liveToday.liveGain}
            />
          ) : null}
          <Button
            variant="outline"
            size="icon"
            className="hidden h-10 w-10 sm:inline-flex"
            aria-label="Làm mới"
            title="Làm mới"
            data-testid="dashboard-refresh"
            disabled={isRefreshing}
            onClick={reload}
          >
            <RefreshCw
              className={cn("h-4 w-4", isRefreshing && "motion-safe:animate-spin")}
              aria-hidden="true"
            />
          </Button>
        </div>
      </div>

      {salesError ? <LoadError message={salesError} onRetry={reload} /> : null}
      {!isToday && overview && !overview.available_range ? (
        <EmptyNote title="Chưa có đơn bán nào">
          <Link href="/sales" className="font-semibold text-primary hover:underline">
            Nhập đơn bán
          </Link>{" "}
          để xem doanh thu và việc cần quyết định.
        </EmptyNote>
      ) : salesError && !overview ? null : (
        <>
          <HeadlineFigures
            overview={overview}
            loading={isInitialLoading}
            isToday={isToday}
            scopeKey={scopeKey}
            liveGain={isToday ? liveToday.liveGain : null}
            decisions={
              board
                ? {
                    total: board.undecided_count,
                    urgent: board.locations
                      .filter((place) => locationId === null || place.location_id === locationId)
                      .reduce((sum, place) => sum + place.urgent_count, 0),
                  }
                : null
            }
            onDecisions={
              canViewDecisions
                ? () => issuesRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })
                : null
            }
          />

          <OperatingCashflowStrip
            enabled={showProfit}
            waiting={!overview && canViewCost}
            startDate={isToday ? undefined : overview?.period?.start_date}
            endDate={isToday ? undefined : overview?.period?.end_date}
            preset={isToday ? "today" : "custom"}
            locationId={locationId ?? ownStore}
            liveMode={isToday}
            liveSyncToken={
              isToday
                ? `${overview?.live_cursor ?? ""}|${overview?.totals.net_revenue ?? 0}|${cashflowReloadNonce}`
                : cashflowReloadNonce
            }
          />

          {overview ? (
            <div
              className={cn(
                "grid gap-4 transition-opacity",
                compareStores && "xl:grid-cols-2",
                !isToday && historicalSales.loading && "opacity-60",
              )}
            >
              {compareStores ? (
                <Panel
                  testId="branch-comparison"
                  title={
                    showProfit ? "Doanh thu & Lãi gộp theo chi nhánh" : "Doanh thu theo chi nhánh"
                  }
                  note="Bấm vào một cơ sở để xem riêng cơ sở đó"
                >
                  <BranchComparisonChart
                    branches={overview.branches}
                    showProfit={showProfit}
                    onSelect={(id) => update({ location_id: id })}
                  />
                </Panel>
              ) : null}
              <Panel
                testId="revenue-trend"
                title={
                  isToday
                    ? showProfit
                      ? "Diễn biến Doanh thu & Lãi gộp hôm nay (theo giờ)"
                      : "Diễn biến Doanh thu hôm nay (theo giờ)"
                    : showProfit
                      ? "Xu hướng Doanh thu & Lãi gộp"
                      : "Xu hướng Doanh thu"
                }
                note={
                  isToday
                    ? `${overview.selected?.location_name ?? "Toàn chuỗi"} · Hôm nay ${todayDateLabel}`
                    : `${overview.selected?.location_name ?? "Toàn chuỗi"} · ${describePeriod(overview.period)}`
                }
              >
                {isToday ? (
                  <IntradayHourlyChart
                    points={overview.intraday_hourly_points ?? []}
                    showProfit={showProfit}
                    height={280}
                  />
                ) : (
                  <RevenueProfitTrend
                    points={overview.points}
                    forecast={forecastPoints}
                    showProfit={showProfit}
                    height={280}
                  />
                )}
              </Panel>
            </div>
          ) : (
            <div className="grid gap-4 xl:grid-cols-2">
              <Skeleton className="h-96 rounded-xl" />
              <Skeleton className="h-96 rounded-xl" />
            </div>
          )}

          {overview && compareStores ? (
            <BranchCards
              branches={overview.branches}
              locations={board?.locations ?? []}
              showProfit={showProfit}
              liveToday={isToday}
              scopeKey={scopeKey}
              pulseKey={isToday ? liveToday.liveGain.pulseKey : 0}
              branchDeltas={isToday ? liveToday.liveGain.branchDeltas : {}}
              onSelect={(id) => update({ location_id: id })}
            />
          ) : null}

          {canViewDecisions ? (
            <section ref={issuesRef} aria-labelledby="issues-title" className="scroll-mt-20 space-y-3">
              <h2 id="issues-title" className="text-base font-semibold text-on-surface">
                Vấn đề cần giải quyết ngay
              </h2>
              <IssueColumns
                states={issues}
                locationId={locationId}
                canPropose={canPropose}
                onDecided={() => {
                  for (const issue of Object.values(issues)) issue.reload();
                }}
              />
            </section>
          ) : null}
        </>
      )}
    </div>
  );
}
