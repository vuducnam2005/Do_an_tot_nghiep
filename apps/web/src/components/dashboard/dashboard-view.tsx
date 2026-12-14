"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  Activity,
  ArrowDown,
  ArrowUp,
  Banknote,
  ChevronUp,
  Database,
  EyeOff,
  GripVertical,
  Info,
  LayoutGrid,
  PackageCheck,
  ReceiptText,
  RefreshCw,
  ShoppingBag,
  Sparkles,
  Target,
  TrendingUp,
  Warehouse,
} from "lucide-react";
import { buildAdvisorHref } from "@/components/advisor/advisor-helpers";
import { BranchPerformanceCard } from "@/components/dashboard/branch-performance-card";
import { CategoryBreakdownCard } from "@/components/dashboard/category-breakdown-card";
import {
  type BuilderDrawerTab,
  DashboardBuilderDrawer,
} from "@/components/dashboard/dashboard-builder-drawer";
import { DashboardContextStrip } from "@/components/dashboard/dashboard-context-strip";
import { DashboardToolbar } from "@/components/dashboard/dashboard-toolbar";
import {
  ACTIVE_DASHBOARD_WIDGET_IDS,
  buildAnalyticsHrefFromDashboardFilters,
  buildAnomaliesHrefFromDashboardFilters,
  buildAssistantHrefFromDashboardFilters,
  buildDefaultPermittedWidgets,
  buildForecastingHrefFromDashboardFilters,
  buildMetricTrendSeries,
  buildReportsHrefFromDashboardFilters,
  computePresetDateRange,
  type DashboardDeepTabKey,
  type DashboardFilterState,
  type DashboardMetricKey,
  DEFAULT_DASHBOARD_FILTERS,
  formFiltersToSavedFilterState,
  getForecastErrorCardInfo,
  getGrowthKpiDisplay,
  getMetricComparisonBadge,
  getScopedForecastErrorCardInfo,
  getWidgetColSpanClass,
  hasActiveScopeFilter,
  isDashboardFilterSupportedForScopedForecast,
  isForecastAlignedForDashboard,
  isScopedForecastAlignedForDashboard,
  moveVisibleWidgetPlacement,
  moveWidgetPlacement,
  parseDashboardFiltersFromSearchParams,
  reorderWidgetById,
  resolveDashboardFetchPlan,
  resolveDashboardScopedForecastTarget,
  savedFilterStateToFormFilters,
  serializeDashboardFiltersToQuery,
  setWidgetSize,
  setWidgetVisibility,
  type TrendWindowOption,
  WIDGET_SIZE_LABELS_VI,
  WIDGET_TITLES_FALLBACK_VI,
} from "@/components/dashboard/dashboard-helpers";
import { DashboardSnapshotModal } from "@/components/dashboard/dashboard-snapshot-modal";
import {
  AnomalySummaryCard,
  DataQualitySummaryCard,
  ExecutiveActionQueueCard,
  ForecastSummaryCard,
  PriorityRecommendationsCard,
  type WidgetStatus,
} from "@/components/dashboard/dashboard-side-widgets";
import {
  TargetProgressCard,
  VarianceDriversCard,
} from "@/components/dashboard/dashboard-target-variance-cards";
import { KpiCard } from "@/components/dashboard/kpi-card";
import { InventoryOperationsCard } from "@/components/dashboard/inventory-operations-card";
import { RevenueTrendChart } from "@/components/dashboard/revenue-trend-chart";
import { TopProductsTable } from "@/components/dashboard/top-products-table";
import { buildScenariosHref } from "@/components/scenarios/scenario-helpers";
import { MetricDefinitionsDrawer } from "@/components/metrics/metric-definitions-drawer";
import { API_STATUS_REFRESH_EVENT } from "@/components/layout/api-status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ALERTS_REFRESH_EVENT,
  ApiClientError,
  createDashboardLayout,
  createDashboardSnapshot,
  deleteDashboardLayout,
  deleteDashboardSnapshot,
  downloadReportCsv,
  downloadReportXlsx,
  fetchAnomaliesOverview,
  fetchBranchPerformance,
  fetchBusinessAnalytics,
  fetchBusinessTargets,
  fetchDashboardSnapshotDetail,
  fetchDashboardWorkspace,
  fetchDecisionsOverviewSummary,
  fetchDeepAnalytics,
  fetchForecastMonitoring,
  fetchForecastResearchOverviewSummary,
  fetchForecastStatus,
  fetchInventoryOverviewSummary,
  fetchLakehouseOverviewSummary,
  fetchLakehouseStatus,
  fetchLatestForecast,
  fetchOperationalTasks,
  fetchOrgChannelMappings,
  fetchOrgLocations,
  fetchOrgPreference,
  fetchQualityOverview,
  fetchRecommendationsOverview,
  fetchReplenishmentOverviewSummary,
  fetchReportPreview,
  fetchScopedForecastLatest,
  fetchTenantContext,
  postMetricQuery,
  putOrgPreference,
  resetDashboardPreference,
  TENANT_CONTEXT_CHANGED_EVENT,
  updateDashboardLayout,
  updateDashboardPreference,
  updateDashboardSnapshotAcl,
} from "@/lib/api/client";
import {
  formatCurrency,
  formatForecastDateRangeVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  BusinessTargetListResponse,
  DeepAnalyticsResponse,
} from "@/types/analytics-deep";
import type {
  AnomalyOverviewResponse,
  AnomalyTrendMarker,
} from "@/types/anomalies";
import type { OperationalTaskListResponse } from "@/types/alerts";
import type {
  BusinessAnalyticsResponse,
  CategoryBreakdownItem,
  LakehouseStatusResponse,
  TopProductItem,
} from "@/types/dashboard";
import type { LakehouseOverviewSummaryResponse } from "@/types/lakehouse";
import type {
  ForecastHorizon,
  ForecastMonitoringResponse,
  ForecastResearchOverviewSummaryResponse,
  ForecastResponse,
  ForecastStatusResponse,
  ScopedForecastResponse,
} from "@/types/forecasting";
import type {
  MetricGrain,
  MetricQueryResponse,
} from "@/types/metrics";
import type {
  BranchPerformanceResponse,
  OrgLocationItem,
} from "@/types/organization";
import type { QualityOverviewResponse } from "@/types/quality";
import type { DecisionOverviewSummaryResponse } from "@/types/decisions-governance";
import type { DashboardInventoryOverviewSummary } from "@/types/inventory";
import type { RecommendationsOverviewResponse } from "@/types/recommendations";
import type { ReplenishmentOverviewSummaryResponse } from "@/types/replenishment";
import type { UserRole } from "@/types/auth";
import type {
  DashboardShareMode,
  DashboardSnapshotDetailResponse,
  DashboardWidgetId,
  DashboardWidgetPlacement,
  DashboardWidgetSize,
  DashboardWorkspaceResponse,
} from "@/types/dashboard-builder";
import type { TenantContextResponse } from "@/types/tenant";

export interface DashboardViewProps {
  locationAccessMode?: "ALL_LOCATIONS" | "SCOPED";
  canViewAnalytics?: boolean;
  canShareDashboard?: boolean;
  canManageTargets?: boolean;
  canViewSales?: boolean;
  canViewAnomalies?: boolean;
  canViewAlerts?: boolean;
  canManageAlerts?: boolean;
  canViewForecast?: boolean;
  canViewDecisions?: boolean;
  canViewDataQuality?: boolean;
  canViewLakehouse?: boolean;
  canViewOrg?: boolean;
  canViewInventory?: boolean;
  canUseAssistant?: boolean;
  canViewScenarios?: boolean;
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

const CORE_EXECUTIVE_WIDGET_IDS = new Set<DashboardWidgetId>([
  "kpi_summary_strip",
  "revenue_trend_chart",
  "top_products_table",
  "category_breakdown",
  "priority_recommendations",
  "forecast_summary",
  "anomaly_summary",
]);

function CoreAnalyticsSkeleton({ showForecastCard }: { showForecastCard: boolean }) {
  return (
    <div className="space-y-4" aria-label="Đang tải số liệu kinh doanh">
      <div
        className={cn(
          "grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3 2xl:gap-3.5",
          showForecastCard
            ? "xl:grid-cols-[minmax(198px,1.36fr)_repeat(5,minmax(0,1fr))]"
            : "xl:grid-cols-[minmax(198px,1.36fr)_repeat(4,minmax(0,1fr))]",
        )}
      >
        <Skeleton className="h-[116px] rounded-xl" />
        <Skeleton className="h-[116px] rounded-xl" />
        <Skeleton className="h-[116px] rounded-xl" />
        <Skeleton className="h-[116px] rounded-xl" />
        <Skeleton className="h-[116px] rounded-xl" />
        {showForecastCard ? <Skeleton className="h-[116px] rounded-xl" /> : null}
      </div>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <Skeleton className="h-[430px] rounded-xl xl:col-span-8" />
        <Skeleton className="h-[430px] rounded-xl xl:col-span-4" />
      </div>
    </div>
  );
}

export function DashboardView({
  locationAccessMode = "ALL_LOCATIONS",
  canViewAnalytics = true,
  canShareDashboard = false,
  canManageTargets = false,
  canViewSales = false,
  canViewAnomalies = true,
  canViewAlerts = false,
  canManageAlerts = false,
  canViewForecast = true,
  canViewDecisions = true,
  canViewDataQuality = false,
  canViewLakehouse = false,
  canViewOrg = false,
  canViewInventory = false,
  canUseAssistant = false,
  canViewScenarios = false,
}: DashboardViewProps) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const searchParamsString = searchParams.toString();

  const defaultPermittedWidgets = useMemo(
    () =>
      buildDefaultPermittedWidgets({
        canViewAnalytics,
        canViewOrg,
        canViewDecisions,
        canViewAnomalies,
        canViewForecast,
        canViewDataQuality,
        canViewInventory,
      }),
    [
      canViewAnalytics,
      canViewAnomalies,
      canViewDataQuality,
      canViewDecisions,
      canViewForecast,
      canViewInventory,
      canViewOrg,
    ],
  );
  const permittedWidgetIdSet = useMemo(
    () => new Set(defaultPermittedWidgets.map((w) => w.widget_id)),
    [defaultPermittedWidgets],
  );
  const sanitizePermittedWidgets = useCallback(
    (
      incoming: readonly DashboardWidgetPlacement[],
    ): DashboardWidgetPlacement[] => {
      const seen = new Set<DashboardWidgetId>();
      const result: DashboardWidgetPlacement[] = [];
      for (const item of incoming) {
        if (
          ACTIVE_DASHBOARD_WIDGET_IDS.has(item.widget_id) &&
          permittedWidgetIdSet.has(item.widget_id) &&
          !seen.has(item.widget_id)
        ) {
          seen.add(item.widget_id);
          result.push({ ...item });
        }
      }
      for (const fallback of defaultPermittedWidgets) {
        if (!seen.has(fallback.widget_id)) {
          seen.add(fallback.widget_id);
          result.push({ ...fallback, visible: false });
        }
      }
      if (result.length > 0 && !result.some((w) => w.visible)) {
        result[0] = { ...result[0], visible: true };
      }
      return result;
    },
    [defaultPermittedWidgets, permittedWidgetIdSet],
  );

  const [workspace, setWorkspace] =
    useState<DashboardWorkspaceResponse | null>(null);
  const [workspaceSettled, setWorkspaceSettled] = useState(false);
  const [activeLayoutCode, setActiveLayoutCode] = useState<string>(
    "preset_executive_default",
  );
  const [activeWidgets, setActiveWidgets] = useState<
    DashboardWidgetPlacement[]
  >(() =>
    buildDefaultPermittedWidgets({
      canViewAnalytics,
      canViewOrg,
      canViewDecisions,
      canViewAnomalies,
      canViewForecast,
      canViewDataQuality,
      canViewInventory,
    }),
  );
  const [isDirtyCustomization, setIsDirtyCustomization] = useState(false);
  const [inlineCustomize, setInlineCustomize] = useState(false);
  const [builderOpen, setBuilderOpen] = useState(false);
  const [builderTab, setBuilderTab] = useState<BuilderDrawerTab>("widgets");
  const [builderBusy, setBuilderBusy] = useState(false);
  const [builderFeedback, setBuilderFeedback] = useState<{
    kind: "success" | "error";
    text: string;
  } | null>(null);
  const [openSnapshot, setOpenSnapshot] =
    useState<DashboardSnapshotDetailResponse | null>(null);
  const [isUpdatingSnapshotAcl, setIsUpdatingSnapshotAcl] = useState(false);
  const [inlineDragId, setInlineDragId] = useState<DashboardWidgetId | null>(
    null,
  );
  const [inlineDragOverId, setInlineDragOverId] =
    useState<DashboardWidgetId | null>(null);

  const effectiveActiveWidgets = useMemo(
    () => sanitizePermittedWidgets(activeWidgets),
    [activeWidgets, sanitizePermittedWidgets],
  );
  const visiblePermittedWidgets = useMemo(
    () => effectiveActiveWidgets.filter((w) => w.visible),
    [effectiveActiveWidgets],
  );
  const visibleWidgetIdSet = useMemo(
    () => new Set(visiblePermittedWidgets.map((w) => w.widget_id)),
    [visiblePermittedWidgets],
  );

  const [appliedFilters, setAppliedFilters] = useState<DashboardFilterState>(
    () =>
      parseDashboardFiltersFromSearchParams(
        new URLSearchParams(searchParamsString),
      ),
  );
  const [draftFilters, setDraftFilters] = useState<DashboardFilterState>(
    () =>
      parseDashboardFiltersFromSearchParams(
        new URLSearchParams(searchParamsString),
      ),
  );
  const [validationWarning, setValidationWarning] = useState("");

  const [analyticsStatus, setAnalyticsStatus] = useState<WidgetStatus>(
    canViewAnalytics ? "loading" : "ready",
  );
  const [analytics, setAnalytics] = useState<BusinessAnalyticsResponse | null>(
    null,
  );
  const [analyticsError, setAnalyticsError] = useState("");

  const [metricsStatus, setMetricsStatus] = useState<WidgetStatus>(
    canViewAnalytics ? "loading" : "ready",
  );
  const [metricsResult, setMetricsResult] =
    useState<MetricQueryResponse | null>(null);
  const [metricsError, setMetricsError] = useState("");

  const [allCategories, setAllCategories] = useState<CategoryBreakdownItem[]>(
    [],
  );
  const [allCategoriesRevenue, setAllCategoriesRevenue] = useState<number>(0);
  const [allProductsCatalog, setAllProductsCatalog] = useState<TopProductItem[]>(
    [],
  );

  const [metric, setMetric] = useState<DashboardMetricKey>("revenue");
  const [windowOption, setWindowOption] = useState<TrendWindowOption>("90d");
  const [activeDeepTab, setActiveDeepTab] =
    useState<DashboardDeepTabKey | null>(null);
  const [isAnalyticsRefreshing, setIsAnalyticsRefreshing] = useState(false);
  const [scopedOrgLoaded, setScopedOrgLoaded] = useState<boolean>(
    () => locationAccessMode !== "SCOPED" || !canViewOrg,
  );
  const [verifiedLocationIds, setVerifiedLocationIds] = useState<
    ReadonlySet<string>
  >(() => new Set());
  const [scopedSalesUnmappedNote, setScopedSalesUnmappedNote] = useState("");

  const [forecastWidgetStatus, setForecastWidgetStatus] =
    useState<WidgetStatus>(canViewForecast ? "loading" : "ready");
  const [forecastStatusData, setForecastStatusData] =
    useState<ForecastStatusResponse | null>(null);
  const [forecastData, setForecastData] = useState<ForecastResponse | null>(
    null,
  );
  const [dashboardForecastHorizon, setDashboardForecastHorizon] =
    useState<ForecastHorizon>(7);
  const [scopedRevenueForecast, setScopedRevenueForecast] =
    useState<ScopedForecastResponse | null>(null);
  const [scopedQuantityForecast, setScopedQuantityForecast] =
    useState<ScopedForecastResponse | null>(null);
  const [scopedOrderForecast, setScopedOrderForecast] =
    useState<ScopedForecastResponse | null>(null);
  const [forecastMonitoringData, setForecastMonitoringData] =
    useState<ForecastMonitoringResponse | null>(null);
  const [forecastResearchSummary, setForecastResearchSummary] =
    useState<ForecastResearchOverviewSummaryResponse | null>(null);
  const [forecastError, setForecastError] = useState("");

  const [decisionsStatus, setDecisionsStatus] = useState<WidgetStatus>(
    canViewDecisions ? "loading" : "ready",
  );
  const [decisionsData, setDecisionsData] =
    useState<RecommendationsOverviewResponse | null>(null);
  const [decisionOverviewData, setDecisionOverviewData] =
    useState<DecisionOverviewSummaryResponse | null>(null);
  const [decisionsError, setDecisionsError] = useState("");

  const [qualityStatus, setQualityStatus] = useState<WidgetStatus>("ready");
  const [qualityData, setQualityData] =
    useState<LakehouseStatusResponse | null>(null);
  const [qualityOverviewData, setQualityOverviewData] =
    useState<QualityOverviewResponse | null>(null);
  const [lakehouseOverviewData, setLakehouseOverviewData] =
    useState<LakehouseOverviewSummaryResponse | null>(null);
  const [qualityError, setQualityError] = useState("");

  const [orgLocations, setOrgLocations] = useState<OrgLocationItem[]>([]);
  const [branchStatus, setBranchStatus] = useState<WidgetStatus>("ready");
  const [branchData, setBranchData] =
    useState<BranchPerformanceResponse | null>(null);
  const [branchError, setBranchError] = useState("");

  const [targetsStatus, setTargetsStatus] = useState<WidgetStatus>("ready");
  const [targetsData, setTargetsData] =
    useState<BusinessTargetListResponse | null>(null);
  const [targetsError, setTargetsError] = useState("");

  const [deepWidgetStatus, setDeepWidgetStatus] =
    useState<WidgetStatus>("ready");
  const [deepWidgetData, setDeepWidgetData] =
    useState<DeepAnalyticsResponse | null>(null);
  const [deepWidgetError, setDeepWidgetError] = useState("");

