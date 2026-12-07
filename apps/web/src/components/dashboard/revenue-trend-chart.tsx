"use client";

import { useMemo, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  BarChart3,
  CalendarDays,
  Table2,
} from "lucide-react";
import {
  buildAnomalyMarkerMapForTrend,
  formatSignedAnomalyDeltaVi,
} from "@/components/anomalies/anomaly-helpers";
import {
  type CombinedTrendPoint,
  type DashboardMetricKey,
  formatMetricBucketAxisLabel,
  formatMetricBucketTooltipLabel,
  formatSignedPctVi,
  type TrendWindowOption,
} from "@/components/dashboard/dashboard-helpers";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  formatCompactVnd,
  formatCurrency,
  formatDateVi,
  formatForecastDateRangeVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { AnomalyTrendMarker } from "@/types/anomalies";
import type { ForecastResearchOverviewSummaryResponse } from "@/types/forecasting";
import type { MetricCompareMode, MetricGrain } from "@/types/metrics";

interface RevenueTrendChartProps {
  points: CombinedTrendPoint[];
  totalSeriesPointsCount?: number;
  currency: string;
  metric: DashboardMetricKey;
  grain: MetricGrain;
  compareMode: MetricCompareMode;
  windowOption: TrendWindowOption;
  showWindowPresets: boolean;
  showForecastOverlay: boolean;
  forecastHorizonDays: number;
  forecastStartDate?: string | null;
  forecastEndDate?: string | null;
  confidencePct: number | null;
  forecastCapabilitySummary?: ForecastResearchOverviewSummaryResponse | null;
  forecastResearchHref?: string;
  anomalyMarkers?: readonly AnomalyTrendMarker[];
  anomaliesHref?: string;
  isUpdating: boolean;
  onMetricChange: (metric: DashboardMetricKey) => void;
  onGrainChange: (grain: MetricGrain) => void;
  onWindowChange: (option: TrendWindowOption) => void;
}

interface CustomTooltipPayloadItem {
  payload?: CombinedTrendPoint;
}

interface CustomTooltipProps {
  active?: boolean;
  payload?: readonly CustomTooltipPayloadItem[];
  currency: string;
  metric: DashboardMetricKey;
  grain: MetricGrain;
  confidencePct: number | null;
  anomalyByDate: ReadonlyMap<string, AnomalyTrendMarker>;
}

function emptySubscribe(): () => void {
  return () => {};
}

const METRIC_OPTIONS: readonly { key: DashboardMetricKey; label: string }[] = [
  { key: "revenue", label: "Doanh thu" },
  { key: "orders", label: "Đơn hàng" },
  { key: "units", label: "Sản lượng" },
];

const GRAIN_OPTIONS: readonly { key: MetricGrain; label: string }[] = [
  { key: "day", label: "Ngày" },
  { key: "week", label: "Tuần" },
  { key: "month", label: "Tháng" },
  { key: "year", label: "Năm" },
];

const WINDOW_OPTIONS: readonly { key: TrendWindowOption; label: string }[] = [
  { key: "all", label: "Toàn bộ" },
  { key: "90d", label: "90N" },
  { key: "30d", label: "30N" },
  { key: "7d", label: "7N" },
];

function formatPointMetricValue(
  value: number | null | undefined,
  metric: DashboardMetricKey,
  currency: string,
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  return metric === "revenue"
    ? formatCurrency(value, currency)
    : formatNumberVi(value);
}

