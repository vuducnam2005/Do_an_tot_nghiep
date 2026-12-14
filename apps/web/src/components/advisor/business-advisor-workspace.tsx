"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Banknote,
  Boxes,
  CalendarRange,
  CheckCircle2,
  ClipboardCheck,
  LayoutDashboard,
  RefreshCw,
  Search,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { AdvisorActionsTab } from "@/components/advisor/advisor-actions-tab";
import {
  ADVISOR_TABS,
  type AdvisorFilterState,
  buildAdvisorHref,
  parseAdvisorFiltersFromSearchParams,
} from "@/components/advisor/advisor-helpers";
import { AdvisorAiPanel } from "@/components/advisor/advisor-ai-panel";
import { AdvisorInventoryExpiryTab } from "@/components/advisor/advisor-inventory-expiry-tab";
import { AdvisorItemDrawer } from "@/components/advisor/advisor-item-drawer";
import { AdvisorOverviewTab } from "@/components/advisor/advisor-overview-tab";
import { AdvisorProfitTab } from "@/components/advisor/advisor-profit-tab";
import { AdvisorSalesTrendTab } from "@/components/advisor/advisor-sales-trend-tab";
import { LotEntryModal } from "@/components/advisor/lot-entry-modal";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  downloadAdvisorCsv,
  fetchAdvisorActions,
  fetchAdvisorInventoryExpiry,
  fetchAdvisorItemDetail,
  fetchAdvisorOverview,
  fetchAdvisorProfitability,
  fetchAdvisorSalesTrend,
} from "@/lib/api/advisor-client";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  AdvisorActionsResponse,
  AdvisorInventoryExpiryResponse,
  AdvisorItemDetailResponse,
  AdvisorOverviewResponse,
  AdvisorProfitFilter,
  AdvisorProfitabilityResponse,
  AdvisorSalesSortBy,
  AdvisorSalesTrendResponse,
  AdvisorSalesViewMode,
  AdvisorScopeEcho,
  AdvisorStockFilter,
  AdvisorTabKey,
} from "@/types/advisor";
import type { MetricCompareMode, MetricGrain } from "@/types/metrics";

export interface BusinessAdvisorWorkspaceProps {
  canViewCost: boolean;
  canAdjustInventory: boolean;
  canViewInventory: boolean;
  canUseAi: boolean;
}

const TAB_ICONS: Readonly<Record<AdvisorTabKey, typeof LayoutDashboard>> = {
  overview: LayoutDashboard,
  sales: TrendingUp,
  inventory: Boxes,
  profit: Banknote,
  actions: ClipboardCheck,
};