  const [anomaliesStatus, setAnomaliesStatus] = useState<WidgetStatus>(
    canViewAnomalies ? "loading" : "ready",
  );
  const [anomaliesData, setAnomaliesData] =
    useState<AnomalyOverviewResponse | null>(null);
  const [anomaliesError, setAnomaliesError] = useState("");
  const [inventoryOpsStatus, setInventoryOpsStatus] =
    useState<WidgetStatus>("ready");
  const [inventoryOpsData, setInventoryOpsData] =
    useState<DashboardInventoryOverviewSummary | null>(null);
  const [inventoryOpsError, setInventoryOpsError] = useState("");
  const [tasksData, setTasksData] =
    useState<OperationalTaskListResponse | null>(null);
  const [replenishmentOverviewData, setReplenishmentOverviewData] =
    useState<ReplenishmentOverviewSummaryResponse | null>(null);
  const [tenantCtx, setTenantCtx] = useState<TenantContextResponse | null>(null);
  const [lastUiRefreshedAt, setLastUiRefreshedAt] = useState("");
  const [uiRefreshDurationMs, setUiRefreshDurationMs] = useState<number | null>(
    null,
  );

  const [isExportingXlsx, setIsExportingXlsx] = useState(false);
  const [isExportingCsv, setIsExportingCsv] = useState(false);
  const [definitionsOpen, setDefinitionsOpen] = useState(false);
  const [exportFeedback, setExportFeedback] = useState<{
    kind: "success" | "error";
    text: string;
  } | null>(null);

  const analyticsAbortRef = useRef<AbortController | null>(null);
  const coreRequestSeqRef = useRef(0);
  const committedUrlQueryRef = useRef<string | null>(null);
  const lastSeenSearchParamsRef = useRef<string | null>(null);
  const forecastAbortRef = useRef<AbortController | null>(null);
  const decisionsAbortRef = useRef<AbortController | null>(null);
  const decisionOverviewAbortRef = useRef<AbortController | null>(null);
  const replenishmentOverviewAbortRef = useRef<AbortController | null>(null);
  const qualityAbortRef = useRef<AbortController | null>(null);
  const qualityStripAbortRef = useRef<AbortController | null>(null);
  const branchAbortRef = useRef<AbortController | null>(null);
  const deepAbortRef = useRef<AbortController | null>(null);
  const anomaliesAbortRef = useRef<AbortController | null>(null);
  const inventoryOpsAbortRef = useRef<AbortController | null>(null);
  const tasksAbortRef = useRef<AbortController | null>(null);
  const prefSyncedRef = useRef(false);
  const workspaceSyncedRef = useRef(false);
  const default30dAppliedRef = useRef(false);
  const userExplicitAllRangeRef = useRef(false);
  const lastBranchQueryRef = useRef<string | null>(null);
  const lastDeepQueryRef = useRef<string | null>(null);
  const lastForecastKeyRef = useRef<string | null>(null);
  const lastAnomaliesKeyRef = useRef<string | null>(null);
  const lastDecisionLocRef = useRef<string | null>(null);
  const lastReplenishLocRef = useRef<string | null>(null);
  const lastTasksLocRef = useRef<string | null>(null);
  const globalDecisionsLoadedRef = useRef(false);
  const qualityStripLoadedRef = useRef(false);
  const fullQualityLoadedRef = useRef(false);
  const lastInventoryKeyRef = useRef<string | null>(null);
  const techContextLoadedRef = useRef(false);

  const activeSavedLayout = useMemo(
    () =>
      (workspace?.saved_layouts ?? []).find(
        (item) => item.layout_id === activeLayoutCode,
      ) ?? null,
    [activeLayoutCode, workspace?.saved_layouts],
  );

  const useStructuredExecutiveView =
    !inlineCustomize &&
    !activeSavedLayout &&
    !isDirtyCustomization &&
    activeLayoutCode === "preset_executive_default";

  const hasVerifiedSalesChannel = useMemo(() => {
    if (locationAccessMode !== "SCOPED") {
      return true;
    }
    if (!scopedOrgLoaded) {
      return false;
    }
    const locTrimmed = appliedFilters.locationId.trim();
    if (locTrimmed) {
      return verifiedLocationIds.has(locTrimmed);
    }
    return orgLocations.some((loc) => verifiedLocationIds.has(loc.location_id));
  }, [
    appliedFilters.locationId,
    locationAccessMode,
    orgLocations,
    scopedOrgLoaded,
    verifiedLocationIds,
  ]);

  const tier1Settled =
    (locationAccessMode !== "SCOPED" || !canViewOrg || scopedOrgLoaded) &&
    (!canViewAnalytics ||
      (analyticsStatus !== "loading" && metricsStatus !== "loading"));

  const fetchPlan = useMemo(
    () =>
      resolveDashboardFetchPlan({
        tier1Settled,
        activeDeepTab,
        useStructuredExecutiveView,
        visibleWidgetIds: visibleWidgetIdSet,
        locationAccessMode,
        scopedLocationsLoaded: scopedOrgLoaded,
        permittedLocationsCount: orgLocations.length,
        hasVerifiedSalesChannel,
        selectedLocationId: appliedFilters.locationId,
        permissions: {
          canViewAnalytics,
          canViewOrg,
          canViewForecast,
          canViewDecisions,
          canViewAnomalies,
          canViewAlerts,
          canViewDataQuality,
          canViewInventory,
        },
      }),
    [
      activeDeepTab,
      appliedFilters.locationId,
      canViewAlerts,
      canViewAnalytics,
      canViewAnomalies,
      canViewDataQuality,
      canViewDecisions,
      canViewForecast,
      canViewInventory,
      canViewOrg,
      hasVerifiedSalesChannel,
      locationAccessMode,
      orgLocations.length,
      scopedOrgLoaded,
      tier1Settled,
      useStructuredExecutiveView,
      visibleWidgetIdSet,
    ],
  );

  const fetchCoreAsync = useCallback(
    async (
      filters: DashboardFilterState,
      options?: { showLoading?: boolean },
    ) => {
      if (!canViewAnalytics) {
        return;
      }
      if (analyticsAbortRef.current && !analyticsAbortRef.current.signal.aborted) {
        analyticsAbortRef.current.abort();
      }
      const controller = new AbortController();
      analyticsAbortRef.current = controller;
      const reqSeq = ++coreRequestSeqRef.current;
      const coreStartMs = performance.now();

      if (options?.showLoading) {
        setIsAnalyticsRefreshing(false);
        setAnalyticsStatus("loading");
        setMetricsStatus("loading");
      } else {
        setIsAnalyticsRefreshing(true);
      }
      setAnalyticsError("");
      setMetricsError("");

      const overviewPromise = fetchBusinessAnalytics(
        {
          startDate: filters.startDate || undefined,
          endDate: filters.endDate || undefined,
          category: filters.category || undefined,
          productId: filters.productId || undefined,
          channel: filters.channel || undefined,
          locationId: filters.locationId || undefined,
        },
        controller.signal,
      );
      const metricsPromise = postMetricQuery(
        {
          metric_ids: [
            "gross_revenue",
            "distinct_orders",
            "units_sold",
            "average_order_value",
          ],
          grain: filters.grain,
          filters: {
            start_date: filters.startDate || null,
            end_date: filters.endDate || null,
            category: filters.category || null,
            product_id: filters.productId || null,
            channel: filters.channel || null,
            location_id: filters.locationId || null,
          },
          compare_mode: filters.compareMode,
          fill_missing_days: filters.grain === "day",
        },
        controller.signal,
      );

      const [overviewOutcome, metricsOutcome] = await Promise.allSettled([
        overviewPromise,
        metricsPromise,
      ]);

      if (controller.signal.aborted || reqSeq !== coreRequestSeqRef.current) {
        return;
      }

      if (overviewOutcome.status === "fulfilled") {
        const result = overviewOutcome.value;
        setAnalytics(result);
        if (!hasActiveScopeFilter(filters)) {
          setAllCategories(result.category_breakdown);
          setAllCategoriesRevenue(result.total_revenue);
          setAllProductsCatalog(result.product_breakdown);
        } else {
          setAllProductsCatalog((prev) =>
            prev.length > 0 ? prev : result.product_breakdown,
          );
        }
        setAnalyticsError("");
        setAnalyticsStatus("ready");
      } else if (!isAbortError(overviewOutcome.reason)) {
        setAnalyticsError(
          formatUserFacingError(
            overviewOutcome.reason,
            "Không thể tải dữ liệu phân tích tổng quan. Vui lòng thử lại.",
          ),
        );
        setAnalyticsStatus("error");
      }

      if (metricsOutcome.status === "fulfilled") {
        setMetricsResult(metricsOutcome.value);
        setMetricsError("");
        setMetricsStatus("ready");
      } else if (!isAbortError(metricsOutcome.reason)) {
        setMetricsError(
          formatUserFacingError(
            metricsOutcome.reason,
            "Không thể tải chuỗi số liệu chỉ số. Vui lòng thử lại.",
          ),
        );
        setMetricsStatus("error");
      }

      setUiRefreshDurationMs(Math.max(1, Math.round(performance.now() - coreStartMs)));
      setIsAnalyticsRefreshing(false);
    },
    [canViewAnalytics],
  );

  const fetchForecastAsync = useCallback(
    async (opts?: {
      filters?: DashboardFilterState;
      horizon?: ForecastHorizon;
      trendMetric?: DashboardMetricKey;
    }) => {
      if (!canViewForecast) {
        return;
      }
      forecastAbortRef.current?.abort();
      const controller = new AbortController();
      forecastAbortRef.current = controller;

      const effFilters = opts?.filters ?? appliedFilters;
      const hz = opts?.horizon ?? dashboardForecastHorizon;
      const trMetric = opts?.trendMetric ?? metric;
      const latestAvailableDate = analytics?.available_date_range?.end_date ?? null;
      const resolvedTarget = resolveDashboardScopedForecastTarget(
        effFilters,
        latestAvailableDate,
      );

      if (
        locationAccessMode === "SCOPED" &&
        (!resolvedTarget.supported ||
          resolvedTarget.scopeType !== "location" ||
          !resolvedTarget.locationId)
      ) {
        setScopedRevenueForecast(null);
        setScopedQuantityForecast(null);
        setScopedOrderForecast(null);
        setForecastMonitoringData(null);
        setForecastResearchSummary(null);
        setForecastData(null);
        setForecastStatusData(null);
        setForecastError("");
        setForecastWidgetStatus("ready");
        return;
      }

      try {
        if (resolvedTarget.supported) {
          const baseQuery = {
            scopeType: resolvedTarget.scopeType,
            category: resolvedTarget.category,
            productId: resolvedTarget.productId,
            locationId: resolvedTarget.locationId,
            horizon: hz,
          };
          const [
            revScopedOutcome,
            qtyScopedOutcome,
            ordScopedOutcome,
            monScopedOutcome,
            researchScopedOutcome,
          ] = await Promise.allSettled([
            fetchScopedForecastLatest(
              { ...baseQuery, targetMetric: "revenue" },
              controller.signal,
            ),
            trMetric === "units"
              ? fetchScopedForecastLatest(
                  { ...baseQuery, targetMetric: "quantity" },
                  controller.signal,
                )
              : Promise.resolve(null),
            trMetric === "orders"
              ? fetchScopedForecastLatest(
                  { ...baseQuery, targetMetric: "order_count" },
                  controller.signal,
                )
              : Promise.resolve(null),
            fetchForecastMonitoring(
              {
                ...baseQuery,
                targetMetric: "revenue",
                includeDqSensitivity: false,
              },
              controller.signal,
            ),
            fetchForecastResearchOverviewSummary(
              {
                ...baseQuery,
                targetMetric:
                  trMetric === "units"
                    ? "quantity"
                    : trMetric === "orders"
                      ? "order_count"
                      : "revenue",
              },
              controller.signal,
            ),
          ]);

          if (controller.signal.aborted) {
            return;
          }

          let scopedReady = false;
          if (revScopedOutcome.status === "fulfilled") {
            setScopedRevenueForecast(revScopedOutcome.value);
            scopedReady =
              revScopedOutcome.value?.status === "READY" &&
              (revScopedOutcome.value?.predictions.length ?? 0) > 0;
          } else {
            const reason = revScopedOutcome.reason;
            if (isAbortError(reason)) return;
            if (reason instanceof ApiClientError && reason.status === 403) {
              setScopedRevenueForecast(null);
              setScopedQuantityForecast(null);
              setScopedOrderForecast(null);
              setForecastMonitoringData(null);
              setForecastResearchSummary(null);
              setForecastData(null);
              setForecastStatusData(null);
              setForecastError("");
              setForecastWidgetStatus("ready");
              return;
            }
            setScopedRevenueForecast(null);
          }

          if (monScopedOutcome.status === "fulfilled") {
            setForecastMonitoringData(monScopedOutcome.value);
          } else if (!isAbortError(monScopedOutcome.reason)) {
            setForecastMonitoringData(null);
          }

          if (researchScopedOutcome.status === "fulfilled") {
            setForecastResearchSummary(researchScopedOutcome.value);
          } else if (!isAbortError(researchScopedOutcome.reason)) {
            setForecastResearchSummary(null);
          }

          if (qtyScopedOutcome.status === "fulfilled") {
            setScopedQuantityForecast(qtyScopedOutcome.value);
          } else if (!isAbortError(qtyScopedOutcome.reason)) {
            setScopedQuantityForecast(null);
          }

          if (ordScopedOutcome.status === "fulfilled") {
            setScopedOrderForecast(ordScopedOutcome.value);
          } else if (!isAbortError(ordScopedOutcome.reason)) {
            setScopedOrderForecast(null);
          }

          if (
            locationAccessMode !== "SCOPED" &&
            resolvedTarget.scopeType === "overall" &&
            hz === 7 &&
            !scopedReady
          ) {
            const statusPayload = await fetchForecastStatus(
              controller.signal,
            ).catch(() => null);
            if (!controller.signal.aborted && statusPayload) {
              setForecastStatusData(statusPayload);
              if (
                statusPayload.status !== "SOURCE_MISMATCH" &&
                statusPayload.model_status !== "NOT_TRAINED" &&
                statusPayload.data_readiness === "READY"
              ) {
                const latest = await fetchLatestForecast(
                  controller.signal,
                ).catch(() => null);
                if (!controller.signal.aborted) {
                  setForecastData(latest);
                }
              } else {
                setForecastData(null);
              }
            }
          }
        } else {
          setScopedRevenueForecast(null);
          setScopedQuantityForecast(null);
          setScopedOrderForecast(null);
          setForecastMonitoringData(null);
          setForecastResearchSummary(null);
        }

        setForecastError("");
        setForecastWidgetStatus("ready");
      } catch (error) {
        if (isAbortError(error) || controller.signal.aborted) {
          return;
        }
        setForecastError(
          formatUserFacingError(
            error,
            "Không thể tải thông tin dự báo lúc này.",
          ),
        );
        setForecastWidgetStatus("error");
      }
    },
    [
      analytics?.available_date_range?.end_date,
      appliedFilters,
      canViewForecast,
      dashboardForecastHorizon,
      locationAccessMode,
      metric,
    ],
  );

  const fetchDecisionsAsync = useCallback(async () => {
    if (!canViewDecisions) {
      return;
    }
    decisionsAbortRef.current?.abort();
    const controller = new AbortController();
    decisionsAbortRef.current = controller;

    try {
      const overview = await fetchRecommendationsOverview(
        { windowDays: 7 },
        controller.signal,
      );
      if (controller.signal.aborted) {
        return;
      }
      setDecisionsData(overview);
      setDecisionsError("");
      setDecisionsStatus("ready");
    } catch (error) {
      if (isAbortError(error) || controller.signal.aborted) {
        return;
      }
      setDecisionsError(
        formatUserFacingError(
          error,
          "Không thể tải danh sách việc cần ưu tiên lúc này.",
        ),
      );
      setDecisionsStatus("error");
    }
  }, [canViewDecisions]);

  const fetchTasksAsync = useCallback(
    async (locationId?: string) => {
      if (!canViewAlerts) {
        return;
      }
      tasksAbortRef.current?.abort();
      const controller = new AbortController();
      tasksAbortRef.current = controller;
      try {
        const res = await fetchOperationalTasks(
          { locationId: locationId?.trim() || undefined, limit: 6 },
          controller.signal,
        );
        if (controller.signal.aborted) {
          return;
        }
        setTasksData(res);
      } catch {
        // Non-blocking enrichment for D10 priority card
      }
    },
    [canViewAlerts],
  );

  const fetchDecisionOverviewAsync = useCallback(
    async (locationId?: string) => {
      if (!canViewDecisions) {
        return;
      }
      decisionOverviewAbortRef.current?.abort();
      const controller = new AbortController();
      decisionOverviewAbortRef.current = controller;
      try {
        const res = await fetchDecisionsOverviewSummary(
          locationId?.trim() || undefined,
          controller.signal,
        );
        if (controller.signal.aborted) {
          return;
        }
        setDecisionOverviewData(res);
      } catch {
        // Non-blocking governance enrichment for D10 & D20 cards
      }
    },
    [canViewDecisions],
  );

  const fetchReplenishmentOverviewAsync = useCallback(
    async (locationId?: string) => {
      if (!canViewDecisions || !canViewInventory) {
        return;
      }
      replenishmentOverviewAbortRef.current?.abort();
      const controller = new AbortController();
      replenishmentOverviewAbortRef.current = controller;
      try {
        const res = await fetchReplenishmentOverviewSummary(
          {
            locationId: locationId?.trim() || undefined,
            reviewHorizonDays: 7,
          },
          controller.signal,
        );
        if (controller.signal.aborted) {
          return;
        }
        setReplenishmentOverviewData(res);
      } catch {
        // Non-blocking replenishment enrichment for D10 priority card
      }
    },
    [canViewDecisions, canViewInventory],
  );

  const fetchQualityStripAsync = useCallback(async () => {
    if (!canViewDataQuality) {
      return;
    }
    qualityStripAbortRef.current?.abort();
    const controller = new AbortController();
    qualityStripAbortRef.current = controller;
    try {
      const overviewPayload = await fetchQualityOverview(controller.signal);
      if (!controller.signal.aborted) {
        setQualityOverviewData(overviewPayload);
      }
    } catch {
      // Lightweight context strip enrichment — non-blocking
    }
  }, [canViewDataQuality]);