function ChartTooltip({
  active,
  payload,
  currency,
  metric,
  grain,
  confidencePct,
  anomalyByDate,
}: CustomTooltipProps) {
  const point = payload?.[0]?.payload;
  if (!active || !point) {
    return null;
  }
  const anomalyMarker =
    grain === "day" ? anomalyByDate.get(point.date) : undefined;

  const metricLabel =
    metric === "revenue"
      ? "Doanh thu"
      : metric === "orders"
        ? "Số đơn hàng"
        : "Số lượng bán";

  const comparisonHasValue =
    point.comparisonValue !== undefined && point.comparisonValue !== null;
  const comparisonDeltaPct =
    point.actualValue !== null &&
    comparisonHasValue &&
    (point.comparisonValue as number) > 0
      ? ((point.actualValue - (point.comparisonValue as number)) /
          (point.comparisonValue as number)) *
        100
      : null;

  return (
    <div className="min-w-[215px] rounded-lg border border-border-strong bg-surface px-3.5 py-2.5 text-xs shadow-lg">
      <p className="font-semibold text-on-surface">
        {formatMetricBucketTooltipLabel(point.date, point.bucketEnd, grain)}
      </p>
      <div className="mt-1.5 space-y-1 text-text-secondary">
        {point.actualValue !== null ? (
          <div className="flex items-center justify-between gap-4">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-primary" aria-hidden="true" />
              <span>{metricLabel}:</span>
            </span>
            <span className="font-semibold text-primary tabular-nums">
              {formatPointMetricValue(point.actualValue, metric, currency)}
            </span>
          </div>
        ) : null}

        {comparisonHasValue ? (
          <div className="flex items-center justify-between gap-4">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-[#64748B]" aria-hidden="true" />
              <span>
                Kỳ đối chiếu
                {point.comparisonDate
                  ? ` (${formatDateVi(point.comparisonDate)})`
                  : ""}
                :
              </span>
            </span>
            <span className="font-semibold text-text-secondary tabular-nums">
              {formatPointMetricValue(point.comparisonValue, metric, currency)}
            </span>
          </div>
        ) : null}

        {comparisonDeltaPct !== null ? (
          <div className="flex items-center justify-between gap-4 text-[11px]">
            <span>Chênh lệch kỳ đối chiếu:</span>
            <span
              className={cn(
                "font-semibold tabular-nums",
                comparisonDeltaPct > 0
                  ? "text-success-text"
                  : comparisonDeltaPct < 0
                    ? "text-danger-text"
                    : "text-text-secondary",
              )}
            >
              {formatSignedPctVi(comparisonDeltaPct)}
            </span>
          </div>
        ) : null}

        {point.ordersCount !== null && metric !== "orders" ? (
          <div className="flex items-center justify-between gap-4">
            <span>Đơn hàng:</span>
            <span className="font-medium text-on-surface tabular-nums">
              {formatNumberVi(point.ordersCount)}
            </span>
          </div>
        ) : null}

        {point.unitsSold !== null && metric !== "units" ? (
          <div className="flex items-center justify-between gap-4">
            <span>Sản lượng:</span>
            <span className="font-medium text-on-surface tabular-nums">
              {formatNumberVi(point.unitsSold)}
            </span>
          </div>
        ) : null}

        {point.forecastValue !== null &&
        (metric === "revenue" || metric === "orders" || metric === "units") ? (
          <div className="flex items-center justify-between gap-4 border-t border-border pt-1">
            <span className="inline-flex items-center gap-1.5 text-secondary">
              <span className="h-2 w-2 rounded-full bg-secondary" aria-hidden="true" />
              <span>Dự báo:</span>
            </span>
            <span className="font-semibold text-secondary tabular-nums">
              {metric === "revenue"
                ? formatCurrency(point.forecastValue, currency)
                : metric === "orders"
                  ? `${formatNumberVi(point.forecastValue)} đơn`
                  : `${formatNumberVi(point.forecastValue)} đơn vị`}
            </span>
          </div>
        ) : null}

        {point.lowerBound !== null &&
        point.upperBound !== null &&
        (metric === "revenue" || metric === "orders" || metric === "units") ? (
          <div className="flex items-center justify-between gap-4 text-[11px] text-text-muted">
            <span>
              Khoảng dự kiến{confidencePct ? ` ${confidencePct}%` : ""}:
            </span>
            <span className="tabular-nums">
              {metric === "revenue"
                ? `${formatCurrency(point.lowerBound, currency)} – ${formatCurrency(point.upperBound, currency)}`
                : metric === "orders"
                  ? `${formatNumberVi(point.lowerBound)} – ${formatNumberVi(point.upperBound)} đơn`
                  : `${formatNumberVi(point.lowerBound)} – ${formatNumberVi(point.upperBound)} đơn vị`}
            </span>
          </div>
        ) : null}

        {anomalyMarker ? (
          <div className="mt-1 rounded border border-danger-border bg-danger-bg/70 px-2 py-1 text-[11px] text-danger-text">
            <p className="font-semibold">
              Cảnh báo biến động:{" "}
              {formatSignedAnomalyDeltaVi(
                anomalyMarker.impact_delta,
                metric === "revenue"
                  ? "VND"
                  : metric === "orders"
                    ? "ORDERS"
                    : "UNITS",
                anomalyMarker.impact_pct,
              )}
            </p>
            <p className="line-clamp-2 text-[10px]">
              {anomalyMarker.headline_vi}
            </p>
          </div>
        ) : null}
      </div>
    </div>
  );
}

export function RevenueTrendChart({
  points,
  totalSeriesPointsCount,
  currency,
  metric,
  grain,
  compareMode,
  windowOption,
  showWindowPresets,
  showForecastOverlay,
  forecastHorizonDays,
  forecastStartDate = null,
  forecastEndDate = null,
  confidencePct,
  forecastCapabilitySummary = null,
  forecastResearchHref = "/forecasting?view=research",
  anomalyMarkers = [],
  anomaliesHref = "/decisions?tab=anomalies",
  isUpdating,
  onMetricChange,
  onGrainChange,
  onWindowChange,
}: RevenueTrendChartProps) {
  const isClient = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );
  const [showDataTable, setShowDataTable] = useState(false);
  const [seriesVisible, setSeriesVisible] = useState({
    actual: true,
    comparison: true,
    forecast: true,
    interval: true,
    anomalies: true,
  });

  const anomalyByDate = useMemo(() => {
    if (grain !== "day" || anomalyMarkers.length === 0) {
      return new Map<string, AnomalyTrendMarker>();
    }
    const visibleSet = new Set(
      points.filter((p) => p.actualValue !== null).map((p) => p.date),
    );
    return buildAnomalyMarkerMapForTrend(anomalyMarkers, metric, visibleSet);
  }, [anomalyMarkers, grain, metric, points]);

  const matchedAnomalyPoints = useMemo(
    () =>
      points.filter(
        (pt) => pt.actualValue !== null && anomalyByDate.has(pt.date),
      ),
    [anomalyByDate, points],
  );

  const forecastBoundaryDate = useMemo(() => {
    if (!showForecastOverlay || grain !== "day") {
      return null;
    }
    const firstForecastOnly = points.find(
      (pt) => pt.forecastValue !== null && pt.actualValue === null,
    );
    return firstForecastOnly?.date ?? null;
  }, [grain, points, showForecastOverlay]);

  const chartTitle =
    metric === "revenue"
      ? "Xu hướng doanh thu"
      : metric === "orders"
        ? "Xu hướng đơn hàng"
        : "Xu hướng sản lượng bán";

  const grainSuffix =
    grain === "day"
      ? "theo ngày"
      : grain === "week"
        ? "theo tuần"
        : grain === "month"
          ? "theo tháng"
          : "theo năm";

  const hasComparisonSeries =
    compareMode !== "none" &&
    points.some(
      (pt) => pt.comparisonValue !== undefined && pt.comparisonValue !== null,
    );

  const hasForecastSeries =
    (metric === "revenue" || metric === "orders" || metric === "units") &&
    grain === "day" &&
    showForecastOverlay &&
    points.some((pt) => pt.forecastValue !== null);

  const forecastRangeVi = formatForecastDateRangeVi(
    forecastStartDate,
    forecastEndDate,
  );
  const forecastPhraseVi = forecastRangeVi
    ? `dự báo cho ${forecastRangeVi}`
    : `dự báo ${forecastHorizonDays} ngày sau mốc chốt`;

  const chartDescription = hasForecastSeries
    ? metric === "revenue"
      ? `Thực tế ${grainSuffix} (${currency.toUpperCase()}) và ${forecastPhraseVi}`
      : metric === "orders"
        ? `Số đơn thực tế ${grainSuffix} và ${forecastPhraseVi}`
        : `Sản lượng thực tế ${grainSuffix} và ${forecastPhraseVi}`
    : hasComparisonSeries
      ? `Diễn biến ${grainSuffix} và đối chiếu kỳ trước`
      : metric === "revenue"
        ? `Doanh thu thực tế ${grainSuffix} · Đơn vị: ${currency.toUpperCase()}`
        : `Diễn biến thực tế ${grainSuffix} trên tập lọc hiện tại`;

  const actualPointsCount = useMemo(
    () => points.filter((p) => p.actualValue !== null).length,
    [points],
  );
  const showDotMarkers = points.length <= 45;
  const curveType = actualPointsCount <= 14 ? "linear" : "monotone";

  const isWindowNarrowed =
    showWindowPresets &&
    windowOption !== "all" &&
    typeof totalSeriesPointsCount === "number" &&
    totalSeriesPointsCount > actualPointsCount;

  const windowLabelVi =
    windowOption === "7d"
      ? "7 ngày gần nhất"
      : windowOption === "30d"
        ? "30 ngày gần nhất"
        : "90 ngày gần nhất";

  const toggleSeries = (key: keyof typeof seriesVisible) => {
    setSeriesVisible((prev) => {
      const next = { ...prev, [key]: !prev[key] };
      if (!next.actual && !next.comparison && !next.forecast) {
        return prev;
      }
      return next;
    });
  };

  return (
    <Card data-testid="dashboard-d06-trend-card">
      <CardHeader className="flex flex-col gap-2.5 pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <CardTitle className="flex items-center gap-2 whitespace-nowrap text-base">
              <BarChart3
                className="h-4 w-4 shrink-0 text-primary"
                aria-hidden="true"
              />
              <span>{chartTitle}</span>
            </CardTitle>
            <CardDescription className="text-xs">{chartDescription}</CardDescription>
          </div>

          <div
            role="group"
            aria-label="Chọn chỉ số hiển thị trên biểu đồ"
            className="inline-flex shrink-0 items-center rounded-lg border border-border bg-neutral p-0.5"
          >
            {METRIC_OPTIONS.map((opt) => (
              <button
                key={opt.key}
                type="button"
                aria-pressed={metric === opt.key}
                onClick={() => onMetricChange(opt.key)}
                className={cn(
                  "cursor-pointer rounded-md px-2.5 py-1 text-xs font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  metric === opt.key
                    ? "bg-primary text-white shadow-xs"
                    : "text-text-secondary hover:text-on-surface",
                )}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-1.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <div
              role="group"
              aria-label="Chọn mức gộp thời gian trên biểu đồ"
              className="inline-flex shrink-0 items-center rounded-lg border border-border bg-neutral p-0.5"
            >
              {GRAIN_OPTIONS.map((opt) => (
                <button
                  key={opt.key}
                  type="button"
                  disabled={isUpdating}
                  aria-pressed={grain === opt.key}
                  onClick={() => onGrainChange(opt.key)}
                  className={cn(
                    "cursor-pointer rounded-md px-2 py-1 text-xs font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-not-allowed disabled:opacity-60",
                    grain === opt.key
                      ? "bg-surface text-on-surface shadow-xs"
                      : "text-text-secondary hover:text-on-surface",
                  )}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            {showWindowPresets ? (
              <div
                role="group"
                aria-label="Phạm vi ngày nhanh trên biểu đồ"
                className="inline-flex shrink-0 items-center rounded-lg border border-border bg-neutral p-0.5"
              >
                {WINDOW_OPTIONS.map((opt) => (
                  <button
                    key={opt.key}
                    type="button"
                    disabled={isUpdating}
                    aria-pressed={windowOption === opt.key}
                    onClick={() => onWindowChange(opt.key)}
                    className={cn(
                      "cursor-pointer rounded-md px-2 py-1 text-xs font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-not-allowed disabled:opacity-60",
                      windowOption === opt.key
                        ? "bg-surface text-primary shadow-xs"
                        : "text-text-secondary hover:text-on-surface",
                    )}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            ) : null}
          </div>

          {points.length > 0 ? (
            <button
              type="button"
              data-testid="dashboard-d06-table-toggle"
              aria-expanded={showDataTable}
              onClick={() => setShowDataTable((prev) => !prev)}
              className={cn(
                "inline-flex h-7 shrink-0 cursor-pointer items-center gap-1 rounded-lg border px-2 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                showDataTable
                  ? "border-primary/40 bg-primary-soft text-primary"
                  : "border-border bg-surface text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <Table2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{showDataTable ? "Ẩn bảng" : "Bảng số liệu"}</span>
            </button>
          ) : null}
        </div>

        {isWindowNarrowed ? (
          <div
            data-testid="dashboard-d06-window-notice"
            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-primary/20 bg-primary-soft/30 px-2.5 py-1 text-[11px] text-text-secondary"
          >
            <span>
              Hiển thị <strong className="text-on-surface">{windowLabelVi}</strong>
              {hasForecastSeries ? ` + ${forecastPhraseVi}` : ""} · Các chỉ số phía trên vẫn tính đủ{" "}
              <strong className="text-on-surface tabular-nums">
                {formatNumberVi(totalSeriesPointsCount ?? actualPointsCount)} ngày
              </strong>
              .
            </span>
            <button
              type="button"
              onClick={() => onWindowChange("all")}
              className="cursor-pointer font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
            >
              Xem toàn bộ kỳ
            </button>
          </div>
        ) : null}
      </CardHeader>

      <CardContent className="space-y-2.5">
        {matchedAnomalyPoints.length > 0 ? (
          <div
            data-testid="trend-chart-anomaly-warning-banner"
            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-warning-border bg-warning-bg/55 px-2.5 py-1 text-[11px] text-warning-text"
          >
            <span className="inline-flex items-center gap-1.5 font-medium">
              <AlertTriangle
                className="h-3.5 w-3.5 shrink-0"
                aria-hidden="true"
              />
              <span>
                Phát hiện {formatNumberVi(matchedAnomalyPoints.length)} điểm biến
                động bất thường trên vùng đang xem.
              </span>
            </span>
            <Link
              href={anomaliesHref}
              className="font-semibold underline hover:opacity-80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
            >
              Xem chi tiết →
            </Link>
          </div>
        ) : null}

        {points.length === 0 ? (
          <div className="flex h-[330px] flex-col items-center justify-center rounded-lg border border-dashed border-border bg-neutral px-4 text-center">
            <CalendarDays
              className="h-8 w-8 text-text-muted"
              strokeWidth={1.5}
              aria-hidden="true"
            />
            <p className="mt-2 text-sm font-medium text-on-surface">
              Chưa có dữ liệu trong khoảng thời gian đã chọn
            </p>
            <p className="mt-1 text-xs text-text-muted">
              Hãy mở rộng khoảng ngày hoặc bỏ bớt bộ lọc để xem diễn biến.
            </p>
          </div>
        ) : !isClient ? (
          <Skeleton className="h-[330px] w-full rounded-lg" />
        ) : (
          <>
            <div className={cn("h-[330px] w-full", isUpdating && "opacity-60")}>
              <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <ComposedChart
                  data={points}
                  margin={{ top: 14, right: 16, left: 4, bottom: 4 }}
                >
                  <defs>
                    <linearGradient
                      id="retailRevenueFill"
                      x1="0"
                      y1="0"
                      x2="0"
                      y2="1"
                    >
                      <stop offset="5%" stopColor="#2457D6" stopOpacity={0.18} />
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
                    dataKey="date"
                    tickFormatter={(val: string) =>
                      formatMetricBucketAxisLabel(val, grain)
                    }
                    tick={{ fill: "#526177", fontSize: 11.5 }}
                    axisLine={{ stroke: "#DCE5EF" }}
                    tickLine={false}
                    minTickGap={22}
                  />
                  <YAxis
                    tickFormatter={(val: number) =>
                      metric === "revenue" && currency.toUpperCase() === "VND"
                        ? formatCompactVnd(val)
                        : formatNumberVi(val)
                    }
                    tick={{ fill: "#526177", fontSize: 11.5 }}
                    axisLine={false}
                    tickLine={false}
                    width={60}
                  />
                  <Tooltip
                    allowEscapeViewBox={{ x: false, y: false }}
                    wrapperStyle={{ zIndex: 35 }}
                    content={
                      <ChartTooltip
                        currency={currency}
                        metric={metric}
                        grain={grain}
                        confidencePct={confidencePct}
                        anomalyByDate={anomalyByDate}
                      />
                    }
                  />
                  {forecastBoundaryDate && seriesVisible.forecast ? (
                    <ReferenceLine
                      x={forecastBoundaryDate}
                      stroke="#0F766E"
                      strokeDasharray="3 3"
                      strokeOpacity={0.65}
                      label={{
                        value: "Bắt đầu dự báo",
                        position: "insideTopRight",
                        fill: "#0F766E",
                        fontSize: 10.5,
                        fontWeight: 600,
                      }}
                    />
                  ) : null}
                  {hasForecastSeries && seriesVisible.interval ? (
                    <Area
                      type={curveType}
                      dataKey="intervalRange"
                      stroke="none"
                      fill="#0F766E"
                      fillOpacity={0.14}
                      isAnimationActive={false}
                      connectNulls={false}
                    />
                  ) : null}
                  {hasComparisonSeries && seriesVisible.comparison ? (
                    <Line
                      type={curveType}
                      dataKey="comparisonValue"
                      stroke="#64748B"
                      strokeWidth={1.75}
                      strokeDasharray="4 4"
                      dot={
                        points.length <= 12
                          ? { r: 2.5, fill: "#64748B", strokeWidth: 0 }
                          : false
                      }
                      activeDot={{
                        r: 4,
                        fill: "#64748B",
                        stroke: "#FFFFFF",
                        strokeWidth: 1.5,
                      }}
                      isAnimationActive={false}
                      connectNulls={false}
                    />
                  ) : null}
                  {seriesVisible.actual ? (
                    <Area
                      type={curveType}
                      dataKey="actualValue"
                      stroke="#2457D6"
                      strokeWidth={2.15}
                      fillOpacity={1}
                      fill="url(#retailRevenueFill)"
                      activeDot={{
                        r: 5,
                        fill: "#2457D6",
                        stroke: "#FFFFFF",
                        strokeWidth: 2,
                      }}
                      dot={
                        showDotMarkers
                          ? { r: 2.5, fill: "#2457D6", strokeWidth: 0 }
                          : false
                      }
                      isAnimationActive={false}
                    />
                  ) : null}
                  {hasForecastSeries && seriesVisible.forecast ? (
                    <Line
                      type={curveType}
                      dataKey="forecastValue"
                      stroke="#0F766E"
                      strokeWidth={2.25}
                      strokeDasharray="5 4"
                      dot={
                        points.length <= 105
                          ? { r: 2.75, fill: "#0F766E", strokeWidth: 0 }
                          : false
                      }
                      activeDot={{
                        r: 5,
                        fill: "#0F766E",
                        stroke: "#FFFFFF",
                        strokeWidth: 2,
                      }}
                      isAnimationActive={false}
                      connectNulls={false}
                    />
                  ) : null}
                  {seriesVisible.anomalies
                    ? matchedAnomalyPoints.map((pt) => {
                        const mk = anomalyByDate.get(pt.date);
                        return (
                          <ReferenceDot
                            key={`anom-${pt.date}`}
                            x={pt.date}
                            y={pt.actualValue as number}
                            r={5}
                            fill={
                              mk?.severity === "HIGH" ? "#B91C1C" : "#B45309"
                            }
                            stroke="#FFFFFF"
                            strokeWidth={2}
                          />
                        );
                      })
                    : null}
                </ComposedChart>
              </ResponsiveContainer>
            </div>

            {/* Interactive Legend Controls */}
            <div
              role="group"
              aria-label="Chú giải và bật tắt chuỗi biểu đồ"
              className="flex flex-wrap items-center justify-center gap-2 border-t border-border pt-2.5 text-xs"
            >
              <button
                type="button"
                aria-pressed={seriesVisible.actual}
                onClick={() => toggleSeries("actual")}
                className={cn(
                  "inline-flex cursor-pointer items-center gap-2 rounded-full border px-2.5 py-0.5 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  seriesVisible.actual
                    ? "border-border bg-surface text-on-surface"
                    : "border-dashed border-border bg-neutral text-text-muted opacity-60",
                )}
              >
                <span className="h-0.5 w-4 rounded-full bg-primary" aria-hidden="true" />
                <span>
                  {metric === "revenue"
                    ? "Doanh thu thực tế"
                    : metric === "orders"
                      ? "Đơn hàng thực tế"
                      : "Sản lượng thực tế"}
                </span>
              </button>

              {hasComparisonSeries ? (
                <button
                  type="button"
                  aria-pressed={seriesVisible.comparison}
                  onClick={() => toggleSeries("comparison")}
                  className={cn(
                    "inline-flex cursor-pointer items-center gap-2 rounded-full border px-2.5 py-0.5 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    seriesVisible.comparison
                      ? "border-border bg-surface text-on-surface"
                      : "border-dashed border-border bg-neutral text-text-muted opacity-60",
                  )}
                >
                  <span
                    className="h-0.5 w-4 border-t-2 border-dashed border-[#64748B]"
                    aria-hidden="true"
                  />
                  <span>
                    {compareMode === "same_period_last_year"
                      ? "Cùng kỳ năm trước"
                      : "Kỳ liền trước"}
                  </span>
                </button>
              ) : null}

              {hasForecastSeries ? (
                <>
                  <button
                    type="button"
                    aria-pressed={seriesVisible.forecast}
                    onClick={() => toggleSeries("forecast")}
                    className={cn(
                      "inline-flex cursor-pointer items-center gap-2 rounded-full border px-2.5 py-0.5 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      seriesVisible.forecast
                        ? "border-border bg-surface text-on-surface"
                        : "border-dashed border-border bg-neutral text-text-muted opacity-60",
                    )}
                  >
                    <span
                      className="h-0.5 w-4 border-t-2 border-dashed border-secondary"
                      aria-hidden="true"
                    />
                    <span>
                      {forecastRangeVi
                        ? `Dự báo (${forecastRangeVi})`
                        : `Dự báo (${forecastHorizonDays} ngày)`}
                    </span>
                  </button>
                  {confidencePct ? (
                    <button
                      type="button"
                      aria-pressed={seriesVisible.interval}
                      onClick={() => toggleSeries("interval")}
                      className={cn(
                        "inline-flex cursor-pointer items-center gap-2 rounded-full border px-2.5 py-0.5 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                        seriesVisible.interval
                          ? "border-border bg-surface text-on-surface"
                          : "border-dashed border-border bg-neutral text-text-muted opacity-60",
                      )}
                    >
                      <span
                        className="h-2.5 w-3.5 rounded-xs bg-secondary/20 ring-1 ring-secondary/35"
                        aria-hidden="true"
                      />
                      <span>Khoảng dự kiến ({confidencePct}%)</span>
                    </button>
                  ) : null}
                </>
              ) : null}

              {matchedAnomalyPoints.length > 0 ? (
                <button
                  type="button"
                  aria-pressed={seriesVisible.anomalies}
                  onClick={() => toggleSeries("anomalies")}
                  className={cn(
                    "inline-flex cursor-pointer items-center gap-2 rounded-full border px-2.5 py-0.5 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    seriesVisible.anomalies
                      ? "border-border bg-surface text-on-surface"
                      : "border-dashed border-border bg-neutral text-text-muted opacity-60",
                  )}
                >
                  <span
                    className="h-2.5 w-2.5 rounded-full bg-danger-text ring-2 ring-white"
                    aria-hidden="true"
                  />
                  <span>
                    Điểm bất thường ({formatNumberVi(matchedAnomalyPoints.length)})
                  </span>
                </button>
              ) : null}
            </div>

            {/* Accessible Keyboard/Touch Data Table Alternative */}
            {showDataTable ? (
              <div
                data-testid="dashboard-d06-data-table"
                className="max-h-[240px] overflow-auto rounded-lg border border-border"
              >
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="sticky top-0 bg-neutral font-semibold text-text-secondary">
                    <tr className="border-b border-border">
                      <th scope="col" className="px-3 py-2">
                        Thời gian
                      </th>
                      <th scope="col" className="px-2.5 py-2 text-right">
                        Thực tế
                      </th>
                      {hasComparisonSeries ? (
                        <th scope="col" className="px-2.5 py-2 text-right">
                          Kỳ đối chiếu
                        </th>
                      ) : null}
                      {hasForecastSeries ? (
                        <th scope="col" className="px-2.5 py-2 text-right">
                          Dự báo
                        </th>
                      ) : null}
                      {hasForecastSeries && confidencePct ? (
                        <th scope="col" className="px-3 py-2 text-right">
                          Khoảng {confidencePct}%
                        </th>
                      ) : null}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border bg-surface tabular-nums">
                    {[...points].reverse().map((pt) => (
                      <tr key={pt.date} className="hover:bg-neutral/60">
                        <td className="px-3 py-1.5 font-medium text-on-surface whitespace-nowrap">
                          {formatMetricBucketTooltipLabel(
                            pt.date,
                            pt.bucketEnd,
                            grain,
                          )}
                        </td>
                        <td className="px-2.5 py-1.5 text-right font-semibold text-primary whitespace-nowrap">
                          {formatPointMetricValue(pt.actualValue, metric, currency)}
                        </td>
                        {hasComparisonSeries ? (
                          <td className="px-2.5 py-1.5 text-right text-text-secondary whitespace-nowrap">
                            {formatPointMetricValue(
                              pt.comparisonValue,
                              metric,
                              currency,
                            )}
                          </td>
                        ) : null}
                        {hasForecastSeries ? (
                          <td className="px-2.5 py-1.5 text-right font-semibold text-secondary whitespace-nowrap">
                            {formatPointMetricValue(
                              pt.forecastValue,
                              metric,
                              currency,
                            )}
                          </td>
                        ) : null}
                        {hasForecastSeries && confidencePct ? (
                          <td className="px-3 py-1.5 text-right text-text-muted whitespace-nowrap">
                            {pt.lowerBound !== null && pt.upperBound !== null
                              ? `${formatPointMetricValue(pt.lowerBound, metric, currency)} – ${formatPointMetricValue(pt.upperBound, metric, currency)}`
                              : "—"}
                          </td>
                        ) : null}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}

            {hasForecastSeries && forecastCapabilitySummary ? (
              <div
                data-testid="dashboard-d06-forecast-capability-strip"
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-subtle/70 px-3 py-1.5 text-[11px] text-text-secondary"
              >
                <span className="min-w-0 leading-relaxed">
                  Dự báo ({forecastCapabilitySummary.horizon} ngày):{" "}
                  <strong className="text-on-surface">
                    {forecastCapabilitySummary.coherence_label_vi}
                  </strong>
                  {" · "}
                  <span>{forecastCapabilitySummary.probabilistic_label_vi}</span>
                  {forecastCapabilitySummary.top_predictive_driver_label_vi ? (
                    <span>
                      {" · "}Yếu tố nhạy nhất:{" "}
                      <strong className="text-on-surface">
                        {
                          forecastCapabilitySummary.top_predictive_driver_label_vi
                        }
                      </strong>
                    </span>
                  ) : null}
                </span>
                <Link
                  href={forecastResearchHref}
                  data-testid="dashboard-d06-forecast-research-link"
                  className="shrink-0 font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                >
                  Đối chiếu &amp; yếu tố dự báo →
                </Link>
              </div>
            ) : null}
          </>
        )}
      </CardContent>
    </Card>
  );
}
