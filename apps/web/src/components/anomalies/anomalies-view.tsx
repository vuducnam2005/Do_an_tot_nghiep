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
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  CheckCircle2,
  ClipboardCheck,
  Filter,
  Info,
  RefreshCw,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceDot,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { buildCreateTaskHref } from "@/components/alerts/alert-helpers";
import {
  type AnomalyFilterState,
  formatAnomalyValueByUnitVi,
  formatDelayDaysVi,
  formatRatePercentVi,
  formatSignedAnomalyDeltaVi,
  mapGateBadgeVariant,
  mapSeverityBadgeVariant,
  parseAnomalyFiltersFromSearchParams,
  projectAnomalyEvaluationForUi,
  serializeAnomalyFiltersToQuery,
  type UiAnomalyEvaluationProjection,
} from "@/components/anomalies/anomaly-helpers";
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
  fetchAnomaliesOverview,
  fetchAnomalyEvaluation,
  fetchAnomalyEventDetail,
  submitAnomalyFeedback,
  triggerAnomalyScan,
  updateAnomalyPolicy,
} from "@/lib/api/client";
import {
  formatCompactVnd,
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  AnomalyDirection,
  AnomalyEventDetailResponse,
  AnomalyEventItem,
  AnomalyFeedbackVerdict,
  AnomalyMetricId,
  AnomalyOverviewResponse,
  AnomalySensitivityMode,
  AnomalySeverity,
  AnomalyWorkspaceView,
} from "@/types/anomalies";

export interface AnomaliesViewProps {
  canViewAnomalies?: boolean;
  canSubmitFeedback?: boolean;
  canManageAnomalies?: boolean;
  isScopedUser?: boolean;
  embedded?: boolean;
}