  const fetchQualityAsync = useCallback(
    async (options?: { showLoading?: boolean }) => {
      if (!canViewDataQuality) {
        return;
      }
      qualityAbortRef.current?.abort();
      const controller = new AbortController();
      qualityAbortRef.current = controller;
      if (options?.showLoading) {
        setQualityStatus("loading");
      }

      try {
        const [statusPayload, overviewPayload, lakehouseSummaryPayload] =
          await Promise.all([
            fetchLakehouseStatus(controller.signal),
            fetchQualityOverview(controller.signal),
            canViewLakehouse
              ? fetchLakehouseOverviewSummary(controller.signal).catch(
                  () => null,
                )
              : Promise.resolve(null),
          ]);
        if (controller.signal.aborted) {
          return;
        }
        setQualityData(statusPayload);
        setQualityOverviewData(overviewPayload);
        setLakehouseOverviewData(lakehouseSummaryPayload);
        setQualityError("");
        setQualityStatus("ready");
      } catch (error) {
        if (isAbortError(error) || controller.signal.aborted) {
          return;
        }
        setQualityError(
          formatUserFacingError(
            error,
            "Không thể tải tóm tắt chất lượng dữ liệu lúc này.",
          ),
        );
        setQualityStatus("error");
      }
    },
    [canViewDataQuality, canViewLakehouse],
  );

  const fetchBranchAsync = useCallback(
    async (filters: DashboardFilterState, options?: { showLoading?: boolean }) => {
      if (!canViewOrg || !canViewAnalytics) {
        return;
      }
      branchAbortRef.current?.abort();
      const controller = new AbortController();
      branchAbortRef.current = controller;
      lastBranchQueryRef.current = serializeDashboardFiltersToQuery(filters);
      if (options?.showLoading) {
        setBranchStatus("loading");
      }
      try {
        const res = await fetchBranchPerformance(
          {
            startDate: filters.startDate || undefined,
            endDate: filters.endDate || undefined,
            locationId: filters.locationId || undefined,
          },
          controller.signal,
        );
        if (controller.signal.aborted) {
          return;
        }
        setBranchData(res);
        setBranchError("");
        setBranchStatus("ready");
      } catch (error) {
        if (isAbortError(error) || controller.signal.aborted) {
          return;
        }
        setBranchError(
          formatUserFacingError(
            error,
            "Không thể tải bảng đối chiếu hiệu suất chi nhánh.",
          ),
        );
        setBranchStatus("error");
      }
    },
    [canViewAnalytics, canViewOrg],
  );

  const fetchDeepAndTargetsAsync = useCallback(
    async (filters: DashboardFilterState, options?: { showLoading?: boolean }) => {
      if (!canViewAnalytics) {
        return;
      }
      deepAbortRef.current?.abort();
      const controller = new AbortController();
      deepAbortRef.current = controller;
      lastDeepQueryRef.current = serializeDashboardFiltersToQuery(filters);
      if (options?.showLoading) {
        setTargetsStatus("loading");
        setDeepWidgetStatus("loading");
      }

      const [targetsOutcome, deepOutcome] = await Promise.allSettled([
        fetchBusinessTargets(
          {
            locationId: filters.locationId || undefined,
            category: filters.category || undefined,
            includeArchived: false,
          },
          controller.signal,
        ),
        fetchDeepAnalytics(
          {
            startDate: filters.startDate || undefined,
            endDate: filters.endDate || undefined,
            category: filters.category || undefined,
            productId: filters.productId || undefined,
            channel: filters.channel || undefined,
            locationId: filters.locationId || undefined,
            grain: filters.grain,
            compareMode: filters.compareMode,
          },
          controller.signal,
        ),
      ]);

      if (controller.signal.aborted) {
        return;
      }

      if (targetsOutcome.status === "fulfilled") {
        setTargetsData(targetsOutcome.value);
        setTargetsError("");
        setTargetsStatus("ready");
      } else if (!isAbortError(targetsOutcome.reason)) {
        setTargetsError(
          formatUserFacingError(
            targetsOutcome.reason,
            "Không thể tải tiến độ mục tiêu doanh thu lúc này.",
          ),
        );
        setTargetsStatus("error");
      }

      if (deepOutcome.status === "fulfilled") {
        setDeepWidgetData(deepOutcome.value);
        setDeepWidgetError("");
        setDeepWidgetStatus("ready");
      } else if (!isAbortError(deepOutcome.reason)) {
        setDeepWidgetError(
          formatUserFacingError(
            deepOutcome.reason,
            "Không thể tải phân rã chênh lệch doanh thu lúc này.",
          ),
        );
        setDeepWidgetStatus("error");
      }
    },
    [canViewAnalytics],
  );

  const fetchInventoryOpsAsync = useCallback(
    async (
      filters: Pick<
        DashboardFilterState,
        "locationId" | "category" | "startDate" | "endDate"
      >,
      options?: { showLoading?: boolean },
    ) => {
      if (!canViewInventory) {
        return;
      }
      inventoryOpsAbortRef.current?.abort();
      const controller = new AbortController();
      inventoryOpsAbortRef.current = controller;
      if (options?.showLoading) {
        setInventoryOpsStatus("loading");
      }
      try {
        const payload = await fetchInventoryOverviewSummary(
          {
            locationId: filters.locationId || undefined,
            category: filters.category || undefined,
            startDate: filters.startDate || undefined,
            endDate: filters.endDate || undefined,
          },
          controller.signal,
        );
        if (controller.signal.aborted) {
          return;
        }
        setInventoryOpsData(payload);
        setInventoryOpsError("");
        setInventoryOpsStatus("ready");
      } catch (error) {
        if (isAbortError(error) || controller.signal.aborted) {
          return;
        }
        setInventoryOpsError(
          formatUserFacingError(
            error,
            "Không thể tải tóm tắt tồn kho và điều chuyển lúc này.",
          ),
        );
        setInventoryOpsStatus("error");
      }
    },
    [canViewInventory],
  );

  const fetchAnomaliesAsync = useCallback(
    async (
      filters: DashboardFilterState,
      options?: { showLoading?: boolean },
    ) => {
      if (!canViewAnomalies) {
        return;
      }
      const fallbackLocId =
        locationAccessMode === "SCOPED"
          ? filters.locationId.trim() || orgLocations[0]?.location_id || ""
          : filters.locationId.trim();
      if (locationAccessMode === "SCOPED" && !fallbackLocId) {
        setAnomaliesData(null);
        setAnomaliesError("");
        setAnomaliesStatus("ready");
        return;
      }

      anomaliesAbortRef.current?.abort();
      const controller = new AbortController();
      anomaliesAbortRef.current = controller;
      if (options?.showLoading) {
        setAnomaliesStatus("loading");
      }

      const prodClean =
        locationAccessMode === "SCOPED" ? "" : filters.productId.trim();
      const catClean =
        locationAccessMode === "SCOPED" ? "" : filters.category.trim();
      const scopeArg = fallbackLocId
        ? "location"
        : prodClean
          ? "product"
          : catClean
            ? "category"
            : undefined;

      try {
        const payload = await fetchAnomaliesOverview(
          {
            scopeType: scopeArg,
            locationId: fallbackLocId || undefined,
            productId: prodClean || undefined,
            category: catClean || undefined,
            startDate: filters.startDate || undefined,
            endDate: filters.endDate || undefined,
            limit: 60,
          },
          controller.signal,
        );
        if (controller.signal.aborted) {
          return;
        }
        setAnomaliesData(payload);
        setAnomaliesError("");
        setAnomaliesStatus("ready");
      } catch (error) {
        if (isAbortError(error) || controller.signal.aborted) {
          return;
        }
        if (error instanceof ApiClientError && error.status === 403) {
          setAnomaliesData(null);
          setAnomaliesError("");
          setAnomaliesStatus("ready");
          return;
        }
        setAnomaliesError(
          formatUserFacingError(
            error,
            "Không thể tải tóm tắt sự kiện bất thường lúc này.",
          ),
        );
        setAnomaliesStatus("error");
      }
    },
    [canViewAnomalies, locationAccessMode, orgLocations],
  );

  const handleOpenTechContext = useCallback(() => {
    if (techContextLoadedRef.current) {
      return;
    }
    techContextLoadedRef.current = true;
    void fetchTenantContext()
      .then((res) => setTenantCtx(res))
      .catch(() => null);
  }, []);

  const availableMinDate = analytics?.available_date_range?.start_date;
  const availableMaxDate = analytics?.available_date_range?.end_date;

  const resolvedForecastTarget = useMemo(
    () =>
      resolveDashboardScopedForecastTarget(appliedFilters, availableMaxDate),
    [appliedFilters, availableMaxDate],
  );
  const isSupportedScopedForecastFilter = useMemo(
    () =>
      isDashboardFilterSupportedForScopedForecast(
        appliedFilters,
        availableMaxDate,
      ),
    [appliedFilters, availableMaxDate],
  );

  // Unmount cleanup for all AbortControllers
  useEffect(() => {
    return () => {
      analyticsAbortRef.current?.abort();
      forecastAbortRef.current?.abort();
      decisionsAbortRef.current?.abort();
      decisionOverviewAbortRef.current?.abort();
      replenishmentOverviewAbortRef.current?.abort();
      qualityAbortRef.current?.abort();
      qualityStripAbortRef.current?.abort();
      branchAbortRef.current?.abort();
      deepAbortRef.current?.abort();
      anomaliesAbortRef.current?.abort();
      inventoryOpsAbortRef.current?.abort();
      tasksAbortRef.current?.abort();
    };
  }, []);

  // Priority 1a: Workspace & Organization Scope (immediate on mount)
  useEffect(() => {
    const controller = new AbortController();
    void fetchDashboardWorkspace(controller.signal)
      .then((ws) => {
        if (controller.signal.aborted) {
          return;
        }
        setWorkspace(ws);
        setActiveLayoutCode(ws.active_layout_code);
        setActiveWidgets(sanitizePermittedWidgets(ws.effective_widgets));
        setIsDirtyCustomization(false);
        if (!workspaceSyncedRef.current) {
          workspaceSyncedRef.current = true;
          const hasExplicitUrlParams = searchParamsString.trim().length > 0;
          if (
            !hasExplicitUrlParams &&
            ws.active_layout_code !== "preset_executive_default"
          ) {
            const pinned = savedFilterStateToFormFilters(ws.effective_filters);
            const pinnedQuery = serializeDashboardFiltersToQuery(pinned);
            if (pinnedQuery) {
              committedUrlQueryRef.current = pinnedQuery;
              setDraftFilters(pinned);
              setAppliedFilters(pinned);
              router.replace(`${pathname}?${pinnedQuery}`, { scroll: false });
              if (locationAccessMode !== "SCOPED") {
                void fetchCoreAsync(pinned, { showLoading: false });
              }
            }
          }
        }
      })
      .catch(() => undefined)
      .finally(() => {
        if (!controller.signal.aborted) {
          setWorkspaceSettled(true);
        }
      });

    return () => controller.abort();
  }, [
    fetchCoreAsync,
    locationAccessMode,
    pathname,
    router,
    sanitizePermittedWidgets,
    searchParamsString,
  ]);

  useEffect(() => {
    if (!canViewOrg) {
      return;
    }
    const controller = new AbortController();
    void Promise.all([
      fetchOrgLocations(false, controller.signal),
      fetchOrgPreference(controller.signal),
      locationAccessMode === "SCOPED"
        ? fetchOrgChannelMappings(controller.signal).catch(() => null)
        : Promise.resolve(null),
    ])
      .then(([locRes, prefRes, mappingsRes]) => {
        if (controller.signal.aborted) {
          return;
        }
        const activeNonUnknown = locRes.items.filter(
          (item) => !item.is_system_unknown && item.status === "ACTIVE",
        );
        setOrgLocations(activeNonUnknown);

        if (locationAccessMode === "SCOPED") {
          const verifiedIds = new Set<string>();
          for (const mapping of mappingsRes?.items ?? []) {
            if (mapping.mapping_status === "VERIFIED" && mapping.location_id) {
              verifiedIds.add(mapping.location_id);
            }
          }
          setVerifiedLocationIds(verifiedIds);

          if (activeNonUnknown.length > 0 && !prefSyncedRef.current) {
            prefSyncedRef.current = true;
            const current = parseDashboardFiltersFromSearchParams(
              new URLSearchParams(searchParamsString),
            );
            const urlLocPermitted =
              Boolean(current.locationId) &&
              activeNonUnknown.some(
                (item) => item.location_id === current.locationId,
              );
            if (!urlLocPermitted) {
              const preferredLoc =
                prefRes.selected_location_id &&
                activeNonUnknown.some(
                  (item) => item.location_id === prefRes.selected_location_id,
                )
                  ? prefRes.selected_location_id
                  : activeNonUnknown[0].location_id;
              const nextFilters: DashboardFilterState = {
                ...current,
                locationId: preferredLoc,
              };
              const query = serializeDashboardFiltersToQuery(nextFilters);
              committedUrlQueryRef.current = query;
              setDraftFilters(nextFilters);
              setAppliedFilters(nextFilters);
              router.replace(query ? `${pathname}?${query}` : pathname, {
                scroll: false,
              });
            }
          }
          setScopedOrgLoaded(true);
          return;
        }

        if (!prefSyncedRef.current) {
          prefSyncedRef.current = true;
          const urlHasLocation = new URLSearchParams(searchParamsString).has(
            "location_id",
          );
          if (
            !urlHasLocation &&
            prefRes.selected_location_id &&
            activeNonUnknown.some(
              (item) => item.location_id === prefRes.selected_location_id,
            )
          ) {
            const current = parseDashboardFiltersFromSearchParams(
              new URLSearchParams(searchParamsString),
            );
            const nextFilters: DashboardFilterState = {
              ...current,
              locationId: prefRes.selected_location_id,
            };
            const query = serializeDashboardFiltersToQuery(nextFilters);
            committedUrlQueryRef.current = query;
            setDraftFilters(nextFilters);
            setAppliedFilters(nextFilters);
            router.replace(query ? `${pathname}?${query}` : pathname, {
              scroll: false,
            });
            void fetchCoreAsync(nextFilters, { showLoading: false });
          }
        }
      })
      .catch(() => {
        if (!controller.signal.aborted && locationAccessMode === "SCOPED") {
          setScopedOrgLoaded(true);
        }
      });

    return () => controller.abort();
  }, [
    canViewOrg,
    fetchCoreAsync,
    locationAccessMode,
    pathname,
    router,
    searchParamsString,
  ]);

  // Priority 1b: Core Sales & KPI Fetch (immediate for ALL_LOCATIONS; right after org scope resolves for SCOPED)
  useEffect(() => {
    if (fetchPlan.isScopedWaitingForOrg) {
      return;
    }

    const timer = window.setTimeout(() => {
      if (fetchPlan.isScopedUnassigned) {
        setScopedSalesUnmappedNote("");
        setAnalytics(null);
        setMetricsResult(null);
        setAnalyticsStatus("ready");
        setMetricsStatus("ready");
        setForecastWidgetStatus("ready");
        setDecisionsStatus("ready");
        setAnomaliesStatus("ready");
        lastSeenSearchParamsRef.current = searchParamsString;
        return;
      }

      const urlChanged = lastSeenSearchParamsRef.current !== searchParamsString;
      let targetFilters = appliedFilters;

      if (urlChanged) {
        const parsedFromUrl = parseDashboardFiltersFromSearchParams(
          new URLSearchParams(searchParamsString),
        );
        const effectiveParsed: DashboardFilterState =
          locationAccessMode === "SCOPED" &&
          !parsedFromUrl.locationId &&
          orgLocations.length > 0
            ? {
                ...parsedFromUrl,
                locationId:
                  appliedFilters.locationId || orgLocations[0].location_id,
              }
            : parsedFromUrl;
        const canonicalFromUrl =
          serializeDashboardFiltersToQuery(effectiveParsed);
        const alreadyFetchedSame =
          committedUrlQueryRef.current !== null &&
          committedUrlQueryRef.current === canonicalFromUrl &&
          analyticsStatus !== "loading";

        lastSeenSearchParamsRef.current = searchParamsString;
        if (alreadyFetchedSame) {
          return;
        }

        targetFilters = effectiveParsed;
        committedUrlQueryRef.current = canonicalFromUrl;
        setDraftFilters(effectiveParsed);
        setAppliedFilters(effectiveParsed);
        setValidationWarning("");
      } else if (committedUrlQueryRef.current !== null) {
        return;
      } else {
        committedUrlQueryRef.current =
          serializeDashboardFiltersToQuery(targetFilters);
      }

      setLastUiRefreshedAt(new Date().toISOString());

      if (!fetchPlan.canFetchCoreSales) {
        if (canViewAnalytics && locationAccessMode === "SCOPED") {
          setScopedSalesUnmappedNote(
            "Đơn vị được phân quyền chưa liên kết kênh bán hàng xác minh nên chưa có số liệu doanh thu chi nhánh.",
          );
        }
        setAnalytics(null);
        setMetricsResult(null);
        setAnalyticsStatus("ready");
        setMetricsStatus("ready");
        return;
      }

      setScopedSalesUnmappedNote("");
      void fetchCoreAsync(targetFilters, {
        showLoading: !analytics && !metricsResult,
      });
    }, 0);

    return () => window.clearTimeout(timer);
  }, [
    analytics,
    analyticsStatus,
    appliedFilters,
    canViewAnalytics,
    fetchCoreAsync,
    fetchPlan.canFetchCoreSales,
    fetchPlan.isScopedUnassigned,
    fetchPlan.isScopedWaitingForOrg,
    locationAccessMode,
    metricsResult,
    orgLocations,
    searchParamsString,
  ]);

