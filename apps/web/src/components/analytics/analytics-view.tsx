"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Banknote,
  BarChart3,
  Bookmark,
  BookOpen,
  Building2,
  CalendarRange,
  CheckCircle2,
  ChevronDown,
  ExternalLink,
  FileSpreadsheet,
  Filter,
  GitBranch,
  Info,
  Layers,
  Lock,
  PackageCheck,
  Receipt,
  RefreshCw,
  RotateCcw,
  ShoppingBag,
  Sparkles,
  Target,
  Trash2,
  TrendingUp,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { API_STATUS_REFRESH_EVENT } from "@/components/layout/api-status-badge";
import {
  buildAdvisorHref,
  parseAdvisorFiltersFromSearchParams,
} from "@/components/advisor/advisor-helpers";
import { buildReportsHrefFromDashboardFilters } from "@/components/dashboard/dashboard-helpers";
import { parseHealthWindowParam } from "@/components/health/health-helpers";
import { MetricDefinitionsDrawer } from "@/components/metrics/metric-definitions-drawer";

const BusinessHealthWorkspace = dynamic(
  () =>
    import("@/components/health/business-health-workspace").then(
      (mod) => mod.BusinessHealthWorkspace,
    ),
  {
    loading: () => (
      <div className="space-y-4" aria-label="Đang tải sức khỏe doanh nghiệp">
        <Skeleton className="h-14 w-full rounded-xl" />
        <Skeleton className="h-80 w-full rounded-xl" />
      </div>
    ),
  },
);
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
  createAnalyticsSavedView,
  createBusinessTarget,
  deleteAnalyticsSavedView,
  fetchAnalyticsSavedViews,
  fetchBusinessTargets,
  fetchDeepAnalytics,
  fetchOrgLocations,
  updateBusinessTarget,
  type DeepAnalyticsFilters,
} from "@/lib/api/client";
import {
  formatCompactVnd,
  formatCurrency,
  formatDateVi,
  formatNumberVi,
  formatShortDateVi,
} from "@/lib/formatters/retail";
import {
  formatUserFacingError,
  mapSourceLayerLabel,
} from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import {
  type AnalyticsSavedViewItem,
  type AnalyticsWorkspaceTab,
  buildSalesDrilldownHref,
  type BusinessTargetProgressItem,
  type DeepAnalyticsResponse,
  type DimensionPerformanceItem,
  getBucketComparisonDisplay,
  getPacingBadgeVariant,
  type GrainBucketPoint,
  type ProductAbcXyzItem,
  type TargetPeriodType,
} from "@/types/analytics-deep";
import type { MetricCompareMode, MetricGrain } from "@/types/metrics";
import type { OrgLocationItem } from "@/types/organization";

export interface AnalyticsViewProps {
  canViewAnalytics?: boolean;
  canManageTargets?: boolean;
  canViewOrg?: boolean;
  canViewSales?: boolean;
  canViewProducts?: boolean;
  canViewCost?: boolean;
  canViewInventory?: boolean;
  canAdjustInventory?: boolean;
  canUseAi?: boolean;
}

interface FilterFormState {
  startDate: string;
  endDate: string;
  category: string;
  productId: string;
  channel: string;
  locationId: string;
  grain: MetricGrain;
  compareMode: MetricCompareMode;
}

const DEFAULT_FILTER_STATE: FilterFormState = {
  startDate: "",
  endDate: "",
  category: "",
  productId: "",
  channel: "",
  locationId: "",
  grain: "day",
  compareMode: "none",
};

const PRIMARY_WORKSPACE_TABS: readonly {
  key: AnalyticsWorkspaceTab;
  label: string;
  icon: typeof BarChart3;
}[] = [
  { key: "advisor", label: "Cố vấn kinh doanh", icon: Sparkles },
  { key: "health", label: "Sức khỏe doanh nghiệp", icon: Activity },
  { key: "overview", label: "Đa chiều & kỳ", icon: BarChart3 },
] as const;

const DEEP_TOOL_TABS: readonly {
  key: AnalyticsWorkspaceTab;
  label: string;
}[] = [
  { key: "abc_xyz", label: "Phân nhóm A/B/C – X/Y/Z" },
  { key: "decomposition", label: "Cầu nối biến động & Giá – Lượng" },
  { key: "seasonality", label: "Mùa vụ & chuẩn đối chiếu" },
  { key: "targets", label: "Chỉ tiêu theo kỳ & đơn vị" },
] as const;

const GRAIN_LABELS: Readonly<Record<MetricGrain, string>> = {
  day: "Theo ngày",
  week: "Theo tuần",
  month: "Theo tháng",
  year: "Theo năm",
};

const COMPARE_LABELS: Readonly<Record<MetricCompareMode, string>> = {
  none: "Không so sánh kỳ",
  previous_period: "Kỳ liền trước tương đương",
  same_period_last_year: "Cùng kỳ năm trước",
};

function emptySubscribe(): () => void {
  return () => {};
}

function parseTabParam(raw: string | null): AnalyticsWorkspaceTab {
  if (raw === "advisor") return "advisor";
  if (raw === "health") return "health";
  if (raw === "abc_xyz") return "abc_xyz";
  if (raw === "decomposition") return "decomposition";
  if (raw === "seasonality") return "seasonality";
  if (raw === "targets") return "targets";
  return "overview";
}

function parseGrainParam(raw: string | null): MetricGrain {
  if (raw === "week" || raw === "month" || raw === "year") return raw;
  return "day";
}

function parseCompareParam(raw: string | null): MetricCompareMode {
  if (raw === "previous_period" || raw === "same_period_last_year") return raw;
  return "none";
}

function parseFiltersFromParams(sp: URLSearchParams): FilterFormState {
  const s = (sp.get("start_date") ?? "").trim();
  const e = (sp.get("end_date") ?? "").trim();
  return {
    startDate: /^\d{4}-\d{2}-\d{2}$/.test(s) ? s : "",
    endDate: /^\d{4}-\d{2}-\d{2}$/.test(e) ? e : "",
    category: (sp.get("category") ?? "").trim(),
    productId: (sp.get("product_id") ?? "").trim(),
    channel: (sp.get("channel") ?? "").trim(),
    locationId: (sp.get("location_id") ?? "").trim(),
    grain: parseGrainParam(sp.get("grain")),
    compareMode: parseCompareParam(sp.get("compare_mode")),
  };
}

function serializeStateToQuery(
  filters: FilterFormState,
  tab: AnalyticsWorkspaceTab,
): string {
  const sp = new URLSearchParams();
  if (filters.startDate) sp.set("start_date", filters.startDate);
  if (filters.endDate) sp.set("end_date", filters.endDate);
  if (filters.category) sp.set("category", filters.category);
  if (filters.productId) sp.set("product_id", filters.productId);
  if (filters.channel) sp.set("channel", filters.channel);
  if (filters.locationId) sp.set("location_id", filters.locationId);
  if (filters.grain !== "day") sp.set("grain", filters.grain);
  if (filters.compareMode !== "none") {
    sp.set("compare_mode", filters.compareMode);
  }
  if (tab !== "overview") sp.set("tab", tab);
  return sp.toString();
}

function formatPctVi(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  return `${value.toLocaleString("vi-VN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })}%`;
}

function formatSignedVnd(value: number | null | undefined, currency: string): string {
  if (value === null || value === undefined) return "—";
  if (value === 0) return formatCurrency(0, currency);
  const absText = formatCurrency(Math.abs(value), currency);
  return value > 0 ? `+${absText}` : `-${absText}`;
}

function AnalyticsSkeleton() {
  return (
    <div
      className="space-y-4"
      aria-label="Đang tải dữ liệu phân tích chuyên sâu"
    >
      <Skeleton className="h-24 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
      </div>
      <Skeleton className="h-[320px] w-full rounded-xl" />
    </div>
  );
}

interface GrainTooltipProps {
  active?: boolean;
  payload?: readonly { payload?: GrainBucketPoint }[];
  currency: string;
}

function GrainSeriesTooltip({ active, payload, currency }: GrainTooltipProps) {
  const pt = payload?.[0]?.payload;
  if (!active || !pt) return null;
  const cmp = getBucketComparisonDisplay(pt);
  return (
    <div className="rounded-lg border border-border bg-surface px-3.5 py-2.5 text-xs shadow-md">
      <p className="font-semibold text-on-surface">{pt.label}</p>
      <div className="mt-1.5 space-y-1 text-text-secondary">
        <div className="flex items-center justify-between gap-4">
          <span>Doanh thu:</span>
          <span className="font-semibold text-primary tabular-nums">
            {formatCurrency(pt.revenue, currency)}
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span>Đơn hàng duy nhất:</span>
          <span className="font-medium text-on-surface tabular-nums">
            {formatNumberVi(pt.orders_count)}
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span>Sản lượng:</span>
          <span className="font-medium text-on-surface tabular-nums">
            {formatNumberVi(pt.units_sold)}
          </span>
        </div>
        {pt.bucket_comparison_status !== "NOT_REQUESTED" ? (
          <div className="flex items-center justify-between gap-4 border-t border-border pt-1">
            <span>So sánh kỳ:</span>
            <span className="font-medium text-on-surface tabular-nums">
              {cmp.text}
            </span>
          </div>
        ) : null}
      </div>
    </div>
  );
}