function emptySubscribe(): () => void {
  return () => {};
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

const FEEDBACK_VERDICT_OPTIONS: readonly {
  value: AnomalyFeedbackVerdict;
  label: string;
  hint: string;
}[] = [
  {
    value: "CONFIRMED_ANOMALY",
    label: "Đúng bất thường vận hành",
    hint: "Biến động thực sự cần theo dõi hoặc xử lý nghiệp vụ.",
  },
  {
    value: "KNOWN_BUSINESS_EVENT",
    label: "Sự kiện kinh doanh đã biết",
    hint: "Trùng chương trình khuyến mãi, đơn hàng dự án hoặc lịch mở bán.",
  },
  {
    value: "FALSE_ALARM",
    label: "Báo động nhầm",
    hint: "Dao động tự nhiên, không cần cảnh báo trên biểu đồ xu hướng.",
  },
  {
    value: "DATA_QUALITY_ISSUE",
    label: "Ảnh hưởng từ dữ liệu nguồn",
    hint: "Chậm đồng bộ, gộp sổ cuối ngày hoặc sai lệch chứng từ đầu vào.",
  },
];

export function AnomaliesView({
  canViewAnomalies = true,
  canSubmitFeedback = false,
  canManageAnomalies = false,
  isScopedUser = false,
  embedded = false,
}: AnomaliesViewProps) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const searchParamsString = searchParams.toString();

  const isClient = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );

  const parsedFilters = useMemo(() => {
    const base = parseAnomalyFiltersFromSearchParams(
      new URLSearchParams(searchParamsString),
    );
    if (isScopedUser && base.scopeType !== "location") {
      return { ...base, scopeType: "location" as const };
    }
    return base;
  }, [isScopedUser, searchParamsString]);

  const [overview, setOverview] = useState<AnomalyOverviewResponse | null>(
    null,
  );
  const [overviewStatus, setOverviewStatus] = useState<
    "loading" | "ready" | "error"
  >("loading");
  const [overviewError, setOverviewError] = useState("");

  const [selectedDetail, setSelectedDetail] =
    useState<AnomalyEventDetailResponse | null>(null);
  const [detailStatus, setDetailStatus] = useState<
    "idle" | "loading" | "ready" | "error"
  >("idle");
  const [detailError, setDetailError] = useState("");

  const [evalProjection, setEvalProjection] =
    useState<UiAnomalyEvaluationProjection | null>(null);
  const [evalStatus, setEvalStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [evalError, setEvalError] = useState("");

  // Feedback form state
  const [selectedVerdict, setSelectedVerdict] =
    useState<AnomalyFeedbackVerdict>("CONFIRMED_ANOMALY");
  const [feedbackNote, setFeedbackNote] = useState("");
  const [feedbackBusy, setFeedbackBusy] = useState(false);
  const [feedbackNotice, setFeedbackNotice] = useState<{
    kind: "success" | "error";
    text: string;
  } | null>(null);

  // Policy & manual recalibration state
  const [policySensitivity, setPolicySensitivity] =
    useState<AnomalySensitivityMode | null>(null);
  const [policyFarPct, setPolicyFarPct] = useState<string>("");
  const [manageBusy, setManageBusy] = useState(false);
  const [manageNotice, setManageNotice] = useState<{
    kind: "success" | "error";
    text: string;
  } | null>(null);

  const overviewAbortRef = useRef<AbortController | null>(null);
  const detailAbortRef = useRef<AbortController | null>(null);
  const evalAbortRef = useRef<AbortController | null>(null);

  const commitFilters = useCallback(
    (next: AnomalyFilterState) => {
      const normalized: AnomalyFilterState =
        isScopedUser && next.scopeType !== "location"
          ? { ...next, scopeType: "location" }
          : next;
      const qs = serializeAnomalyFiltersToQuery(normalized);
      if (embedded || pathname === "/decisions") {
        const prefix = `${pathname}?tab=anomalies`;
        router.replace(qs ? `${prefix}&${qs}` : prefix, { scroll: false });
        return;
      }
      router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
    },
    [embedded, isScopedUser, pathname, router],
  );

  const loadOverview = useCallback(
    async (filters: AnomalyFilterState, showSkeleton: boolean) => {
      if (!canViewAnomalies) {
        return;
      }
      overviewAbortRef.current?.abort();
      const controller = new AbortController();
      overviewAbortRef.current = controller;
      if (showSkeleton) {
        setOverviewStatus("loading");
      }
      try {
        const res = await fetchAnomaliesOverview(
          {
            scopeType:
              filters.scopeType === "ALL" ? undefined : filters.scopeType,
            category: filters.category || undefined,
            productId: filters.productId || undefined,
            locationId: filters.locationId || undefined,
            metricId: filters.metricId === "ALL" ? undefined : filters.metricId,
            severity: filters.severity === "ALL" ? undefined : filters.severity,
            direction:
              filters.direction === "ALL" ? undefined : filters.direction,
            feedbackFilter: filters.feedbackFilter,
            limit: 80,
          },
          controller.signal,
        );
        if (controller.signal.aborted) {
          return;
        }
        setOverview(res);
        setOverviewError("");
        setOverviewStatus("ready");
      } catch (error) {
        if (isAbortError(error) || controller.signal.aborted) {
          return;
        }
        setOverviewError(
          formatUserFacingError(
            error,
            "Không thể tải danh sách sự kiện bất thường lúc này.",
          ),
        );
        setOverviewStatus("error");
      }
    },
    [canViewAnomalies],
  );

  const loadEvaluation = useCallback(
    async (showSkeleton: boolean) => {
      if (!canViewAnomalies) {
        return;
      }
      evalAbortRef.current?.abort();
      const controller = new AbortController();
      evalAbortRef.current = controller;
      if (showSkeleton) {
        setEvalStatus("loading");
      }
      try {
        const res = await fetchAnomalyEvaluation(controller.signal);
        if (controller.signal.aborted) {
          return;
        }
        const projected = projectAnomalyEvaluationForUi(res);
        setEvalProjection(projected);
        setPolicySensitivity(projected.sensitivityMode);
        setPolicyFarPct(
          String(Math.round(projected.maxCalibrationFalseAlertRate * 1000) / 10),
        );
        setEvalError("");
        setEvalStatus("ready");
      } catch (error) {
        if (isAbortError(error) || controller.signal.aborted) {
          return;
        }
        setEvalError(
          formatUserFacingError(
            error,
            "Không thể tải thông tin kiểm định độ tin cậy của bộ dò bất thường.",
          ),
        );
        setEvalStatus("error");
      }
    },
    [canViewAnomalies],
  );

  const activeEventId = useMemo(() => {
    if (parsedFilters.eventId) {
      const found = overview?.items.find(
        (it) => it.event_id === parsedFilters.eventId,
      );
      if (found) {
        return found.event_id;
      }
    }
    return overview?.items[0]?.event_id ?? "";
  }, [overview?.items, parsedFilters.eventId]);

  const loadEventDetail = useCallback(
    async (eventId: string) => {
      if (!canViewAnomalies || !eventId) {
        setSelectedDetail(null);
        setDetailStatus("idle");
        return;
      }
      detailAbortRef.current?.abort();
      const controller = new AbortController();
      detailAbortRef.current = controller;
      setDetailStatus("loading");
      try {
        const detail = await fetchAnomalyEventDetail(
          eventId,
          controller.signal,
        );
        if (controller.signal.aborted) {
          return;
        }
        setSelectedDetail(detail);
        setSelectedVerdict(detail.feedback?.verdict ?? "CONFIRMED_ANOMALY");
        setFeedbackNote(detail.feedback?.note ?? "");
        setDetailError("");
        setDetailStatus("ready");
      } catch (error) {
        if (isAbortError(error) || controller.signal.aborted) {
          return;
        }
        setDetailError(
          formatUserFacingError(
            error,
            "Không thể tải chi tiết sự kiện bất thường đã chọn.",
          ),
        );
        setDetailStatus("error");
      }
    },
    [canViewAnomalies],
  );

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadOverview(parsedFilters, overview === null);
    }, 0);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    loadOverview,
    parsedFilters.scopeType,
    parsedFilters.category,
    parsedFilters.productId,
    parsedFilters.locationId,
    parsedFilters.metricId,
    parsedFilters.severity,
    parsedFilters.direction,
    parsedFilters.feedbackFilter,
  ]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadEvaluation(evalProjection === null);
    }, 0);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadEvaluation]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadEventDetail(activeEventId);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [activeEventId, loadEventDetail]);

  useEffect(() => {
    return () => {
      overviewAbortRef.current?.abort();
      detailAbortRef.current?.abort();
      evalAbortRef.current?.abort();
    };
  }, []);

  const handleSelectTab = (nextView: AnomalyWorkspaceView) => {
    commitFilters({ ...parsedFilters, view: nextView });
  };

  const handleSelectEvent = (item: AnomalyEventItem) => {
    setFeedbackNotice(null);
    commitFilters({ ...parsedFilters, eventId: item.event_id });
  };

  const handleSubmitFeedback = async (
    e: React.FormEvent<HTMLFormElement>,
  ) => {
    e.preventDefault();
    if (!canSubmitFeedback || !selectedDetail) {
      return;
    }
    setFeedbackBusy(true);
    setFeedbackNotice(null);
    try {
      const updated = await submitAnomalyFeedback(selectedDetail.event_id, {
        verdict: selectedVerdict,
        note: feedbackNote.trim() || null,
      });
      await Promise.all([
        loadOverview(parsedFilters, false),
        loadEvaluation(false),
      ]);
      setSelectedDetail(updated);
      setFeedbackNotice({
        kind: "success",
        text: `Đã ghi nhận phản hồi "${updated.feedback?.verdict_label_vi ?? ""}" và cập nhật thống kê báo nhầm thực tế.`,
      });
    } catch (error) {
      setFeedbackNotice({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể lưu phản hồi sự kiện bất thường lúc này.",
        ),
      });
    } finally {
      setFeedbackBusy(false);
    }
  };

  const handleTriggerManualScan = async () => {
    if (!canManageAnomalies) {
      return;
    }
    setManageBusy(true);
    setManageNotice(null);
    try {
      const res = await triggerAnomalyScan(
        "Chạy quét và hiệu chuẩn lại phiên bản bộ dò theo yêu cầu người quản lý",
      );
      const projected = projectAnomalyEvaluationForUi(res);
      await loadOverview(parsedFilters, false);
      setEvalProjection(projected);
      setManageNotice({
        kind: "success",
        text: "Đã hoàn tất hiệu chuẩn và cập nhật phiên dò mới trên dữ liệu hiện hành.",
      });
    } catch (error) {
      setManageNotice({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể chạy hiệu chuẩn lại bộ dò lúc này.",
        ),
      });
    } finally {
      setManageBusy(false);
    }
  };

  const handleSavePolicy = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!canManageAnomalies || !evalProjection) {
      return;
    }
    const parsedPct = Number(policyFarPct.replace(",", "."));
    if (!Number.isFinite(parsedPct) || parsedPct < 0.5 || parsedPct > 25) {
      setManageNotice({
        kind: "error",
        text: "Trần tỷ lệ báo nhầm mục tiêu phải nằm trong khoảng 0,5% đến 25%.",
      });
      return;
    }
    setManageBusy(true);
    setManageNotice(null);
    try {
      const res = await updateAnomalyPolicy({
        sensitivity_mode: policySensitivity ?? evalProjection.sensitivityMode,
        max_validation_false_alert_rate: Number((parsedPct / 100).toFixed(4)),
      });
      const projected = projectAnomalyEvaluationForUi(res);
      await loadOverview(parsedFilters, false);
      setEvalProjection(projected);
      setPolicySensitivity(projected.sensitivityMode);
      setPolicyFarPct(
        String(Math.round(projected.maxCalibrationFalseAlertRate * 1000) / 10),
      );
      setManageNotice({
        kind: "success",
        text: "Đã lưu chính sách độ nhạy và tự động hiệu chuẩn lại bộ dò trên phiên chụp hiện hành.",
      });
    } catch (error) {
      setManageNotice({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể cập nhật chính sách hiệu chuẩn bất thường.",
        ),
      });
    } finally {
      setManageBusy(false);
    }
  };

  const contextChartData = useMemo(() => {
    if (!selectedDetail) {
      return [];
    }
    return selectedDetail.context_series.map((pt) => ({
      date: pt.date,
      observedValue: pt.observed_value,
      expectedValue: pt.expected_value,
      normalBand: [pt.expected_lower, pt.expected_upper] as [number, number],
      isEpisodeDay: pt.is_episode_day,
      isClosed: pt.is_calendar_closed,
      isMissing: pt.is_missing_observation,
    }));
  }, [selectedDetail]);

  if (!canViewAnomalies) {
    return (
      <Card>
        <CardContent className="px-6 py-12 text-center text-sm text-text-secondary">
          Tài khoản hiện tại không có quyền truy cập phân hệ Phát hiện bất
          thường.
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-4" data-testid="anomalies-workspace">
      {/* Unified Single-Row Tab Bar + Quality Gate + Filter Toolbar */}
      <Card>
        <CardContent className="space-y-3 p-3.5">
          <div className="flex flex-col gap-2.5 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5">
              <div
                role="tablist"
                aria-label="Chế độ làm việc phát hiện bất thường"
                className="inline-flex shrink-0 items-center rounded-lg border border-border bg-neutral p-0.5"
              >
                <button
                  type="button"
                  role="tab"
                  data-testid="anomalies-tab-events"
                  aria-selected={parsedFilters.view === "events"}
                  onClick={() => handleSelectTab("events")}
                  className={cn(
                    "cursor-pointer rounded-md px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    parsedFilters.view === "events"
                      ? "bg-primary text-white shadow-xs"
                      : "text-text-secondary hover:text-on-surface",
                  )}
                >
                  Sự kiện & Gợi ý kiểm tra
                </button>
                <button
                  type="button"
                  role="tab"
                  data-testid="anomalies-tab-evaluation"
                  aria-selected={parsedFilters.view === "evaluation"}
                  onClick={() => handleSelectTab("evaluation")}
                  className={cn(
                    "cursor-pointer rounded-md px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    parsedFilters.view === "evaluation"
                      ? "bg-primary text-white shadow-xs"
                      : "text-text-secondary hover:text-on-surface",
                  )}
                >
                  Đánh giá độ tin cậy & Phiên bản
                </button>
              </div>

              {overview?.pipeline_gate ? (
                <Badge
                  variant={mapGateBadgeVariant(
                    overview.pipeline_gate.gate_status,
                  )}
                  data-testid="anomaly-gate-status-badge"
                  className="shrink-0 whitespace-nowrap"
                  title={
                    overview.detector_run_id
                      ? `Mã phiên dò: ${overview.detector_run_id}`
                      : undefined
                  }
                >
                  {overview.pipeline_gate.gate_label_vi}
                </Badge>
              ) : null}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {overview?.pipeline_gate ? (
                <span
                  data-testid="anomaly-pipeline-gate-strip"
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs",
                    overview.pipeline_gate.gate_status === "OUTAGE_OR_HALTED"
                      ? "border-danger-border bg-danger-bg/60 text-danger-text"
                      : overview.pipeline_gate.gate_status === "WARNING_DEGRADED"
                        ? "border-warning-border bg-warning-bg/60 text-warning-text"
                        : "border-border bg-surface-subtle text-text-secondary",
                  )}
                  title={overview.pipeline_gate.summary_vi}
                >
                  <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span className="tabular-nums">
                    Cách ly{" "}
                    {formatNumberVi(
                      overview.pipeline_gate.suppressed_missing_days_count,
                    )}{" "}
                    ngày thiếu dữ liệu ·{" "}
                    {formatNumberVi(
                      overview.pipeline_gate
                        .suppressed_calendar_closed_days_count,
                    )}{" "}
                    ngày nghỉ
                  </span>
                </span>
              ) : null}

              <Button
                type="button"
                variant="outline"
                size="sm"
                className="whitespace-nowrap"
                onClick={() => {
                  void loadOverview(parsedFilters, false);
                  void loadEvaluation(false);
                }}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Làm mới</span>
              </Button>
            </div>
          </div>

          {parsedFilters.view === "events" ? (
            <div className="grid grid-cols-1 gap-2.5 border-t border-border pt-2.5 sm:grid-cols-2 lg:grid-cols-6">
              <div className="space-y-1">
                <label
                  htmlFor="anomaly-filter-scope"
                  className="block text-xs font-medium text-text-secondary"
                >
                  Phạm vi theo dõi
                </label>
                <select
                  id="anomaly-filter-scope"
                  data-testid="anomaly-filter-scope"
                  value={parsedFilters.scopeType}
                  disabled={isScopedUser}
                  onChange={(e) =>
                    commitFilters({
                      ...parsedFilters,
                      scopeType: e.target
                        .value as AnomalyFilterState["scopeType"],
                      category: "",
                      productId: "",
                      locationId:
                        e.target.value === "location"
                          ? parsedFilters.locationId
                          : "",
                      eventId: "",
                    })
                  }
                  className="h-8 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                >
                  {!isScopedUser ? (
                    <>
                      <option value="ALL">Mọi phạm vi</option>
                      <option value="overall">Toàn hệ thống</option>
                      <option value="category">Theo danh mục hàng</option>
                      <option value="product">Theo mặt hàng</option>
                    </>
                  ) : null}
                  <option value="location">Theo chi nhánh</option>
                </select>
              </div>

              {parsedFilters.scopeType === "location" || isScopedUser ? (
                <div className="space-y-1">
                  <label
                    htmlFor="anomaly-filter-location"
                    className="block text-xs font-medium text-text-secondary"
                  >
                    Chi nhánh
                  </label>
                  <select
                    id="anomaly-filter-location"
                    data-testid="anomaly-filter-location"
                    value={parsedFilters.locationId}
                    onChange={(e) =>
                      commitFilters({
                        ...parsedFilters,
                        scopeType: "location",
                        locationId: e.target.value,
                        eventId: "",
                      })
                    }
                    className="h-8 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value="">Tất cả chi nhánh được phép</option>
                    {(overview?.available_locations ?? []).map((loc) => (
                      <option key={loc.location_id} value={loc.location_id}>
                        {loc.location_name}
                      </option>
                    ))}
                  </select>
                </div>
              ) : parsedFilters.scopeType === "category" ? (
                <div className="space-y-1">
                  <label
                    htmlFor="anomaly-filter-category"
                    className="block text-xs font-medium text-text-secondary"
                  >
                    Nhóm ngành hàng
                  </label>
                  <select
                    id="anomaly-filter-category"
                    data-testid="anomaly-filter-category"
                    value={parsedFilters.category}
                    onChange={(e) =>
                      commitFilters({
                        ...parsedFilters,
                        category: e.target.value,
                        eventId: "",
                      })
                    }
                    className="h-8 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value="">Tất cả danh mục</option>
                    {(overview?.available_categories ?? []).map((cat) => (
                      <option key={cat} value={cat}>
                        {cat}
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                <div className="space-y-1">
                  <label
                    htmlFor="anomaly-filter-metric"
                    className="block text-xs font-medium text-text-secondary"
                  >
                    Chỉ số kinh doanh
                  </label>
                  <select
                    id="anomaly-filter-metric"
                    data-testid="anomaly-filter-metric"
                    value={parsedFilters.metricId}
                    onChange={(e) =>
                      commitFilters({
                        ...parsedFilters,
                        metricId: e.target.value as
                          | AnomalyMetricId
                          | "ALL",
                        eventId: "",
                      })
                    }
                    className="h-8 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value="ALL">Mọi chỉ số</option>
                    <option value="revenue">Doanh thu</option>
                    <option value="order_count">Số đơn hàng</option>
                    <option value="quantity">Sản lượng bán</option>
                  </select>
                </div>
              )}

              {parsedFilters.scopeType === "location" ||
              parsedFilters.scopeType === "category" ||
              isScopedUser ? (
                <div className="space-y-1">
                  <label
                    htmlFor="anomaly-filter-metric-sub"
                    className="block text-xs font-medium text-text-secondary"
                  >
                    Chỉ số kinh doanh
                  </label>
                  <select
                    id="anomaly-filter-metric-sub"
                    data-testid="anomaly-filter-metric"
                    value={parsedFilters.metricId}
                    onChange={(e) =>
                      commitFilters({
                        ...parsedFilters,
                        metricId: e.target.value as
                          | AnomalyMetricId
                          | "ALL",
                        eventId: "",
                      })
                    }
                    className="h-8 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value="ALL">Mọi chỉ số</option>
                    <option value="revenue">Doanh thu</option>
                    <option value="order_count">Số đơn hàng</option>
                    <option value="quantity">Sản lượng bán</option>
                  </select>
                </div>
              ) : null}

              <div className="space-y-1">
                <label
                  htmlFor="anomaly-filter-severity"
                  className="block text-xs font-medium text-text-secondary"
                >
                  Mức độ ưu tiên
                </label>
                <select
                  id="anomaly-filter-severity"
                  data-testid="anomaly-filter-severity"
                  value={parsedFilters.severity}
                  onChange={(e) =>
                    commitFilters({
                      ...parsedFilters,
                      severity: e.target.value as AnomalySeverity | "ALL",
                      eventId: "",
                    })
                  }
                  className="h-8 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <option value="ALL">Tất cả mức độ</option>
                  <option value="HIGH">Mức cao</option>
                  <option value="MEDIUM">Mức trung bình</option>
                  <option value="LOW">Mức theo dõi</option>
                </select>
              </div>

              <div className="space-y-1">
                <label
                  htmlFor="anomaly-filter-direction"
                  className="block text-xs font-medium text-text-secondary"
                >
                  Chiều biến động
                </label>
                <select
                  id="anomaly-filter-direction"
                  data-testid="anomaly-filter-direction"
                  value={parsedFilters.direction}
                  onChange={(e) =>
                    commitFilters({
                      ...parsedFilters,
                      direction: e.target.value as AnomalyDirection | "ALL",
                      eventId: "",
                    })
                  }
                  className="h-8 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <option value="ALL">Tất cả chiều</option>
                  <option value="SPIKE">Tăng đột biến</option>
                  <option value="DROP">Giảm đột biến</option>
                  <option value="MISMATCH">Lệch cấu trúc đa biến</option>
                </select>
              </div>

              <div className="space-y-1">
                <label
                  htmlFor="anomaly-filter-feedback"
                  className="block text-xs font-medium text-text-secondary"
                >
                  Phản hồi người dùng
                </label>
                <select
                  id="anomaly-filter-feedback"
                  data-testid="anomaly-filter-feedback"
                  value={parsedFilters.feedbackFilter}
                  onChange={(e) =>
                    commitFilters({
                      ...parsedFilters,
                      feedbackFilter: e.target
                        .value as AnomalyFilterState["feedbackFilter"],
                      eventId: "",
                    })
                  }
                  className="h-8 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <option value="ALL">Tất cả trạng thái</option>
                  <option value="UNREVIEWED">Chưa đánh giá</option>
                  <option value="CONFIRMED_ANOMALY">
                    Đúng bất thường vận hành
                  </option>
                  <option value="KNOWN_BUSINESS_EVENT">
                    Sự kiện kinh doanh đã biết
                  </option>
                  <option value="FALSE_ALARM">Báo động nhầm</option>
                  <option value="DATA_QUALITY_ISSUE">
                    Ảnh hưởng từ dữ liệu nguồn
                  </option>
                </select>
              </div>
            </div>
          ) : null}
        </CardContent>
      </Card>

      {parsedFilters.view === "events" ? (
        <>
          {/* Summary Strip */}
          {overviewStatus === "loading" && !overview ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <Skeleton className="h-24 rounded-xl" />
              <Skeleton className="h-24 rounded-xl" />
              <Skeleton className="h-24 rounded-xl" />
              <Skeleton className="h-24 rounded-xl" />
            </div>
          ) : overview ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <Card>
                <CardContent className="space-y-1 p-4">
                  <p className="text-xs font-medium text-text-secondary">
                    Sự kiện trên phạm vi lọc
                  </p>
                  <p className="text-2xl font-bold text-on-surface tabular-nums">
                    {formatNumberVi(overview.counts.total_events)}
                  </p>
                  <p className="text-xs text-text-muted">
                    {overview.store_period_start && overview.store_period_end
                      ? `Kỳ quan sát: ${formatDateVi(overview.store_period_start)} – ${formatDateVi(overview.store_period_end)}`
                      : "Tổng hợp theo bộ lọc hiện hành"}
                  </p>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="space-y-1 p-4">
                  <p className="text-xs font-medium text-text-secondary">
                    Mức độ cao cần rà soát trước
                  </p>
                  <p className="text-2xl font-bold text-danger-text tabular-nums">
                    {formatNumberVi(overview.counts.high_severity_count)}
                  </p>
                  <p className="text-xs text-text-muted tabular-nums">
                    Trung bình:{" "}
                    {formatNumberVi(overview.counts.medium_severity_count)} ·
                    Theo dõi:{" "}
                    {formatNumberVi(overview.counts.low_severity_count)}
                  </p>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="space-y-1 p-4">
                  <p className="text-xs font-medium text-text-secondary">
                    Phân loại chiều biến động
                  </p>
                  <p className="text-2xl font-bold text-primary tabular-nums">
                    +{formatNumberVi(overview.counts.spike_count)} / -
                    {formatNumberVi(overview.counts.drop_count)}
                  </p>
                  <p className="text-xs text-text-muted tabular-nums">
                    Tăng đột biến / Giảm đột biến · Lệch đa biến:{" "}
                    {formatNumberVi(overview.counts.mismatch_count)}
                  </p>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="space-y-1 p-4">
                  <p className="text-xs font-medium text-text-secondary">
                    Trạng thái xác nhận thực tế
                  </p>
                  <p className="text-2xl font-bold text-warning-text tabular-nums">
                    {formatNumberVi(overview.counts.unreviewed_count)} chờ duyệt
                  </p>
                  <p className="text-xs text-text-muted tabular-nums">
                    Đúng bất thường:{" "}
                    {formatNumberVi(overview.counts.confirmed_count)} · Báo
                    nhầm: {formatNumberVi(overview.counts.false_alarm_count)}
                  </p>
                </CardContent>
              </Card>
            </div>
          ) : null}

          {/* Master-Detail Events Workspace */}
          {overviewStatus === "error" ? (
            <Card>
              <CardContent className="flex flex-col items-center justify-center gap-3 px-6 py-12 text-center">
                <AlertTriangle
                  className="h-8 w-8 text-danger-text"
                  aria-hidden="true"
                />
                <p className="text-sm font-medium text-on-surface">
                  {overviewError}
                </p>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => void loadOverview(parsedFilters, true)}
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Thử tải lại</span>
                </Button>
              </CardContent>
            </Card>
          ) : overviewStatus === "loading" && !overview ? (
            <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
              <Skeleton className="h-[520px] rounded-xl xl:col-span-5" />
              <Skeleton className="h-[520px] rounded-xl xl:col-span-7" />
            </div>
          ) : !overview || overview.items.length === 0 ? (
            <Card>
              <CardContent className="flex flex-col items-center justify-center gap-2.5 px-6 py-14 text-center">
                <Filter
                  className="h-9 w-9 text-text-muted"
                  strokeWidth={1.5}
                  aria-hidden="true"
                />
                <p className="text-sm font-semibold text-on-surface">
                  Không có sự kiện bất thường nào khớp điều kiện lọc hiện tại
                </p>
                <p className="max-w-md text-xs text-text-secondary">
                  Dữ liệu trong phạm vi chọn đang vận hành trong dải kỳ vọng mùa
                  vụ bình thường hoặc các ngày thiếu dữ liệu đã được cách ly an
                  toàn.
                </p>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() =>
                    commitFilters({
                      view: "events",
                      scopeType: isScopedUser ? "location" : "ALL",
                      category: "",
                      productId: "",
                      locationId: "",
                      metricId: "ALL",
                      severity: "ALL",
                      direction: "ALL",
                      feedbackFilter: "ALL",
                      eventId: "",
                    })
                  }
                >
                  <span>Đặt lại bộ lọc</span>
                </Button>
              </CardContent>
            </Card>
          ) : (
            <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12">
              {/* Left List */}
              <Card className="xl:col-span-5">
                <CardHeader className="pb-3">
                  <CardTitle className="text-base">
                    Danh sách sự kiện phát hiện (
                    {formatNumberVi(overview.items.length)})
                  </CardTitle>
                  <CardDescription>
                    Chọn một sự kiện để xem biểu đồ đối chiếu kỳ vọng, bằng
                    chứng số liệu và gửi xác nhận.
                  </CardDescription>
                </CardHeader>
                <CardContent className="max-h-[680px] space-y-2.5 overflow-y-auto pr-2">
                  {overview.items.map((item) => {
                    const isSelected = item.event_id === activeEventId;
                    return (
                      <button
                        key={item.event_id}
                        type="button"
                        data-testid={`anomaly-event-row-${item.event_id}`}
                        onClick={() => handleSelectEvent(item)}
                        className={cn(
                          "w-full cursor-pointer rounded-xl border p-3.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                          isSelected
                            ? "border-primary bg-primary-soft/35 shadow-xs"
                            : "border-border bg-surface hover:bg-surface-subtle",
                        )}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Badge
                              variant={mapSeverityBadgeVariant(item.severity)}
                            >
                              {item.severity_label_vi}
                            </Badge>
                            <Badge variant="default">
                              {item.metric_label_vi}
                            </Badge>
                            {item.feedback ? (
                              <Badge
                                variant={
                                  item.feedback.verdict === "FALSE_ALARM"
                                    ? "neutral"
                                    : "teal"
                                }
                              >
                                {item.feedback.verdict_label_vi}
                              </Badge>
                            ) : (
                              <Badge variant="warning">Chờ duyệt</Badge>
                            )}
                          </div>
                          <span className="text-[11px] font-medium text-text-muted tabular-nums">
                            {formatDateVi(item.peak_date)}
                            {item.duration_days > 1
                              ? ` (${formatNumberVi(item.duration_days)} ngày)`
                              : ""}
                          </span>
                        </div>

                        <p className="mt-2 text-xs font-semibold text-on-surface">
                          {item.headline_vi}
                        </p>

                        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs">
                          <span
                            className={cn(
                              "inline-flex items-center gap-1 font-semibold tabular-nums",
                              item.direction === "SPIKE"
                                ? "text-primary"
                                : item.direction === "DROP"
                                  ? "text-danger-text"
                                  : "text-warning-text",
                            )}
                          >
                            {item.direction === "SPIKE" ? (
                              <ArrowUpRight
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                            ) : item.direction === "DROP" ? (
                              <ArrowDownRight
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                            ) : (
                              <Sparkles
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                            )}
                            <span>
                              {formatSignedAnomalyDeltaVi(
                                item.impact_delta,
                                item.unit_code,
                                item.impact_pct,
                              )}
                            </span>
                          </span>
                          <span className="text-[11px] text-text-muted tabular-nums">
                            Điểm lệch: {item.anomaly_score.toFixed(2)} / ngưỡng{" "}
                            {item.calibrated_threshold.toFixed(2)}
                          </span>
                        </div>
                      </button>
                    );
                  })}
                </CardContent>
              </Card>

              {/* Right Detail Drawer / Panel */}
              <Card
                className="xl:col-span-7"
                data-testid="anomaly-event-detail-panel"
              >
                {detailStatus === "loading" && !selectedDetail ? (
                  <CardContent className="space-y-4 py-6">
                    <Skeleton className="h-8 w-2/3 rounded" />
                    <Skeleton className="h-64 w-full rounded-xl" />
                    <Skeleton className="h-36 w-full rounded-xl" />
                  </CardContent>
                ) : detailStatus === "error" ? (
                  <CardContent className="flex flex-col items-center justify-center gap-3 py-12 text-center">
                    <AlertTriangle
                      className="h-7 w-7 text-danger-text"
                      aria-hidden="true"
                    />
                    <p className="text-sm text-on-surface">{detailError}</p>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => void loadEventDetail(activeEventId)}
                    >
                      <span>Thử lại</span>
                    </Button>
                  </CardContent>
                ) : selectedDetail ? (
                  <>
                    <CardHeader className="space-y-2 border-b border-border pb-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge
                            variant={mapSeverityBadgeVariant(
                              selectedDetail.severity,
                            )}
                          >
                            {selectedDetail.severity_label_vi}
                          </Badge>
                          <Badge variant="default">
                            {selectedDetail.anomaly_kind_label_vi}
                          </Badge>
                          <Badge variant="neutral">
                            {selectedDetail.detector_method_label_vi}
                          </Badge>
                        </div>

                        <div className="flex flex-wrap items-center gap-3">
                          <Link
                            href={buildCreateTaskHref({
                              title: `Xử lý bất thường: ${selectedDetail.headline_vi}`,
                              sourcePath: `/decisions?tab=anomalies&event_id=${encodeURIComponent(selectedDetail.event_id)}`,
                              sourceModule: "ANOMALY",
                              locationId: selectedDetail.location_id,
                            })}
                            className="text-xs font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                          >
                            Giao việc xử lý →
                          </Link>
                          {!embedded ? (
                            <Link
                              href="/decisions"
                              className="text-xs font-medium text-text-secondary hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                            >
                              Mở Hỗ trợ quyết định →
                            </Link>
                          ) : null}
                        </div>
                      </div>

                      <CardTitle className="text-base leading-snug">
                        {selectedDetail.headline_vi}
                      </CardTitle>
                      <CardDescription className="text-xs leading-relaxed">
                        {selectedDetail.summary_vi}
                      </CardDescription>
                    </CardHeader>

                    <CardContent className="space-y-5 pt-4">
                      {/* Key Numbers */}
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                        <div className="rounded-lg border border-border bg-surface-subtle p-3">
                          <p className="text-[11px] text-text-secondary">
                            Thực tế ngày cao điểm (
                            {formatDateVi(selectedDetail.peak_date)})
                          </p>
                          <p className="mt-1 text-sm font-bold text-on-surface tabular-nums">
                            {formatAnomalyValueByUnitVi(
                              selectedDetail.observed_value,
                              selectedDetail.unit_code,
                            )}
                          </p>
                        </div>
                        <div className="rounded-lg border border-border bg-surface-subtle p-3">
                          <p className="text-[11px] text-text-secondary">
                            Mức kỳ vọng mùa vụ nhân quả
                          </p>
                          <p className="mt-1 text-sm font-bold text-secondary tabular-nums">
                            {formatAnomalyValueByUnitVi(
                              selectedDetail.expected_value,
                              selectedDetail.unit_code,
                            )}
                          </p>
                        </div>
                        <div className="rounded-lg border border-border bg-surface-subtle p-3">
                          <p className="text-[11px] text-text-secondary">
                            Chênh lệch lũy kế cả đợt (
                            {formatNumberVi(selectedDetail.duration_days)} ngày)
                          </p>
                          <p
                            className={cn(
                              "mt-1 text-sm font-bold tabular-nums",
                              selectedDetail.cumulative_impact_delta >= 0
                                ? "text-primary"
                                : "text-danger-text",
                            )}
                          >
                            {formatSignedAnomalyDeltaVi(
                              selectedDetail.cumulative_impact_delta,
                              selectedDetail.unit_code,
                              selectedDetail.impact_pct,
                            )}
                          </p>
                        </div>
                      </div>

                      {/* Context Series Chart */}
                      <div className="space-y-2">
                        <p className="text-xs font-semibold text-on-surface">
                          Diễn biến thực tế đối chiếu vùng kỳ vọng bình thường
                        </p>
                        {!isClient || contextChartData.length === 0 ? (
                          <Skeleton className="h-[230px] w-full rounded-lg" />
                        ) : (
                          <div className="h-[230px] w-full rounded-lg border border-border bg-surface p-2">
                            <ResponsiveContainer
                              width="100%"
                              height="100%"
                              minWidth={0}
                            >
                              <ComposedChart
                                data={contextChartData}
                                margin={{
                                  top: 10,
                                  right: 12,
                                  left: 4,
                                  bottom: 4,
                                }}
                              >
                                <CartesianGrid
                                  strokeDasharray="3 3"
                                  vertical={false}
                                  stroke="#DCE5EF"
                                />
                                <XAxis
                                  dataKey="date"
                                  tickFormatter={(d: string) =>
                                    formatDateVi(d).slice(0, 5)
                                  }
                                  tick={{ fill: "#526177", fontSize: 11 }}
                                  axisLine={{ stroke: "#DCE5EF" }}
                                  tickLine={false}
                                />
                                <YAxis
                                  tickFormatter={(v: number) =>
                                    selectedDetail.unit_code === "VND"
                                      ? formatCompactVnd(v)
                                      : formatNumberVi(v)
                                  }
                                  tick={{ fill: "#526177", fontSize: 11 }}
                                  axisLine={false}
                                  tickLine={false}
                                  width={58}
                                />
                                <Tooltip
                                  formatter={(val, name) => {
                                    if (Array.isArray(val)) {
                                      return [
                                        `${formatAnomalyValueByUnitVi(Number(val[0] ?? 0), selectedDetail.unit_code)} – ${formatAnomalyValueByUnitVi(Number(val[1] ?? 0), selectedDetail.unit_code)}`,
                                        "Vùng bình thường",
                                      ];
                                    }
                                    return [
                                      formatAnomalyValueByUnitVi(
                                        Number(val ?? 0),
                                        selectedDetail.unit_code,
                                      ),
                                      name === "observedValue"
                                        ? "Thực tế"
                                        : "Kỳ vọng mùa vụ",
                                    ];
                                  }}
                                  labelFormatter={(label) =>
                                    `Ngày ${formatDateVi(String(label ?? ""))}`
                                  }
                                />
                                <Area
                                  type="monotone"
                                  dataKey="normalBand"
                                  stroke="none"
                                  fill="#0F766E"
                                  fillOpacity={0.14}
                                  isAnimationActive={false}
                                />
                                <Line
                                  type="monotone"
                                  dataKey="expectedValue"
                                  stroke="#0F766E"
                                  strokeWidth={1.75}
                                  strokeDasharray="4 4"
                                  dot={false}
                                  isAnimationActive={false}
                                />
                                <Line
                                  type="monotone"
                                  dataKey="observedValue"
                                  stroke="#1E40AF"
                                  strokeWidth={2.25}
                                  dot={{ r: 3, fill: "#1E40AF" }}
                                  connectNulls={false}
                                  isAnimationActive={false}
                                />
                                {contextChartData
                                  .filter(
                                    (pt) =>
                                      pt.isEpisodeDay &&
                                      pt.observedValue !== null,
                                  )
                                  .map((pt) => (
                                    <ReferenceDot
                                      key={pt.date}
                                      x={pt.date}
                                      y={pt.observedValue as number}
                                      r={5.5}
                                      fill="#DC2626"
                                      stroke="#FFFFFF"
                                      strokeWidth={2}
                                    />
                                  ))}
                              </ComposedChart>
                            </ResponsiveContainer>
                          </div>
                        )}
                      </div>

                      {/* Evidence & Operational Inspection Suggestions */}
                      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                        <div className="space-y-2 rounded-xl border border-border p-3.5">
                          <h3 className="text-xs font-semibold text-on-surface">
                            Bằng chứng số liệu đối chứng
                          </h3>
                          <ul className="space-y-2.5 text-xs">
                            {selectedDetail.evidence_items.map((ev, idx) => (
                              <li key={idx} className="space-y-0.5">
                                <div className="flex flex-wrap items-center justify-between gap-1">
                                  <span className="font-medium text-text-secondary">
                                    {ev.label_vi}:
                                  </span>
                                  <span className="font-semibold text-on-surface tabular-nums">
                                    {ev.value_vi}
                                  </span>
                                </div>
                                <p className="text-[11px] text-text-muted">
                                  {ev.detail_vi}
                                </p>
                              </li>
                            ))}
                          </ul>
                        </div>

                        <div className="space-y-2 rounded-xl border border-border p-3.5">
                          <h3 className="inline-flex items-center gap-1.5 text-xs font-semibold text-on-surface">
                            <ClipboardCheck
                              className="h-4 w-4 text-primary"
                              aria-hidden="true"
                            />
                            <span>Gợi ý kiểm tra vận hành</span>
                          </h3>
                          <ul className="list-disc space-y-1.5 pl-4 text-xs text-text-secondary">
                            {selectedDetail.inspection_suggestions.map(
                              (s, idx) => (
                                <li key={idx}>{s}</li>
                              ),
                            )}
                          </ul>
                        </div>
                      </div>

                      {/* Guardrail Note */}
                      <div className="flex items-start gap-2 rounded-lg border border-border bg-neutral px-3 py-2.5 text-xs text-text-secondary">
                        <Info
                          className="mt-0.5 h-4 w-4 shrink-0 text-primary"
                          aria-hidden="true"
                        />
                        <span>{selectedDetail.guardrail_note_vi}</span>
                      </div>

                      {/* Human Feedback Section */}
                      <div
                        className="rounded-xl border border-border bg-surface-subtle/60 p-4"
                        data-testid="anomaly-feedback-section"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <h3 className="text-xs font-semibold text-on-surface">
                            Xác nhận thực tế & Đánh giá báo động nhầm
                          </h3>
                          {selectedDetail.feedback ? (
                            <span className="text-[11px] text-text-muted">
                              Cập nhật gần nhất:{" "}
                              <strong>
                                {selectedDetail.feedback.verdict_label_vi}
                              </strong>
                              {selectedDetail.feedback.actor_username
                                ? ` bởi ${selectedDetail.feedback.actor_username}`
                                : ""}{" "}
                              (
                              {formatDateTimeVi(
                                selectedDetail.feedback.updated_at,
                              )}
                              )
                            </span>
                          ) : (
                            <span className="text-[11px] text-text-muted">
                              Chưa có xác nhận từ người phụ trách
                            </span>
                          )}
                        </div>

                        {canSubmitFeedback ? (
                          <form
                            onSubmit={(e) => void handleSubmitFeedback(e)}
                            className="mt-3 space-y-3"
                          >
                            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                              {FEEDBACK_VERDICT_OPTIONS.map((opt) => (
                                <button
                                  key={opt.value}
                                  type="button"
                                  data-testid={`feedback-verdict-${opt.value}`}
                                  onClick={() => setSelectedVerdict(opt.value)}
                                  className={cn(
                                    "cursor-pointer rounded-lg border p-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                                    selectedVerdict === opt.value
                                      ? "border-primary bg-surface shadow-xs"
                                      : "border-border bg-surface/60 hover:bg-surface",
                                  )}
                                >
                                  <p className="text-xs font-semibold text-on-surface">
                                    {opt.label}
                                  </p>
                                  <p className="mt-0.5 text-[11px] text-text-muted">
                                    {opt.hint}
                                  </p>
                                </button>
                              ))}
                            </div>

                            <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
                              <input
                                type="text"
                                data-testid="anomaly-feedback-note-input"
                                value={feedbackNote}
                                onChange={(e) =>
                                  setFeedbackNote(e.target.value)
                                }
                                maxLength={500}
                                placeholder="Ghi chú bối cảnh thực tế tại cửa hàng hoặc chiến dịch (không bắt buộc)..."
                                aria-label="Ghi chú phản hồi sự kiện bất thường"
                                className="h-9 flex-1 rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                              />
                              <Button
                                type="submit"
                                size="sm"
                                disabled={feedbackBusy}
                                data-testid="anomaly-feedback-submit-btn"
                              >
                                <CheckCircle2
                                  className="h-3.5 w-3.5"
                                  aria-hidden="true"
                                />
                                <span>
                                  {feedbackBusy
                                    ? "Đang lưu..."
                                    : "Lưu xác nhận"}
                                </span>
                              </Button>
                            </div>

                            {feedbackNotice ? (
                              <div
                                role={
                                  feedbackNotice.kind === "error"
                                    ? "alert"
                                    : "status"
                                }
                                data-testid="anomaly-feedback-notice"
                                className={cn(
                                  "rounded-lg border px-3 py-2 text-xs font-medium",
                                  feedbackNotice.kind === "error"
                                    ? "border-danger-border bg-danger-bg text-danger-text"
                                    : "border-success-border bg-success-bg text-success-text",
                                )}
                              >
                                {feedbackNotice.text}
                              </div>
                            ) : null}
                          </form>
                        ) : (
                          <p className="mt-2 text-xs text-text-secondary">
                            Vai trò người xem có thể tra cứu toàn bộ bằng chứng
                            và kết quả xác nhận; quyền gửi nhãn phản hồi dành
                            cho chuyên viên phân tích, quản lý và quản trị viên.
                          </p>
                        )}
                      </div>
                    </CardContent>
                  </>
                ) : null}
              </Card>
            </div>
          )}
        </>
      ) : (
        /* Evaluation & Detector Governance View */
        <div className="space-y-6" data-testid="anomalies-evaluation-panel">
          {evalStatus === "error" ? (
            <Card>
              <CardContent className="flex flex-col items-center justify-center gap-3 py-12 text-center">
                <AlertTriangle
                  className="h-8 w-8 text-danger-text"
                  aria-hidden="true"
                />
                <p className="text-sm font-medium text-on-surface">
                  {evalError}
                </p>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => void loadEvaluation(true)}
                >
                  <span>Thử lại</span>
                </Button>
              </CardContent>
            </Card>
          ) : evalStatus === "loading" && !evalProjection ? (
            <div className="space-y-4">
              <Skeleton className="h-36 w-full rounded-xl" />
              <Skeleton className="h-72 w-full rounded-xl" />
            </div>
          ) : evalProjection ? (
            <>
              {/* Empirical Feedback & Policy Management Row */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
                <Card className="lg:col-span-6">
                  <CardHeader className="pb-2">
                    <CardTitle className="text-base">
                      Thống kê phản hồi thực tế từ người dùng
                    </CardTitle>
                    <CardDescription>
                      {evalProjection.empiricalFeedback.note_vi}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="grid grid-cols-2 gap-3 text-xs">
                    <div className="rounded-lg border border-border bg-surface-subtle p-3">
                      <p className="text-text-secondary">
                        Tỷ lệ xác nhận hợp lệ
                      </p>
                      <p className="mt-1 text-lg font-bold text-success-text tabular-nums">
                        {formatRatePercentVi(
                          evalProjection.empiricalFeedback.empirical_precision,
                        )}
                      </p>
                      <p className="text-[11px] text-text-muted tabular-nums">
                        Đúng bất thường:{" "}
                        {formatNumberVi(
                          evalProjection.empiricalFeedback
                            .confirmed_anomaly_count,
                        )}{" "}
                        · Sự kiện biết trước:{" "}
                        {formatNumberVi(
                          evalProjection.empiricalFeedback
                            .known_business_event_count,
                        )}
                      </p>
                    </div>
                    <div className="rounded-lg border border-border bg-surface-subtle p-3">
                      <p className="text-text-secondary">
                        Tỷ lệ báo động nhầm thực tế
                      </p>
                      <p className="mt-1 text-lg font-bold text-warning-text tabular-nums">
                        {formatRatePercentVi(
                          evalProjection.empiricalFeedback
                            .empirical_false_alarm_rate,
                        )}
                      </p>
                      <p className="text-[11px] text-text-muted tabular-nums">
                        Báo nhầm:{" "}
                        {formatNumberVi(
                          evalProjection.empiricalFeedback.false_alarm_count,
                        )}{" "}
                        · Nguồn dữ liệu:{" "}
                        {formatNumberVi(
                          evalProjection.empiricalFeedback
                            .data_quality_issue_count,
                        )}
                      </p>
                    </div>
                  </CardContent>
                </Card>

                <Card className="lg:col-span-6">
                  <CardHeader className="pb-2">
                    <CardTitle className="inline-flex items-center gap-2 text-base">
                      <SlidersHorizontal
                        className="h-4 w-4 text-primary"
                        aria-hidden="true"
                      />
                      <span>Chính sách độ nhạy & Phiên bản bộ dò</span>
                    </CardTitle>
                    <CardDescription>
                      Điều chỉnh mức độ nhạy và trần tỷ lệ báo nhầm mục tiêu
                      trên tập hiệu chuẩn.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    {canManageAnomalies ? (
                      <form
                        onSubmit={(e) => void handleSavePolicy(e)}
                        className="space-y-3"
                        data-testid="anomaly-policy-form"
                      >
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                          <div className="space-y-1">
                            <label
                              htmlFor="anomaly-policy-sensitivity"
                              className="block text-xs font-medium text-text-secondary"
                            >
                              Chế độ độ nhạy
                            </label>
                            <select
                              id="anomaly-policy-sensitivity"
                              data-testid="anomaly-policy-sensitivity-select"
                              value={
                                policySensitivity ??
                                evalProjection.sensitivityMode
                              }
                              onChange={(e) =>
                                setPolicySensitivity(
                                  e.target.value as AnomalySensitivityMode,
                                )
                              }
                              className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            >
                              <option value="CONSERVATIVE">
                                Thận trọng (ưu tiên hạn chế báo nhầm)
                              </option>
                              <option value="BALANCED">
                                Cân bằng (tiêu chuẩn vận hành)
                              </option>
                              <option value="SENSITIVE">
                                Nhạy cao (bắt sớm biến động vừa)
                              </option>
                            </select>
                          </div>

                          <div className="space-y-1">
                            <label
                              htmlFor="anomaly-policy-far"
                              className="block text-xs font-medium text-text-secondary"
                            >
                              Trần tỷ lệ báo nhầm (%)
                            </label>
                            <input
                              id="anomaly-policy-far"
                              type="number"
                              step="0.5"
                              min="0.5"
                              max="25"
                              value={policyFarPct}
                              onChange={(e) => setPolicyFarPct(e.target.value)}
                              className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            />
                          </div>
                        </div>

                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          <Button
                            type="submit"
                            size="sm"
                            disabled={manageBusy}
                            data-testid="anomaly-save-policy-btn"
                          >
                            <span>
                              {manageBusy
                                ? "Đang áp dụng..."
                                : "Lưu & Hiệu chuẩn lại"}
                            </span>
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={manageBusy}
                            data-testid="anomaly-trigger-scan-btn"
                            onClick={() => void handleTriggerManualScan()}
                          >
                            <RefreshCw
                              className="h-3.5 w-3.5"
                              aria-hidden="true"
                            />
                            <span>Quét lại phiên hiện hành</span>
                          </Button>
                        </div>

                        {manageNotice ? (
                          <div
                            role={
                              manageNotice.kind === "error" ? "alert" : "status"
                            }
                            data-testid="anomaly-manage-notice"
                            className={cn(
                              "rounded-lg border px-3 py-2 text-xs font-medium",
                              manageNotice.kind === "error"
                                ? "border-danger-border bg-danger-bg text-danger-text"
                                : "border-success-border bg-success-bg text-success-text",
                            )}
                          >
                            {manageNotice.text}
                          </div>
                        ) : null}
                      </form>
                    ) : (
                      <div className="rounded-lg border border-border bg-surface-subtle p-3 text-xs text-text-secondary">
                        Chế độ đang áp dụng:{" "}
                        <strong className="text-on-surface">
                          {evalProjection.sensitivityLabelVi}
                        </strong>{" "}
                        (trần báo nhầm mục tiêu{" "}
                        {formatRatePercentVi(
                          evalProjection.maxCalibrationFalseAlertRate,
                        )}
                        ). Quyền thay đổi chính sách toàn chuỗi dành cho quản lý
                        và quản trị viên toàn hệ thống.
                      </div>
                    )}
                  </CardContent>
                </Card>
              </div>

              {/* Method Comparison Table */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">
                    Đối sánh các phương pháp dò với phương pháp đối chứng mùa vụ
                  </CardTitle>
                  <CardDescription>
                    Ngưỡng phát hiện được khóa cố định từ tập hiệu chuẩn trung
                    gian trước khi đo độ chuẩn xác, tỷ lệ báo nhầm và độ trễ
                    phát hiện trên tập kiểm tra độc lập.
                  </CardDescription>
                </CardHeader>
                <CardContent className="overflow-x-auto">
                  <table
                    className="w-full min-w-[760px] border-collapse text-left text-xs"
                    data-testid="anomaly-method-comparison-table"
                  >
                    <thead>
                      <tr className="border-b border-border text-text-secondary">
                        <th className="py-2.5 pr-3 font-semibold">
                          Phương pháp dò
                        </th>
                        <th className="px-3 py-2.5 text-right font-semibold">
                          Ngưỡng hiệu chuẩn
                        </th>
                        <th className="px-3 py-2.5 text-right font-semibold">
                          Độ chuẩn xác (kiểm tra độc lập)
                        </th>
                        <th className="px-3 py-2.5 text-right font-semibold">
                          Độ phủ phát hiện
                        </th>
                        <th className="px-3 py-2.5 text-right font-semibold">
                          Điểm cân bằng F1
                        </th>
                        <th className="px-3 py-2.5 text-right font-semibold">
                          Tỷ lệ báo nhầm ngày thường
                        </th>
                        <th className="px-3 py-2.5 text-right font-semibold">
                          Độ trễ phát hiện
                        </th>
                        <th className="pl-3 py-2.5 text-right font-semibold">
                          Báo nhầm khi thiếu dữ liệu
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {evalProjection.methods.map((m) => (
                        <tr
                          key={m.detectorMethod}
                          className={cn(
                            m.isSelectedChampion && "bg-primary-soft/25",
                          )}
                        >
                          <td className="py-3 pr-3">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="font-semibold text-on-surface">
                                {m.labelVi}
                              </span>
                              {m.isSelectedChampion ? (
                                <Badge variant="teal">Đang áp dụng</Badge>
                              ) : null}
                              {m.isBaselineReference ? (
                                <Badge variant="neutral">Mốc đối chứng</Badge>
                              ) : null}
                            </div>
                          </td>
                          <td className="px-3 py-3 text-right font-medium tabular-nums">
                            {m.calibratedThreshold.toFixed(2)}
                          </td>
                          <td className="px-3 py-3 text-right font-semibold text-on-surface tabular-nums">
                            {formatRatePercentVi(m.independentPrecision)}
                          </td>
                          <td className="px-3 py-3 text-right tabular-nums">
                            {formatRatePercentVi(m.independentRecall)}
                          </td>
                          <td className="px-3 py-3 text-right font-semibold text-primary tabular-nums">
                            {formatRatePercentVi(m.independentF1)}
                          </td>
                          <td className="px-3 py-3 text-right tabular-nums">
                            {formatRatePercentVi(m.independentFalseAlertRate)}
                          </td>
                          <td className="px-3 py-3 text-right tabular-nums">
                            {formatDelayDaysVi(m.independentDelayDays)}
                          </td>
                          <td className="pl-3 py-3 text-right font-semibold text-success-text tabular-nums">
                            {formatRatePercentVi(m.outageFalseDropRate)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </CardContent>
              </Card>

              {/* Collapsible Technical Protocol, Scenario Breakdown & Run History */}
              <details className="rounded-xl border border-border bg-surface px-4 py-3 text-xs">
                <summary className="cursor-pointer font-semibold text-on-surface select-none">
                  Chi tiết phương pháp hiệu chuẩn, kịch bản kiểm định &amp; lịch sử phiên dò
                </summary>
                <div className="mt-3 space-y-4 border-t border-border pt-3">
                  <div className="space-y-1.5 text-text-secondary">
                    <p>{evalProjection.thresholdSelectionRuleVi}</p>
                    <p>{evalProjection.leakageGuardSummaryVi}</p>
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <Badge variant="neutral">
                        Khởi động: {formatNumberVi(evalProjection.warmupDays)} ngày
                      </Badge>
                      <Badge variant="neutral">
                        Huấn luyện nền: {formatNumberVi(evalProjection.trainDays)} ngày
                      </Badge>
                      <Badge variant="teal">
                        Hiệu chuẩn ngưỡng:{" "}
                        {formatNumberVi(evalProjection.calibrationDays)} ngày
                      </Badge>
                      <Badge variant="default">
                        Kiểm tra độc lập:{" "}
                        {formatNumberVi(evalProjection.independentTestDays)} ngày
                      </Badge>
                    </div>
                  </div>

                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[540px] border-collapse text-left text-xs">
                      <thead>
                        <tr className="border-b border-border text-text-secondary">
                          <th className="py-2 pr-3 font-semibold">Kịch bản</th>
                          <th className="px-2 py-2 font-semibold">Tập đo</th>
                          <th className="px-2 py-2 text-right font-semibold">
                            Bắt trúng
                          </th>
                          <th className="px-2 py-2 text-right font-semibold">
                            Báo nhầm
                          </th>
                          <th className="pl-2 py-2 text-right font-semibold">
                            Độ trễ
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {evalProjection.scenarios
                          .filter((s) => s.isIndependentSplit)
                          .map((s) => (
                            <tr key={`${s.splitLabelVi}-${s.scenarioCode}`}>
                              <td className="py-2 pr-3">
                                <p className="font-medium text-on-surface">
                                  {s.scenarioLabelVi}
                                </p>
                                <p className="text-[11px] text-text-muted">
                                  {s.noteVi}
                                </p>
                              </td>
                              <td className="px-2 py-2">
                                <Badge variant="neutral">{s.splitLabelVi}</Badge>
                              </td>
                              <td className="px-2 py-2 text-right tabular-nums">
                                {formatNumberVi(s.detectedEpisodes)}/
                                {formatNumberVi(s.injectedEpisodes)}
                              </td>
                              <td className="px-2 py-2 text-right tabular-nums">
                                {formatNumberVi(s.falseBusinessDropAlerts)}
                              </td>
                              <td className="pl-2 py-2 text-right tabular-nums">
                                {formatDelayDaysVi(s.meanDelayDays)}
                              </td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                  </div>

                  <div className="space-y-2 border-t border-border pt-3">
                    <p className="font-semibold text-on-surface">
                      Lịch sử phiên chạy bộ dò gần đây
                    </p>
                    <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      {evalProjection.recentRuns.slice(0, 4).map((run) => (
                        <li
                          key={run.detectorRunId}
                          title={`Mã phiên dò: ${run.detectorRunId}`}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border px-3 py-2"
                        >
                          <div>
                            <p className="font-medium text-on-surface">
                              {run.championLabelVi}
                            </p>
                            <p className="text-[11px] text-text-muted tabular-nums">
                              {formatDateTimeVi(run.createdAt)} ·{" "}
                              {formatNumberVi(run.detectedEventsCount)} sự kiện
                            </p>
                          </div>
                          <Badge
                            variant={
                              run.lifecycleStatus === "ACTIVE"
                                ? "teal"
                                : "neutral"
                            }
                          >
                            {run.lifecycleStatus === "ACTIVE"
                              ? "Đang hiệu lực"
                              : "Đã thay thế"}
                          </Badge>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </details>
            </>
          ) : null}
        </div>
      )}
    </div>
  );
}
