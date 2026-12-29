"use client";

import { useState } from "react";
import Link from "next/link";
import { FileDown, History, Loader2 } from "lucide-react";
import { BranchesTab } from "@/components/analytics/branches-tab";
import { ProductsTab } from "@/components/analytics/products-tab";
import { ProfitFigureRow, ProfitTab } from "@/components/analytics/profit-tab";
import { BranchComparisonChart } from "@/components/charts/branch-comparison-chart";
import { Panel } from "@/components/charts/chart-parts";
import { DecisionList } from "@/components/decisions/decision-list";
import { BranchReport } from "@/components/reports/branch-report";
import { ReportHistoryDrawer } from "@/components/reports/report-history-drawer";
import { StockAndForecast } from "@/components/reports/stock-panels";
import { DataStatusBar } from "@/components/shared/data-status-bar";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import { PeriodPicker, periodQuery, readPeriod } from "@/components/shared/period";
import { saveFile } from "@/components/shared/save-file";
import { StorePills } from "@/components/shared/store-pills";
import { Button } from "@/components/ui/button";
import { PageTabs, type PageTab } from "@/components/ui/page-tabs";
import { PillTabs } from "@/components/ui/pill-tabs";
import { Skeleton } from "@/components/ui/skeleton";
import { downloadReportXlsx } from "@/lib/api/client";
import { fetchProfitOverview } from "@/lib/api/profit-client";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { useUrlParams } from "@/lib/use-url-params";
import { cn } from "@/lib/utils";
import type { ProfitGrain, ProfitOverview } from "@/types/profit";

export interface ReportsAccess {
  isScoped: boolean;
  canViewStock: boolean;
  canViewForecast: boolean;
  canViewDecisions: boolean;
}

type ReportMode = "chain" | "branch";
type ChainTab = "summary" | "branches" | "time" | "products" | "stock";

const MODES: readonly PageTab<ReportMode>[] = [
  { id: "chain", label: "Báo cáo Tổng quan Toàn chuỗi", short: "Toàn chuỗi", testId: "report-chain" },
  { id: "branch", label: "Báo cáo Chi nhánh", short: "Chi nhánh", testId: "report-branch" },
];

const CHAIN_TABS: readonly PageTab<ChainTab>[] = [
  { id: "summary", label: "Tổng hợp điều hành" },
  { id: "branches", label: "So sánh chi nhánh" },
  { id: "time", label: "Theo thời gian" },
  { id: "products", label: "Mặt hàng & Lãi lỗ" },
  { id: "stock", label: "Tồn kho & Dự báo" },
];

function ChainReport({
  tab,
  overview,
  access,
  onStore,
  onGrain,
}: {
  tab: ChainTab;
  overview: ProfitOverview;
  access: ReportsAccess;
  onStore: (locationId: string) => void;
  onGrain: (grain: ProfitGrain) => void;
}) {
  if (tab === "stock") {
    return <StockAndForecast points={overview.points} canViewForecast={access.canViewForecast} />;
  }
  const body = {
    summary: (
      <div className="grid gap-4 xl:grid-cols-2">
        <Panel
          title={overview.can_view_cost ? "Doanh thu & Lãi gộp 5 cơ sở" : "Doanh thu 5 cơ sở"}
          note="Bấm vào một cơ sở để mở báo cáo riêng"
        >
          <BranchComparisonChart
            branches={overview.branches}
            showProfit={overview.can_view_cost}
            showMargin={overview.can_view_cost}
            onSelect={onStore}
            height={320}
          />
        </Panel>
        {access.canViewDecisions ? (
          <Panel title="Việc ưu tiên quyết định">
            <DecisionList locationId={null} size={5} />
          </Panel>
        ) : null}
      </div>
    ),
    branches: (
      <BranchesTab
        branches={overview.branches}
        showProfit={overview.can_view_cost}
        selectedId={null}
        onSelect={(id) => id && onStore(id)}
      />
    ),
    time: <ProfitTab overview={overview} onGrain={onGrain} />,
    products: <ProductsTab overview={overview} canViewDecisions={access.canViewDecisions} />,
  }[tab];
  return (
    <div className="space-y-4">
      <ProfitFigureRow overview={overview} />
      {body}
    </div>
  );
}

