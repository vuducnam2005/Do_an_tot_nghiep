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
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  Building2,
  CheckCircle2,
  ChevronDown,
  Database,
  Info,
  Layers,
  Package,
  Play,
  RefreshCw,
  Search,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ApiClientError,
  fetchScopedForecastCapabilities,
  fetchScopedForecastEvaluation,
  fetchScopedForecastLatest,
  triggerScopedForecastTrain,
} from "@/lib/api/client";
import {
  formatDateVi,
  formatForecastDateRangeVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import {
  formatUserFacingError,
  sanitizeBusinessNote,
} from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  BacktestWindowStrategy,
  DataReadinessLevel,
  ForecastHorizon,
  ForecastScopeType,
  ForecastTargetMetric,
  ForecastWorkspaceView,
  ProductSeriesReadinessItem,
  ScopedEvaluationResponse,
  ScopedForecastCapabilitiesResponse,
  ScopedForecastResponse,
} from "@/types/forecasting";
import {
  ForecastMonitoringPanel,
  ForecastRegistryPanel,
  ForecastSchedulesPolicyPanel,
} from "./forecast-governance-panels";
import { ForecastResearchPanel } from "./forecast-research-panel";
import {
  formatCoveragePercent,
  formatForecastAxisTickVi,
  formatForecastLimitation,
  formatForecastValueVi,
  formatSignedImprovementPct,
  formatWapePercent,
  getCandidateRoleLabelPlainVi,
  getScopedFinalTestSummary,
  isScopedProtocolVerified,
  mapAvailabilityBasisLabelVi,
  mapDemandRegimeLabelVi,
  mapForecastFamilyLabelVi,
  mapForecastMethodLabelVi,
  mapPolicyModeLabelVi,
  parseForecastWorkspaceView,
} from "./forecast-helpers";

function subscribeClient(): () => void {
  return () => {};
}

function getClientSnapshot(): boolean {
  return true;
}

function getServerSnapshot(): boolean {
  return false;
}

interface ChartItem {
  date: string;
  label: string;
  actual: number | null;
  predicted: number | null;
  intervalBand: [number, number] | null;
  lower: number | null;
  upper: number | null;
  confidenceLevel: number | null;
}

interface CustomTooltipProps {
  active?: boolean;
  payload?: readonly {
    payload?: ChartItem;
  }[];
  targetMetric: ForecastTargetMetric;
  currency: string;
  intervalCalibrated: boolean;
}

function ForecastTooltip({
  active,
  payload,
  targetMetric,
  currency,
  intervalCalibrated,
}: CustomTooltipProps) {
  const item = payload?.[0]?.payload;
  if (!active || !item) return null;

  const confPct =
    item.confidenceLevel !== null
      ? `${Math.round(item.confidenceLevel * 100)}%`
      : "";
  const actualLabel =
    targetMetric === "quantity"
      ? "Sản lượng thực tế:"
      : targetMetric === "order_count"
        ? "Số đơn thực tế:"
        : "Doanh thu thực tế:";

  return (
    <div className="rounded-lg border border-border bg-surface px-3.5 py-2.5 text-xs shadow-md">
      <p className="font-semibold text-on-surface">{item.label}</p>
      <div className="mt-1.5 space-y-1 text-text-secondary">
        {item.actual !== null && (
          <div className="flex items-center justify-between gap-4">
            <span className="text-primary">{actualLabel}{" "}</span>
            <span className="font-semibold text-on-surface tabular-nums">
              {formatForecastValueVi(item.actual, targetMetric, currency)}
            </span>
          </div>
        )}
        {item.predicted !== null && (
          <div className="flex items-center justify-between gap-4">
            <span className="text-secondary">Mức dự kiến:{" "}</span>
            <span className="font-semibold text-on-surface tabular-nums">
              {formatForecastValueVi(item.predicted, targetMetric, currency)}
            </span>
          </div>
        )}
        {intervalCalibrated && item.lower !== null && item.upper !== null && (
          <div className="flex items-center justify-between gap-4 text-[11px] text-text-muted">
            <span>Khoảng tham khảo {confPct}:{" "}</span>
            <span className="tabular-nums">
              {formatForecastValueVi(item.lower, targetMetric, currency)} –{" "}
              {formatForecastValueVi(item.upper, targetMetric, currency)}
            </span>
          </div>
        )}
      </div>
    </div>
  );
}

interface LoadErrorState {
  message: string;
  isNetworkError: boolean;
  status: number | null;
}

function toLoadError(err: unknown): LoadErrorState {
  if (err instanceof ApiClientError) {
    return {
      message: formatUserFacingError(
        err,
        "Không thể tải dữ liệu dự báo lúc này. Vui lòng thử lại.",
      ),
      isNetworkError: err.isNetworkError,
      status: err.status,
    };
  }
  return {
    message: "Không thể tải dữ liệu dự báo lúc này. Vui lòng thử lại.",
    isNetworkError: true,
    status: null,
  };
}

function getReadinessForHorizon(
  item: {
    readiness_h7: DataReadinessLevel;
    readiness_h14: DataReadinessLevel;
    readiness_h30: DataReadinessLevel;
  },
  horizon: ForecastHorizon,
): DataReadinessLevel {
  if (horizon === 7) return item.readiness_h7;
  if (horizon === 14) return item.readiness_h14;
  return item.readiness_h30;
}

const SCOPE_LABELS_VI: Record<ForecastScopeType, string> = {
  overall: "Toàn hệ thống",
  category: "Theo danh mục",
  product: "Theo mặt hàng",
  location: "Theo chi nhánh",
};

function parseInitialScope(raw: string | null): ForecastScopeType {
  if (
    raw === "overall" ||
    raw === "category" ||
    raw === "product" ||
    raw === "location"
  ) {
    return raw;
  }
  return "overall";
}

function parseInitialTarget(raw: string | null): ForecastTargetMetric {
  if (raw === "revenue" || raw === "quantity" || raw === "order_count") {
    return raw;
  }
  return "revenue";
}

function parseInitialHorizon(raw: string | null): ForecastHorizon {
  if (raw === "14") return 14;
  if (raw === "30") return 30;
  return 7;
}

export interface ForecastingViewProps {
  canManageForecastJobs?: boolean;
  canManageForecastRegistry?: boolean;
  canViewOrg?: boolean;
}

