"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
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
  RotateCcw,
  Search,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import {
  ADVISOR_TABS,
  type AdvisorFilterState,
  DEFAULT_ADVISOR_FILTERS,
  buildAdvisorHref,
  parseAdvisorFiltersFromSearchParams,
} from "@/components/advisor/advisor-helpers";
import {
  AdvisorOverviewTab,
  type OverviewDrilldownPreset,
} from "@/components/advisor/advisor-overview-tab";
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
import { TENANT_CONTEXT_CHANGED_EVENT } from "@/lib/api/client";
import {
  invalidateAdvisorCache,
  readAdvisorCache,
  runDeduplicatedAdvisorFetch,
} from "@/lib/api/runtime-cache";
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

function TabChunkFallback() {
  return (
    <div className="space-y-4" aria-label="Đang tải nội dung mục đã chọn">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
      </div>
      <Skeleton className="h-72 w-full rounded-xl" />
    </div>
  );
}

const AdvisorSalesTrendTab = dynamic(
  () =>
    import("@/components/advisor/advisor-sales-trend-tab").then(
      (mod) => mod.AdvisorSalesTrendTab,
    ),
  { loading: TabChunkFallback },
);

const AdvisorInventoryExpiryTab = dynamic(
  () =>
    import("@/components/advisor/advisor-inventory-expiry-tab").then(
      (mod) => mod.AdvisorInventoryExpiryTab,
    ),
  { loading: TabChunkFallback },
);

const AdvisorProfitTab = dynamic(
  () =>
    import("@/components/advisor/advisor-profit-tab").then(
      (mod) => mod.AdvisorProfitTab,
    ),
  { loading: TabChunkFallback },
);

const AdvisorActionsTab = dynamic(
  () =>
    import("@/components/advisor/advisor-actions-tab").then(
      (mod) => mod.AdvisorActionsTab,
    ),
  { loading: TabChunkFallback },
);

const AdvisorItemDrawer = dynamic(
  () =>
    import("@/components/advisor/advisor-item-drawer").then(
      (mod) => mod.AdvisorItemDrawer,
    ),
);

const LotEntryModal = dynamic(
  () =>
    import("@/components/advisor/lot-entry-modal").then(
      (mod) => mod.LotEntryModal,
    ),
);

const AdvisorAiPanel = dynamic(
  () =>
    import("@/components/advisor/advisor-ai-panel").then(
      (mod) => mod.AdvisorAiPanel,
    ),
);

export interface BusinessAdvisorWorkspaceProps {
  userScopeKey?: string;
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
  userScopeKey = "anon",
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

  const [searchEdit, setSearchEdit] = useState<{
    base: string;
    draft: string;
  }>({ base: filters.search, draft: filters.search });
  const searchDraft =
    searchEdit.base === filters.search ? searchEdit.draft : filters.search;

  const customBaseKey = `${filters.startDate}|${filters.endDate}`;
  const [customDateEdit, setCustomDateEdit] = useState<{
    baseKey: string;
    open: boolean;
    start: string;
    end: string;
  }>({
    baseKey: customBaseKey,
    open: Boolean(filters.startDate || filters.endDate),
    start: filters.startDate,
    end: filters.endDate,
  });
  const customDateMode =
    customDateEdit.baseKey === customBaseKey
      ? customDateEdit.open
      : Boolean(filters.startDate || filters.endDate);
  const customStartDraft =
    customDateEdit.baseKey === customBaseKey
      ? customDateEdit.start
      : filters.startDate;
  const customEndDraft =
    customDateEdit.baseKey === customBaseKey
      ? customDateEdit.end
      : filters.endDate;

  const [dateValidationMsg, setDateValidationMsg] = useState("");
  const [refreshNonce, setRefreshNonce] = useState(0);
  const [tenantEpoch, setTenantEpoch] = useState(0);

  // Per-tab local view controls (isolated per tab so changing tab A never triggers tab B)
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
  const [isRefreshing, setIsRefreshing] = useState(false);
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

  // Refs to read whether active tab already has data (avoid unnecessary effect dependencies)
  const hasTabDataRef = useRef<Record<AdvisorTabKey, boolean>>({
    overview: false,
    sales: false,
    inventory: false,
    profit: false,
    actions: false,
  });

