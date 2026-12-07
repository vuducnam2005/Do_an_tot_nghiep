"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Database,
  GitBranch,
  History,
  Lock,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldCheck,
  Sliders,
} from "lucide-react";
import { API_STATUS_REFRESH_EVENT } from "@/components/layout/api-status-badge";
import { LakehouseLifecyclePanel } from "@/components/lakehouse/lakehouse-lifecycle-panel";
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
  activateLakehouseSnapshot,
  applyRetentionPlan,
  fetchGovernanceEvents,
  fetchLakehouseCatalog,
  fetchLakehouseLineage,
  fetchLakehouseSnapshots,
  fetchRetentionPlan,
  fetchSnapshotAsOf,
  updateRetentionPolicy,
} from "@/lib/api/client";
import {
  formatCurrencyVnd,
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import {
  containsTechnicalTerms,
  formatUserFacingError,
  mapFieldNameToLabel,
  sanitizeBusinessNote,
} from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import {
  CATALOG_LAYER_FILTER_OPTIONS,
  type ApplyRetentionResponse,
  type CatalogDatasetItem,
  type CatalogLayerFilterKey,
  type GovernanceEventItem,
  getForecastAlignmentDisplay,
  getGovernanceEventLabel,
  getProtectionReasonLabel,
  getSchemaCompatibilityDisplay,
  type LakehouseCatalogResponse,
  type LakehouseLineageResponse,
  mapLayerFilterToCode,
  type RetentionPlanResponse,
  type SnapshotAsOfResponse,
  type SnapshotsListResponse,
} from "@/types/lakehouse";

export type LakehouseTabKey =
  | "catalog"
  | "flow"
  | "snapshots"
  | "retention"
  | "lifecycle";

export interface LakehouseViewProps {
  canViewLakehouse?: boolean;
  canManageLakehouse?: boolean;
  canViewAnalytics?: boolean;
  embedded?: boolean;
}

const TAB_ITEMS: readonly {
  key: LakehouseTabKey;
  label: string;
  icon: typeof BookOpen;
}[] = [
  { key: "catalog", label: "Danh mục & từ điển", icon: BookOpen },
  { key: "flow", label: "Dòng chảy nguồn gốc", icon: GitBranch },
  { key: "snapshots", label: "Phiên chụp & đối chiếu", icon: History },
  { key: "retention", label: "Bảo lưu & kiểm toán", icon: ShieldCheck },
  { key: "lifecycle", label: "Vòng đời & nâng cấp", icon: Sliders },
] as const;

function parseTabParam(raw: string | null): LakehouseTabKey {
  if (raw === "flow") {
    return "flow";
  }
  if (raw === "snapshots") {
    return "snapshots";
  }
  if (raw === "retention") {
    return "retention";
  }
  if (raw === "lifecycle") {
    return "lifecycle";
  }
  return "catalog";
}

function cleanDisplayReason(text: string): string {
  return containsTechnicalTerms(text) ? sanitizeBusinessNote(text) : text;
}

function LakehouseLoadingSkeleton() {
  return (
    <div className="space-y-6" aria-label="Đang tải dữ liệu kho lưu trữ và từ điển">
      <Skeleton className="h-24 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
      </div>
      <Skeleton className="h-12 w-full rounded-xl" />
      <Skeleton className="h-[420px] w-full rounded-xl" />
    </div>
  );
}

export function LakehouseView({
  canViewLakehouse = true,
  canManageLakehouse = false,
  canViewAnalytics = true,
  embedded = false,
}: LakehouseViewProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const activeTab = parseTabParam(searchParams.get("tab"));

  const [initialStatus, setInitialStatus] = useState<
    "loading" | "ready" | "error"
  >("loading");
  const [errorMessage, setErrorMessage] = useState("");
  const [isRefreshing, setIsRefreshing] = useState(false);

  const [catalogData, setCatalogData] =
    useState<LakehouseCatalogResponse | null>(null);
  const [snapshotsData, setSnapshotsData] =
    useState<SnapshotsListResponse | null>(null);
  const [lineageData, setLineageData] =
    useState<LakehouseLineageResponse | null>(null);
  const [retentionData, setRetentionData] =
    useState<RetentionPlanResponse | null>(null);
  const [eventsData, setEventsData] = useState<GovernanceEventItem[]>([]);

  // Catalog search & filter state
  const [searchInput, setSearchInput] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");
  const [layerFilter, setLayerFilter] = useState<CatalogLayerFilterKey>("ALL");
  const [isCatalogFiltering, setIsCatalogFiltering] = useState(false);
  const [expandedDatasetIds, setExpandedDatasetIds] = useState<Set<string>>(
    () => new Set(["daily_revenue"]),
  );

  // Lineage snapshot selector state
  const [selectedLineageRef, setSelectedLineageRef] = useState<string>("");
  const [isLineageLoading, setIsLineageLoading] = useState(false);

  const filterStateRef = useRef<{
    appliedQuery: string;
    layerFilter: CatalogLayerFilterKey;
    selectedLineageRef: string;
  }>({
    appliedQuery: "",
    layerFilter: "ALL",
    selectedLineageRef: "",
  });

  // Snapshot As-Of state
  const [asOfTargetRef, setAsOfTargetRef] = useState<string>("");
  const [asOfCompareRef, setAsOfCompareRef] = useState<string>("");
  const [asOfStartDate, setAsOfStartDate] = useState<string>("");
  const [asOfEndDate, setAsOfEndDate] = useState<string>("");
  const [asOfData, setAsOfData] = useState<SnapshotAsOfResponse | null>(null);
  const [asOfStatus, setAsOfStatus] = useState<
    "idle" | "loading" | "ready" | "error"
  >("idle");
  const [asOfError, setAsOfError] = useState<string>("");

  // Activate / Rollback modal-inline state
  const [activatingSnapshotRef, setActivatingSnapshotRef] =
    useState<string>("");
  const [activateReason, setActivateReason] = useState<string>("");
  const [isActivating, setIsActivating] = useState(false);
  const [actionFeedback, setActionFeedback] = useState<{
    tone: "success" | "warning" | "danger";
    message: string;
  } | null>(null);

  // Retention policy & cleanup state
  const [minVersionsInput, setMinVersionsInput] = useState<string>("3");
  const [minDaysInput, setMinDaysInput] = useState<string>("30");
  const [policyNotesInput, setPolicyNotesInput] = useState<string>("");
  const [isSavingPolicy, setIsSavingPolicy] = useState(false);
  const [retentionReason, setRetentionReason] = useState<string>(
    "Kiểm tra định kỳ các phiên chụp phân tích hết thời hạn lưu giữ",
  );
  const [isApplyingRetention, setIsApplyingRetention] = useState(false);
  const [lastRetentionRun, setLastRetentionRun] =
    useState<ApplyRetentionResponse | null>(null);

  const handleTabChange = useCallback(
    (nextTab: LakehouseTabKey) => {
      const params = new URLSearchParams(searchParams.toString());
      if (nextTab === "catalog") {
        params.delete("tab");
      } else {
        params.set("tab", nextTab);
      }
      if (embedded) {
        params.set("section", "lakehouse");
        router.replace(`/ops?${params.toString()}`, { scroll: false });
        return;
      }
      const qs = params.toString();
      router.replace(`/lakehouse${qs ? `?${qs}` : ""}`, { scroll: false });
    },
    [embedded, router, searchParams],
  );

  const loadWorkspace = useCallback(
    async (options?: {
      silent?: boolean;
      queryOverride?: string;
      layerOverride?: CatalogLayerFilterKey;
      lineageRefOverride?: string;
      signal?: AbortSignal;
    }) => {
      if (!canViewLakehouse) {
        return;
      }
      if (options?.silent) {
        setIsRefreshing(true);
      } else {
        setInitialStatus("loading");
      }
      setErrorMessage("");

      const qVal =
        options?.queryOverride ?? filterStateRef.current.appliedQuery;
      const lKey = options?.layerOverride ?? filterStateRef.current.layerFilter;
      const linRef =
        options?.lineageRefOverride ??
        filterStateRef.current.selectedLineageRef;

      try {
        const [catRes, snapRes, linRes, retRes, govRes] = await Promise.all([
          fetchLakehouseCatalog(
            {
              q: qVal || undefined,
              layer: mapLayerFilterToCode(lKey),
            },
            options?.signal,
          ),
          fetchLakehouseSnapshots(options?.signal),
          fetchLakehouseLineage(linRef || undefined, options?.signal),
          fetchRetentionPlan(options?.signal),
          fetchGovernanceEvents(25, options?.signal),
        ]);

        setCatalogData(catRes);
        setSnapshotsData(snapRes);
        setLineageData(linRes);
        setRetentionData(retRes);
        setEventsData(govRes);
        setMinVersionsInput(String(retRes.policy.min_retain_versions));
        setMinDaysInput(String(retRes.policy.min_retain_days));
        setPolicyNotesInput(retRes.policy.notes ?? "");
        setInitialStatus("ready");
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setErrorMessage(
          formatUserFacingError(
            error,
            "Không thể tải thông tin kho dữ liệu và phiên chụp lúc này.",
          ),
        );
        setInitialStatus("error");
      } finally {
        setIsRefreshing(false);
      }
    },
    [canViewLakehouse],
  );

  useEffect(() => {
    if (!canViewLakehouse) {
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadWorkspace({ signal: controller.signal });
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [canViewLakehouse, loadWorkspace]);

  const handleCatalogFilterSubmit = async (
    nextQuery: string,
    nextLayer: CatalogLayerFilterKey,
  ) => {
    filterStateRef.current.appliedQuery = nextQuery;
    filterStateRef.current.layerFilter = nextLayer;
    setAppliedQuery(nextQuery);
    setLayerFilter(nextLayer);
    setIsCatalogFiltering(true);
    try {
      const catRes = await fetchLakehouseCatalog({
        q: nextQuery || undefined,
        layer: mapLayerFilterToCode(nextLayer),
      });
      setCatalogData(catRes);
    } catch (error) {
      setActionFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể lọc danh mục dữ liệu. Vui lòng thử lại.",
        ),
      });
    } finally {
      setIsCatalogFiltering(false);
    }
  };

  const handleSelectLineageSnapshot = async (nextRef: string) => {
    filterStateRef.current.selectedLineageRef = nextRef;
    setSelectedLineageRef(nextRef);
    setIsLineageLoading(true);
    try {
      const linRes = await fetchLakehouseLineage(nextRef || undefined);
      setLineageData(linRes);
    } catch (error) {
      setActionFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể tải dòng chảy nguồn gốc của phiên chụp đã chọn.",
        ),
      });
    } finally {
      setIsLineageLoading(false);
    }
  };

  const runAsOfQuery = useCallback(
    async (
      targetRef: string,
      compareRef: string,
      startDateStr: string,
      endDateStr: string,
    ) => {
      if (!canViewAnalytics || !targetRef) {
        return;
      }
      setAsOfTargetRef(targetRef);
      setAsOfCompareRef(compareRef);
      setAsOfStatus("loading");
      setAsOfError("");
      try {
        const res = await fetchSnapshotAsOf(targetRef, {
          compareWith:
            compareRef && compareRef !== targetRef ? compareRef : undefined,
          startDate: startDateStr || undefined,
          endDate: endDateStr || undefined,
          topLimit: 5,
        });
        setAsOfData(res);
        setAsOfStatus("ready");
      } catch (error) {
        setAsOfError(
          formatUserFacingError(
            error,
            "Không thể tra cứu số liệu tại thời điểm phiên chụp này.",
          ),
        );
        setAsOfStatus("error");
      }
    },
    [canViewAnalytics],
  );

  const handleInspectSnapshotAsOf = (snapshotId: string) => {
    const activeId = snapshotsData?.active_snapshot_id ?? "";
    let defaultCompare = "";
    if (activeId && activeId !== snapshotId) {
      defaultCompare = activeId;
    } else if (snapshotsData && snapshotsData.items.length > 1) {
      const other = snapshotsData.items.find(
        (it) => it.snapshot_id !== snapshotId,
      );
      defaultCompare = other?.snapshot_id ?? "";
    }
    setAsOfStartDate("");
    setAsOfEndDate("");
    void runAsOfQuery(snapshotId, defaultCompare, "", "");
  };

  const handleActivateSnapshot = async () => {
    if (!activatingSnapshotRef) {
      return;
    }
    const cleanReason = activateReason.trim();
    if (cleanReason.length < 4) {
      setActionFeedback({
        tone: "danger",
        message: "Vui lòng nhập lý do chuyển đổi tối thiểu 4 ký tự.",
      });
      return;
    }
    setIsActivating(true);
    setActionFeedback(null);
    try {
      const result = await activateLakehouseSnapshot(activatingSnapshotRef, {
        reason: cleanReason,
        expected_active_snapshot_id: snapshotsData?.active_snapshot_id ?? null,
      });
      const alignmentInfo = getForecastAlignmentDisplay(
        result.forecast_alignment_status,
      );
      const actionVerb =
        result.action === "ROLLED_BACK"
          ? "Đã khôi phục về"
          : "Đã kích hoạt";
      setActivatingSnapshotRef("");
      setActivateReason("");
      window.dispatchEvent(new Event(API_STATUS_REFRESH_EVENT));
      await loadWorkspace({ silent: true });
      setActionFeedback({
        tone: alignmentInfo.isStale ? "warning" : "success",
        message: `${actionVerb} phiên bản #${result.active_snapshot.snapshot_version} (${result.active_snapshot.snapshot_id}). ${alignmentInfo.detail}`,
      });
    } catch (error) {
      setActionFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể chuyển đổi phiên chụp. Hệ thống đã giữ nguyên phiên bản đang hoạt động.",
        ),
      });
    } finally {
      setIsActivating(false);
    }
  };

  const handleSaveRetentionPolicy = async () => {
    const minV = Number.parseInt(minVersionsInput, 10);
    const minD = Number.parseInt(minDaysInput, 10);
    if (!Number.isFinite(minV) || minV < 2 || minV > 100) {
      setActionFeedback({
        tone: "danger",
        message: "Số phiên bản giữ tối thiểu phải nằm trong khoảng từ 2 đến 100.",
      });
      return;
    }
    if (!Number.isFinite(minD) || minD < 1 || minD > 3650) {
      setActionFeedback({
        tone: "danger",
        message: "Số ngày lưu giữ tối thiểu phải nằm trong khoảng từ 1 đến 3.650.",
      });
      return;
    }
    setIsSavingPolicy(true);
    setActionFeedback(null);
    try {
      await updateRetentionPolicy({
        min_retain_versions: minV,
        min_retain_days: minD,
        notes: policyNotesInput.trim() || null,
      });
      await loadWorkspace({ silent: true });
      setActionFeedback({
        tone: "success",
        message: `Đã lưu chính sách bảo lưu: giữ tối thiểu ${minV} phiên bản mới nhất và ${minD} ngày lịch sử.`,
      });
    } catch (error) {
      setActionFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể lưu chính sách bảo lưu lúc này.",
        ),
      });
    } finally {
      setIsSavingPolicy(false);
    }
  };

  const handleApplyRetention = async (dryRun: boolean) => {
    const cleanReason = retentionReason.trim();
    if (cleanReason.length < 4) {
      setActionFeedback({
        tone: "danger",
        message: "Vui lòng nhập lý do kiểm tra hoặc thu hồi tối thiểu 4 ký tự.",
      });
      return;
    }
    setIsApplyingRetention(true);
    setActionFeedback(null);
    try {
      const res = await applyRetentionPlan({
        dry_run: dryRun,
        reason: cleanReason,
      });
      await loadWorkspace({ silent: true });
      setLastRetentionRun(res);
      setActionFeedback({
        tone: "success",
        message: dryRun
          ? `Hoàn tất kiểm tra thử: ${res.protected_count} phiên chụp được khóa bảo vệ, ${res.removed_snapshot_ids.length} phiên chụp đủ điều kiện thu hồi; toàn bộ đợt dữ liệu gốc được giữ nguyên.`
          : `Đã thu hồi an toàn ${res.removed_snapshot_ids.length} phiên chụp hết hạn; giữ nguyên ${res.protected_count} phiên chụp được bảo vệ và toàn bộ dữ liệu tiếp nhận gốc.`,
      });
    } catch (error) {
      setActionFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể thực thi kế hoạch bảo lưu lúc này.",
        ),
      });
    } finally {
      setIsApplyingRetention(false);
    }
  };

  const toggleDatasetExpanded = (datasetId: string) => {
    setExpandedDatasetIds((prev) => {
      const next = new Set(prev);
      if (next.has(datasetId)) {
        next.delete(datasetId);
      } else {
        next.add(datasetId);
      }
      return next;
    });
  };

  const datasetTitleMap = useMemo(() => {
    const map = new Map<string, string>();
    for (const item of catalogData?.items ?? []) {
      map.set(item.dataset_id, item.display_name);
    }
    return map;
  }, [catalogData?.items]);

  if (!canViewLakehouse) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center px-6 py-12 text-center">
          <Lock
            className="h-10 w-10 text-text-muted"
            strokeWidth={1.5}
            aria-hidden="true"
          />
          <h2 className="mt-3 text-base font-semibold text-on-surface">
            Không có quyền truy cập kho dữ liệu
          </h2>
          <p className="mt-1 max-w-md text-sm text-text-secondary">
            Tài khoản hiện tại không được cấp quyền tra cứu từ điển dữ liệu và
            phiên chụp phân tích.
          </p>
          <div className="mt-4">
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white hover:bg-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span>Quay lại Tổng quan</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
        </CardContent>
      </Card>
    );
  }

  if (initialStatus === "loading") {
    return <LakehouseLoadingSkeleton />;
  }

  if (initialStatus === "error" || !catalogData || !snapshotsData) {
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
                Không thể tải kho dữ liệu và phiên chụp
              </h2>
              <p className="text-sm leading-relaxed text-danger-text">
                {errorMessage || "Đã xảy ra sự cố kết nối. Vui lòng thử lại."}
              </p>
              <div className="pt-1">
                <Button
                  variant="primary"
                  size="md"
                  onClick={() => {
                    window.dispatchEvent(new Event(API_STATUS_REFRESH_EVENT));
                    void loadWorkspace();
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

  const arch = snapshotsData.architecture;
  const forecastInfo = getForecastAlignmentDisplay(
    arch.forecast_alignment_status,
  );
  const operationalStatusLabel =
    arch.operational_db_status === "READY"
      ? "Đã kết nối"
      : arch.operational_db_status === "UNAVAILABLE"
        ? "Tạm gián đoạn"
        : "Chưa sẵn sàng";

  return (
    <div className="space-y-5">
      {/* Single 1-Line Tab & Action Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-surface px-3 py-2 shadow-[0_1px_2px_rgba(16,42,67,0.04)]">
        <div
          role="tablist"
          aria-label="Phân khu quản trị kho dữ liệu"
          className="flex min-w-0 flex-1 items-center gap-1 overflow-x-auto whitespace-nowrap"
        >
          {TAB_ITEMS.map((tab) => {
            const Icon = tab.icon;
            const isSelected = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={isSelected}
                data-testid={`lakehouse-tab-${tab.key}`}
                onClick={() => handleTabChange(tab.key)}
                className={cn(
                  "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  isSelected
                    ? "bg-primary text-white shadow-xs"
                    : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
                )}
              >
                <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-1.5 whitespace-nowrap">
          <Badge
            variant={arch.operational_db_status === "READY" ? "success" : "warning"}
            title={
              canManageLakehouse
                ? `Không gian dữ liệu: ${arch.source_namespace} · Bộ chỉ số v${arch.metric_registry_version}`
                : undefined
            }
            className="hidden sm:inline-flex"
          >
            Sổ giao dịch: {operationalStatusLabel}
          </Badge>
          <Link
            href="/data-quality"
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-on-surface hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <ShieldCheck className="h-3.5 w-3.5 text-secondary" aria-hidden="true" />
            <span>Chất lượng dữ liệu</span>
          </Link>
          <Button
            variant="outline"
            size="sm"
            disabled={isRefreshing}
            onClick={() => {
              window.dispatchEvent(new Event(API_STATUS_REFRESH_EVENT));
              void loadWorkspace({ silent: true });
            }}
            className="h-8 px-2.5 text-xs"
          >
            <RefreshCw
              className={cn("h-3.5 w-3.5", isRefreshing && "animate-spin")}
              aria-hidden="true"
            />
            <span>Làm mới</span>
          </Button>
        </div>
      </div>

      {/* Stale Forecast Guard Warning Banner */}
      {forecastInfo.isStale ? (
        <Card
          className="border-warning-border bg-warning-bg/70"
          role="status"
          data-testid="stale-forecast-banner"
        >
          <CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-3">
              <AlertTriangle
                className="mt-0.5 h-5 w-5 shrink-0 text-warning-text"
                aria-hidden="true"
              />
              <div className="space-y-0.5 text-xs text-warning-text">
                <p className="font-semibold">
                  Cảnh báo lệch phiên bản giữa dữ liệu phân tích và dự báo doanh thu
                </p>
                <p>{forecastInfo.detail}</p>
              </div>
            </div>
            <Link
              href="/forecasting"
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-warning-border bg-surface px-3 py-1.5 text-xs font-semibold text-warning-text hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span>Kiểm tra trang Dự báo</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </CardContent>
        </Card>
      ) : null}

      {/* Feedback Banner */}
      {actionFeedback ? (
        <Card
          role="status"
          data-testid="lakehouse-action-feedback"
          className={cn(
            actionFeedback.tone === "success" &&
              "border-success-border bg-success-bg/70",
            actionFeedback.tone === "warning" &&
              "border-warning-border bg-warning-bg/70",
            actionFeedback.tone === "danger" &&
              "border-danger-border bg-danger-bg/70",
          )}
        >
          <CardContent className="flex items-start justify-between gap-3 p-4 text-xs">
            <p
              className={cn(
                "font-medium leading-relaxed",
                actionFeedback.tone === "success" && "text-success-text",
                actionFeedback.tone === "warning" && "text-warning-text",
                actionFeedback.tone === "danger" && "text-danger-text",
              )}
            >
              {actionFeedback.message}
            </p>
            <button
              type="button"
              onClick={() => setActionFeedback(null)}
              className="shrink-0 rounded px-2 py-0.5 font-medium text-text-secondary hover:bg-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              Đóng
            </button>
          </CardContent>
        </Card>
      ) : null}

      {/* 4 Summary Cards */}
      <section aria-label="Chỉ số tổng quan kho dữ liệu">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Card>
            <CardContent className="p-4">
              <div className="flex items-center justify-between">
                <p className="text-xs font-medium text-text-secondary">
                  Tập dữ liệu trong từ điển
                </p>
                <BookOpen className="h-4 w-4 text-primary" aria-hidden="true" />
              </div>
              <p className="mt-2 text-2xl font-bold text-on-surface tabular-nums">
                {formatNumberVi(catalogData.total_datasets)}
              </p>
              <p className="mt-1 text-xs text-text-muted">
                Đang hiển thị {formatNumberVi(catalogData.matched_datasets)} tập
                dữ liệu theo bộ lọc
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="p-4">
              <div className="flex items-center justify-between">
                <p className="text-xs font-medium text-text-secondary">
                  Phiên chụp đang hoạt động
                </p>
                <History className="h-4 w-4 text-secondary" aria-hidden="true" />
              </div>
              <p
                className="mt-2 text-2xl font-bold text-on-surface tabular-nums"
                data-testid="active-snapshot-version"
              >
                {arch.active_snapshot_version
                  ? `Phiên bản #${formatNumberVi(arch.active_snapshot_version)}`
                  : "Chưa xuất bản"}
              </p>
              <p className="mt-1 truncate text-xs text-text-muted tabular-nums">
                {arch.active_published_at
                  ? `Xuất bản ${formatDateTimeVi(arch.active_published_at)}`
                  : "Chưa có phiên chụp phân tích"}
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="p-4">
              <div className="flex items-center justify-between">
                <p className="text-xs font-medium text-text-secondary">
                  Đợt tiếp nhận gốc & phiên chụp
                </p>
                <Database className="h-4 w-4 text-primary" aria-hidden="true" />
              </div>
              <p className="mt-2 text-2xl font-bold text-on-surface tabular-nums">
                {formatNumberVi(arch.bronze_batch_count)} đợt gốc
              </p>
              <p className="mt-1 text-xs text-text-muted tabular-nums">
                {formatNumberVi(arch.gold_snapshot_count)} phiên chụp lịch sử có
                thể đối chiếu
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="p-4">
              <div className="flex items-center justify-between">
                <p className="text-xs font-medium text-text-secondary">
                  Đồng bộ với dự báo doanh thu
                </p>
                <CheckCircle2
                  className="h-4 w-4 text-secondary"
                  aria-hidden="true"
                />
              </div>
              <div className="mt-2">
                <Badge variant={forecastInfo.variant}>{forecastInfo.label}</Badge>
              </div>
              <p className="mt-2 line-clamp-2 text-xs text-text-muted">
                {forecastInfo.detail}
              </p>
            </CardContent>
          </Card>
        </div>
      </section>

      {/* TAB 1: CATALOG & DATA DICTIONARY */}
      {activeTab === "catalog" ? (
        <section className="space-y-4" aria-label="Danh mục tập dữ liệu và từ điển trường">
          <Card>
            <CardContent className="p-4">
              <form
                onSubmit={(ev) => {
                  ev.preventDefault();
                  void handleCatalogFilterSubmit(searchInput, layerFilter);
                }}
                className="grid grid-cols-1 gap-3 md:grid-cols-12"
              >
                <div className="relative md:col-span-6">
                  <Search
                    className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-text-muted"
                    aria-hidden="true"
                  />
                  <input
                    type="search"
                    value={searchInput}
                    onChange={(ev) => setSearchInput(ev.target.value)}
                    aria-label="Tìm kiếm tập dữ liệu hoặc trường thông tin"
                    placeholder="Tìm theo tên bảng, tên trường, mô tả hoặc chỉ số..."
                    className="h-10 w-full rounded-lg border border-border bg-surface pr-3 pl-9 text-sm text-on-surface placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>

                <div className="md:col-span-4">
                  <select
                    aria-label="Lọc theo tầng dữ liệu"
                    value={layerFilter}
                    onChange={(ev) => {
                      const nextL = ev.target.value as CatalogLayerFilterKey;
                      void handleCatalogFilterSubmit(searchInput, nextL);
                    }}
                    className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    {CATALOG_LAYER_FILTER_OPTIONS.map((opt) => (
                      <option key={opt.key} value={opt.key}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex items-center gap-2 md:col-span-2">
                  <Button
                    type="submit"
                    variant="primary"
                    size="md"
                    disabled={isCatalogFiltering}
                    className="flex-1"
                  >
                    <span>Tìm kiếm</span>
                  </Button>
                  {appliedQuery || layerFilter !== "ALL" ? (
                    <Button
                      type="button"
                      variant="outline"
                      size="md"
                      onClick={() => {
                        setSearchInput("");
                        void handleCatalogFilterSubmit("", "ALL");
                      }}
                    >
                      <span>Đặt lại</span>
                    </Button>
                  ) : null}
                </div>
              </form>
            </CardContent>
          </Card>

          {catalogData.items.length === 0 ? (
            <Card>
              <CardContent className="px-6 py-10 text-center text-sm text-text-secondary">
                Không tìm thấy tập dữ liệu hoặc trường thông tin nào khớp với từ
                khóa đã nhập.
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-4">
              {catalogData.items.map((item: CatalogDatasetItem) => {
                const isExpanded = expandedDatasetIds.has(item.dataset_id);
                const compatDisplay = getSchemaCompatibilityDisplay(
                  item.schema_compatibility,
                );
                return (
                  <Card
                    key={item.dataset_id}
                    data-testid={`catalog-dataset-${item.dataset_id}`}
                  >
                    <CardHeader className="pb-3">
                      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
                        <div className="min-w-0 space-y-1.5">
                          <div className="flex flex-wrap items-center gap-2">
                            <Badge variant="default">{item.layer_label}</Badge>
                            <Badge variant={compatDisplay.variant}>
                              {compatDisplay.label}
                            </Badge>
                            {item.checksum_verified ? (
                              <Badge variant="success">
                                Đã xác thực toàn vẹn
                              </Badge>
                            ) : null}
                            {item.snapshot_version ? (
                              <Badge variant="neutral">
                                Phiên bản #{formatNumberVi(item.snapshot_version)}
                              </Badge>
                            ) : null}
                          </div>
                          <CardTitle className="text-base font-semibold text-on-surface">
                            {item.display_name}
                          </CardTitle>
                          <CardDescription className="text-xs leading-relaxed text-text-secondary">
                            {item.business_description}
                          </CardDescription>
                        </div>

                        <div className="flex shrink-0 flex-wrap items-center gap-2">
                          <span className="rounded-lg border border-border bg-neutral/60 px-2.5 py-1 text-xs font-medium text-on-surface tabular-nums">
                            {item.row_count !== null
                              ? `${formatNumberVi(item.row_count)} dòng`
                              : "Theo giao dịch thực tế"}
                          </span>
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            aria-expanded={isExpanded}
                            data-testid={`toggle-columns-${item.dataset_id}`}
                            onClick={() =>
                              toggleDatasetExpanded(item.dataset_id)
                            }
                          >
                            <span>
                              {isExpanded
                                ? "Thu gọn từ điển"
                                : `Xem từ điển trường (${formatNumberVi(item.columns.length)})`}
                            </span>
                            {isExpanded ? (
                              <ChevronUp
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                            ) : (
                              <ChevronDown
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                            )}
                          </Button>
                        </div>
                      </div>
                    </CardHeader>

                    <CardContent className="space-y-3 pt-0">
                      <div className="grid grid-cols-1 gap-2 rounded-lg border border-border bg-neutral/50 p-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
                        <div>
                          <span className="text-text-muted">Độ mịn bản ghi: </span>
                          <span className="font-medium text-on-surface">
                            {item.grain_description}
                          </span>
                        </div>
                        <div>
                          <span className="text-text-muted">Nhịp cập nhật: </span>
                          <span className="font-medium text-on-surface">
                            {item.update_cadence_label}
                          </span>
                        </div>
                        <div>
                          <span className="text-text-muted">Cập nhật gần nhất: </span>
                          <span className="font-medium text-on-surface tabular-nums">
                            {item.updated_at
                              ? formatDateTimeVi(item.updated_at)
                              : "Trực tiếp"}
                          </span>
                        </div>
                      </div>

                      {item.linked_metrics.length > 0 ? (
                        <div className="flex flex-wrap items-center gap-1.5 text-xs">
                          <span className="font-medium text-text-secondary">
                            Chỉ số chuẩn liên kết:
                          </span>
                          {item.linked_metrics.map((metric) => (
                            <Badge
                              key={metric.metric_id}
                              variant="default"
                              title={`Phiên bản định nghĩa v${metric.version}`}
                            >
                              {metric.display_name} ({metric.unit})
                            </Badge>
                          ))}
                        </div>
                      ) : null}

                      {(item.upstream_ids.length > 0 ||
                        item.downstream_ids.length > 0) ? (
                        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-text-secondary">
                          {item.upstream_ids.length > 0 ? (
                            <span>
                              Đầu vào từ:{" "}
                              <strong className="font-medium text-on-surface">
                                {item.upstream_ids
                                  .map(
                                    (id) => datasetTitleMap.get(id) ?? "Nguồn trước",
                                  )
                                  .join(", ")}
                              </strong>
                            </span>
                          ) : null}
                          {item.downstream_ids.length > 0 ? (
                            <span>
                              Cung cấp cho:{" "}
                              <strong className="font-medium text-on-surface">
                                {item.downstream_ids
                                  .map(
                                    (id) => datasetTitleMap.get(id) ?? "Tập kế tiếp",
                                  )
                                  .join(", ")}
                              </strong>
                            </span>
                          ) : null}
                        </div>
                      ) : null}

                      {item.missing_columns.length > 0 ? (
                        <div className="rounded-lg border border-danger-border bg-danger-bg/60 p-2.5 text-xs text-danger-text">
                          Phát hiện thiếu trường trong tệp hiện hành:{" "}
                          {item.missing_columns
                            .map((col) => mapFieldNameToLabel(col))
                            .join(", ")}
                        </div>
                      ) : null}

                      {isExpanded ? (
                        <div className="overflow-x-auto rounded-lg border border-border">
                          <table className="w-full min-w-[640px] border-collapse text-left text-xs">
                            <thead className="bg-neutral text-text-secondary">
                              <tr className="border-b border-border">
                                <th className="px-3 py-2.5 font-semibold">
                                  Tên trường thông tin
                                </th>
                                <th className="px-3 py-2.5 font-semibold">
                                  Kiểu dữ liệu
                                </th>
                                <th className="px-3 py-2.5 font-semibold">
                                  Ràng buộc
                                </th>
                                <th className="px-3 py-2.5 font-semibold">
                                  Hiện diện
                                </th>
                                <th className="px-3 py-2.5 font-semibold">
                                  Ý nghĩa & quy tắc chuẩn hóa
                                </th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-border bg-surface">
                              {item.columns.map((col) => (
                                <tr key={col.column_name}>
                                  <td className="px-3 py-2.5 font-semibold text-on-surface">
                                    {col.display_name}
                                  </td>
                                  <td className="px-3 py-2.5 text-text-secondary">
                                    {col.friendly_type}
                                  </td>
                                  <td className="px-3 py-2.5">
                                    <Badge
                                      variant={
                                        col.nullable ? "neutral" : "default"
                                      }
                                    >
                                      {col.nullable
                                        ? "Cho phép trống"
                                        : "Bắt buộc"}
                                    </Badge>
                                  </td>
                                  <td className="px-3 py-2.5">
                                    <Badge
                                      variant={
                                        col.present_in_snapshot
                                          ? "success"
                                          : "warning"
                                      }
                                    >
                                      {col.present_in_snapshot
                                        ? "Đầy đủ"
                                        : "Chưa xuất hiện"}
                                    </Badge>
                                  </td>
                                  <td className="px-3 py-2.5 leading-relaxed text-text-secondary">
                                    <p className="text-on-surface">
                                      {col.description}
                                    </p>
                                    <p className="mt-0.5 text-[11px] text-text-muted">
                                      Quy tắc: {col.transformation_rule}
                                    </p>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      ) : null}
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}
        </section>
      ) : null}

      {/* TAB 2: TWO-WAY LINEAGE FLOW */}
      {activeTab === "flow" ? (
        <section className="space-y-4" aria-label="Dòng chảy nguồn gốc dữ liệu">
          <Card>
            <CardHeader className="flex flex-col gap-3 pb-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <CardTitle>Truy vết dòng chảy dữ liệu hai chiều</CardTitle>
                <CardDescription>
                  Liên kết xuyên suốt từ sổ đơn hàng và tệp gốc tới các bảng tổng
                  hợp báo cáo và dự báo doanh thu
                </CardDescription>
              </div>
              <div className="w-full sm:w-72">
                <select
                  aria-label="Chọn phiên chụp để xem dòng chảy nguồn gốc"
                  value={selectedLineageRef}
                  disabled={isLineageLoading}
                  onChange={(ev) => {
                    void handleSelectLineageSnapshot(ev.target.value);
                  }}
                  className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs font-medium text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <option value="">Phiên chụp đang hoạt động hiện tại</option>
                  {snapshotsData.items.map((snap) => (
                    <option key={snap.snapshot_id} value={snap.snapshot_id}>
                      Phiên bản #{snap.snapshot_version} —{" "}
                      {formatDateTimeVi(snap.published_at)}
                      {snap.is_active ? " (Đang hoạt động)" : ""}
                    </option>
                  ))}
                </select>
              </div>
            </CardHeader>

            <CardContent className="space-y-4">
              {!lineageData || lineageData.nodes.length === 0 ? (
                <div className="rounded-lg border border-dashed border-border bg-neutral p-6 text-center text-sm text-text-secondary">
                  Chưa có phiên chụp nào được xuất bản để hiển thị dòng chảy nguồn gốc.
                </div>
              ) : (
                <>
                  <div className="flex flex-wrap items-center gap-2 text-xs text-text-secondary">
                    <Badge
                      variant={
                        lineageData.is_active_snapshot ? "success" : "neutral"
                      }
                    >
                      {lineageData.is_active_snapshot
                        ? "Đang phục vụ báo cáo chính"
                        : "Phiên bản lưu trữ lịch sử"}
                    </Badge>
                    {lineageData.period_start && lineageData.period_end ? (
                      <span className="tabular-nums">
                        Kỳ số liệu: {formatDateVi(lineageData.period_start)} –{" "}
                        {formatDateVi(lineageData.period_end)}
                      </span>
                    ) : null}
                    {lineageData.published_at ? (
                      <span className="tabular-nums">
                        Xuất bản: {formatDateTimeVi(lineageData.published_at)}
                      </span>
                    ) : null}
                  </div>

                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
                    {lineageData.nodes.map((node, index) => {
                      const badgeVariant =
                        node.status === "READY"
                          ? "success"
                          : node.status === "STALE" || node.status === "WARNING"
                            ? "warning"
                            : "neutral";
                      const statusLabel =
                        node.status === "READY"
                          ? "Sẵn sàng"
                          : node.status === "STALE"
                            ? "Cần cập nhật lại"
                            : node.status === "WARNING"
                              ? "Chưa kích hoạt"
                              : "Lưu trữ lịch sử";
                      return (
                        <div
                          key={node.node_id}
                          className="flex flex-col justify-between rounded-xl border border-border bg-neutral/40 p-4"
                        >
                          <div className="space-y-2">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="text-[11px] font-semibold tracking-wide text-primary uppercase">
                                Bước {index + 1} · {node.stage_label}
                              </span>
                              <Badge variant={badgeVariant}>{statusLabel}</Badge>
                            </div>
                            <h3 className="text-sm font-semibold text-on-surface">
                              {node.title}
                            </h3>
                            <p className="text-xs leading-relaxed text-text-secondary">
                              {node.subtitle}
                            </p>
                          </div>

                          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2.5 text-xs">
                            <div className="flex flex-wrap items-center gap-1.5">
                              {node.version_tag ? (
                                <Badge variant="default">
                                  {node.version_tag}
                                </Badge>
                              ) : null}
                              {node.record_count !== null ? (
                                <span className="text-text-muted tabular-nums">
                                  {formatNumberVi(node.record_count)} dòng
                                </span>
                              ) : null}
                            </div>
                            {node.target_href ? (
                              <Link
                                href={node.target_href}
                                className="inline-flex items-center gap-1 font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                              >
                                <span>Mở trang</span>
                                <ArrowRight
                                  className="h-3.5 w-3.5"
                                  aria-hidden="true"
                                />
                              </Link>
                            ) : null}
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  <div className="rounded-xl border border-border bg-surface p-4">
                    <h3 className="text-xs font-semibold text-on-surface">
                      Quy tắc chuyển tiếp & kiểm chứng xuyên tầng
                    </h3>
                    <ol className="mt-2.5 grid grid-cols-1 gap-2 text-xs text-text-secondary md:grid-cols-2">
                      {lineageData.edges.map((edge, idx) => (
                        <li
                          key={`${edge.from_node_id}-${edge.to_node_id}`}
                          className="flex items-start gap-2 rounded-lg bg-neutral/60 px-3 py-2"
                        >
                          <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-primary-soft text-[11px] font-bold text-primary">
                            {idx + 1}
                          </span>
                          <span className="leading-relaxed text-on-surface">
                            {edge.relation_label}
                          </span>
                        </li>
                      ))}
                    </ol>
                  </div>
                </>
              )}
            </CardContent>
          </Card>
        </section>
      ) : null}

      {/* TAB 3: SNAPSHOT BROWSER, AS-OF READ & ATOMIC PROMOTE/ROLLBACK */}
      {activeTab === "snapshots" ? (
        <section
          className="space-y-4"
          aria-label="Danh sách phiên chụp và đối chiếu thời điểm lịch sử"
        >
          <Card>
            <CardHeader className="pb-3">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <CardTitle>Danh sách phiên chụp phân tích</CardTitle>
                  <CardDescription>
                    Mỗi phiên chụp lưu độc lập toàn bộ tập bảng đã kiểm chứng; cho
                    phép tra cứu số liệu tại đúng thời điểm cũ và khôi phục nguyên tử
                  </CardDescription>
                </div>
                {!canManageLakehouse ? (
                  <Badge
                    variant="neutral"
                    className="max-w-full whitespace-normal text-left"
                  >
                    Chế độ chỉ xem (chỉ quản trị viên hoặc quản lý toàn hệ thống được kích hoạt phiên chụp)
                  </Badge>
                ) : null}
              </div>
            </CardHeader>

            <CardContent className="space-y-4">
              {snapshotsData.items.length === 0 ? (
                <div className="rounded-lg border border-dashed border-border bg-neutral p-6 text-center text-sm text-text-secondary">
                  Chưa có phiên chụp dữ liệu nào trong phạm vi nguồn hiện tại.
                </div>
              ) : (
                <div className="overflow-x-auto rounded-lg border border-border">
                  <table className="w-full min-w-[780px] border-collapse text-left text-xs">
                    <thead className="bg-neutral text-text-secondary">
                      <tr className="border-b border-border">
                        <th className="px-3 py-2.5 font-semibold">Phiên bản</th>
                        <th className="px-3 py-2.5 font-semibold">
                          Kỳ số liệu & xuất bản
                        </th>
                        <th className="px-3 py-2.5 text-right font-semibold">
                          Tổng doanh thu
                        </th>
                        <th className="px-3 py-2.5 text-right font-semibold">
                          Số đơn hàng
                        </th>
                        <th className="px-3 py-2.5 font-semibold">
                          Toàn vẹn & bảo vệ
                        </th>
                        <th className="px-3 py-2.5 text-right font-semibold">
                          Thao tác
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border bg-surface">
                      {snapshotsData.items.map((snap) => (
                        <tr
                          key={snap.snapshot_id}
                          data-testid={`snapshot-row-${snap.snapshot_id}`}
                          className={cn(snap.is_active && "bg-primary-soft/25")}
                        >
                          <td className="px-3 py-3 align-top">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="font-bold text-on-surface tabular-nums">
                                #{formatNumberVi(snap.snapshot_version)}
                              </span>
                              {snap.is_active ? (
                                <Badge variant="success">Đang hoạt động</Badge>
                              ) : (
                                <Badge variant="neutral">Lịch sử</Badge>
                              )}
                            </div>
                            {canManageLakehouse ? (
                              <p
                                title={snap.snapshot_id}
                                className="mt-1 font-mono text-[11px] text-text-muted"
                              >
                                {snap.snapshot_id.length > 18
                                  ? `${snap.snapshot_id.slice(0, 14)}…`
                                  : snap.snapshot_id}
                              </p>
                            ) : null}
                          </td>

                          <td className="px-3 py-3 align-top tabular-nums">
                            <p className="font-medium text-on-surface">
                              {snap.period_start && snap.period_end
                                ? `${formatDateVi(snap.period_start)} – ${formatDateVi(snap.period_end)}`
                                : "Toàn kỳ"}
                            </p>
                            <p className="mt-0.5 text-[11px] text-text-muted">
                              Xuất bản: {formatDateTimeVi(snap.published_at)}
                            </p>
                          </td>

                          <td className="px-3 py-3 text-right align-top font-semibold text-on-surface tabular-nums">
                            {snap.total_revenue !== null
                              ? formatCurrencyVnd(snap.total_revenue)
                              : "—"}
                          </td>

                          <td className="px-3 py-3 text-right align-top font-medium text-on-surface tabular-nums">
                            {snap.total_orders !== null
                              ? formatNumberVi(snap.total_orders)
                              : "—"}
                          </td>

                          <td className="px-3 py-3 align-top">
                            <div className="flex flex-wrap gap-1">
                              <Badge
                                variant={
                                  snap.integrity_status === "CORRUPT_OR_MISSING"
                                    ? "danger"
                                    : "success"
                                }
                              >
                                {snap.integrity_status === "CORRUPT_OR_MISSING"
                                  ? "Lỗi toàn vẹn tệp"
                                  : "Toàn vẹn hợp lệ"}
                              </Badge>
                              {snap.protection_reasons.map((reason) => (
                                <Badge key={reason} variant="default">
                                  {getProtectionReasonLabel(reason)}
                                </Badge>
                              ))}
                            </div>
                          </td>

                          <td className="px-3 py-3 text-right align-top">
                            <div className="flex flex-wrap justify-end gap-1.5">
                              {canViewAnalytics ? (
                                <Button
                                  type="button"
                                  variant="outline"
                                  size="sm"
                                  data-testid={`as-of-btn-${snap.snapshot_id}`}
                                  onClick={() =>
                                    handleInspectSnapshotAsOf(snap.snapshot_id)
                                  }
                                >
                                  <Clock
                                    className="h-3.5 w-3.5"
                                    aria-hidden="true"
                                  />
                                  <span>Tra cứu thời điểm này</span>
                                </Button>
                              ) : null}

                              {canManageLakehouse &&
                              !snap.is_active &&
                              snap.can_activate ? (
                                <Button
                                  type="button"
                                  variant="primary"
                                  size="sm"
                                  data-testid={`activate-open-${snap.snapshot_id}`}
                                  onClick={() => {
                                    setActivatingSnapshotRef(snap.snapshot_id);
                                    setActivateReason("");
                                  }}
                                >
                                  <RotateCcw
                                    className="h-3.5 w-3.5"
                                    aria-hidden="true"
                                  />
                                  <span>Kích hoạt phiên này</span>
                                </Button>
                              ) : null}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {/* Inline Confirmation Box for Promote / Rollback */}
              {canManageLakehouse && activatingSnapshotRef ? (
                <div
                  className="rounded-xl border border-primary bg-primary-soft/30 p-4 space-y-3"
                  data-testid="activate-snapshot-dialog"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h3 className="text-sm font-semibold text-on-surface">
                        Xác nhận chuyển đổi phiên chụp hoạt động ({activatingSnapshotRef})
                      </h3>
                      <p className="mt-0.5 text-xs text-text-secondary">
                        Hệ thống sẽ kiểm tra mã toàn vẹn của toàn bộ tệp và đối
                        chiếu số liệu chéo trước khi trỏ báo cáo sang phiên bản
                        này. Nếu phát sinh lỗi ở bất kỳ bước nào, phiên chụp hiện
                        tại vẫn được giữ nguyên.
                      </p>
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <label
                      htmlFor="activate-snapshot-reason"
                      className="block text-xs font-semibold text-on-surface"
                    >
                      Lý do kiểm toán (bắt buộc tối thiểu 4 ký tự)
                    </label>
                    <input
                      id="activate-snapshot-reason"
                      type="text"
                      value={activateReason}
                      onChange={(ev) => setActivateReason(ev.target.value)}
                      placeholder="Ví dụ: Khôi phục phiên chụp trước đợt nhập bổ sung để đối soát số liệu cuối kỳ"
                      className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      type="button"
                      variant="primary"
                      size="md"
                      disabled={isActivating}
                      data-testid="confirm-activate-snapshot"
                      onClick={() => void handleActivateSnapshot()}
                    >
                      <span>
                        {isActivating
                          ? "Đang kiểm chứng & chuyển đổi..."
                          : "Xác nhận kích hoạt nguyên tử"}
                      </span>
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="md"
                      disabled={isActivating}
                      onClick={() => {
                        setActivatingSnapshotRef("");
                        setActivateReason("");
                      }}
                    >
                      <span>Hủy bỏ</span>
                    </Button>
                  </div>
                </div>
              ) : null}
            </CardContent>
          </Card>

          {/* AS-OF TIME-TRAVEL PANEL */}
          {asOfStatus !== "idle" ? (
            <Card data-testid="snapshot-as-of-panel">
              <CardHeader className="pb-3">
                <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
                  <div>
                    <CardTitle>
                      Kết quả tra cứu nhất quán tại thời điểm phiên chụp
                    </CardTitle>
                    <CardDescription>
                      Toàn bộ tổng hợp doanh thu, xu hướng ngày, mặt hàng dẫn đầu
                      và nhóm ngành hàng bên dưới được đọc từ cùng một phiên chụp
                      duy nhất ({asOfTargetRef})
                    </CardDescription>
                  </div>
                  {asOfData ? (
                    <Badge
                      variant={
                        asOfData.applied_location_scope === "ALL_LOCATIONS"
                          ? "success"
                          : "warning"
                      }
                    >
                      {asOfData.applied_location_scope === "ALL_LOCATIONS"
                        ? "Phạm vi: Toàn hệ thống"
                        : "Phạm vi: Theo chi nhánh được phân quyền"}
                    </Badge>
                  ) : null}
                </div>
              </CardHeader>

              <CardContent className="space-y-4">
                <form
                  onSubmit={(ev) => {
                    ev.preventDefault();
                    void runAsOfQuery(
                      asOfTargetRef,
                      asOfCompareRef,
                      asOfStartDate,
                      asOfEndDate,
                    );
                  }}
                  className="grid grid-cols-1 gap-3 rounded-xl border border-border bg-neutral/40 p-3 sm:grid-cols-2 lg:grid-cols-12"
                >
                  <div className="lg:col-span-4">
                    <label
                      htmlFor="as-of-compare-select"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Đối chiếu chênh lệch với
                    </label>
                    <select
                      id="as-of-compare-select"
                      value={asOfCompareRef}
                      onChange={(ev) => setAsOfCompareRef(ev.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <option value="">Không đối chiếu</option>
                      {snapshotsData.items
                        .filter((s) => s.snapshot_id !== asOfTargetRef)
                        .map((s) => (
                          <option key={s.snapshot_id} value={s.snapshot_id}>
                            Phiên bản #{s.snapshot_version} (
                            {s.is_active ? "Đang hoạt động" : "Lịch sử"})
                          </option>
                        ))}
                    </select>
                  </div>

                  <div className="lg:col-span-3">
                    <label
                      htmlFor="as-of-start-date"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Từ ngày
                    </label>
                    <input
                      id="as-of-start-date"
                      type="date"
                      value={asOfStartDate}
                      onChange={(ev) => setAsOfStartDate(ev.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>

                  <div className="lg:col-span-3">
                    <label
                      htmlFor="as-of-end-date"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Đến ngày
                    </label>
                    <input
                      id="as-of-end-date"
                      type="date"
                      value={asOfEndDate}
                      onChange={(ev) => setAsOfEndDate(ev.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>

                  <div className="flex items-end lg:col-span-2">
                    <Button
                      type="submit"
                      variant="primary"
                      size="sm"
                      className="h-9 w-full"
                      disabled={asOfStatus === "loading"}
                    >
                      <span>Áp dụng</span>
                    </Button>
                  </div>
                </form>

                {asOfStatus === "loading" ? (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                    <Skeleton className="h-20 rounded-lg" />
                    <Skeleton className="h-20 rounded-lg" />
                    <Skeleton className="h-20 rounded-lg" />
                    <Skeleton className="h-20 rounded-lg" />
                  </div>
                ) : asOfStatus === "error" ? (
                  <div
                    role="alert"
                    className="rounded-lg border border-danger-border bg-danger-bg/60 p-3 text-xs text-danger-text"
                  >
                    {asOfError}
                  </div>
                ) : asOfData ? (
                  <div className="space-y-4">
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
                      <div className="rounded-lg border border-border bg-neutral/60 p-3">
                        <p className="text-xs text-text-secondary">
                          Tổng doanh thu phiên #{asOfData.snapshot.snapshot_version}
                        </p>
                        <p
                          className="mt-1 text-lg font-bold text-on-surface tabular-nums"
                          data-testid="as-of-total-revenue"
                        >
                          {formatCurrencyVnd(asOfData.summary.total_revenue)}
                        </p>
                      </div>
                      <div className="rounded-lg border border-border bg-neutral/60 p-3">
                        <p className="text-xs text-text-secondary">
                          Số đơn hàng duy nhất
                        </p>
                        <p className="mt-1 text-lg font-bold text-on-surface tabular-nums">
                          {formatNumberVi(asOfData.summary.total_orders)} đơn
                        </p>
                      </div>
                      <div className="rounded-lg border border-border bg-neutral/60 p-3">
                        <p className="text-xs text-text-secondary">
                          Số lượng đã bán
                        </p>
                        <p className="mt-1 text-lg font-bold text-on-surface tabular-nums">
                          {formatNumberVi(asOfData.summary.total_quantity_sold)}{" "}
                          sản phẩm
                        </p>
                      </div>
                      <div className="rounded-lg border border-border bg-neutral/60 p-3">
                        <p className="text-xs text-text-secondary">
                          Giá trị đơn trung bình
                        </p>
                        <p className="mt-1 text-lg font-bold text-on-surface tabular-nums">
                          {asOfData.summary.average_order_value !== null
                            ? formatCurrencyVnd(
                                asOfData.summary.average_order_value,
                              )
                            : "—"}
                        </p>
                      </div>
                    </div>

                    {asOfData.comparison ? (
                      <div
                        className="rounded-xl border border-border bg-primary-soft/25 p-3.5 text-xs"
                        data-testid="as-of-comparison-delta"
                      >
                        <p className="font-semibold text-on-surface">
                          Chênh lệch so với Phiên bản #
                          {formatNumberVi(
                            asOfData.comparison.compared_snapshot_version,
                          )}{" "}
                          ({asOfData.comparison.compared_snapshot_id}):
                        </p>
                        <div className="mt-2 flex flex-wrap gap-4 tabular-nums">
                          <span>
                            Doanh thu:{" "}
                            <strong className="text-on-surface">
                              {asOfData.comparison.revenue_delta >= 0 ? "+" : ""}
                              {formatCurrencyVnd(
                                asOfData.comparison.revenue_delta,
                              )}
                            </strong>
                          </span>
                          <span>
                            Số đơn:{" "}
                            <strong className="text-on-surface">
                              {asOfData.comparison.orders_delta >= 0 ? "+" : ""}
                              {formatNumberVi(asOfData.comparison.orders_delta)}{" "}
                              đơn
                            </strong>
                          </span>
                          <span>
                            Số lượng bán:{" "}
                            <strong className="text-on-surface">
                              {asOfData.comparison.quantity_delta >= 0
                                ? "+"
                                : ""}
                              {formatNumberVi(
                                asOfData.comparison.quantity_delta,
                              )}{" "}
                              sản phẩm
                            </strong>
                          </span>
                        </div>
                      </div>
                    ) : null}

                    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                      <div className="rounded-lg border border-border p-3">
                        <h4 className="text-xs font-semibold text-on-surface">
                          Mặt hàng dẫn đầu trong phiên chụp này
                        </h4>
                        <div className="mt-2 divide-y divide-border text-xs">
                          {asOfData.top_products.map((prod) => (
                            <div
                              key={prod.product_id}
                              className="flex items-center justify-between gap-2 py-2"
                            >
                              <div className="min-w-0">
                                <p className="truncate font-medium text-on-surface">
                                  #{prod.rank} · {prod.product_name}
                                </p>
                                <p className="text-[11px] text-text-muted">
                                  {prod.category} ·{" "}
                                  {formatNumberVi(prod.units_sold)} sản phẩm
                                </p>
                              </div>
                              <span className="shrink-0 font-semibold text-on-surface tabular-nums">
                                {formatCurrencyVnd(prod.revenue)}
                              </span>
                            </div>
                          ))}
                        </div>
                      </div>

                      <div className="rounded-lg border border-border p-3">
                        <h4 className="text-xs font-semibold text-on-surface">
                          Cơ cấu nhóm ngành hàng trong phiên chụp này
                        </h4>
                        <div className="mt-2 divide-y divide-border text-xs">
                          {asOfData.categories.map((cat) => (
                            <div
                              key={cat.category}
                              className="flex items-center justify-between gap-2 py-2"
                            >
                              <div className="min-w-0">
                                <p className="truncate font-medium text-on-surface">
                                  {cat.category}
                                </p>
                                <p className="text-[11px] text-text-muted tabular-nums">
                                  {formatNumberVi(cat.orders_count)} đơn · Tỷ
                                  trọng {cat.share_percent.toFixed(1)}%
                                </p>
                              </div>
                              <span className="shrink-0 font-semibold text-on-surface tabular-nums">
                                {formatCurrencyVnd(cat.revenue)}
                              </span>
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>
                  </div>
                ) : null}
              </CardContent>
            </Card>
          ) : null}
        </section>
      ) : null}

      {/* TAB 4: RETENTION PLAN & GOVERNANCE AUDIT LOG */}
      {activeTab === "retention" && retentionData ? (
        <section
          className="space-y-4"
          aria-label="Chính sách bảo lưu an toàn và nhật ký kiểm toán"
        >
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <Card className="lg:col-span-6">
              <CardHeader className="pb-3">
                <CardTitle>Chính sách bảo lưu không mất dữ liệu gốc</CardTitle>
                <CardDescription>
                  Toàn bộ {formatNumberVi(retentionData.bronze_batches_protected_count)}{" "}
                  đợt tệp tiếp nhận gốc được khóa bất biến vĩnh viễn; hệ thống tuyệt
                  đối không xóa phiên chụp đang hoạt động hoặc phiên chụp đang được
                  dự báo tham chiếu
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="grid grid-cols-3 gap-2.5 text-center text-xs">
                  <div className="rounded-lg border border-border bg-neutral/60 p-2.5">
                    <p className="text-text-muted">Đợt gốc bất biến</p>
                    <p className="mt-1 text-base font-bold text-success-text tabular-nums">
                      {formatNumberVi(
                        retentionData.bronze_batches_protected_count,
                      )}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border bg-neutral/60 p-2.5">
                    <p className="text-text-muted">Phiên chụp bảo vệ</p>
                    <p className="mt-1 text-base font-bold text-on-surface tabular-nums">
                      {formatNumberVi(retentionData.protected_snapshots_count)}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border bg-neutral/60 p-2.5">
                    <p className="text-text-muted">Đủ điều kiện thu hồi</p>
                    <p
                      className="mt-1 text-base font-bold text-on-surface tabular-nums"
                      data-testid="retention-eligible-count"
                    >
                      {formatNumberVi(retentionData.eligible_cleanup_count)}
                    </p>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="min-retain-versions"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Số phiên bản giữ tối thiểu
                    </label>
                    <input
                      id="min-retain-versions"
                      type="number"
                      min={2}
                      max={100}
                      disabled={!canManageLakehouse || isSavingPolicy}
                      value={minVersionsInput}
                      onChange={(ev) => setMinVersionsInput(ev.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface disabled:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="min-retain-days"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Số ngày lưu giữ tối thiểu
                    </label>
                    <input
                      id="min-retain-days"
                      type="number"
                      min={1}
                      max={3650}
                      disabled={!canManageLakehouse || isSavingPolicy}
                      value={minDaysInput}
                      onChange={(ev) => setMinDaysInput(ev.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface disabled:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="retention-policy-notes"
                    className="mb-1 block text-xs font-medium text-text-secondary"
                  >
                    Ghi chú vận hành
                  </label>
                  <input
                    id="retention-policy-notes"
                    type="text"
                    disabled={!canManageLakehouse || isSavingPolicy}
                    value={policyNotesInput}
                    onChange={(ev) => setPolicyNotesInput(ev.target.value)}
                    placeholder="Ghi chú nội bộ về quy định lưu giữ phiên chụp..."
                    className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface disabled:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>

                {canManageLakehouse ? (
                  <Button
                    type="button"
                    variant="primary"
                    size="sm"
                    disabled={isSavingPolicy}
                    onClick={() => void handleSaveRetentionPolicy()}
                  >
                    <span>
                      {isSavingPolicy
                        ? "Đang lưu..."
                        : "Lưu chính sách bảo lưu"}
                    </span>
                  </Button>
                ) : null}
              </CardContent>
            </Card>

            <Card className="lg:col-span-6">
              <CardHeader className="pb-3">
                <CardTitle>Kiểm tra thử & thu hồi phiên chụp hết hạn</CardTitle>
                <CardDescription>
                  Luôn khuyến nghị chạy kiểm tra thử trước để rà soát danh sách
                  phiên chụp được khóa bảo vệ và phiên chụp đủ điều kiện thu hồi
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <div>
                  <label
                    htmlFor="retention-run-reason"
                    className="mb-1 block text-xs font-medium text-text-secondary"
                  >
                    Lý do kiểm toán cho đợt rà soát
                  </label>
                  <input
                    id="retention-run-reason"
                    type="text"
                    disabled={!canManageLakehouse || isApplyingRetention}
                    value={retentionReason}
                    onChange={(ev) => setRetentionReason(ev.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface disabled:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>

                {canManageLakehouse ? (
                  <div className="flex flex-wrap gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={isApplyingRetention}
                      data-testid="retention-dry-run-btn"
                      onClick={() => void handleApplyRetention(true)}
                    >
                      <span>Kiểm tra thử (không xóa tệp)</span>
                    </Button>
                    <Button
                      type="button"
                      variant="primary"
                      size="sm"
                      disabled={
                        isApplyingRetention ||
                        retentionData.eligible_cleanup_count === 0
                      }
                      data-testid="retention-apply-btn"
                      onClick={() => void handleApplyRetention(false)}
                    >
                      <span>Thu hồi phiên hết hạn</span>
                    </Button>
                  </div>
                ) : (
                  <p className="text-xs text-text-muted">
                    Tài khoản phân tích có thể xem danh sách bảo vệ bên dưới; thao
                    tác thu hồi chỉ dành cho vai trò quản trị kho dữ liệu.
                  </p>
                )}

                {lastRetentionRun ? (
                  <div
                    className="rounded-lg border border-border bg-neutral/60 p-3 text-xs space-y-1"
                    data-testid="retention-run-summary"
                  >
                    <p className="font-semibold text-on-surface">
                      Kết quả{" "}
                      {lastRetentionRun.dry_run
                        ? "kiểm tra thử gần nhất"
                        : "thu hồi gần nhất"}
                    </p>
                    <p className="text-text-secondary tabular-nums">
                      Đã đánh giá {formatNumberVi(lastRetentionRun.evaluated_count)}{" "}
                      phiên chụp · Khóa bảo vệ{" "}
                      {formatNumberVi(lastRetentionRun.protected_count)} phiên chụp
                      ·{" "}
                      {lastRetentionRun.dry_run
                        ? "Đủ điều kiện thu hồi"
                        : "Đã thu hồi"}{" "}
                      {formatNumberVi(lastRetentionRun.removed_snapshot_ids.length)}{" "}
                      phiên chụp · Dữ liệu gốc giữ nguyên vẹn.
                    </p>
                  </div>
                ) : null}
              </CardContent>
            </Card>
          </div>

          {/* Retention Candidates Table */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle>Chi tiết trạng thái bảo vệ từng phiên chụp</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto rounded-lg border border-border">
                <table className="w-full min-w-[640px] border-collapse text-left text-xs">
                  <thead className="bg-neutral text-text-secondary">
                    <tr className="border-b border-border">
                      <th className="px-3 py-2.5 font-semibold">Phiên bản</th>
                      <th className="px-3 py-2.5 font-semibold">Mã phiên chụp</th>
                      <th className="px-3 py-2.5 font-semibold">Xuất bản lúc</th>
                      <th className="px-3 py-2.5 font-semibold">Trạng thái</th>
                      <th className="px-3 py-2.5 font-semibold">
                        Lý do khóa bảo vệ
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border bg-surface">
                    {retentionData.candidates.map((cand) => (
                      <tr
                        key={cand.snapshot_id}
                        data-testid={`retention-row-${cand.snapshot_id}`}
                      >
                        <td className="px-3 py-2.5 font-semibold text-on-surface tabular-nums">
                          #{formatNumberVi(cand.snapshot_version)}
                        </td>
                        <td
                          title={cand.snapshot_id}
                          className="px-3 py-2.5 font-mono text-[11px] text-text-secondary"
                        >
                          {cand.snapshot_id.length > 18
                            ? `${cand.snapshot_id.slice(0, 14)}…`
                            : cand.snapshot_id}
                        </td>
                        <td className="px-3 py-2.5 text-text-secondary tabular-nums">
                          {formatDateTimeVi(cand.published_at)}
                        </td>
                        <td className="px-3 py-2.5">
                          <Badge
                            variant={
                              cand.status === "PROTECTED"
                                ? "success"
                                : "warning"
                            }
                          >
                            {cand.status === "PROTECTED"
                              ? "Được khóa bảo vệ"
                              : "Đủ điều kiện thu hồi"}
                          </Badge>
                        </td>
                        <td className="px-3 py-2.5">
                          {cand.protection_reasons.length > 0 ? (
                            <div className="flex flex-wrap gap-1">
                              {cand.protection_reasons.map((r) => (
                                <Badge key={r} variant="default">
                                  {getProtectionReasonLabel(r)}
                                </Badge>
                              ))}
                            </div>
                          ) : (
                            <span className="text-text-muted">
                              Ngoài cửa sổ bảo lưu và không còn tham chiếu
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          {/* Governance Audit Log */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle>Nhật ký kiểm toán quản trị kho dữ liệu</CardTitle>
              <CardDescription>
                Lưu bất biến toàn bộ thao tác kích hoạt, khôi phục phiên chụp và
                rà soát chính sách bảo lưu
              </CardDescription>
            </CardHeader>
            <CardContent>
              {eventsData.length === 0 ? (
                <p className="py-4 text-center text-xs text-text-muted">
                  Chưa có sự kiện quản trị phiên chụp hoặc bảo lưu nào được ghi nhận.
                </p>
              ) : (
                <div className="overflow-x-auto rounded-lg border border-border">
                  <table className="w-full min-w-[680px] border-collapse text-left text-xs">
                    <thead className="bg-neutral text-text-secondary">
                      <tr className="border-b border-border">
                        <th className="px-3 py-2.5 font-semibold">Thời gian</th>
                        <th className="px-3 py-2.5 font-semibold">Loại sự kiện</th>
                        <th className="px-3 py-2.5 font-semibold">
                          Chuyển đổi phiên bản
                        </th>
                        <th className="px-3 py-2.5 font-semibold">
                          Người thực hiện
                        </th>
                        <th className="px-3 py-2.5 font-semibold">
                          Lý do kiểm toán
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border bg-surface">
                      {eventsData.map((ev) => {
                        const evBadge = getGovernanceEventLabel(ev.event_type);
                        return (
                          <tr key={ev.event_id}>
                            <td className="px-3 py-2.5 text-text-secondary tabular-nums">
                              {formatDateTimeVi(ev.created_at)}
                            </td>
                            <td className="px-3 py-2.5">
                              <Badge variant={evBadge.variant}>
                                {evBadge.label}
                              </Badge>
                            </td>
                            <td className="px-3 py-2.5 text-on-surface tabular-nums">
                              {ev.to_snapshot_version !== null ? (
                                <span>
                                  {ev.from_snapshot_version !== null
                                    ? `#${ev.from_snapshot_version} → #${ev.to_snapshot_version}`
                                    : `Kích hoạt #${ev.to_snapshot_version}`}
                                </span>
                              ) : (
                                "—"
                              )}
                            </td>
                            <td className="px-3 py-2.5 font-medium text-on-surface">
                              {ev.actor_username ?? "Hệ thống"}
                            </td>
                            <td className="px-3 py-2.5 text-text-secondary">
                              {cleanDisplayReason(ev.reason)}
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
        </section>
      ) : null}
      {activeTab === "lifecycle" ? (
        <LakehouseLifecyclePanel
          canManageLakehouse={canManageLakehouse}
          onLifecycleMutated={() => {
            void loadWorkspace({ silent: true });
          }}
        />
      ) : null}
    </div>
  );
}
