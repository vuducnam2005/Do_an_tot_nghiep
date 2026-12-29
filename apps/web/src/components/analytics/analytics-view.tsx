"use client";

import Link from "next/link";
import { X } from "lucide-react";
import { BranchesTab } from "@/components/analytics/branches-tab";
import { ProductsTab } from "@/components/analytics/products-tab";
import { ProfitFigureRow, ProfitTab } from "@/components/analytics/profit-tab";
import { OperatingCashflowStrip } from "@/components/purchasing/operating-cashflow-strip";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import { PeriodPicker, periodQuery, readPeriod } from "@/components/shared/period";
import { StorePills } from "@/components/shared/store-pills";
import { PageTabs, type PageTab } from "@/components/ui/page-tabs";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchProfitOverview } from "@/lib/api/profit-client";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { useUrlParams } from "@/lib/use-url-params";
import { cn } from "@/lib/utils";
import type { ProfitGrain } from "@/types/profit";

type AnalyticsTab = "overview" | "branches" | "products";

/** Older links named tabs that now live inside these three. */
function readTab(raw: string | null, hasBranches: boolean): AnalyticsTab {
  if (raw === "products" || raw === "pareto" || raw === "abc_xyz") return "products";
  return raw === "branches" && hasBranches ? "branches" : "overview";
}

function readGrain(raw: string | null): ProfitGrain {
  return raw === "week" || raw === "month" ? raw : "day";
}

/** Revenue and gross profit in depth: over time, by store, by product. */
export function AnalyticsView({
  isScoped,
  canViewCost,
  canViewDecisions,
}: {
  isScoped: boolean;
  canViewCost: boolean;
  canViewDecisions: boolean;
}) {
  const [params, update] = useUrlParams();
  const tab = readTab(params.get("tab"), !isScoped);
  const choice = readPeriod(params);
  const period = periodQuery(choice);
  const locationId = params.get("location_id");
  const category = params.get("category");
  const grain = readGrain(params.get("grain"));
  // The stores are compared side by side, so there the chosen one is only highlighted.
  const query = {
    ...period,
    grain,
    category,
    locationId: tab === "branches" ? null : locationId,
  };
  const { data, error, loading, reload } = useRequest(
    JSON.stringify(query),
    (signal) => fetchProfitOverview(query, signal),
    "Chưa tải được số liệu phân tích. Vui lòng thử lại.",
    "analytics-figures",
  );

  useRealtimeDomains(
    ["sales", "commerce_orders", "purchasing_finance", "products_pricing", "org_ops"],
    () => {
      reload({ silent: true });
    },
    { debounceMs: 300 },
  );

  const tabs: PageTab<AnalyticsTab>[] = [
    {
      id: "overview",
      label: canViewCost ? "Tổng quan Doanh thu & Lãi lỗ" : "Tổng quan Doanh thu",
      short: "Tổng quan",
      testId: "analytics-tab-overview",
    },
    ...(isScoped
      ? []
      : [
          {
            id: "branches" as const,
            label: canViewCost ? "Lãi lỗ theo Chi nhánh" : "Doanh thu theo Chi nhánh",
            short: "Chi nhánh",
            testId: "analytics-tab-branches",
          },
        ]),
    {
      id: "products",
      label: canViewCost ? "Lãi lỗ Mặt hàng & Nhóm hàng" : "Mặt hàng & Nhóm hàng",
      short: "Mặt hàng",
      testId: "analytics-tab-products",
    },
  ];

  return (
    <div className="space-y-4" data-testid="analytics" aria-busy={loading}>
      <PageTabs
        label="Góc nhìn phân tích"
        tabs={tabs}
        active={tab}
        onSelect={(next) => update({ tab: next === "overview" ? null : next })}
      />
      <div className="flex flex-wrap items-center gap-2">
        <PeriodPicker
          choice={choice}
          range={data?.available_range ?? null}
          onChange={(changes) => update(changes)}
        />
        <StorePills
          compact
          testId="analytics-stores"
          stores={(data?.stores ?? []).map((store) => ({
            id: store.location_id,
            code: store.location_code,
            name: store.location_name,
          }))}
          value={locationId}
          locked={isScoped && data?.stores.length === 1}
          onChange={(id) => update({ location_id: id })}
        />
        {category ? (
          <button
            type="button"
            data-testid="analytics-category"
            onClick={() => update({ category: null })}
            className="tone-blue inline-flex h-10 cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--tone)] bg-[var(--tone-soft)] px-3 text-sm font-semibold text-[var(--tone-text)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            {category}
            <X className="h-4 w-4" aria-label="Bỏ lọc nhóm hàng" />
          </button>
        ) : null}
      </div>

      {error ? <LoadError message={error} onRetry={reload} /> : null}
      {data && !data.available_range ? (
        <EmptyNote title="Chưa có đơn bán nào">
          <Link href="/sales" className="font-semibold text-primary hover:underline">
            Nhập đơn bán
          </Link>{" "}
          để xem doanh thu và lãi lỗ.
        </EmptyNote>
      ) : !data ? (
        error ? null : (
          <>
            <ProfitFigureRow overview={null} />
            <Skeleton className="h-96 rounded-xl" />
          </>
        )
      ) : (
        <div className={cn("space-y-4 transition-opacity", loading && "opacity-60")}>
          <ProfitFigureRow overview={data} />
          <OperatingCashflowStrip
            enabled={canViewCost && data.can_view_cost}
            startDate={data.period?.start_date}
            endDate={data.period?.end_date}
            preset="custom"
            locationId={tab === "branches" ? null : locationId}
            liveSyncToken={`${data.totals.net_revenue}|${data.updated_at}`}
          />
          {tab === "branches" ? (
            <BranchesTab
              branches={data.branches}
              showProfit={data.can_view_cost}
              selectedId={locationId}
              onSelect={(id) => update({ location_id: id })}
            />
          ) : tab === "products" ? (
            <ProductsTab
              overview={data}
              category={category}
              canViewDecisions={canViewDecisions}
              onCategory={(name) => update({ category: name })}
            />
          ) : (
            <ProfitTab
              overview={data}
              onGrain={(next) => update({ grain: next === "day" ? null : next })}
            />
          )}
        </div>
      )}
    </div>
  );
}