  // Default executive view to the latest 30 days of available data on initial unfiltered landing
  // while keeping "Toàn bộ" selectable and never overwriting saved layouts or explicit URL date ranges.
  useEffect(() => {
    if (
      !workspaceSettled ||
      default30dAppliedRef.current ||
      userExplicitAllRangeRef.current ||
      !availableMaxDate ||
      !canViewAnalytics ||
      activeLayoutCode !== "preset_executive_default" ||
      fetchPlan.isScopedWaitingForOrg ||
      fetchPlan.isScopedUnassigned
    ) {
      return;
    }
    const urlParams = new URLSearchParams(searchParamsString);
    if (
      urlParams.has("start_date") ||
      urlParams.has("end_date") ||
      urlParams.get("range") === "all" ||
      appliedFilters.startDate ||
      appliedFilters.endDate
    ) {
      default30dAppliedRef.current = true;
      return;
    }
    const preset30d = computePresetDateRange(
      availableMaxDate,
      30,
      availableMinDate,
    );
    if (!preset30d) {
      return;
    }
    const nextFilters: DashboardFilterState = {
      ...appliedFilters,
      startDate: preset30d.startDate,
      endDate: preset30d.endDate,
    };
    const nextQuery = serializeDashboardFiltersToQuery(nextFilters);
    const timer = window.setTimeout(() => {
      if (default30dAppliedRef.current || userExplicitAllRangeRef.current) {
        return;
      }
      default30dAppliedRef.current = true;
      committedUrlQueryRef.current = nextQuery;
      setDraftFilters(nextFilters);
      setAppliedFilters(nextFilters);
      router.replace(nextQuery ? `${pathname}?${nextQuery}` : pathname, {
        scroll: false,
      });
      if (fetchPlan.canFetchCoreSales) {
        void fetchCoreAsync(nextFilters, { showLoading: false });
      }
    }, 0);
    return () => window.clearTimeout(timer);
  }, [
    activeLayoutCode,
    appliedFilters,
    availableMaxDate,
    availableMinDate,
    canViewAnalytics,
    fetchCoreAsync,
    fetchPlan.canFetchCoreSales,
    fetchPlan.isScopedUnassigned,
    fetchPlan.isScopedWaitingForOrg,
    pathname,
    router,
    searchParamsString,
    workspaceSettled,
  ]);

  // Priority 2: Secondary Executive Signals (250ms after Core settles; 0ms on interactive horizon/metric switch)
  useEffect(() => {
    if (!tier1Settled || fetchPlan.isScopedWaitingForOrg) {
      return;
    }
    if (fetchPlan.isScopedUnassigned) {
      return;
    }

    const forecastKey = `${serializeDashboardFiltersToQuery(appliedFilters)}|max=${availableMaxDate ?? ""}|hz=${dashboardForecastHorizon}|m=${metric}`;
    const anomKey = `${appliedFilters.startDate}|${appliedFilters.endDate}|${appliedFilters.category}|${appliedFilters.productId}|${appliedFilters.locationId}`;
    const locKey = appliedFilters.locationId.trim();
    const isInteractiveFollowUp = lastForecastKeyRef.current !== null;
    const delayMs = isInteractiveFollowUp ? 0 : 250;

    const timer = window.setTimeout(() => {
      if (fetchPlan.shouldFetchTier2Forecast) {
        if (lastForecastKeyRef.current !== forecastKey) {
          lastForecastKeyRef.current = forecastKey;
          void fetchForecastAsync({
            filters: appliedFilters,
            horizon: dashboardForecastHorizon,
            trendMetric: metric,
          });
        }
      } else {
        setForecastWidgetStatus("ready");
      }

      if (
        fetchPlan.shouldFetchTier2QualityStrip &&
        !qualityStripLoadedRef.current
      ) {
        qualityStripLoadedRef.current = true;
        void fetchQualityStripAsync();
      }

      if (fetchPlan.shouldFetchTier2GlobalRecommendations) {
        if (!globalDecisionsLoadedRef.current) {
          globalDecisionsLoadedRef.current = true;
          void fetchDecisionsAsync();
        }
      } else {
        setDecisionsStatus("ready");
      }

      if (
        fetchPlan.shouldFetchTier2DecisionOverview &&
        lastDecisionLocRef.current !== locKey
      ) {
        lastDecisionLocRef.current = locKey;
        void fetchDecisionOverviewAsync(locKey);
      }

      if (
        fetchPlan.shouldFetchTier2Replenishment &&
        lastReplenishLocRef.current !== locKey
      ) {
        lastReplenishLocRef.current = locKey;
        void fetchReplenishmentOverviewAsync(locKey);
      }

      if (fetchPlan.shouldFetchTier2Anomalies) {
        if (lastAnomaliesKeyRef.current !== anomKey) {
          lastAnomaliesKeyRef.current = anomKey;
          void fetchAnomaliesAsync(appliedFilters, {
            showLoading: anomaliesData === null,
          });
        }
      } else {
        setAnomaliesStatus("ready");
      }

      if (
        fetchPlan.shouldFetchTier2Tasks &&
        lastTasksLocRef.current !== locKey
      ) {
        lastTasksLocRef.current = locKey;
        void fetchTasksAsync(locKey);
      }
    }, delayMs);

    return () => window.clearTimeout(timer);
  }, [
    anomaliesData,
    appliedFilters,
    availableMaxDate,
    dashboardForecastHorizon,
    fetchAnomaliesAsync,
    fetchDecisionOverviewAsync,
    fetchDecisionsAsync,
    fetchForecastAsync,
    fetchPlan.isScopedUnassigned,
    fetchPlan.isScopedWaitingForOrg,
    fetchPlan.shouldFetchTier2Anomalies,
    fetchPlan.shouldFetchTier2DecisionOverview,
    fetchPlan.shouldFetchTier2Forecast,
    fetchPlan.shouldFetchTier2GlobalRecommendations,
    fetchPlan.shouldFetchTier2QualityStrip,
    fetchPlan.shouldFetchTier2Replenishment,
    fetchPlan.shouldFetchTier2Tasks,
    fetchQualityStripAsync,
    fetchReplenishmentOverviewAsync,
    fetchTasksAsync,
    metric,
    tier1Settled,
  ]);

  useEffect(() => {
    if (!fetchPlan.shouldFetchTier2Tasks) {
      return;
    }
    const handleAlertsRefresh = () => {
      void fetchTasksAsync(appliedFilters.locationId);
    };
    window.addEventListener(ALERTS_REFRESH_EVENT, handleAlertsRefresh);
    return () => {
      window.removeEventListener(ALERTS_REFRESH_EVENT, handleAlertsRefresh);
    };
  }, [appliedFilters.locationId, fetchPlan.shouldFetchTier2Tasks, fetchTasksAsync]);

  // Priority 3: On-Demand Lazy Load for Focused Optional Tabs & Custom Saved Layouts
  useEffect(() => {
    if (
      !tier1Settled ||
      fetchPlan.isScopedWaitingForOrg ||
      fetchPlan.isScopedUnassigned
    ) {
      return;
    }

    const currentQuery = serializeDashboardFiltersToQuery(appliedFilters);
    const locKey = appliedFilters.locationId.trim();
    const invKey = `${locKey}|${appliedFilters.category}|${appliedFilters.startDate}|${appliedFilters.endDate}`;

    if (
      fetchPlan.shouldFetchGoalsTab &&
      lastDeepQueryRef.current !== currentQuery
    ) {
      void fetchDeepAndTargetsAsync(appliedFilters, {
        showLoading: !targetsData && !deepWidgetData,
      });
    }

    if (
      fetchPlan.shouldFetchBranchCard &&
      lastBranchQueryRef.current !== currentQuery
    ) {
      void fetchBranchAsync(appliedFilters, { showLoading: !branchData });
    }

    if (
      fetchPlan.shouldFetchInventoryTab &&
      lastInventoryKeyRef.current !== invKey
    ) {
      lastInventoryKeyRef.current = invKey;
      void fetchInventoryOpsAsync(
        {
          locationId: appliedFilters.locationId,
          category: appliedFilters.category,
          startDate: appliedFilters.startDate,
          endDate: appliedFilters.endDate,
        },
        { showLoading: inventoryOpsData === null },
      );
    }

    if (
      fetchPlan.shouldFetchQualityCardFull &&
      !fullQualityLoadedRef.current
    ) {
      fullQualityLoadedRef.current = true;
      qualityStripLoadedRef.current = true;
      void fetchQualityAsync({ showLoading: qualityData === null });
    }
  }, [
    appliedFilters,
    branchData,
    deepWidgetData,
    fetchBranchAsync,
    fetchDeepAndTargetsAsync,
    fetchInventoryOpsAsync,
    fetchPlan.isScopedUnassigned,
    fetchPlan.isScopedWaitingForOrg,
    fetchPlan.shouldFetchBranchCard,
    fetchPlan.shouldFetchGoalsTab,
    fetchPlan.shouldFetchInventoryTab,
    fetchPlan.shouldFetchQualityCardFull,
    fetchQualityAsync,
    inventoryOpsData,
    qualityData,
    targetsData,
    tier1Settled,
  ]);

  useEffect(() => {
    const handleTenantSwitch = (event: Event) => {
      const next = (
        event as CustomEvent<{ context?: TenantContextResponse }>
      ).detail?.context;
      if (next) {
        setTenantCtx(next);
      } else if (techContextLoadedRef.current) {
        void fetchTenantContext().then(setTenantCtx).catch(() => null);
      }

      // Reset query caches so active tiers re-fetch cleanly in new tenant scope
      lastForecastKeyRef.current = null;
      lastAnomaliesKeyRef.current = null;
      lastDecisionLocRef.current = null;
      lastReplenishLocRef.current = null;
      lastTasksLocRef.current = null;
      globalDecisionsLoadedRef.current = false;
      qualityStripLoadedRef.current = false;
      fullQualityLoadedRef.current = false;
      lastBranchQueryRef.current = null;
      lastDeepQueryRef.current = null;
      lastInventoryKeyRef.current = null;

      setOrgLocations([]);
      setAnalytics(null);
      setMetricsResult(null);
      setLastUiRefreshedAt(new Date().toISOString());

      if (canViewOrg) {
        void fetchOrgLocations(false)
          .then((locRes) => {
            setOrgLocations(
              locRes.items.filter(
                (item) => !item.is_system_unknown && item.status === "ACTIVE",
              ),
            );
          })
          .catch(() => null);
      }
      if (fetchPlan.canFetchCoreSales) {
        void fetchCoreAsync(appliedFilters, { showLoading: true });
      }
    };
    window.addEventListener(TENANT_CONTEXT_CHANGED_EVENT, handleTenantSwitch);
    return () => {
      window.removeEventListener(
        TENANT_CONTEXT_CHANGED_EVENT,
        handleTenantSwitch,
      );
    };
  }, [appliedFilters, canViewOrg, fetchCoreAsync, fetchPlan.canFetchCoreSales]);

  const commitFilters = useCallback(
    (nextRawFilters: DashboardFilterState) => {
      const nextFilters: DashboardFilterState =
        locationAccessMode === "SCOPED" &&
        !nextRawFilters.locationId &&
        orgLocations.length > 0
          ? {
              ...nextRawFilters,
              locationId: orgLocations[0].location_id,
            }
          : nextRawFilters;

      if (
        nextFilters.startDate &&
        nextFilters.endDate &&
        nextFilters.startDate > nextFilters.endDate
      ) {
        setValidationWarning(
          "Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.",
        );
        return;
      }
      setValidationWarning("");
      setExportFeedback(null);
      if (!nextFilters.startDate && !nextFilters.endDate) {
        userExplicitAllRangeRef.current = true;
        default30dAppliedRef.current = true;
        setWindowOption("all");
      } else {
        userExplicitAllRangeRef.current = false;
        default30dAppliedRef.current = true;
      }
      if (canViewOrg && nextFilters.locationId !== appliedFilters.locationId) {
        void putOrgPreference({
          selected_location_id: nextFilters.locationId || null,
        }).catch(() => undefined);
      }
      setDraftFilters(nextFilters);
      setAppliedFilters(nextFilters);

      const query = serializeDashboardFiltersToQuery(nextFilters);
      committedUrlQueryRef.current = query;
      router.push(query ? `${pathname}?${query}` : pathname, { scroll: false });

      if (fetchPlan.isScopedUnassigned) {
        return;
      }
      const nextLocVerified =
        locationAccessMode !== "SCOPED" ||
        (nextFilters.locationId
          ? verifiedLocationIds.has(nextFilters.locationId)
          : orgLocations.some((l) => verifiedLocationIds.has(l.location_id)));

      if (canViewAnalytics && nextLocVerified) {
        setScopedSalesUnmappedNote("");
        void fetchCoreAsync(nextFilters, { showLoading: false });
      } else if (canViewAnalytics && locationAccessMode === "SCOPED") {
        setAnalytics(null);
        setMetricsResult(null);
        setScopedSalesUnmappedNote(
          "Đơn vị được phân quyền chưa liên kết kênh bán hàng xác minh nên chưa có số liệu doanh thu chi nhánh.",
        );
      }
    },
    [
      appliedFilters.locationId,
      canViewAnalytics,
      canViewOrg,
      fetchCoreAsync,
      fetchPlan.isScopedUnassigned,
      locationAccessMode,
      orgLocations,
      pathname,
      router,
      verifiedLocationIds,
    ],
  );