export function BusinessAdvisorWorkspace({
  canViewCost,
  canAdjustInventory,
  canViewInventory,
  canUseAi,
}: BusinessAdvisorWorkspaceProps) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const spString = searchParams.toString();
  const filters = useMemo<AdvisorFilterState>(
    () => parseAdvisorFiltersFromSearchParams(new URLSearchParams(spString)),
    [spString],
  );
  const [searchDraft, setSearchDraft] = useState(filters.search);
  const [refreshNonce, setRefreshNonce] = useState(0);

  // Per-tab local view controls
  const [salesMode, setSalesMode] = useState<AdvisorSalesViewMode>("all");
  const [salesGrain, setSalesGrain] = useState<MetricGrain>("day");
  const [salesSortBy, setSalesSortBy] = useState<AdvisorSalesSortBy>("revenue");
  const [salesSortDir, setSalesSortDir] = useState<"asc" | "desc">("desc");
  const [salesPage, setSalesPage] = useState(1);

  const [stockFilter, setStockFilter] = useState<AdvisorStockFilter>("all");
  const [stockPage, setStockPage] = useState(1);

  const [profitFilter, setProfitFilter] = useState<AdvisorProfitFilter>("all");
  const [profitPage, setProfitPage] = useState(1);

  const [actionFilter, setActionFilter] = useState("ALL");
  const [priorityFilter, setPriorityFilter] = useState("ALL");
  const [actionsPage, setActionsPage] = useState(1);

  // Lazy per-tab responses
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");
  const [toastMsg, setToastMsg] = useState("");
  const [exporting, setExporting] = useState(false);

  const [overviewData, setOverviewData] =
    useState<AdvisorOverviewResponse | null>(null);
  const [salesData, setSalesData] =
    useState<AdvisorSalesTrendResponse | null>(null);
  const [inventoryData, setInventoryData] =
    useState<AdvisorInventoryExpiryResponse | null>(null);
  const [profitData, setProfitData] =
    useState<AdvisorProfitabilityResponse | null>(null);
  const [actionsData, setActionsData] =
    useState<AdvisorActionsResponse | null>(null);

  // Shared Item Drawer
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerProductId, setDrawerProductId] = useState<string | null>(null);
  const [drawerLoading, setDrawerLoading] = useState(false);
  const [drawerError, setDrawerError] = useState("");
  const [drawerDetail, setDrawerDetail] =
    useState<AdvisorItemDetailResponse | null>(null);

  // Lot Modal
  const [lotModalOpen, setLotModalOpen] = useState(false);
  const [lotModalProductId, setLotModalProductId] = useState<string | undefined>(
    undefined,
  );

  // Contextual On-Demand AI Panel (0 passive LLM calls!)
  const [aiOpen, setAiOpen] = useState(false);
  const [aiPendingQuestion, setAiPendingQuestion] = useState<string | null>(
    null,
  );
  const [aiProductFocus, setAiProductFocus] = useState<{
    id: string;
    name: string;
  } | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  const commitFilters = useCallback(
    (
      next: AdvisorFilterState,
      { resetPages = true, pushHistory = false } = {},
    ) => {
      setSearchDraft(next.search);
      setLoading(true);
      setErrorMsg("");
      if (resetPages) {
        setSalesPage(1);
        setStockPage(1);
        setProfitPage(1);
        setActionsPage(1);
      }
      const href = buildAdvisorHref(next);
      if (pathname === "/analytics") {
        if (pushHistory) {
          router.push(href, { scroll: false });
        } else {
          router.replace(href, { scroll: false });
        }
      }
    },
    [pathname, router],
  );

  // Lazy fetch ONLY the active tab!
  useEffect(() => {
    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;

    const base = {
      startDate: filters.startDate || undefined,
      endDate: filters.endDate || undefined,
      periodDays: filters.periodDays,
      compareMode: filters.compareMode,
      locationId: filters.locationId || undefined,
      category: filters.category || undefined,
      search: filters.search || undefined,
    };

    let promise: Promise<void>;
    if (filters.advisorTab === "overview") {
      promise = fetchAdvisorOverview(base, ctrl.signal).then((res) => {
        setOverviewData(res);
      });
    } else if (filters.advisorTab === "sales") {
      promise = fetchAdvisorSalesTrend(
        {
          ...base,
          grain: salesGrain,
          viewMode: salesMode,
          sortBy: salesSortBy,
          sortDir: salesSortDir,
          page: salesPage,
          pageSize: 20,
        },
        ctrl.signal,
      ).then((res) => {
        setSalesData(res);
      });
    } else if (filters.advisorTab === "inventory") {
      if (!canViewInventory) {
        promise = Promise.resolve();
      } else {
        promise = fetchAdvisorInventoryExpiry(
          {
            ...base,
            stockFilter,
            page: stockPage,
            pageSize: 20,
          },
          ctrl.signal,
        ).then((res) => {
          setInventoryData(res);
        });
      }
    } else if (filters.advisorTab === "profit") {
      if (!canViewCost) {
        promise = Promise.resolve();
      } else {
        promise = fetchAdvisorProfitability(
          {
            ...base,
            profitFilter,
            page: profitPage,
            pageSize: 20,
          },
          ctrl.signal,
        ).then((res) => {
          setProfitData(res);
        });
      }
    } else {
      promise = fetchAdvisorActions(
        {
          ...base,
          actionCode: actionFilter,
          priority: priorityFilter,
          page: actionsPage,
          pageSize: 20,
        },
        ctrl.signal,
      ).then((res) => {
        setActionsData(res);
      });
    }

    promise
      .then(() => {
        setErrorMsg("");
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setErrorMsg(formatUserFacingError(err));
      })
      .finally(() => {
        if (!ctrl.signal.aborted) {
          setLoading(false);
        }
      });

    return () => {
      ctrl.abort();
    };
  }, [
    filters,
    salesMode,
    salesGrain,
    salesSortBy,
    salesSortDir,
    salesPage,
    stockFilter,
    stockPage,
    profitFilter,
    profitPage,
    actionFilter,
    priorityFilter,
    actionsPage,
    refreshNonce,
    canViewCost,
    canViewInventory,
  ]);

  const activeScope: AdvisorScopeEcho | null = useMemo(() => {
    if (filters.advisorTab === "overview" && overviewData) return overviewData.scope;
    if (filters.advisorTab === "sales" && salesData) return salesData.scope;
    if (filters.advisorTab === "inventory" && inventoryData) return inventoryData.scope;
    if (filters.advisorTab === "profit" && profitData) return profitData.scope;
    if (filters.advisorTab === "actions" && actionsData) return actionsData.scope;
    return (
      overviewData?.scope ??
      salesData?.scope ??
      inventoryData?.scope ??
      profitData?.scope ??
      actionsData?.scope ??
      null
    );
  }, [
    filters.advisorTab,
    overviewData,
    salesData,
    inventoryData,
    profitData,
    actionsData,
  ]);

  const scopeSignature = useMemo(
    () =>
      JSON.stringify({
        tab: filters.advisorTab,
        periodDays: filters.periodDays,
        startDate: filters.startDate,
        endDate: filters.endDate,
        compareMode: filters.compareMode,
        locationId: filters.locationId,
        category: filters.category,
        search: filters.search,
        refreshNonce,
      }),
    [filters, refreshNonce],
  );

  const openItemDrawer = useCallback(
    (productId: string) => {
      setDrawerOpen(true);
      setDrawerProductId(productId);
      setDrawerLoading(true);
      setDrawerError("");
      setDrawerDetail(null);
      fetchAdvisorItemDetail(productId, {
        startDate: filters.startDate || undefined,
        endDate: filters.endDate || undefined,
        periodDays: filters.periodDays,
        compareMode: filters.compareMode,
        locationId: filters.locationId || undefined,
      })
        .then((res) => {
          setDrawerDetail(res);
        })
        .catch((err) => {
          setDrawerError(formatUserFacingError(err));
        })
        .finally(() => {
          setDrawerLoading(false);
        });
    },
    [
      filters.startDate,
      filters.endDate,
      filters.periodDays,
      filters.compareMode,
      filters.locationId,
    ],
  );

  async function handleExport(tab: "sales" | "inventory" | "profit" | "actions") {
    setExporting(true);
    setToastMsg("");
    try {
      const res = await downloadAdvisorCsv(tab, {
        startDate: filters.startDate || undefined,
        endDate: filters.endDate || undefined,
        periodDays: filters.periodDays,
        compareMode: filters.compareMode,
        locationId: filters.locationId || undefined,
        category: filters.category || undefined,
        search: filters.search || undefined,
      });
      setToastMsg(`Đã tải tệp ${res.filename}.`);
    } catch (err) {
      setErrorMsg(formatUserFacingError(err));
    } finally {
      setExporting(false);
    }
  }

  return (
    <div className="space-y-4" data-testid="business-advisor-workspace">
      {/* Shared Scope Bar + 5 Content Tabs */}
      <Card>
        <CardContent className="space-y-3.5 p-4">
          {/* Row 1: Title + Active Scope Echo + Refresh + On-Demand AI Button */}
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-bold text-on-surface">
                  Cố vấn kinh doanh trực quan
                </h2>
                {activeScope ? (
                  <Badge variant="teal">{activeScope.location_name}</Badge>
                ) : null}
              </div>
              <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-text-secondary">
                <span className="inline-flex items-center gap-1 font-medium text-on-surface">
                  <CalendarRange className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                  {activeScope
                    ? activeScope.period_label_vi
                    : `${filters.periodDays} ngày dữ liệu gần nhất`}
                </span>
                {activeScope?.comparison_note_vi ? (
                  <span className="text-amber-700">
                    • {activeScope.comparison_note_vi}
                  </span>
                ) : null}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  setLoading(true);
                  setRefreshNonce((n) => n + 1);
                }}
                data-testid="advisor-refresh-btn"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Làm mới</span>
              </Button>
              {canUseAi ? (
                <Button
                  size="sm"
                  onClick={() => {
                    setAiProductFocus(null);
                    setAiOpen(true);
                  }}
                  data-testid="advisor-open-ai-btn"
                >
                  <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Phân tích AI</span>
                </Button>
              ) : null}
            </div>
          </div>

          {/* Row 2: Shared Filters (Period preset, Compare, Branch, Category, Search) */}
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-12">
            <div className="lg:col-span-3">
              <label className="block text-[11px] font-medium text-text-secondary">
                Kỳ phân tích bán hàng
              </label>
              <select
                aria-label="Chọn kỳ dữ liệu bán hàng"
                value={
                  filters.startDate || filters.endDate
                    ? "custom"
                    : String(filters.periodDays)
                }
                onChange={(e) => {
                  const val = e.target.value;
                  if (val === "custom") return;
                  commitFilters({
                    ...filters,
                    periodDays: Number(val),
                    startDate: "",
                    endDate: "",
                  });
                }}
                className="mt-1 h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                data-testid="advisor-period-select"
              >
                <option value="7">7 ngày dữ liệu gần nhất</option>
                <option value="30">30 ngày dữ liệu gần nhất</option>
                <option value="90">90 ngày dữ liệu gần nhất</option>
                {filters.startDate || filters.endDate ? (
                  <option value="custom">Khoảng ngày tùy chọn</option>
                ) : null}
              </select>
            </div>

            <div className="lg:col-span-2">
              <label className="block text-[11px] font-medium text-text-secondary">
                So sánh kỳ
              </label>
              <select
                aria-label="Chọn chế độ so sánh kỳ"
                value={filters.compareMode}
                onChange={(e) =>
                  commitFilters({
                    ...filters,
                    compareMode: e.target.value as MetricCompareMode,
                  })
                }
                className="mt-1 h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                data-testid="advisor-compare-select"
              >
                <option value="previous_period">Kỳ liền trước</option>
                <option value="same_period_last_year">Cùng kỳ năm trước</option>
                <option value="none">Không so kỳ</option>
              </select>
            </div>

            <div className="lg:col-span-2">
              <label className="block text-[11px] font-medium text-text-secondary">
                Chi nhánh
              </label>
              <select
                aria-label="Lọc theo chi nhánh"
                value={filters.locationId}
                onChange={(e) =>
                  commitFilters({ ...filters, locationId: e.target.value })
                }
                className="mt-1 h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                data-testid="advisor-branch-select"
              >
                <option value="">Tất cả chi nhánh được phép</option>
                {(activeScope?.available_branches ?? []).map((b) => (
                  <option key={b.location_id} value={b.location_id}>
                    {b.location_name}
                  </option>
                ))}
              </select>
            </div>

            <div className="lg:col-span-2">
              <label className="block text-[11px] font-medium text-text-secondary">
                Danh mục
              </label>
              <select
                aria-label="Lọc theo danh mục hàng hóa"
                value={filters.category}
                onChange={(e) =>
                  commitFilters({ ...filters, category: e.target.value })
                }
                className="mt-1 h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                data-testid="advisor-category-select"
              >
                <option value="">Tất cả danh mục</option>
                {(activeScope?.available_categories ?? []).map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </div>

            <form
              className="lg:col-span-3"
              onSubmit={(e) => {
                e.preventDefault();
                commitFilters({ ...filters, search: searchDraft.trim() });
              }}
            >
              <label className="block text-[11px] font-medium text-text-secondary">
                Tìm nhanh mặt hàng
              </label>
              <div className="mt-1 flex items-center gap-1.5">
                <div className="relative flex-1">
                  <Search
                    className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-text-muted"
                    aria-hidden="true"
                  />
                  <input
                    type="search"
                    value={searchDraft}
                    onChange={(e) => setSearchDraft(e.target.value)}
                    placeholder="Tên hoặc mã hàng…"
                    aria-label="Tìm mặt hàng trong Cố vấn kinh doanh"
                    className="h-9 w-full rounded-lg border border-border bg-surface pr-2 pl-8 text-xs text-on-surface"
                    data-testid="advisor-search-input"
                  />
                </div>
                <Button type="submit" size="sm" variant="outline" className="h-9">
                  Lọc
                </Button>
              </div>
            </form>
          </div>

          {/* Row 3: 5 Content Tabs — Responsive wrap on desktop, clean touch-friendly selector on narrow mobile */}
          <div className="border-t border-border pt-3">
            {/* Mobile (<640px) touch-friendly selector with ZERO text clipping */}
            <div className="sm:hidden">
              <label className="sr-only" htmlFor="advisor-mobile-tab-select">
                Chọn mục Cố vấn kinh doanh
              </label>
              <select
                id="advisor-mobile-tab-select"
                value={filters.advisorTab}
                onChange={(e) =>
                  commitFilters(
                    {
                      ...filters,
                      advisorTab: e.target.value as AdvisorTabKey,
                    },
                    { resetPages: false, pushHistory: true },
                  )
                }
                className="h-10 w-full rounded-lg border border-primary/40 bg-primary/5 px-3 text-xs font-semibold text-on-surface"
                data-testid="advisor-mobile-tab-select"
              >
                {ADVISOR_TABS.map((t) => (
                  <option key={t.key} value={t.key}>
                    {t.label}
                  </option>
                ))}
              </select>
            </div>

            {/* Tablet & Desktop 5 clean wrapped tabs (ZERO horizontal scrollbar!) */}
            <div
              role="tablist"
              aria-label="5 nội dung Cố vấn kinh doanh"
              className="hidden flex-wrap items-center gap-1.5 sm:flex"
            >
              {ADVISOR_TABS.map((tab) => {
                const Icon = TAB_ICONS[tab.key];
                const isSelected = filters.advisorTab === tab.key;
                return (
                  <button
                    key={tab.key}
                    type="button"
                    role="tab"
                    aria-selected={isSelected}
                    data-testid={`advisor-subtab-${tab.key}`}
                    onClick={() =>
                      commitFilters(
                        { ...filters, advisorTab: tab.key },
                        { resetPages: false, pushHistory: true },
                      )
                    }
                    className={cn(
                      "inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      isSelected
                        ? "border border-primary bg-primary text-white shadow-xs"
                        : "border border-border bg-surface text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
                    )}
                  >
                    <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    <span>{tab.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Success Toast */}
      {toastMsg ? (
        <div
          className="flex items-center justify-between gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900"
          role="status"
        >
          <span className="inline-flex items-center gap-1.5">
            <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
            {toastMsg}
          </span>
          <button
            type="button"
            onClick={() => setToastMsg("")}
            className="text-emerald-700 hover:underline"
          >
            Đóng
          </button>
        </div>
      ) : null}

      {/* Error State (Independent of charts/controls) */}
      {errorMsg ? (
        <Card className="border-red-200 bg-red-50/50">
          <CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-2 text-xs text-red-800">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{errorMsg}</span>
            </div>
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                setLoading(true);
                setErrorMsg("");
                setRefreshNonce((n) => n + 1);
              }}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Thử tải lại</span>
            </Button>
          </CardContent>
        </Card>
      ) : null}

      {/* Loading Skeleton */}
      {loading ? (
        <div className="space-y-4" aria-label="Đang tải dữ liệu Cố vấn kinh doanh">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Skeleton className="h-28 rounded-xl" />
            <Skeleton className="h-28 rounded-xl" />
            <Skeleton className="h-28 rounded-xl" />
            <Skeleton className="h-28 rounded-xl" />
          </div>
          <Skeleton className="h-72 w-full rounded-xl" />
        </div>
      ) : null}

      {/* Active Tab Content */}
      {!loading && filters.advisorTab === "overview" && overviewData ? (
        <AdvisorOverviewTab
          data={overviewData}
          canUseAi={canUseAi}
          onSelectTab={(nextTab) =>
            commitFilters(
              { ...filters, advisorTab: nextTab },
              { resetPages: false, pushHistory: true },
            )
          }
          onInspectProduct={openItemDrawer}
          onAskAi={(q) => {
            setAiProductFocus(null);
            setAiPendingQuestion(q);
            setAiOpen(true);
          }}
        />
      ) : null}

      {!loading && filters.advisorTab === "sales" && salesData ? (
        <AdvisorSalesTrendTab
          data={salesData}
          viewMode={salesMode}
          grain={salesGrain}
          sortBy={salesSortBy}
          sortDir={salesSortDir}
          page={salesPage}
          exporting={exporting}
          onChangeViewMode={(m) => {
            setLoading(true);
            setSalesMode(m);
            setSalesPage(1);
          }}
          onChangeGrain={(g) => {
            setLoading(true);
            setSalesGrain(g);
          }}
          onChangeSort={(by, dir) => {
            setLoading(true);
            setSalesSortBy(by);
            setSalesSortDir(dir);
            setSalesPage(1);
          }}
          onChangePage={(p) => {
            setLoading(true);
            setSalesPage(p);
          }}
          onInspectProduct={openItemDrawer}
          onExportCsv={() => void handleExport("sales")}
        />
      ) : null}

      {!loading && filters.advisorTab === "inventory" ? (
        !canViewInventory ? (
          <Card>
            <CardContent className="p-8 text-center text-xs text-text-secondary">
              Tài khoản chưa được cấp quyền xem dữ liệu tồn kho và lô hạn dùng.
            </CardContent>
          </Card>
        ) : inventoryData ? (
          <AdvisorInventoryExpiryTab
            data={inventoryData}
            stockFilter={stockFilter}
            page={stockPage}
            canAdjustInventory={canAdjustInventory}
            exporting={exporting}
            onChangeStockFilter={(next) => {
              setLoading(true);
              setStockFilter(next);
              setStockPage(1);
            }}
            onChangePage={(p) => {
              setLoading(true);
              setStockPage(p);
            }}
            onInspectProduct={openItemDrawer}
            onOpenLotModal={(pid) => {
              setLotModalProductId(pid);
              setLotModalOpen(true);
            }}
            onLotMutated={(msg) => {
              setToastMsg(msg);
              setLoading(true);
              setRefreshNonce((n) => n + 1);
            }}
            onExportCsv={() => void handleExport("inventory")}
          />
        ) : null
      ) : null}

      {!loading && filters.advisorTab === "profit" ? (
        <AdvisorProfitTab
          canViewCost={canViewCost}
          data={profitData}
          profitFilter={profitFilter}
          page={profitPage}
          exporting={exporting}
          onChangeProfitFilter={(next) => {
            setLoading(true);
            setProfitFilter(next);
            setProfitPage(1);
          }}
          onChangePage={(p) => {
            setLoading(true);
            setProfitPage(p);
          }}
          onInspectProduct={openItemDrawer}
          onExportCsv={() => void handleExport("profit")}
        />
      ) : null}

      {!loading && filters.advisorTab === "actions" && actionsData ? (
        <AdvisorActionsTab
          data={actionsData}
          actionFilter={actionFilter}
          priorityFilter={priorityFilter}
          page={actionsPage}
          periodDays={filters.periodDays}
          startDate={filters.startDate}
          endDate={filters.endDate}
          exporting={exporting}
          onChangeActionFilter={(c) => {
            setLoading(true);
            setActionFilter(c);
            setActionsPage(1);
          }}
          onChangePriorityFilter={(p) => {
            setLoading(true);
            setPriorityFilter(p);
            setActionsPage(1);
          }}
          onChangePage={(p) => {
            setLoading(true);
            setActionsPage(p);
          }}
          onInspectProduct={openItemDrawer}
          onExportCsv={() => void handleExport("actions")}
        />
      ) : null}

      {/* Shared Modals & Drawers */}
      <AdvisorItemDrawer
        open={drawerOpen}
        loading={drawerLoading}
        errorMsg={drawerError}
        detail={drawerDetail}
        canAdjustInventory={canAdjustInventory}
        canUseAi={canUseAi}
        onClose={() => setDrawerOpen(false)}
        onRetry={() => drawerProductId && openItemDrawer(drawerProductId)}
        onOpenLotModal={(pid) => {
          setDrawerOpen(false);
          setLotModalProductId(pid);
          setLotModalOpen(true);
        }}
        onAskAiForItem={(pid, pname) => {
          setDrawerOpen(false);
          setAiProductFocus({ id: pid, name: pname });
          setAiPendingQuestion(
            `Vì sao mặt hàng "${pname}" cần chú ý trong kỳ này và quản lý nên kiểm tra gì trước?`,
          );
          setAiOpen(true);
        }}
      />

      <LotEntryModal
        open={lotModalOpen}
        branches={activeScope?.available_branches ?? []}
        defaultLocationId={filters.locationId}
        defaultProductId={lotModalProductId}
        onClose={() => setLotModalOpen(false)}
        onSuccess={(msg) => {
          setToastMsg(msg);
          setLoading(true);
          setRefreshNonce((n) => n + 1);
        }}
      />

      <AdvisorAiPanel
        open={aiOpen}
        activeTab={filters.advisorTab}
        periodDays={filters.periodDays}
        startDate={filters.startDate}
        endDate={filters.endDate}
        compareMode={filters.compareMode}
        locationId={filters.locationId}
        category={filters.category}
        focusedProductId={aiProductFocus?.id ?? null}
        focusedProductName={aiProductFocus?.name ?? null}
        pendingQuestion={aiPendingQuestion}
        scopeSignature={scopeSignature}
        onClearPendingQuestion={() => setAiPendingQuestion(null)}
        onClose={() => setAiOpen(false)}
      />
    </div>
  );
}
