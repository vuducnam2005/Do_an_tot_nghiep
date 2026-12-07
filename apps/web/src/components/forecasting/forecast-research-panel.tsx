"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import {
  AlertCircle,
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  ChevronDown,
  GitMerge,
  Info,
  Layers,
  RefreshCw,
  Save,
  ShieldCheck,
  SlidersHorizontal,
} from "lucide-react";
import {
  Area,
  Bar,
  BarChart,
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
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchForecastResearchWorkspace,
  triggerForecastResearchRun,
} from "@/lib/api/client";
import { formatDateVi, formatNumberVi } from "@/lib/formatters/retail";
import {
  formatUserFacingError,
  sanitizeBusinessNote,
} from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  ExperimentTrackCode,
  ForecastHorizon,
  ForecastResearchWorkspaceResponse,
  ForecastScopeType,
  ForecastTargetMetric,
  HierarchyLevelCode,
  SegmentDimensionCode,
} from "@/types/forecasting";
import {
  cleanAcademicForecastLabelVi,
  formatCoveragePercent,
  formatForecastAxisTickVi,
  formatForecastMinusActualBiasPctVi,
  formatForecastValueVi,
  formatWapePercent,
  mapSegmentBiasBadgeDisplayVi,
  mapValidationBadgeDisplayVi,
} from "./forecast-helpers";

function emptySubscribe(): () => void {
  return () => {};
}

export interface ForecastResearchPanelProps {
  canManageForecastRegistry?: boolean;
  scopeType: ForecastScopeType;
  selectedCategory: string;
  selectedProductId: string;
  selectedLocationId: string;
  targetMetric: ForecastTargetMetric;
  horizon: ForecastHorizon;
  currency: string;
}

const LEVEL_FILTER_OPTIONS: readonly {
  id: "ALL" | HierarchyLevelCode;
  label: string;
}[] = [
  { id: "ALL", label: "Mọi cấp" },
  { id: "TOTAL", label: "Toàn hệ thống" },
  { id: "CATEGORY", label: "Danh mục" },
  { id: "STORE", label: "Cửa hàng / Kênh" },
  { id: "PRODUCT", label: "Mặt hàng" },
  { id: "STORE_PRODUCT", label: "Mặt hàng tại cửa hàng" },
];

const BIAS_DIM_OPTIONS: readonly {
  id: "ALL" | SegmentDimensionCode;
  label: string;
}[] = [
  { id: "ALL", label: "Tất cả phân khúc" },
  { id: "category", label: "Danh mục" },
  { id: "location", label: "Chi nhánh" },
  { id: "demand_regime", label: "Kiểu nhu cầu" },
  { id: "day_type", label: "Ngày trong tuần" },
  { id: "horizon_step", label: "Bước kỳ hạn" },
];

const TRACK_SHORT_LABELS: Readonly<Record<ExperimentTrackCode, string>> = {
  QUANTILE_PROBABILISTIC: "Phân vị 10%–50%–90%",
  INTERMITTENT_SPARSE: "Cầu ngắt quãng & thưa",
  COLD_START_SHORT_HISTORY: "Mặt hàng mới mở bán",
  VALIDATION_WEIGHTED_ENSEMBLE: "Tổ hợp trọng số kiểm chứng",
};