  // Shared Item Drawer
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerProductId, setDrawerProductId] = useState<string | null>(null);
  const [drawerLoading, setDrawerLoading] = useState(false);
  const [drawerError, setDrawerError] = useState("");
  const [drawerDetail, setDrawerDetail] =
    useState<AdvisorItemDetailResponse | null>(null);
  const drawerAbortRef = useRef<AbortController | null>(null);
  const drawerSeqRef = useRef(0);

  // Lot Modal
  const [lotModalOpen, setLotModalOpen] = useState(false);
  const [lotModalProductId, setLotModalProductId] = useState<
    string | undefined
  >(undefined);

  // Contextual On-Demand AI Side Panel (0 passive LLM calls!)
  const [aiOpen, setAiOpen] = useState(false);
  const [aiPendingQuestion, setAiPendingQuestion] = useState<string | null>(
    null,
  );
  const [aiProductFocus, setAiProductFocus] = useState<{
    id: string;
    name: string;
  } | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const reqSeqRef = useRef(0);
  const forceNextFetchRef = useRef(false);

  // Clear all in-memory Advisor cache & displayed data immediately on tenant switch
  useEffect(() => {
    const onTenantChanged = () => {
      invalidateAdvisorCache();
      setOverviewData(null);
      setSalesData(null);
      setInventoryData(null);
      setProfitData(null);
      setActionsData(null);
      hasTabDataRef.current = {
        overview: false,
        sales: false,
        inventory: false,
        profit: false,
        actions: false,
      };
      forceNextFetchRef.current = true;
      setTenantEpoch((prev) => prev + 1);
    };
    window.addEventListener(TENANT_CONTEXT_CHANGED_EVENT, onTenantChanged);
    return () =>
      window.removeEventListener(TENANT_CONTEXT_CHANGED_EVENT, onTenantChanged);
  }, []);

  const commitFilters = useCallback(
    (
      next: AdvisorFilterState,
      { resetPages = true, pushHistory = false } = {},
    ) => {
      const href = buildAdvisorHref(next);
      if (typeof window !== "undefined") {
        const currentHref = `${window.location.pathname}${window.location.search}`;
        if (currentHref === href) {
          // Clicking the already-active tab or committing identical filters is a strict no-op
          return;
        }
      }

      setSearchEdit({ base: next.search, draft: next.search });
      setErrorMsg("");
      if (resetPages) {
        setSalesPage(1);
        setStockPage(1);
        setProfitPage(1);
        setActionsPage(1);
      }

      if (typeof window !== "undefined" && pathname === "/advisor") {
        // Native Next.js 16 History API integration updates useSearchParams() with 0 RSC round-trips
        if (pushHistory) {
          window.history.pushState(null, "", href);
        } else {
          window.history.replaceState(null, "", href);
        }
      } else if (pushHistory) {
        router.push(href, { scroll: false });
      } else {
        router.replace(href, { scroll: false });
      }
    },
    [pathname, router],
  );

  // Debounced search input (320ms) so typing feels responsive without firing a query on every keystroke
  useEffect(() => {
    const trimmed = searchDraft.trim();
    if (trimmed === filters.search) return;
    const timer = window.setTimeout(() => {
      commitFilters({ ...filters, search: trimmed });
    }, 320);
    return () => window.clearTimeout(timer);
  }, [searchDraft, filters, commitFilters]);

  // Tab-specific cache key: isolates each tab's controls AND user/tenant/permission scope
  const activeRequestKey = useMemo(() => {
    const shared = `${userScopeKey}|t${tenantEpoch}|c${canViewCost ? 1 : 0}|i${canViewInventory ? 1 : 0}|p=${filters.periodDays}|s=${filters.startDate}|e=${filters.endDate}|cmp=${filters.compareMode}|loc=${filters.locationId}|cat=${filters.category}|q=${filters.search}`;
    if (filters.advisorTab === "overview") {
      return `overview|${shared}`;
    }
    if (filters.advisorTab === "sales") {
      return `sales|${shared}|m=${salesMode}|g=${salesGrain}|sb=${salesSortBy}|sd=${salesSortDir}|pg=${salesPage}`;
    }
    if (filters.advisorTab === "inventory") {
      return `inventory|${shared}|sf=${stockFilter}|pg=${stockPage}`;
    }
    if (filters.advisorTab === "profit") {
      return `profit|${shared}|pf=${profitFilter}|pg=${profitPage}`;
    }
    return `actions|${shared}|ac=${actionFilter}|pr=${priorityFilter}|pg=${actionsPage}`;
  }, [
    userScopeKey,
    tenantEpoch,
    canViewCost,
    canViewInventory,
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
  ]);

  const isActiveTabRestricted =
    (filters.advisorTab === "inventory" && !canViewInventory) ||
    (filters.advisorTab === "profit" && !canViewCost);

  // Lazy fetch ONLY the active tab, with scoped in-memory cache + deduplication + stale-response guard
  useEffect(() => {
    const activeTab = filters.advisorTab;
    const force = forceNextFetchRef.current;
    forceNextFetchRef.current = false;

    abortRef.current?.abort();
    const seq = ++reqSeqRef.current;
    const ctrl = new AbortController();
    abortRef.current = ctrl;

    // Restricted tabs require zero API calls
    if (isActiveTabRestricted) {
      return () => {
        ctrl.abort();
      };
    }

    async function runFetch() {
      await Promise.resolve();
      if (seq !== reqSeqRef.current || ctrl.signal.aborted) return;

      // Warm cache hit -> instant tab switch (0ms network!)
      if (!force) {
        if (activeTab === "overview") {
          const hit =
            readAdvisorCache<AdvisorOverviewResponse>(activeRequestKey);
          if (hit) {
            setOverviewData(hit);
            hasTabDataRef.current.overview = true;
            setLoading(false);
            setIsRefreshing(false);
            setErrorMsg("");
            return;
          }
        } else if (activeTab === "sales") {
          const hit =
            readAdvisorCache<AdvisorSalesTrendResponse>(activeRequestKey);
          if (hit) {
            setSalesData(hit);
            hasTabDataRef.current.sales = true;
            setLoading(false);
            setIsRefreshing(false);
            setErrorMsg("");
            return;
          }
        } else if (activeTab === "inventory") {
          const hit =
            readAdvisorCache<AdvisorInventoryExpiryResponse>(activeRequestKey);
          if (hit) {
            setInventoryData(hit);
            hasTabDataRef.current.inventory = true;
            setLoading(false);
            setIsRefreshing(false);
            setErrorMsg("");
            return;
          }
        } else if (activeTab === "profit") {
          const hit =
            readAdvisorCache<AdvisorProfitabilityResponse>(activeRequestKey);
          if (hit) {
            setProfitData(hit);
            hasTabDataRef.current.profit = true;
            setLoading(false);
            setIsRefreshing(false);
            setErrorMsg("");
            return;
          }
        } else {
          const hit =
            readAdvisorCache<AdvisorActionsResponse>(activeRequestKey);
          if (hit) {
            setActionsData(hit);
            hasTabDataRef.current.actions = true;
            setLoading(false);
            setIsRefreshing(false);
            setErrorMsg("");
            return;
          }
        }
      }

      // Keep current tab content visible while refreshing same tab; show skeleton only on first load
      if (hasTabDataRef.current[activeTab]) {
        setIsRefreshing(true);
        setLoading(false);
      } else {
        setLoading(true);
        setIsRefreshing(false);
      }

      const base = {
        startDate: filters.startDate || undefined,
        endDate: filters.endDate || undefined,
        periodDays: filters.periodDays,
        compareMode: filters.compareMode,
        locationId: filters.locationId || undefined,
        category: filters.category || undefined,
        search: filters.search || undefined,
      };

      try {
        if (activeTab === "overview") {
          const res = await runDeduplicatedAdvisorFetch(
            activeRequestKey,
            () => fetchAdvisorOverview(base, ctrl.signal),
            { force, signal: ctrl.signal },
          );
          if (seq !== reqSeqRef.current || ctrl.signal.aborted) return;
          setOverviewData(res);
          hasTabDataRef.current.overview = true;
        } else if (activeTab === "sales") {
          const res = await runDeduplicatedAdvisorFetch(
            activeRequestKey,
            () =>
              fetchAdvisorSalesTrend(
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
              ),
            { force, signal: ctrl.signal },
          );
          if (seq !== reqSeqRef.current || ctrl.signal.aborted) return;
          setSalesData(res);
          hasTabDataRef.current.sales = true;
        } else if (activeTab === "inventory") {
          const res = await runDeduplicatedAdvisorFetch(
            activeRequestKey,
            () =>
              fetchAdvisorInventoryExpiry(
                {
                  ...base,
                  stockFilter,
                  page: stockPage,
                  pageSize: 20,
                },
                ctrl.signal,
              ),
            { force, signal: ctrl.signal },
          );
          if (seq !== reqSeqRef.current || ctrl.signal.aborted) return;
          setInventoryData(res);
          hasTabDataRef.current.inventory = true;
        } else if (activeTab === "profit") {
          const res = await runDeduplicatedAdvisorFetch(
            activeRequestKey,
            () =>
              fetchAdvisorProfitability(
                {
                  ...base,
                  profitFilter,
                  page: profitPage,
                  pageSize: 20,
                },
                ctrl.signal,
              ),
            { force, signal: ctrl.signal },
          );
          if (seq !== reqSeqRef.current || ctrl.signal.aborted) return;
          setProfitData(res);
          hasTabDataRef.current.profit = true;
        } else {
          const res = await runDeduplicatedAdvisorFetch(
            activeRequestKey,
            () =>
              fetchAdvisorActions(
                {
                  ...base,
                  actionCode: actionFilter,
                  priority: priorityFilter,
                  page: actionsPage,
                  pageSize: 20,
                },
                ctrl.signal,
              ),
            { force, signal: ctrl.signal },
          );
          if (seq !== reqSeqRef.current || ctrl.signal.aborted) return;
          setActionsData(res);
          hasTabDataRef.current.actions = true;
        }
        setErrorMsg("");
      } catch (err) {
        if (seq !== reqSeqRef.current) return;
        if (err instanceof DOMException && err.name === "AbortError") return;
        setErrorMsg(formatUserFacingError(err));
      } finally {
        if (seq === reqSeqRef.current) {
          setLoading(false);
          setIsRefreshing(false);
        }
      }
    }

    void runFetch();

    return () => {
      ctrl.abort();
    };
    // Intentionally keyed on activeRequestKey + refreshNonce so switching controls on another tab never refetches
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeRequestKey, isActiveTabRestricted, refreshNonce]);

  const activeScope: AdvisorScopeEcho | null = useMemo(() => {
    if (filters.advisorTab === "overview" && overviewData)
      return overviewData.scope;
    if (filters.advisorTab === "sales" && salesData) return salesData.scope;
    if (filters.advisorTab === "inventory" && inventoryData)
      return inventoryData.scope;
    if (filters.advisorTab === "profit" && profitData) return profitData.scope;
    if (filters.advisorTab === "actions" && actionsData)
      return actionsData.scope;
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
        tenantEpoch,
      }),
    [filters, refreshNonce, tenantEpoch],
  );

  const hasNonDefaultFilters =
    filters.periodDays !== DEFAULT_ADVISOR_FILTERS.periodDays ||
    Boolean(filters.startDate) ||
    Boolean(filters.endDate) ||
    filters.compareMode !== DEFAULT_ADVISOR_FILTERS.compareMode ||
    Boolean(filters.locationId) ||
    Boolean(filters.category) ||
    Boolean(filters.search);

  const triggerManualRefresh = useCallback(() => {
    invalidateAdvisorCache();
    forceNextFetchRef.current = true;
    setErrorMsg("");
    setRefreshNonce((n) => n + 1);
  }, []);

  const openItemDrawer = useCallback(
    (productId: string) => {
      drawerAbortRef.current?.abort();
      const ctrl = new AbortController();
      drawerAbortRef.current = ctrl;
      const seq = ++drawerSeqRef.current;

      setDrawerOpen(true);
      setDrawerProductId(productId);
      setDrawerLoading(true);
      setDrawerError("");
      setDrawerDetail(null);

      fetchAdvisorItemDetail(
        productId,
        {
          startDate: filters.startDate || undefined,
          endDate: filters.endDate || undefined,
          periodDays: filters.periodDays,
          compareMode: filters.compareMode,
          locationId: filters.locationId || undefined,
        },
        ctrl.signal,
      )
        .then((res) => {
          if (seq !== drawerSeqRef.current || ctrl.signal.aborted) return;
          setDrawerDetail(res);
        })
        .catch((err) => {
          if (seq !== drawerSeqRef.current) return;
          if (err instanceof DOMException && err.name === "AbortError") return;
          setDrawerError(formatUserFacingError(err));
        })
        .finally(() => {
          if (seq === drawerSeqRef.current) {
            setDrawerLoading(false);
          }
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

  useEffect(() => {
    return () => {
      drawerAbortRef.current?.abort();
    };
  }, []);

  const handleOverviewSelectTab = useCallback(
    (nextTab: AdvisorTabKey, preset?: OverviewDrilldownPreset) => {
      if (preset?.salesMode) {
        setSalesMode(preset.salesMode);
        setSalesPage(1);
      }
      if (preset?.stockFilter) {
        setStockFilter(preset.stockFilter);
        setStockPage(1);
      }
      if (preset?.profitFilter) {
        setProfitFilter(preset.profitFilter);
        setProfitPage(1);
      }
      commitFilters(
        { ...filters, advisorTab: nextTab },
        { resetPages: false, pushHistory: true },
      );
    },
    [commitFilters, filters],
  );

  const handleAiNavigateLink = useCallback(
    (href: string) => {
      try {
        const parsedUrl = new URL(href, window.location.origin);
        if (parsedUrl.pathname === "/advisor") {
          const parsed = parseAdvisorFiltersFromSearchParams(
            parsedUrl.searchParams,
          );
          const pid = parsedUrl.searchParams.get("product_id");
          commitFilters(parsed, { resetPages: false, pushHistory: true });
          if (pid) {
            openItemDrawer(pid);
          }
          return;
        }
      } catch {
        // Fall through to standard navigation
      }
      router.push(href);
    },
    [commitFilters, openItemDrawer, router],
  );

  async function handleExport(
    tab: "sales" | "inventory" | "profit" | "actions",
  ) {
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

  function handleApplyCustomRange() {
    setDateValidationMsg("");
    if (!customStartDraft || !customEndDraft) {
      setDateValidationMsg("Vui lòng chọn đầy đủ ngày bắt đầu và ngày kết thúc.");
      return;
    }
    if (customStartDraft > customEndDraft) {
      setDateValidationMsg("Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.");
      return;
    }
    commitFilters({
      ...filters,
      startDate: customStartDraft,
      endDate: customEndDraft,
    });
  }

  return (
    <div className="space-y-4" data-testid="business-advisor-workspace">
      {/* Shared Scope Bar + 5 Content Tabs */}
      <Card>
        <CardContent className="space-y-3.5 p-4">
          {/* Row 1: Title + Active Scope Echo + Refresh + On-Demand AI Toggle */}
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-bold text-on-surface">
                  Cố vấn kinh doanh
                </h2>
                {activeScope ? (
                  <Badge variant="teal">{activeScope.location_name}</Badge>
                ) : null}
                {filters.category ? (
                  <Badge variant="neutral">Nhóm: {filters.category}</Badge>
                ) : null}
                {filters.search ? (
                  <Badge variant="neutral">Tìm: “{filters.search}”</Badge>
                ) : null}
                {isRefreshing ? (
                  <span className="text-[11px] font-medium text-primary">
                    Đang cập nhật…
                  </span>
                ) : null}
              </div>
              <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-text-secondary">
                <span className="inline-flex items-center gap-1 font-medium text-on-surface">
                  <CalendarRange
                    className="h-3.5 w-3.5 text-primary"
                    aria-hidden="true"
                  />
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
              {hasNonDefaultFilters ? (
                <Button
                  size="sm"
                  variant="outline"
                onClick={() => {
                  setCustomDateEdit({
                    baseKey: customBaseKey,
                    open: false,
                    start: "",
                    end: "",
                  });
                  setDateValidationMsg("");
                  commitFilters({
                    ...DEFAULT_ADVISOR_FILTERS,
                    advisorTab: filters.advisorTab,
                  });
                }}
                  data-testid="advisor-reset-filters-btn"
                >
                  <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Đặt lại lọc</span>
                </Button>
              ) : null}
              <Button
                size="sm"
                variant="outline"
                onClick={triggerManualRefresh}
                disabled={isRefreshing}
                data-testid="advisor-refresh-btn"
              >
                <RefreshCw
                  className={cn("h-3.5 w-3.5", isRefreshing && "animate-spin")}
                  aria-hidden="true"
                />
                <span>Làm mới</span>
              </Button>
              {canUseAi ? (
                <Button
                  size="sm"
                  variant={aiOpen ? "outline" : "primary"}
                  onClick={() => {
                    if (aiOpen) {
                      setAiOpen(false);
                    } else {
                      setAiProductFocus(null);
                      setAiOpen(true);
                    }
                  }}
                  data-testid="advisor-open-ai-btn"
                >
                  <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{aiOpen ? "Ẩn trợ lý AI" : "Hỏi trợ lý AI"}</span>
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
                  customDateMode || filters.startDate || filters.endDate
                    ? "custom"
                    : String(filters.periodDays)
                }
                onChange={(e) => {
                  const val = e.target.value;
                  if (val === "custom") {
                    setCustomDateEdit({
                      baseKey: customBaseKey,
                      open: true,
                      start:
                        filters.startDate ||
                        activeScope?.effective_period?.start_date ||
                        "",
                      end:
                        filters.endDate ||
                        activeScope?.effective_period?.end_date ||
                        "",
                    });
                    setDateValidationMsg("");
                    return;
                  }
                  setCustomDateEdit({
                    baseKey: customBaseKey,
                    open: false,
                    start: "",
                    end: "",
                  });
                  setDateValidationMsg("");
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
                <option value="custom">Khoảng ngày tùy chọn</option>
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
                Nhóm hàng
              </label>
              <select
                aria-label="Lọc theo nhóm hàng"
                value={filters.category}
                onChange={(e) =>
                  commitFilters({ ...filters, category: e.target.value })
                }
                className="mt-1 h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                data-testid="advisor-category-select"
              >
                <option value="">Tất cả nhóm hàng</option>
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
                    onChange={(e) =>
                      setSearchEdit({
                        base: filters.search,
                        draft: e.target.value,
                      })
                    }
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

          {/* Optional Custom Date Range Row */}
          {customDateMode ? (
            <div className="flex flex-wrap items-end gap-2.5 rounded-lg border border-border bg-surface-subtle/50 p-3">
              <div>
                <label className="block text-[11px] font-medium text-text-secondary">
                  Từ ngày
                </label>
                <input
                  type="date"
                  value={customStartDraft}
                  onChange={(e) =>
                    setCustomDateEdit({
                      baseKey: customBaseKey,
                      open: true,
                      start: e.target.value,
                      end: customEndDraft,
                    })
                  }
                  className="mt-1 h-8 rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-text-secondary">
                  Đến ngày
                </label>
                <input
                  type="date"
                  value={customEndDraft}
                  onChange={(e) =>
                    setCustomDateEdit({
                      baseKey: customBaseKey,
                      open: true,
                      start: customStartDraft,
                      end: e.target.value,
                    })
                  }
                  className="mt-1 h-8 rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                />
              </div>
              <Button size="sm" onClick={handleApplyCustomRange}>
                Áp dụng khoảng ngày
              </Button>
              {dateValidationMsg ? (
                <p className="text-xs text-red-700">{dateValidationMsg}</p>
              ) : null}
            </div>
          ) : null}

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

            {/* Tablet & Desktop 5 clean wrapped tabs */}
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
                      "inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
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
            <CheckCircle2
              className="h-4 w-4 text-emerald-600"
              aria-hidden="true"
            />
            {toastMsg}
          </span>
          <button
            type="button"
            onClick={() => setToastMsg("")}
            className="cursor-pointer text-emerald-700 hover:underline"
          >
            Đóng
          </button>
        </div>
      ) : null}

      {/* Main Content Area + Docked Non-Blocking AI Side Panel on Desktop */}
      <div className={cn(aiOpen && "xl:flex xl:items-start xl:gap-4")}>
        <div className="min-w-0 flex-1 space-y-4">
          {/* Error State (Independent of charts/controls) */}
          {errorMsg ? (
            <Card className="border-red-200 bg-red-50/50">
              <CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex items-start gap-2 text-xs text-red-800">
                  <AlertTriangle
                    className="mt-0.5 h-4 w-4 shrink-0"
                    aria-hidden="true"
                  />
                  <span>{errorMsg}</span>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={triggerManualRefresh}
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Thử tải lại</span>
                </Button>
              </CardContent>
            </Card>
          ) : null}

          {/* Initial Loading Skeleton (Only when tab is allowed and has no data yet) */}
          {!isActiveTabRestricted && loading ? (
            <div
              className="space-y-4"
              aria-label="Đang tải dữ liệu Cố vấn kinh doanh"
            >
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
              canViewInventory={canViewInventory}
              canUseAi={canUseAi}
              onSelectTab={handleOverviewSelectTab}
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
                setSalesMode(m);
                setSalesPage(1);
              }}
              onChangeGrain={(g) => {
                setSalesGrain(g);
              }}
              onChangeSort={(by, dir) => {
                setSalesSortBy(by);
                setSalesSortDir(dir);
                setSalesPage(1);
              }}
              onChangePage={(p) => {
                setSalesPage(p);
              }}
              onInspectProduct={openItemDrawer}
              onExportCsv={() => void handleExport("sales")}
            />
          ) : null}

          {(!loading || isActiveTabRestricted) && filters.advisorTab === "inventory" ? (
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
                  setStockFilter(next);
                  setStockPage(1);
                }}
                onChangePage={(p) => {
                  setStockPage(p);
                }}
                onInspectProduct={openItemDrawer}
                onOpenLotModal={(pid) => {
                  setLotModalProductId(pid);
                  setLotModalOpen(true);
                }}
                onLotMutated={(msg) => {
                  setToastMsg(msg);
                  triggerManualRefresh();
                }}
                onExportCsv={() => void handleExport("inventory")}
              />
            ) : null
          ) : null}

          {(!loading || isActiveTabRestricted) && filters.advisorTab === "profit" ? (
            <AdvisorProfitTab
              canViewCost={canViewCost}
              data={profitData}
              profitFilter={profitFilter}
              page={profitPage}
              exporting={exporting}
              onChangeProfitFilter={(next) => {
                setProfitFilter(next);
                setProfitPage(1);
              }}
              onChangePage={(p) => {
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
              canAdjustInventory={canAdjustInventory}
              onChangeActionFilter={(c) => {
                setActionFilter(c);
                setActionsPage(1);
              }}
              onChangePriorityFilter={(p) => {
                setPriorityFilter(p);
                setActionsPage(1);
              }}
              onChangePage={(p) => {
                setActionsPage(p);
              }}
              onInspectProduct={openItemDrawer}
              onOpenLotModal={(pid) => {
                setLotModalProductId(pid);
                setLotModalOpen(true);
              }}
              onActionCreated={() => {
                invalidateAdvisorCache();
              }}
              onExportCsv={() => void handleExport("actions")}
            />
          ) : null}
        </div>

        {/* Non-blocking Side Panel AI on Desktop (xl:), Drawer on Narrow Viewports */}
        {aiOpen ? (
          <AdvisorAiPanel
            open={aiOpen}
            canViewCost={canViewCost}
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
            onNavigateLink={handleAiNavigateLink}
            onClose={() => setAiOpen(false)}
          />
        ) : null}
      </div>

      {/* Lazily Mounted Modals & Drawers (Zero bundle cost until opened + fresh modal state every open!) */}
      {drawerOpen ? (
        <AdvisorItemDrawer
          open={drawerOpen}
          loading={drawerLoading}
          errorMsg={drawerError}
          detail={drawerDetail}
          canAdjustInventory={canAdjustInventory}
          canUseAi={canUseAi}
          onClose={() => {
            drawerAbortRef.current?.abort();
            setDrawerOpen(false);
          }}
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
      ) : null}

      {lotModalOpen ? (
        <LotEntryModal
          open={lotModalOpen}
          branches={activeScope?.available_branches ?? []}
          defaultLocationId={filters.locationId}
          defaultProductId={lotModalProductId}
          onClose={() => setLotModalOpen(false)}
          onSuccess={(msg) => {
            setToastMsg(msg);
            triggerManualRefresh();
          }}
        />
      ) : null}
    </div>
  );
}