  const handleApplyForm = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    commitFilters(draftFilters);
  };

  const handleResetFilters = () => {
    setWindowOption("30d");
    const defaultRange = availableMaxDate
      ? computePresetDateRange(availableMaxDate, 30, availableMinDate)
      : null;
    const baseFilters: DashboardFilterState = defaultRange
      ? {
          ...DEFAULT_DASHBOARD_FILTERS,
          startDate: defaultRange.startDate,
          endDate: defaultRange.endDate,
        }
      : DEFAULT_DASHBOARD_FILTERS;
    commitFilters(
      locationAccessMode === "SCOPED" && orgLocations.length > 0
        ? {
            ...baseFilters,
            locationId: orgLocations[0].location_id,
          }
        : baseFilters,
    );
  };

  const handleCategoryDrilldown = (nextCategory: string) => {
    commitFilters({ ...appliedFilters, category: nextCategory });
  };

  const handleProductDrilldown = (nextProductId: string) => {
    commitFilters({ ...appliedFilters, productId: nextProductId });
  };

  const handleGrainChange = (nextGrain: MetricGrain) => {
    if (nextGrain !== "day") {
      setWindowOption("all");
    }
    commitFilters({ ...appliedFilters, grain: nextGrain });
  };

  const reloadForecast = () => {
    if (!fetchPlan.shouldFetchTier2Forecast) {
      return;
    }
    setForecastWidgetStatus("loading");
    setForecastError("");
    void fetchForecastAsync();
  };

  const reloadDecisions = () => {
    if (!fetchPlan.shouldFetchTier2GlobalRecommendations) {
      setDecisionsStatus("ready");
      return;
    }
    setDecisionsStatus("loading");
    setDecisionsError("");
    void fetchDecisionsAsync();
  };

  const reloadQuality = () => {
    if (!canViewDataQuality) {
      return;
    }
    void fetchQualityAsync({ showLoading: true });
  };

  const reloadInventoryOps = () => {
    if (!fetchPlan.shouldFetchInventoryTab) {
      return;
    }
    void fetchInventoryOpsAsync(
      {
        locationId: appliedFilters.locationId,
        category: appliedFilters.category,
        startDate: appliedFilters.startDate,
        endDate: appliedFilters.endDate,
      },
      { showLoading: true },
    );
  };

  const handleRefreshAll = () => {
    setExportFeedback(null);
    setLastUiRefreshedAt(new Date().toISOString());
    window.dispatchEvent(new Event(API_STATUS_REFRESH_EVENT));

    void fetchDashboardWorkspace()
      .then((ws) => setWorkspace(ws))
      .catch(() => undefined);

    if (fetchPlan.isScopedUnassigned) {
      return;
    }

    if (fetchPlan.canFetchCoreSales) {
      void fetchCoreAsync(appliedFilters, {
        showLoading: !analytics && !metricsResult,
      });
    }

    if (fetchPlan.shouldFetchTier2Forecast) {
      reloadForecast();
    }
    if (fetchPlan.shouldFetchTier2GlobalRecommendations) {
      reloadDecisions();
    }
    if (fetchPlan.shouldFetchTier2DecisionOverview) {
      void fetchDecisionOverviewAsync(appliedFilters.locationId);
    }
    if (fetchPlan.shouldFetchTier2Replenishment) {
      void fetchReplenishmentOverviewAsync(appliedFilters.locationId);
    }
    if (fetchPlan.shouldFetchTier2Anomalies) {
      void fetchAnomaliesAsync(appliedFilters, { showLoading: false });
    }
    if (fetchPlan.shouldFetchTier2Tasks) {
      void fetchTasksAsync(appliedFilters.locationId);
    }
    if (fetchPlan.shouldFetchTier2QualityStrip && !fetchPlan.shouldFetchQualityCardFull) {
      void fetchQualityStripAsync();
    }

    if (fetchPlan.shouldFetchGoalsTab) {
      void fetchDeepAndTargetsAsync(appliedFilters, {
        showLoading: !targetsData && !deepWidgetData,
      });
    }
    if (fetchPlan.shouldFetchBranchCard) {
      void fetchBranchAsync(appliedFilters, { showLoading: !branchData });
    }
    if (fetchPlan.shouldFetchInventoryTab) {
      void fetchInventoryOpsAsync(
        {
          locationId: appliedFilters.locationId,
          category: appliedFilters.category,
          startDate: appliedFilters.startDate,
          endDate: appliedFilters.endDate,
        },
        { showLoading: false },
      );
    }
    if (fetchPlan.shouldFetchQualityCardFull) {
      void fetchQualityAsync({ showLoading: false });
    }
  };

  const handleDrawerMoveWidget = (
    widgetId: DashboardWidgetId,
    direction: "up" | "down",
  ) => {
    setBuilderFeedback(null);
    setActiveWidgets((prev) =>
      moveWidgetPlacement(sanitizePermittedWidgets(prev), widgetId, direction),
    );
    setIsDirtyCustomization(true);
  };

  const handleInlineMoveWidget = (
    widgetId: DashboardWidgetId,
    direction: "up" | "down",
  ) => {
    setBuilderFeedback(null);
    setActiveWidgets((prev) =>
      moveVisibleWidgetPlacement(
        sanitizePermittedWidgets(prev),
        widgetId,
        direction,
      ),
    );
    setIsDirtyCustomization(true);
  };

  const handleReorderWidget = (
    draggedId: DashboardWidgetId,
    targetId: DashboardWidgetId,
  ) => {
    setBuilderFeedback(null);
    setActiveWidgets((prev) =>
      reorderWidgetById(sanitizePermittedWidgets(prev), draggedId, targetId),
    );
    setIsDirtyCustomization(true);
  };

  const handleToggleWidgetVisible = (
    widgetId: DashboardWidgetId,
    visible: boolean,
  ) => {
    setBuilderFeedback(null);
    setActiveWidgets((prev) =>
      setWidgetVisibility(sanitizePermittedWidgets(prev), widgetId, visible),
    );
    setIsDirtyCustomization(true);
  };

  const handleChangeWidgetSize = (
    widgetId: DashboardWidgetId,
    size: DashboardWidgetSize,
  ) => {
    setBuilderFeedback(null);
    setActiveWidgets((prev) =>
      setWidgetSize(sanitizePermittedWidgets(prev), widgetId, size),
    );
    setIsDirtyCustomization(true);
  };

  const handleSelectLayoutCode = async (code: string) => {
    setBuilderBusy(true);
    setBuilderFeedback(null);
    try {
      const pref = await updateDashboardPreference({
        active_layout_code: code,
      });
      const ws = await fetchDashboardWorkspace();
      setWorkspace(ws);
      setActiveLayoutCode(pref.active_layout_code);
      setActiveWidgets(sanitizePermittedWidgets(pref.effective_widgets));
      setIsDirtyCustomization(false);
      const nextFilters = savedFilterStateToFormFilters(pref.effective_filters);
      if (nextFilters.grain !== "day") {
        setWindowOption("all");
      }
      commitFilters(nextFilters);
      setBuilderFeedback({
        kind: "success",
        text: "Đã áp dụng bố cục tổng quan đã chọn.",
      });
    } catch (error) {
      setBuilderFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể chuyển sang bố cục đã chọn lúc này.",
        ),
      });
    } finally {
      setBuilderBusy(false);
    }
  };

  const handleResetDefaultDashboard = async () => {
    setBuilderBusy(true);
    setBuilderFeedback(null);
    try {
      const ws = await resetDashboardPreference();
      setWorkspace(ws);
      setActiveLayoutCode(ws.active_layout_code);
      setActiveWidgets(sanitizePermittedWidgets(ws.effective_widgets));
      setIsDirtyCustomization(false);
      setInlineCustomize(false);
      setWindowOption("90d");
      commitFilters(DEFAULT_DASHBOARD_FILTERS);
      setBuilderFeedback({
        kind: "success",
        text: "Đã khôi phục bố cục Điều hành chuẩn mặc định.",
      });
    } catch (error) {
      setBuilderFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể khôi phục bố cục mặc định lúc này.",
        ),
      });
    } finally {
      setBuilderBusy(false);
    }
  };

  const handleSaveNewLayout = async (input: {
    layoutName: string;
    description: string;
    shareMode: DashboardShareMode;
    sharedRoles: UserRole[];
    sharedUserIds: number[];
    changeNote: string;
  }) => {
    setBuilderBusy(true);
    setBuilderFeedback(null);
    try {
      const created = await createDashboardLayout({
        layout_name: input.layoutName,
        description: input.description || null,
        widgets: effectiveActiveWidgets,
        filters: formFiltersToSavedFilterState(appliedFilters),
        share_mode: input.shareMode,
        shared_roles: input.sharedRoles,
        shared_user_ids: input.sharedUserIds,
        change_note: input.changeNote || null,
        set_active: true,
      });
      const ws = await fetchDashboardWorkspace();
      setWorkspace(ws);
      setActiveLayoutCode(created.layout_id);
      setActiveWidgets(sanitizePermittedWidgets(created.widgets));
      setIsDirtyCustomization(false);
      setBuilderFeedback({
        kind: "success",
        text: `Đã lưu bố cục "${created.layout_name}" (v${created.current_version}).`,
      });
    } catch (error) {
      setBuilderFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể lưu bố cục mới lúc này.",
        ),
      });
    } finally {
      setBuilderBusy(false);
    }
  };

  const handleUpdateLayout = async (
    layoutId: string,
    input: {
      layoutName: string;
      description: string;
      shareMode: DashboardShareMode;
      sharedRoles: UserRole[];
      sharedUserIds: number[];
      changeNote: string;
      overrideWidgets?: DashboardWidgetPlacement[];
    },
  ) => {
    setBuilderBusy(true);
    setBuilderFeedback(null);
    try {
      const updated = await updateDashboardLayout(layoutId, {
        layout_name: input.layoutName,
        description: input.description || null,
        widgets: input.overrideWidgets ?? effectiveActiveWidgets,
        filters: formFiltersToSavedFilterState(appliedFilters),
        share_mode: input.shareMode,
        shared_roles: input.sharedRoles,
        shared_user_ids: input.sharedUserIds,
        change_note: input.changeNote || null,
      });
      const ws = await fetchDashboardWorkspace();
      setWorkspace(ws);
      if (activeLayoutCode === layoutId) {
        setActiveWidgets(sanitizePermittedWidgets(updated.widgets));
        setIsDirtyCustomization(false);
      }
      setBuilderFeedback({
        kind: "success",
        text: `Đã lưu phiên bản v${updated.current_version} cho "${updated.layout_name}".`,
      });
    } catch (error) {
      setBuilderFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể cập nhật phiên bản bố cục lúc này.",
        ),
      });
    } finally {
      setBuilderBusy(false);
    }
  };

  const handleDeleteLayout = async (layoutId: string) => {
    setBuilderBusy(true);
    setBuilderFeedback(null);
    try {
      await deleteDashboardLayout(layoutId);
      const ws = await fetchDashboardWorkspace();
      setWorkspace(ws);
      setActiveLayoutCode(ws.active_layout_code);
      if (activeLayoutCode === layoutId) {
        setActiveWidgets(sanitizePermittedWidgets(ws.effective_widgets));
        setIsDirtyCustomization(false);
      }
      setBuilderFeedback({
        kind: "success",
        text: "Đã xóa bố cục đã lưu. Toàn bộ số liệu kinh doanh gốc vẫn nguyên vẹn.",
      });
    } catch (error) {
      setBuilderFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể xóa bố cục đã lưu lúc này.",
        ),
      });
    } finally {
      setBuilderBusy(false);
    }
  };

  const handleCreateSnapshot = async (input: {
    snapshotTitle: string;
    note: string;
    shareMode: DashboardShareMode;
    sharedRoles: UserRole[];
    sharedUserIds: number[];
  }) => {
    setBuilderBusy(true);
    setBuilderFeedback(null);
    try {
      const created = await createDashboardSnapshot({
        snapshot_title: input.snapshotTitle,
        note: input.note || null,
        widgets: effectiveActiveWidgets,
        filters: formFiltersToSavedFilterState(appliedFilters),
        share_mode: input.shareMode,
        shared_roles: input.sharedRoles,
        shared_user_ids: input.sharedUserIds,
      });
      const ws = await fetchDashboardWorkspace();
      setWorkspace(ws);
      setOpenSnapshot(created);
      setBuilderFeedback({
        kind: "success",
        text: `Đã tạo bản chụp tổng quan "${created.snapshot_title}".`,
      });
    } catch (error) {
      setBuilderFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể tạo bản chụp tổng quan lúc này.",
        ),
      });
    } finally {
      setBuilderBusy(false);
    }
  };

  const handleOpenSnapshot = async (snapshotId: string) => {
    setBuilderBusy(true);
    setBuilderFeedback(null);
    try {
      const detail = await fetchDashboardSnapshotDetail(snapshotId);
      setOpenSnapshot(detail);
    } catch (error) {
      setBuilderFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể mở bản chụp tổng quan này (có thể bạn không thuộc phạm vi được cấp quyền).",
        ),
      });
    } finally {
      setBuilderBusy(false);
    }
  };

  const handleUpdateSnapshotAcl = async (
    snapshotId: string,
    input: {
      shareMode: DashboardShareMode;
      sharedRoles: UserRole[];
      sharedUserIds: number[];
      note: string;
    },
  ) => {
    setIsUpdatingSnapshotAcl(true);
    try {
      const updated = await updateDashboardSnapshotAcl(snapshotId, {
        share_mode: input.shareMode,
        shared_roles: input.sharedRoles,
        shared_user_ids: input.sharedUserIds,
        note: input.note || null,
      });
      setOpenSnapshot(updated);
      const ws = await fetchDashboardWorkspace();
      setWorkspace(ws);
    } catch (error) {
      setBuilderFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể cập nhật quyền xem bản chụp lúc này.",
        ),
      });
    } finally {
      setIsUpdatingSnapshotAcl(false);
    }
  };

  const handleDeleteSnapshot = async (snapshotId: string) => {
    setBuilderBusy(true);
    setBuilderFeedback(null);
    try {
      await deleteDashboardSnapshot(snapshotId);
      if (openSnapshot?.snapshot_id === snapshotId) {
        setOpenSnapshot(null);
      }
      const ws = await fetchDashboardWorkspace();
      setWorkspace(ws);
      setBuilderFeedback({
        kind: "success",
        text: "Đã xóa bản chụp tổng quan.",
      });
    } catch (error) {
      setBuilderFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể xóa bản chụp tổng quan lúc này.",
        ),
      });
    } finally {
      setBuilderBusy(false);
    }
  };

  const handleExportReport = async (exportFormat: "xlsx" | "csv") => {
    if (
      !analytics ||
      isExportingXlsx ||
      isExportingCsv ||
      analytics.total_records === 0
    ) {
      return;
    }
    if (exportFormat === "xlsx") {
      setIsExportingXlsx(true);
    } else {
      setIsExportingCsv(true);
    }
    setExportFeedback(null);

    const reportGrain =
      appliedFilters.grain === "week" || appliedFilters.grain === "month"
        ? appliedFilters.grain
        : undefined;
    const exportScope = {
      reportType: (reportGrain ? "period_revenue" : "daily_revenue") as
        | "period_revenue"
        | "daily_revenue",
      startDate: appliedFilters.startDate || undefined,
      endDate: appliedFilters.endDate || undefined,
      category: appliedFilters.category || undefined,
      channel: appliedFilters.channel || undefined,
      productId: appliedFilters.productId || undefined,
      locationId: appliedFilters.locationId || undefined,
      grain: reportGrain,
      compareMode: reportGrain ? appliedFilters.compareMode : undefined,
    };

    try {
      const preview = await fetchReportPreview({
        ...exportScope,
        page: 1,
        pageSize: 1,
      });
      const result =
        exportFormat === "xlsx"
          ? await downloadReportXlsx({
              ...exportScope,
              expectedSnapshotToken: preview.snapshot_token,
              recordHistory: true,
            })
          : await downloadReportCsv({
              ...exportScope,
              expectedSnapshotToken: preview.snapshot_token,
              recordHistory: true,
            });
      const blobUrl = URL.createObjectURL(result.blob);
      const anchor = document.createElement("a");
      anchor.href = blobUrl;
      anchor.download = result.filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
      setExportFeedback({
        kind: "success",
        text: `Đã xuất báo cáo ${exportFormat.toUpperCase()} theo bộ lọc hiện tại (${result.filename}).`,
      });
    } catch (error) {
      if (
        error instanceof ApiClientError &&
        error.errorCode === "REPORT_SNAPSHOT_CHANGED"
      ) {
        setExportFeedback({
          kind: "error",
          text: "Phiên bản dữ liệu vừa thay đổi, vui lòng nhấn xuất lại một lần nữa để lấy bản mới nhất.",
        });
      } else {
        setExportFeedback({
          kind: "error",
          text: formatUserFacingError(
            error,
            "Không thể xuất báo cáo bảng tính lúc này. Vui lòng thử lại.",
          ),
        });
      }
    } finally {
      setIsExportingXlsx(false);
      setIsExportingCsv(false);
    }
  };

  const isScopeFiltered = hasActiveScopeFilter(appliedFilters);
  const isLegacyForecastBlockedByFilter =
    Boolean(appliedFilters.category.trim()) ||
    Boolean(appliedFilters.productId.trim()) ||
    Boolean(appliedFilters.channel.trim()) ||
    Boolean(appliedFilters.locationId.trim()) ||
    ((Boolean(appliedFilters.startDate.trim()) ||
      Boolean(appliedFilters.endDate.trim())) &&
      (!availableMaxDate || appliedFilters.endDate.trim() !== availableMaxDate));

  const activeTrendScopedForecast = useMemo(
    () =>
      metric === "units"
        ? scopedQuantityForecast
        : metric === "orders"
          ? scopedOrderForecast
          : scopedRevenueForecast,
    [
      metric,
      scopedOrderForecast,
      scopedQuantityForecast,
      scopedRevenueForecast,
    ],
  );

  const canOverlayForecast = useMemo(() => {
    if (!canViewForecast || forecastWidgetStatus !== "ready") {
      return false;
    }
    if (
      activeTrendScopedForecast &&
      isScopedForecastAlignedForDashboard(
        activeTrendScopedForecast,
        appliedFilters,
        availableMaxDate,
      )
    ) {
      return true;
    }
    return (
      metric === "revenue" &&
      isForecastAlignedForDashboard(
        forecastStatusData,
        forecastData,
        isLegacyForecastBlockedByFilter,
        appliedFilters.grain,
      )
    );
  }, [
    activeTrendScopedForecast,
    appliedFilters,
    availableMaxDate,
    canViewForecast,
    forecastData,
    forecastStatusData,
    forecastWidgetStatus,
    isLegacyForecastBlockedByFilter,
    metric,
  ]);

  const showWindowPresets =
    !appliedFilters.startDate &&
    !appliedFilters.endDate &&
    appliedFilters.grain === "day";

  const combinedTrendPoints = useMemo(() => {
    if (!metricsResult) {
      return [];
    }
    const baseSeries = metricsResult.series;
    const baseComparison = metricsResult.comparison_series ?? [];
    let slicedSeries = baseSeries;
    let slicedComparison = baseComparison;

    if (showWindowPresets && windowOption !== "all") {
      const limit =
        windowOption === "7d" ? 7 : windowOption === "30d" ? 30 : 90;
      const startIndex = Math.max(0, baseSeries.length - limit);
      slicedSeries = baseSeries.slice(startIndex);
      slicedComparison =
        baseComparison.length >= baseSeries.length
          ? baseComparison.slice(startIndex)
          : baseComparison.slice(-slicedSeries.length);
    }

    return buildMetricTrendSeries({
      series: slicedSeries,
      comparisonSeries: slicedComparison,
      forecast: forecastData,
      scopedForecast: activeTrendScopedForecast,
      metric,
      grain: appliedFilters.grain,
      canOverlayForecast,
    });
  }, [
    activeTrendScopedForecast,
    appliedFilters.grain,
    canOverlayForecast,
    forecastData,
    metric,
    metricsResult,
    showWindowPresets,
    windowOption,
  ]);

  const confidencePct = useMemo(() => {
    if (
      activeTrendScopedForecast &&
      activeTrendScopedForecast.status === "READY" &&
      activeTrendScopedForecast.interval_status === "CALIBRATED" &&
      activeTrendScopedForecast.predictions.length > 0
    ) {
      const level = activeTrendScopedForecast.predictions[0]?.confidence_level;
      return typeof level === "number" ? Math.round(level * 100) : null;
    }
    if (
      !forecastData ||
      forecastData.interval_status !== "CALIBRATED" ||
      forecastData.predictions.length === 0
    ) {
      return null;
    }
    const level = forecastData.predictions[0]?.confidence_level;
    return typeof level === "number" ? Math.round(level * 100) : null;
  }, [activeTrendScopedForecast, forecastData]);

  const forecastErrorCard = useMemo(() => {
    if (forecastWidgetStatus === "loading") {
      return {
        isAvailable: false,
        valueText: "...",
        subtitle: "Đang kiểm tra chỉ số sai lệch dự báo",
        statusLabel: "Đang tải",
      };
    }
    if (forecastWidgetStatus === "error") {
      return {
        isAvailable: false,
        valueText: "Lỗi tải",
        subtitle: "Không thể lấy dữ liệu kiểm tra dự báo",
        statusLabel: "Thử lại",
      };
    }
    if (
      scopedRevenueForecast ||
      appliedFilters.category.trim() ||
      appliedFilters.productId.trim() ||
      appliedFilters.locationId.trim() ||
      !isSupportedScopedForecastFilter
    ) {
      return getScopedForecastErrorCardInfo(
        scopedRevenueForecast,
        appliedFilters,
        forecastMonitoringData,
        forecastResearchSummary,
        availableMaxDate,
      );
    }
    return getForecastErrorCardInfo(
      forecastStatusData,
      forecastData,
      isLegacyForecastBlockedByFilter || appliedFilters.grain !== "day",
    );
  }, [
    appliedFilters,
    availableMaxDate,
    forecastData,
    forecastMonitoringData,
    forecastResearchSummary,
    forecastStatusData,
    forecastWidgetStatus,
    isLegacyForecastBlockedByFilter,
    isSupportedScopedForecastFilter,
    scopedRevenueForecast,
  ]);

  const productOptions = useMemo(() => {
    const source =
      allProductsCatalog.length > 0
        ? allProductsCatalog
        : (analytics?.product_breakdown ?? []);
    const map = new Map<string, string>();
    for (const item of source) {
      map.set(item.product_id, `${item.product_name} (${item.product_id})`);
    }
    if (draftFilters.productId && !map.has(draftFilters.productId)) {
      map.set(draftFilters.productId, draftFilters.productId);
    }
    return Array.from(map.entries()).map(([id, label]) => ({ id, label }));
  }, [allProductsCatalog, analytics?.product_breakdown, draftFilters.productId]);

  const availableChannels = analytics?.available_channels ?? [];

  const analyticsDrilldownHref = useMemo(
    () => buildAnalyticsHrefFromDashboardFilters(appliedFilters),
    [appliedFilters],
  );
  const targetsDrilldownHref = useMemo(
    () =>
      buildAnalyticsHrefFromDashboardFilters(appliedFilters, {
        tab: "targets",
      }),
    [appliedFilters],
  );
  const decompositionDrilldownHref = useMemo(
    () =>
      buildAnalyticsHrefFromDashboardFilters(appliedFilters, {
        tab: "decomposition",
        compareMode:
          appliedFilters.compareMode === "none"
            ? "previous_period"
            : appliedFilters.compareMode,
      }),
    [appliedFilters],
  );
  const abcDrilldownHref = useMemo(
    () =>
      buildAnalyticsHrefFromDashboardFilters(appliedFilters, {
        tab: "abc_xyz",
      }),
    [appliedFilters],
  );
  const d14ReportsHref = useMemo(
    () => buildReportsHrefFromDashboardFilters(appliedFilters),
    [appliedFilters],
  );
  const productReportHref = useMemo(
    () =>
      buildReportsHrefFromDashboardFilters(appliedFilters, {
        reportType: "product_performance",
      }),
    [appliedFilters],
  );
  const storeReportHref = useMemo(
    () =>
      buildReportsHrefFromDashboardFilters(appliedFilters, {
        reportType: "store_performance",
      }),
    [appliedFilters],
  );
  const varianceReportHref = useMemo(
    () =>
      buildReportsHrefFromDashboardFilters(appliedFilters, {
        reportType: "variance_comparison",
        compareMode:
          appliedFilters.compareMode === "none"
            ? "previous_period"
            : appliedFilters.compareMode,
      }),
    [appliedFilters],
  );
  const dashboardScenarioHref = useMemo(
    () =>
      buildScenariosHref({
        from: "dashboard",
        contextLabel: "Từ bàn điều hành tổng quan",
        startDate: appliedFilters.startDate || undefined,
        endDate: appliedFilters.endDate || undefined,
        category: appliedFilters.category || undefined,
        productId: appliedFilters.productId || undefined,
        channel: appliedFilters.channel || undefined,
        locationId: appliedFilters.locationId || undefined,
      }),
    [appliedFilters],
  );

  const donutCategories =
    allCategories.length > 0 &&
    !appliedFilters.startDate &&
    !appliedFilters.endDate &&
    !appliedFilters.channel &&
    !appliedFilters.productId &&
    !appliedFilters.locationId
      ? allCategories
      : (analytics?.category_breakdown ?? []);

  const donutTotalRevenue =
    allCategories.length > 0 &&
    !appliedFilters.startDate &&
    !appliedFilters.endDate &&
    !appliedFilters.channel &&
    !appliedFilters.productId &&
    !appliedFilters.locationId
      ? allCategoriesRevenue
      : (analytics?.total_revenue ?? 0);

  const revenueSummary = metricsResult?.metrics.gross_revenue;
  const ordersSummary = metricsResult?.metrics.distinct_orders;
  const unitsSummary = metricsResult?.metrics.units_sold;
  const aovSummary = metricsResult?.metrics.average_order_value;
  const currency = metricsResult?.currency ?? analytics?.currency ?? "VND";

  const growthCard = useMemo(
    () =>
      getGrowthKpiDisplay(
        revenueSummary?.comparison ?? null,
        appliedFilters.compareMode,
        currency,
      ),
    [appliedFilters.compareMode, currency, revenueSummary?.comparison],
  );

  const isCoreInitialLoading =
    canViewAnalytics &&
    analyticsStatus === "loading" &&
    metricsStatus === "loading" &&
    !analytics &&
    !metricsResult;

  const isEmptyUnfilteredAnalytics = Boolean(
    canViewAnalytics &&
      analytics &&
      analytics.total_records === 0 &&
      !isScopeFiltered,
  );

  const activeWidgetCatalog = useMemo(
    () =>
      (workspace?.widget_catalog ?? []).filter((item) =>
        ACTIVE_DASHBOARD_WIDGET_IDS.has(item.widget_id),
      ),
    [workspace?.widget_catalog],
  );

  const catalogMap = useMemo(
    () =>
      new Map(
        activeWidgetCatalog.map((item) => [item.widget_id, item]),
      ),
    [activeWidgetCatalog],
  );

  const effectiveCanShare = workspace?.can_share ?? canShareDashboard;

  const renderWidgetContent = (widgetId: DashboardWidgetId) => {
    switch (widgetId) {
      case "kpi_summary_strip": {
        if (!canViewAnalytics || isEmptyUnfilteredAnalytics) {
          return null;
        }
        if (metricsResult) {
          return (
            <section aria-label="Các chỉ số chính">
              <div
                className={cn(
                  "grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3 2xl:gap-3.5",
                  canViewForecast
                    ? "xl:grid-cols-[minmax(198px,1.36fr)_repeat(5,minmax(0,1fr))]"
                    : "xl:grid-cols-[minmax(198px,1.36fr)_repeat(4,minmax(0,1fr))]",
                )}
              >
                <div className="min-w-0 sm:col-span-2 lg:col-span-1">
                  <KpiCard
                    testId="dashboard-kpi-revenue"
                    title="Tổng doanh thu"
                    value={
                      revenueSummary?.value !== null &&
                      revenueSummary?.value !== undefined
                        ? formatCurrency(revenueSummary.value, currency)
                        : "Không xác định"
                    }
                    subtitle={
                      appliedFilters.category
                        ? `Danh mục: ${appliedFilters.category}`
                        : isScopeFiltered
                          ? "Theo bộ lọc hiện tại"
                          : "Tổng tiền bán hàng"
                    }
                    icon={Banknote}
                    emphasis="hero"
                    accent="primary"
                    badge={getMetricComparisonBadge(
                      revenueSummary?.comparison,
                      appliedFilters.compareMode,
                    )}
                    href={analyticsDrilldownHref}
                    drilldownLabel="Phân tích doanh thu"
                    compact
                  />
                </div>

                <div>
                  <KpiCard
                    testId="dashboard-kpi-orders"
                    title="Số đơn hàng"
                    value={
                      ordersSummary?.value !== null &&
                      ordersSummary?.value !== undefined
                        ? formatNumberVi(ordersSummary.value)
                        : "Không xác định"
                    }
                    subtitle="Đơn hàng hợp lệ"
                    icon={ShoppingBag}
                    accent="secondary"
                    badge={getMetricComparisonBadge(
                      ordersSummary?.comparison,
                      appliedFilters.compareMode,
                    )}
                    href={canViewSales ? "/sales" : analyticsDrilldownHref}
                    drilldownLabel={canViewSales ? "Tra cứu đơn hàng" : "Xem phân tích"}
                    compact
                  />
                </div>

                <div>
                  <KpiCard
                    testId="dashboard-kpi-units"
                    title="Số lượng đã bán"
                    value={
                      unitsSummary?.value !== null &&
                      unitsSummary?.value !== undefined
                        ? formatNumberVi(unitsSummary.value)
                        : "Không xác định"
                    }
                    subtitle="Tổng sản phẩm bán ra"
                    icon={PackageCheck}
                    accent="primary"
                    badge={getMetricComparisonBadge(
                      unitsSummary?.comparison,
                      appliedFilters.compareMode,
                    )}
                    href={productReportHref}
                    drilldownLabel="Báo cáo sản phẩm"
                    compact
                  />
                </div>

                <div>
                  <KpiCard
                    testId="dashboard-kpi-aov"
                    title="Giá trị đơn TB"
                    value={
                      aovSummary?.value === null ||
                      aovSummary?.value === undefined
                        ? "Không xác định"
                        : formatCurrency(aovSummary.value, currency)
                    }
                    subtitle={
                      aovSummary?.null_reason === "ZERO_DENOMINATOR"
                        ? "Chưa có đơn hợp lệ"
                        : "Bình quân mỗi đơn"
                    }
                    icon={ReceiptText}
                    accent="secondary"
                    badge={getMetricComparisonBadge(
                      aovSummary?.comparison,
                      appliedFilters.compareMode,
                    )}
                    href={decompositionDrilldownHref}
                    drilldownLabel="Phân rã giá trị"
                    compact
                  />
                </div>

                <div>
                  <KpiCard
                    testId="dashboard-kpi-growth"
                    title="Biến động kỳ"
                    value={growthCard.valueText}
                    subtitle={growthCard.subtitle}
                    icon={TrendingUp}
                    accent={
                      growthCard.badgeTone === "warning" ? "amber" : "primary"
                    }
                    badge={
                      growthCard.badgeText
                        ? {
                            text: growthCard.badgeText,
                            tone: growthCard.badgeTone,
                          }
                        : null
                    }
                    href={analyticsDrilldownHref}
                    drilldownLabel="Đối chiếu kỳ"
                    quickActionLabel={
                      appliedFilters.compareMode === "none"
                        ? "Bật so kỳ"
                        : undefined
                    }
                    onQuickAction={
                      appliedFilters.compareMode === "none"
                        ? () =>
                            commitFilters({
                              ...appliedFilters,
                              compareMode: "previous_period",
                            })
                        : undefined
                    }
                    compact
                  />
                </div>

                {canViewForecast ? (
                  <div>
                    <KpiCard
                      testId="dashboard-kpi-forecast-error"
                      title="Sai số dự báo"
                      value={forecastErrorCard.valueText}
                      subtitle={forecastErrorCard.subtitle}
                      icon={Activity}
                      accent="amber"
                      badge={
                        forecastErrorCard.badgeText
                          ? {
                              text: forecastErrorCard.badgeText,
                              tone: forecastErrorCard.badgeTone ?? "neutral",
                            }
                          : null
                      }
                      href={buildForecastingHrefFromDashboardFilters(
                        appliedFilters,
                        dashboardForecastHorizon,
                        "monitoring",
                        availableMaxDate,
                      )}
                      drilldownLabel="Đánh giá dự báo"
                      compact
                    />
                  </div>
                ) : null}
              </div>
            </section>
          );
        }
        if (metricsStatus === "loading") {
          return <CoreAnalyticsSkeleton showForecastCard={canViewForecast} />;
        }
        return null;
      }

      case "revenue_trend_chart": {
        if (!canViewAnalytics || isEmptyUnfilteredAnalytics) {
          return null;
        }
        if (metricsResult) {
          const targetAnomScope = appliedFilters.locationId
            ? "location"
            : appliedFilters.productId
              ? "product"
              : appliedFilters.category
                ? "category"
                : anomaliesData?.items.every((it) => it.scope_type === "location")
                  ? "location"
                  : "overall";
          const alignedTrendMarkers: AnomalyTrendMarker[] =
            !appliedFilters.channel && anomaliesData
              ? anomaliesData.items
                  .filter(
                    (it) =>
                      it.scope_type === targetAnomScope &&
                      (!it.feedback ||
                        (it.feedback.verdict !== "FALSE_ALARM" &&
                          it.feedback.verdict !== "DATA_QUALITY_ISSUE")),
                  )
                  .map((it) => ({
                    event_id: it.event_id,
                    date: it.peak_date,
                    start_date: it.start_date,
                    end_date: it.end_date,
                    metric_id: it.metric_id,
                    direction: it.direction,
                    severity: it.severity,
                    observed_value: it.observed_value,
                    expected_value: it.expected_value,
                    impact_delta: it.impact_delta,
                    impact_pct: it.impact_pct,
                    headline_vi: it.headline_vi,
                  }))
              : [];

          return (
            <RevenueTrendChart
              points={combinedTrendPoints}
              totalSeriesPointsCount={metricsResult.series.length}
              currency={currency}
              metric={metric}
              grain={appliedFilters.grain}
              compareMode={appliedFilters.compareMode}
              windowOption={windowOption}
              showWindowPresets={showWindowPresets}
              showForecastOverlay={canOverlayForecast}
              forecastHorizonDays={
                activeTrendScopedForecast?.horizon ??
                dashboardForecastHorizon ??
                forecastData?.forecast_horizon ??
                forecastStatusData?.forecast_horizon ??
                7
              }
              forecastStartDate={
                activeTrendScopedForecast?.forecast_start_date ??
                forecastData?.forecast_start_date ??
                null
              }
              forecastEndDate={
                activeTrendScopedForecast?.forecast_end_date ??
                forecastData?.forecast_end_date ??
                null
              }
              confidencePct={confidencePct}
              forecastCapabilitySummary={
                canViewForecast ? forecastResearchSummary : null
              }
              forecastResearchHref={buildForecastingHrefFromDashboardFilters(
                appliedFilters,
                dashboardForecastHorizon,
                "research",
                availableMaxDate,
              )}
              anomalyMarkers={alignedTrendMarkers}
              anomaliesHref={buildAnomaliesHrefFromDashboardFilters(
                appliedFilters,
              )}
              isUpdating={isAnalyticsRefreshing}
              onMetricChange={setMetric}
              onGrainChange={handleGrainChange}
              onWindowChange={setWindowOption}
            />
          );
        }
        if (metricsStatus === "loading") {
          return <Skeleton className="h-[430px] rounded-xl" />;
        }
        return null;
      }

      case "top_products_table": {
        if (!canViewAnalytics || isEmptyUnfilteredAnalytics) {
          return null;
        }
        if (analytics) {
          return (
            <TopProductsTable
              products={analytics.product_breakdown.slice(0, 10)}
              totalPeriodRevenue={analytics.total_revenue}
              currency={analytics.currency}
              selectedProductId={appliedFilters.productId}
              onSelectProduct={handleProductDrilldown}
              analyticsHref={analyticsDrilldownHref}
              reportsHref={productReportHref}
              buildProductAnalyticsHref={(pid) =>
                buildAnalyticsHrefFromDashboardFilters(appliedFilters, {
                  productId: pid,
                  tab: "abc_xyz",
                })
              }
              buildProductScenarioHref={
                canViewScenarios
                  ? (pid, pname) =>
                      buildScenariosHref({
                        from: "dashboard_top_products",
                        contextLabel: `Sản phẩm bán chạy: ${pname}`,
                        startDate: appliedFilters.startDate || undefined,
                        endDate: appliedFilters.endDate || undefined,
                        category: appliedFilters.category || undefined,
                        productId: pid,
                        channel: appliedFilters.channel || undefined,
                        locationId: appliedFilters.locationId || undefined,
                      })
                  : undefined
              }
              canViewSales={canViewSales}
              startDate={appliedFilters.startDate || undefined}
              endDate={appliedFilters.endDate || undefined}
              channel={appliedFilters.channel || undefined}
            />
          );
        }
        if (analyticsStatus === "loading") {
          return <Skeleton className="h-[430px] rounded-xl" />;
        }
        return null;
      }

      case "branch_performance": {
        if (!canViewOrg || !canViewAnalytics) {
          return null;
        }
        return (
          <BranchPerformanceCard
            status={branchStatus}
            data={branchData}
            errorMessage={branchError}
            onRetry={() =>
              void fetchBranchAsync(appliedFilters, { showLoading: true })
            }
            canViewOrg={canViewOrg}
            selectedLocationId={appliedFilters.locationId}
            onSelectLocation={(nextLocId) =>
              commitFilters({ ...appliedFilters, locationId: nextLocId })
            }
            availableChannels={availableChannels}
            selectedChannel={appliedFilters.channel}
            filteredChannelRevenue={
              appliedFilters.channel ? (analytics?.total_revenue ?? null) : null
            }
            onSelectChannel={(nextChannel) =>
              commitFilters({ ...appliedFilters, channel: nextChannel })
            }
            analyticsHref={analyticsDrilldownHref}
            reportsHref={storeReportHref}
          />
        );
      }

      case "target_progress": {
        if (!canViewAnalytics) {
          return null;
        }
        return (
          <TargetProgressCard
            status={targetsStatus}
            data={targetsData}
            decisionOverview={decisionOverviewData}
            canViewDecisions={canViewDecisions}
            errorMessage={targetsError}
            onRetry={() =>
              void fetchDeepAndTargetsAsync(appliedFilters, {
                showLoading: true,
              })
            }
            targetsHref={targetsDrilldownHref}
            scenariosHref={canViewScenarios ? dashboardScenarioHref : undefined}
            canManageTargets={canManageTargets}
          />
        );
      }

      case "variance_drivers": {
        if (!canViewAnalytics) {
          return null;
        }
        return (
          <VarianceDriversCard
            status={deepWidgetStatus}
            data={deepWidgetData}
            compareMode={appliedFilters.compareMode}
            scenariosHref={canViewScenarios ? dashboardScenarioHref : undefined}
            errorMessage={deepWidgetError}
            onRetry={() =>
              void fetchDeepAndTargetsAsync(appliedFilters, {
                showLoading: true,
              })
            }
            onEnableComparison={() =>
              commitFilters({
                ...appliedFilters,
                compareMode: "previous_period",
              })
            }
            decompositionHref={decompositionDrilldownHref}
            abcHref={abcDrilldownHref}
            reportsHref={varianceReportHref}
          />
        );
      }

      case "category_breakdown": {
        if (!canViewAnalytics || isEmptyUnfilteredAnalytics) {
          return null;
        }
        if (analytics) {
          return (
            <CategoryBreakdownCard
              categories={donutCategories}
              totalRevenue={donutTotalRevenue}
              currency={analytics.currency}
              selectedCategory={appliedFilters.category}
              onSelectCategory={handleCategoryDrilldown}
              analyticsHref={analyticsDrilldownHref}
              decompositionHref={decompositionDrilldownHref}
            />
          );
        }
        if (analyticsStatus === "loading") {
          return <Skeleton className="h-[340px] rounded-xl" />;
        }
        return null;
      }

      case "priority_recommendations": {
        if (!canViewDecisions) {
          return null;
        }
        const suppressGlobal =
          locationAccessMode === "SCOPED" ||
          Boolean(analyticsError) ||
          Boolean(metricsError);
        return (
          <PriorityRecommendationsCard
            status={decisionsStatus}
            data={decisionsData}
            tasksData={tasksData}
            decisionOverview={decisionOverviewData}
            replenishmentOverview={replenishmentOverviewData}
            canViewAlerts={canViewAlerts}
            canManageAlerts={canManageAlerts}
            canViewDecisions={canViewDecisions}
            canViewInventory={canViewInventory}
            suppressGlobalAlerts={suppressGlobal}
            selectedLocationId={appliedFilters.locationId}
            scenariosHref={canViewScenarios ? dashboardScenarioHref : undefined}
            errorMessage={decisionsError}
            onRetry={() => {
              reloadDecisions();
              if (fetchPlan.shouldFetchTier2Tasks) {
                void fetchTasksAsync(appliedFilters.locationId);
              }
              if (fetchPlan.shouldFetchTier2DecisionOverview) {
                void fetchDecisionOverviewAsync(appliedFilters.locationId);
              }
              if (fetchPlan.shouldFetchTier2Replenishment) {
                void fetchReplenishmentOverviewAsync(appliedFilters.locationId);
              }
            }}
          />
        );
      }

      case "anomaly_summary": {
        if (!canViewAnomalies) {
          return null;
        }
        return (
          <AnomalySummaryCard
            status={anomaliesStatus}
            data={anomaliesData}
            anomaliesHref={buildAnomaliesHrefFromDashboardFilters(
              appliedFilters,
            )}
            canViewDecisions={canViewDecisions}
            canViewAlerts={canViewAlerts}
            errorMessage={anomaliesError}
            onRetry={() =>
              void fetchAnomaliesAsync(appliedFilters, { showLoading: true })
            }
          />
        );
      }

      case "forecast_summary": {
        if (!canViewForecast) {
          return null;
        }
        const selectedProdLabel = appliedFilters.productId
          ? (scopedRevenueForecast?.product_name ??
            productOptions.find((p) => p.id === appliedFilters.productId)
              ?.label ??
            appliedFilters.productId)
          : "";
        const selectedLocLabel = appliedFilters.locationId
          ? (scopedRevenueForecast?.location_name ??
            orgLocations.find(
              (l) => l.location_id === appliedFilters.locationId,
            )?.location_name ??
            appliedFilters.locationId)
          : "";
        return (
          <ForecastSummaryCard
            status={forecastWidgetStatus}
            forecastStatus={forecastStatusData}
            forecast={forecastData}
            scopedForecast={scopedRevenueForecast}
            monitoring={forecastMonitoringData}
            selectedHorizon={dashboardForecastHorizon}
            onHorizonChange={setDashboardForecastHorizon}
            selectedCategory={appliedFilters.category}
            selectedProductLabel={selectedProdLabel}
            selectedLocationLabel={selectedLocLabel}
            isCategoryFiltered={
              isLegacyForecastBlockedByFilter || appliedFilters.grain !== "day"
            }
            isUnsupportedSubFilter={!isSupportedScopedForecastFilter}
            unsupportedReasonVi={resolvedForecastTarget.unsupportedReasonVi}
            forecastingHref={buildForecastingHrefFromDashboardFilters(
              appliedFilters,
              dashboardForecastHorizon,
              undefined,
              availableMaxDate,
            )}
            monitoringHref={buildForecastingHrefFromDashboardFilters(
              appliedFilters,
              dashboardForecastHorizon,
              "monitoring",
              availableMaxDate,
            )}
            researchHref={buildForecastingHrefFromDashboardFilters(
              appliedFilters,
              dashboardForecastHorizon,
              "research",
              availableMaxDate,
            )}
            researchSummary={forecastResearchSummary}
            reportsHref="/reports?report_type=revenue_forecast_7d"
            errorMessage={forecastError}
            onRetry={reloadForecast}
          />
        );
      }

      case "data_quality_summary": {
        if (!canViewDataQuality) {
          return null;
        }
        return (
          <DataQualitySummaryCard
            status={qualityStatus}
            data={qualityData}
            qualityOverview={qualityOverviewData}
            lakehouseOverview={lakehouseOverviewData}
            canViewLakehouse={canViewLakehouse}
            reportsHref="/reports?report_type=data_quality_governance"
            errorMessage={qualityError}
            onRetry={reloadQuality}
          />
        );
      }

      case "inventory_operations": {
        if (!canViewInventory) {
          return null;
        }
        return (
          <InventoryOperationsCard
            status={inventoryOpsStatus}
            data={inventoryOpsData}
            selectedLocationId={appliedFilters.locationId}
            selectedCategory={appliedFilters.category}
            selectedStartDate={appliedFilters.startDate}
            selectedEndDate={appliedFilters.endDate}
            canViewSales={canViewSales}
            errorMessage={inventoryOpsError}
            onRetry={reloadInventoryOps}
          />
        );
      }

      default:
        return null;
    }
  };

  const isWidgetVisible = (id: DashboardWidgetId) => visibleWidgetIdSet.has(id);

  const showPriorityQueuePart =
    isWidgetVisible("priority_recommendations") && canViewDecisions;
  const showAnomalyQueuePart =
    isWidgetVisible("anomaly_summary") && canViewAnomalies;
  const showForecastQueuePart =
    isWidgetVisible("forecast_summary") && canViewForecast;
  const showExecutiveActionQueue =
    !fetchPlan.isScopedUnassigned &&
    (showPriorityQueuePart || showAnomalyQueuePart || showForecastQueuePart);

  const selectedProdLabelForExec = appliedFilters.productId
    ? (scopedRevenueForecast?.product_name ??
      productOptions.find((p) => p.id === appliedFilters.productId)?.label ??
      appliedFilters.productId)
    : "";
  const selectedLocLabelForExec = appliedFilters.locationId
    ? (scopedRevenueForecast?.location_name ??
      orgLocations.find((l) => l.location_id === appliedFilters.locationId)
        ?.location_name ??
      appliedFilters.locationId)
    : "";

  const deepTabs = [
    {
      key: "goals" as const,
      label: "Mục tiêu & Chi nhánh",
      icon: Target,
      count:
        (isWidgetVisible("target_progress") && canViewAnalytics ? 1 : 0) +
        (isWidgetVisible("variance_drivers") && canViewAnalytics ? 1 : 0) +
        (isWidgetVisible("branch_performance") &&
        canViewOrg &&
        canViewAnalytics
          ? 1
          : 0),
    },
    {
      key: "operations" as const,
      label: "Tồn kho & Chất lượng",
      icon: Warehouse,
      count:
        (isWidgetVisible("inventory_operations") && canViewInventory ? 1 : 0) +
        (isWidgetVisible("data_quality_summary") && canViewDataQuality ? 1 : 0),
    },
  ].filter((tab) => tab.count > 0);

  const totalDeepBlocks = deepTabs.reduce((sum, t) => sum + t.count, 0);
  const openDeepTab: DashboardDeepTabKey | null =
    activeDeepTab === null
      ? null
      : activeDeepTab === "all"
        ? "all"
        : deepTabs.some((t) => t.key === activeDeepTab)
          ? activeDeepTab
          : null;

  const renderStructuredWidgetCell = (
    widgetId: DashboardWidgetId,
    colClass: string,
  ) => {
    if (!isWidgetVisible(widgetId)) {
      return null;
    }
    const content = renderWidgetContent(widgetId);
    if (content === null) {
      return null;
    }
    return (
      <div
        key={widgetId}
        data-testid={`dashboard-widget-cell-${widgetId}`}
        data-widget-id={widgetId}
        className={cn("min-w-0", colClass)}
      >
        {content}
      </div>
    );
  };

  const extraNonCoreWidgets = visiblePermittedWidgets.filter(
    (w) =>
      !CORE_EXECUTIVE_WIDGET_IDS.has(w.widget_id) &&
      w.widget_id !== "branch_performance" &&
      w.widget_id !== "data_quality_summary" &&
      w.widget_id !== "target_progress" &&
      w.widget_id !== "variance_drivers" &&
      w.widget_id !== "inventory_operations",
  );

  const hasVisibleTrendChart =
    isWidgetVisible("revenue_trend_chart") &&
    canViewAnalytics &&
    !isEmptyUnfilteredAnalytics &&
    Boolean(metricsResult || metricsStatus === "loading");
  const hasVisibleCategoryCard =
    isWidgetVisible("category_breakdown") &&
    canViewAnalytics &&
    !isEmptyUnfilteredAnalytics &&
    Boolean(analytics || analyticsStatus === "loading");
  const hasVisibleTopProducts =
    isWidgetVisible("top_products_table") &&
    canViewAnalytics &&
    !isEmptyUnfilteredAnalytics &&
    Boolean(analytics || analyticsStatus === "loading");

  return (
    <div className="space-y-3">
      {/* Dải 1: Thanh công cụ điều hành 1 dòng gọn (D02 / D14 / D15 / D16) */}
      <DashboardToolbar
        canViewAnalytics={canViewAnalytics}
        canViewOrg={canViewOrg}
        canViewScenarios={canViewScenarios}
        canUseAssistant={canUseAssistant}
        hasAnalyticsData={Boolean(analytics && analytics.total_records > 0)}
        currency={currency}
        availableMinDate={availableMinDate}
        availableMaxDate={availableMaxDate}
        availableCategories={analytics?.available_categories ?? []}
        availableChannels={availableChannels}
        productOptions={productOptions}
        orgLocations={orgLocations}
        appliedFilters={appliedFilters}
        draftFilters={draftFilters}
        onDraftChange={setDraftFilters}
        onApplyForm={handleApplyForm}
        onCommitFilters={commitFilters}
        onResetFilters={handleResetFilters}
        validationWarning={validationWarning}
        isRefreshing={isAnalyticsRefreshing}
        onRefreshAll={handleRefreshAll}
        isExportingXlsx={isExportingXlsx}
        isExportingCsv={isExportingCsv}
        onExportReport={(fmt) => void handleExportReport(fmt)}
        reportsHref={d14ReportsHref}
        assistantHref={buildAssistantHrefFromDashboardFilters(
          appliedFilters,
          "D04",
        )}
        scenariosHref={dashboardScenarioHref}
        onOpenDefinitions={() => setDefinitionsOpen(true)}
        workspace={workspace}
        activeLayoutCode={activeLayoutCode}
        activeSavedLayout={activeSavedLayout}
        visibleWidgetCount={visiblePermittedWidgets.length}
        totalWidgetCount={effectiveActiveWidgets.length}
        isDirtyCustomization={isDirtyCustomization}
        inlineCustomize={inlineCustomize}
        builderBusy={builderBusy}
        onSelectLayoutCode={(code) => void handleSelectLayoutCode(code)}
        onToggleInlineCustomize={() => setInlineCustomize((prev) => !prev)}
        onOpenBuilder={(tab) => {
          setBuilderTab(tab);
          setBuilderOpen(true);
        }}
        onResetDefaultDashboard={() => void handleResetDefaultDashboard()}
      />

      {/* Dải 2: Thanh ngữ cảnh dữ liệu 1 dòng không cắt chữ (D03) */}
      <DashboardContextStrip
        analytics={analytics}
        ordersCount={ordersSummary?.value ?? null}
        appliedFilters={appliedFilters}
        canViewLakehouse={canViewLakehouse}
        canViewDataQuality={canViewDataQuality}
        qualityOverview={qualityOverviewData}
        tenantCtx={tenantCtx}
        lastUiRefreshedAt={lastUiRefreshedAt}
        uiRefreshDurationMs={uiRefreshDurationMs}
        isRefreshing={isAnalyticsRefreshing}
        onOpenTechInfo={handleOpenTechContext}
        forecastReadyLabel={
          canViewForecast && !fetchPlan.isScopedUnassigned
            ? forecastErrorCard.isAvailable
              ? (() => {
                  const rng = formatForecastDateRangeVi(
                    scopedRevenueForecast?.forecast_start_date ??
                      forecastData?.forecast_start_date,
                    scopedRevenueForecast?.forecast_end_date ??
                      forecastData?.forecast_end_date,
                  );
                  return rng
                    ? `Dự báo cho ${rng}`
                    : `Dự báo ${dashboardForecastHorizon}N sẵn sàng`;
                })()
              : forecastErrorCard.statusLabel
            : null
        }
      />

      {/* Status Feedback Alerts */}
      {!builderOpen && builderFeedback ? (
        <div
          role={builderFeedback.kind === "error" ? "alert" : "status"}
          className={cn(
            "rounded-xl border px-3.5 py-2 text-xs font-medium",
            builderFeedback.kind === "error"
              ? "border-danger-border bg-danger-bg text-danger-text"
              : "border-success-border bg-success-bg text-success-text",
          )}
        >
          {builderFeedback.text}
        </div>
      ) : null}

      {exportFeedback ? (
        <div
          role={exportFeedback.kind === "error" ? "alert" : "status"}
          className={cn(
            "rounded-xl border px-3.5 py-2 text-xs font-medium",
            exportFeedback.kind === "error"
              ? "border-danger-border bg-danger-bg text-danger-text"
              : "border-success-border bg-success-bg text-success-text",
          )}
        >
          {exportFeedback.text}
        </div>
      ) : null}

      {/* Compact Business Advisor Entry Strip preserving current scope */}
      {canViewAnalytics ? (
        <div
          className="flex flex-col gap-2.5 rounded-xl border border-primary/20 bg-primary/5 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
          data-testid="dashboard-advisor-strip"
        >
          <div className="flex items-start gap-2.5 text-xs">
            <Sparkles
              className="mt-0.5 h-4 w-4 shrink-0 text-primary"
              aria-hidden="true"
            />
            <div>
              <p className="font-semibold text-on-surface">
                Cố vấn kinh doanh trực quan — xem mặt hàng bán tốt/chậm, tồn kho, hạn dùng, lãi gộp &amp; việc nên làm
              </p>
              <p className="mt-0.5 text-text-secondary">
                Giữ nguyên phạm vi chi nhánh, danh mục và kỳ thời gian bạn đang lọc trên trang Tổng quan.
              </p>
            </div>
          </div>
          <Link
            href={buildAdvisorHref({
              locationId: appliedFilters.locationId,
              category: appliedFilters.category,
              startDate: appliedFilters.startDate,
              endDate: appliedFilters.endDate,
            })}
            data-testid="dashboard-open-advisor-link"
            className="inline-flex h-8 shrink-0 items-center justify-center gap-1.5 rounded-lg bg-primary px-3 text-xs font-semibold whitespace-nowrap text-white shadow-xs transition-colors hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>Xem Cố vấn kinh doanh</span>
          </Link>
        </div>
      ) : null}

      {/* Main Executive Dashboard Content */}
      {!canViewAnalytics && visiblePermittedWidgets.length === 0 ? (
        <Card>
          <CardContent className="px-6 py-10 text-center text-sm text-text-secondary">
            Tài khoản hiện tại không có quyền xem số liệu doanh thu chi tiết.
          </CardContent>
        </Card>
      ) : fetchPlan.isScopedWaitingForOrg ? (
        <CoreAnalyticsSkeleton showForecastCard={canViewForecast} />
      ) : fetchPlan.isScopedUnassigned ? (
        <Card data-testid="dashboard-scoped-unassigned-notice">
          <CardContent className="flex flex-col items-center justify-center gap-2.5 px-6 py-10 text-center">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-primary-soft text-primary">
              <Info className="h-5 w-5" aria-hidden="true" />
            </div>
            <h2 className="text-base font-semibold text-on-surface">
              Tài khoản chưa được gán đơn vị chi nhánh hoạt động
            </h2>
            <p className="max-w-lg text-sm leading-relaxed text-text-secondary">
              Tài khoản đang áp dụng chế độ phân quyền theo đơn vị. Vui lòng liên hệ
              quản trị viên để được cấp quyền truy cập chi nhánh trước khi xem số liệu
              kinh doanh, dự báo và khuyến nghị vận hành.
            </p>
          </CardContent>
        </Card>
      ) : isCoreInitialLoading ? (
        <CoreAnalyticsSkeleton showForecastCard={canViewForecast} />
      ) : (
        <div className="space-y-4">
          {scopedSalesUnmappedNote ? (
            <div
              role="status"
              data-testid="dashboard-scoped-unmapped-notice"
              className="flex items-center gap-2.5 rounded-xl border border-border bg-surface px-4 py-3 text-xs text-text-secondary"
            >
              <Info className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
              <span>{scopedSalesUnmappedNote}</span>
            </div>
          ) : null}

          {canViewAnalytics && metricsStatus === "error" && metricsError ? (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-danger-border bg-danger-bg/70 px-4 py-3 text-xs text-danger-text"
            >
              <span>{metricsError}</span>
              <Button
                variant="outline"
                size="sm"
                onClick={() =>
                  void fetchCoreAsync(appliedFilters, {
                    showLoading: !metricsResult,
                  })
                }
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          ) : null}

          {canViewAnalytics &&
          analyticsStatus === "error" &&
          analyticsError &&
          analyticsError !== metricsError ? (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-danger-border bg-danger-bg/70 px-4 py-3 text-xs text-danger-text"
            >
              <span>{analyticsError}</span>
              <Button
                variant="outline"
                size="sm"
                onClick={() =>
                  void fetchCoreAsync(appliedFilters, {
                    showLoading: !analytics,
                  })
                }
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          ) : null}

          {isEmptyUnfilteredAnalytics ? (
            <Card>
              <CardContent className="flex flex-col items-center justify-center px-6 py-12 text-center">
                <Database
                  className="h-10 w-10 text-text-muted"
                  strokeWidth={1.5}
                  aria-hidden="true"
                />
                <h2 className="mt-3 text-base font-semibold text-on-surface">
                  Chưa có dữ liệu giao dịch
                </h2>
                <p className="mt-1 max-w-md text-sm text-text-secondary">
                  Hệ thống chưa ghi nhận giao dịch nào trong kỳ hiện tại.
                </p>
              </CardContent>
            </Card>
          ) : null}

          {useStructuredExecutiveView ? (
            <>
              <section
                aria-label="Bàn điều hành cốt lõi"
                data-testid="dashboard-customizable-grid"
                className="space-y-4"
              >
                {/* Dải 3: Cụm 6 KPI điều hành săn chắc 1 hàng ngang (D04) */}
                {renderStructuredWidgetCell("kpi_summary_strip", "w-full")}

                {/* Dải 4: Trọng tâm Biểu đồ Xu hướng lớn (8 cột) + Cơ cấu Danh mục (4 cột) */}
                {hasVisibleTrendChart || hasVisibleCategoryCard ? (
                  <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-12">
                    {renderStructuredWidgetCell(
                      "revenue_trend_chart",
                      hasVisibleCategoryCard
                        ? "min-w-0 xl:col-span-8"
                        : "min-w-0 xl:col-span-12",
                    )}
                    {renderStructuredWidgetCell(
                      "category_breakdown",
                      hasVisibleTrendChart
                        ? "min-w-0 xl:col-span-4"
                        : "min-w-0 xl:col-span-12",
                    )}
                  </div>
                ) : null}

                {/* Dải 5: Top sản phẩm bán chạy (7 cột) + Hàng đợi Việc cần xử lý & Tín hiệu dự báo (5 cột) */}
                {hasVisibleTopProducts || showExecutiveActionQueue ? (
                  <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-12">
                    {renderStructuredWidgetCell(
                      "top_products_table",
                      showExecutiveActionQueue
                        ? "min-w-0 xl:col-span-7"
                        : "min-w-0 xl:col-span-12",
                    )}

                    {showExecutiveActionQueue ? (
                      <div
                        data-testid="dashboard-widget-cell-priority_recommendations"
                        data-widget-id="priority_recommendations"
                        className={cn(
                          "min-w-0",
                          hasVisibleTopProducts
                            ? "xl:col-span-5"
                            : "xl:col-span-12",
                        )}
                      >
                        <ExecutiveActionQueueCard
                          showPrioritySection={showPriorityQueuePart}
                          showAnomalySection={showAnomalyQueuePart}
                          showForecastSection={showForecastQueuePart}
                          decisionsStatus={decisionsStatus}
                          decisionsData={decisionsData}
                          decisionsError={decisionsError}
                          onRetryDecisions={() => {
                            reloadDecisions();
                            if (fetchPlan.shouldFetchTier2Tasks) {
                              void fetchTasksAsync(appliedFilters.locationId);
                            }
                            if (fetchPlan.shouldFetchTier2DecisionOverview) {
                              void fetchDecisionOverviewAsync(
                                appliedFilters.locationId,
                              );
                            }
                            if (fetchPlan.shouldFetchTier2Replenishment) {
                              void fetchReplenishmentOverviewAsync(
                                appliedFilters.locationId,
                              );
                            }
                          }}
                          tasksData={tasksData}
                          decisionOverview={decisionOverviewData}
                          replenishmentOverview={replenishmentOverviewData}
                          anomaliesStatus={anomaliesStatus}
                          anomaliesData={anomaliesData}
                          anomaliesError={anomaliesError}
                          anomaliesHref={buildAnomaliesHrefFromDashboardFilters(
                            appliedFilters,
                          )}
                          onRetryAnomalies={() => {
                            if (fetchPlan.shouldFetchTier2Anomalies) {
                              void fetchAnomaliesAsync(appliedFilters, {
                                showLoading: true,
                              });
                            }
                          }}
                          forecastStatus={forecastWidgetStatus}
                          forecastStatusData={forecastStatusData}
                          forecastData={forecastData}
                          scopedForecast={scopedRevenueForecast}
                          forecastMonitoring={forecastMonitoringData}
                          selectedHorizon={dashboardForecastHorizon}
                          onHorizonChange={setDashboardForecastHorizon}
                          selectedCategory={appliedFilters.category}
                          selectedProductLabel={selectedProdLabelForExec}
                          selectedLocationLabel={selectedLocLabelForExec}
                          isCategoryFiltered={
                            isLegacyForecastBlockedByFilter ||
                            appliedFilters.grain !== "day"
                          }
                          isUnsupportedSubFilter={
                            !isSupportedScopedForecastFilter
                          }
                          unsupportedReasonVi={
                            resolvedForecastTarget.unsupportedReasonVi
                          }
                          forecastingHref={buildForecastingHrefFromDashboardFilters(
                            appliedFilters,
                            dashboardForecastHorizon,
                            undefined,
                            availableMaxDate,
                          )}
                          forecastError={forecastError}
                          onRetryForecast={reloadForecast}
                          canViewAlerts={canViewAlerts}
                          canManageAlerts={canManageAlerts}
                          canViewDecisions={canViewDecisions}
                          canViewInventory={canViewInventory}
                          suppressGlobalAlerts={
                            locationAccessMode === "SCOPED" ||
                            Boolean(analyticsError) ||
                            Boolean(metricsError)
                          }
                          selectedLocationId={appliedFilters.locationId}
                          scenariosHref={
                            canViewScenarios ? dashboardScenarioHref : undefined
                          }
                        />
                      </div>
                    ) : null}
                  </div>
                ) : null}
              </section>

              {/* Dải 6: Khu vực Phân tích chuyên sâu theo Tab (Lazy-load theo nhu cầu) */}
              {totalDeepBlocks > 0 ? (
                <section
                  aria-label="Phân tích và vận hành chuyên sâu"
                  data-testid="dashboard-deep-workspace"
                  className="space-y-3.5 border-t border-border pt-4"
                >
                  <div className="flex flex-col gap-2.5 lg:flex-row lg:items-center lg:justify-between">
                    <div>
                      <h2 className="text-sm font-semibold text-on-surface">
                        Phân tích chuyên sâu theo nghiệp vụ
                      </h2>
                      <p className="text-xs text-text-muted">
                        Dữ liệu chuyên sâu được tải tức thì khi mở từng nhóm nghiệp vụ
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      <div
                        role="tablist"
                        aria-label="Nhóm phân tích chuyên sâu"
                        data-testid="dashboard-deep-section-tabs"
                        className="flex flex-wrap items-center gap-1 rounded-xl border border-border bg-surface p-1 shadow-[0_1px_2px_rgba(16,42,67,0.04)]"
                      >
                        {deepTabs.map((tab) => {
                          const Icon = tab.icon;
                          const active = openDeepTab === tab.key;
                          return (
                            <button
                              key={tab.key}
                              type="button"
                              role="tab"
                              id={`deep-tab-${tab.key}`}
                              aria-selected={active}
                              aria-controls={`deep-panel-${tab.key}`}
                              data-testid={`dashboard-deep-tab-${tab.key}`}
                              onClick={() =>
                                setActiveDeepTab((prev) =>
                                  prev === tab.key ? null : tab.key,
                                )
                              }
                              className={cn(
                                "inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                                active
                                  ? "bg-primary text-white shadow-xs"
                                  : "text-text-secondary hover:bg-neutral hover:text-on-surface",
                              )}
                            >
                              <Icon
                                className="h-3.5 w-3.5 shrink-0"
                                aria-hidden="true"
                              />
                              <span>{tab.label}</span>
                              <span
                                className={cn(
                                  "rounded-full px-1.5 py-0.25 text-[10px] font-semibold tabular-nums",
                                  active
                                    ? "bg-white/20 text-white"
                                    : "bg-surface-subtle text-text-secondary",
                                )}
                              >
                                {tab.count}
                              </span>
                            </button>
                          );
                        })}

                        {deepTabs.length > 1 ? (
                          <button
                            type="button"
                            role="tab"
                            id="deep-tab-all"
                            aria-selected={openDeepTab === "all"}
                            aria-controls="deep-panel-all"
                            data-testid="dashboard-deep-tab-all"
                            onClick={() =>
                              setActiveDeepTab((prev) =>
                                prev === "all" ? null : "all",
                              )
                            }
                            className={cn(
                              "inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                              openDeepTab === "all"
                                ? "bg-navy-900 text-white shadow-xs"
                                : "text-text-secondary hover:bg-neutral hover:text-on-surface",
                            )}
                          >
                            <LayoutGrid
                              className="h-3.5 w-3.5 shrink-0"
                              aria-hidden="true"
                            />
                            <span>Tất cả ({totalDeepBlocks})</span>
                          </button>
                        ) : null}
                      </div>

                      {openDeepTab !== null ? (
                        <button
                          type="button"
                          onClick={() => setActiveDeepTab(null)}
                          className="inline-flex h-8 cursor-pointer items-center gap-1 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-text-secondary transition-colors hover:bg-surface-subtle hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Thu gọn</span>
                        </button>
                      ) : null}
                    </div>
                  </div>

                  {openDeepTab === null ? (
                    <div className="rounded-xl border border-dashed border-border bg-surface/65 px-4 py-2.5 text-xs text-text-secondary">
                      Chọn một tab bên trên (như{" "}
                      <strong className="font-semibold text-on-surface">
                        {deepTabs[0]?.label}
                      </strong>
                      ) để mở các khối phân tích chuyên sâu theo nhu cầu.
                    </div>
                  ) : (
                    <div
                      role="tabpanel"
                      id={`deep-panel-${openDeepTab}`}
                      aria-labelledby={`deep-tab-${openDeepTab}`}
                      className="space-y-4"
                    >
                      {openDeepTab === "goals" || openDeepTab === "all" ? (
                        <div className="space-y-4">
                          {(isWidgetVisible("target_progress") ||
                            isWidgetVisible("variance_drivers")) &&
                          canViewAnalytics ? (
                            <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-12">
                              {renderStructuredWidgetCell(
                                "target_progress",
                                isWidgetVisible("variance_drivers")
                                  ? "lg:col-span-6"
                                  : "lg:col-span-12",
                              )}
                              {renderStructuredWidgetCell(
                                "variance_drivers",
                                isWidgetVisible("target_progress")
                                  ? "lg:col-span-6"
                                  : "lg:col-span-12",
                              )}
                            </div>
                          ) : null}
                          {renderStructuredWidgetCell(
                            "branch_performance",
                            "w-full",
                          )}
                        </div>
                      ) : null}

                      {openDeepTab === "operations" || openDeepTab === "all" ? (
                        <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-12">
                          {renderStructuredWidgetCell(
                            "inventory_operations",
                            isWidgetVisible("data_quality_summary") &&
                              canViewDataQuality
                              ? "xl:col-span-7"
                              : "xl:col-span-12",
                          )}
                          {renderStructuredWidgetCell(
                            "data_quality_summary",
                            isWidgetVisible("inventory_operations") &&
                              canViewInventory
                              ? "xl:col-span-5"
                              : "xl:col-span-12",
                          )}
                        </div>
                      ) : null}

                      {extraNonCoreWidgets.length > 0 ? (
                        <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-12">
                          {extraNonCoreWidgets.map((w) =>
                            renderStructuredWidgetCell(
                              w.widget_id,
                              getWidgetColSpanClass(w.size),
                            ),
                          )}
                        </div>
                      ) : null}
                    </div>
                  )}
                </section>
              ) : null}
            </>
          ) : (
            <>
              {inlineCustomize ? (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-primary/40 bg-primary-soft/35 px-4 py-2.5 text-xs text-on-surface">
                  <span>
                    Đang bật chế độ sắp xếp trên trang: kéo thả thanh tiêu đề khối,
                    nhấn nút <strong>Lên / Xuống</strong> hoặc dùng phím tắt{" "}
                    <strong>Alt + ↑/↓</strong>. Nhấn{" "}
                    <strong>Lưu bố cục</strong> để ghi nhận phiên bản mới.
                  </span>
                  <div className="flex items-center gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => setInlineCustomize(false)}
                    >
                      <span>Xong</span>
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      onClick={() => {
                        setBuilderTab("widgets");
                        setBuilderOpen(true);
                      }}
                    >
                      <span>Lưu bố cục</span>
                    </Button>
                  </div>
                </div>
              ) : null}

              <section
                aria-label="Bàn điều hành tùy biến"
                data-testid="dashboard-customizable-grid"
                className="grid grid-cols-1 items-start gap-5 lg:grid-cols-12"
              >
                {visiblePermittedWidgets.map((placement, visibleIdx) => {
                  const content = renderWidgetContent(placement.widget_id);
                  if (content === null) {
                    return null;
                  }
                  const meta = catalogMap.get(placement.widget_id);
                  const widgetTitle =
                    meta?.title ?? WIDGET_TITLES_FALLBACK_VI[placement.widget_id];
                  const allowedSizes = meta?.allowed_sizes ?? [placement.size];

                  return (
                    <div
                      key={placement.widget_id}
                      data-testid={`dashboard-widget-cell-${placement.widget_id}`}
                      data-widget-id={placement.widget_id}
                      data-widget-size={placement.size}
                      onDragOver={
                        inlineCustomize
                          ? (event) => {
                              event.preventDefault();
                              if (inlineDragOverId !== placement.widget_id) {
                                setInlineDragOverId(placement.widget_id);
                              }
                            }
                          : undefined
                      }
                      onDragLeave={
                        inlineCustomize
                          ? () => {
                              if (inlineDragOverId === placement.widget_id) {
                                setInlineDragOverId(null);
                              }
                            }
                          : undefined
                      }
                      onDrop={
                        inlineCustomize
                          ? (event) => {
                              event.preventDefault();
                              if (
                                inlineDragId &&
                                inlineDragId !== placement.widget_id
                              ) {
                                handleReorderWidget(
                                  inlineDragId,
                                  placement.widget_id,
                                );
                              }
                              setInlineDragId(null);
                              setInlineDragOverId(null);
                            }
                          : undefined
                      }
                      onKeyDown={
                        inlineCustomize
                          ? (event) => {
                              if (event.altKey && event.key === "ArrowUp") {
                                event.preventDefault();
                                handleInlineMoveWidget(placement.widget_id, "up");
                              } else if (
                                event.altKey &&
                                event.key === "ArrowDown"
                              ) {
                                event.preventDefault();
                                handleInlineMoveWidget(
                                  placement.widget_id,
                                  "down",
                                );
                              }
                            }
                          : undefined
                      }
                      className={cn(
                        "flex min-w-0 flex-col gap-2",
                        getWidgetColSpanClass(placement.size),
                        inlineCustomize &&
                          inlineDragOverId === placement.widget_id &&
                          "rounded-2xl ring-2 ring-primary ring-offset-2",
                      )}
                    >
                      {inlineCustomize ? (
                        <div
                          draggable
                          tabIndex={0}
                          onDragStart={() => setInlineDragId(placement.widget_id)}
                          onDragEnd={() => {
                            setInlineDragId(null);
                            setInlineDragOverId(null);
                          }}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-dashed border-primary/50 bg-surface px-3 py-1.5 text-xs shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          <span className="inline-flex items-center gap-1.5 font-semibold text-on-surface">
                            <GripVertical
                              className="h-3.5 w-3.5 shrink-0 cursor-grab text-primary"
                              aria-hidden="true"
                            />
                            <span>
                              {visibleIdx + 1}. {widgetTitle}
                            </span>
                          </span>

                          <div className="flex flex-wrap items-center gap-1">
                            {allowedSizes.length > 1
                              ? allowedSizes.map((sz) => (
                                  <button
                                    key={sz}
                                    type="button"
                                    data-testid={`inline-size-${placement.widget_id}-${sz}`}
                                    onClick={() =>
                                      handleChangeWidgetSize(
                                        placement.widget_id,
                                        sz,
                                      )
                                    }
                                    className={cn(
                                      "cursor-pointer rounded border px-1.5 py-0.5 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                                      placement.size === sz
                                        ? "border-primary bg-primary-soft text-primary"
                                        : "border-border bg-surface text-text-secondary hover:bg-surface-subtle",
                                    )}
                                  >
                                    {WIDGET_SIZE_LABELS_VI[sz]}
                                  </button>
                                ))
                              : null}

                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              data-testid={`inline-move-up-${placement.widget_id}`}
                              disabled={visibleIdx === 0}
                              onClick={() =>
                                handleInlineMoveWidget(placement.widget_id, "up")
                              }
                              aria-label={`Đưa khối ${widgetTitle} lên trên`}
                            >
                              <ArrowUp className="h-3.5 w-3.5" aria-hidden="true" />
                            </Button>

                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              data-testid={`inline-move-down-${placement.widget_id}`}
                              disabled={
                                visibleIdx === visiblePermittedWidgets.length - 1
                              }
                              onClick={() =>
                                handleInlineMoveWidget(
                                  placement.widget_id,
                                  "down",
                                )
                              }
                              aria-label={`Đưa khối ${widgetTitle} xuống dưới`}
                            >
                              <ArrowDown
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                            </Button>

                            <Button
                              type="button"
                              size="sm"
                              variant="ghost"
                              data-testid={`inline-hide-${placement.widget_id}`}
                              disabled={visiblePermittedWidgets.length <= 1}
                              onClick={() =>
                                handleToggleWidgetVisible(
                                  placement.widget_id,
                                  false,
                                )
                              }
                              aria-label={`Ẩn khối ${widgetTitle}`}
                            >
                              <EyeOff className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Ẩn</span>
                            </Button>
                          </div>
                        </div>
                      ) : null}

                      <div className="min-w-0 flex-1">{content}</div>
                    </div>
                  );
                })}
              </section>
            </>
          )}
        </div>
      )}

      <MetricDefinitionsDrawer
        open={definitionsOpen}
        onClose={() => setDefinitionsOpen(false)}
      />

      <DashboardBuilderDrawer
        open={builderOpen}
        activeTab={builderTab}
        onTabChange={setBuilderTab}
        onClose={() => setBuilderOpen(false)}
        canShare={effectiveCanShare}
        activeLayoutCode={activeLayoutCode}
        widgets={effectiveActiveWidgets}
        widgetCatalog={activeWidgetCatalog}
        rolePresets={workspace?.role_presets ?? []}
        savedLayouts={workspace?.saved_layouts ?? []}
        snapshots={workspace?.snapshots ?? []}
        shareableUsers={workspace?.shareable_users ?? []}
        isBusy={builderBusy}
        feedback={builderFeedback}
        onMoveWidget={handleDrawerMoveWidget}
        onReorderWidget={handleReorderWidget}
        onToggleWidgetVisible={handleToggleWidgetVisible}
        onChangeWidgetSize={handleChangeWidgetSize}
        onSelectLayoutCode={handleSelectLayoutCode}
        onResetDefault={handleResetDefaultDashboard}
        onSaveNewLayout={handleSaveNewLayout}
        onUpdateLayout={handleUpdateLayout}
        onDeleteLayout={handleDeleteLayout}
        onCreateSnapshot={handleCreateSnapshot}
        onOpenSnapshot={handleOpenSnapshot}
        onDeleteSnapshot={handleDeleteSnapshot}
      />

      <DashboardSnapshotModal
        snapshot={openSnapshot}
        shareableUsers={workspace?.shareable_users ?? []}
        isUpdatingAcl={isUpdatingSnapshotAcl}
        onClose={() => setOpenSnapshot(null)}
        onUpdateAcl={handleUpdateSnapshotAcl}
      />
    </div>
  );
}