/** Two reports: the whole chain, or one store. What is on screen is what the Excel file holds. */
export function ReportsView({ access }: { access: ReportsAccess }) {
  const [params, update] = useUrlParams();
  const mode: ReportMode = access.isScoped || params.get("mode") === "branch" ? "branch" : "chain";
  const tab = CHAIN_TABS.find((item) => item.id === params.get("tab"))?.id ?? "summary";
  const choice = readPeriod(params);
  const period = periodQuery(choice);
  const rawGrain = params.get("grain");
  const grain: ProfitGrain = rawGrain === "week" || rawGrain === "month" ? rawGrain : "day";

  const [firstStore, setFirstStore] = useState<string | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);

  const storeId = mode === "branch" ? (params.get("location_id") ?? firstStore) : null;
  const query = { ...period, grain, locationId: storeId };
  const { data, error, loading, reload } = useRequest(
    JSON.stringify(query),
    async (signal) => {
      const overview = await fetchProfitOverview(query, signal);
      // A branch report always speaks about one store; without a choice it is the first one.
      // Kept from the chain report too: switching tabs then asks for that store at once.
      const first = overview.stores[0]?.location_id ?? null;
      if (storeId === null && first) setFirstStore(first);
      return overview;
    },
    "Chưa tải được số liệu báo cáo. Vui lòng thử lại.",
    "report",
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
  const ready =
    data && (mode === "chain" ? data.selected === null : data.selected?.location_id === storeId)
      ? data
      : null;

  const exportFile = async () => {
    if (!ready?.period) return;
    setExporting(true);
    setFailure(null);
    setSaved(null);
    try {
      const file = await downloadReportXlsx({
        reportType: "executive_overview",
        startDate: ready.period.start_date,
        endDate: ready.period.end_date,
        locationId: storeId ?? undefined,
        recordHistory: true,
      });
      saveFile(file);
      setSaved(file.filename);
    } catch (reason) {
      setFailure(formatUserFacingError(reason, "Chưa xuất được báo cáo. Vui lòng thử lại."));
    } finally {
      setExporting(false);
    }
  };

  const openStore = (id: string) => update({ mode: "branch", tab: null, location_id: id });
  const setGrain = (next: ProfitGrain) => update({ grain: next === "day" ? null : next });

  return (
    <div className="space-y-4" data-testid="reports" aria-busy={loading}>
      {access.isScoped ? null : (
        <PageTabs
          label="Loại báo cáo"
          tabs={MODES}
          active={mode}
          onSelect={(next) =>
            update({ mode: next === "chain" ? null : next, tab: null, location_id: null })
          }
        />
      )}
      <DataStatusBar quiet onNewFigures={reload} />
      <div className="flex flex-wrap items-center gap-2">
        <PeriodPicker
          choice={choice}
          range={data?.available_range ?? null}
          onChange={(changes) => update(changes)}
        />
        {mode === "branch" ? (
          <StorePills
            compact
            allLabel={null}
            testId="report-stores"
            stores={(data?.stores ?? []).map((store) => ({
              id: store.location_id,
              code: store.location_code,
              name: store.location_name,
            }))}
            value={storeId}
            locked={access.isScoped && data?.stores.length === 1}
            onChange={(id) => update({ location_id: id })}
          />
        ) : null}
        <div className="ml-auto flex items-center gap-2 max-sm:w-full">
          <Button
            variant="outline"
            className="h-10"
            data-testid="open-report-history"
            onClick={() => setShowHistory(true)}
          >
            <History className="h-4 w-4" aria-hidden="true" />
            Tệp đã xuất
          </Button>
          <Button
            className="h-10 max-sm:flex-1"
            data-testid="export-report"
            disabled={!ready?.period || exporting}
            onClick={() => void exportFile()}
          >
            {exporting ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <FileDown className="h-4 w-4" aria-hidden="true" />
            )}
            {exporting ? "Đang tạo tệp…" : "Xuất Excel"}
          </Button>
        </div>
      </div>
      {mode === "chain" ? (
        <PillTabs
          label="Mục của báo cáo"
          tabs={CHAIN_TABS.filter((item) => item.id !== "stock" || access.canViewStock)}
          active={tab}
          onSelect={(next) => update({ tab: next === "summary" ? null : next })}
        />
      ) : null}

      {saved ? (
        <p
          role="status"
          className="rounded-xl border border-success-border bg-success-bg px-4 py-2.5 text-sm break-words text-success-text"
        >
          Đã tải {saved}
        </p>
      ) : null}
      {failure ? <LoadError message={failure} /> : null}
      {error ? <LoadError message={error} onRetry={reload} /> : null}

      {data && !data.available_range ? (
        <EmptyNote title="Chưa có đơn bán nào">
          <Link href="/sales" className="font-semibold text-primary hover:underline">
            Nhập đơn bán
          </Link>{" "}
          để lập báo cáo.
        </EmptyNote>
      ) : !ready ? (
        error ? null : (
          <div className="space-y-4">
            <ProfitFigureRow overview={null} />
            <Skeleton className="h-96 rounded-xl" />
          </div>
        )
      ) : (
        <div className={cn("transition-opacity", loading && "opacity-60")}>
          {mode === "chain" ? (
            <ChainReport
              tab={tab === "stock" && !access.canViewStock ? "summary" : tab}
              overview={ready}
              access={access}
              onStore={openStore}
              onGrain={setGrain}
            />
          ) : (
            <BranchReport
              overview={ready}
              canViewStock={access.canViewStock}
              canViewDecisions={access.canViewDecisions}
              onGrain={setGrain}
            />
          )}
        </div>
      )}
      {showHistory ? <ReportHistoryDrawer onClose={() => setShowHistory(false)} /> : null}
    </div>
  );
}
