"use client";

import Link from "next/link";
import { ActionsTab } from "@/components/advisor/actions-tab";
import { parseAdvisorTabParam } from "@/components/advisor/advisor-helpers";
import type { AdvisorScope } from "@/components/advisor/advisor-scope";
import { MarginTab } from "@/components/advisor/margin-tab";
import { OverviewTab } from "@/components/advisor/overview-tab";
import { SalesTab } from "@/components/advisor/sales-tab";
import { StockTab } from "@/components/advisor/stock-tab";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import { PeriodPicker, periodQuery, readPeriod } from "@/components/shared/period";
import { StorePills } from "@/components/shared/store-pills";
import { PageTabs, type PageTab } from "@/components/ui/page-tabs";
import { FILTER_CONTROL } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchProfitOverview } from "@/lib/api/profit-client";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { useUrlParams } from "@/lib/use-url-params";
import { cn } from "@/lib/utils";
import type { AdvisorTabKey } from "@/types/advisor";

export interface AdvisorAccess {
  isScoped: boolean;
  canViewCost: boolean;
  canViewDecisions: boolean;
  canProposeDecisions: boolean;
  canViewStock: boolean;
  canAdjustStock: boolean;
}

/** Five short answers about the business, each a few charts and what to do next. */
export function AdvisorView({ access }: { access: AdvisorAccess }) {
  const [params, update] = useUrlParams();
  const wanted = parseAdvisorTabParam(params.get("advisor_tab"));
  const tab: AdvisorTabKey =
    (wanted === "profit" && !access.canViewCost) || (wanted === "inventory" && !access.canViewStock)
      ? "overview"
      : wanted;
  const choice = readPeriod(params);
  const period = periodQuery(choice);
  const locationId = params.get("location_id");
  const category = params.get("category");
  const query = {
    ...period,
    locationId,
    category,
    // Ninety single days are a comb, not a trend
    grain: choice.preset === "90" ? ("week" as const) : ("day" as const),
  };
  const { data, error, loading, reload } = useRequest(
    JSON.stringify(query),
    (signal) => fetchProfitOverview(query, signal),
    "Chưa tải được số liệu kinh doanh. Vui lòng thử lại.",
    "advisor-figures",
  );
  useRealtimeDomains(
    [
      "sales",
      "commerce_orders",
      "inventory",
      "products_pricing",
      "purchasing_finance",
      "decisions_alerts",
      "org_ops",
    ],
    () => {
      reload({ silent: true });
    },
    { debounceMs: 300 },
  );
  const scope: AdvisorScope = {
    periodDays: choice.preset === "today" ? 1 : (period.lastDays ?? undefined),
    startDate: period.startDate ?? (choice.preset === "today" ? (data?.period?.start_date ?? undefined) : undefined),
    endDate: period.endDate ?? (choice.preset === "today" ? (data?.period?.end_date ?? undefined) : undefined),
    locationId: locationId ?? undefined,
    category: category ?? undefined,
  };

  const salesParams = new URLSearchParams(params.toString());
  salesParams.set("advisor_tab", "sales");

  const tabs: PageTab<AdvisorTabKey>[] = [
    { id: "overview", label: "Tổng quan", testId: "advisor-tab-overview" },
    {
      id: "sales",
      label: "Sức bán & xu hướng",
      short: "Sức bán",
      testId: "advisor-tab-sales",
    },
    ...(access.canViewStock
      ? [
          {
            id: "inventory" as const,
            label: "Tồn kho & hạn dùng",
            short: "Tồn & hạn",
            testId: "advisor-tab-inventory",
          },
        ]
      : []),
    ...(access.canViewCost
      ? [{ id: "profit" as const, label: "Lãi gộp", testId: "advisor-tab-profit" }]
      : []),
    { id: "actions", label: "Việc nên làm", testId: "advisor-tab-actions" },
  ];

  return (
    <div className="space-y-4" data-testid="advisor" aria-busy={loading}>
      <PageTabs
        label="Góc nhìn cố vấn"
        tabs={tabs}
        active={tab}
        onSelect={(next) => update({ advisor_tab: next === "overview" ? null : next, q: null })}
      />
      <div className="flex flex-wrap items-center gap-2">
        <PeriodPicker
          choice={choice}
          range={data?.available_range ?? null}
          presets={["today", "7", "30", "90", "custom"]}
          onChange={(changes) => update(changes)}
        />
        <StorePills
          compact
          testId="advisor-stores"
          stores={(data?.stores ?? []).map((store) => ({
            id: store.location_id,
            code: store.location_code,
            name: store.location_name,
          }))}
          value={locationId}
          locked={access.isScoped && data?.stores.length === 1}
          onChange={(id) => update({ location_id: id })}
        />
        <select
          aria-label="Nhóm hàng"
          data-testid="advisor-category"
          value={category ?? ""}
          onChange={(event) => update({ category: event.target.value || null })}
          className={cn(FILTER_CONTROL, "w-full cursor-pointer truncate sm:w-44")}
        >
          <option value="">Mọi nhóm hàng</option>
          {category && !data?.categories_available.includes(category) ? (
            <option value={category}>{category}</option>
          ) : null}
          {(data?.categories_available ?? []).map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      </div>

      {error ? <LoadError message={error} onRetry={reload} /> : null}
      {data && !data.available_range ? (
        <EmptyNote title="Chưa có đơn bán nào">
          <Link href="/sales" className="font-semibold text-primary hover:underline">
            Nhập đơn bán
          </Link>{" "}
          để nhận tư vấn từ số liệu của cửa hàng.
        </EmptyNote>
      ) : !data ? (
        error ? null : (
          <Skeleton className="h-[32rem] rounded-xl" />
        )
      ) : tab === "sales" ? (
        <SalesTab scope={scope} overview={data} access={access} />
      ) : tab === "inventory" ? (
        <StockTab scope={scope} access={access} />
      ) : tab === "profit" ? (
        <MarginTab overview={data} access={access} />
      ) : tab === "actions" ? (
        <ActionsTab scope={scope} access={access} />
      ) : (
        <OverviewTab
          scope={scope}
          overview={data}
          access={access}
          salesHref={`/advisor?${salesParams}`}
        />
      )}
    </div>
  );
}