export function ForecastingView({
  canManageForecastJobs = false,
  canManageForecastRegistry = false,
  canViewOrg = false,
}: ForecastingViewProps) {
  const isClient = useSyncExternalStore(
    subscribeClient,
    getClientSnapshot,
    getServerSnapshot,
  );
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const [activeView, setActiveView] = useState<ForecastWorkspaceView>(() =>
    parseForecastWorkspaceView(searchParams.get("view")),
  );
  const [scopeType, setScopeType] = useState<ForecastScopeType>(() =>
    parseInitialScope(searchParams.get("scope_type")),
  );
  const [selectedCategory, setSelectedCategory] = useState<string>(() =>
    (searchParams.get("category") ?? "").trim(),
  );
  const [selectedProductId, setSelectedProductId] = useState<string>(() =>
    (searchParams.get("product_id") ?? "").trim(),
  );
  const [selectedLocationId, setSelectedLocationId] = useState<string>(() =>
    (searchParams.get("location_id") ?? "").trim(),
  );
  const [targetMetric, setTargetMetric] = useState<ForecastTargetMetric>(() =>
    parseInitialTarget(searchParams.get("target_metric")),
  );
  const [horizon, setHorizon] = useState<ForecastHorizon>(() =>
    parseInitialHorizon(searchParams.get("horizon")),
  );
  const [backtestStrategy, setBacktestStrategy] =
    useState<BacktestWindowStrategy>("expanding");

  // Search & filter controls for SKU selector
  const [productQuery, setProductQuery] = useState<string>("");
  const [productCategoryFilter, setProductCategoryFilter] =
    useState<string>("");
  const [productReadinessFilter, setProductReadinessFilter] = useState<
    "all" | "ready" | "sparse_or_new"
  >("all");

  const [capabilities, setCapabilities] =
    useState<ScopedForecastCapabilitiesResponse | null>(null);
  const [forecast, setForecast] = useState<ScopedForecastResponse | null>(null);
  const [evaluation, setEvaluation] =
    useState<ScopedEvaluationResponse | null>(null);

  const [isInitialLoading, setIsInitialLoading] = useState(true);
  const [isSwitchingScope, setIsSwitchingScope] = useState(false);
  const requestSeqRef = useRef(0);
  const [fatalError, setFatalError] = useState<LoadErrorState | null>(null);
  const [evaluationError, setEvaluationError] =
    useState<LoadErrorState | null>(null);

  const [isQueueingTrain, setIsQueueingTrain] = useState(false);
  const [trainNotice, setTrainNotice] = useState<{
    tone: "success" | "error";
    text: string;
  } | null>(null);

  const effectiveView: ForecastWorkspaceView =
    capabilities?.location_access_mode === "SCOPED" &&
    (activeView === "registry" || activeView === "schedules")
      ? "forecast"
      : activeView;

  // Sync URL query cleanly without adding scroll jumps
  useEffect(() => {
    const params = new URLSearchParams();
    if (effectiveView !== "forecast") {
      params.set("view", effectiveView);
    }
    if (scopeType !== "overall") {
      params.set("scope_type", scopeType);
    }
    if (scopeType === "category" && selectedCategory) {
      params.set("category", selectedCategory);
    }
    if (scopeType === "product" && selectedProductId) {
      params.set("product_id", selectedProductId);
    }
    if (scopeType === "location" && selectedLocationId) {
      params.set("location_id", selectedLocationId);
    }
    if (targetMetric !== "revenue") {
      params.set("target_metric", targetMetric);
    }
    if (horizon !== 7) {
      params.set("horizon", String(horizon));
    }
    const qs = params.toString();
    const targetUrl = qs ? `${pathname}?${qs}` : pathname;
    router.replace(targetUrl, { scroll: false });
  }, [
    effectiveView,
    horizon,
    pathname,
    router,
    scopeType,
    selectedCategory,
    selectedLocationId,
    selectedProductId,
    targetMetric,
  ]);

  const loadCapabilitiesAndSelection = useCallback(
    async (
      opts: {
        nextScopeType: ForecastScopeType;
        nextCategory: string;
        nextProductId: string;
        nextLocationId: string;
        nextTarget: ForecastTargetMetric;
        nextHorizon: ForecastHorizon;
        initial?: boolean;
        forceRefetchCaps?: boolean;
      },
      signal?: AbortSignal,
    ) => {
      const seq = ++requestSeqRef.current;
      if (opts.initial) {
        setIsInitialLoading(true);
      } else {
        setIsSwitchingScope(true);
      }
      setFatalError(null);
      setEvaluationError(null);

      try {
        let caps = capabilities;
        if (!caps || opts.initial || opts.forceRefetchCaps) {
          caps = await fetchScopedForecastCapabilities(signal);
          if (signal?.aborted || seq !== requestSeqRef.current) return;
          setCapabilities(caps);
        }

        let effectiveScope = opts.nextScopeType;
        if (!caps.supported_scopes.includes(effectiveScope)) {
          effectiveScope = caps.supported_scopes[0] ?? "location";
          setScopeType(effectiveScope);
        }

        let effectiveCategory = opts.nextCategory;
        let effectiveProductId = opts.nextProductId;
        let effectiveLocationId = opts.nextLocationId;

        if (effectiveScope === "category") {
          if (
            !effectiveCategory ||
            !caps.categories.some((c) => c.category === effectiveCategory)
          ) {
            effectiveCategory = caps.categories[0]?.category ?? "";
            if (effectiveCategory) {
              setSelectedCategory(effectiveCategory);
            }
          }
          if (!effectiveCategory) {
            setForecast(null);
            setEvaluation(null);
            return;
          }
        } else if (effectiveScope === "product") {
          if (
            !effectiveProductId ||
            !caps.products.some((p) => p.product_id === effectiveProductId)
          ) {
            effectiveProductId = caps.products[0]?.product_id ?? "";
            if (effectiveProductId) {
              setSelectedProductId(effectiveProductId);
            }
          }
          if (!effectiveProductId) {
            setForecast(null);
            setEvaluation(null);
            return;
          }
        } else if (effectiveScope === "location") {
          if (
            !effectiveLocationId ||
            !caps.locations.some((l) => l.location_id === effectiveLocationId)
          ) {
            const firstVerified = caps.locations.find((l) => l.mapping_verified);
            effectiveLocationId =
              firstVerified?.location_id ??
              caps.locations[0]?.location_id ??
              "";
            if (effectiveLocationId) {
              setSelectedLocationId(effectiveLocationId);
            }
          }
          if (!effectiveLocationId) {
            setForecast(null);
            setEvaluation(null);
            return;
          }
        }

        const queryOpts = {
          scopeType: effectiveScope,
          category:
            effectiveScope === "category" ? effectiveCategory : undefined,
          productId:
            effectiveScope === "product" ? effectiveProductId : undefined,
          locationId:
            effectiveScope === "location" ? effectiveLocationId : undefined,
          targetMetric: opts.nextTarget,
          horizon: opts.nextHorizon,
        };

        const fcRes = await fetchScopedForecastLatest(queryOpts, signal);
        if (signal?.aborted || seq !== requestSeqRef.current) return;
        setForecast(fcRes);

        if (fcRes.status !== "READY") {
          setEvaluation(null);
          return;
        }

        try {
          const evRes = await fetchScopedForecastEvaluation(queryOpts, signal);
          if (signal?.aborted || seq !== requestSeqRef.current) return;
          setEvaluation(evRes);
        } catch (evErr) {
          if (
            (evErr instanceof DOMException && evErr.name === "AbortError") ||
            seq !== requestSeqRef.current
          ) {
            return;
          }
          setEvaluation(null);
          setEvaluationError(toLoadError(evErr));
        }
      } catch (err) {
        if (
          (err instanceof DOMException && err.name === "AbortError") ||
          seq !== requestSeqRef.current
        ) {
          return;
        }
        setFatalError(toLoadError(err));
      } finally {
        if (!signal?.aborted && seq === requestSeqRef.current) {
          setIsInitialLoading(false);
          setIsSwitchingScope(false);
        }
      }
    },
    [capabilities],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadCapabilitiesAndSelection(
        {
          nextScopeType: scopeType,
          nextCategory: selectedCategory,
          nextProductId: selectedProductId,
          nextLocationId: selectedLocationId,
          nextTarget: targetMetric,
          nextHorizon: horizon,
          initial: capabilities === null,
        },
        controller.signal,
      );
    }, 0);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    scopeType,
    selectedCategory,
    selectedProductId,
    selectedLocationId,
    targetMetric,
    horizon,
  ]);

  const handleRefreshAll = useCallback(() => {
    setTrainNotice(null);
    setCapabilities(null);
    void loadCapabilitiesAndSelection({
      nextScopeType: scopeType,
      nextCategory: selectedCategory,
      nextProductId: selectedProductId,
      nextLocationId: selectedLocationId,
      nextTarget: targetMetric,
      nextHorizon: horizon,
      initial: true,
    });
  }, [
    horizon,
    loadCapabilitiesAndSelection,
    scopeType,
    selectedCategory,
    selectedLocationId,
    selectedProductId,
    targetMetric,
  ]);

  const handleSilentPointerRefresh = useCallback(() => {
    void loadCapabilitiesAndSelection({
      nextScopeType: scopeType,
      nextCategory: selectedCategory,
      nextProductId: selectedProductId,
      nextLocationId: selectedLocationId,
      nextTarget: targetMetric,
      nextHorizon: horizon,
      initial: false,
      forceRefetchCaps: true,
    });
  }, [
    horizon,
    loadCapabilitiesAndSelection,
    scopeType,
    selectedCategory,
    selectedLocationId,
    selectedProductId,
    targetMetric,
  ]);

  const handleTriggerRetrain = useCallback(async () => {
    setIsQueueingTrain(true);
    setTrainNotice(null);
    try {
      const isBranchOnly = capabilities?.location_access_mode === "SCOPED";
      const payload = isBranchOnly
        ? {
            scopes: ["location" as const],
            horizons: [7, 14, 30] as ForecastHorizon[],
            targets: [
              "revenue",
              "quantity",
              "order_count",
            ] as ForecastTargetMetric[],
            location_ids: selectedLocationId
              ? [selectedLocationId]
              : (capabilities?.locations.map((l) => l.location_id) ?? []),
          }
        : {
            scopes: [
              "overall",
              "category",
              "product",
              "location",
            ] as ForecastScopeType[],
            horizons: [7, 14, 30] as ForecastHorizon[],
            targets: [
              "revenue",
              "quantity",
              "order_count",
            ] as ForecastTargetMetric[],
          };
      const res = await triggerScopedForecastTrain(payload);
      setTrainNotice({
        tone: "success",
        text: `${sanitizeBusinessNote(res.message_vi)} (Mã tác vụ: ${res.job_id}).`,
      });
    } catch (err) {
      setTrainNotice({
        tone: "error",
        text: formatUserFacingError(
          err,
          "Không thể đưa yêu cầu cập nhật dự báo vào hàng đợi lúc này.",
        ),
      });
    } finally {
      setIsQueueingTrain(false);
    }
  }, [capabilities, selectedLocationId]);

  const filteredProducts = useMemo<ProductSeriesReadinessItem[]>(() => {
    if (!capabilities) return [];
    const q = productQuery.trim().toLowerCase();
    return capabilities.products.filter((item) => {
      if (
        productCategoryFilter &&
        item.category !== productCategoryFilter
      ) {
        return false;
      }
      const rLevel = getReadinessForHorizon(item, horizon);
      if (productReadinessFilter === "ready" && rLevel !== "READY") {
        return false;
      }
      if (
        productReadinessFilter === "sparse_or_new" &&
        rLevel === "READY" &&
        item.demand_regime !== "low_count_sparse" &&
        item.demand_regime !== "intermittent" &&
        item.demand_regime !== "lumpy"
      ) {
        return false;
      }
      if (!q) return true;
      return (
        item.product_name.toLowerCase().includes(q) ||
        item.product_id.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q)
      );
    });
  }, [
    capabilities,
    horizon,
    productCategoryFilter,
    productQuery,
    productReadinessFilter,
  ]);

  const productSelectOptions = useMemo<ProductSeriesReadinessItem[]>(() => {
    if (!capabilities) return [];
    if (
      selectedProductId &&
      !filteredProducts.some((p) => p.product_id === selectedProductId)
    ) {
      const current = capabilities.products.find(
        (p) => p.product_id === selectedProductId,
      );
      return current ? [current, ...filteredProducts] : filteredProducts;
    }
    return filteredProducts;
  }, [capabilities, filteredProducts, selectedProductId]);

  const activeCategoryInfo = useMemo(() => {
    if (scopeType !== "category" || !capabilities) return null;
    return (
      capabilities.categories.find((c) => c.category === selectedCategory) ??
      null
    );
  }, [capabilities, scopeType, selectedCategory]);

  const activeProductInfo = useMemo(() => {
    if (scopeType !== "product" || !capabilities) return null;
    return (
      capabilities.products.find((p) => p.product_id === selectedProductId) ??
      null
    );
  }, [capabilities, scopeType, selectedProductId]);

  const activeLocationInfo = useMemo(() => {
    if (scopeType !== "location" || !capabilities) return null;
    return (
      capabilities.locations.find((l) => l.location_id === selectedLocationId) ??
      null
    );
  }, [capabilities, scopeType, selectedLocationId]);

  const isSelectionAligned =
    forecast !== null &&
    forecast.scope_type === scopeType &&
    forecast.target_metric === targetMetric &&
    forecast.horizon === horizon &&
    (scopeType === "overall" ||
      (scopeType === "category" && forecast.category === selectedCategory) ||
      (scopeType === "product" && forecast.product_id === selectedProductId) ||
      (scopeType === "location" &&
        forecast.location_id === selectedLocationId));

  const alignedForecast = isSelectionAligned ? forecast : null;
  const alignedEvaluation =
    isSelectionAligned &&
    evaluation !== null &&
    evaluation.scope_type === scopeType &&
    evaluation.target_metric === targetMetric &&
    evaluation.horizon === horizon &&
    (scopeType === "overall" ||
      (scopeType === "category" && evaluation.category === selectedCategory) ||
      (scopeType === "product" &&
        evaluation.product_id === selectedProductId) ||
      (scopeType === "location" &&
        evaluation.location_id === selectedLocationId))
      ? evaluation
      : null;

  const chartData = useMemo<ChartItem[]>(() => {
    if (!alignedForecast) return [];

    const items: ChartItem[] = [];
    const hist = alignedForecast.historical_context || [];
    hist.forEach((h, idx) => {
      const isCutoff =
        idx === hist.length - 1 && alignedForecast.predictions.length > 0;
      items.push({
        date: h.date,
        label: formatDateVi(h.date),
        actual: h.actual_value,
        predicted: isCutoff ? h.actual_value : null,
        intervalBand: null,
        lower: null,
        upper: null,
        confidenceLevel: null,
      });
    });

    (alignedForecast.predictions || []).forEach((p) => {
      const hasBand =
        alignedForecast.interval_status === "CALIBRATED" &&
        p.lower_bound !== null &&
        p.upper_bound !== null;
      items.push({
        date: p.date,
        label: formatDateVi(p.date),
        actual: null,
        predicted: p.predicted_value,
        intervalBand: hasBand
          ? [p.lower_bound as number, p.upper_bound as number]
          : null,
        lower: p.lower_bound,
        upper: p.upper_bound,
        confidenceLevel: p.confidence_level,
      });
    });

    return items;
  }, [alignedForecast]);

  const finalTest = useMemo(
    () => getScopedFinalTestSummary(alignedForecast, alignedEvaluation),
    [alignedForecast, alignedEvaluation],
  );

  const activeBacktest = useMemo(() => {
    if (!alignedEvaluation) return null;
    return backtestStrategy === "expanding"
      ? alignedEvaluation.expanding_backtest
      : alignedEvaluation.rolling_backtest;
  }, [alignedEvaluation, backtestStrategy]);

  const covariateAvailability = useMemo(() => {
    if (alignedEvaluation?.covariate_availability?.length) {
      return alignedEvaluation.covariate_availability;
    }
    return (
      capabilities?.covariate_availability_by_horizon?.[String(horizon)] ?? []
    );
  }, [alignedEvaluation, capabilities, horizon]);

  if (isInitialLoading) {
    return (
      <div className="space-y-4" aria-label="Đang tải dữ liệu dự báo">
        <Skeleton className="h-28 w-full rounded-xl" />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[...Array(4)].map((_, i) => (
            <Skeleton key={i} className="h-28 rounded-xl" />
          ))}
        </div>
        <Skeleton className="h-80 w-full rounded-xl" />
      </div>
    );
  }

  if (fatalError) {
    return (
      <Card className="border-danger-border bg-danger-bg/60" role="alert">
        <CardContent className="p-6">
          <div className="flex items-start gap-3">
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-danger-text" />
            <div className="space-y-2">
              <h2 className="text-base font-semibold text-danger-text">
                Không thể tải không gian dự báo
              </h2>
              <p className="text-sm text-danger-text">{fatalError.message}</p>
              <Button variant="primary" size="sm" onClick={handleRefreshAll}>
                <RefreshCw className="h-4 w-4" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
    );
  }

  const currency =
    alignedForecast?.currency ?? capabilities?.currency ?? "VND";
  const targetTitleVi =
    targetMetric === "quantity"
      ? "Sản lượng bán"
      : targetMetric === "order_count"
        ? "Số đơn hàng"
        : "Doanh thu";

  const scopeTitleVi =
    scopeType === "category" && selectedCategory
      ? `Danh mục: ${selectedCategory}`
      : scopeType === "product" && activeProductInfo
        ? `Mặt hàng: ${activeProductInfo.product_name} (${activeProductInfo.product_id})`
        : scopeType === "location" && activeLocationInfo
          ? `Chi nhánh: ${activeLocationInfo.location_name}`
          : "Toàn hệ thống";

  const verified = isScopedProtocolVerified(alignedForecast, alignedEvaluation);
  const intervalCalibrated =
    verified &&
    alignedForecast?.interval_status === "CALIBRATED" &&
    (alignedForecast.predictions?.length ?? 0) > 0 &&
    alignedForecast.predictions.every(
      (p) =>
        p.lower_bound !== null &&
        p.upper_bound !== null &&
        p.confidence_level !== null,
    );

  const peakDay =
    alignedForecast && alignedForecast.predictions.length > 0
      ? alignedForecast.predictions.reduce(
          (best, item) =>
            item.predicted_value > best.predicted_value ? item : best,
          alignedForecast.predictions[0],
        )
      : null;

  const sanitizedLimitations = [
    ...new Set(
      (alignedEvaluation?.limitations ?? []).map((lim) =>
        sanitizeBusinessNote(formatForecastLimitation(lim)),
      ),
    ),
  ];

  const readyCategoryCount =
    capabilities?.categories.filter(
      (c) => getReadinessForHorizon(c, horizon) === "READY",
    ).length ?? 0;
  const readyProductCount =
    capabilities?.products.filter(
      (p) => getReadinessForHorizon(p, horizon) === "READY",
    ).length ?? 0;
  const verifiedLocationCount =
    capabilities?.locations.filter((l) => l.mapping_verified).length ?? 0;

  const supportedScopes = capabilities?.supported_scopes ?? [
    "overall",
    "category",
    "product",
    "location",
  ];
  const isBranchScopedUser = capabilities?.location_access_mode === "SCOPED";

  return (
    <div className="min-w-0 space-y-5">
      {/* Unified Single-Row Tab Bar + Compact Filter Toolbar */}
      <Card className="min-w-0 overflow-hidden">
        <CardContent className="min-w-0 space-y-3.5 p-3.5 sm:p-4">
          {/* Row 1: Single-line Horizontal Tabs + Action Buttons */}
          <div className="flex flex-col gap-2.5 border-b border-border pb-3 lg:flex-row lg:items-center lg:justify-between">
            <div
              role="tablist"
              aria-label="Chọn chế độ không gian dự báo"
              data-testid="forecast-workspace-tabs"
              className="flex min-w-0 items-center gap-1 overflow-x-auto pb-0.5"
            >
              {(
                [
                  {
                    id: "forecast" as const,
                    label: "Dự báo & đối chứng",
                    visible: true,
                  },
                  {
                    id: "research" as const,
                    label: "Đối chiếu đa cấp",
                    visible: true,
                  },
                  {
                    id: "registry" as const,
                    label: "Sổ phiên bản",
                    visible: !isBranchScopedUser,
                  },
                  {
                    id: "monitoring" as const,
                    label: "Giám sát sai số",
                    visible: true,
                  },
                  {
                    id: "schedules" as const,
                    label: "Lịch & ngưỡng",
                    visible: !isBranchScopedUser,
                  },
                ] as const
              )
                .filter((tab) => tab.visible)
                .map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    aria-selected={effectiveView === tab.id}
                    data-testid={`forecast-tab-${tab.id}`}
                    onClick={() => setActiveView(tab.id)}
                    className={cn(
                      "shrink-0 cursor-pointer rounded-lg px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      effectiveView === tab.id
                        ? "bg-primary text-white shadow-xs"
                        : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
                    )}
                  >
                    {tab.label}
                  </button>
                ))}
            </div>

            <div className="flex shrink-0 flex-wrap items-center gap-2">
              {isBranchScopedUser && (
                <Badge variant="warning" className="whitespace-nowrap">
                  <Building2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>{capabilities?.locations.length ?? 0} chi nhánh</span>
                </Badge>
              )}
              <Button
                variant="outline"
                size="sm"
                onClick={handleRefreshAll}
                disabled={isSwitchingScope}
                className="whitespace-nowrap"
              >
                <RefreshCw
                  className={cn(
                    "h-3.5 w-3.5",
                    isSwitchingScope && "animate-spin",
                  )}
                  aria-hidden="true"
                />
                <span>Tải lại</span>
              </Button>
              {canManageForecastJobs && (
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => void handleTriggerRetrain()}
                  disabled={isQueueingTrain}
                  className="whitespace-nowrap"
                >
                  <Play className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>
                    {isQueueingTrain
                      ? "Đang gửi hàng đợi..."
                      : "Cập nhật dự báo nền"}
                  </span>
                </Button>
              )}
            </div>
          </div>

          {trainNotice && (
            <div
              role="status"
              className={cn(
                "rounded-lg border px-3.5 py-2 text-xs",
                trainNotice.tone === "success"
                  ? "border-secondary/30 bg-secondary/10 text-on-surface"
                  : "border-danger-border bg-danger-bg/60 text-danger-text",
              )}
            >
              {trainNotice.text}
            </div>
          )}

          {/* Row 2: Compact Filter Selectors */}
          <div className="grid grid-cols-1 gap-2.5 xl:grid-cols-12">
            {/* Scope Selector */}
            <div className="space-y-1 xl:col-span-5">
              <span className="block text-[11px] font-medium text-text-secondary">
                Phạm vi dự báo
              </span>
              <div
                className="flex items-center gap-1 overflow-x-auto rounded-lg border border-border bg-neutral p-1"
                role="group"
                aria-label="Chọn phạm vi dự báo"
              >
                {(
                  ["overall", "category", "product", "location"] as const
                ).map((sc) => {
                  const enabled = supportedScopes.includes(sc);
                  if (!enabled) return null;
                  return (
                    <button
                      key={sc}
                      type="button"
                      data-testid={`forecast-scope-${sc}`}
                      onClick={() => {
                        if (
                          sc === "category" &&
                          !selectedCategory &&
                          capabilities?.categories.length
                        ) {
                          setSelectedCategory(
                            capabilities.categories[0].category,
                          );
                        }
                        if (
                          sc === "product" &&
                          !selectedProductId &&
                          capabilities?.products.length
                        ) {
                          setSelectedProductId(
                            capabilities.products[0].product_id,
                          );
                        }
                        if (
                          sc === "location" &&
                          !selectedLocationId &&
                          capabilities?.locations.length
                        ) {
                          const firstVer = capabilities.locations.find(
                            (l) => l.mapping_verified,
                          );
                          setSelectedLocationId(
                            firstVer?.location_id ??
                              capabilities.locations[0].location_id,
                          );
                        }
                        setScopeType(sc);
                      }}
                      className={cn(
                        "flex-1 shrink-0 cursor-pointer rounded-md px-2.5 py-1.5 text-center text-xs font-medium whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                        scopeType === sc
                          ? "bg-surface text-primary shadow-sm"
                          : "text-text-secondary hover:text-on-surface",
                      )}
                    >
                      {SCOPE_LABELS_VI[sc]}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Target Selector */}
            <div className="space-y-1 xl:col-span-4">
              <span className="block text-[11px] font-medium text-text-secondary">
                Chỉ tiêu dự báo
              </span>
              <div
                className="flex items-center gap-1 overflow-x-auto rounded-lg border border-border bg-neutral p-1"
                role="group"
                aria-label="Chọn chỉ tiêu dự báo"
              >
                <button
                  type="button"
                  data-testid="forecast-target-revenue"
                  onClick={() => setTargetMetric("revenue")}
                  className={cn(
                    "flex-1 shrink-0 cursor-pointer rounded-md px-2.5 py-1.5 text-center text-xs font-medium whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    targetMetric === "revenue"
                      ? "bg-surface text-primary shadow-sm"
                      : "text-text-secondary hover:text-on-surface",
                  )}
                >
                  Doanh thu
                </button>
                <button
                  type="button"
                  data-testid="forecast-target-quantity"
                  onClick={() => setTargetMetric("quantity")}
                  className={cn(
                    "flex-1 shrink-0 cursor-pointer rounded-md px-2.5 py-1.5 text-center text-xs font-medium whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    targetMetric === "quantity"
                      ? "bg-surface text-primary shadow-sm"
                      : "text-text-secondary hover:text-on-surface",
                  )}
                >
                  Sản lượng
                </button>
                <button
                  type="button"
                  data-testid="forecast-target-order_count"
                  onClick={() => setTargetMetric("order_count")}
                  className={cn(
                    "flex-1 shrink-0 cursor-pointer rounded-md px-2.5 py-1.5 text-center text-xs font-medium whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    targetMetric === "order_count"
                      ? "bg-surface text-primary shadow-sm"
                      : "text-text-secondary hover:text-on-surface",
                  )}
                >
                  Số đơn hàng
                </button>
              </div>
            </div>

            {/* Horizon Selector */}
            <div className="space-y-1 xl:col-span-3">
              <span className="block text-[11px] font-medium text-text-secondary">
                Kỳ hạn dự báo
              </span>
              <div
                className="flex items-center gap-1 overflow-x-auto rounded-lg border border-border bg-neutral p-1"
                role="group"
                aria-label="Chọn kỳ hạn dự báo"
              >
                {([7, 14, 30] as const).map((hz) => (
                  <button
                    key={hz}
                    type="button"
                    data-testid={`forecast-horizon-${hz}`}
                    onClick={() => setHorizon(hz)}
                    className={cn(
                      "flex-1 shrink-0 cursor-pointer rounded-md px-2.5 py-1.5 text-center text-xs font-medium whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      horizon === hz
                        ? "bg-surface text-primary shadow-sm"
                        : "text-text-secondary hover:text-on-surface",
                    )}
                  >
                    {hz} ngày
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Category Picker */}
          {scopeType === "category" && capabilities && (
            <div className="space-y-2 rounded-xl border border-border bg-neutral/60 p-3">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <label
                  htmlFor="forecast-category-select"
                  className="flex items-center gap-1.5 text-xs font-semibold text-on-surface"
                >
                  <Layers className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>Chọn danh mục ngành hàng</span>
                </label>
                {activeCategoryInfo && (
                  <span className="text-xs text-text-muted tabular-nums">
                    Quan sát:{" "}
                    {formatNumberVi(activeCategoryInfo.observed_in_life_days)}{" "}
                    ngày · Có đơn:{" "}
                    {formatNumberVi(activeCategoryInfo.active_sales_days)} ngày
                  </span>
                )}
              </div>

              <select
                id="forecast-category-select"
                value={selectedCategory}
                onChange={(e) => setSelectedCategory(e.target.value)}
                className="w-full min-w-0 max-w-full truncate rounded-lg border border-border bg-surface px-3 py-1.5 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                {capabilities.categories.map((cat) => {
                  const catReady =
                    getReadinessForHorizon(cat, horizon) === "READY";
                  return (
                    <option key={cat.category} value={cat.category}>
                      {cat.category} ({cat.observed_in_life_days} ngày
                      {catReady
                        ? ` · Đủ điều kiện ${horizon}N`
                        : ` · Chưa đủ lịch sử ${horizon}N`}
                      )
                    </option>
                  );
                })}
              </select>
            </div>
          )}

          {/* Product Searchable Picker */}
          {scopeType === "product" && capabilities && (
            <div
              className="min-w-0 space-y-2.5 overflow-hidden rounded-xl border border-border bg-neutral/60 p-3"
              data-testid="forecast-product-picker"
            >
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <label
                  htmlFor="forecast-product-select"
                  className="flex items-center gap-1.5 text-xs font-semibold text-on-surface"
                >
                  <Package
                    className="h-4 w-4 shrink-0 text-primary"
                    aria-hidden="true"
                  />
                  <span>
                    Chọn mặt hàng ({filteredProducts.length}/
                    {capabilities.products.length})
                  </span>
                </label>
                {activeProductInfo && (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge
                      variant={
                        activeProductInfo.demand_regime === "cold_start"
                          ? "warning"
                          : activeProductInfo.demand_regime ===
                              "low_count_sparse"
                            ? "default"
                            : "neutral"
                      }
                    >
                      {mapDemandRegimeLabelVi(activeProductInfo.demand_regime)}
                    </Badge>
                    {activeProductInfo.catalog_status === "INACTIVE" && (
                      <Badge variant="warning">Đang tạm ngừng bán</Badge>
                    )}
                  </div>
                )}
              </div>

              <div className="grid grid-cols-1 gap-2 md:grid-cols-12">
                <div className="relative min-w-0 md:col-span-5">
                  <Search
                    className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-text-muted"
                    aria-hidden="true"
                  />
                  <input
                    type="search"
                    value={productQuery}
                    onChange={(e) => setProductQuery(e.target.value)}
                    placeholder="Tìm theo tên hoặc mã mặt hàng..."
                    aria-label="Tìm kiếm mặt hàng dự báo"
                    className="w-full min-w-0 rounded-lg border border-border bg-surface py-1.5 pr-3 pl-9 text-xs text-on-surface placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>

                <div className="min-w-0 md:col-span-4">
                  <select
                    aria-label="Lọc mặt hàng theo danh mục"
                    value={productCategoryFilter}
                    onChange={(e) => setProductCategoryFilter(e.target.value)}
                    className="w-full min-w-0 max-w-full truncate rounded-lg border border-border bg-surface px-3 py-1.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value="">Tất cả danh mục</option>
                    {capabilities.categories.map((cat) => (
                      <option key={cat.category} value={cat.category}>
                        {cat.category}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="min-w-0 md:col-span-3">
                  <select
                    aria-label="Lọc mặt hàng theo trạng thái lịch sử"
                    value={productReadinessFilter}
                    onChange={(e) =>
                      setProductReadinessFilter(
                        e.target.value as "all" | "ready" | "sparse_or_new",
                      )
                    }
                    className="w-full min-w-0 max-w-full truncate rounded-lg border border-border bg-surface px-3 py-1.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value="all">Mọi chế độ nhu cầu</option>
                    <option value="ready">Đủ điều kiện {horizon} ngày</option>
                    <option value="sparse_or_new">
                      Cầu ngắt quãng / mới mở bán
                    </option>
                  </select>
                </div>
              </div>

              <select
                id="forecast-product-select"
                data-testid="forecast-product-select"
                value={selectedProductId}
                onChange={(e) => setSelectedProductId(e.target.value)}
                className="w-full min-w-0 max-w-full truncate rounded-lg border border-border bg-surface px-3 py-1.5 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                {productSelectOptions.map((prod) => {
                  const pReady =
                    getReadinessForHorizon(prod, horizon) === "READY";
                  return (
                    <option key={prod.product_id} value={prod.product_id}>
                      {prod.product_name} ({prod.product_id}) · {prod.category}{" "}
                      · {prod.active_sales_days}/{prod.observed_in_life_days}{" "}
                      ngày có đơn ·{" "}
                      {pReady
                        ? mapDemandRegimeLabelVi(prod.demand_regime)
                        : "Chưa đủ lịch sử"}
                    </option>
                  );
                })}
              </select>
            </div>
          )}

          {/* Location (Branch / Store) Picker */}
          {scopeType === "location" && capabilities && (
            <div
              className="min-w-0 space-y-2.5 overflow-hidden rounded-xl border border-border bg-neutral/60 p-3"
              data-testid="forecast-location-picker"
            >
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <label
                  htmlFor="forecast-location-select"
                  className="flex items-center gap-1.5 text-xs font-semibold text-on-surface"
                >
                  <Building2
                    className="h-4 w-4 shrink-0 text-primary"
                    aria-hidden="true"
                  />
                  <span>Chọn chi nhánh / đơn vị hoạt động</span>
                </label>
                {activeLocationInfo && (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge
                      variant={
                        activeLocationInfo.mapping_verified
                          ? "success"
                          : "warning"
                      }
                    >
                      {activeLocationInfo.mapping_verified
                        ? `Đã xác minh (${activeLocationInfo.mapped_channels.join(", ")})`
                        : "Chưa xác minh kênh bán"}
                    </Badge>
                  </div>
                )}
              </div>

              {capabilities.locations.length === 0 ? (
                <div className="rounded-lg border border-dashed border-border bg-surface p-3 text-xs text-text-secondary">
                  Chưa có đơn vị hoạt động nào được khai báo cho nguồn dữ liệu
                  hiện tại.
                </div>
              ) : (
                <select
                  id="forecast-location-select"
                  data-testid="forecast-location-select"
                  value={selectedLocationId}
                  onChange={(e) => setSelectedLocationId(e.target.value)}
                  className="w-full min-w-0 max-w-full truncate rounded-lg border border-border bg-surface px-3 py-1.5 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  {capabilities.locations.map((loc) => {
                    const lReady =
                      getReadinessForHorizon(loc, horizon) === "READY";
                    return (
                      <option key={loc.location_id} value={loc.location_id}>
                        {loc.location_name} ({loc.location_code}) ·{" "}
                        {loc.mapping_verified
                          ? lReady
                            ? `${loc.observed_in_life_days} ngày · Đủ điều kiện`
                            : `${loc.observed_in_life_days} ngày · Chưa đủ lịch sử`
                          : "Chưa ánh xạ kênh bán"}
                      </option>
                    );
                  })}
                </select>
              )}

              {activeLocationInfo && !activeLocationInfo.mapping_verified && (
                <div className="flex flex-col gap-2 rounded-lg border border-warning-border bg-warning-bg/60 p-3 text-xs text-on-surface sm:flex-row sm:items-center sm:justify-between">
                  <p className="leading-relaxed">
                    Đơn vị <strong>{activeLocationInfo.location_name}</strong>{" "}
                    chưa có kênh bán hàng định danh riêng được xác minh. Hệ
                    thống giữ nguyên tắc không tự chia doanh thu toàn chuỗi cho
                    từng cửa hàng khi thiếu ánh xạ xác thực.
                  </p>
                  {canViewOrg && (
                    <Link
                      href="/organization"
                      className="inline-flex shrink-0 items-center gap-1 rounded-md border border-border bg-surface px-3 py-1.5 text-xs font-semibold text-primary hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <span>Mở Chi nhánh &amp; cửa hàng</span>
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  )}
                </div>
              )}
            </div>
          )}

          {/* Compact Business-Friendly Status Strip when Forecast is READY */}
          {effectiveView === "forecast" &&
            isSelectionAligned &&
            alignedForecast &&
            alignedForecast.status === "READY" && (() => {
              const forecastRangeShort = formatForecastDateRangeVi(
                alignedForecast.forecast_start_date,
                alignedForecast.forecast_end_date,
              );
              return (
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2.5 text-xs text-text-secondary">
                  <div className="flex flex-wrap items-center gap-2">
                    {verified ? (
                      <Badge variant="success">
                        <CheckCircle2
                          className="h-3 w-3 shrink-0"
                          aria-hidden="true"
                        />
                        <span>Đã kiểm chứng</span>
                      </Badge>
                    ) : (
                      <Badge variant="warning">
                        <AlertTriangle
                          className="h-3 w-3 shrink-0"
                          aria-hidden="true"
                        />
                        <span>Cần kiểm tra lại</span>
                      </Badge>
                    )}
                    <span className="text-xs font-medium text-on-surface tabular-nums">
                      {forecastRangeShort
                        ? `Dự báo cho ${forecastRangeShort}`
                        : `Dự báo ${alignedForecast.horizon} ngày sau mốc chốt`}
                    </span>
                  </div>
                  <span className="text-[11px] text-text-muted tabular-nums">
                    Dữ liệu chốt đến:{" "}
                    <strong className="font-medium text-on-surface">
                      {alignedForecast.cutoff_date
                        ? formatDateVi(alignedForecast.cutoff_date)
                        : "—"}
                    </strong>
                  </span>
                </div>
              );
            })()}
        </CardContent>
      </Card>

      {effectiveView === "research" ? (
        <ForecastResearchPanel
          canManageForecastRegistry={canManageForecastRegistry}
          scopeType={scopeType}
          selectedCategory={selectedCategory}
          selectedProductId={selectedProductId}
          selectedLocationId={selectedLocationId}
          targetMetric={targetMetric}
          horizon={horizon}
          currency={currency}
        />
      ) : effectiveView === "registry" && !isBranchScopedUser ? (
        <ForecastRegistryPanel
          canManageForecastRegistry={canManageForecastRegistry}
          canManageForecastJobs={canManageForecastJobs}
          scopeType={scopeType}
          selectedCategory={selectedCategory}
          selectedProductId={selectedProductId}
          selectedLocationId={selectedLocationId}
          targetMetric={targetMetric}
          horizon={horizon}
          onActivePointerChanged={handleSilentPointerRefresh}
        />
      ) : effectiveView === "monitoring" ? (
        <ForecastMonitoringPanel
          scopeType={scopeType}
          selectedCategory={selectedCategory}
          selectedProductId={selectedProductId}
          selectedLocationId={selectedLocationId}
          targetMetric={targetMetric}
          horizon={horizon}
          currency={currency}
        />
      ) : effectiveView === "schedules" && !isBranchScopedUser ? (
        <ForecastSchedulesPolicyPanel
          canManageForecastRegistry={canManageForecastRegistry}
        />
      ) : (
        <>
          {!isSelectionAligned && isSwitchingScope && (
        <div className="space-y-4" aria-label="Đang chuyển phạm vi dự báo">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[...Array(4)].map((_, i) => (
              <Skeleton key={i} className="h-28 rounded-xl" />
            ))}
          </div>
          <Skeleton className="h-80 w-full rounded-xl" />
        </div>
      )}

      {/* Non-Ready Scoped States (INSUFFICIENT_DATA / NOT_TRAINED / SOURCE_MISMATCH) */}
      {isSelectionAligned &&
        alignedForecast &&
        alignedForecast.status !== "READY" && (
          <Card
            className="min-w-0 overflow-hidden border-warning-border bg-warning-bg/50"
            role="status"
            data-testid="forecast-non-ready-card"
          >
            <CardContent className="min-w-0 space-y-4 p-6">
              <div className="flex items-start gap-3">
                <Database className="mt-0.5 h-5 w-5 shrink-0 text-warning-text" />
                <div className="min-w-0 space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="warning" className="max-w-full whitespace-normal text-left">
                      {alignedForecast.policy_mode === "abstain_unmapped"
                        ? "Chưa xác minh ánh xạ chi nhánh"
                        : alignedForecast.status === "INSUFFICIENT_DATA"
                          ? "Chưa đủ lịch sử hoặc mật độ giao dịch"
                          : alignedForecast.status === "SOURCE_MISMATCH"
                            ? "Dữ liệu mới cần cập nhật dự báo"
                            : "Chưa tạo bản dự báo"}
                    </Badge>
                    <Badge variant="neutral" className="max-w-full whitespace-normal text-left">
                      {formatNumberVi(alignedForecast.observed_days)} /{" "}
                      {formatNumberVi(alignedForecast.minimum_required_days)}{" "}
                      ngày tối thiểu
                    </Badge>
                    {alignedForecast.policy_mode && (
                      <Badge variant="neutral" className="max-w-full whitespace-normal text-left">
                        {mapPolicyModeLabelVi(alignedForecast.policy_mode)}
                      </Badge>
                    )}
                  </div>
                  <h3 className="text-base font-semibold text-on-surface">
                    {alignedForecast.policy_mode === "abstain_unmapped"
                      ? "Đơn vị đang chọn chưa có dữ liệu bán hàng định danh đã xác minh"
                      : alignedForecast.status === "INSUFFICIENT_DATA"
                        ? `Dừng dự báo trung thực cho kỳ hạn ${horizon} ngày trên phạm vi này`
                        : "Cần cập nhật tiến trình dự báo cho tổ hợp đang chọn"}
                  </h3>
                  <p className="text-xs leading-relaxed text-text-secondary">
                    {sanitizeBusinessNote(alignedForecast.readiness_message_vi)}
                  </p>
                  {alignedForecast.pre_introduction_days > 0 &&
                    alignedForecast.policy_mode !== "abstain_unmapped" && (
                      <p className="text-xs text-text-muted">
                        Quy tắc bảo toàn chuỗi thời gian: Hệ thống không tự điền
                        số 0 vào{" "}
                        {formatNumberVi(alignedForecast.pre_introduction_days)}{" "}
                        ngày trước thời điểm bắt đầu phát sinh giao dịch để tránh
                        làm méo xu hướng thực tế.
                      </p>
                    )}
                </div>
              </div>
            </CardContent>
          </Card>
        )}

      {/* Ready Forecast Workspace */}
      {isSelectionAligned &&
        alignedForecast &&
        alignedForecast.status === "READY" && (
          <>
            {/* 4 Summary Cards — crisp sentence case + single-line currency */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="relative min-w-0 overflow-hidden rounded-xl border border-navy-800 bg-navy-900 p-4 text-white shadow-[0_8px_24px_rgba(16,42,67,0.14)]">
                <span
                  aria-hidden="true"
                  className="absolute inset-y-0 left-0 w-1 bg-[#60A5FA]"
                />
                <div className="flex items-center justify-between gap-2 text-on-navy-muted">
                  <span className="text-xs font-medium">
                    {formatForecastDateRangeVi(
                      alignedForecast.forecast_start_date,
                      alignedForecast.forecast_end_date,
                    )
                      ? `Dự báo cho ${formatForecastDateRangeVi(
                          alignedForecast.forecast_start_date,
                          alignedForecast.forecast_end_date,
                        )}`
                      : `Tổng dự kiến ${alignedForecast.horizon} ngày`}
                  </span>
                  <TrendingUp className="h-4 w-4 shrink-0 text-[#60A5FA]" />
                </div>
                <div className="mt-2.5">
                  <div
                    className="text-xl font-bold tracking-tight whitespace-nowrap text-white tabular-nums xl:text-2xl"
                    data-testid="forecast-hero-total"
                  >
                    {formatForecastValueVi(
                      alignedForecast.total_predicted_value,
                      targetMetric,
                      currency,
                    )}
                  </div>
                  <p className="mt-1 line-clamp-1 text-xs text-on-navy-muted">
                    {scopeTitleVi} · {targetTitleVi}
                  </p>
                </div>
              </div>

              <div className="relative min-w-0 overflow-hidden rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
                <span
                  aria-hidden="true"
                  className="absolute inset-x-0 top-0 h-[3px] bg-secondary"
                />
                <div className="flex items-center justify-between gap-2 text-text-secondary">
                  <span className="text-xs font-medium">
                    Bình quân mỗi ngày
                  </span>
                  <BarChart3 className="h-4 w-4 shrink-0 text-secondary" />
                </div>
                <div className="mt-2.5">
                  <div className="text-xl font-bold tracking-tight whitespace-nowrap text-on-surface tabular-nums xl:text-2xl">
                    {formatForecastValueVi(
                      alignedForecast.average_daily_predicted,
                      targetMetric,
                      currency,
                    )}
                  </div>
                  <p className="mt-1 text-xs text-text-muted">
                    {formatForecastDateRangeVi(
                      alignedForecast.forecast_start_date,
                      alignedForecast.forecast_end_date,
                    )
                      ? `Bình quân kỳ ${formatForecastDateRangeVi(
                          alignedForecast.forecast_start_date,
                          alignedForecast.forecast_end_date,
                        )}`
                      : `Trung bình kỳ ${alignedForecast.horizon} ngày`}
                  </p>
                </div>
              </div>

              <div className="relative min-w-0 overflow-hidden rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
                <span
                  aria-hidden="true"
                  className="absolute inset-x-0 top-0 h-[3px] bg-primary"
                />
                <div className="flex items-center justify-between gap-2 text-text-secondary">
                  <span className="text-xs font-medium">
                    Ngày dự kiến cao nhất
                  </span>
                  <ArrowUpRight className="h-4 w-4 shrink-0 text-primary" />
                </div>
                <div className="mt-2.5">
                  <div className="text-xl font-bold tracking-tight whitespace-nowrap text-on-surface tabular-nums xl:text-2xl">
                    {peakDay
                      ? formatForecastValueVi(
                          peakDay.predicted_value,
                          targetMetric,
                          currency,
                        )
                      : "—"}
                  </div>
                  <p className="mt-1 text-xs text-text-muted tabular-nums">
                    {peakDay
                      ? `${formatDateVi(peakDay.date)} (Ngày +${peakDay.step})`
                      : "Chưa có dữ liệu"}
                  </p>
                </div>
              </div>

              <div className="relative min-w-0 overflow-hidden rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
                <span
                  aria-hidden="true"
                  className="absolute inset-x-0 top-0 h-[3px] bg-tertiary"
                />
                <div className="flex items-center justify-between gap-2 text-text-secondary">
                  <span className="text-xs font-medium">
                    Sai số kiểm chứng
                  </span>
                  <ShieldCheck className="h-4 w-4 shrink-0 text-secondary" />
                </div>
                <div className="mt-2.5">
                  <div className="text-xl font-bold tracking-tight whitespace-nowrap text-on-surface tabular-nums xl:text-2xl">
                    {formatWapePercent(
                      finalTest.cvMeanErrorRatio ?? finalTest.errorRatio,
                    )}
                  </div>
                  <p className="mt-1 text-xs text-text-muted tabular-nums">
                    Cuối kỳ: {formatWapePercent(finalTest.errorRatio)} · Độ phủ:{" "}
                    {formatCoveragePercent(alignedForecast.empirical_coverage)}
                  </p>
                </div>
              </div>
            </div>

            {/* Main Forecast Chart with Calibrated Band */}
            <Card className="min-w-0 overflow-hidden p-5">
              <div className="mb-4 flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h3 className="text-base font-semibold text-on-surface">
                    {targetTitleVi} thực tế{" "}
                    {alignedForecast.historical_context.length} ngày chốt gần
                    nhất &amp;{" "}
                    {formatForecastDateRangeVi(
                      alignedForecast.forecast_start_date,
                      alignedForecast.forecast_end_date,
                    )
                      ? `Dự báo cho ${formatForecastDateRangeVi(
                          alignedForecast.forecast_start_date,
                          alignedForecast.forecast_end_date,
                        )}`
                      : `Mức dự kiến ${alignedForecast.horizon} ngày`}
                  </h3>
                  <p className="text-xs text-text-muted">
                    Đường liền xanh lam: Thực tế đã ghi nhận · Đường đứt nét
                    xanh ngọc: Dự kiến kèm vùng dao động tham khảo
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-4 text-xs">
                  <span className="inline-flex items-center gap-1.5 text-text-secondary">
                    <span className="h-2 w-4 rounded-sm bg-primary" /> Thực tế
                  </span>
                  <span className="inline-flex items-center gap-1.5 text-text-secondary">
                    <span className="h-2 w-4 rounded-sm bg-secondary" /> Mức dự
                    kiến
                  </span>
                  {intervalCalibrated && (
                    <span className="inline-flex items-center gap-1.5 text-text-secondary">
                      <span className="h-2.5 w-4 rounded-sm bg-secondary/20" />{" "}
                      Khoảng tham khảo{" "}
                      {alignedForecast.nominal_coverage
                        ? `${Math.round(alignedForecast.nominal_coverage * 100)}%`
                        : ""}
                    </span>
                  )}
                </div>
              </div>

              <div className="h-80 w-full min-w-0">
                {isClient ? (
                  <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                    <ComposedChart
                      data={chartData}
                      margin={{ top: 10, right: 16, left: 4, bottom: 16 }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 3"
                        vertical={false}
                        stroke="#DCE5EF"
                      />
                      <XAxis
                        dataKey="label"
                        stroke="#526177"
                        fontSize={11}
                        tickLine={false}
                        axisLine={{ stroke: "#DCE5EF" }}
                        interval="preserveStartEnd"
                      />
                      <YAxis
                        stroke="#526177"
                        fontSize={11}
                        tickLine={false}
                        axisLine={false}
                        width={60}
                        tickFormatter={(val: number) =>
                          formatForecastAxisTickVi(val, targetMetric, currency)
                        }
                      />
                      <Tooltip
                        content={
                          <ForecastTooltip
                            targetMetric={targetMetric}
                            currency={currency}
                            intervalCalibrated={intervalCalibrated}
                          />
                        }
                      />
                      {intervalCalibrated && (
                        <Area
                          type="monotone"
                          dataKey="intervalBand"
                          stroke="none"
                          fill="#0F766E"
                          fillOpacity={0.14}
                          connectNulls={false}
                          isAnimationActive={false}
                        />
                      )}
                      <Line
                        type="monotone"
                        dataKey="actual"
                        name="Thực tế"
                        stroke="#2457D6"
                        strokeWidth={2.5}
                        dot={
                          chartData.length <= 36
                            ? { r: 2.5, fill: "#2457D6" }
                            : false
                        }
                        activeDot={{ r: 5 }}
                        connectNulls={false}
                        isAnimationActive={false}
                      />
                      <Line
                        type="monotone"
                        dataKey="predicted"
                        name="Mức dự kiến"
                        stroke="#0F766E"
                        strokeWidth={2.5}
                        strokeDasharray="4 4"
                        dot={
                          chartData.length <= 36
                            ? { r: 3, fill: "#0F766E" }
                            : false
                        }
                        activeDot={{ r: 5.5 }}
                        connectNulls={false}
                        isAnimationActive={false}
                      />
                    </ComposedChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="flex h-full items-center justify-center text-xs text-text-muted">
                    Đang tải biểu đồ...
                  </div>
                )}
              </div>
            </Card>

            {/* Daily Step Breakdown Grid */}
            <div className="space-y-3">
              <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
                <h3 className="text-sm font-semibold text-on-surface">
                  Chi tiết mức dự kiến từng ngày ({alignedForecast.horizon}{" "}
                  bước)
                </h3>
                <span className="text-xs text-text-muted">
                  {intervalCalibrated
                    ? `Khoảng dao động tham khảo (${Math.round((alignedForecast.nominal_coverage ?? 0.8) * 100)}%)`
                    : "Khoảng dao động tham khảo chưa sẵn sàng"}
                </span>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-6">
                {alignedForecast.predictions.map((p) => (
                  <div
                    key={p.step}
                    className="min-w-0 rounded-xl border border-border bg-surface p-3.5 shadow-[0_1px_3px_rgba(16,42,67,0.05)]"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5 text-xs text-text-muted">
                      <span className="font-semibold whitespace-nowrap text-secondary">
                        Ngày +{p.step}
                      </span>
                      <span className="whitespace-nowrap tabular-nums">
                        {formatDateVi(p.date)}
                      </span>
                    </div>
                    <div className="mt-2 text-base font-bold whitespace-nowrap text-on-surface tabular-nums">
                      {formatForecastValueVi(
                        p.predicted_value,
                        targetMetric,
                        currency,
                      )}
                    </div>
                    <div className="mt-1 text-[11px] text-text-muted tabular-nums">
                      {intervalCalibrated &&
                      p.lower_bound !== null &&
                      p.upper_bound !== null
                        ? `${formatForecastValueVi(p.lower_bound, targetMetric, currency)} – ${formatForecastValueVi(p.upper_bound, targetMetric, currency)}`
                        : "Chưa có khoảng tham khảo"}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {evaluationError && (
              <Card
                className="border-warning-border bg-warning-bg p-5 text-warning-text"
                role="alert"
              >
                <div className="flex items-start gap-3">
                  <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-warning-text" />
                  <div className="space-y-2">
                    <h3 className="text-sm font-semibold">
                      Không thể tải bảng đối chiếu chi tiết
                    </h3>
                    <p className="text-xs">{evaluationError.message}</p>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={handleRefreshAll}
                    >
                      <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Thử lại</span>
                    </Button>
                  </div>
                </div>
              </Card>
            )}

            {/* Collapsible Deep Method & Verification Details */}
            <details
              data-testid="forecast-methodology-details"
              className="group rounded-xl border border-border bg-surface text-xs text-text-secondary"
            >
              <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-4 py-3 font-semibold text-on-surface select-none hover:bg-surface-subtle/60">
                <span className="inline-flex items-center gap-2">
                  <Info
                    className="h-4 w-4 shrink-0 text-primary"
                    aria-hidden="true"
                  />
                  <span>Chi tiết phương pháp &amp; kiểm chứng mô hình</span>
                </span>
                <ChevronDown
                  className="h-4 w-4 shrink-0 text-text-muted transition-transform duration-150 group-open:rotate-180"
                  aria-hidden="true"
                />
              </summary>
              <div className="space-y-4 border-t border-border p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="neutral">
                    Phương pháp:{" "}
                    {mapForecastMethodLabelVi(alignedForecast.model_type)}
                  </Badge>
                  <Badge
                    variant={
                      alignedForecast.champion_is_ml ? "default" : "warning"
                    }
                  >
                    {alignedForecast.policy_mode === "baseline_only_sparse"
                      ? "Chuỗi thưa: dùng đối chứng cơ sở"
                      : alignedForecast.champion_is_ml
                        ? "Học máy vượt đối chứng"
                        : "Đối chứng cơ sở dẫn đầu"}
                  </Badge>
                  {capabilities && capabilities.store_observed_days > 0 && (
                    <Badge variant="neutral">
                      Chuỗi hệ thống:{" "}
                      {formatNumberVi(capabilities.store_observed_days)} ngày
                    </Badge>
                  )}
                  {capabilities && capabilities.categories.length > 0 && (
                    <Badge variant="neutral">
                      Danh mục đủ lịch sử ({horizon}N): {readyCategoryCount}/
                      {capabilities.categories.length}
                    </Badge>
                  )}
                  {capabilities && capabilities.products.length > 0 && (
                    <Badge variant="neutral">
                      Mặt hàng đủ lịch sử ({horizon}N): {readyProductCount}/
                      {capabilities.products.length}
                    </Badge>
                  )}
                  {capabilities && capabilities.locations.length > 0 && (
                    <Badge variant="neutral">
                      Chi nhánh đã ánh xạ: {verifiedLocationCount}/
                      {capabilities.locations.length}
                    </Badge>
                  )}
                </div>

                {/* Multi-Window Backtest & Honest Baseline Comparison */}
                {alignedEvaluation && activeBacktest && (
                  <div className="space-y-4 rounded-xl border border-border bg-neutral/40 p-4">
                    <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
                      <div className="space-y-1">
                        <h3 className="text-sm font-semibold text-on-surface">
                          Kiểm chứng lùi nhiều cửa sổ thời gian &amp; Đối chứng
                          phương pháp
                        </h3>
                        <p className="text-xs text-text-muted">
                          Mỗi cửa sổ huấn luyện lại hoàn toàn từ đầu, cách ly đủ{" "}
                          {activeBacktest.embargo_days} ngày mục tiêu trước khi
                          đối chiếu để triệt tiêu rò rỉ dữ liệu tương lai.
                        </p>
                      </div>

                      <div
                        className="inline-flex self-start rounded-lg border border-border bg-surface p-1"
                        role="group"
                        aria-label="Chọn chế độ cửa sổ kiểm chứng"
                      >
                        <button
                          type="button"
                          onClick={() => setBacktestStrategy("expanding")}
                          className={cn(
                            "cursor-pointer rounded-md px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                            backtestStrategy === "expanding"
                              ? "bg-primary-soft text-primary shadow-xs"
                              : "text-text-secondary hover:text-on-surface",
                          )}
                        >
                          Cửa sổ mở rộng (
                          {alignedEvaluation.expanding_backtest.n_folds} kỳ)
                        </button>
                        <button
                          type="button"
                          onClick={() => setBacktestStrategy("rolling")}
                          className={cn(
                            "cursor-pointer rounded-md px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                            backtestStrategy === "rolling"
                              ? "bg-primary-soft text-primary shadow-xs"
                              : "text-text-secondary hover:text-on-surface",
                          )}
                        >
                          Cửa sổ trượt (
                          {alignedEvaluation.rolling_backtest.n_folds} kỳ)
                        </button>
                      </div>
                    </div>

                    {/* Honest Assessment Banner */}
                    <div
                      className={cn(
                        "rounded-xl border p-3.5 text-xs leading-relaxed",
                        alignedEvaluation.champion_is_ml
                          ? "border-secondary/30 bg-secondary/5 text-on-surface"
                          : "border-warning-border bg-warning-bg/60 text-on-surface",
                      )}
                    >
                      <span className="font-semibold">
                        Nhận định đối chứng:{" "}
                      </span>
                      {sanitizeBusinessNote(
                        alignedEvaluation.honest_assessment_vi,
                      )}
                    </div>

                    {/* Candidate Comparison Table across Multi-Window CV + Final Test */}
                    <div className="space-y-2">
                      <h4 className="text-xs font-semibold text-text-secondary">
                        Bảng đối chứng{" "}
                        {activeBacktest.aggregated_candidates.length} phương
                        pháp (trung bình qua {activeBacktest.n_folds} cửa sổ
                        &amp; kiểm tra độc lập cuối kỳ)
                      </h4>
                      <div className="overflow-x-auto rounded-xl border border-border">
                        <table className="w-full min-w-[680px] border-collapse text-left text-xs">
                          <thead className="bg-neutral text-text-secondary">
                            <tr className="border-b border-border">
                              <th className="px-3.5 py-2.5 font-semibold">
                                Phương pháp
                              </th>
                              <th className="px-3.5 py-2.5 font-semibold">
                                Nhóm
                              </th>
                              <th className="px-3.5 py-2.5 text-right font-semibold">
                                Sai số tuyệt đối bình quân
                              </th>
                              <th className="px-3.5 py-2.5 text-right font-semibold">
                                Tỷ lệ sai lệch đa cửa sổ
                              </th>
                              <th className="px-3.5 py-2.5 text-right font-semibold">
                                Độ lệch giữa các kỳ
                              </th>
                              <th className="px-3.5 py-2.5 text-right font-semibold">
                                Cải thiện so với mức ngày gần nhất
                              </th>
                              <th className="px-3.5 py-2.5 text-right font-semibold">
                                Sai lệch kiểm tra cuối kỳ
                              </th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-border bg-surface">
                            {activeBacktest.aggregated_candidates.map((cand) => {
                              const testMatch = finalTest.candidates.find(
                                (tc) => tc.model_type === cand.model_type,
                              );
                              const isOfficial =
                                cand.model_type ===
                                alignedEvaluation.champion_model_type;
                              return (
                                <tr
                                  key={cand.model_type}
                                  className={cn(
                                    isOfficial && "bg-primary/[0.04]",
                                  )}
                                >
                                  <td className="px-3.5 py-2.5 font-medium text-on-surface">
                                    <div className="flex flex-wrap items-center gap-1.5">
                                      <span>
                                        {mapForecastMethodLabelVi(
                                          cand.model_type,
                                        )}
                                      </span>
                                      {isOfficial && (
                                        <Badge variant="success">
                                          {getCandidateRoleLabelPlainVi(
                                            testMatch,
                                          )}
                                        </Badge>
                                      )}
                                    </div>
                                  </td>
                                  <td className="px-3.5 py-2.5 text-text-secondary">
                                    {mapForecastFamilyLabelVi(
                                      cand.model_family,
                                      cand.model_type,
                                    )}
                                  </td>
                                  <td className="px-3.5 py-2.5 text-right whitespace-nowrap tabular-nums text-on-surface">
                                    {formatForecastValueVi(
                                      cand.mean_mae,
                                      targetMetric,
                                      currency,
                                    )}
                                  </td>
                                  <td className="px-3.5 py-2.5 text-right font-semibold tabular-nums text-on-surface">
                                    {formatWapePercent(cand.mean_wape)}
                                  </td>
                                  <td className="px-3.5 py-2.5 text-right tabular-nums text-text-muted">
                                    ±{formatWapePercent(cand.std_wape)}
                                  </td>
                                  <td
                                    className={cn(
                                      "px-3.5 py-2.5 text-right tabular-nums",
                                      (cand.improvement_vs_naive_pct ?? 0) > 0
                                        ? "text-secondary font-medium"
                                        : (cand.improvement_vs_naive_pct ?? 0) <
                                            0
                                          ? "text-danger-text"
                                          : "text-text-muted",
                                    )}
                                  >
                                    {cand.model_type === "naive"
                                      ? "Mốc gốc"
                                      : formatSignedImprovementPct(
                                          cand.improvement_vs_naive_pct,
                                        )}
                                  </td>
                                  <td className="px-3.5 py-2.5 text-right tabular-nums text-on-surface">
                                    {formatWapePercent(testMatch?.wape)}
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </div>
                )}

                <p className="text-[11px] text-text-muted">
                  Ngưỡng lịch sử tối thiểu: 7 ngày cần tối thiểu{" "}
                  {formatNumberVi(capabilities?.minimum_days_h7 ?? 93)} ngày ·
                  14 ngày cần tối thiểu{" "}
                  {formatNumberVi(capabilities?.minimum_days_h14 ?? 125)} ngày ·
                  30 ngày cần tối thiểu{" "}
                  {formatNumberVi(capabilities?.minimum_days_h30 ?? 231)} ngày
                  liên tục kể từ ngày phát sinh đầu tiên.
                </p>

                {alignedEvaluation && activeBacktest && (
                  <>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
                      <div className="rounded-lg border border-border bg-neutral/50 p-3">
                        <div className="text-[11px] text-text-muted">
                          Chế độ kiểm chứng đang xem
                        </div>
                        <div className="mt-1 text-sm font-semibold text-on-surface">
                          {backtestStrategy === "expanding"
                            ? "Tích lũy mở rộng dần"
                            : `Trượt độ rộng cố định (${activeBacktest.rolling_window_origins ?? 0} điểm gốc)`}
                        </div>
                      </div>
                      <div className="rounded-lg border border-border bg-neutral/50 p-3">
                        <div className="text-[11px] text-text-muted">
                          Quy mô điểm gốc &amp; ô giao nhau
                        </div>
                        <div className="mt-1 text-sm font-semibold text-on-surface tabular-nums">
                          {formatNumberVi(
                            activeBacktest.total_evaluated_origins,
                          )}{" "}
                          gốc ·{" "}
                          {formatNumberVi(activeBacktest.total_evaluated_cells)}{" "}
                          ô (
                          {formatNumberVi(
                            activeBacktest.total_overlapping_cells,
                          )}{" "}
                          ô giao ngày)
                        </div>
                      </div>
                      <div className="rounded-lg border border-border bg-neutral/50 p-3">
                        <div className="text-[11px] text-text-muted">
                          Tập kiểm tra độc lập cuối kỳ
                        </div>
                        <div className="mt-1 text-sm font-semibold text-on-surface tabular-nums">
                          {finalTest.windowInfo
                            ? `${formatDateVi(finalTest.windowInfo.test_target_start)} – ${formatDateVi(finalTest.windowInfo.test_target_end)}`
                            : "—"}
                        </div>
                      </div>
                      <div className="rounded-lg border border-border bg-neutral/50 p-3">
                        <div className="text-[11px] text-text-muted">
                          Độ phủ khoảng dự kiến trên tập độc lập
                        </div>
                        <div className="mt-1 text-sm font-semibold text-on-surface tabular-nums">
                          {formatCoveragePercent(
                            finalTest.windowInfo?.empirical_coverage_overall,
                          )}{" "}
                          (mục tiêu{" "}
                          {formatCoveragePercent(
                            finalTest.windowInfo?.nominal_coverage,
                          )}
                          )
                        </div>
                      </div>
                    </div>

                    {/* Per-Fold Breakdown Table */}
                    <div className="space-y-2">
                      <h4 className="text-xs font-semibold text-on-surface">
                        Chi tiết từng cửa sổ kiểm chứng thời gian
                      </h4>
                      <div className="overflow-x-auto rounded-xl border border-border">
                        <table className="w-full min-w-[680px] border-collapse text-left text-xs">
                          <thead className="bg-neutral text-text-secondary">
                            <tr className="border-b border-border">
                              <th className="px-3.5 py-2.5 font-semibold">
                                Cửa sổ
                              </th>
                              <th className="px-3.5 py-2.5 font-semibold">
                                Giai đoạn huấn luyện
                              </th>
                              <th className="px-3.5 py-2.5 text-right font-semibold">
                                Cách ly
                              </th>
                              <th className="px-3.5 py-2.5 font-semibold">
                                Ngày mục tiêu đối chiếu
                              </th>
                              <th className="px-3.5 py-2.5 text-right font-semibold">
                                Điểm gốc / Ô giao ngày
                              </th>
                              <th className="px-3.5 py-2.5 text-right font-semibold">
                                Sai lệch phương án chính thức
                              </th>
                              <th className="px-3.5 py-2.5 text-right font-semibold">
                                Sai lệch đối chứng tốt nhất
                              </th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-border bg-surface">
                            {activeBacktest.folds.map((fold) => {
                              const champFold = fold.candidates.find(
                                (c) =>
                                  c.model_type ===
                                  alignedEvaluation.champion_model_type,
                              );
                              const bestBlFold = fold.candidates
                                .filter((c) => c.model_family === "baseline")
                                .reduce((best, cur) =>
                                  (cur.wape ?? Infinity) <
                                  (best.wape ?? Infinity)
                                    ? cur
                                    : best,
                                );
                              return (
                                <tr key={fold.fold_index}>
                                  <td className="px-3.5 py-2.5 font-medium text-on-surface">
                                    Kỳ kiểm chứng #{fold.fold_index}
                                  </td>
                                  <td className="px-3.5 py-2.5 tabular-nums text-text-secondary">
                                    {formatDateVi(fold.train_origin_start)} –{" "}
                                    {formatDateVi(fold.train_origin_end)} (
                                    {formatNumberVi(fold.train_origins)} gốc)
                                  </td>
                                  <td className="px-3.5 py-2.5 text-right tabular-nums text-text-muted">
                                    {fold.embargo_days} ngày
                                  </td>
                                  <td className="px-3.5 py-2.5 tabular-nums text-text-secondary">
                                    {formatDateVi(fold.eval_target_start)} –{" "}
                                    {formatDateVi(fold.eval_target_end)}
                                  </td>
                                  <td className="px-3.5 py-2.5 text-right tabular-nums text-text-muted">
                                    {fold.origin_count} gốc /{" "}
                                    {fold.overlapping_target_cells} ô giao
                                  </td>
                                  <td className="px-3.5 py-2.5 text-right font-semibold tabular-nums text-on-surface">
                                    {formatWapePercent(champFold?.wape)}
                                  </td>
                                  <td className="px-3.5 py-2.5 text-right tabular-nums text-text-secondary">
                                    {formatWapePercent(bestBlFold?.wape)} (
                                    {mapForecastMethodLabelVi(
                                      bestBlFold?.model_type,
                                    )}
                                    )
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    </div>

                    {/* Per-Horizon Step Metrics & Empirical Coverage */}
                    <div className="space-y-2">
                      <h4 className="text-xs font-semibold text-on-surface">
                        Sai số và độ phủ theo từng bước dự báo (+1 đến +
                        {alignedForecast.horizon} ngày)
                      </h4>
                      <div className="max-h-96 overflow-auto rounded-xl border border-border">
                        <table className="w-full min-w-[600px] border-collapse text-left text-xs">
                          <thead className="sticky top-0 z-10 bg-neutral text-text-secondary">
                            <tr className="border-b border-border">
                              <th className="px-3.5 py-2.5 font-semibold">
                                Bước dự báo
                              </th>
                              <th className="px-3.5 py-2.5 text-right font-semibold">
                                Sai số tuyệt đối bình quân
                              </th>
                              <th className="px-3.5 py-2.5 text-right font-semibold">
                                Sai số bình phương trung bình gốc
                              </th>
                              <th className="px-3.5 py-2.5 text-right font-semibold">
                                Tỷ lệ sai lệch trọng số
                              </th>
                              <th className="px-3.5 py-2.5 text-right font-semibold">
                                Độ phủ thực nghiệm
                              </th>
                              <th className="px-3.5 py-2.5 text-right font-semibold">
                                Bán kính khoảng tham khảo
                              </th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-border bg-surface">
                            {finalTest.stepMetrics.map((sm) => {
                              const cov = alignedEvaluation.step_coverage.find(
                                (sc) => sc.step === sm.step,
                              );
                              return (
                                <tr key={sm.step}>
                                  <td className="px-3.5 py-2 font-medium text-on-surface">
                                    Ngày +{sm.step}
                                  </td>
                                  <td className="px-3.5 py-2 text-right whitespace-nowrap tabular-nums text-on-surface">
                                    {formatForecastValueVi(
                                      sm.mae,
                                      targetMetric,
                                      currency,
                                    )}
                                  </td>
                                  <td className="px-3.5 py-2 text-right whitespace-nowrap tabular-nums text-text-secondary">
                                    {formatForecastValueVi(
                                      sm.rmse,
                                      targetMetric,
                                      currency,
                                    )}
                                  </td>
                                  <td className="px-3.5 py-2 text-right font-semibold tabular-nums text-on-surface">
                                    {formatWapePercent(sm.wape)}
                                  </td>
                                  <td className="px-3.5 py-2 text-right tabular-nums text-text-secondary">
                                    {cov
                                      ? `${formatCoveragePercent(cov.empirical_coverage)} (${cov.covered_count}/${cov.sample_count})`
                                      : "—"}
                                  </td>
                                  <td className="px-3.5 py-2 text-right whitespace-nowrap tabular-nums text-text-muted">
                                    {cov?.half_width !== null &&
                                    cov?.half_width !== undefined
                                      ? `±${formatForecastValueVi(cov.half_width, targetMetric, currency)}`
                                      : "—"}
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </>
                )}

                {covariateAvailability.length > 0 && (
                  <div className="space-y-2 border-t border-border pt-3">
                    <h4 className="text-xs font-semibold text-on-surface">
                      Tính sẵn có của nhóm biến đầu vào ở kỳ hạn{" "}
                      {alignedForecast.horizon} ngày
                    </h4>
                    <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
                      {covariateAvailability.map((cov) => (
                        <div
                          key={cov.covariate_group}
                          className="rounded-lg border border-border bg-neutral/40 p-3"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-on-surface">
                              {sanitizeBusinessNote(cov.label_vi)}
                            </span>
                            <Badge
                              variant={
                                cov.available_for_horizon
                                  ? "success"
                                  : "neutral"
                              }
                            >
                              {cov.available_for_horizon
                                ? mapAvailabilityBasisLabelVi(
                                    cov.availability_basis,
                                  )
                                : "Chưa tích hợp"}
                            </Badge>
                          </div>
                          <p className="mt-1 text-[11px] leading-relaxed text-text-muted">
                            {sanitizeBusinessNote(cov.note_vi)}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="space-y-2 border-t border-border pt-3">
                  <p className="leading-relaxed">
                    <strong>Căn cứ đặc trưng không rò rỉ tương lai:</strong>{" "}
                    Toàn bộ {alignedEvaluation?.causal_features.length ?? 14}{" "}
                    biến đầu vào chỉ đọc dữ liệu quan sát tính đến hết ngày chốt{" "}
                    <span className="font-medium text-on-surface tabular-nums">
                      {alignedForecast.cutoff_date
                        ? formatDateVi(alignedForecast.cutoff_date)
                        : "—"}
                    </span>
                    ; chuẩn hóa thang đo và cây quyết định được khớp riêng trong
                    từng cửa sổ huấn luyện.
                  </p>
                  <ul className="list-disc space-y-1 pl-4">
                    <li>
                      Kết quả dự báo phục vụ lập kế hoạch tham khảo ngắn và
                      trung hạn, không thay thế quyết định đặt hàng thực tế tại
                      quầy.
                    </li>
                    {sanitizedLimitations.map((lim, idx) => (
                      <li key={idx}>{lim}</li>
                    ))}
                  </ul>
                </div>
              </div>
            </details>
          </>
        )}
        </>
      )}
    </div>
  );
}