export function ForecastResearchPanel({
  canManageForecastRegistry = false,
  scopeType,
  selectedCategory,
  selectedProductId,
  selectedLocationId,
  targetMetric,
  horizon,
  currency,
}: ForecastResearchPanelProps) {
  const isClient = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );

  const [workspace, setWorkspace] =
    useState<ForecastResearchWorkspaceResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");
  const [persisting, setPersisting] = useState(false);
  const [persistBanner, setPersistBanner] = useState<{
    tone: "success" | "error";
    text: string;
  } | null>(null);

  const [selectedLevel, setSelectedLevel] = useState<"ALL" | HierarchyLevelCode>(
    "ALL",
  );
  const [selectedTrack, setSelectedTrack] = useState<ExperimentTrackCode>(
    "QUANTILE_PROBABILISTIC",
  );
  const [selectedBiasDim, setSelectedBiasDim] = useState<
    "ALL" | SegmentDimensionCode
  >("ALL");

  const reqSeqRef = useRef(0);

  const loadWorkspace = useCallback(
    async (signal?: AbortSignal) => {
      const seq = ++reqSeqRef.current;
      setLoading(true);
      setErrorMsg("");
      try {
        const res = await fetchForecastResearchWorkspace(
          {
            scopeType,
            category: scopeType === "category" ? selectedCategory : undefined,
            productId: scopeType === "product" ? selectedProductId : undefined,
            locationId:
              scopeType === "location" ? selectedLocationId : undefined,
            targetMetric,
            horizon,
          },
          signal,
        );
        if (signal?.aborted || seq !== reqSeqRef.current) return;
        setWorkspace(res);
      } catch (err) {
        if (
          (err instanceof DOMException && err.name === "AbortError") ||
          signal?.aborted ||
          seq !== reqSeqRef.current
        ) {
          return;
        }
        setErrorMsg(
          formatUserFacingError(
            err,
            "Không thể tải dữ liệu đối chiếu đa cấp và thực nghiệm nâng cao lúc này.",
          ),
        );
      } finally {
        if (!signal?.aborted && seq === reqSeqRef.current) {
          setLoading(false);
        }
      }
    },
    [
      horizon,
      scopeType,
      selectedCategory,
      selectedLocationId,
      selectedProductId,
      targetMetric,
    ],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadWorkspace(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadWorkspace]);

  const handlePersistSnapshot = async () => {
    setPersisting(true);
    setPersistBanner(null);
    try {
      const saved = await triggerForecastResearchRun({
        scope_type: scopeType,
        category: scopeType === "category" ? selectedCategory || null : null,
        product_id: scopeType === "product" ? selectedProductId || null : null,
        location_id:
          scopeType === "location" ? selectedLocationId || null : null,
        target_metric: targetMetric,
        horizon,
      });
      setWorkspace(saved.workspace);
      setPersistBanner({
        tone: "success",
        text: sanitizeBusinessNote(saved.message_vi),
      });
    } catch (err) {
      setPersistBanner({
        tone: "error",
        text: formatUserFacingError(
          err,
          "Không thể lưu hồ sơ kiểm chứng dự báo lúc này.",
        ),
      });
    } finally {
      setPersisting(false);
    }
  };

  const activeExperiment = useMemo(() => {
    if (!workspace) return null;
    return (
      workspace.experiments.find((e) => e.track_code === selectedTrack) ??
      workspace.experiments[0] ??
      null
    );
  }, [selectedTrack, workspace]);

  const quantileChartData = useMemo(() => {
    if (!workspace) return [];
    const quantExp = workspace.experiments.find(
      (e) => e.track_code === "QUANTILE_PROBABILISTIC",
    );
    const mlCand = quantExp?.candidates.find(
      (c) => c.sample_points && c.sample_points.length > 0,
    );
    if (!mlCand) return [];
    return mlCand.sample_points.map((pt) => ({
      date: pt.date,
      label: formatDateVi(pt.date),
      q10: pt.q10,
      q50: pt.q50,
      q90: pt.q90,
      band10to90: [pt.q10, pt.q90] as [number, number],
      conformalLower: pt.conformal_lower_80,
      conformalUpper: pt.conformal_upper_80,
    }));
  }, [workspace]);

  const filteredHierarchyNodes = useMemo(() => {
    const nodes = workspace?.reconciliation?.nodes ?? [];
    if (selectedLevel === "ALL") return nodes;
    return nodes.filter((n) => n.hierarchy_level === selectedLevel);
  }, [selectedLevel, workspace?.reconciliation?.nodes]);

  const filteredBiasRows = useMemo(() => {
    const rows = workspace?.segment_bias.rows ?? [];
    if (selectedBiasDim === "ALL") return rows;
    return rows.filter((r) => r.segment_dimension === selectedBiasDim);
  }, [selectedBiasDim, workspace?.segment_bias.rows]);

  const topAttributionChartData = useMemo(() => {
    return (workspace?.feature_attribution.items ?? [])
      .slice(0, 8)
      .map((item) => ({
        name:
          item.feature_label_vi.length > 34
            ? `${item.feature_label_vi.slice(0, 32)}…`
            : item.feature_label_vi,
        fullName: item.feature_label_vi,
        sharePct: item.importance_share_pct,
        absImpact: item.mean_mae_impact,
        direction: item.direction_label_vi,
      }));
  }, [workspace?.feature_attribution.items]);

  if (loading && !workspace) {
    return (
      <div
        className="space-y-6"
        aria-label="Đang tải đối chiếu đa cấp và thực nghiệm nâng cao"
      >
        <Skeleton className="h-36 w-full rounded-xl" />
        <Skeleton className="h-80 w-full rounded-xl" />
        <Skeleton className="h-80 w-full rounded-xl" />
      </div>
    );
  }

  if (errorMsg && !workspace) {
    return (
      <Card className="border-danger-border bg-danger-bg/60" role="alert">
        <CardContent className="p-6">
          <div className="flex items-start gap-3">
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-danger-text" />
            <div className="space-y-2">
              <h3 className="text-sm font-semibold text-danger-text">
                Không thể tải không gian đối chiếu &amp; thực nghiệm dự báo
              </h3>
              <p className="text-xs text-danger-text">{errorMsg}</p>
              <Button
                variant="outline"
                size="sm"
                onClick={() => void loadWorkspace()}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
    );
  }

  if (!workspace) {
    return null;
  }

  const rec = workspace.reconciliation;
  const attr = workspace.feature_attribution;
  const bias = workspace.segment_bias;

  return (
    <div
      className="min-w-0 space-y-6"
      data-testid="forecast-research-panel"
    >
      {/* Header Summary & Snapshot Persistence Action */}
      <Card className="min-w-0 overflow-hidden">
        <CardContent className="min-w-0 space-y-4 p-5">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
            <div className="min-w-0 space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <Badge
                  variant={
                    workspace.persistence_state === "PERSISTED_SNAPSHOT"
                      ? "success"
                      : "teal"
                  }
                >
                  {workspace.persistence_state === "PERSISTED_SNAPSHOT"
                    ? "Đã lưu hồ sơ kiểm chứng"
                    : "Tính toán trực tiếp không đổi nguồn"}
                </Badge>
                <Badge
                  variant={
                    workspace.status === "READY" ? "default" : "warning"
                  }
                >
                  {workspace.status === "READY"
                    ? `Đủ lịch sử kỳ hạn ${workspace.horizon} ngày`
                    : `Chưa đủ lịch sử kỳ hạn ${workspace.horizon} ngày`}
                </Badge>
                <Badge variant="neutral">
                  {workspace.segment_label_vi}
                </Badge>
              </div>
              <h3 className="text-base font-semibold text-on-surface">
                Đối chiếu đa cấp khớp tổng, thực nghiệm xác suất &amp; giải
                thích yếu tố dự báo
              </h3>
              <p className="text-xs leading-relaxed text-text-secondary">
                Mọi phương pháp được chấm điểm trên cửa sổ kiểm chứng độc lập
                theo đúng hàm tổn thất nghiệp vụ; phương pháp cơ sở được giữ làm
                phương án dẫn đầu bất cứ khi nào thuật toán phức tạp không vượt
                qua đối chứng, và các chuỗi thiếu lịch sử được gắn nhãn{" "}
                <strong>Chưa đủ lịch sử kiểm định</strong>.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={loading}
                onClick={() => void loadWorkspace()}
              >
                <RefreshCw
                  className={cn("h-3.5 w-3.5", loading && "animate-spin")}
                  aria-hidden="true"
                />
                <span>Làm mới</span>
              </Button>
              {canManageForecastRegistry ? (
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  data-testid="forecast-research-persist-btn"
                  disabled={persisting}
                  onClick={() => void handlePersistSnapshot()}
                >
                  <Save className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>
                    {persisting
                      ? "Đang lưu hồ sơ..."
                      : "Lưu hồ sơ kiểm chứng"}
                  </span>
                </Button>
              ) : null}
            </div>
          </div>

          {persistBanner ? (
            <div
              role="status"
              data-testid="forecast-research-persist-banner"
              className={cn(
                "rounded-lg border px-3.5 py-2.5 text-xs",
                persistBanner.tone === "success"
                  ? "border-secondary/35 bg-secondary-soft/50 text-on-surface"
                  : "border-danger-border bg-danger-bg/60 text-danger-text",
              )}
            >
              {persistBanner.text}
            </div>
          ) : null}
        </CardContent>
      </Card>

      {/* Section 1: Hierarchical Forecasting & Coherent Reconciliation */}
      <Card
        className="min-w-0 overflow-hidden"
        data-testid="forecast-hierarchy-section"
      >
        <CardHeader className="space-y-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2 text-base">
              <GitMerge className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>
                Đối chiếu dự báo đa cấp bảo toàn tổng (Toàn hệ thống → Danh mục
                → Cửa hàng → Mặt hàng)
              </span>
            </CardTitle>
            {rec ? (
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge
                  variant={
                    mapValidationBadgeDisplayVi(rec.validation_status).variant
                  }
                >
                  {mapValidationBadgeDisplayVi(rec.validation_status).label}
                </Badge>
                {rec.additivity_status === "COHERENT_EXACT" ? (
                  <Badge variant="success">
                    Độ lệch sau đối chiếu:{" "}
                    {formatNumberVi(rec.post_reconciliation_max_gap)}
                  </Badge>
                ) : null}
              </div>
            ) : (
              <Badge variant="warning">Giới hạn theo chi nhánh</Badge>
            )}
          </div>
          <CardDescription>
            Khử độ vênh cộng gộp giữa dự báo tổng toàn chuỗi với tổng các danh
            mục, cửa hàng và mặt hàng con mà không phát sinh giá trị âm.
          </CardDescription>
        </CardHeader>

        <CardContent className="min-w-0 space-y-5">
          {!rec ? (
            <div className="rounded-lg border border-dashed border-border bg-neutral p-4 text-xs leading-relaxed text-text-secondary">
              {workspace.reconciliation_scope_note_vi ??
                "Đối chiếu đa cấp toàn hệ thống chỉ hiển thị cho tài khoản được phân quyền toàn chuỗi."}
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 2xl:grid-cols-4">
                <div className="min-w-0 rounded-xl border border-border bg-neutral/60 p-3.5">
                  <p className="text-xs text-text-secondary">
                    Phương pháp đối chiếu được chọn
                  </p>
                  <p className="mt-1 text-sm font-semibold text-on-surface">
                    {cleanAcademicForecastLabelVi(rec.selected_method_label_vi)}
                  </p>
                  <p className="mt-1 text-[11px] text-text-muted">
                    Kỳ dự báo: {formatDateVi(rec.forecast_start_date)} –{" "}
                    {formatDateVi(rec.forecast_end_date)}
                  </p>
                </div>

                <div className="min-w-0 rounded-xl border border-border bg-neutral/60 p-3.5">
                  <p className="text-xs text-text-secondary">
                    Độ vênh trước → sau đối chiếu
                  </p>
                  <p className="mt-1 text-sm font-bold text-on-surface tabular-nums">
                    {formatForecastValueVi(
                      rec.pre_reconciliation_max_gap,
                      targetMetric,
                      currency,
                    )}{" "}
                    →{" "}
                    <span className="text-secondary">
                      {formatForecastValueVi(
                        rec.post_reconciliation_max_gap,
                        targetMetric,
                        currency,
                      )}
                    </span>
                  </p>
                  <p className="mt-1 text-[11px] text-text-muted">
                    {rec.non_negative_verified
                      ? "100% nút dự báo không âm"
                      : "Cần kiểm tra giá trị biên"}
                  </p>
                </div>

                <div className="min-w-0 rounded-xl border border-border bg-neutral/60 p-3.5">
                  <p className="text-xs text-text-secondary">
                    Sai lệch kiểm tra trước / sau đối chiếu
                  </p>
                  <p className="mt-1 text-sm font-bold text-on-surface tabular-nums">
                    {formatWapePercent(rec.test_base_wape)} →{" "}
                    <span className="text-primary">
                      {formatWapePercent(rec.test_reconciled_wape)}
                    </span>
                  </p>
                  <p className="mt-1 text-[11px] text-text-muted">
                    Đo trên cửa sổ kiểm tra độc lập cuối kỳ
                  </p>
                </div>

                <div className="min-w-0 rounded-xl border border-border bg-neutral/60 p-3.5">
                  <p className="text-xs text-text-secondary">
                    Độ phủ nút phân cấp ({formatNumberVi(rec.total_nodes_count)}{" "}
                    nút)
                  </p>
                  <p className="mt-1 text-sm font-bold text-on-surface tabular-nums">
                    {formatNumberVi(rec.ready_nodes_count)} đủ lịch sử ·{" "}
                    {formatNumberVi(rec.cold_start_nodes_count)} mới mở bán
                  </p>
                  <p className="mt-1 text-[11px] text-text-muted tabular-nums">
                    {rec.unmapped_channel_share > 0
                      ? ` Tỷ trọng kênh chưa gán chi nhánh: ${(rec.unmapped_channel_share * 100).toFixed(1).replace(".", ",")}%`
                      : "Toàn bộ kênh đã ánh xạ chi nhánh"}
                  </p>
                </div>
              </div>

              <details className="group rounded-xl border border-border bg-neutral/40 text-xs text-text-secondary">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-3.5 py-2.5 font-semibold text-on-surface select-none hover:bg-surface-subtle/60">
                  <span>Chi tiết phương pháp &amp; kiểm định đối chiếu đa cấp</span>
                  <ChevronDown
                    className="h-4 w-4 shrink-0 text-text-muted transition-transform duration-150 group-open:rotate-180"
                    aria-hidden="true"
                  />
                </summary>
                <div className="space-y-3 border-t border-border p-3.5">
                  <p className="leading-relaxed">
                    {cleanAcademicForecastLabelVi(sanitizeBusinessNote(rec.notes_vi))}
                  </p>
                  {rec.method_benchmarks.length > 0 ? (
                    <div className="overflow-x-auto rounded-xl border border-border">
                      <table className="w-full min-w-[600px] border-collapse text-left text-xs">
                        <thead>
                          <tr className="border-b border-border bg-neutral text-text-secondary">
                            <th className="px-3.5 py-2.5 font-semibold">
                              Cơ chế đối chiếu đa cấp
                            </th>
                            <th className="px-3.5 py-2.5 text-right font-semibold">
                              Sai lệch cửa sổ kiểm chứng
                            </th>
                            <th className="px-3.5 py-2.5 text-right font-semibold">
                              Sai lệch kiểm tra độc lập
                            </th>
                            <th className="px-3.5 py-2.5 text-right font-semibold">
                              Độ lệch cộng gộp tối đa
                            </th>
                            <th className="px-3.5 py-2.5 font-semibold">
                              Vai trò
                            </th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border bg-surface">
                          {rec.method_benchmarks.map((bm) => (
                            <tr
                              key={bm.method_code}
                              className={cn(
                                bm.is_selected && "bg-primary-soft/35",
                              )}
                            >
                              <td className="px-3.5 py-2.5 font-medium text-on-surface">
                                {cleanAcademicForecastLabelVi(bm.label_vi)}
                              </td>
                              <td className="px-3.5 py-2.5 text-right tabular-nums">
                                {formatWapePercent(bm.val_weighted_wape)}
                              </td>
                              <td className="px-3.5 py-2.5 text-right tabular-nums">
                                {formatWapePercent(bm.test_weighted_wape)}
                              </td>
                              <td className="px-3.5 py-2.5 text-right whitespace-nowrap tabular-nums">
                                {formatForecastValueVi(
                                  bm.max_coherence_gap,
                                  targetMetric,
                                  currency,
                                )}
                              </td>
                              <td className="px-3.5 py-2.5">
                                {bm.is_selected ? (
                                  <Badge variant="success">Được chọn</Badge>
                                ) : (
                                  <Badge variant="neutral">Đối chứng</Badge>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : null}
                </div>
              </details>

              {rec.step_series.length > 0 &&
              rec.additivity_status === "COHERENT_EXACT" ? (
                <div className="space-y-2">
                  <p className="text-xs font-semibold text-on-surface">
                    So sánh theo từng bước dự báo trước và sau đối chiếu khớp
                    tổng
                  </p>
                  {isClient ? (
                    <div className="h-[240px] w-full">
                      <ResponsiveContainer
                        width="100%"
                        height="100%"
                        minWidth={0}
                      >
                        <ComposedChart
                          data={rec.step_series.map((s) => ({
                            ...s,
                            label: formatDateVi(s.date),
                          }))}
                          margin={{ top: 8, right: 12, left: 4, bottom: 4 }}
                        >
                          <CartesianGrid
                            strokeDasharray="3 3"
                            stroke="#DCE5EF"
                          />
                          <XAxis
                            dataKey="label"
                            tick={{ fontSize: 11, fill: "#526177" }}
                          />
                          <YAxis
                            tick={{ fontSize: 11, fill: "#526177" }}
                            tickFormatter={(v) =>
                              formatForecastAxisTickVi(
                                Number(v),
                                targetMetric,
                                currency,
                              )
                            }
                          />
                          <Tooltip
                            contentStyle={{ fontVariantNumeric: "tabular-nums" }}
                            formatter={(val, name) => [
                              formatForecastValueVi(
                                Number(val ?? 0),
                                targetMetric,
                                currency,
                              ),
                              String(name),
                            ]}
                          />
                          <Line
                            type="monotone"
                            dataKey="base_total"
                            name="Dự báo tổng độc lập"
                            stroke="#2457D6"
                            strokeWidth={2}
                            strokeDasharray="4 4"
                            dot={false}
                            isAnimationActive={false}
                          />
                          <Line
                            type="monotone"
                            dataKey="sum_products_base"
                            name="Tổng cộng gộp mặt hàng trước đối chiếu"
                            stroke="#B45309"
                            strokeWidth={1.75}
                            dot={false}
                            isAnimationActive={false}
                          />
                          <Line
                            type="monotone"
                            dataKey="reconciled_total"
                            name="Tổng chuẩn hóa khớp mọi cấp"
                            stroke="#0F766E"
                            strokeWidth={2.5}
                            dot={{ r: 3 }}
                            isAnimationActive={false}
                          />
                        </ComposedChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <Skeleton className="h-[240px] w-full rounded-xl" />
                  )}
                </div>
              ) : null}

              {/* Multi-level Node Breakdown Table */}
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-on-surface">
                    Bảng chi tiết nút phân cấp trước &amp; sau đối chiếu
                  </span>
                  <div
                    role="group"
                    aria-label="Lọc cấp phân rã"
                    className="flex flex-wrap items-center gap-1 rounded-lg border border-border bg-neutral p-1"
                  >
                    {LEVEL_FILTER_OPTIONS.map((opt) => (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => setSelectedLevel(opt.id)}
                        className={cn(
                          "cursor-pointer rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                          selectedLevel === opt.id
                            ? "bg-surface text-primary shadow-xs"
                            : "text-text-secondary hover:text-on-surface",
                        )}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="max-h-[340px] overflow-auto rounded-xl border border-border">
                  <table className="w-full min-w-[680px] border-collapse text-left text-xs">
                    <thead className="sticky top-0 z-10 bg-neutral text-text-secondary">
                      <tr className="border-b border-border">
                        <th className="px-3 py-2 font-semibold">Cấp</th>
                        <th className="px-3 py-2 font-semibold">
                          Đơn vị / Nhóm / Mặt hàng
                        </th>
                        <th className="px-3 py-2 font-semibold">
                          Trạng thái lịch sử
                        </th>
                        <th className="px-3 py-2 text-right font-semibold">
                          Dự báo độc lập
                        </th>
                        <th className="px-3 py-2 text-right font-semibold">
                          Sau đối chiếu khớp tổng
                        </th>
                        <th className="px-3 py-2 text-right font-semibold">
                          Điều chỉnh
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border bg-surface">
                      {filteredHierarchyNodes.map((nd) => (
                        <tr key={nd.node_key}>
                          <td className="px-3 py-2">
                            <Badge variant="neutral">
                              {nd.hierarchy_level_label_vi}
                            </Badge>
                          </td>
                          <td className="px-3 py-2 font-medium text-on-surface">
                            {nd.display_label_vi}
                          </td>
                          <td className="px-3 py-2">
                            <Badge
                              variant={
                                nd.readiness_status === "VALIDATED"
                                  ? "success"
                                  : "warning"
                              }
                            >
                              {nd.readiness_label_vi}
                            </Badge>
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums">
                            {formatForecastValueVi(
                              nd.base_forecast_total,
                              targetMetric,
                              currency,
                            )}
                          </td>
                          <td className="px-3 py-2 text-right font-semibold text-on-surface tabular-nums">
                            {formatForecastValueVi(
                              nd.reconciled_forecast_total,
                              targetMetric,
                              currency,
                            )}
                          </td>
                          <td
                            className={cn(
                              "px-3 py-2 text-right tabular-nums",
                              nd.adjustment_delta > 0
                                ? "text-secondary"
                                : nd.adjustment_delta < 0
                                  ? "text-warning-text"
                                  : "text-text-muted",
                            )}
                          >
                            {nd.adjustment_delta > 0 ? "+" : ""}
                            {formatForecastValueVi(
                              nd.adjustment_delta,
                              targetMetric,
                              currency,
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {/* Section 2: 4 Separated Advanced Experiments (Quantile / Intermittent / Cold-Start / Ensemble) */}
      <Card
        className="min-w-0 overflow-hidden"
        data-testid="forecast-experiments-section"
      >
        <CardHeader className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2 text-base">
              <SlidersHorizontal
                className="h-4 w-4 text-primary"
                aria-hidden="true"
              />
              <span>
                4 Thực nghiệm phương pháp nâng cao tách biệt &amp; Chính sách
                kiểm định
              </span>
            </CardTitle>
          </div>
          <CardDescription>
            Tách riêng bài toán phân vị xác suất, cầu ngắt quãng, mặt hàng mới
            mở bán và tổ hợp trọng số; tự động gắn nhãn Chưa đủ lịch sử kiểm
            định khi thiếu dữ liệu thay vì báo hoàn chỉnh giả tạo.
          </CardDescription>

          <div
            role="tablist"
            aria-label="Chọn nhánh thực nghiệm dự báo"
            className="flex items-center gap-1.5 overflow-x-auto rounded-xl border border-border bg-neutral p-1.5"
          >
            {workspace.experiments.map((exp) => {
              const vBadge = mapValidationBadgeDisplayVi(exp.validation_status);
              return (
                <button
                  key={exp.track_code}
                  type="button"
                  role="tab"
                  aria-selected={activeExperiment?.track_code === exp.track_code}
                  data-testid={`forecast-exp-tab-${exp.track_code}`}
                  onClick={() => setSelectedTrack(exp.track_code)}
                  className={cn(
                    "flex shrink-0 cursor-pointer items-center gap-2 rounded-lg px-3 py-1.5 text-left text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    activeExperiment?.track_code === exp.track_code
                      ? "bg-surface text-primary shadow-xs"
                      : "text-text-secondary hover:text-on-surface",
                  )}
                >
                  <span>
                    {TRACK_SHORT_LABELS[exp.track_code]}
                  </span>
                  <Badge variant={vBadge.variant} className="shrink-0">
                    {exp.validation_status === "VALIDATED"
                      ? "Đã kiểm"
                      : "Chưa kiểm"}
                  </Badge>
                </button>
              );
            })}
          </div>
        </CardHeader>

        {activeExperiment ? (
          <CardContent className="min-w-0 space-y-4">
            <div className="flex flex-col gap-3 rounded-xl border border-border bg-neutral/60 p-4 lg:flex-row lg:items-start lg:justify-between">
              <div className="min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h4 className="text-sm font-semibold text-on-surface">
                    {activeExperiment.track_title_vi}
                  </h4>
                  <Badge
                    variant={
                      mapValidationBadgeDisplayVi(
                        activeExperiment.validation_status,
                      ).variant
                    }
                  >
                    {
                      mapValidationBadgeDisplayVi(
                        activeExperiment.validation_status,
                      ).label
                    }
                  </Badge>
                  {activeExperiment.track_code === "QUANTILE_PROBABILISTIC" &&
                  activeExperiment.validation_status === "VALIDATED" ? (
                    <Badge variant="success">
                      Cắt chéo sau chuẩn hóa:{" "}
                      {formatNumberVi(
                        activeExperiment.quantile_crossing_after_count,
                      )}{" "}
                      điểm
                    </Badge>
                  ) : null}
                </div>
                <p className="text-xs leading-relaxed text-text-secondary">
                  {sanitizeBusinessNote(activeExperiment.summary_note_vi)}
                </p>
                <p className="text-[11px] text-text-muted">
                  Chính sách dữ liệu:{" "}
                  {sanitizeBusinessNote(activeExperiment.availability_policy_vi)}{" "}
                  · Tiêu chí chọn phương án:{" "}
                  <strong>{activeExperiment.primary_loss_label_vi}</strong>
                </p>
              </div>

              <div className="flex shrink-0 flex-wrap items-center gap-2 text-xs tabular-nums">
                <Badge variant="neutral">
                  Chuỗi đủ điều kiện:{" "}
                  {formatNumberVi(activeExperiment.evaluated_series_count)}
                </Badge>
                <Badge variant="neutral">
                  Chuỗi dừng/thiếu lịch sử:{" "}
                  {formatNumberVi(activeExperiment.abstained_series_count)}
                </Badge>
              </div>
            </div>

            {activeExperiment.track_code === "QUANTILE_PROBABILISTIC" &&
            quantileChartData.length > 0 ? (
              <div className="space-y-2">
                <p className="text-xs font-semibold text-on-surface">
                  Dải phân vị đơn điệu Mức thấp 10% – Trung vị 50% – Mức cao 90%
                  ({workspace.horizon} ngày sau mốc chốt)
                </p>
                {isClient ? (
                  <div className="h-[240px] w-full">
                    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                      <ComposedChart
                        data={quantileChartData}
                        margin={{ top: 8, right: 12, left: 4, bottom: 4 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="#DCE5EF" />
                        <XAxis
                          dataKey="label"
                          tick={{ fontSize: 11, fill: "#526177" }}
                        />
                        <YAxis
                          tick={{ fontSize: 11, fill: "#526177" }}
                          tickFormatter={(v) =>
                            formatForecastAxisTickVi(
                              Number(v),
                              targetMetric,
                              currency,
                            )
                          }
                        />
                        <Tooltip
                          formatter={(val, name) => {
                            if (Array.isArray(val)) {
                              return [
                                `${formatForecastValueVi(Number(val[0]), targetMetric, currency)} – ${formatForecastValueVi(Number(val[1]), targetMetric, currency)}`,
                                "Dải phân vị 10%–90%",
                              ];
                            }
                            return [
                              formatForecastValueVi(
                                Number(val ?? 0),
                                targetMetric,
                                currency,
                              ),
                              String(name),
                            ];
                          }}
                        />
                        <Area
                          type="monotone"
                          dataKey="band10to90"
                          name="Dải phân vị 10%–90%"
                          fill="#0F766E"
                          fillOpacity={0.16}
                          stroke="none"
                          isAnimationActive={false}
                        />
                        <Line
                          type="monotone"
                          dataKey="q10"
                          name="Mức thấp (10%)"
                          stroke="#526177"
                          strokeDasharray="3 3"
                          strokeWidth={1.5}
                          dot={false}
                          isAnimationActive={false}
                        />
                        <Line
                          type="monotone"
                          dataKey="q50"
                          name="Trung vị (50%)"
                          stroke="#0F766E"
                          strokeWidth={2.5}
                          dot={{ r: 3 }}
                          isAnimationActive={false}
                        />
                        <Line
                          type="monotone"
                          dataKey="q90"
                          name="Mức cao (90%)"
                          stroke="#2457D6"
                          strokeDasharray="3 3"
                          strokeWidth={1.5}
                          dot={false}
                          isAnimationActive={false}
                        />
                      </ComposedChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <Skeleton className="h-[240px] w-full rounded-xl" />
                )}
              </div>
            ) : null}

            {activeExperiment.candidates.length === 0 ? (
              <div className="flex items-start gap-2.5 rounded-lg border border-warning-border bg-warning-bg/60 p-4 text-xs text-warning-text">
                <AlertTriangle
                  className="mt-0.5 h-4 w-4 shrink-0"
                  aria-hidden="true"
                />
                <span>
                  Nhánh thực nghiệm này đang ở trạng thái{" "}
                  <strong>Chưa đủ lịch sử kiểm định</strong> cho phạm vi hiện
                  tại; hệ thống không tự sinh bảng điểm giả định khi thiếu mẫu
                  kiểm tra độc lập.
                </span>
              </div>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-border">
                <table className="w-full min-w-[660px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-border bg-neutral text-text-secondary">
                      <th className="px-3.5 py-2.5 font-semibold">
                        Phương pháp ứng viên &amp; đối chứng
                      </th>
                      <th className="px-3.5 py-2.5 font-semibold">Nhóm</th>
                      <th className="px-3.5 py-2.5 text-right font-semibold">
                        Điểm tổn thất kiểm chứng
                      </th>
                      <th className="px-3.5 py-2.5 text-right font-semibold">
                        Tỷ lệ sai lệch kiểm tra cuối kỳ
                      </th>
                      {activeExperiment.track_code ===
                      "QUANTILE_PROBABILISTIC" ? (
                        <th className="px-3.5 py-2.5 text-right font-semibold">
                          Độ phủ thực nghiệm (dải 80%)
                        </th>
                      ) : null}
                      {activeExperiment.track_code ===
                      "VALIDATION_WEIGHTED_ENSEMBLE" ? (
                        <th className="px-3.5 py-2.5 text-right font-semibold">
                          Trọng số tổ hợp
                        </th>
                      ) : null}
                      <th className="px-3.5 py-2.5 font-semibold">Kết luận</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border bg-surface">
                    {activeExperiment.candidates.map((cand) => (
                      <tr
                        key={cand.candidate_code}
                        className={cn(
                          cand.is_validation_champion && "bg-primary-soft/35",
                        )}
                      >
                        <td className="px-3.5 py-2.5 font-medium text-on-surface">
                          {cleanAcademicForecastLabelVi(cand.display_label_vi)}
                        </td>
                        <td className="px-3.5 py-2.5 text-text-secondary">
                          {cand.candidate_family_label_vi}
                        </td>
                        <td className="px-3.5 py-2.5 text-right font-medium tabular-nums">
                          {cand.val_primary_loss !== null
                            ? formatNumberVi(Math.round(cand.val_primary_loss))
                            : "—"}
                        </td>
                        <td className="px-3.5 py-2.5 text-right tabular-nums">
                          {formatWapePercent(cand.test_wape)}
                        </td>
                        {activeExperiment.track_code ===
                        "QUANTILE_PROBABILISTIC" ? (
                          <td className="px-3.5 py-2.5 text-right tabular-nums">
                            {formatCoveragePercent(cand.empirical_coverage)}
                          </td>
                        ) : null}
                        {activeExperiment.track_code ===
                        "VALIDATION_WEIGHTED_ENSEMBLE" ? (
                          <td className="px-3.5 py-2.5 text-right tabular-nums">
                            {cand.ensemble_weight !== null &&
                            cand.candidate_code !== "convex_validation_ensemble"
                              ? `${(cand.ensemble_weight * 100).toFixed(1).replace(".", ",")}%`
                              : "—"}
                          </td>
                        ) : null}
                        <td className="px-3.5 py-2.5">
                          {cand.is_validation_champion ? (
                            <Badge variant="success">Dẫn đầu kiểm chứng</Badge>
                          ) : (
                            <Badge variant="neutral">Đối chứng</Badge>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        ) : null}
      </Card>

      {/* Section 3: Non-Causal Feature Attribution */}
      <Card
        className="min-w-0 overflow-hidden"
        data-testid="forecast-attribution-section"
      >
        <CardHeader className="space-y-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2 text-base">
              <BarChart3 className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>
                Mức đóng góp yếu tố đầu vào dự báo (Tương quan lịch sử, phi nhân
                quả)
              </span>
            </CardTitle>
            <Badge
              variant={
                mapValidationBadgeDisplayVi(attr.validation_status).variant
              }
            >
              {mapValidationBadgeDisplayVi(attr.validation_status).label}
            </Badge>
          </div>
          <CardDescription>
            Phương pháp giải thích: {attr.attribution_method_label_vi} · Áp dụng
            trên: {attr.evaluated_model_label_vi}
          </CardDescription>
        </CardHeader>

        <CardContent className="min-w-0 space-y-4">
          <div
            data-testid="forecast-non-causal-banner"
            className="flex flex-col gap-2 rounded-lg border border-warning-border bg-warning-bg/70 p-3.5 text-xs text-warning-text sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="flex items-start gap-2">
              <Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <p className="leading-relaxed">
                <strong>Ranh giới giải thích phi nhân quả:</strong>{" "}
                {sanitizeBusinessNote(attr.disclaimer_vi)}{" "}
                <span className="text-on-surface">
                  ({sanitizeBusinessNote(attr.shap_status_note_vi)})
                </span>
              </p>
            </div>
          </div>

          {attr.items.length === 0 ? (
            <div className="rounded-lg border border-dashed border-border bg-neutral p-4 text-xs text-text-secondary">
              Chưa đủ lịch sử quan sát để đo độ nhạy hoán vị các biến đầu vào
              trên cửa sổ kiểm chứng.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
              <div className="min-w-0 xl:col-span-6">
                {isClient ? (
                  <div className="h-[280px] w-full rounded-xl border border-border bg-surface p-3">
                    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                      <BarChart
                        data={topAttributionChartData}
                        layout="vertical"
                        margin={{ top: 4, right: 16, left: 8, bottom: 4 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="#DCE5EF" />
                        <XAxis
                          type="number"
                          tick={{ fontSize: 11, fill: "#526177" }}
                          tickFormatter={(v) => `${v}%`}
                        />
                        <YAxis
                          type="category"
                          dataKey="name"
                          width={155}
                          tick={{ fontSize: 11, fill: "#132238" }}
                        />
                        <Tooltip
                          formatter={(val) => [
                            `${Number(val ?? 0).toFixed(1).replace(".", ",")}%`,
                            "Tỷ trọng độ nhạy dự báo",
                          ]}
                        />
                        <Bar
                          dataKey="sharePct"
                          fill="#2457D6"
                          radius={[0, 4, 4, 0]}
                          isAnimationActive={false}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <Skeleton className="h-[280px] w-full rounded-xl" />
                )}
              </div>

              <div className="max-h-[280px] min-w-0 overflow-auto rounded-xl border border-border xl:col-span-6">
                <table className="w-full min-w-[460px] border-collapse text-left text-xs">
                  <thead className="sticky top-0 bg-neutral text-text-secondary">
                    <tr className="border-b border-border">
                      <th className="px-3 py-2 font-semibold">#</th>
                      <th className="px-3 py-2 font-semibold">
                        Yếu tố lịch sử / lịch ngày chốt
                      </th>
                      <th className="px-3 py-2 text-right font-semibold">
                        Tỷ trọng nhạy
                      </th>
                      <th className="px-3 py-2 font-semibold">Chiều liên hệ</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border bg-surface">
                    {attr.items.map((item) => (
                      <tr key={item.feature_name}>
                        <td className="px-3 py-2 text-text-muted tabular-nums">
                          {item.rank_order}
                        </td>
                        <td className="px-3 py-2 font-medium text-on-surface">
                          {item.feature_label_vi}
                        </td>
                        <td className="px-3 py-2 text-right font-semibold text-primary tabular-nums">
                          {item.importance_share_pct
                            .toFixed(1)
                            .replace(".", ",")}
                          %
                        </td>
                        <td className="px-3 py-2 text-text-secondary">
                          {item.direction_label_vi}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Section 4: Segment Bias & Error Monitoring */}
      <Card
        className="min-w-0 overflow-hidden"
        data-testid="forecast-segment-bias-section"
      >
        <CardHeader className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2 text-base">
              <Layers className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>
                Giám sát sai số &amp; độ lệch dự báo theo phân khúc
              </span>
            </CardTitle>
            <Badge
              variant={bias.flagged_segments_count > 0 ? "warning" : "success"}
            >
              {bias.flagged_segments_count > 0
                ? `${formatNumberVi(bias.flagged_segments_count)} phân khúc lệch vượt ngưỡng ${(bias.bias_alert_threshold_pct * 100).toFixed(0)}%`
                : "Các phân khúc đều trong vùng cân bằng"}
            </Badge>
          </div>
          <CardDescription>
            {sanitizeBusinessNote(bias.signed_error_convention_vi)}
          </CardDescription>

          <div
            role="group"
            aria-label="Lọc chiều giám sát độ lệch"
            className="flex flex-wrap items-center gap-1 rounded-lg border border-border bg-neutral p-1"
          >
            {BIAS_DIM_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setSelectedBiasDim(opt.id)}
                className={cn(
                  "cursor-pointer rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  selectedBiasDim === opt.id
                    ? "bg-surface text-primary shadow-xs"
                    : "text-text-secondary hover:text-on-surface",
                )}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </CardHeader>

        <CardContent className="min-w-0">
          {filteredBiasRows.length === 0 ? (
            <div className="flex items-center gap-2 rounded-lg border border-dashed border-border bg-neutral p-4 text-xs text-text-secondary">
              <CheckCircle2
                className="h-4 w-4 text-secondary"
                aria-hidden="true"
              />
              <span>Chưa có phân khúc nào trong chiều lọc đang chọn.</span>
            </div>
          ) : (
            <div className="max-h-[360px] overflow-auto rounded-xl border border-border">
              <table className="w-full min-w-[680px] border-collapse text-left text-xs">
                <thead className="sticky top-0 bg-neutral text-text-secondary">
                  <tr className="border-b border-border">
                    <th className="px-3 py-2.5 font-semibold">Chiều phân rã</th>
                    <th className="px-3 py-2.5 font-semibold">Phân khúc</th>
                    <th className="px-3 py-2.5 text-right font-semibold">
                      Số điểm kiểm tra
                    </th>
                    <th className="px-3 py-2.5 text-right font-semibold">
                      Tỷ lệ sai lệch
                    </th>
                    <th className="px-3 py-2.5 text-right font-semibold">
                      Độ lệch có dấu
                    </th>
                    <th className="px-3 py-2.5 text-right font-semibold">
                      Độ phủ dải 80%
                    </th>
                    <th className="px-3 py-2.5 font-semibold">
                      Trạng thái độ lệch
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border bg-surface">
                  {filteredBiasRows.map((row) => {
                    const bBadge = mapSegmentBiasBadgeDisplayVi(
                      row.bias_status,
                    );
                    return (
                      <tr
                        key={`${row.segment_dimension}-${row.segment_key}`}
                      >
                        <td className="px-3 py-2.5 text-text-secondary">
                          {row.segment_dimension_label_vi}
                        </td>
                        <td className="px-3 py-2.5 font-medium text-on-surface">
                          {row.segment_label_vi}
                        </td>
                        <td className="px-3 py-2.5 text-right tabular-nums">
                          {formatNumberVi(row.sample_cells)}
                        </td>
                        <td className="px-3 py-2.5 text-right tabular-nums">
                          {row.validation_status === "VALIDATED"
                            ? formatWapePercent(row.wape)
                            : "—"}
                        </td>
                        <td className="px-3 py-2.5 text-right tabular-nums">
                          {row.validation_status === "VALIDATED"
                            ? formatForecastMinusActualBiasPctVi(
                                row.signed_bias_pct,
                              )
                            : "—"}
                        </td>
                        <td className="px-3 py-2.5 text-right tabular-nums">
                          {row.validation_status === "VALIDATED"
                            ? formatCoveragePercent(row.empirical_coverage)
                            : "—"}
                        </td>
                        <td className="px-3 py-2.5">
                          <Badge variant={bBadge.variant}>
                            {row.bias_status_label_vi || (
                              <ShieldCheck className="h-3 w-3" />
                            )}
                          </Badge>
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
    </div>
  );
}