export function AnalyticsView({
  canViewAnalytics = true,
  canManageTargets = false,
  canViewOrg = false,
  canViewSales = false,
  canViewProducts = false,
  canUseAi = false,
}: AnalyticsViewProps = {}) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const searchParamsString = searchParams.toString();

  const initialParsed = useMemo(
    () => parseFiltersFromParams(new URLSearchParams(searchParamsString)),
    [searchParamsString],
  );
  const activeTab = parseTabParam(searchParams.get("tab"));
  const isDeepAnalyticsTab = activeTab !== "health" && activeTab !== "advisor";

  const [status, setStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [errorMessage, setErrorMessage] = useState("");
  const [isRefreshing, setIsRefreshing] = useState(false);

  const [data, setData] = useState<DeepAnalyticsResponse | null>(null);
  const [targets, setTargets] = useState<BusinessTargetProgressItem[]>([]);
  const [savedViews, setSavedViews] = useState<AnalyticsSavedViewItem[]>([]);
  const [orgLocations, setOrgLocations] = useState<OrgLocationItem[]>([]);
  const [productCatalog, setProductCatalog] = useState<
    { id: string; label: string }[]
  >([]);

  const [draftFilters, setDraftFilters] =
    useState<FilterFormState>(initialParsed);
  const [appliedFilters, setAppliedFilters] =
    useState<FilterFormState>(initialParsed);
  const [validationWarning, setValidationWarning] = useState("");
  const [definitionsOpen, setDefinitionsOpen] = useState(false);

  // ABC filter inside ABC/XYZ tab
  const [abcFilter, setAbcFilter] = useState<
    "ALL" | "A" | "B" | "C" | "SLOW"
  >("ALL");

  // Save view form state
  const [saveViewOpen, setSaveViewOpen] = useState(false);
  const [saveViewName, setSaveViewName] = useState("");
  const [saveViewShared, setSaveViewShared] = useState(false);
  const [isSavingView, setIsSavingView] = useState(false);

  // Create target form state
  const [targetTitle, setTargetTitle] = useState("");
  const [targetPeriodType, setTargetPeriodType] =
    useState<TargetPeriodType>("MONTH");
  const [targetStart, setTargetStart] = useState("");
  const [targetEnd, setTargetEnd] = useState("");
  const [targetLocationId, setTargetLocationId] = useState("");
  const [targetCategory, setTargetCategory] = useState("");
  const [targetRevenueInput, setTargetRevenueInput] = useState("50000000");
  const [targetOrdersInput, setTargetOrdersInput] = useState("");
  const [targetNotesInput, setTargetNotesInput] = useState("");
  const [isSubmittingTarget, setIsSubmittingTarget] = useState(false);

  const [feedback, setFeedback] = useState<{
    tone: "success" | "warning" | "danger";
    message: string;
  } | null>(null);

  const committedQueryRef = useRef<string | null>(null);
  const hasLoadedDataRef = useRef(false);
  const abortRef = useRef<AbortController | null>(null);

  const isClient = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );

  const loadWorkspace = useCallback(
    async (
      filters: FilterFormState,
      options?: { silent?: boolean; signal?: AbortSignal },
    ) => {
      if (!canViewAnalytics) return;
      if (options?.silent) {
        setIsRefreshing(true);
      } else {
        setStatus("loading");
      }
      setErrorMessage("");

      const apiFilters: DeepAnalyticsFilters = {
        startDate: filters.startDate || undefined,
        endDate: filters.endDate || undefined,
        category: filters.category || undefined,
        productId: filters.productId || undefined,
        channel: filters.channel || undefined,
        locationId: filters.locationId || undefined,
        grain: filters.grain,
        compareMode: filters.compareMode,
      };

      try {
        const [deepRes, targetsRes, viewsRes] = await Promise.all([
          fetchDeepAnalytics(apiFilters, options?.signal),
          fetchBusinessTargets(
            {
              locationId: filters.locationId || undefined,
              category: filters.category || undefined,
            },
            options?.signal,
          ),
          fetchAnalyticsSavedViews(options?.signal),
        ]);
        hasLoadedDataRef.current = true;
        setData(deepRes);
        setTargets(targetsRes.items);
        setSavedViews(viewsRes.items);

        // Populate product dropdown catalog when unfiltered by product
        if (!filters.productId && deepRes.pareto_abc_xyz.items.length > 0) {
          setProductCatalog(
            deepRes.pareto_abc_xyz.items.slice(0, 120).map((it) => ({
              id: it.product_id,
              label: `${it.product_name} (${it.product_id})`,
            })),
          );
        }
        // Seed default target dates from dataset range when blank
        if (deepRes.available_date_range) {
          const maxEnd = deepRes.available_date_range.end_date;
          const monthStart = `${maxEnd.slice(0, 7)}-01`;
          setTargetStart((prev) => prev || monthStart);
          setTargetEnd((prev) => prev || maxEnd);
        }
        setStatus("ready");
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setErrorMessage(
          formatUserFacingError(
            error,
            "Không thể tải dữ liệu phân tích chuyên sâu. Vui lòng thử lại.",
          ),
        );
        setStatus("error");
      } finally {
        if (!options?.signal?.aborted) {
          setIsRefreshing(false);
        }
      }
    },
    [canViewAnalytics],
  );

  // Load Org Locations once when authorized AND a deep-analytics tab is active
  useEffect(() => {
    if (!canViewOrg || !isDeepAnalyticsTab) return;
    const controller = new AbortController();
    void fetchOrgLocations(false, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        setOrgLocations(
          res.items.filter(
            (loc) => !loc.is_system_unknown && loc.status === "ACTIVE",
          ),
        );
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [canViewOrg, isDeepAnalyticsTab]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  // Redirect legacy client-side tab=advisor directly to /advisor without fetching deep analytics
  useEffect(() => {
    if (activeTab !== "advisor") return;
    const sp = new URLSearchParams(searchParamsString);
    router.replace(buildAdvisorHref(parseAdvisorFiltersFromSearchParams(sp)));
  }, [activeTab, router, searchParamsString]);

  // Sync URL -> state on initial mount or browser Back/Forward (ONLY for deep-analytics tabs!)
  useEffect(() => {
    if (!canViewAnalytics || !isDeepAnalyticsTab) return;
    const sp = new URLSearchParams(searchParamsString);
    const parsedFilters = parseFiltersFromParams(sp);
    const filterOnlyKey = serializeStateToQuery(parsedFilters, "overview");

    if (
      committedQueryRef.current !== null &&
      committedQueryRef.current === filterOnlyKey
    ) {
      return;
    }

    const previousCommitted = committedQueryRef.current;
    const isInitial = previousCommitted === null;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    const timer = window.setTimeout(() => {
      committedQueryRef.current = filterOnlyKey;
      setDraftFilters(parsedFilters);
      setAppliedFilters(parsedFilters);
      setValidationWarning("");
      void loadWorkspace(parsedFilters, {
        silent: !isInitial && hasLoadedDataRef.current,
        signal: controller.signal,
      });
    }, 0);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
      if (
        !hasLoadedDataRef.current &&
        committedQueryRef.current === filterOnlyKey
      ) {
        committedQueryRef.current = previousCommitted;
      }
    };
  }, [canViewAnalytics, isDeepAnalyticsTab, loadWorkspace, searchParamsString]);

  const commitFiltersAndTab = useCallback(
    (nextFilters: FilterFormState, nextTab: AnalyticsWorkspaceTab) => {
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
      setDraftFilters(nextFilters);
      setAppliedFilters(nextFilters);

      const filterOnlyKey = serializeStateToQuery(nextFilters, "overview");
      const fullQuery = serializeStateToQuery(nextFilters, nextTab);
      const filtersChanged = committedQueryRef.current !== filterOnlyKey;
      committedQueryRef.current = filterOnlyKey;

      const nextHref = fullQuery ? `${pathname}?${fullQuery}` : pathname;
      if (typeof window !== "undefined") {
        window.history.replaceState(null, "", nextHref);
      } else {
        router.replace(nextHref, { scroll: false });
      }

      if (filtersChanged) {
        abortRef.current?.abort();
        const controller = new AbortController();
        abortRef.current = controller;
        void loadWorkspace(nextFilters, {
          silent: data !== null,
          signal: controller.signal,
        });
      }
    },
    [data, loadWorkspace, pathname, router],
  );

  const handleTabSwitch = (nextTab: AnalyticsWorkspaceTab) => {
    if (nextTab === "advisor") {
      router.push(
        buildAdvisorHref({
          locationId: appliedFilters.locationId,
          category: appliedFilters.category,
          startDate: appliedFilters.startDate,
          endDate: appliedFilters.endDate,
        }),
      );
      return;
    }
    if (nextTab === activeTab) {
      return;
    }
    const fullQuery = serializeStateToQuery(appliedFilters, nextTab);
    const nextHref = fullQuery ? `${pathname}?${fullQuery}` : pathname;
    if (typeof window !== "undefined") {
      window.history.pushState(null, "", nextHref);
    } else {
      router.push(nextHref, { scroll: false });
    }
  };

  const handleApplyForm = (ev: React.FormEvent<HTMLFormElement>) => {
    ev.preventDefault();
    commitFiltersAndTab(draftFilters, activeTab);
  };

  const handleResetAll = () => {
    commitFiltersAndTab(DEFAULT_FILTER_STATE, activeTab);
  };

  const handleSaveView = async () => {
    const cleanName = saveViewName.trim();
    if (cleanName.length < 2) {
      setFeedback({
        tone: "danger",
        message: "Tên bộ lọc lưu phải dài tối thiểu 2 ký tự.",
      });
      return;
    }
    setIsSavingView(true);
    setFeedback(null);
    try {
      const created = await createAnalyticsSavedView({
        view_name: cleanName,
        is_shared: canManageTargets ? saveViewShared : false,
        config: {
          start_date: appliedFilters.startDate || null,
          end_date: appliedFilters.endDate || null,
          category: appliedFilters.category || null,
          product_id: appliedFilters.productId || null,
          channel: appliedFilters.channel || null,
          location_id: appliedFilters.locationId || null,
          grain: appliedFilters.grain,
          compare_mode: appliedFilters.compareMode,
          active_tab: activeTab,
        },
      });
      setSaveViewName("");
      setSaveViewOpen(false);
      await loadWorkspace(appliedFilters, { silent: true });
      setFeedback({
        tone: "success",
        message: `Đã lưu bộ lọc "${created.view_name}" (${created.is_shared ? "dùng chung nội bộ" : "cá nhân"}).`,
      });
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể lưu bộ lọc phân tích lúc này.",
        ),
      });
    } finally {
      setIsSavingView(false);
    }
  };

  const handleApplySavedView = (view: AnalyticsSavedViewItem) => {
    const cfg = view.config;
    const nextFilters: FilterFormState = {
      startDate: cfg.start_date ?? "",
      endDate: cfg.end_date ?? "",
      category: cfg.category ?? "",
      productId: cfg.product_id ?? "",
      channel: cfg.channel ?? "",
      locationId: cfg.location_id ?? "",
      grain: cfg.grain,
      compareMode: cfg.compare_mode,
    };
    commitFiltersAndTab(nextFilters, cfg.active_tab);
  };

  const handleDeleteSavedView = async (view: AnalyticsSavedViewItem) => {
    setFeedback(null);
    try {
      await deleteAnalyticsSavedView(view.view_id);
      await loadWorkspace(appliedFilters, { silent: true });
      setFeedback({
        tone: "success",
        message: `Đã xóa bộ lọc "${view.view_name}".`,
      });
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể xóa bộ lọc đã lưu lúc này.",
        ),
      });
    }
  };

  const handleCreateTarget = async (ev: React.FormEvent<HTMLFormElement>) => {
    ev.preventDefault();
    const revNum = Number.parseInt(targetRevenueInput, 10);
    const ordNum = targetOrdersInput.trim()
      ? Number.parseInt(targetOrdersInput, 10)
      : null;
    if (targetTitle.trim().length < 3) {
      setFeedback({
        tone: "danger",
        message: "Tên chỉ tiêu kinh doanh phải có ít nhất 3 ký tự.",
      });
      return;
    }
    if (!targetStart || !targetEnd || targetStart > targetEnd) {
      setFeedback({
        tone: "danger",
        message: "Khoảng ngày áp dụng chỉ tiêu không hợp lệ.",
      });
      return;
    }
    if (!Number.isFinite(revNum) || revNum <= 0) {
      setFeedback({
        tone: "danger",
        message: "Chỉ tiêu doanh thu phải là số nguyên dương (VND).",
      });
      return;
    }

    setIsSubmittingTarget(true);
    setFeedback(null);
    try {
      const created = await createBusinessTarget({
        title: targetTitle.trim(),
        period_type: targetPeriodType,
        period_start: targetStart,
        period_end: targetEnd,
        location_id: targetLocationId || null,
        category: targetCategory || null,
        target_revenue_vnd: revNum,
        target_orders: ordNum && ordNum > 0 ? ordNum : null,
        notes: targetNotesInput.trim() || null,
      });
      setTargetTitle("");
      setTargetOrdersInput("");
      setTargetNotesInput("");
      await loadWorkspace(appliedFilters, { silent: true });
      setFeedback({
        tone: "success",
        message: `Đã thiết lập chỉ tiêu "${created.title}" — tiến độ hiện tại đạt ${formatPctVi(created.attainment_pct)}.`,
      });
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể lưu chỉ tiêu kinh doanh lúc này.",
        ),
      });
    } finally {
      setIsSubmittingTarget(false);
    }
  };

  const handleArchiveTarget = async (targetId: string) => {
    setFeedback(null);
    try {
      await updateBusinessTarget(targetId, { status: "ARCHIVED" });
      await loadWorkspace(appliedFilters, { silent: true });
      setFeedback({
        tone: "success",
        message: "Đã chuyển chỉ tiêu sang trạng thái lưu trữ.",
      });
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể lưu trữ chỉ tiêu kinh doanh lúc này.",
        ),
      });
    }
  };

  if (!canViewAnalytics) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center px-6 py-12 text-center">
          <Lock
            className="h-10 w-10 text-text-muted"
            strokeWidth={1.5}
            aria-hidden="true"
          />
          <h2 className="mt-3 text-base font-semibold text-on-surface">
            Không có quyền truy cập phân tích chuyên sâu
          </h2>
          <p className="mt-1 max-w-md text-sm text-text-secondary">
            Tài khoản hiện tại không được cấp quyền xem báo cáo phân tích kinh
            doanh đa chiều.
          </p>
        </CardContent>
      </Card>
    );
  }

  // Independent tabs (health / advisor redirect) NEVER wait for or get blocked by deep-analytics fetches!
  if (activeTab === "advisor") {
    return <AnalyticsSkeleton />;
  }

  if (activeTab === "health") {
    return (
      <div className="space-y-5">
        <Card>
          <CardContent className="p-3.5 sm:p-4">
            <div className="flex flex-col gap-2.5 lg:flex-row lg:items-center lg:justify-between">
              <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                <div
                  role="tablist"
                  aria-label="Các không gian phân tích chính"
                  className="flex flex-wrap items-center gap-1.5"
                >
                  {PRIMARY_WORKSPACE_TABS.map((tab) => {
                    const Icon = tab.icon;
                    const isSelected = activeTab === tab.key;
                    return (
                      <button
                        key={tab.key}
                        type="button"
                        role="tab"
                        aria-selected={isSelected}
                        data-testid={`analytics-tab-${tab.key}`}
                        onClick={() => handleTabSwitch(tab.key)}
                        className={cn(
                          "inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                          isSelected
                            ? "bg-primary text-white shadow-xs"
                            : "border border-border bg-surface text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
                        )}
                      >
                        <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <span>{tab.label}</span>
                      </button>
                    );
                  })}
                </div>
                <div className="flex items-center">
                  <label className="sr-only" htmlFor="analytics-deep-tool-select">
                    Chọn công cụ phân tích chuyên sâu
                  </label>
                  <select
                    id="analytics-deep-tool-select"
                    data-testid="analytics-deep-tool-select"
                    value=""
                    onChange={(e) => {
                      const next = e.target.value as AnalyticsWorkspaceTab | "";
                      if (next) handleTabSwitch(next);
                    }}
                    className="h-8 cursor-pointer rounded-lg border border-border bg-surface px-2.5 text-xs font-semibold text-text-secondary transition-colors hover:bg-surface-subtle hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value="" className="bg-surface text-on-surface">
                      Công cụ chuyên sâu…
                    </option>
                    {DEEP_TOOL_TABS.map((t) => (
                      <option
                        key={t.key}
                        value={t.key}
                        className="bg-surface text-on-surface"
                      >
                        {t.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setDefinitionsOpen(true)}
                className="shrink-0 whitespace-nowrap"
              >
                <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Định nghĩa chỉ số</span>
              </Button>
            </div>
          </CardContent>
        </Card>

        <BusinessHealthWorkspace
          initialLocationId={appliedFilters.locationId}
          initialWindowDays={parseHealthWindowParam(
            searchParams.get("window_days"),
          )}
          canUseAi={canUseAi}
        />

        <MetricDefinitionsDrawer
          open={definitionsOpen}
          onClose={() => setDefinitionsOpen(false)}
        />
      </div>
    );
  }

  if (status === "loading" && !data) {
    return <AnalyticsSkeleton />;
  }

  if (status === "error" || !data) {
    return (
      <Card
        className="border-danger-border bg-danger-bg/60"
        role="alert"
        aria-live="assertive"
      >
        <CardContent className="p-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
            <div
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-danger-bg text-danger-text ring-1 ring-danger-border"
              aria-hidden="true"
            >
              <AlertTriangle className="h-5 w-5" strokeWidth={1.75} />
            </div>
            <div className="flex-1 space-y-2">
              <h2 className="text-base font-semibold text-danger-text">
                Không thể tải không gian phân tích chuyên sâu
              </h2>
              <p className="text-sm leading-relaxed text-danger-text">
                {errorMessage}
              </p>
              <div className="pt-1">
                <Button
                  variant="primary"
                  size="md"
                  onClick={() => {
                    window.dispatchEvent(new Event(API_STATUS_REFRESH_EVENT));
                    void loadWorkspace(appliedFilters);
                  }}
                >
                  <RefreshCw className="h-4 w-4" aria-hidden="true" />
                  <span>Thử lại</span>
                </Button>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>
    );
  }

  const availableRangeLabel = data.available_date_range
    ? `${formatDateVi(data.available_date_range.start_date)} – ${formatDateVi(
        data.available_date_range.end_date,
      )}`
    : "Chưa có dữ liệu";

  const sourceStorageLabel = mapSourceLayerLabel(data.source_layer);
  const hasAnyFilter = Boolean(
    appliedFilters.startDate ||
      appliedFilters.endDate ||
      appliedFilters.category ||
      appliedFilters.productId ||
      appliedFilters.channel ||
      appliedFilters.locationId ||
      appliedFilters.grain !== "day" ||
      appliedFilters.compareMode !== "none",
  );
  const isEmpty = data.totals.total_records === 0;

  const filteredParetoItems: ProductAbcXyzItem[] =
    data.pareto_abc_xyz.items.filter((it) => {
      if (abcFilter === "A") return it.abc_class === "A";
      if (abcFilter === "B") return it.abc_class === "B";
      if (abcFilter === "C") return it.abc_class === "C";
      if (abcFilter === "SLOW") {
        return (
          it.assortment_signal === "SLOW_MOVING_REVIEW" ||
          it.assortment_signal === "ZERO_SALES_IN_SCOPE"
        );
      }
      return true;
    });

  return (
    <div className="space-y-5">
      {/* Unified Single-Row Tab Bar + Actions + Compact Filter Toolbar */}
      <Card>
        <CardContent className="space-y-3 p-3.5 sm:p-4">
          {/* Row 1: Clean Wrapped Primary Tabs + Compact Deep Tools Selector (Zero Clipped Tabs/Scrollbars!) */}
          <div className="flex flex-col gap-2.5 border-b border-border pb-3 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex min-w-0 flex-wrap items-center gap-1.5">
              <div
                role="tablist"
                aria-label="Các không gian phân tích chính"
                className="flex flex-wrap items-center gap-1.5"
              >
                {PRIMARY_WORKSPACE_TABS.map((tab) => {
                  const Icon = tab.icon;
                  const isSelected = activeTab === tab.key;
                  return (
                    <button
                      key={tab.key}
                      type="button"
                      role="tab"
                      aria-selected={isSelected}
                      data-testid={`analytics-tab-${tab.key}`}
                      onClick={() => handleTabSwitch(tab.key)}
                      className={cn(
                        "inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                        isSelected
                          ? "bg-primary text-white shadow-xs"
                          : "border border-border bg-surface text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
                      )}
                    >
                      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      <span>{tab.label}</span>
                    </button>
                  );
                })}
              </div>

              <div className="flex items-center">
                <label className="sr-only" htmlFor="analytics-deep-tool-select">
                  Chọn công cụ phân tích chuyên sâu
                </label>
                <select
                  id="analytics-deep-tool-select"
                  data-testid="analytics-deep-tool-select"
                  value={
                    DEEP_TOOL_TABS.some((t) => t.key === activeTab)
                      ? activeTab
                      : ""
                  }
                  onChange={(e) => {
                    const next = e.target.value as AnalyticsWorkspaceTab | "";
                    if (next) handleTabSwitch(next);
                  }}
                  className={cn(
                    "h-8 cursor-pointer rounded-lg border px-2.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    DEEP_TOOL_TABS.some((t) => t.key === activeTab)
                      ? "border-primary bg-primary text-white"
                      : "border-border bg-surface text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
                  )}
                >
                  <option value="" className="bg-surface text-on-surface">
                    Công cụ chuyên sâu…
                  </option>
                  {DEEP_TOOL_TABS.map((t) => (
                    <option
                      key={t.key}
                      value={t.key}
                      className="bg-surface text-on-surface"
                    >
                      {t.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="flex shrink-0 flex-wrap items-center gap-2">
              <Link
                href={buildReportsHrefFromDashboardFilters(appliedFilters)}
                data-testid="analytics-export-reports-link"
                className="inline-flex h-8 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-on-surface transition-colors hover:border-border-strong hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <FileSpreadsheet className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                <span>Xuất báo cáo</span>
              </Link>

              <Button
                variant="outline"
                size="sm"
                onClick={() => setDefinitionsOpen(true)}
                className="shrink-0 whitespace-nowrap"
              >
                <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Định nghĩa chỉ số</span>
              </Button>

              <Button
                variant="outline"
                size="sm"
                data-testid="open-save-view-btn"
                onClick={() => setSaveViewOpen((prev) => !prev)}
                className="shrink-0 whitespace-nowrap"
              >
                <Bookmark className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Lưu bộ lọc</span>
              </Button>

              <Button
                variant="outline"
                size="sm"
                onClick={() =>
                  void loadWorkspace(appliedFilters, { silent: true })
                }
                disabled={isRefreshing}
                className="shrink-0 whitespace-nowrap"
              >
                <RefreshCw
                  className={cn(
                    "h-3.5 w-3.5",
                    isRefreshing && "animate-spin motion-reduce:animate-none",
                  )}
                  aria-hidden="true"
                />
                <span>Làm mới</span>
              </Button>
            </div>
          </div>

          {/* Saved Views Strip */}
          {savedViews.length > 0 || saveViewOpen ? (
            <div
              data-testid="analytics-saved-views-bar"
              className="space-y-2 border-b border-border pb-3"
            >
              {savedViews.length > 0 ? (
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="font-medium text-text-secondary">
                    Bộ lọc đã lưu:
                  </span>
                  {savedViews.map((v) => (
                    <div
                      key={v.view_id}
                      data-testid={`saved-view-chip-${v.view_id}`}
                      className="inline-flex items-center gap-1 rounded-lg border border-border bg-neutral/70 px-2.5 py-1"
                    >
                      <button
                        type="button"
                        onClick={() => handleApplySavedView(v)}
                        className="cursor-pointer rounded font-medium text-on-surface hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        {v.view_name}
                      </button>
                      {v.is_shared ? (
                        <Badge variant="teal" className="text-[10px]">
                          Chung
                        </Badge>
                      ) : null}
                      {v.is_owner ? (
                        <button
                          type="button"
                          aria-label={`Xóa bộ lọc ${v.view_name}`}
                          data-testid={`delete-saved-view-${v.view_id}`}
                          onClick={() => void handleDeleteSavedView(v)}
                          className="ml-0.5 cursor-pointer rounded p-0.5 text-text-muted hover:text-danger-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          <Trash2 className="h-3 w-3" aria-hidden="true" />
                        </button>
                      ) : null}
                    </div>
                  ))}
                </div>
              ) : null}

              {saveViewOpen ? (
                <div className="flex flex-col gap-2 rounded-lg border border-primary bg-primary-soft/25 p-2.5 sm:flex-row sm:items-center">
                  <input
                    id="save-view-name-input"
                    type="text"
                    value={saveViewName}
                    onChange={(ev) => setSaveViewName(ev.target.value)}
                    placeholder="Nhập tên bộ lọc (ví dụ: So sánh tháng Đồ uống)..."
                    className="h-8 flex-1 rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                  {canManageTargets ? (
                    <label className="inline-flex items-center gap-1.5 text-xs whitespace-nowrap text-on-surface">
                      <input
                        type="checkbox"
                        checked={saveViewShared}
                        onChange={(ev) => setSaveViewShared(ev.target.checked)}
                        className="rounded border-border"
                      />
                      <span>Chia sẻ đội ngũ</span>
                    </label>
                  ) : null}
                  <div className="flex items-center gap-2">
                    <Button
                      type="button"
                      variant="primary"
                      size="sm"
                      disabled={isSavingView}
                      data-testid="save-analytics-view-btn"
                      onClick={() => void handleSaveView()}
                    >
                      <span>{isSavingView ? "Đang lưu..." : "Xác nhận lưu"}</span>
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setSaveViewOpen(false)}
                    >
                      <span>Hủy</span>
                    </Button>
                  </div>
                </div>
              ) : null}
            </div>
          ) : null}

          {/* Compact Filter Form */}
            <form noValidate onSubmit={handleApplyForm} className="space-y-2.5">
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 xl:grid-cols-8">
              <div>
                <label
                  htmlFor="analytics-start-date"
                  className="block text-[11px] font-medium text-text-secondary"
                >
                  Từ ngày
                </label>
                <input
                  id="analytics-start-date"
                  type="date"
                  min={data.available_date_range?.start_date}
                  max={data.available_date_range?.end_date}
                  value={draftFilters.startDate}
                  onChange={(e) =>
                    setDraftFilters((p) => ({
                      ...p,
                      startDate: e.target.value,
                    }))
                  }
                  className="mt-1 h-8.5 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>

              <div>
                <label
                  htmlFor="analytics-end-date"
                  className="block text-[11px] font-medium text-text-secondary"
                >
                  Đến ngày
                </label>
                <input
                  id="analytics-end-date"
                  type="date"
                  min={data.available_date_range?.start_date}
                  max={data.available_date_range?.end_date}
                  value={draftFilters.endDate}
                  onChange={(e) =>
                    setDraftFilters((p) => ({ ...p, endDate: e.target.value }))
                  }
                  className="mt-1 h-8.5 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>

              <div>
                <label
                  htmlFor="analytics-grain"
                  className="block text-[11px] font-medium text-text-secondary"
                >
                  Mức gộp kỳ
                </label>
                <select
                  id="analytics-grain"
                  value={draftFilters.grain}
                  onChange={(e) =>
                    setDraftFilters((p) => ({
                      ...p,
                      grain: e.target.value as MetricGrain,
                    }))
                  }
                  className="mt-1 h-8.5 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <option value="day">{GRAIN_LABELS.day}</option>
                  <option value="week">{GRAIN_LABELS.week}</option>
                  <option value="month">{GRAIN_LABELS.month}</option>
                  <option value="year">{GRAIN_LABELS.year}</option>
                </select>
              </div>

              <div>
                <label
                  htmlFor="analytics-compare-mode"
                  className="block text-[11px] font-medium text-text-secondary"
                >
                  So sánh kỳ
                </label>
                <select
                  id="analytics-compare-mode"
                  value={draftFilters.compareMode}
                  onChange={(e) =>
                    setDraftFilters((p) => ({
                      ...p,
                      compareMode: e.target.value as MetricCompareMode,
                    }))
                  }
                  className="mt-1 h-8.5 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <option value="none">{COMPARE_LABELS.none}</option>
                  <option value="previous_period">
                    {COMPARE_LABELS.previous_period}
                  </option>
                  <option value="same_period_last_year">
                    {COMPARE_LABELS.same_period_last_year}
                  </option>
                </select>
              </div>

              <div>
                <label
                  htmlFor="analytics-category"
                  className="block text-[11px] font-medium text-text-secondary"
                >
                  Danh mục
                </label>
                <select
                  id="analytics-category"
                  value={draftFilters.category}
                  onChange={(e) =>
                    setDraftFilters((p) => ({ ...p, category: e.target.value }))
                  }
                  className="mt-1 h-8.5 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <option value="">Tất cả danh mục</option>
                  {data.available_categories.map((cat) => (
                    <option key={cat} value={cat}>
                      {cat}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="analytics-product"
                  className="block text-[11px] font-medium text-text-secondary"
                >
                  Mặt hàng
                </label>
                <select
                  id="analytics-product"
                  value={draftFilters.productId}
                  onChange={(e) =>
                    setDraftFilters((p) => ({
                      ...p,
                      productId: e.target.value,
                    }))
                  }
                  className="mt-1 h-8.5 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <option value="">Tất cả mặt hàng</option>
                  {productCatalog.map((opt) => (
                    <option key={opt.id} value={opt.id}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="analytics-channel"
                  className="block text-[11px] font-medium text-text-secondary"
                >
                  Kênh bán
                </label>
                <select
                  id="analytics-channel"
                  value={draftFilters.channel}
                  disabled={data.available_channels.length === 0}
                  onChange={(e) =>
                    setDraftFilters((p) => ({ ...p, channel: e.target.value }))
                  }
                  className="mt-1 h-8.5 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                >
                  <option value="">
                    {data.available_channels.length > 0
                      ? "Tất cả kênh"
                      : "Chưa có kênh"}
                  </option>
                  {data.available_channels.map((ch) => (
                    <option key={ch} value={ch}>
                      {ch}
                    </option>
                  ))}
                </select>
              </div>

              {canViewOrg ? (
                <div>
                  <label
                    htmlFor="analytics-location"
                    className="block text-[11px] font-medium text-text-secondary"
                  >
                    Chi nhánh
                  </label>
                  <select
                    id="analytics-location"
                    value={draftFilters.locationId}
                    disabled={orgLocations.length === 0}
                    onChange={(e) =>
                      setDraftFilters((p) => ({
                        ...p,
                        locationId: e.target.value,
                      }))
                    }
                    className="mt-1 h-8.5 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                  >
                    <option value="">
                      {orgLocations.length > 0
                        ? "Tất cả đơn vị"
                        : "Chưa có đơn vị"}
                    </option>
                    {orgLocations.map((loc) => (
                      <option key={loc.location_id} value={loc.location_id}>
                        {loc.location_name}
                      </option>
                    ))}
                  </select>
                </div>
              ) : null}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5 text-xs">
              <div className="flex flex-wrap items-center gap-2 text-text-secondary">
                <span className="inline-flex items-center gap-1">
                  <CalendarRange
                    className="h-3.5 w-3.5 text-primary"
                    aria-hidden="true"
                  />
                  <span className="tabular-nums">{availableRangeLabel}</span>
                </span>
                <Badge
                  variant={
                    data.totals.reconciliation_verified ? "success" : "warning"
                  }
                  data-testid="analytics-reconcile-badge"
                >
                  <CheckCircle2
                    className="h-3 w-3 shrink-0"
                    aria-hidden="true"
                  />
                  <span>
                    {data.totals.reconciliation_verified
                      ? "Khớp tổng 100% · Không trùng đơn"
                      : "Đang kiểm tra đối chiếu"}
                  </span>
                </Badge>
                <Badge variant="neutral">{sourceStorageLabel}</Badge>
                {hasAnyFilter ? (
                  <>
                    <Badge variant="default">
                      {GRAIN_LABELS[appliedFilters.grain]}
                    </Badge>
                    {appliedFilters.compareMode !== "none" ? (
                      <Badge variant="teal">
                        {COMPARE_LABELS[appliedFilters.compareMode]}
                      </Badge>
                    ) : null}
                    {appliedFilters.category ? (
                      <Badge variant="default">
                        {appliedFilters.category}
                      </Badge>
                    ) : null}
                  </>
                ) : null}
              </div>

              <div className="flex shrink-0 items-center gap-2">
                {hasAnyFilter ? (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={isRefreshing}
                    onClick={handleResetAll}
                    className="whitespace-nowrap"
                  >
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Đặt lại</span>
                  </Button>
                ) : null}
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  data-testid="apply-analytics-filters-btn"
                  disabled={isRefreshing}
                  className="whitespace-nowrap"
                >
                  <Filter className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Áp dụng phân tích</span>
                </Button>
              </div>
            </div>

            {validationWarning ? (
              <p
                className="text-xs font-medium text-danger-text"
                role="alert"
              >
                {validationWarning}
              </p>
            ) : null}
          </form>
        </CardContent>
      </Card>

      {/* Feedback Banner */}
      {feedback ? (
        <Card
          role="status"
          data-testid="analytics-action-feedback"
          className={cn(
            feedback.tone === "success" &&
              "border-success-border bg-success-bg/75",
            feedback.tone === "warning" &&
              "border-warning-border bg-warning-bg/75",
            feedback.tone === "danger" &&
              "border-danger-border bg-danger-bg/75",
          )}
        >
          <CardContent className="flex items-start justify-between gap-3 p-3.5 text-xs">
            <p
              className={cn(
                "font-medium leading-relaxed",
                feedback.tone === "success" && "text-success-text",
                feedback.tone === "warning" && "text-warning-text",
                feedback.tone === "danger" && "text-danger-text",
              )}
            >
              {feedback.message}
            </p>
            <button
              type="button"
              onClick={() => setFeedback(null)}
              className="shrink-0 rounded px-2 py-0.5 font-medium text-text-secondary hover:bg-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              Đóng
            </button>
          </CardContent>
        </Card>
      ) : null}

      {/* Reconciled KPI Strip */}
      <section
        aria-label="Tổng hợp chỉ số phạm vi đang chọn"
        className={cn(isRefreshing && "opacity-65 transition-opacity")}
      >
        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-5">
          {/* KPI 1: Hero Revenue */}
          <div className="relative flex min-w-0 flex-col justify-between overflow-hidden rounded-xl border border-navy-800 bg-navy-900 p-4 text-white shadow-[0_8px_24px_rgba(16,42,67,0.14)]">
            <span
              aria-hidden="true"
              className="absolute inset-y-0 left-0 w-1 bg-[#60A5FA]"
            />
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-medium text-on-navy-muted">
                Tổng doanh thu
              </p>
              <Banknote
                className="h-4 w-4 shrink-0 text-[#93C5FD]"
                aria-hidden="true"
              />
            </div>
            <p className="mt-2 text-lg font-bold tracking-tight whitespace-nowrap text-white tabular-nums 2xl:text-xl">
              {formatCurrency(data.totals.total_revenue, data.currency)}
            </p>
            <p className="mt-1 text-[11px] text-on-navy-muted tabular-nums">
              {formatNumberVi(data.totals.total_records)} dòng giao dịch
            </p>
          </div>

          {/* KPI 2: Distinct Orders */}
          <div className="relative flex min-w-0 flex-col justify-between overflow-hidden rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
            <span
              aria-hidden="true"
              className="absolute inset-x-0 top-0 h-[3px] bg-secondary"
            />
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-medium text-text-secondary">
                Số đơn hàng duy nhất
              </p>
              <ShoppingBag
                className="h-4 w-4 shrink-0 text-secondary"
                aria-hidden="true"
              />
            </div>
            <p className="mt-2 text-lg font-bold tracking-tight whitespace-nowrap text-on-surface tabular-nums 2xl:text-xl">
              {formatNumberVi(data.totals.distinct_orders)}
            </p>
            <p className="mt-1 text-[11px] text-text-muted">
              Đơn riêng biệt, không cộng trùng
            </p>
          </div>

          {/* KPI 3: Total Units Sold */}
          <div className="relative flex min-w-0 flex-col justify-between overflow-hidden rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
            <span
              aria-hidden="true"
              className="absolute inset-x-0 top-0 h-[3px] bg-primary"
            />
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-medium text-text-secondary">
                Tổng sản lượng bán
              </p>
              <PackageCheck
                className="h-4 w-4 shrink-0 text-primary"
                aria-hidden="true"
              />
            </div>
            <p className="mt-2 text-lg font-bold tracking-tight whitespace-nowrap text-on-surface tabular-nums 2xl:text-xl">
              {formatNumberVi(data.totals.total_units_sold)}
            </p>
            <p className="mt-1 text-[11px] text-text-muted">
              Đơn vị hàng hóa đã xuất bán
            </p>
          </div>

          {/* KPI 4: Average Order Value */}
          <div className="relative flex min-w-0 flex-col justify-between overflow-hidden rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
            <span
              aria-hidden="true"
              className="absolute inset-x-0 top-0 h-[3px] bg-secondary"
            />
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-medium text-text-secondary">
                Giá trị đơn bình quân
              </p>
              <Receipt
                className="h-4 w-4 shrink-0 text-secondary"
                aria-hidden="true"
              />
            </div>
            <p className="mt-2 text-lg font-bold tracking-tight whitespace-nowrap text-on-surface tabular-nums 2xl:text-xl">
              {data.totals.average_order_value !== null
                ? formatCurrency(data.totals.average_order_value, data.currency)
                : "Không xác định"}
            </p>
            <p className="mt-1 text-[11px] text-text-muted">
              Doanh thu chia số đơn duy nhất
            </p>
          </div>

          {/* KPI 5: Period Delta */}
          <div className="relative flex min-w-0 flex-col justify-between overflow-hidden rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
            <span
              aria-hidden="true"
              className="absolute inset-x-0 top-0 h-[3px] bg-tertiary"
            />
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-medium text-text-secondary">
                Chênh lệch so kỳ
              </p>
              <TrendingUp
                className="h-4 w-4 shrink-0 text-warning-text"
                aria-hidden="true"
              />
            </div>
            <p className="mt-2 text-lg font-bold tracking-tight whitespace-nowrap text-on-surface tabular-nums 2xl:text-xl">
              {data.variance_decomposition.total_delta_vnd !== null
                ? formatSignedVnd(
                    data.variance_decomposition.total_delta_vnd,
                    data.currency,
                  )
                : "Chưa bật"}
            </p>
            <p className="mt-1 text-[11px] text-text-muted">
              {data.variance_decomposition.total_pct_change !== null
                ? `Biến động: ${formatPctVi(data.variance_decomposition.total_pct_change)}`
                : "Chọn chế độ so sánh kỳ để đối chiếu"}
            </p>
          </div>
        </div>
      </section>

      {/* Empty Scope Guard (except Targets tab) */}
      {isEmpty && activeTab !== "targets" ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center px-6 py-12 text-center">
            <Layers
              className="h-10 w-10 text-text-muted"
              strokeWidth={1.5}
              aria-hidden="true"
            />
            <h2 className="mt-3 text-base font-semibold text-on-surface">
              Không có giao dịch khớp với bộ lọc hiện tại
            </h2>
            <p className="mt-1 max-w-md text-sm text-text-secondary">
              Hãy mở rộng khoảng thời gian hoặc đặt lại bộ lọc danh mục, kênh
              bán để xem báo cáo phân tích.
            </p>
            {hasAnyFilter ? (
              <div className="mt-4">
                <Button variant="outline" size="md" onClick={handleResetAll}>
                  <RotateCcw className="h-4 w-4" aria-hidden="true" />
                  <span>Đặt lại toàn bộ bộ lọc</span>
                </Button>
              </div>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      {/* TAB 1: MULTI-DIMENSIONAL OVERVIEW & TIME GRAINS */}
      {!isEmpty && activeTab === "overview" ? (
        <div className="space-y-6" data-testid="analytics-overview-panel">
          <Card>
            <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <CardTitle>
                  Diễn biến doanh thu ({GRAIN_LABELS[appliedFilters.grain]})
                </CardTitle>
                <CardDescription>
                  Các kỳ thiếu ngày lịch được gắn nhãn cảnh báo riêng và không
                  so phần trăm như kỳ trọn vẹn
                </CardDescription>
              </div>
              {canViewSales && data.effective_period ? (
                <Link
                  href={buildSalesDrilldownHref({
                    date_from: data.effective_period.start_date,
                    date_to: data.effective_period.end_date,
                    ...(appliedFilters.channel
                      ? { channel: appliedFilters.channel }
                      : {}),
                  })}
                  data-testid="overview-open-sales-link"
                  className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                >
                  <span>Mở sổ đơn hàng cùng kỳ</span>
                  <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              ) : null}
            </CardHeader>
            <CardContent className="space-y-4">
              {!isClient ? (
                <Skeleton className="h-[300px] w-full rounded-lg" />
              ) : (
                <div className="h-[300px] w-full">
                  <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                    <AreaChart
                      data={data.grain_series}
                      margin={{ top: 10, right: 14, left: 4, bottom: 4 }}
                    >
                      <defs>
                        <linearGradient
                          id="deepGrainFill"
                          x1="0"
                          y1="0"
                          x2="0"
                          y2="1"
                        >
                          <stop
                            offset="5%"
                            stopColor="#2457D6"
                            stopOpacity={0.22}
                          />
                          <stop
                            offset="95%"
                            stopColor="#2457D6"
                            stopOpacity={0.01}
                          />
                        </linearGradient>
                      </defs>
                      <CartesianGrid
                        strokeDasharray="3 3"
                        vertical={false}
                        stroke="#DCE5EF"
                      />
                      <XAxis
                        dataKey="bucket_start"
                        tickFormatter={formatShortDateVi}
                        tick={{ fill: "#526177", fontSize: 12 }}
                        axisLine={{ stroke: "#DCE5EF" }}
                        tickLine={false}
                        minTickGap={20}
                      />
                      <YAxis
                        tickFormatter={(val: number) =>
                          data.currency.toUpperCase() === "VND"
                            ? formatCompactVnd(val)
                            : formatNumberVi(val)
                        }
                        tick={{ fill: "#526177", fontSize: 12 }}
                        axisLine={false}
                        tickLine={false}
                        width={62}
                      />
                      <Tooltip
                        content={<GrainSeriesTooltip currency={data.currency} />}
                      />
                      <Area
                        type="monotone"
                        dataKey="revenue"
                        stroke="#2457D6"
                        strokeWidth={2.5}
                        fillOpacity={1}
                        fill="url(#deepGrainFill)"
                        isAnimationActive={false}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              )}

              {/* Grain Bucket Table (especially informative for Week / Month / Year & Incomplete Bucket checks) */}
              {appliedFilters.grain !== "day" ||
              appliedFilters.compareMode !== "none" ? (
                <div className="overflow-x-auto rounded-lg border border-border">
                  <table className="w-full min-w-[720px] border-collapse text-left text-xs">
                    <thead className="bg-neutral font-semibold text-text-secondary">
                      <tr className="border-b border-border">
                        <th className="px-3 py-2.5">Kỳ thời gian</th>
                        <th className="px-3 py-2.5">Độ phủ ngày lịch</th>
                        <th className="px-3 py-2.5 text-right">Doanh thu</th>
                        <th className="px-3 py-2.5 text-right">Đơn duy nhất</th>
                        <th className="px-3 py-2.5 text-right">Sản lượng</th>
                        <th className="px-3 py-2.5 text-right">Đối chiếu kỳ</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border bg-surface">
                      {data.grain_series.slice(-24).map((pt) => {
                        const cmp = getBucketComparisonDisplay(pt);
                        return (
                          <tr
                            key={pt.bucket_start}
                            data-testid={`grain-bucket-row-${pt.bucket_start}`}
                          >
                            <td className="px-3 py-2.5 font-medium text-on-surface">
                              {pt.label}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums">
                              {pt.completeness_status === "PARTIAL_BUCKET" ? (
                                <Badge
                                  variant="warning"
                                  data-testid={`incomplete-bucket-badge-${pt.bucket_start}`}
                                  className="max-w-full whitespace-normal"
                                >
                                  Kỳ chưa trọn ({pt.in_scope_days}/
                                  {pt.expected_calendar_days} ngày)
                                </Badge>
                              ) : (
                                <Badge variant="success">
                                  Đủ {pt.expected_calendar_days} ngày
                                </Badge>
                              )}
                            </td>
                            <td className="px-3 py-2.5 text-right font-semibold text-on-surface tabular-nums">
                              {formatCurrency(pt.revenue, data.currency)}
                            </td>
                            <td className="px-3 py-2.5 text-right text-text-secondary tabular-nums">
                              {formatNumberVi(pt.orders_count)}
                            </td>
                            <td className="px-3 py-2.5 text-right text-text-secondary tabular-nums">
                              {formatNumberVi(pt.units_sold)}
                            </td>
                            <td className="px-3 py-2.5 text-right">
                              <Badge
                                variant={cmp.variant}
                                className="max-w-full whitespace-normal"
                              >
                                {cmp.text}
                              </Badge>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              ) : null}
            </CardContent>
          </Card>

          {/* Category + Channel Multi-Dimensional Drilldown */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <Card>
              <CardHeader className="pb-3">
                <CardTitle>Phân rã theo danh mục hàng hóa</CardTitle>
                <CardDescription>
                  Nhấn tên danh mục để lọc sâu hoặc mở giao dịch gốc cùng kỳ
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2.5">
                {data.category_breakdown.map((cat: DimensionPerformanceItem) => {
                  const isSel = appliedFilters.category === cat.dimension_key;
                  return (
                    <div
                      key={cat.dimension_key}
                      className={cn(
                        "rounded-lg border p-3 text-xs",
                        isSel
                          ? "border-primary bg-primary-soft/35"
                          : "border-border bg-neutral/45",
                      )}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <button
                          type="button"
                          onClick={() =>
                            commitFiltersAndTab(
                              {
                                ...appliedFilters,
                                category: isSel ? "" : cat.dimension_key,
                              },
                              activeTab,
                            )
                          }
                          className="cursor-pointer text-left text-sm font-semibold text-on-surface hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                        >
                          {cat.display_name}
                          {isSel ? " (Đang lọc)" : ""}
                        </button>
                        <span className="text-sm font-bold text-primary tabular-nums">
                          {formatCurrency(cat.revenue, data.currency)} (
                          {formatPctVi(cat.share_pct)})
                        </span>
                      </div>
                      <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-text-secondary tabular-nums">
                        <span>
                          {formatNumberVi(cat.orders_count)} đơn duy nhất ·{" "}
                          {formatNumberVi(cat.units_sold)} sản phẩm
                          {cat.delta_revenue_vnd !== null
                            ? ` · Chênh lệch ${formatSignedVnd(cat.delta_revenue_vnd, data.currency)}`
                            : ""}
                        </span>
                        {canViewSales ? (
                          <Link
                            href={buildSalesDrilldownHref(
                              cat.drilldown_sales_query,
                            )}
                            className="font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                          >
                            Xem giao dịch →
                          </Link>
                        ) : null}
                      </div>
                    </div>
                  );
                })}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-3">
                <CardTitle>Phân rã theo kênh bán hàng</CardTitle>
                <CardDescription>
                  Tỷ trọng doanh thu, đơn hàng duy nhất và biến động theo từng
                  kênh bán
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2.5">
                {data.channel_breakdown.map((ch: DimensionPerformanceItem) => {
                  const isSel = appliedFilters.channel === ch.dimension_key;
                  return (
                    <div
                      key={ch.dimension_key}
                      className={cn(
                        "rounded-lg border p-3 text-xs",
                        isSel
                          ? "border-primary bg-primary-soft/35"
                          : "border-border bg-neutral/45",
                      )}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <button
                          type="button"
                          disabled={ch.dimension_key === "Chưa gán kênh"}
                          onClick={() =>
                            commitFiltersAndTab(
                              {
                                ...appliedFilters,
                                channel: isSel ? "" : ch.dimension_key,
                              },
                              activeTab,
                            )
                          }
                          className="cursor-pointer text-left text-sm font-semibold text-on-surface hover:text-primary disabled:cursor-default focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                        >
                          {ch.display_name}
                          {isSel ? " (Đang lọc)" : ""}
                        </button>
                        <span className="text-sm font-bold text-secondary tabular-nums">
                          {formatCurrency(ch.revenue, data.currency)} (
                          {formatPctVi(ch.share_pct)})
                        </span>
                      </div>
                      <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-text-secondary tabular-nums">
                        <span>
                          {formatNumberVi(ch.orders_count)} đơn duy nhất ·{" "}
                          {formatNumberVi(ch.units_sold)} sản phẩm
                          {ch.delta_revenue_vnd !== null
                            ? ` · Chênh lệch ${formatSignedVnd(ch.delta_revenue_vnd, data.currency)}`
                            : ""}
                        </span>
                        {canViewSales ? (
                          <Link
                            href={buildSalesDrilldownHref(
                              ch.drilldown_sales_query,
                            )}
                            className="font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                          >
                            Xem giao dịch →
                          </Link>
                        ) : null}
                      </div>
                    </div>
                  );
                })}
              </CardContent>
            </Card>
          </div>

          {/* Store / Branch Drilldown */}
          <Card>
            <CardHeader className="flex flex-col gap-2 pb-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <CardTitle className="flex items-center gap-2">
                  <Building2
                    className="h-4 w-4 text-primary"
                    aria-hidden="true"
                  />
                  <span>Đối chiếu doanh thu theo cửa hàng / chi nhánh</span>
                </CardTitle>
                <CardDescription>{data.store_drilldown.note}</CardDescription>
              </div>
              <Badge
                variant={
                  data.store_drilldown.status === "APPLICABLE"
                    ? "success"
                    : "neutral"
                }
                className="max-w-full whitespace-normal"
              >
                Độ phủ ánh xạ: {formatPctVi(data.store_drilldown.coverage_pct)}
              </Badge>
            </CardHeader>
            <CardContent>
              {data.store_drilldown.status !== "APPLICABLE" ? (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-dashed border-border bg-neutral p-4 text-xs text-text-secondary">
                  <span>
                    Tổng doanh thu kỳ:{" "}
                    <strong className="text-on-surface tabular-nums">
                      {formatCurrency(
                        data.store_drilldown.unmapped_revenue_vnd,
                        data.currency,
                      )}
                    </strong>{" "}
                    (chưa gắn mã cửa hàng vật lý).
                  </span>
                  {canViewOrg ? (
                    <Link
                      href="/organization?tab=mappings"
                      className="inline-flex items-center gap-1 font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                    >
                      <span>Thiết lập ánh xạ kênh → cửa hàng</span>
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  ) : null}
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {data.store_drilldown.items.map((st) => {
                    const isUnmapped = st.dimension_key === "UNKNOWN";
                    const isSel =
                      !isUnmapped &&
                      appliedFilters.locationId === st.dimension_key;
                    return (
                      <div
                        key={st.dimension_key}
                        className={cn(
                          "rounded-lg border p-3.5 text-xs",
                          isSel
                            ? "border-primary bg-primary-soft/35"
                            : isUnmapped
                              ? "border-dashed border-border bg-neutral/40"
                              : "border-border bg-surface",
                        )}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          {isUnmapped ? (
                            <span className="font-semibold text-text-secondary">
                              {st.display_name}
                            </span>
                          ) : (
                            <button
                              type="button"
                              onClick={() =>
                                commitFiltersAndTab(
                                  {
                                    ...appliedFilters,
                                    locationId: isSel ? "" : st.dimension_key,
                                  },
                                  activeTab,
                                )
                              }
                              className="cursor-pointer font-semibold text-on-surface hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                            >
                              {st.display_name} ({st.secondary_code})
                            </button>
                          )}
                          <span className="font-bold text-on-surface tabular-nums">
                            {formatCurrency(st.revenue, data.currency)} (
                            {formatPctVi(st.share_pct)})
                          </span>
                        </div>
                        <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-text-muted tabular-nums">
                          <span>
                            {formatNumberVi(st.orders_count)} đơn ·{" "}
                            {formatNumberVi(st.units_sold)} sản phẩm
                          </span>
                          {canViewSales && !isUnmapped ? (
                            <Link
                              href={buildSalesDrilldownHref(
                                st.drilldown_sales_query,
                              )}
                              className="font-medium text-primary hover:underline"
                            >
                              Xem giao dịch →
                            </Link>
                          ) : null}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* TAB 2: PARETO / ABC / XYZ & SLOW-MOVING ASSORTMENT */}
      {!isEmpty && activeTab === "abc_xyz" ? (
        <div className="space-y-5" data-testid="analytics-abc-xyz-panel">
          {/* 4 ABC / Slow-Moving Summary Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Card>
              <CardContent className="p-4">
                <p className="text-xs font-medium text-text-secondary">
                  Nhóm A (Chủ lực 80% đầu)
                </p>
                <p className="mt-1 text-xl font-bold whitespace-nowrap text-primary tabular-nums">
                  {formatNumberVi(data.pareto_abc_xyz.class_a_count)} mặt hàng
                </p>
                <p className="mt-0.5 text-xs text-text-muted tabular-nums">
                  Đóng góp{" "}
                  {formatCurrency(
                    data.pareto_abc_xyz.class_a_revenue_vnd,
                    data.currency,
                  )}{" "}
                  ({formatPctVi(data.pareto_abc_xyz.class_a_revenue_share_pct)})
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <p className="text-xs font-medium text-text-secondary">
                  Nhóm B (Bổ trợ 80%–95%)
                </p>
                <p className="mt-1 text-xl font-bold whitespace-nowrap text-secondary tabular-nums">
                  {formatNumberVi(data.pareto_abc_xyz.class_b_count)} mặt hàng
                </p>
                <p className="mt-0.5 text-xs text-text-muted tabular-nums">
                  Đóng góp{" "}
                  {formatCurrency(
                    data.pareto_abc_xyz.class_b_revenue_vnd,
                    data.currency,
                  )}{" "}
                  ({formatPctVi(data.pareto_abc_xyz.class_b_revenue_share_pct)})
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <p className="text-xs font-medium text-text-secondary">
                  Nhóm C (Đuôi dài &gt; 95%)
                </p>
                <p className="mt-1 text-xl font-bold whitespace-nowrap text-on-surface tabular-nums">
                  {formatNumberVi(data.pareto_abc_xyz.class_c_count)} mặt hàng
                </p>
                <p className="mt-0.5 text-xs text-text-muted tabular-nums">
                  Đóng góp{" "}
                  {formatCurrency(
                    data.pareto_abc_xyz.class_c_revenue_vnd,
                    data.currency,
                  )}{" "}
                  ({formatPctVi(data.pareto_abc_xyz.class_c_revenue_share_pct)})
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <p className="text-xs font-medium text-warning-text">
                  Cần rà soát danh mục / bán chậm
                </p>
                <p className="mt-1 text-xl font-bold whitespace-nowrap text-warning-text tabular-nums">
                  {formatNumberVi(data.pareto_abc_xyz.slow_moving_review_count)}{" "}
                  mặt hàng
                </p>
                <p className="mt-0.5 text-xs text-text-muted">
                  Nhóm C cầu ngắt quãng hoặc 0 đơn trong kỳ
                </p>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader className="flex flex-col gap-3 pb-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <CardTitle>
                  Bảng xếp hạng A/B/C – X/Y/Z &amp; hiệu quả mặt hàng
                </CardTitle>
                <CardDescription>
                  Hiển thị {formatNumberVi(filteredParetoItems.length)} /{" "}
                  {formatNumberVi(data.pareto_abc_xyz.total_products_in_scope)}{" "}
                  mặt hàng trong phạm vi
                </CardDescription>
              </div>
              <div className="flex items-center gap-1.5 overflow-x-auto">
                {(
                  [
                    ["ALL", "Tất cả"],
                    ["A", "Nhóm A"],
                    ["B", "Nhóm B"],
                    ["C", "Nhóm C"],
                    ["SLOW", "Bán chậm / 0 đơn"],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    data-testid={`abc-filter-${key}`}
                    onClick={() => setAbcFilter(key)}
                    className={cn(
                      "shrink-0 cursor-pointer rounded-lg px-2.5 py-1.5 text-xs font-medium whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      abcFilter === key
                        ? "bg-primary text-white"
                        : "bg-neutral text-text-secondary hover:text-on-surface",
                    )}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto rounded-lg border border-border">
                <table className="w-full min-w-[880px] border-collapse text-left text-xs">
                  <thead className="bg-neutral font-semibold text-text-secondary">
                    <tr className="border-b border-border">
                      <th className="px-3 py-2.5 text-center">Hạng</th>
                      <th className="px-3 py-2.5">Mặt hàng</th>
                      <th className="px-3 py-2.5 text-center">Phân nhóm</th>
                      <th className="px-3 py-2.5 text-right">Doanh thu (₫)</th>
                      <th className="px-3 py-2.5 text-right">
                        Tỷ trọng tích lũy (%)
                      </th>
                      <th className="px-3 py-2.5 text-right">
                        Sản lượng (đv)
                      </th>
                      <th className="px-3 py-2.5 text-right">
                        Tồn hiện tại (đv)
                      </th>
                      <th className="px-3 py-2.5">Nhận định danh mục</th>
                      <th className="px-3 py-2.5 text-right">Truy vết</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border bg-surface">
                    {filteredParetoItems.map((it) => (
                      <tr
                        key={it.product_id}
                        data-testid={`abc-product-row-${it.product_id}`}
                      >
                        <td className="px-3 py-2.5 text-center font-semibold text-text-secondary tabular-nums">
                          {it.rank}
                        </td>
                        <td className="px-3 py-2.5">
                          <p className="font-semibold text-on-surface">
                            {it.product_name}
                          </p>
                          <p className="text-[11px] text-text-muted">
                            <span className="font-mono">{it.product_id}</span> ·{" "}
                            {it.category}
                          </p>
                        </td>
                        <td className="px-3 py-2.5 text-center">
                          <Badge
                            variant={
                              it.abc_class === "A"
                                ? "default"
                                : it.abc_class === "B"
                                  ? "teal"
                                  : "neutral"
                            }
                          >
                            {it.combined_class}
                          </Badge>
                        </td>
                        <td className="px-3 py-2.5 text-right font-semibold whitespace-nowrap text-on-surface tabular-nums">
                          {formatCurrency(it.revenue, data.currency)}
                          <p className="text-[11px] font-normal text-text-muted">
                            {formatPctVi(it.share_pct)}
                          </p>
                        </td>
                        <td className="px-3 py-2.5 text-right font-medium text-primary tabular-nums">
                          {formatPctVi(it.cumulative_share_pct)}
                        </td>
                        <td className="px-3 py-2.5 text-right tabular-nums">
                          <span className="font-medium text-on-surface">
                            {formatNumberVi(it.units_sold)} đv
                          </span>
                          <p className="text-[11px] text-text-muted">
                            {it.daily_velocity_units.toLocaleString("vi-VN")}{" "}
                            đv/ngày ({it.active_sales_days}/
                            {it.calendar_days_in_window} ngày)
                          </p>
                        </td>
                        <td className="px-3 py-2.5 text-right tabular-nums text-text-secondary">
                          {it.current_on_hand_units !== null
                            ? `${formatNumberVi(it.current_on_hand_units)} đv`
                            : "—"}
                        </td>
                        <td className="px-3 py-2.5">
                          <Badge
                            variant={
                              it.assortment_signal === "CORE_DRIVER"
                                ? "success"
                                : it.assortment_signal ===
                                      "SLOW_MOVING_REVIEW" ||
                                    it.assortment_signal ===
                                      "ZERO_SALES_IN_SCOPE"
                                  ? "warning"
                                  : "neutral"
                            }
                            className="max-w-full whitespace-normal"
                          >
                            {it.signal_label_vi}
                          </Badge>
                        </td>
                        <td className="px-3 py-2.5 text-right whitespace-nowrap">
                          <div className="inline-flex items-center gap-2">
                            {canViewProducts ? (
                              <Link
                                href={`/products?q=${encodeURIComponent(it.product_id)}`}
                                className="font-medium text-text-secondary hover:text-primary hover:underline"
                              >
                                Danh mục
                              </Link>
                            ) : null}
                            {canViewSales && it.units_sold > 0 ? (
                              <Link
                                href={buildSalesDrilldownHref(
                                  it.drilldown_sales_query,
                                )}
                                data-testid={`sales-drilldown-link-${it.product_id}`}
                                className="font-medium text-primary hover:underline"
                              >
                                Đơn hàng →
                              </Link>
                            ) : null}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          <details
            data-testid="abc-xyz-policy-banner"
            className="group rounded-xl border border-border bg-surface text-xs text-text-secondary"
          >
            <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-4 py-3 font-semibold text-on-surface select-none hover:bg-surface-subtle/60">
              <span className="inline-flex items-center gap-2">
                <Info
                  className="h-4 w-4 shrink-0 text-primary"
                  aria-hidden="true"
                />
                <span>
                  Chi tiết ngưỡng phân nhóm A/B/C – X/Y/Z &amp; giới hạn dữ liệu
                </span>
              </span>
              <ChevronDown
                className="h-4 w-4 shrink-0 text-text-muted transition-transform duration-150 group-open:rotate-180"
                aria-hidden="true"
              />
            </summary>
            <div className="space-y-1.5 border-t border-border p-4">
              <p className="text-on-surface">
                Nhóm A ≤ {data.pareto_abc_xyz.thresholds.abc_a_cumulative_pct}%
                doanh thu tích lũy · Nhóm B{" "}
                {data.pareto_abc_xyz.thresholds.abc_a_cumulative_pct}–
                {data.pareto_abc_xyz.thresholds.abc_b_cumulative_pct}% · Nhóm C
                &gt; {data.pareto_abc_xyz.thresholds.abc_b_cumulative_pct}% · Độ
                ổn định X/Y/Z (tối thiểu{" "}
                {data.pareto_abc_xyz.thresholds.xyz_min_calendar_days} ngày: X
                biến thiên ≤ {data.pareto_abc_xyz.thresholds.xyz_x_max_cv}, Y ≤{" "}
                {data.pareto_abc_xyz.thresholds.xyz_y_max_cv}, Z &gt;{" "}
                {data.pareto_abc_xyz.thresholds.xyz_y_max_cv}).
              </p>
              <p>{data.pareto_abc_xyz.thresholds.sales_absence_caveat}</p>
            </div>
          </details>
        </div>
      ) : null}

      {/* TAB 3: VARIANCE BRIDGE & PRICE-VOLUME-ASSORTMENT WATERFALL */}
      {!isEmpty && activeTab === "decomposition" ? (
        <div className="space-y-6" data-testid="analytics-decomposition-panel">
          <Card
            data-testid="variance-non-causal-banner"
            className="border-warning-border bg-warning-bg/70"
          >
            <CardContent className="p-4 text-xs text-warning-text">
              <p className="font-semibold">
                Nguyên tắc diễn giải đóng góp số học (không suy diễn nhân quả)
              </p>
              <p className="mt-1 leading-relaxed">
                {data.variance_decomposition.non_causal_disclaimer}
              </p>
            </CardContent>
          </Card>

          {data.variance_decomposition.status === "NOT_REQUESTED" ? (
            <Card>
              <CardContent className="flex flex-col items-center justify-center gap-3 px-6 py-10 text-center">
                <GitBranch
                  className="h-9 w-9 text-primary"
                  strokeWidth={1.6}
                  aria-hidden="true"
                />
                <h3 className="text-base font-semibold text-on-surface">
                  Chưa chọn chế độ so sánh kỳ đối chiếu
                </h3>
                <p className="max-w-lg text-xs text-text-secondary">
                  Hãy bật so sánh với kỳ liền trước tương đương hoặc cùng kỳ năm
                  trước để phân rã chênh lệch doanh thu theo Sản lượng, Đơn giá
                  thực tế và Cơ cấu mặt hàng.
                </p>
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  data-testid="enable-prev-period-btn"
                  onClick={() =>
                    commitFiltersAndTab(
                      { ...appliedFilters, compareMode: "previous_period" },
                      "decomposition",
                    )
                  }
                >
                  <span>Bật so với kỳ liền trước tương đương</span>
                </Button>
              </CardContent>
            </Card>
          ) : data.variance_decomposition.status === "INSUFFICIENT_HISTORY" ? (
            <Card>
              <CardContent className="px-6 py-10 text-center text-sm text-text-secondary">
                Kỳ đối chiếu nằm ngoài phạm vi ngày sẵn có của tập dữ liệu hiện
                tại. Hãy thu hẹp khoảng ngày phân tích (ví dụ chọn 1 tháng hoặc
                30 ngày gần nhất) để đối chiếu đầy đủ hai kỳ.
              </CardContent>
            </Card>
          ) : (
            <>
              {data.variance_decomposition.status ===
              "PARTIAL_COMPARISON_WARNING" ? (
                <Card className="border-warning-border bg-warning-bg/60">
                  <CardContent className="p-3.5 text-xs text-warning-text">
                    Lưu ý: Kỳ đối chiếu chỉ có dữ liệu trên{" "}
                    {Math.round(
                      data.variance_decomposition.comparison_coverage_ratio *
                        100,
                    )}
                    % số ngày lịch dự kiến; cần lưu ý độ phủ chưa đầy đủ khi đọc
                    mức chênh lệch tuyệt đối.
                  </CardContent>
                </Card>
              ) : null}

              <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
                {/* Exact Price - Volume - Assortment Waterfall */}
                <Card data-testid="pvm-waterfall-card">
                  <CardHeader className="flex flex-row items-start justify-between gap-2 pb-3">
                    <div>
                      <CardTitle>
                        Cầu nối Giá – Sản lượng – Cơ cấu mặt hàng
                      </CardTitle>
                      <CardDescription>
                        Kỳ đối chiếu{" "}
                        {data.variance_decomposition.comparison_period
                          ? `${formatDateVi(data.variance_decomposition.comparison_period.start_date)} – ${formatDateVi(data.variance_decomposition.comparison_period.end_date)}`
                          : ""}{" "}
                        so với kỳ hiện tại
                      </CardDescription>
                    </div>
                    <Badge
                      variant={
                        data.variance_decomposition.reconciles_exact
                          ? "success"
                          : "warning"
                      }
                      className="max-w-full whitespace-normal"
                    >
                      {data.variance_decomposition.reconciles_exact
                        ? "Khớp chính xác từng đồng"
                        : "Đã làm tròn"}
                    </Badge>
                  </CardHeader>
                  <CardContent className="space-y-2.5">
                    {data.variance_decomposition.price_volume_waterfall.map(
                      (step) => {
                        const isTotal =
                          step.step_type === "START_TOTAL" ||
                          step.step_type === "END_TOTAL";
                        return (
                          <div
                            key={step.step_id}
                            data-testid={`pvm-step-${step.step_id}`}
                            className={cn(
                              "flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3.5 py-2.5 text-xs",
                              isTotal
                                ? "border-border-strong bg-neutral font-semibold"
                                : "border-border bg-surface",
                            )}
                          >
                            <span className="text-on-surface">{step.label}</span>
                            <div className="flex items-center gap-2 tabular-nums">
                              <span
                                className={cn(
                                  "font-bold",
                                  isTotal
                                    ? "text-on-surface"
                                    : step.amount_vnd > 0
                                      ? "text-success-text"
                                      : step.amount_vnd < 0
                                        ? "text-danger-text"
                                        : "text-text-secondary",
                                )}
                              >
                                {isTotal
                                  ? formatCurrency(
                                      step.amount_vnd,
                                      data.currency,
                                    )
                                  : formatSignedVnd(
                                      step.amount_vnd,
                                      data.currency,
                                    )}
                              </span>
                              {step.share_of_change_pct !== null ? (
                                <Badge variant="neutral">
                                  {formatPctVi(step.share_of_change_pct)}
                                </Badge>
                              ) : null}
                            </div>
                          </div>
                        );
                      },
                    )}
                  </CardContent>
                </Card>

                {/* Category Contribution Bridge */}
                <Card data-testid="category-bridge-card">
                  <CardHeader className="pb-3">
                    <CardTitle>Cầu nối đóng góp theo nhóm ngành hàng</CardTitle>
                    <CardDescription>
                      Tổng chênh lệch các nhóm hàng cộng lại khớp 100% với biến
                      động doanh thu toàn phạm vi
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-2.5">
                    {data.variance_decomposition.category_bridge.map((step) => {
                      const isTotal =
                        step.step_type === "START_TOTAL" ||
                        step.step_type === "END_TOTAL";
                      return (
                        <div
                          key={step.step_id}
                          className={cn(
                            "flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3.5 py-2.5 text-xs",
                            isTotal
                              ? "border-border-strong bg-neutral font-semibold"
                              : "border-border bg-surface",
                          )}
                        >
                          <span className="text-on-surface">{step.label}</span>
                          <span
                            className={cn(
                              "font-bold tabular-nums",
                              isTotal
                                ? "text-on-surface"
                                : step.amount_vnd > 0
                                  ? "text-success-text"
                                  : step.amount_vnd < 0
                                    ? "text-danger-text"
                                    : "text-text-secondary",
                            )}
                          >
                            {isTotal
                              ? formatCurrency(step.amount_vnd, data.currency)
                              : formatSignedVnd(step.amount_vnd, data.currency)}
                          </span>
                        </div>
                      );
                    })}
                  </CardContent>
                </Card>
              </div>

              {/* Top Positive & Negative Product Drivers */}
              <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
                <Card>
                  <CardHeader className="pb-3">
                    <CardTitle>Mặt hàng đóng góp tăng lớn nhất</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2">
                    {data.variance_decomposition.top_positive_drivers.length ===
                    0 ? (
                      <p className="text-xs text-text-muted">
                        Không có mặt hàng tăng doanh thu so với kỳ đối chiếu.
                      </p>
                    ) : (
                      data.variance_decomposition.top_positive_drivers.map(
                        (it) => (
                          <div
                            key={it.dimension_key}
                            className="flex items-center justify-between gap-2 rounded-lg border border-border bg-neutral/40 px-3 py-2 text-xs"
                          >
                            <div>
                              <p className="font-semibold text-on-surface">
                                {it.display_name}
                              </p>
                              <p className="font-mono text-[11px] text-text-muted">
                                {it.secondary_code}
                              </p>
                            </div>
                            <span className="font-bold text-success-text tabular-nums">
                              {formatSignedVnd(
                                it.delta_revenue_vnd,
                                data.currency,
                              )}
                            </span>
                          </div>
                        ),
                      )
                    )}
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader className="pb-3">
                    <CardTitle>Mặt hàng giảm doanh thu lớn nhất</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2">
                    {data.variance_decomposition.top_negative_drivers.length ===
                    0 ? (
                      <p className="text-xs text-text-muted">
                        Không có mặt hàng giảm doanh thu so với kỳ đối chiếu.
                      </p>
                    ) : (
                      data.variance_decomposition.top_negative_drivers.map(
                        (it) => (
                          <div
                            key={it.dimension_key}
                            className="flex items-center justify-between gap-2 rounded-lg border border-border bg-neutral/40 px-3 py-2 text-xs"
                          >
                            <div>
                              <p className="font-semibold text-on-surface">
                                {it.display_name}
                              </p>
                              <p className="font-mono text-[11px] text-text-muted">
                                {it.secondary_code}
                              </p>
                            </div>
                            <span className="font-bold text-danger-text tabular-nums">
                              {formatSignedVnd(
                                it.delta_revenue_vnd,
                                data.currency,
                              )}
                            </span>
                          </div>
                        ),
                      )
                    )}
                  </CardContent>
                </Card>
              </div>
            </>
          )}
        </div>
      ) : null}

      {/* TAB 4: SEASONALITY, DECOMPOSITION & INTERNAL BENCHMARKS */}
      {!isEmpty && activeTab === "seasonality" ? (
        <div className="space-y-6" data-testid="analytics-seasonality-panel">
          {data.seasonality.status === "INSUFFICIENT_HISTORY" ? (
            <Card>
              <CardContent className="px-6 py-10 text-center text-sm text-text-secondary">
                Cần tối thiểu {data.seasonality.min_days_required} ngày lịch
                trong phạm vi lọc (hiện có{" "}
                {data.seasonality.calendar_days_analyzed} ngày) để đo chu kỳ mùa
                vụ theo thứ trong tuần và tách xu hướng ổn định.
              </CardContent>
            </Card>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
                <Card
                  className="xl:col-span-7"
                  data-testid="seasonality-weekday-card"
                >
                  <CardHeader className="pb-3">
                    <CardTitle>
                      Chu kỳ doanh thu theo thứ trong tuần (Chỉ số mùa vụ)
                    </CardTitle>
                    <CardDescription>
                      Ngày cao điểm:{" "}
                      <strong>{data.seasonality.peak_weekday_label}</strong> ·
                      Ngày thấp điểm:{" "}
                      <strong>{data.seasonality.low_weekday_label}</strong> (trên{" "}
                      {formatNumberVi(data.seasonality.calendar_days_analyzed)}{" "}
                      ngày lịch)
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    {!isClient ? (
                      <Skeleton className="h-[240px] w-full rounded-lg" />
                    ) : (
                      <div className="h-[240px] w-full">
                        <ResponsiveContainer
                          width="100%"
                          height="100%"
                          minWidth={0}
                        >
                          <BarChart data={data.seasonality.weekday_profile}>
                            <CartesianGrid
                              strokeDasharray="3 3"
                              vertical={false}
                              stroke="#DCE5EF"
                            />
                            <XAxis
                              dataKey="weekday_label"
                              tick={{ fill: "#526177", fontSize: 12 }}
                              axisLine={{ stroke: "#DCE5EF" }}
                              tickLine={false}
                            />
                            <YAxis
                              tickFormatter={(v: number) => formatCompactVnd(v)}
                              tick={{ fill: "#526177", fontSize: 12 }}
                              axisLine={false}
                              tickLine={false}
                              width={60}
                            />
                            <Bar
                              dataKey="avg_revenue_vnd"
                              fill="#2457D6"
                              radius={[6, 6, 0, 0]}
                              isAnimationActive={false}
                            />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    )}

                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
                      {data.seasonality.weekday_profile.map((wd) => (
                        <div
                          key={wd.weekday_index}
                          className="rounded-lg border border-border bg-neutral/50 p-2 text-center text-xs"
                        >
                          <p className="font-semibold text-on-surface">
                            {wd.weekday_label}
                          </p>
                          <p className="mt-0.5 font-bold text-primary tabular-nums">
                            {wd.seasonal_index.toLocaleString("vi-VN", {
                              minimumFractionDigits: 2,
                              maximumFractionDigits: 2,
                            })}
                            x
                          </p>
                          <p className="text-[11px] text-text-muted tabular-nums">
                            {formatCompactVnd(wd.avg_revenue_vnd)}
                          </p>
                        </div>
                      ))}
                    </div>
                  </CardContent>
                </Card>

                {/* Evidence-Based Internal Benchmarks */}
                {data.seasonality.benchmarks ? (
                  <Card
                    className="xl:col-span-5"
                    data-testid="seasonality-benchmarks-card"
                  >
                    <CardHeader className="pb-3">
                      <CardTitle>Chuẩn đối chiếu lịch sử nội bộ</CardTitle>
                      <CardDescription>
                        {data.seasonality.benchmarks.benchmark_basis_note}
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-2.5 text-xs">
                      <div className="flex items-center justify-between rounded-lg border border-border bg-neutral/50 px-3.5 py-2.5">
                        <span className="text-text-secondary">
                          Doanh thu bình quân ngày
                        </span>
                        <strong className="text-on-surface tabular-nums">
                          {formatCurrency(
                            data.seasonality.benchmarks.daily_mean_revenue_vnd,
                            data.currency,
                          )}
                        </strong>
                      </div>
                      <div className="flex items-center justify-between rounded-lg border border-border bg-neutral/50 px-3.5 py-2.5">
                        <span className="text-text-secondary">
                          Doanh thu trung vị ngày (mức 50%)
                        </span>
                        <strong className="text-on-surface tabular-nums">
                          {formatCurrency(
                            data.seasonality.benchmarks
                              .daily_median_revenue_vnd,
                            data.currency,
                          )}
                        </strong>
                      </div>
                      <div className="flex items-center justify-between rounded-lg border border-border bg-neutral/50 px-3.5 py-2.5">
                        <span className="text-text-secondary">
                          Ngưỡng 25% ngày cao nhất
                        </span>
                        <strong className="text-primary tabular-nums">
                          {formatCurrency(
                            data.seasonality.benchmarks.daily_p75_revenue_vnd,
                            data.currency,
                          )}
                        </strong>
                      </div>
                      <div className="flex items-center justify-between rounded-lg border border-border bg-neutral/50 px-3.5 py-2.5">
                        <span className="text-text-secondary">
                          Trung vị doanh thu mặt hàng
                        </span>
                        <strong className="text-on-surface tabular-nums">
                          {formatCurrency(
                            data.seasonality.benchmarks
                              .product_median_revenue_vnd,
                            data.currency,
                          )}
                        </strong>
                      </div>
                      <div className="flex items-center justify-between rounded-lg border border-border bg-neutral/50 px-3.5 py-2.5">
                        <span className="text-text-secondary">
                          Ngưỡng 25% mặt hàng dẫn đầu
                        </span>
                        <strong className="text-secondary tabular-nums">
                          {formatCurrency(
                            data.seasonality.benchmarks
                              .product_top_quartile_revenue_vnd,
                            data.currency,
                          )}
                        </strong>
                      </div>
                      {data.seasonality.benchmarks.branch_mean_revenue_vnd !==
                      null ? (
                        <div className="flex items-center justify-between rounded-lg border border-border bg-neutral/50 px-3.5 py-2.5">
                          <span className="text-text-secondary">
                            Doanh thu bình quân chi nhánh đã gắn kết
                          </span>
                          <strong className="text-on-surface tabular-nums">
                            {formatCurrency(
                              data.seasonality.benchmarks
                                .branch_mean_revenue_vnd,
                              data.currency,
                            )}
                          </strong>
                        </div>
                      ) : null}
                    </CardContent>
                  </Card>
                ) : null}
              </div>

              {/* Additive Trend - Seasonal - Residual Decomposition */}
              <Card data-testid="seasonality-decomposition-card">
                <CardHeader className="pb-3">
                  <CardTitle>
                    Tách thành phần chuỗi doanh thu (Thực tế = Xu hướng 7 ngày +
                    Mùa vụ thứ + Phần dư đột biến)
                  </CardTitle>
                  <CardDescription>
                    Hiển thị tối đa 120 ngày gần nhất trong phạm vi phân tích
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="overflow-x-auto rounded-lg border border-border">
                    <table className="w-full min-w-[680px] border-collapse text-left text-xs">
                      <thead className="bg-neutral font-semibold text-text-secondary">
                        <tr className="border-b border-border">
                          <th className="px-3 py-2.5">Ngày</th>
                          <th className="px-3 py-2.5 text-right">
                            Doanh thu thực tế
                          </th>
                          <th className="px-3 py-2.5 text-right">
                            Thành phần xu hướng (7 ngày)
                          </th>
                          <th className="px-3 py-2.5 text-right">
                            Thành phần mùa vụ tuần
                          </th>
                          <th className="px-3 py-2.5 text-right">
                            Phần dư (dao động ngắn hạn)
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border bg-surface">
                        {data.seasonality.decomposition_series
                          .slice(-14)
                          .map((pt) => (
                            <tr key={pt.date}>
                              <td className="px-3 py-2 font-medium text-on-surface tabular-nums">
                                {formatDateVi(pt.date)}
                              </td>
                              <td className="px-3 py-2 text-right font-semibold text-on-surface tabular-nums">
                                {formatCurrency(
                                  pt.actual_revenue_vnd,
                                  data.currency,
                                )}
                              </td>
                              <td className="px-3 py-2 text-right text-primary tabular-nums">
                                {formatCurrency(pt.trend_7d_vnd, data.currency)}
                              </td>
                              <td className="px-3 py-2 text-right text-text-secondary tabular-nums">
                                {formatSignedVnd(
                                  pt.seasonal_dow_vnd,
                                  data.currency,
                                )}
                              </td>
                              <td className="px-3 py-2 text-right text-text-secondary tabular-nums">
                                {formatSignedVnd(
                                  pt.residual_vnd,
                                  data.currency,
                                )}
                              </td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                  </div>
                </CardContent>
              </Card>
            </>
          )}
        </div>
      ) : null}

      {/* TAB 5: BUSINESS TARGETS BY PERIOD & LOCATION */}
      {activeTab === "targets" ? (
        <div className="space-y-6" data-testid="analytics-targets-panel">
          {canManageTargets ? (
            <Card data-testid="targets-create-form">
              <CardHeader className="pb-3">
                <CardTitle>
                  Thiết lập chỉ tiêu kinh doanh theo kỳ &amp; đơn vị
                </CardTitle>
                <CardDescription>
                  Hệ thống tự động đối chiếu thực hiện thực tế và tốc độ hoàn
                  thành theo ngày chốt dữ liệu mới nhất
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form
                  noValidate
                  onSubmit={(ev) => void handleCreateTarget(ev)}
                  className="space-y-3"
                >
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                    <div>
                      <label
                        htmlFor="target-title-input"
                        className="mb-1 block text-xs font-medium text-text-secondary"
                      >
                        Tên chỉ tiêu kinh doanh
                      </label>
                      <input
                        id="target-title-input"
                        type="text"
                        value={targetTitle}
                        onChange={(e) => setTargetTitle(e.target.value)}
                        placeholder="Ví dụ: Chỉ tiêu doanh thu tháng 11/2026"
                        className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="target-period-type"
                        className="mb-1 block text-xs font-medium text-text-secondary"
                      >
                        Loại kỳ chỉ tiêu
                      </label>
                      <select
                        id="target-period-type"
                        value={targetPeriodType}
                        onChange={(e) =>
                          setTargetPeriodType(
                            e.target.value as TargetPeriodType,
                          )
                        }
                        className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <option value="MONTH">Theo tháng</option>
                        <option value="QUARTER">Theo quý</option>
                        <option value="YEAR">Theo năm</option>
                        <option value="CUSTOM">Khoảng ngày tùy chọn</option>
                      </select>
                    </div>

                    <div>
                      <label
                        htmlFor="target-revenue-input"
                        className="mb-1 block text-xs font-medium text-text-secondary"
                      >
                        Chỉ tiêu doanh thu (VND)
                      </label>
                      <input
                        id="target-revenue-input"
                        type="number"
                        min={0}
                        step={1000}
                        value={targetRevenueInput}
                        onChange={(e) => setTargetRevenueInput(e.target.value)}
                        className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="target-start-date"
                        className="mb-1 block text-xs font-medium text-text-secondary"
                      >
                        Từ ngày
                      </label>
                      <input
                        id="target-start-date"
                        type="date"
                        value={targetStart}
                        onChange={(e) => setTargetStart(e.target.value)}
                        className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="target-end-date"
                        className="mb-1 block text-xs font-medium text-text-secondary"
                      >
                        Đến ngày
                      </label>
                      <input
                        id="target-end-date"
                        type="date"
                        value={targetEnd}
                        onChange={(e) => setTargetEnd(e.target.value)}
                        className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="target-orders-input"
                        className="mb-1 block text-xs font-medium text-text-secondary"
                      >
                        Chỉ tiêu số đơn (tùy chọn)
                      </label>
                      <input
                        id="target-orders-input"
                        type="number"
                        min={1}
                        value={targetOrdersInput}
                        onChange={(e) => setTargetOrdersInput(e.target.value)}
                        placeholder="Bỏ trống nếu không đặt"
                        className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      />
                    </div>

                    {canViewOrg ? (
                      <div>
                        <label
                          htmlFor="target-location-select"
                          className="mb-1 block text-xs font-medium text-text-secondary"
                        >
                          Đơn vị áp dụng
                        </label>
                        <select
                          id="target-location-select"
                          value={targetLocationId}
                          onChange={(e) => setTargetLocationId(e.target.value)}
                          className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          <option value="">Toàn hệ thống</option>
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

                    <div>
                      <label
                        htmlFor="target-category-select"
                        className="mb-1 block text-xs font-medium text-text-secondary"
                      >
                        Danh mục áp dụng
                      </label>
                      <select
                        id="target-category-select"
                        value={targetCategory}
                        onChange={(e) => setTargetCategory(e.target.value)}
                        className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <option value="">Tất cả danh mục</option>
                        {data.available_categories.map((cat) => (
                          <option key={cat} value={cat}>
                            {cat}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label
                        htmlFor="target-notes-input"
                        className="mb-1 block text-xs font-medium text-text-secondary"
                      >
                        Ghi chú điều hành
                      </label>
                      <input
                        id="target-notes-input"
                        type="text"
                        value={targetNotesInput}
                        onChange={(e) => setTargetNotesInput(e.target.value)}
                        placeholder="Ghi chú kế hoạch bán hàng..."
                        className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      />
                    </div>
                  </div>

                  <Button
                    type="submit"
                    variant="primary"
                    size="sm"
                    disabled={isSubmittingTarget}
                    data-testid="submit-business-target-btn"
                  >
                    <Target className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>
                      {isSubmittingTarget
                        ? "Đang lưu chỉ tiêu..."
                        : "Lưu chỉ tiêu kinh doanh"}
                    </span>
                  </Button>
                </form>
              </CardContent>
            </Card>
          ) : null}

          <Card>
            <CardHeader className="pb-3">
              <CardTitle>
                Theo dõi tiến độ thực hiện chỉ tiêu kinh doanh
              </CardTitle>
              <CardDescription>
                So sánh doanh thu thực đạt với tiến độ thời gian đã trôi qua
                trong kỳ
              </CardDescription>
            </CardHeader>
            <CardContent>
              {targets.length === 0 ? (
                <div className="rounded-lg border border-dashed border-border bg-neutral px-4 py-10 text-center text-xs text-text-secondary">
                  Chưa có chỉ tiêu kinh doanh nào đang hiệu lực cho phạm vi hiện
                  tại.
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  {targets.map((t) => (
                    <div
                      key={t.target_id}
                      data-testid={`target-card-${t.target_id}`}
                      className="rounded-xl border border-border bg-neutral/40 p-4 space-y-3 text-xs"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <h3 className="text-sm font-semibold text-on-surface">
                            {t.title}
                          </h3>
                          <p className="mt-0.5 text-[11px] text-text-muted tabular-nums">
                            {formatDateVi(t.period_start)} –{" "}
                            {formatDateVi(t.period_end)} · {t.location_name}
                            {t.category ? ` · ${t.category}` : ""}
                          </p>
                        </div>
                        <Badge
                          variant={getPacingBadgeVariant(t.pacing_status)}
                          className="max-w-full whitespace-normal"
                        >
                          {t.pacing_label_vi}
                        </Badge>
                      </div>

                      <div className="space-y-1.5">
                        <div className="flex items-baseline justify-between gap-2 tabular-nums">
                          <span className="text-base font-bold text-primary">
                            {formatCurrency(
                              t.achieved_revenue_vnd,
                              data.currency,
                            )}
                          </span>
                          <span className="text-text-secondary">
                            /{" "}
                            {formatCurrency(
                              t.target_revenue_vnd,
                              data.currency,
                            )}{" "}
                            ({formatPctVi(t.attainment_pct)})
                          </span>
                        </div>
                        <div className="h-2.5 w-full overflow-hidden rounded-full bg-surface-subtle">
                          <div
                            className={cn(
                              "h-full rounded-full transition-all",
                              t.attainment_pct >= 100
                                ? "bg-secondary"
                                : "bg-primary",
                            )}
                            style={{
                              width: `${Math.min(100, Math.max(2, t.attainment_pct))}%`,
                            }}
                          />
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2 text-[11px] text-text-secondary tabular-nums">
                        <span>
                          Thời gian kỳ: {t.elapsed_days}/{t.total_period_days}{" "}
                          ngày ({formatPctVi(t.elapsed_pct)})
                          {t.projected_run_rate_vnd !== null
                            ? ` · Ước tính cuối kỳ: ${formatCurrency(t.projected_run_rate_vnd, data.currency)}`
                            : ""}
                        </span>
                        {canManageTargets ? (
                          <button
                            type="button"
                            data-testid={`archive-target-btn-${t.target_id}`}
                            onClick={() => void handleArchiveTarget(t.target_id)}
                            className="cursor-pointer font-medium text-text-muted hover:text-danger-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                          >
                            Lưu trữ
                          </button>
                        ) : null}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      ) : null}

      <MetricDefinitionsDrawer
        open={definitionsOpen}
        onClose={() => setDefinitionsOpen(false)}
      />
    </div>
  );
}
