"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  BarChart3,
  BookmarkPlus,
  CalendarRange,
  ChevronLeft,
  ChevronRight,
  Clock,
  Download,
  FileSpreadsheet,
  Filter,
  History,
  Layers,
  Loader2,
  Mail,
  Play,
  Printer,
  RefreshCw,
  RotateCcw,
  Save,
  Search,
  Trash2,
} from "lucide-react";
import { buildAnalyticsHrefFromDashboardFilters } from "@/components/dashboard/dashboard-helpers";
import { EmbeddedReportAiPanel } from "@/components/reports/embedded-report-ai-panel";
import {
  buildFilterSummaryText,
  formatDeliveryStatusLabel,
  formatExportStatusLabel,
  formatProviderReadinessLabel,
  formatReportSnapshotLabelVi,
  formatTriggerTypeLabel,
  getExportStatusVariant,
  INVENTORY_PRODUCT_STATUS_OPTIONS,
  INVENTORY_STOCK_FILTER_OPTIONS,
  isSalesScopedReportType,
  REPORT_COMPARE_MODE_OPTIONS,
  REPORT_MARGIN_BAND_OPTIONS,
  REPORT_PERIOD_GRAIN_OPTIONS,
  REPORT_TYPE_DEFINITIONS,
} from "@/components/reports/report-helpers";
import {
  MultiBranchReportChart,
  PrintableReportDocument,
  ReportDataTable,
  ReportSummaryStrip,
} from "@/components/reports/report-preview-panels";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ApiClientError,
  createJobSchedule,
  createReportTemplate,
  deleteReportTemplate,
  downloadReportCsv,
  downloadReportExportArtifact,
  downloadReportXlsx,
  enqueueReportExport,
  fetchOrgLocations,
  fetchReportPreview,
  fetchReportsWorkspace,
  triggerJobScheduleNow,
  triggerReportEmailDelivery,
  updateJobSchedule,
  updateReportDeliveryPolicy,
  updateReportTemplate,
  type ReportQueryOptions,
} from "@/lib/api/client";
import {
  formatDateTimeVi,
  formatDateVi,
  formatFileSizeVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  ReportTrendAiRequestPayload,
  ReportTrendAiResponse,
  ReportTrendAnalysisMode,
} from "@/types/ai";
import type { MetricCompareMode } from "@/types/metrics";
import type { OrgLocationItem } from "@/types/organization";
import type {
  ReportExportFormat,
  ReportExportRunItem,
  ReportFilterState,
  ReportMarginBandFilter,
  ReportPeriodGrain,
  ReportPreviewResponse,
  ReportProductStatusFilter,
  ReportStockLevelFilter,
  ReportsWorkspaceResponse,
  ReportsWorkspaceTab,
  ReportTemplateItem,
  ReportType,
} from "@/types/reports";

export interface ReportsViewProps {
  canViewSalesReports: boolean;
  canViewOrg?: boolean;
  canViewCost?: boolean;
  canViewDataQuality?: boolean;
  canViewInventoryReport: boolean;
  canViewForecastReport: boolean;
  canManageReports?: boolean;
  canViewJobs?: boolean;
  canManageJobs?: boolean;
  canUseAi: boolean;
  isScopedBranch?: boolean;
}

interface FilterFormValues {
  startDate: string;
  endDate: string;
  category: string;
  channel: string;
  productId: string;
  locationId: string;
  location: string;
  grain: ReportPeriodGrain;
  compareMode: MetricCompareMode;
  stockLevel: ReportStockLevelFilter;
  status: ReportProductStatusFilter;
  marginBand: ReportMarginBandFilter;
  q: string;
}

const EMPTY_FILTERS: FilterFormValues = {
  startDate: "",
  endDate: "",
  category: "",
  channel: "",
  productId: "",
  locationId: "",
  location: "",
  grain: "month",
  compareMode: "none",
  stockLevel: "ALL",
  status: "ALL",
  marginBand: "ALL",
  q: "",
};

const PAGE_SIZE = 25;

function normalizeFormFilters(
  reportType: ReportType,
  raw: FilterFormValues,
): FilterFormValues {
  if (reportType === "executive_overview") {
    return {
      ...EMPTY_FILTERS,
      startDate: raw.startDate.trim(),
      endDate: raw.endDate.trim(),
      category: raw.category.trim(),
      channel: raw.channel.trim(),
      productId: raw.productId.trim(),
      locationId: raw.locationId.trim(),
      compareMode: raw.compareMode,
    };
  }
  if (reportType === "multi_branch_consolidated") {
    return {
      ...EMPTY_FILTERS,
      startDate: raw.startDate.trim(),
      endDate: raw.endDate.trim(),
      category: raw.category.trim(),
      channel: raw.channel.trim(),
      locationId: raw.locationId.trim(),
      compareMode: raw.compareMode,
    };
  }
  if (reportType === "branch_profitability") {
    return {
      ...EMPTY_FILTERS,
      startDate: raw.startDate.trim(),
      endDate: raw.endDate.trim(),
      category: raw.category.trim(),
      channel: raw.channel.trim(),
      productId: raw.productId.trim(),
      locationId: raw.locationId.trim(),
      marginBand: raw.marginBand,
      q: raw.q.trim(),
    };
  }
  if (reportType === "daily_revenue") {
    return {
      ...EMPTY_FILTERS,
      startDate: raw.startDate.trim(),
      endDate: raw.endDate.trim(),
      category: raw.category.trim(),
      channel: raw.channel.trim(),
      productId: raw.productId.trim(),
      locationId: raw.locationId.trim(),
    };
  }
  if (reportType === "period_revenue") {
    return {
      ...EMPTY_FILTERS,
      startDate: raw.startDate.trim(),
      endDate: raw.endDate.trim(),
      category: raw.category.trim(),
      channel: raw.channel.trim(),
      productId: raw.productId.trim(),
      locationId: raw.locationId.trim(),
      grain: raw.grain === "week" ? "week" : "month",
      compareMode: raw.compareMode,
    };
  }
  if (reportType === "product_performance") {
    return {
      ...EMPTY_FILTERS,
      startDate: raw.startDate.trim(),
      endDate: raw.endDate.trim(),
      category: raw.category.trim(),
      channel: raw.channel.trim(),
      productId: raw.productId.trim(),
      locationId: raw.locationId.trim(),
      q: raw.q.trim(),
    };
  }
  if (reportType === "store_performance") {
    return {
      ...EMPTY_FILTERS,
      startDate: raw.startDate.trim(),
      endDate: raw.endDate.trim(),
      category: raw.category.trim(),
      channel: raw.channel.trim(),
      productId: raw.productId.trim(),
      locationId: raw.locationId.trim(),
      compareMode: raw.compareMode,
    };
  }
  if (reportType === "variance_comparison") {
    return {
      ...EMPTY_FILTERS,
      startDate: raw.startDate.trim(),
      endDate: raw.endDate.trim(),
      category: raw.category.trim(),
      channel: raw.channel.trim(),
      productId: raw.productId.trim(),
      locationId: raw.locationId.trim(),
      compareMode:
        raw.compareMode === "none" ? "previous_period" : raw.compareMode,
    };
  }
  if (reportType === "current_inventory") {
    return {
      ...EMPTY_FILTERS,
      category: raw.category.trim(),
      location: raw.location.trim(),
      stockLevel: raw.stockLevel,
      status: raw.status,
      q: raw.q.trim(),
    };
  }
  return { ...EMPTY_FILTERS };
}

function areFiltersEqual(
  reportType: ReportType,
  a: FilterFormValues,
  b: FilterFormValues,
): boolean {
  const na = normalizeFormFilters(reportType, a);
  const nb = normalizeFormFilters(reportType, b);
  return (
    na.startDate === nb.startDate &&
    na.endDate === nb.endDate &&
    na.category === nb.category &&
    na.channel === nb.channel &&
    na.productId === nb.productId &&
    na.locationId === nb.locationId &&
    na.location === nb.location &&
    na.grain === nb.grain &&
    na.compareMode === nb.compareMode &&
    na.stockLevel === nb.stockLevel &&
    na.status === nb.status &&
    na.marginBand === nb.marginBand &&
    na.q === nb.q
  );
}

function formFiltersToApiState(
  reportType: ReportType,
  raw: FilterFormValues,
): Partial<ReportFilterState> {
  const n = normalizeFormFilters(reportType, raw);
  return {
    start_date: n.startDate || null,
    end_date: n.endDate || null,
    category: n.category || null,
    channel: n.channel || null,
    product_id: n.productId || null,
    location_id: n.locationId || null,
    location: n.location || null,
    grain: reportType === "period_revenue" ? n.grain : null,
    compare_mode:
      reportType === "multi_branch_consolidated" ||
      reportType === "period_revenue" ||
      reportType === "store_performance" ||
      reportType === "variance_comparison"
        ? n.compareMode
        : "none",
    stock_level: reportType === "current_inventory" ? n.stockLevel : "ALL",
    status: reportType === "current_inventory" ? n.status : "ALL",
    margin_band:
      reportType === "branch_profitability" ? n.marginBand : "ALL",
    q:
      reportType === "product_performance" ||
      reportType === "branch_profitability" ||
      reportType === "current_inventory"
        ? n.q || null
        : null,
  };
}

function apiStateToFormFilters(
  reportType: ReportType,
  state: ReportFilterState,
): FilterFormValues {
  return normalizeFormFilters(reportType, {
    startDate: state.start_date ?? "",
    endDate: state.end_date ?? "",
    category: state.category ?? "",
    channel: state.channel ?? "",
    productId: state.product_id ?? "",
    locationId: state.location_id ?? "",
    location: state.location ?? "",
    grain: state.grain === "week" ? "week" : "month",
    compareMode: state.compare_mode ?? "none",
    stockLevel: state.stock_level ?? "ALL",
    status: state.status ?? "ALL",
    marginBand: state.margin_band ?? "ALL",
    q: state.q ?? "",
  });
}

function triggerBrowserDownload(blob: Blob, filename: string): void {
  const blobUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = blobUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
}

function parseInitialUrlState(
  params: URLSearchParams,
  permittedTypes: readonly ReportType[],
): {
  tab: ReportsWorkspaceTab;
  reportType: ReportType;
  filters: FilterFormValues;
} {
  const rawTab = params.get("tab");
  const tab: ReportsWorkspaceTab =
    rawTab === "templates" || rawTab === "history" ? rawTab : "preview";

  const rawType = params.get("report_type") as ReportType | null;
  const fallbackType: ReportType = permittedTypes[0] ?? "daily_revenue";
  const reportType: ReportType =
    rawType && permittedTypes.includes(rawType) ? rawType : fallbackType;

  const rawCompare = params.get("compare_mode");
  const compareMode: MetricCompareMode =
    rawCompare === "previous_period" || rawCompare === "same_period_last_year"
      ? rawCompare
      : "none";

  const rawGrain = params.get("grain");
  const grain: ReportPeriodGrain = rawGrain === "week" ? "week" : "month";

  const rawMarginBand = params.get("margin_band");
  const marginBand: ReportMarginBandFilter =
    rawMarginBand === "LOSS" ||
    rawMarginBand === "LOW_MARGIN" ||
    rawMarginBand === "HEALTHY_MARGIN" ||
    rawMarginBand === "HIGH_MARGIN" ||
    rawMarginBand === "MISSING_COST"
      ? rawMarginBand
      : "ALL";

  const filters = normalizeFormFilters(reportType, {
    ...EMPTY_FILTERS,
    startDate: params.get("start_date") ?? "",
    endDate: params.get("end_date") ?? "",
    category: params.get("category") ?? "",
    channel: params.get("channel") ?? "",
    productId: params.get("product_id") ?? "",
    locationId: params.get("location_id") ?? "",
    location: params.get("location") ?? "",
    grain,
    compareMode,
    marginBand,
    q: params.get("q") ?? "",
  });

  return { tab, reportType, filters };
}

function ReportTableSkeleton() {
  return (
    <div className="space-y-4" aria-label="Đang tải dữ liệu báo cáo">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
      </div>
      <Skeleton className="h-96 w-full rounded-xl" />
    </div>
  );
}

export function ReportsView({
  canViewSalesReports,
  canViewOrg = false,
  canViewCost = false,
  canViewDataQuality = false,
  canViewInventoryReport,
  canViewForecastReport,
  canManageReports = false,
  canViewJobs = false,
  canManageJobs = false,
  canUseAi,
  isScopedBranch = false,
}: ReportsViewProps) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const searchParamsString = searchParams.toString();

  const permittedReportTypes = useMemo(() => {
    return REPORT_TYPE_DEFINITIONS.filter((item) => {
      if (item.type === "executive_overview") {
        return canViewSalesReports;
      }
      if (item.type === "multi_branch_consolidated") {
        return canViewSalesReports && canViewOrg;
      }
      if (item.type === "branch_profitability") {
        return canViewSalesReports && canViewCost;
      }
      if (
        item.type === "daily_revenue" ||
        item.type === "period_revenue" ||
        item.type === "product_performance" ||
        item.type === "variance_comparison"
      ) {
        return canViewSalesReports;
      }
      if (item.type === "store_performance") {
        return canViewSalesReports && canViewOrg;
      }
      if (item.type === "data_quality_governance") {
        return canViewDataQuality;
      }
      if (item.type === "current_inventory") {
        return canViewInventoryReport;
      }
      return canViewForecastReport;
    });
  }, [
    canViewCost,
    canViewDataQuality,
    canViewForecastReport,
    canViewInventoryReport,
    canViewOrg,
    canViewSalesReports,
  ]);

  const permittedTypeList = useMemo(
    () => permittedReportTypes.map((i) => i.type),
    [permittedReportTypes],
  );

  const initialParsed = useMemo(
    () =>
      parseInitialUrlState(
        new URLSearchParams(searchParamsString),
        permittedTypeList,
      ),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  );

  const [activeTab, setActiveTab] = useState<ReportsWorkspaceTab>(
    initialParsed.tab,
  );
  const [reportType, setReportType] = useState<ReportType>(
    initialParsed.reportType,
  );
  const [draftFilters, setDraftFilters] = useState<FilterFormValues>(
    initialParsed.filters,
  );
  const [appliedFilters, setAppliedFilters] = useState<FilterFormValues>(
    initialParsed.filters,
  );
  const [page, setPage] = useState(1);

  const [data, setData] = useState<ReportPreviewResponse | null>(null);
  const [loading, setLoading] = useState(() => permittedReportTypes.length > 0);
  const [errorMessage, setErrorMessage] = useState("");
  const [validationWarning, setValidationWarning] = useState("");
  const [actionMessage, setActionMessage] = useState("");
  const [actionError, setActionError] = useState("");
  const [reloadNonce, setReloadNonce] = useState(0);

  const [isDownloadingXlsx, setIsDownloadingXlsx] = useState(false);
  const [isDownloadingCsv, setIsDownloadingCsv] = useState(false);
  const [isQueueingExport, setIsQueueingExport] = useState(false);
  const [isPreparingPrint, setIsPreparingPrint] = useState(false);
  const [printPayload, setPrintPayload] =
    useState<ReportPreviewResponse | null>(null);
  const [pendingPrintTrigger, setPendingPrintTrigger] = useState(false);

  const [orgLocations, setOrgLocations] = useState<OrgLocationItem[]>([]);
  const locationNameById = useMemo(() => {
    const map = new Map<string, string>();
    for (const loc of orgLocations) {
      map.set(loc.location_id, loc.location_name);
    }
    return map;
  }, [orgLocations]);

  // Workspace state (templates, export history, schedules, delivery policy)
  const [workspace, setWorkspace] = useState<ReportsWorkspaceResponse | null>(
    null,
  );
  const [workspaceLoading, setWorkspaceLoading] = useState(true);
  const [workspaceError, setWorkspaceError] = useState("");
  const [activeTemplateId, setActiveTemplateId] = useState<string>("");

  // Template create / update form state
  const [editingTemplate, setEditingTemplate] =
    useState<ReportTemplateItem | null>(null);
  const [tplName, setTplName] = useState("");
  const [tplDescription, setTplDescription] = useState("");
  const [tplFormat, setTplFormat] = useState<ReportExportFormat>("xlsx");
  const [tplShared, setTplShared] = useState(false);
  const [tplChangeNote, setTplChangeNote] = useState("");
  const [tplSaving, setTplSaving] = useState(false);
  const [tplFeedback, setTplFeedback] = useState("");
  const [tplError, setTplError] = useState("");
  const [expandedVersionTplId, setExpandedVersionTplId] = useState<string>("");

  // History / schedule / email delivery state
  const [downloadingRunId, setDownloadingRunId] = useState<string>("");
  const [schedName, setSchedName] = useState("");
  const [schedReportType, setSchedReportType] = useState<ReportType>(
    initialParsed.reportType,
  );
  const [schedFormat, setSchedFormat] = useState<ReportExportFormat>("xlsx");
  const [schedInterval, setSchedInterval] = useState<number>(1440);
  const [schedLocationId, setSchedLocationId] = useState<string>("");
  const [schedSaving, setSchedSaving] = useState(false);

  const [policyEnabled, setPolicyEnabled] = useState(false);
  const [policyRecipientsText, setPolicyRecipientsText] = useState("");
  const [policyRequireRows, setPolicyRequireRows] = useState(true);
  const [policyNotes, setPolicyNotes] = useState("");
  const [policySaving, setPolicySaving] = useState(false);
  const [policyFeedback, setPolicyFeedback] = useState("");
  const [policyError, setPolicyError] = useState("");

  const [selectedDeliveryExportId, setSelectedDeliveryExportId] =
    useState<string>("");
  const [deliveryRecipientInput, setDeliveryRecipientInput] = useState("");
  const [deliverySending, setDeliverySending] = useState(false);
  const [deliveryFeedback, setDeliveryFeedback] = useState("");
  const [deliveryError, setDeliveryError] = useState("");

  // Embedded AI Trend Analysis state (V5-P4: 0 passive LLM calls)
  const [trendAiResult, setTrendAiResult] =
    useState<ReportTrendAiResponse | null>(null);
  const [trendAiFingerprint, setTrendAiFingerprint] = useState("");
  const [includeTrendAiInPrint, setIncludeTrendAiInPrint] = useState(false);

  const requestSeqRef = useRef(0);

  const syncUrlState = useCallback(
    (
      nextTab: ReportsWorkspaceTab,
      nextType: ReportType,
      nextFilters: FilterFormValues,
    ) => {
      const params = new URLSearchParams();
      if (nextTab !== "preview") {
        params.set("tab", nextTab);
      }
      params.set("report_type", nextType);
      const norm = normalizeFormFilters(nextType, nextFilters);
      if (norm.startDate) params.set("start_date", norm.startDate);
      if (norm.endDate) params.set("end_date", norm.endDate);
      if (norm.category) params.set("category", norm.category);
      if (norm.channel) params.set("channel", norm.channel);
      if (norm.productId) params.set("product_id", norm.productId);
      if (norm.locationId) params.set("location_id", norm.locationId);
      if (norm.location) params.set("location", norm.location);
      if (nextType === "period_revenue" && norm.grain !== "month") {
        params.set("grain", norm.grain);
      }
      if (
        (nextType === "multi_branch_consolidated" ||
          nextType === "period_revenue" ||
          nextType === "store_performance" ||
          nextType === "variance_comparison") &&
        norm.compareMode !== "none"
      ) {
        params.set("compare_mode", norm.compareMode);
      }
      if (
        nextType === "branch_profitability" &&
        norm.marginBand !== "ALL"
      ) {
        params.set("margin_band", norm.marginBand);
      }
      if (norm.q) params.set("q", norm.q);
      const qs = params.toString();
      router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
    },
    [pathname, router],
  );

  const hasPendingFilterChanges = useMemo(
    () => !areFiltersEqual(reportType, draftFilters, appliedFilters),
    [reportType, draftFilters, appliedFilters],
  );

  const buildQueryOptions = useCallback(
    (
      targetType: ReportType,
      filters: FilterFormValues,
      targetPage: number,
      includeAllRows = false,
    ): ReportQueryOptions => {
      const n = normalizeFormFilters(targetType, filters);
      return {
        reportType: targetType,
        startDate: n.startDate || undefined,
        endDate: n.endDate || undefined,
        category: n.category || undefined,
        channel: n.channel || undefined,
        productId: n.productId || undefined,
        locationId: n.locationId || undefined,
        location: n.location || undefined,
        grain: targetType === "period_revenue" ? n.grain : undefined,
        compareMode:
          targetType === "executive_overview" ||
          targetType === "multi_branch_consolidated" ||
          targetType === "period_revenue" ||
          targetType === "store_performance" ||
          targetType === "variance_comparison"
            ? n.compareMode
            : undefined,
        stockLevel: targetType === "current_inventory" ? n.stockLevel : "ALL",
        status: targetType === "current_inventory" ? n.status : "ALL",
        marginBand:
          targetType === "branch_profitability" ? n.marginBand : "ALL",
        q: n.q || undefined,
        page: targetPage,
        pageSize: PAGE_SIZE,
        includeAllRows,
      };
    },
    [],
  );

  const loadWorkspaceAsync = useCallback(
    async (options?: { silent?: boolean }) => {
      if (!options?.silent) {
        setWorkspaceLoading(true);
      }
      setWorkspaceError("");
      try {
        const res = await fetchReportsWorkspace();
        setWorkspace(res);
        setPolicyEnabled(res.delivery_policy.is_enabled);
        setPolicyRecipientsText(
          res.delivery_policy.authorized_recipients.join(", "),
        );
        setPolicyRequireRows(res.delivery_policy.require_non_empty_rows);
        setPolicyNotes(res.delivery_policy.notes ?? "");
        setSelectedDeliveryExportId((prev) => {
          if (prev && res.export_runs.some((r) => r.export_id === prev)) {
            return prev;
          }
          const firstDone = res.export_runs.find(
            (r) => r.status === "SUCCEEDED" && r.has_download,
          );
          return firstDone?.export_id ?? "";
        });
      } catch (err) {
        setWorkspaceError(
          formatUserFacingError(
            err,
            "Không thể tải danh sách mẫu và lịch sử xuất báo cáo.",
          ),
        );
      } finally {
        setWorkspaceLoading(false);
      }
    },
    [],
  );

  useEffect(() => {
    const ctrl = new AbortController();
    fetchReportsWorkspace(ctrl.signal)
      .then((res) => {
        setWorkspace(res);
        setPolicyEnabled(res.delivery_policy.is_enabled);
        setPolicyRecipientsText(
          res.delivery_policy.authorized_recipients.join(", "),
        );
        setPolicyRequireRows(res.delivery_policy.require_non_empty_rows);
        setPolicyNotes(res.delivery_policy.notes ?? "");
        const firstDone = res.export_runs.find(
          (r) => r.status === "SUCCEEDED" && r.has_download,
        );
        setSelectedDeliveryExportId(firstDone?.export_id ?? "");
        setWorkspaceLoading(false);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setWorkspaceError(
          formatUserFacingError(
            err,
            "Không thể tải danh sách mẫu và lịch sử xuất báo cáo.",
          ),
        );
        setWorkspaceLoading(false);
      });
    return () => ctrl.abort();
  }, []);

  useEffect(() => {
    if (!canViewOrg) {
      return;
    }
    const ctrl = new AbortController();
    fetchOrgLocations(false, ctrl.signal)
      .then((res) => setOrgLocations(res.items))
      .catch(() => {});
    return () => ctrl.abort();
  }, [canViewOrg]);

  // Poll workspace automatically while queued/running background report jobs exist
  useEffect(() => {
    const hasPendingRuns = workspace?.export_runs.some(
      (r) => r.status === "QUEUED" || r.status === "RUNNING",
    );
    if (!hasPendingRuns) {
      return;
    }
    const timer = window.setInterval(() => {
      void loadWorkspaceAsync({ silent: true });
    }, 2500);
    return () => window.clearInterval(timer);
  }, [loadWorkspaceAsync, workspace?.export_runs]);

  useEffect(() => {
    if (permittedReportTypes.length === 0) {
      return;
    }

    const controller = new AbortController();
    const requestSeq = ++requestSeqRef.current;

    const loadPreview = async () => {
      setLoading(true);
      setErrorMessage("");

      try {
        const result = await fetchReportPreview(
          buildQueryOptions(reportType, appliedFilters, page),
          controller.signal,
        );
        if (controller.signal.aborted || requestSeq !== requestSeqRef.current) {
          return;
        }
        setData(result);
        setPrintPayload(result.pagination.total_pages <= 1 ? result : null);
        setLoading(false);
      } catch (error) {
        if (
          (error instanceof DOMException && error.name === "AbortError") ||
          controller.signal.aborted ||
          requestSeq !== requestSeqRef.current
        ) {
          return;
        }
        setErrorMessage(
          formatUserFacingError(
            error,
            "Không thể tải dữ liệu báo cáo. Vui lòng thử lại.",
          ),
        );
        setData(null);
        setLoading(false);
      }
    };

    void loadPreview();
    return () => controller.abort();
  }, [
    appliedFilters,
    buildQueryOptions,
    page,
    permittedReportTypes.length,
    reloadNonce,
    reportType,
  ]);

  useEffect(() => {
    if (!pendingPrintTrigger || !printPayload) {
      return;
    }
    let innerFrame = 0;
    const outerFrame = window.requestAnimationFrame(() => {
      innerFrame = window.requestAnimationFrame(() => {
        setPendingPrintTrigger(false);
        window.print();
      });
    });
    return () => {
      window.cancelAnimationFrame(outerFrame);
      if (innerFrame) {
        window.cancelAnimationFrame(innerFrame);
      }
    };
  }, [pendingPrintTrigger, printPayload]);

  const handleSwitchTab = (nextTab: ReportsWorkspaceTab) => {
    setActiveTab(nextTab);
    syncUrlState(nextTab, reportType, appliedFilters);
  };

  const handleSelectReportType = (nextType: ReportType) => {
    if (nextType === reportType) {
      return;
    }
    const defaults = normalizeFormFilters(nextType, EMPTY_FILTERS);
    setReportType(nextType);
    setDraftFilters(defaults);
    setAppliedFilters(defaults);
    setActiveTemplateId("");
    setPage(1);
    setValidationWarning("");
    setActionMessage("");
    setActionError("");
    setPrintPayload(null);
    setTrendAiResult(null);
    setTrendAiFingerprint("");
    setIncludeTrendAiInPrint(false);
    syncUrlState(activeTab, nextType, defaults);
  };

  const handleApplyFilters = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (
      isSalesScopedReportType(reportType) &&
      draftFilters.startDate &&
      draftFilters.endDate &&
      draftFilters.startDate > draftFilters.endDate
    ) {
      setValidationWarning("Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.");
      return;
    }
    const normalized = normalizeFormFilters(reportType, draftFilters);
    setValidationWarning("");
    setActionMessage("");
    setActionError("");
    setPrintPayload(null);
    setPage(1);
    setAppliedFilters(normalized);
    syncUrlState(activeTab, reportType, normalized);
  };

  const handleResetFilters = () => {
    const defaults = normalizeFormFilters(reportType, EMPTY_FILTERS);
    setValidationWarning("");
    setActionMessage("");
    setActionError("");
    setActiveTemplateId("");
    setPrintPayload(null);
    setPage(1);
    setDraftFilters(defaults);
    setAppliedFilters(defaults);
    syncUrlState(activeTab, reportType, defaults);
  };

  const handleDownloadXlsx = async () => {
    if (!data || isDownloadingXlsx || hasPendingFilterChanges) {
      return;
    }
    setIsDownloadingXlsx(true);
    setActionMessage("");
    setActionError("");
    try {
      const result = await downloadReportXlsx({
        ...buildQueryOptions(reportType, appliedFilters, 1),
        expectedSnapshotToken: data.snapshot_token,
        templateId: activeTemplateId || undefined,
        recordHistory: true,
      });
      triggerBrowserDownload(result.blob, result.filename);
      setActionMessage(
        `Đã tải tệp Excel ${result.filename} (${formatNumberVi(data.summary.total_rows)} dòng, kèm trang Thông tin đối chiếu).`,
      );
      void loadWorkspaceAsync({ silent: true });
    } catch (error) {
      if (
        error instanceof ApiClientError &&
        error.errorCode === "REPORT_SNAPSHOT_CHANGED"
      ) {
        setActionError(error.message);
      } else {
        setActionError(
          formatUserFacingError(
            error,
            "Không thể tải xuống tệp Excel lúc này. Vui lòng thử lại.",
          ),
        );
      }
    } finally {
      setIsDownloadingXlsx(false);
    }
  };

  const handleDownloadCsv = async () => {
    if (!data || isDownloadingCsv || hasPendingFilterChanges) {
      return;
    }
    setIsDownloadingCsv(true);
    setActionMessage("");
    setActionError("");
    try {
      const result = await downloadReportCsv({
        ...buildQueryOptions(reportType, appliedFilters, 1),
        expectedSnapshotToken: data.snapshot_token,
        templateId: activeTemplateId || undefined,
        recordHistory: true,
      });
      triggerBrowserDownload(result.blob, result.filename);
      setActionMessage(
        `Đã tải xuống tệp ${result.filename} (${formatNumberVi(data.summary.total_rows)} dòng).`,
      );
      void loadWorkspaceAsync({ silent: true });
    } catch (error) {
      if (
        error instanceof ApiClientError &&
        error.errorCode === "REPORT_SNAPSHOT_CHANGED"
      ) {
        setActionError(error.message);
      } else {
        setActionError(
          formatUserFacingError(
            error,
            "Không thể tải xuống tệp bảng tính lúc này. Vui lòng thử lại.",
          ),
        );
      }
    } finally {
      setIsDownloadingCsv(false);
    }
  };

  const handleEnqueueBackgroundExport = async (
    format: ReportExportFormat = "xlsx",
  ) => {
    if (isQueueingExport || hasPendingFilterChanges) {
      return;
    }
    setIsQueueingExport(true);
    setActionMessage("");
    setActionError("");
    try {
      const queued = await enqueueReportExport({
        report_type: reportType,
        export_format: format,
        template_id: activeTemplateId || null,
        filters: formFiltersToApiState(reportType, appliedFilters),
      });
      setActionMessage(
        `Đã đưa yêu cầu tạo tệp ${queued.export_format.toUpperCase()} vào hàng đợi nền (${queued.report_title}). Bạn có thể tải tệp tại thẻ Lịch sử xuất ngay khi hoàn tất.`,
      );
      await loadWorkspaceAsync({ silent: true });
    } catch (error) {
      setActionError(
        formatUserFacingError(
          error,
          "Không thể tạo tác vụ xuất báo cáo nền lúc này.",
        ),
      );
    } finally {
      setIsQueueingExport(false);
    }
  };

  const handlePrintPdf = async () => {
    if (!data || isPreparingPrint || hasPendingFilterChanges) {
      return;
    }
    setActionError("");
    setActionMessage("");

    if (
      printPayload &&
      printPayload.snapshot_token === data.snapshot_token &&
      printPayload.rows.length === data.summary.total_rows
    ) {
      setPendingPrintTrigger(true);
      return;
    }

    if (data.pagination.total_pages <= 1) {
      setPrintPayload(data);
      setPendingPrintTrigger(true);
      return;
    }

    setIsPreparingPrint(true);
    try {
      const fullData = await fetchReportPreview(
        buildQueryOptions(reportType, appliedFilters, 1, true),
      );
      if (fullData.snapshot_token !== data.snapshot_token) {
        setData(fullData);
      }
      setPrintPayload(fullData);
      setPendingPrintTrigger(true);
    } catch (error) {
      setActionError(
        formatUserFacingError(
          error,
          "Không thể chuẩn bị đầy đủ dữ liệu để in. Vui lòng thử thu hẹp bộ lọc hoặc tải tệp Excel.",
        ),
      );
    } finally {
      setIsPreparingPrint(false);
    }
  };

  const currentTrendFilterFingerprint = useMemo(
    () =>
      JSON.stringify({
        reportType,
        filters: normalizeFormFilters(reportType, appliedFilters),
        snapshotToken: data?.snapshot_token ?? "",
      }),
    [appliedFilters, data?.snapshot_token, reportType],
  );

  const buildTrendAiRequestPayload = useCallback(
    (
      mode: ReportTrendAnalysisMode,
      customQuestion?: string,
    ): ReportTrendAiRequestPayload => {
      const n = normalizeFormFilters(reportType, appliedFilters);
      return {
        report_type: reportType,
        start_date: isSalesScopedReportType(reportType)
          ? n.startDate || null
          : null,
        end_date: isSalesScopedReportType(reportType)
          ? n.endDate || null
          : null,
        category:
          isSalesScopedReportType(reportType) ||
          reportType === "current_inventory"
            ? n.category || null
            : null,
        channel: isSalesScopedReportType(reportType)
          ? n.channel || null
          : null,
        product_id: isSalesScopedReportType(reportType)
          ? n.productId || null
          : null,
        location_id: isSalesScopedReportType(reportType)
          ? n.locationId || null
          : null,
        location:
          reportType === "current_inventory" ? n.location || null : null,
        grain: reportType === "period_revenue" ? n.grain : null,
        compare_mode:
          reportType === "multi_branch_consolidated" ||
          reportType === "period_revenue" ||
          reportType === "store_performance" ||
          reportType === "variance_comparison"
            ? n.compareMode
            : "none",
        stock_level:
          reportType === "current_inventory" ? n.stockLevel : "ALL",
        status: reportType === "current_inventory" ? n.status : "ALL",
        margin_band:
          reportType === "branch_profitability" ? n.marginBand : "ALL",
        q:
          reportType === "product_performance" ||
          reportType === "branch_profitability" ||
          reportType === "current_inventory"
            ? n.q || null
            : null,
        analysis_mode: mode,
        custom_question: mode === "custom" ? customQuestion ?? null : null,
      };
    },
    [appliedFilters, reportType],
  );

  // Template management handlers
  const handlePrepareSaveTemplateFromPreview = () => {
    setEditingTemplate(null);
    const defLabel =
      REPORT_TYPE_DEFINITIONS.find((d) => d.type === reportType)?.label ??
      "Báo cáo";
    setTplName((prev) => prev || `Mẫu ${defLabel}`);
    setTplDescription("");
    setTplFormat("xlsx");
    setTplChangeNote("Khởi tạo từ bộ lọc đang xem");
    setTplFeedback("");
    setTplError("");
    handleSwitchTab("templates");
  };

  const handleStartEditTemplate = (tpl: ReportTemplateItem) => {
    setEditingTemplate(tpl);
    setTplName(tpl.template_name);
    setTplDescription(tpl.description ?? "");
    setTplFormat(tpl.default_format);
    setTplShared(tpl.is_shared);
    setTplChangeNote("");
    setTplFeedback("");
    setTplError("");
    const mapped = apiStateToFormFilters(tpl.report_type, tpl.filters);
    setReportType(tpl.report_type);
    setDraftFilters(mapped);
    setAppliedFilters(mapped);
  };

  const handleApplyTemplateToPreview = (
    tpl: ReportTemplateItem,
    overrideFilters?: ReportFilterState,
  ) => {
    const targetFilters = apiStateToFormFilters(
      tpl.report_type,
      overrideFilters ?? tpl.filters,
    );
    setReportType(tpl.report_type);
    setDraftFilters(targetFilters);
    setAppliedFilters(targetFilters);
    setActiveTemplateId(tpl.template_id);
    setPage(1);
    setActionMessage(
      `Đã nạp mẫu "${tpl.template_name}" (v${tpl.current_version}).`,
    );
    setActionError("");
    setActiveTab("preview");
    syncUrlState("preview", tpl.report_type, targetFilters);
  };

  const handleSubmitTemplateForm = async (
    e: React.FormEvent<HTMLFormElement>,
  ) => {
    e.preventDefault();
    const cleanName = tplName.trim();
    if (cleanName.length < 2) {
      setTplError("Tên mẫu báo cáo cần tối thiểu 2 ký tự.");
      return;
    }
    setTplSaving(true);
    setTplError("");
    setTplFeedback("");
    try {
      const filtersPayload = formFiltersToApiState(reportType, appliedFilters);
      if (editingTemplate) {
        const updated = await updateReportTemplate(
          editingTemplate.template_id,
          {
            template_name: cleanName,
            description: tplDescription.trim() || null,
            report_type: reportType,
            default_format: tplFormat,
            filters: filtersPayload,
            is_shared: canManageReports ? tplShared : undefined,
            change_note:
              tplChangeNote.trim() ||
              `Cập nhật cấu hình sang v${editingTemplate.current_version + 1}`,
          },
        );
        setEditingTemplate(updated);
        setActiveTemplateId(updated.template_id);
        setTplChangeNote("");
        setTplFeedback(
          `Đã lưu phiên bản v${updated.current_version} cho mẫu "${updated.template_name}".`,
        );
      } else {
        const created = await createReportTemplate({
          template_name: cleanName,
          description: tplDescription.trim() || null,
          report_type: reportType,
          default_format: tplFormat,
          filters: filtersPayload,
          is_shared: canManageReports ? tplShared : false,
          change_note: tplChangeNote.trim() || "Khởi tạo mẫu báo cáo (v1)",
        });
        setActiveTemplateId(created.template_id);
        setTplName("");
        setTplDescription("");
        setTplChangeNote("");
        setTplFeedback(
          `Đã tạo mẫu báo cáo "${created.template_name}" (v${created.current_version}).`,
        );
      }
      await loadWorkspaceAsync({ silent: true });
    } catch (err) {
      setTplError(
        formatUserFacingError(
          err,
          "Không thể lưu mẫu báo cáo. Vui lòng kiểm tra lại thông tin.",
        ),
      );
    } finally {
      setTplSaving(false);
    }
  };

  const handleDeleteTemplate = async (tpl: ReportTemplateItem) => {
    setTplError("");
    setTplFeedback("");
    try {
      await deleteReportTemplate(tpl.template_id);
      if (editingTemplate?.template_id === tpl.template_id) {
        setEditingTemplate(null);
      }
      if (activeTemplateId === tpl.template_id) {
        setActiveTemplateId("");
      }
      setTplFeedback(`Đã xóa mẫu "${tpl.template_name}".`);
      await loadWorkspaceAsync({ silent: true });
    } catch (err) {
      setTplError(
        formatUserFacingError(err, "Không thể xóa mẫu báo cáo lúc này."),
      );
    }
  };

  const handleDownloadStoredRun = async (run: ReportExportRunItem) => {
    if (downloadingRunId) return;
    setDownloadingRunId(run.export_id);
    setDeliveryError("");
    try {
      const res = await downloadReportExportArtifact(run.export_id);
      triggerBrowserDownload(res.blob, res.filename);
    } catch (err) {
      setDeliveryError(
        formatUserFacingError(
          err,
          "Không thể tải lại tệp báo cáo lưu trữ.",
        ),
      );
    } finally {
      setDownloadingRunId("");
    }
  };

  const handleCreateSchedule = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!canManageJobs || schedSaving) return;
    const clean = schedName.trim();
    if (clean.length < 2) return;
    setSchedSaving(true);
    setDeliveryError("");
    setDeliveryFeedback("");
    try {
      await createJobSchedule({
        name: clean,
        job_type: "REPORT_SNAPSHOT",
        report_type: schedReportType,
        export_format: schedFormat,
        interval_minutes: schedInterval,
        location_public_id: schedLocationId || null,
        is_enabled: true,
      });
      setSchedName("");
      setDeliveryFeedback(`Đã tạo lịch định kỳ "${clean}".`);
      await loadWorkspaceAsync({ silent: true });
    } catch (err) {
      setDeliveryError(
        formatUserFacingError(err, "Không thể tạo lịch tạo báo cáo định kỳ."),
      );
    } finally {
      setSchedSaving(false);
    }
  };

  const handleSaveDeliveryPolicy = async (
    e: React.FormEvent<HTMLFormElement>,
  ) => {
    e.preventDefault();
    if (!canManageReports || policySaving) return;
    setPolicySaving(true);
    setPolicyError("");
    setPolicyFeedback("");
    const recipients = policyRecipientsText
      .split(/[,;\n]+/)
      .map((item) => item.trim())
      .filter(Boolean);
    try {
      await updateReportDeliveryPolicy({
        is_enabled: policyEnabled,
        authorized_recipients: recipients,
        require_non_empty_rows: policyRequireRows,
        notes: policyNotes.trim() || null,
      });
      setPolicyFeedback(
        "Đã cập nhật chính sách gửi thư và danh sách địa chỉ được ủy quyền.",
      );
      await loadWorkspaceAsync({ silent: true });
    } catch (err) {
      setPolicyError(
        formatUserFacingError(
          err,
          "Không thể lưu chính sách gửi thư điện tử.",
        ),
      );
    } finally {
      setPolicySaving(false);
    }
  };

  const handleAttemptEmailDelivery = async (
    e: React.FormEvent<HTMLFormElement>,
  ) => {
    e.preventDefault();
    if (!canManageReports || !selectedDeliveryExportId || deliverySending) {
      return;
    }
    const recipients = deliveryRecipientInput
      .split(/[,;\n]+/)
      .map((v) => v.trim())
      .filter(Boolean);
    if (recipients.length === 0) {
      setDeliveryError("Vui lòng nhập ít nhất một địa chỉ thư điện tử nhận.");
      return;
    }
    setDeliverySending(true);
    setDeliveryError("");
    setDeliveryFeedback("");
    try {
      await triggerReportEmailDelivery(selectedDeliveryExportId, {
        recipients,
      });
      setDeliveryFeedback(
        `Đã chuyển giao báo cáo tới ${recipients.join(", ")}.`,
      );
      await loadWorkspaceAsync({ silent: true });
    } catch (err) {
      setDeliveryError(
        formatUserFacingError(
          err,
          "Yêu cầu gửi thư bị chặn theo chính sách an toàn hoặc máy chủ thư chưa sẵn sàng.",
        ),
      );
      await loadWorkspaceAsync({ silent: true });
    } finally {
      setDeliverySending(false);
    }
  };

  if (permittedReportTypes.length === 0) {
    return (
      <Card className="border-border bg-surface">
        <CardContent className="flex flex-col items-center justify-center gap-2 py-12 text-center">
          <AlertTriangle
            className="h-8 w-8 text-amber-600"
            aria-hidden="true"
          />
          <p className="text-base font-semibold text-on-surface">
            Tài khoản hiện chưa được cấp quyền xem báo cáo
          </p>
          <p className="text-sm text-text-secondary">
            Vui lòng liên hệ quản trị viên để được bổ sung quyền truy cập phù hợp.
          </p>
        </CardContent>
      </Card>
    );
  }

  const activeDefinition =
    REPORT_TYPE_DEFINITIONS.find((d) => d.type === reportType) ??
    REPORT_TYPE_DEFINITIONS[0];

  const printSource = printPayload ?? data;
  const isEmptyRows = !loading && data !== null && data.rows.length === 0;
  const actionsDisabled =
    loading ||
    data === null ||
    isEmptyRows ||
    hasPendingFilterChanges ||
    isDownloadingXlsx ||
    isDownloadingCsv ||
    isQueueingExport ||
    isPreparingPrint;

  const selectedDeliveryRun =
    workspace?.export_runs.find(
      (r) => r.export_id === selectedDeliveryExportId,
    ) ?? null;

  return (
    <div className="space-y-4">
      {/* Screen Interactive Workspace */}
      <div className="space-y-4 print:hidden">
        {/* Single-Row 3-Tab Workspace Header */}
        <div
          role="tablist"
          aria-label="Không gian làm việc báo cáo"
          className="flex items-center gap-1.5 overflow-x-auto rounded-xl border border-border bg-surface p-1.5 shadow-xs"
        >
          <button
            type="button"
            role="tab"
            id="reports-tab-preview"
            data-testid="reports-tab-preview"
            aria-selected={activeTab === "preview"}
            onClick={() => handleSwitchTab("preview")}
            className={cn(
              "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              activeTab === "preview"
                ? "bg-primary text-on-primary shadow-xs"
                : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
            )}
          >
            <FileSpreadsheet className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>Xem trước & Xuất báo cáo</span>
          </button>

          <button
            type="button"
            role="tab"
            id="reports-tab-templates"
            data-testid="reports-tab-templates"
            aria-selected={activeTab === "templates"}
            onClick={() => handleSwitchTab("templates")}
            className={cn(
              "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              activeTab === "templates"
                ? "bg-primary text-on-primary shadow-xs"
                : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
            )}
          >
            <Layers className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>Mẫu báo cáo & Phiên bản</span>
            {workspace ? (
              <Badge
                variant={activeTab === "templates" ? "neutral" : "default"}
              >
                {formatNumberVi(workspace.templates.length)}
              </Badge>
            ) : null}
          </button>

          <button
            type="button"
            role="tab"
            id="reports-tab-history"
            data-testid="reports-tab-history"
            aria-selected={activeTab === "history"}
            onClick={() => handleSwitchTab("history")}
            className={cn(
              "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              activeTab === "history"
                ? "bg-primary text-on-primary shadow-xs"
                : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
            )}
          >
            <History className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>Lịch sử xuất, Định kỳ & Gửi thư</span>
            {workspace ? (
              <Badge variant={activeTab === "history" ? "neutral" : "default"}>
                {formatNumberVi(workspace.export_runs.length)}
              </Badge>
            ) : null}
          </button>
        </div>

        {/* TAB 1: PREVIEW & EXPORT */}
        {activeTab === "preview" ? (
          <div className="space-y-4">
            {/* Unified Report Type Selector + Filter Bar + Export Actions */}
            <Card className="border-border bg-surface shadow-xs">
              <CardHeader className="space-y-3 border-b border-border/70 p-3.5">
                <section aria-label="Chọn loại báo cáo">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {permittedReportTypes.map((item) => {
                      const selected = item.type === reportType;
                      return (
                        <button
                          key={item.type}
                          type="button"
                          data-testid={`report-type-card-${item.type}`}
                          title={item.shortDescription}
                          onClick={() => handleSelectReportType(item.type)}
                          aria-pressed={selected}
                          className={cn(
                            "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                            selected
                              ? "border-primary bg-primary-soft/60 text-primary shadow-xs"
                              : "border-border bg-surface text-text-secondary hover:border-border-strong hover:bg-surface-subtle/60 hover:text-on-surface",
                          )}
                        >
                          <FileSpreadsheet
                            className={cn(
                              "h-3.5 w-3.5 shrink-0",
                              selected ? "text-primary" : "text-text-muted",
                            )}
                            aria-hidden="true"
                          />
                          <span>{item.label}</span>
                        </button>
                      );
                    })}
                  </div>
                </section>

                <div className="flex flex-col gap-2.5 xl:flex-row xl:items-center xl:justify-between">
                  <div className="flex flex-wrap items-center gap-2 text-xs text-text-secondary">
                    <Filter
                      className="h-3.5 w-3.5 shrink-0 text-primary"
                      aria-hidden="true"
                    />
                    <strong className="font-semibold text-on-surface">
                      {activeDefinition.label}:
                    </strong>
                    <span>{activeDefinition.shortDescription}</span>
                    {activeTemplateId ? (
                      <Badge variant="teal">Đang dùng mẫu đã lưu</Badge>
                    ) : null}
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5">
                    <Button
                      type="button"
                      size="sm"
                      variant="primary"
                      data-testid="report-download-xlsx-btn"
                      onClick={() => void handleDownloadXlsx()}
                      disabled={actionsDisabled}
                      className="whitespace-nowrap"
                    >
                      {isDownloadingXlsx ? (
                        <Loader2
                          className="h-3.5 w-3.5 animate-spin"
                          aria-hidden="true"
                        />
                      ) : (
                        <FileSpreadsheet
                          className="h-3.5 w-3.5"
                          aria-hidden="true"
                        />
                      )}
                      <span>
                        {isDownloadingXlsx
                          ? "Đang tạo Excel..."
                          : "Tải Excel (.xlsx)"}
                      </span>
                    </Button>

                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      data-testid="report-download-csv-btn"
                      onClick={() => void handleDownloadCsv()}
                      disabled={actionsDisabled}
                      className="whitespace-nowrap"
                    >
                      {isDownloadingCsv ? (
                        <Loader2
                          className="h-3.5 w-3.5 animate-spin"
                          aria-hidden="true"
                        />
                      ) : (
                        <Download className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      <span>{isDownloadingCsv ? "Đang tải..." : "Tải CSV"}</span>
                    </Button>

                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      data-testid="report-enqueue-job-btn"
                      onClick={() => void handleEnqueueBackgroundExport("xlsx")}
                      disabled={actionsDisabled}
                      className="whitespace-nowrap"
                    >
                      {isQueueingExport ? (
                        <Loader2
                          className="h-3.5 w-3.5 animate-spin"
                          aria-hidden="true"
                        />
                      ) : (
                        <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      <span>
                        {isQueueingExport ? "Đang xếp hàng..." : "Xuất nền (.xlsx)"}
                      </span>
                    </Button>

                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      data-testid="report-print-pdf-btn"
                      onClick={() => void handlePrintPdf()}
                      disabled={actionsDisabled}
                      className="whitespace-nowrap"
                    >
                      {isPreparingPrint ? (
                        <Loader2
                          className="h-3.5 w-3.5 animate-spin"
                          aria-hidden="true"
                        />
                      ) : (
                        <Printer className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      <span>
                        {isPreparingPrint
                          ? "Đang chuẩn bị bản in..."
                          : "In / Lưu PDF"}
                      </span>
                    </Button>

                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      data-testid="report-save-as-template-btn"
                      onClick={handlePrepareSaveTemplateFromPreview}
                      disabled={hasPendingFilterChanges}
                      className="whitespace-nowrap"
                    >
                      <BookmarkPlus className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Lưu mẫu</span>
                    </Button>

                    {isSalesScopedReportType(reportType) ? (
                      <Link
                        href={buildAnalyticsHrefFromDashboardFilters({
                          startDate: appliedFilters.startDate,
                          endDate: appliedFilters.endDate,
                          category: appliedFilters.category,
                          productId: appliedFilters.productId,
                          channel: appliedFilters.channel,
                          locationId: appliedFilters.locationId,
                          grain: appliedFilters.grain,
                          compareMode: appliedFilters.compareMode,
                        })}
                        data-testid="reports-open-analytics-link"
                        className="inline-flex h-8 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-on-surface transition-colors hover:border-border-strong hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <BarChart3 className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                        <span>Phân tích phạm vi này</span>
                      </Link>
                    ) : null}
                  </div>
                </div>
              </CardHeader>

              <CardContent className="p-3.5">
                {reportType === "revenue_forecast_7d" ||
                reportType === "data_quality_governance" ? (
                  <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border/70 bg-surface-subtle/50 px-3.5 py-2.5 text-xs text-text-secondary">
                    <span>
                      {reportType === "revenue_forecast_7d"
                        ? "Báo cáo áp dụng cho tổng doanh thu toàn hệ thống trong chu kỳ dự báo 7 ngày sau mốc chốt dữ liệu (không tách riêng theo danh mục hoặc từng kho)."
                        : "Báo cáo kiểm tra toàn diện điểm chất lượng, hợp đồng cấu trúc và độ mới trên phiên dữ liệu đang hiệu lực."}
                    </span>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => setReloadNonce((n) => n + 1)}
                      disabled={loading}
                    >
                      <RefreshCw
                        className={cn("h-3.5 w-3.5", loading && "animate-spin")}
                      />
                      <span>Làm mới</span>
                    </Button>
                  </div>
                ) : (
                  <form
                    noValidate
                    onSubmit={handleApplyFilters}
                    className="space-y-3"
                    aria-label="Bộ lọc báo cáo"
                  >
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                      {isSalesScopedReportType(reportType) ? (
                        <>
                          <div>
                            <label
                              htmlFor="report-start-date"
                              className="mb-1 block text-xs font-medium text-text-secondary"
                            >
                              Từ ngày
                            </label>
                            <input
                              id="report-start-date"
                              type="date"
                              value={draftFilters.startDate}
                              min={data?.available_filters.date_range?.start_date}
                              max={data?.available_filters.date_range?.end_date}
                              onChange={(e) =>
                                setDraftFilters((prev) => ({
                                  ...prev,
                                  startDate: e.target.value,
                                }))
                              }
                              className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            />
                          </div>

                          <div>
                            <label
                              htmlFor="report-end-date"
                              className="mb-1 block text-xs font-medium text-text-secondary"
                            >
                              Đến ngày
                            </label>
                            <input
                              id="report-end-date"
                              type="date"
                              value={draftFilters.endDate}
                              min={data?.available_filters.date_range?.start_date}
                              max={data?.available_filters.date_range?.end_date}
                              onChange={(e) =>
                                setDraftFilters((prev) => ({
                                  ...prev,
                                  endDate: e.target.value,
                                }))
                              }
                              className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            />
                          </div>
                        </>
                      ) : null}

                      {reportType === "period_revenue" ? (
                        <div>
                          <label
                            htmlFor="report-grain"
                            className="mb-1 block text-xs font-medium text-text-secondary"
                          >
                            Mức gộp thời gian
                          </label>
                          <select
                            id="report-grain"
                            value={draftFilters.grain}
                            onChange={(e) =>
                              setDraftFilters((prev) => ({
                                ...prev,
                                grain: e.target.value as ReportPeriodGrain,
                              }))
                            }
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                          >
                            {REPORT_PERIOD_GRAIN_OPTIONS.map((opt) => (
                              <option key={opt.value} value={opt.value}>
                                {opt.label}
                              </option>
                            ))}
                          </select>
                        </div>
                      ) : null}

                      {reportType === "multi_branch_consolidated" ||
                      reportType === "period_revenue" ||
                      reportType === "store_performance" ||
                      reportType === "variance_comparison" ? (
                        <div>
                          <label
                            htmlFor="report-compare-mode"
                            className="mb-1 block text-xs font-medium text-text-secondary"
                          >
                            Chế độ so sánh kỳ
                          </label>
                          <select
                            id="report-compare-mode"
                            value={draftFilters.compareMode}
                            onChange={(e) =>
                              setDraftFilters((prev) => ({
                                ...prev,
                                compareMode: e.target.value as MetricCompareMode,
                              }))
                            }
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                          >
                            {REPORT_COMPARE_MODE_OPTIONS.filter((opt) =>
                              reportType === "variance_comparison"
                                ? opt.value !== "none"
                                : true,
                            ).map((opt) => (
                              <option key={opt.value} value={opt.value}>
                                {opt.label}
                              </option>
                            ))}
                          </select>
                        </div>
                      ) : null}

                      {reportType === "branch_profitability" ? (
                        <div>
                          <label
                            htmlFor="report-margin-band"
                            className="mb-1 block text-xs font-medium text-text-secondary"
                          >
                            Nhóm biên lợi nhuận
                          </label>
                          <select
                            id="report-margin-band"
                            value={draftFilters.marginBand}
                            onChange={(e) =>
                              setDraftFilters((prev) => ({
                                ...prev,
                                marginBand: e.target
                                  .value as ReportMarginBandFilter,
                              }))
                            }
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                          >
                            {REPORT_MARGIN_BAND_OPTIONS.map((opt) => (
                              <option key={opt.value} value={opt.value}>
                                {opt.label}
                              </option>
                            ))}
                          </select>
                        </div>
                      ) : null}

                      <div>
                        <label
                          htmlFor="report-category"
                          className="mb-1 block text-xs font-medium text-text-secondary"
                        >
                          Danh mục
                        </label>
                        <select
                          id="report-category"
                          value={draftFilters.category}
                          onChange={(e) =>
                            setDraftFilters((prev) => ({
                              ...prev,
                              category: e.target.value,
                            }))
                          }
                          className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          <option value="">Tất cả danh mục</option>
                          {(data?.available_filters.categories ?? []).map(
                            (cat) => (
                              <option key={cat} value={cat}>
                                {cat}
                              </option>
                            ),
                          )}
                        </select>
                      </div>

                      {isSalesScopedReportType(reportType) ? (
                        <>
                          <div>
                            <label
                              htmlFor="report-channel"
                              className="mb-1 block text-xs font-medium text-text-secondary"
                            >
                              Kênh bán hàng
                            </label>
                            <select
                              id="report-channel"
                              value={draftFilters.channel}
                              onChange={(e) =>
                                setDraftFilters((prev) => ({
                                  ...prev,
                                  channel: e.target.value,
                                }))
                              }
                              className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            >
                              <option value="">Tất cả kênh bán</option>
                              {(data?.available_filters.channels ?? []).map(
                                (ch) => (
                                  <option key={ch} value={ch}>
                                    {ch}
                                  </option>
                                ),
                              )}
                            </select>
                          </div>

                          {canViewOrg && orgLocations.length > 0 ? (
                            <div>
                              <label
                                htmlFor="report-location-id"
                                className="mb-1 block text-xs font-medium text-text-secondary"
                              >
                                Đơn vị / Chi nhánh
                              </label>
                              <select
                                id="report-location-id"
                                value={draftFilters.locationId}
                                onChange={(e) =>
                                  setDraftFilters((prev) => ({
                                    ...prev,
                                    locationId: e.target.value,
                                  }))
                                }
                                className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                              >
                                <option value="">Tất cả đơn vị được cấp</option>
                                {orgLocations.map((loc) => (
                                  <option
                                    key={loc.location_id}
                                    value={loc.location_id}
                                  >
                                    {loc.location_name}
                                  </option>
                                ))}
                              </select>
                            </div>
                          ) : null}
                        </>
                      ) : null}

                      {reportType === "current_inventory" ? (
                        <>
                          <div>
                            <label
                              htmlFor="report-location"
                              className="mb-1 block text-xs font-medium text-text-secondary"
                            >
                              Địa điểm kho
                            </label>
                            <select
                              id="report-location"
                              value={draftFilters.location}
                              onChange={(e) =>
                                setDraftFilters((prev) => ({
                                  ...prev,
                                  location: e.target.value,
                                }))
                              }
                              className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            >
                              <option value="">Tất cả địa điểm</option>
                              {(data?.available_filters.locations ?? []).map(
                                (loc) => (
                                  <option key={loc} value={loc}>
                                    {loc}
                                  </option>
                                ),
                              )}
                            </select>
                          </div>

                          <div>
                            <label
                              htmlFor="report-stock-level"
                              className="mb-1 block text-xs font-medium text-text-secondary"
                            >
                              Mức tồn kho
                            </label>
                            <select
                              id="report-stock-level"
                              value={draftFilters.stockLevel}
                              onChange={(e) =>
                                setDraftFilters((prev) => ({
                                  ...prev,
                                  stockLevel: e.target
                                    .value as ReportStockLevelFilter,
                                }))
                              }
                              className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            >
                              {INVENTORY_STOCK_FILTER_OPTIONS.map((opt) => (
                                <option key={opt.value} value={opt.value}>
                                  {opt.label}
                                </option>
                              ))}
                            </select>
                          </div>

                          <div>
                            <label
                              htmlFor="report-product-status"
                              className="mb-1 block text-xs font-medium text-text-secondary"
                            >
                              Trạng thái kinh doanh
                            </label>
                            <select
                              id="report-product-status"
                              value={draftFilters.status}
                              onChange={(e) =>
                                setDraftFilters((prev) => ({
                                  ...prev,
                                  status: e.target
                                    .value as ReportProductStatusFilter,
                                }))
                              }
                              className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            >
                              {INVENTORY_PRODUCT_STATUS_OPTIONS.map((opt) => (
                                <option key={opt.value} value={opt.value}>
                                  {opt.label}
                                </option>
                              ))}
                            </select>
                          </div>
                        </>
                      ) : null}

                      {reportType === "product_performance" ||
                      reportType === "branch_profitability" ||
                      reportType === "current_inventory" ? (
                        <div>
                          <label
                            htmlFor="report-search"
                            className="mb-1 block text-xs font-medium text-text-secondary"
                          >
                            Tìm kiếm sản phẩm
                          </label>
                          <div className="relative">
                            <Search
                              className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-text-muted"
                              aria-hidden="true"
                            />
                            <input
                              id="report-search"
                              type="text"
                              value={draftFilters.q}
                              maxLength={100}
                              placeholder="Nhập mã hoặc tên sản phẩm..."
                              onChange={(e) =>
                                setDraftFilters((prev) => ({
                                  ...prev,
                                  q: e.target.value,
                                }))
                              }
                              className="h-10 w-full rounded-lg border border-border bg-surface pr-3 pl-9 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            />
                          </div>
                        </div>
                      ) : null}
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <Button type="submit" disabled={loading}>
                          Áp dụng
                        </Button>
                        <Button
                          type="button"
                          variant="outline"
                          onClick={handleResetFilters}
                          disabled={loading}
                        >
                          <RotateCcw className="h-4 w-4" aria-hidden="true" />
                          <span>Đặt lại</span>
                        </Button>
                      </div>

                      {hasPendingFilterChanges ? (
                        <p className="text-xs font-medium text-amber-700">
                          Bộ lọc vừa thay đổi — nhấn Áp dụng để cập nhật số liệu
                          trước khi xuất tệp hoặc in.
                        </p>
                      ) : data?.available_filters.date_range &&
                        isSalesScopedReportType(reportType) ? (
                        <p className="flex items-center gap-1.5 text-xs text-text-muted">
                          <CalendarRange
                            className="h-3.5 w-3.5"
                            aria-hidden="true"
                          />
                          <span>
                            Dữ liệu hiện có từ{" "}
                            {formatDateVi(
                              data.available_filters.date_range.start_date,
                            )}{" "}
                            đến{" "}
                            {formatDateVi(
                              data.available_filters.date_range.end_date,
                            )}
                          </span>
                        </p>
                      ) : null}
                    </div>

                    {validationWarning ? (
                      <p
                        className="text-xs font-medium text-red-600"
                        role="alert"
                      >
                        {validationWarning}
                      </p>
                    ) : null}
                  </form>
                )}

                {actionMessage ? (
                  <div
                    className="mt-3 rounded-lg border border-teal-200 bg-teal-50 px-3.5 py-2 text-xs font-medium text-teal-800"
                    role="status"
                  >
                    {actionMessage}
                  </div>
                ) : null}

                {actionError ? (
                  <div
                    className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700"
                    role="alert"
                  >
                    <span>{actionError}</span>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setReloadNonce((n) => n + 1)}
                    >
                      Tải lại bản xem trước
                    </Button>
                  </div>
                ) : null}
              </CardContent>
            </Card>

            {/* Loading / Error / Preview Table */}
            {loading ? (
              <ReportTableSkeleton />
            ) : errorMessage ? (
              <Card className="border-red-200 bg-surface shadow-xs">
                <CardContent className="flex flex-col items-center justify-center gap-3 py-12 text-center">
                  <AlertTriangle
                    className="h-8 w-8 text-red-600"
                    aria-hidden="true"
                  />
                  <p className="text-sm font-medium text-on-surface">
                    {errorMessage}
                  </p>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => setReloadNonce((n) => n + 1)}
                  >
                    <RefreshCw className="h-4 w-4" aria-hidden="true" />
                    <span>Thử lại</span>
                  </Button>
                </CardContent>
              </Card>
            ) : data ? (
              <>
                <section aria-label="Tổng hợp chỉ số báo cáo">
                  <ReportSummaryStrip report={data} />
                </section>

                <MultiBranchReportChart report={data} />

                <Card className="border-border bg-surface shadow-xs">
                  <CardHeader className="border-b border-border/70 pb-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <CardTitle className="text-base">
                          {data.report_title}
                        </CardTitle>
                        <CardDescription className="mt-0.5 text-xs">
                          {buildFilterSummaryText(
                            data.report_type,
                            data.applied_filters,
                            locationNameById,
                            {
                              startDate: data.summary.forecast_start_date,
                              endDate: data.summary.forecast_end_date,
                            },
                          )}
                        </CardDescription>
                      </div>
                      <div className="text-right text-xs text-text-muted">
                        <p>{formatReportSnapshotLabelVi(data.snapshot_label)}</p>
                        <p>Bộ chỉ số v{data.metric_registry_version}</p>
                        {data.updated_at ? (
                          <p>Cập nhật: {formatDateTimeVi(data.updated_at)}</p>
                        ) : null}
                      </div>
                    </div>
                  </CardHeader>

                  <CardContent className="p-0">
                    {data.rows.length === 0 ? (
                      <div className="flex flex-col items-center justify-center gap-2 px-6 py-14 text-center">
                        <FileSpreadsheet
                          className="h-8 w-8 text-text-muted"
                          aria-hidden="true"
                        />
                        <p className="text-sm font-medium text-on-surface">
                          Không có dữ liệu phù hợp với bộ lọc hiện tại
                        </p>
                        <p className="text-xs text-text-secondary">
                          Hãy thử thay đổi khoảng thời gian, danh mục hoặc đặt
                          lại bộ lọc.
                        </p>
                      </div>
                    ) : (
                      <>
                        <ReportDataTable report={data} rows={data.rows} />

                        {data.pagination.total_pages > 1 ? (
                          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border/70 px-4 py-3 text-xs text-text-secondary">
                            <span>
                              Trang {data.pagination.page} /{" "}
                              {data.pagination.total_pages} • Tổng{" "}
                              {formatNumberVi(data.pagination.total)} dòng
                            </span>
                            <div className="flex items-center gap-2">
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                disabled={data.pagination.page <= 1}
                                onClick={() =>
                                  setPage((p) => Math.max(1, p - 1))
                                }
                              >
                                <ChevronLeft
                                  className="h-4 w-4"
                                  aria-hidden="true"
                                />
                                <span>Trước</span>
                              </Button>
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                disabled={
                                  data.pagination.page >=
                                  data.pagination.total_pages
                                }
                                onClick={() =>
                                  setPage((p) =>
                                    Math.min(
                                      data.pagination.total_pages,
                                      p + 1,
                                    ),
                                  )
                                }
                              >
                                <span>Sau</span>
                                <ChevronRight
                                  className="h-4 w-4"
                                  aria-hidden="true"
                                />
                              </Button>
                            </div>
                          </div>
                        ) : (
                          <div className="border-t border-border/70 px-4 py-2.5 text-xs text-text-muted">
                            Hiển thị đủ {formatNumberVi(data.pagination.total)}{" "}
                            dòng.
                          </div>
                        )}
                      </>
                    )}
                  </CardContent>
                </Card>

                {canUseAi ? (
                  <EmbeddedReportAiPanel
                    report={data}
                    filterSummaryText={buildFilterSummaryText(
                      data.report_type,
                      data.applied_filters,
                      locationNameById,
                      {
                        startDate: data.summary.forecast_start_date,
                        endDate: data.summary.forecast_end_date,
                      },
                    )}
                    scopeLabelVi={
                      appliedFilters.locationId
                        ? `Chi nhánh: ${locationNameById.get(appliedFilters.locationId) ?? appliedFilters.locationId}`
                        : isScopedBranch
                          ? "Phạm vi chi nhánh phụ trách"
                          : "Toàn bộ chuỗi chi nhánh"
                    }
                    filterFingerprint={currentTrendFilterFingerprint}
                    hasPendingFilterChanges={hasPendingFilterChanges}
                    canViewCost={canViewCost}
                    isScopedBranch={isScopedBranch}
                    assistantHref={`/assistant?from=reports&widget=ReportPreview&report_type=${encodeURIComponent(
                      reportType,
                    )}${
                      appliedFilters.startDate
                        ? `&start_date=${encodeURIComponent(appliedFilters.startDate)}`
                        : ""
                    }${
                      appliedFilters.endDate
                        ? `&end_date=${encodeURIComponent(appliedFilters.endDate)}`
                        : ""
                    }${
                      appliedFilters.category
                        ? `&category=${encodeURIComponent(appliedFilters.category)}`
                        : ""
                    }${
                      appliedFilters.locationId
                        ? `&location_id=${encodeURIComponent(appliedFilters.locationId)}`
                        : ""
                    }&report=1`}
                    buildRequestPayload={buildTrendAiRequestPayload}
                    result={trendAiResult}
                    lastAnalyzedFingerprint={trendAiFingerprint}
                    onResultChange={(next, fp) => {
                      setTrendAiResult(next);
                      setTrendAiFingerprint(fp);
                    }}
                    includeInPrint={includeTrendAiInPrint}
                    onIncludeInPrintChange={setIncludeTrendAiInPrint}
                  />
                ) : null}
              </>
            ) : null}
          </div>
        ) : null}

        {/* TAB 2: REPORT TEMPLATES & VERSION TRAIL */}
        {activeTab === "templates" ? (
          <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
            <Card className="border-border bg-surface shadow-xs lg:col-span-5">
              <CardHeader>
                <CardTitle className="text-base">
                  {editingTemplate
                    ? `Cập nhật mẫu (sẽ tạo v${editingTemplate.current_version + 1})`
                    : "Lưu mẫu báo cáo mới (phiên bản v1)"}
                </CardTitle>
                <CardDescription>
                  Ghim cấu hình loại báo cáo, định dạng mặc định và bộ lọc hiện
                  tại kèm nhật ký phiên bản bất biến.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form
                  noValidate
                  onSubmit={handleSubmitTemplateForm}
                  className="space-y-3"
                >
                  <div>
                    <label
                      htmlFor="tpl-name-input"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Tên mẫu báo cáo
                    </label>
                    <input
                      id="tpl-name-input"
                      type="text"
                      value={tplName}
                      maxLength={140}
                      placeholder="Ví dụ: Doanh thu tháng toàn hệ thống"
                      onChange={(e) => setTplName(e.target.value)}
                      className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label
                        htmlFor="tpl-report-type"
                        className="mb-1 block text-xs font-medium text-text-secondary"
                      >
                        Loại báo cáo
                      </label>
                      <select
                        id="tpl-report-type"
                        value={reportType}
                        onChange={(e) =>
                          handleSelectReportType(e.target.value as ReportType)
                        }
                        className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        {permittedReportTypes.map((item) => (
                          <option key={item.type} value={item.type}>
                            {item.label}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label
                        htmlFor="tpl-format-select"
                        className="mb-1 block text-xs font-medium text-text-secondary"
                      >
                        Định dạng xuất mặc định
                      </label>
                      <select
                        id="tpl-format-select"
                        value={tplFormat}
                        onChange={(e) =>
                          setTplFormat(e.target.value as ReportExportFormat)
                        }
                        className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <option value="xlsx">Bảng tính Excel (.xlsx)</option>
                        <option value="csv">Tệp bảng CSV (.csv)</option>
                      </select>
                    </div>
                  </div>

                  <div>
                    <label
                      htmlFor="tpl-description-input"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Mô tả mục đích sử dụng
                    </label>
                    <input
                      id="tpl-description-input"
                      type="text"
                      value={tplDescription}
                      maxLength={400}
                      placeholder="Dùng cho họp giao ban tuần hoặc đối chiếu cuối tháng..."
                      onChange={(e) => setTplDescription(e.target.value)}
                      className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>

                  <div>
                    <label
                      htmlFor="tpl-change-note-input"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Ghi chú phiên bản
                    </label>
                    <input
                      id="tpl-change-note-input"
                      type="text"
                      value={tplChangeNote}
                      maxLength={300}
                      placeholder="Ví dụ: Điều chỉnh sang gộp theo tuần và so kỳ liền trước"
                      onChange={(e) => setTplChangeNote(e.target.value)}
                      className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>

                  <div className="rounded-lg border border-border/80 bg-surface-subtle/60 p-3 text-xs text-text-secondary">
                    <span className="font-semibold text-on-surface">
                      Bộ lọc đang ghim:{" "}
                    </span>
                    {buildFilterSummaryText(
                      reportType,
                      formFiltersToApiState(
                        reportType,
                        appliedFilters,
                      ) as ReportFilterState,
                      locationNameById,
                    )}
                  </div>

                  {canManageReports ? (
                    <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-on-surface">
                      <input
                        type="checkbox"
                        checked={tplShared}
                        onChange={(e) => setTplShared(e.target.checked)}
                        className="h-4 w-4 rounded border-border text-primary focus:ring-primary"
                      />
                      <span>
                        Chia sẻ mẫu này cho các thành viên có quyền trong cùng
                        phạm vi đơn vị
                      </span>
                    </label>
                  ) : null}

                  {tplFeedback ? (
                    <div
                      role="status"
                      className="rounded-lg border border-teal-200 bg-teal-50 px-3 py-2 text-xs font-medium text-teal-800"
                    >
                      {tplFeedback}
                    </div>
                  ) : null}
                  {tplError ? (
                    <div
                      role="alert"
                      className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700"
                    >
                      {tplError}
                    </div>
                  ) : null}

                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <Button
                      type="submit"
                      data-testid="report-template-submit-btn"
                      disabled={tplSaving}
                    >
                      <Save className="h-4 w-4" aria-hidden="true" />
                      <span>
                        {tplSaving
                          ? "Đang lưu..."
                          : editingTemplate
                            ? `Lưu phiên bản v${editingTemplate.current_version + 1}`
                            : "Lưu mẫu mới (v1)"}
                      </span>
                    </Button>
                    {editingTemplate ? (
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => {
                          setEditingTemplate(null);
                          setTplName("");
                          setTplDescription("");
                          setTplChangeNote("");
                        }}
                      >
                        Hủy chỉnh sửa
                      </Button>
                    ) : null}
                  </div>
                </form>
              </CardContent>
            </Card>

            <Card
              className="border-border bg-surface shadow-xs lg:col-span-7"
              data-testid="report-templates-list"
            >
              <CardHeader className="flex flex-row items-center justify-between gap-2">
                <div>
                  <CardTitle className="text-base">
                    Danh sách mẫu đã lưu
                  </CardTitle>
                  <CardDescription>
                    Áp dụng lại ngay bộ lọc hoặc đối chiếu lịch sử chỉnh sửa qua
                    từng phiên bản.
                  </CardDescription>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => void loadWorkspaceAsync()}
                  disabled={workspaceLoading}
                >
                  <RefreshCw
                    className={cn(
                      "h-3.5 w-3.5",
                      workspaceLoading && "animate-spin",
                    )}
                  />
                  <span>Tải lại</span>
                </Button>
              </CardHeader>
              <CardContent className="space-y-3">
                {workspaceLoading ? (
                  <div className="space-y-2.5">
                    <Skeleton className="h-24 w-full rounded-xl" />
                    <Skeleton className="h-24 w-full rounded-xl" />
                  </div>
                ) : workspaceError ? (
                  <div
                    role="alert"
                    className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700"
                  >
                    {workspaceError}
                  </div>
                ) : !workspace || workspace.templates.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-border bg-neutral px-4 py-10 text-center text-sm text-text-secondary">
                    Chưa có mẫu báo cáo nào được lưu. Hãy thiết lập bộ lọc và lưu
                    mẫu đầu tiên ở khung bên trái.
                  </div>
                ) : (
                  workspace.templates.map((tpl) => {
                    const isExpanded =
                      expandedVersionTplId === tpl.template_id;
                    return (
                      <div
                        key={tpl.template_id}
                        data-testid={`template-card-${tpl.template_id}`}
                        className="rounded-xl border border-border bg-surface p-3.5 space-y-2.5"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <h3 className="text-sm font-semibold text-on-surface">
                                {tpl.template_name}
                              </h3>
                              <Badge variant="teal">
                                v{tpl.current_version}
                              </Badge>
                              <Badge variant="default">
                                {tpl.default_format.toUpperCase()}
                              </Badge>
                              {tpl.is_shared ? (
                                <Badge variant="neutral">Dùng chung</Badge>
                              ) : null}
                            </div>
                            <p className="mt-0.5 text-xs text-text-secondary">
                              {tpl.report_title} •{" "}
                              {buildFilterSummaryText(
                                tpl.report_type,
                                tpl.filters,
                                locationNameById,
                              )}
                            </p>
                            {tpl.description ? (
                              <p className="mt-1 text-xs text-text-muted">
                                {tpl.description}
                              </p>
                            ) : null}
                          </div>

                          <div className="flex flex-wrap items-center gap-1.5">
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              onClick={() => handleApplyTemplateToPreview(tpl)}
                            >
                              Mở bản xem trước
                            </Button>
                            {tpl.is_owner || canManageReports ? (
                              <>
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="outline"
                                  data-testid={`edit-template-${tpl.template_id}`}
                                  onClick={() => handleStartEditTemplate(tpl)}
                                >
                                  Sửa (tăng v{tpl.current_version + 1})
                                </Button>
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="ghost"
                                  aria-label={`Xóa mẫu ${tpl.template_name}`}
                                  onClick={() => void handleDeleteTemplate(tpl)}
                                >
                                  <Trash2 className="h-3.5 w-3.5 text-red-600" />
                                </Button>
                              </>
                            ) : null}
                          </div>
                        </div>

                        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-2 text-xs text-text-muted">
                          <span>
                            Tạo bởi {tpl.owner_username ?? "hệ thống"} • Cập
                            nhật {formatDateTimeVi(tpl.updated_at)}
                          </span>
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedVersionTplId(
                                isExpanded ? "" : tpl.template_id,
                              )
                            }
                            className="cursor-pointer font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                          >
                            {isExpanded
                              ? "Ẩn lịch sử phiên bản"
                              : `Xem ${formatNumberVi(tpl.versions.length)} phiên bản`}
                          </button>
                        </div>

                        {isExpanded ? (
                          <div className="space-y-1.5 rounded-lg border border-border/70 bg-surface-subtle/60 p-2.5 text-xs">
                            {tpl.versions.map((ver) => (
                              <div
                                key={ver.version_id}
                                className="flex flex-wrap items-center justify-between gap-2 border-b border-border/50 pb-1.5 last:border-b-0 last:pb-0"
                              >
                                <div>
                                  <span className="font-semibold text-on-surface">
                                    Phiên bản v{ver.version_number}
                                  </span>{" "}
                                  <span className="text-text-muted">
                                    ({ver.default_format.toUpperCase()} •{" "}
                                    {formatDateTimeVi(ver.created_at)})
                                  </span>
                                  {ver.change_note ? (
                                    <p className="text-text-secondary">
                                      {ver.change_note}
                                    </p>
                                  ) : null}
                                </div>
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="ghost"
                                  onClick={() =>
                                    handleApplyTemplateToPreview(
                                      tpl,
                                      ver.filters,
                                    )
                                  }
                                >
                                  Nạp bộ lọc v{ver.version_number}
                                </Button>
                              </div>
                            ))}
                          </div>
                        ) : null}
                      </div>
                    );
                  })
                )}
              </CardContent>
            </Card>
          </div>
        ) : null}

        {/* TAB 3: EXPORT HISTORY, SCHEDULES & EMAIL GOVERNANCE */}
        {activeTab === "history" ? (
          <div className="space-y-6">
            {/* Export History Table */}
            <Card
              className="border-border bg-surface shadow-xs"
              data-testid="report-export-history-card"
            >
              <CardHeader className="flex flex-wrap flex-row items-center justify-between gap-3">
                <div>
                  <CardTitle className="text-base">
                    Lịch sử xuất báo cáo & Tải lại tệp lưu trữ
                  </CardTitle>
                  <CardDescription>
                    Mọi lượt tải tệp đều kiểm tra lại quyền truy cập, phạm vi chi
                    nhánh và mã toàn vẹn dữ liệu.
                  </CardDescription>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => void loadWorkspaceAsync()}
                  disabled={workspaceLoading}
                >
                  <RefreshCw
                    className={cn(
                      "h-3.5 w-3.5",
                      workspaceLoading && "animate-spin",
                    )}
                  />
                  <span>Làm mới lịch sử</span>
                </Button>
              </CardHeader>
              <CardContent className="p-0">
                {workspaceLoading ? (
                  <div className="p-4 space-y-2.5">
                    <Skeleton className="h-12 w-full rounded-lg" />
                    <Skeleton className="h-12 w-full rounded-lg" />
                  </div>
                ) : !workspace || workspace.export_runs.length === 0 ? (
                  <div className="px-6 py-10 text-center text-sm text-text-secondary">
                    Chưa có bản ghi xuất báo cáo nào trong không gian hiện tại.
                  </div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[720px] border-collapse text-left text-sm">
                      <thead>
                        <tr className="border-b border-border bg-surface-subtle/70 text-xs font-semibold uppercase tracking-wide text-text-muted">
                          <th className="px-3.5 py-2.5">Báo cáo & Mẫu</th>
                          <th className="px-3.5 py-2.5">Định dạng</th>
                          <th className="px-3.5 py-2.5">Nguồn khởi tạo</th>
                          <th className="px-3.5 py-2.5 text-right">
                            Số dòng / Cỡ tệp
                          </th>
                          <th className="px-3.5 py-2.5">Trạng thái tệp</th>
                          <th className="px-3.5 py-2.5">Trạng thái gửi thư</th>
                          <th className="px-3.5 py-2.5 text-right">Thao tác</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border/70">
                        {workspace.export_runs.map((run) => {
                          const delivBadge = formatDeliveryStatusLabel(
                            run.delivery_status,
                          );
                          return (
                            <tr
                              key={run.export_id}
                              data-testid={`export-run-row-${run.export_id}`}
                              className="hover:bg-surface-subtle/40"
                            >
                              <td className="px-3.5 py-2.5">
                                <p className="font-medium text-on-surface">
                                  {run.report_title}
                                </p>
                                <p className="text-xs text-text-muted">
                                  {run.template_name
                                    ? `Mẫu: ${run.template_name} (v${run.template_version ?? 1}) • `
                                    : ""}
                                  {formatDateTimeVi(run.created_at)}
                                </p>
                              </td>
                              <td className="px-3.5 py-2.5 whitespace-nowrap">
                                <Badge variant="default">
                                  {run.export_format.toUpperCase()}
                                </Badge>
                              </td>
                              <td className="px-3.5 py-2.5 text-xs text-text-secondary whitespace-nowrap">
                                {formatTriggerTypeLabel(run.trigger_type)}
                              </td>
                              <td className="px-3.5 py-2.5 text-right text-xs text-text-secondary tabular-nums whitespace-nowrap">
                                {run.row_count !== null
                                  ? `${formatNumberVi(run.row_count)} dòng`
                                  : "—"}{" "}
                                • {formatFileSizeVi(run.file_size_bytes)}
                              </td>
                              <td className="px-3.5 py-2.5 whitespace-nowrap">
                                <Badge
                                  variant={getExportStatusVariant(run.status)}
                                >
                                  {formatExportStatusLabel(run.status)}
                                </Badge>
                                {run.error_message ? (
                                  <p className="mt-1 max-w-[220px] truncate text-xs text-red-600">
                                    {run.error_message}
                                  </p>
                                ) : null}
                              </td>
                              <td className="px-3.5 py-2.5 whitespace-nowrap">
                                <Badge variant={delivBadge.variant}>
                                  {delivBadge.label}
                                </Badge>
                              </td>
                              <td className="px-3.5 py-2.5 text-right whitespace-nowrap">
                                <div className="inline-flex items-center gap-1.5">
                                  {run.has_download ? (
                                    <Button
                                      type="button"
                                      size="sm"
                                      variant="outline"
                                      data-testid={`download-export-${run.export_id}`}
                                      disabled={
                                        downloadingRunId === run.export_id
                                      }
                                      onClick={() =>
                                        void handleDownloadStoredRun(run)
                                      }
                                    >
                                      <Download className="h-3.5 w-3.5" />
                                      <span>Tải tệp</span>
                                    </Button>
                                  ) : null}
                                  {canManageReports && run.has_download ? (
                                    <Button
                                      type="button"
                                      size="sm"
                                      variant="ghost"
                                      onClick={() =>
                                        setSelectedDeliveryExportId(
                                          run.export_id,
                                        )
                                      }
                                    >
                                      <Mail className="h-3.5 w-3.5" />
                                      <span>Thư</span>
                                    </Button>
                                  ) : null}
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Recurring Schedules + Email Delivery Governance */}
            <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
              {/* Recurring Report Schedules */}
              <Card className="border-border bg-surface shadow-xs lg:col-span-6">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <Clock className="h-4 w-4 text-primary" />
                    <span>Lịch tạo báo cáo định kỳ</span>
                  </CardTitle>
                  <CardDescription>
                    Tự động chụp báo cáo theo chu kỳ thông qua bộ xử lý nền, lưu
                    vào lịch sử xuất mà không làm nghẽn giao diện.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  {canManageJobs ? (
                    <form
                      noValidate
                      onSubmit={handleCreateSchedule}
                      className="space-y-3 rounded-xl border border-border/80 bg-surface-subtle/40 p-3.5"
                    >
                      <p className="text-xs font-semibold text-on-surface">
                        Thêm lịch chụp báo cáo mới
                      </p>
                      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                        <div>
                          <label
                            htmlFor="sched-name"
                            className="mb-1 block text-xs font-medium text-text-secondary"
                          >
                            Tên lịch định kỳ
                          </label>
                          <input
                            id="sched-name"
                            type="text"
                            value={schedName}
                            maxLength={120}
                            placeholder="Chốt doanh thu mỗi ngày"
                            onChange={(e) => setSchedName(e.target.value)}
                            className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                          />
                        </div>
                        <div>
                          <label
                            htmlFor="sched-report-type"
                            className="mb-1 block text-xs font-medium text-text-secondary"
                          >
                            Loại báo cáo
                          </label>
                          <select
                            id="sched-report-type"
                            value={schedReportType}
                            onChange={(e) =>
                              setSchedReportType(e.target.value as ReportType)
                            }
                            className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                          >
                            {permittedReportTypes.map((item) => (
                              <option key={item.type} value={item.type}>
                                {item.label}
                              </option>
                            ))}
                          </select>
                        </div>
                        <div>
                          <label
                            htmlFor="sched-format"
                            className="mb-1 block text-xs font-medium text-text-secondary"
                          >
                            Định dạng tệp
                          </label>
                          <select
                            id="sched-format"
                            value={schedFormat}
                            onChange={(e) =>
                              setSchedFormat(
                                e.target.value as ReportExportFormat,
                              )
                            }
                            className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                          >
                            <option value="xlsx">Excel (.xlsx)</option>
                            <option value="csv">CSV (.csv)</option>
                          </select>
                        </div>
                        <div>
                          <label
                            htmlFor="sched-interval"
                            className="mb-1 block text-xs font-medium text-text-secondary"
                          >
                            Chu kỳ thực hiện
                          </label>
                          <select
                            id="sched-interval"
                            value={schedInterval}
                            onChange={(e) =>
                              setSchedInterval(Number(e.target.value))
                            }
                            className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                          >
                            <option value={60}>Mỗi 60 phút</option>
                            <option value={360}>Mỗi 6 giờ</option>
                            <option value={1440}>Mỗi ngày (24 giờ)</option>
                            <option value={10080}>Mỗi tuần (7 ngày)</option>
                          </select>
                        </div>
                        {canViewOrg && orgLocations.length > 0 ? (
                          <div className="sm:col-span-2">
                            <label
                              htmlFor="sched-loc"
                              className="mb-1 block text-xs font-medium text-text-secondary"
                            >
                              Phạm vi đơn vị
                            </label>
                            <select
                              id="sched-loc"
                              value={schedLocationId}
                              onChange={(e) =>
                                setSchedLocationId(e.target.value)
                              }
                              className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            >
                              <option value="">Toàn bộ phạm vi được cấp</option>
                              {orgLocations.map((l) => (
                                <option
                                  key={l.location_id}
                                  value={l.location_id}
                                >
                                  {l.location_name}
                                </option>
                              ))}
                            </select>
                          </div>
                        ) : null}
                      </div>
                      <Button type="submit" size="sm" disabled={schedSaving}>
                        {schedSaving ? "Đang tạo..." : "Tạo lịch báo cáo"}
                      </Button>
                    </form>
                  ) : !canViewJobs ? (
                    <p className="text-xs text-text-secondary">
                      Tài khoản hiện tại không có quyền xem hoặc quản lý lịch tự
                      động.
                    </p>
                  ) : null}

                  {workspace && workspace.schedules.length > 0 ? (
                    <div className="space-y-2">
                      {workspace.schedules.map((sch) => (
                        <div
                          key={sch.schedule_id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border p-3 text-xs"
                        >
                          <div>
                            <p className="font-semibold text-on-surface">
                              {sch.name}{" "}
                              <span className="font-normal text-text-secondary">
                                • {sch.target_label ?? sch.target_ref}
                              </span>
                            </p>
                            <p className="text-text-muted">
                              Chu kỳ {formatNumberVi(sch.interval_minutes)} phút
                              {sch.location_name
                                ? ` • ${sch.location_name}`
                                : ""}
                            </p>
                          </div>
                          <div className="flex items-center gap-1.5">
                            <Badge
                              variant={sch.is_enabled ? "success" : "neutral"}
                            >
                              {sch.is_enabled ? "Đang bật" : "Tạm dừng"}
                            </Badge>
                            {canManageJobs ? (
                              <>
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="outline"
                                  onClick={async () => {
                                    await triggerJobScheduleNow(
                                      sch.schedule_id,
                                    );
                                    await loadWorkspaceAsync({ silent: true });
                                  }}
                                >
                                  <Play className="h-3 w-3" />
                                  <span>Chạy ngay</span>
                                </Button>
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="ghost"
                                  onClick={async () => {
                                    await updateJobSchedule(sch.schedule_id, {
                                      is_enabled: !sch.is_enabled,
                                    });
                                    await loadWorkspaceAsync({ silent: true });
                                  }}
                                >
                                  {sch.is_enabled ? "Tắt" : "Bật"}
                                </Button>
                              </>
                            ) : null}
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : canViewJobs ? (
                    <p className="text-xs text-text-muted">
                      Chưa có lịch chụp báo cáo định kỳ nào đang cấu hình.
                    </p>
                  ) : null}
                </CardContent>
              </Card>

              {/* Fail-Closed Email Delivery Governance & Honest Preview */}
              <Card
                className="border-border bg-surface shadow-xs lg:col-span-6"
                data-testid="report-delivery-governance-card"
              >
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <CardTitle className="flex items-center gap-2 text-base">
                      <Mail className="h-4 w-4 text-primary" />
                      <span>Kiểm soát gửi thư điện tử báo cáo</span>
                    </CardTitle>
                    {workspace ? (
                      <Badge
                        variant={
                          formatProviderReadinessLabel(
                            workspace.delivery_policy.provider_status,
                          ).variant
                        }
                      >
                        {
                          formatProviderReadinessLabel(
                            workspace.delivery_policy.provider_status,
                          ).label
                        }
                      </Badge>
                    ) : null}
                  </div>
                  <CardDescription>
                    {workspace?.delivery_policy.provider_message ??
                      "Chỉ gửi thư tới người nhận nằm trong danh sách ủy quyền khi dịch vụ thư đã cấu hình và bật."}
                  </CardDescription>
                </CardHeader>

                <CardContent className="space-y-4">
                  {canManageReports ? (
                    <form
                      noValidate
                      onSubmit={handleSaveDeliveryPolicy}
                      className="space-y-2.5 rounded-xl border border-border/80 bg-surface-subtle/40 p-3.5"
                    >
                      <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-on-surface">
                        <input
                          type="checkbox"
                          checked={policyEnabled}
                          onChange={(e) => setPolicyEnabled(e.target.checked)}
                          className="h-4 w-4 rounded border-border text-primary"
                        />
                        <span>
                          Cho phép gửi báo cáo qua thư điện tử tới danh sách ủy
                          quyền
                        </span>
                      </label>

                      <div>
                        <label
                          htmlFor="policy-recipients"
                          className="mb-1 block text-xs font-medium text-text-secondary"
                        >
                          Danh sách địa chỉ nhận được ủy quyền (cách nhau bằng
                          dấu phẩy)
                        </label>
                        <input
                          id="policy-recipients"
                          type="text"
                          value={policyRecipientsText}
                          placeholder="ban-giam-doc@congty.vn, ke-toan@congty.vn"
                          onChange={(e) =>
                            setPolicyRecipientsText(e.target.value)
                          }
                          className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        />
                      </div>

                      <label className="flex cursor-pointer items-center gap-2 text-xs text-text-secondary">
                        <input
                          type="checkbox"
                          checked={policyRequireRows}
                          onChange={(e) =>
                            setPolicyRequireRows(e.target.checked)
                          }
                          className="h-4 w-4 rounded border-border text-primary"
                        />
                        <span>Không gửi tệp rỗng (0 dòng dữ liệu)</span>
                      </label>

                      {policyFeedback ? (
                        <p
                          role="status"
                          className="text-xs font-medium text-teal-800"
                        >
                          {policyFeedback}
                        </p>
                      ) : null}
                      {policyError ? (
                        <p
                          role="alert"
                          className="text-xs font-medium text-red-700"
                        >
                          {policyError}
                        </p>
                      ) : null}

                      <Button
                        type="submit"
                        size="sm"
                        variant="outline"
                        data-testid="save-delivery-policy-btn"
                        disabled={policySaving}
                      >
                        {policySaving ? "Đang lưu..." : "Lưu chính sách ủy quyền"}
                      </Button>
                    </form>
                  ) : null}

                  {/* Honest Email Preview & Controlled Send */}
                  {canManageReports && selectedDeliveryRun ? (
                    <form
                      noValidate
                      onSubmit={handleAttemptEmailDelivery}
                      className="space-y-2.5 rounded-xl border border-border p-3.5 text-xs"
                    >
                      <p className="font-semibold text-on-surface">
                        Xem trước nội dung thư & Gửi kiểm soát
                      </p>
                      <div className="rounded-lg bg-surface-subtle p-2.5 space-y-1 text-text-secondary">
                        <p>
                          <strong className="text-on-surface">Tiêu đề:</strong>{" "}
                          [Bán Lẻ Thông Minh] {selectedDeliveryRun.report_title}{" "}
                          ({selectedDeliveryRun.export_format.toUpperCase()})
                        </p>
                        <p>
                          <strong className="text-on-surface">Đính kèm:</strong>{" "}
                          {selectedDeliveryRun.artifact_filename ?? "—"} (
                          {formatNumberVi(selectedDeliveryRun.row_count ?? 0)}{" "}
                          dòng)
                        </p>
                      </div>

                      <div>
                        <label
                          htmlFor="deliver-recipient-input"
                          className="mb-1 block font-medium text-text-secondary"
                        >
                          Người nhận (phải thuộc danh sách ủy quyền)
                        </label>
                        <input
                          id="deliver-recipient-input"
                          type="text"
                          value={deliveryRecipientInput}
                          placeholder="ban-giam-doc@congty.vn"
                          onChange={(e) =>
                            setDeliveryRecipientInput(e.target.value)
                          }
                          className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        />
                      </div>

                      {deliveryFeedback ? (
                        <p
                          role="status"
                          className="font-medium text-teal-800"
                        >
                          {deliveryFeedback}
                        </p>
                      ) : null}
                      {deliveryError ? (
                        <p role="alert" className="font-medium text-red-700">
                          {deliveryError}
                        </p>
                      ) : null}

                      <Button
                        type="submit"
                        size="sm"
                        data-testid="trigger-email-delivery-btn"
                        disabled={deliverySending}
                      >
                        <Mail className="h-3.5 w-3.5" />
                        <span>
                          {deliverySending
                            ? "Đang kiểm tra & gửi..."
                            : "Gửi báo cáo qua thư"}
                        </span>
                      </Button>
                    </form>
                  ) : null}

                  {workspace && workspace.delivery_logs.length > 0 ? (
                    <div className="space-y-1.5 border-t border-border/70 pt-3">
                      <p className="text-xs font-semibold text-on-surface">
                        Nhật ký kiểm toán gửi thư gần đây
                      </p>
                      {workspace.delivery_logs.slice(0, 5).map((log) => {
                        const badge = formatDeliveryStatusLabel(
                          log.delivery_status,
                        );
                        return (
                          <div
                            key={log.delivery_id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border/70 px-2.5 py-2 text-xs"
                          >
                            <div>
                              <p className="font-medium text-on-surface">
                                {log.recipient_email}
                              </p>
                              <p className="text-text-muted">
                                {log.status_reason}
                              </p>
                            </div>
                            <Badge variant={badge.variant}>{badge.label}</Badge>
                          </div>
                        );
                      })}
                    </div>
                  ) : null}
                </CardContent>
              </Card>
            </div>
          </div>
        ) : null}
      </div>

      {/* Printable Document (Full filtered rows, multi-page A4 landscape) */}
      {printSource ? (
        <PrintableReportDocument
          printSource={printSource}
          aiResult={null}
          trendAiResult={trendAiResult}
          includeTrendAiInPrint={
            includeTrendAiInPrint &&
            trendAiFingerprint === currentTrendFilterFingerprint
          }
          locationNameById={locationNameById}
          brandProfile={workspace?.brand_profile ?? null}
        />
      ) : null}
    </div>
  );
}
