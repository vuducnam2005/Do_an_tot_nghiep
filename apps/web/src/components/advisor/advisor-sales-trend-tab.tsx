"use client";

import { useState } from "react";
import {
  ArrowDownUp,
  ChevronLeft,
  ChevronRight,
  Download,
  Info,
  Package,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  formatGrowthDisplayVi,
  getSalesTierBadgeVariant,
} from "@/components/advisor/advisor-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  formatCompactVnd,
  formatCurrency,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type {
  AdvisorSalesSortBy,
  AdvisorSalesTrendResponse,
  AdvisorSalesViewMode,
  AdvisorTrendPoint,
} from "@/types/advisor";
import type { MetricGrain } from "@/types/metrics";

function SalesTrendTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: readonly { payload?: AdvisorTrendPoint }[];
}) {
  const pt = payload?.[0]?.payload;
  if (!active || !pt) return null;
  const dateLabel =
    pt.bucket_start === pt.bucket_end
      ? formatDateVi(pt.bucket_start)
      : `${formatDateVi(pt.bucket_start)} – ${formatDateVi(pt.bucket_end)}`;
  return (
    <div className="rounded-lg border border-border bg-surface px-3 py-2 text-xs shadow-md">
      <p className="font-semibold text-on-surface">
        {dateLabel}
        {pt.is_partial ? " (chưa trọn mốc)" : ""}
      </p>
      <div className="mt-1 space-y-0.5 text-text-secondary">
        <div className="flex items-center justify-between gap-4">
          <span>Doanh thu kỳ đang xem:</span>
          <strong className="tabular-nums text-primary">
            {pt.revenue_vnd !== null
              ? formatCurrency(pt.revenue_vnd)
              : "Chưa ghi nhận"}
          </strong>
        </div>
        {pt.orders_count !== null ? (
          <div className="flex items-center justify-between gap-4">
            <span>Số đơn hàng:</span>
            <span className="tabular-nums text-on-surface">
              {formatNumberVi(pt.orders_count)} đơn
            </span>
          </div>
        ) : null}
        {pt.units_sold !== null ? (
          <div className="flex items-center justify-between gap-4">
            <span>Tổng sản lượng:</span>
            <span className="tabular-nums text-on-surface">
              {formatNumberVi(pt.units_sold)} đơn vị
            </span>
          </div>
        ) : null}
        {pt.comparison_revenue_vnd !== null ? (
          <div className="flex items-center justify-between gap-4 border-t border-border pt-1">
            <span>Kỳ đối chiếu:</span>
            <span className="tabular-nums text-on-surface">
              {formatCurrency(pt.comparison_revenue_vnd)}
            </span>
          </div>
        ) : null}
        {pt.forecast_revenue_vnd !== null ? (
          <div className="flex items-center justify-between gap-4 border-t border-border pt-1">
            <span>Dự báo tổng doanh thu:</span>
            <strong className="tabular-nums text-secondary">
              {formatCurrency(pt.forecast_revenue_vnd)}
            </strong>
          </div>
        ) : null}
      </div>
    </div>
  );
}

interface BarDatum {
  product_id: string;
  shortName: string;
  fullName: string;
  revenue: number;
  share: number;
  orders: number;
  units: number;
  unitLabel: string;
}

function ProductRankTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: readonly { payload?: BarDatum }[];
}) {
  const item = payload?.[0]?.payload;
  if (!active || !item) return null;
  return (
    <div className="rounded-lg border border-border bg-surface px-3 py-2 text-xs shadow-md">
      <p className="font-semibold text-on-surface">{item.fullName}</p>
      <div className="mt-1 space-y-0.5 text-text-secondary">
        <div className="flex items-center justify-between gap-4">
          <span>Doanh thu:</span>
          <strong className="tabular-nums text-primary">
            {formatCurrency(item.revenue)}
          </strong>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span>Tỷ trọng doanh thu:</span>
          <span className="tabular-nums text-on-surface">
            {item.share.toFixed(1).replace(".", ",")}%
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span>Số đơn có mặt hàng:</span>
          <span className="tabular-nums text-on-surface">
            {formatNumberVi(item.orders)} đơn
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span>Sản lượng:</span>
          <span className="tabular-nums text-on-surface">
            {formatNumberVi(item.units)} {item.unitLabel}
          </span>
        </div>
      </div>
    </div>
  );
}

interface AdvisorSalesTrendTabProps {
  data: AdvisorSalesTrendResponse;
  viewMode: AdvisorSalesViewMode;
  grain: MetricGrain;
  sortBy: AdvisorSalesSortBy;
  sortDir: "asc" | "desc";
  page: number;
  exporting: boolean;
  onChangeViewMode: (mode: AdvisorSalesViewMode) => void;
  onChangeGrain: (grain: MetricGrain) => void;
  onChangeSort: (sortBy: AdvisorSalesSortBy, sortDir: "asc" | "desc") => void;
  onChangePage: (page: number) => void;
  onInspectProduct: (productId: string) => void;
  onExportCsv: () => void;
}

const VIEW_MODES: readonly { key: AdvisorSalesViewMode; label: string }[] = [
  { key: "all", label: "Toàn bộ danh mục" },
  { key: "best_sellers", label: "Bán chạy" },
  { key: "slow_movers", label: "Bán chậm" },
  { key: "no_sales", label: "Chưa phát sinh bán" },
  { key: "rising", label: "Đang tăng" },
  { key: "declining", label: "Đang giảm" },
] as const;

export function AdvisorSalesTrendTab({
  data,
  viewMode,
  grain,
  sortBy,
  sortDir,
  page,
  exporting,
  onChangeViewMode,
  onChangeGrain,
  onChangeSort,
  onChangePage,
  onInspectProduct,
  onExportCsv,
}: AdvisorSalesTrendTabProps) {
  const [showTrendTable, setShowTrendTable] = useState(false);
  const canSeeCost = data.scope.cost_visibility === "VISIBLE";

  const barData: BarDatum[] = data.top_chart_items.slice(0, 8).map((item) => ({
    product_id: item.product_id,
    shortName:
      item.product_name.length > 26
        ? `${item.product_name.slice(0, 25)}…`
        : item.product_name,
    fullName: item.product_name,
    revenue: item.revenue_vnd,
    share: item.revenue_share_pct ?? 0,
    orders: item.distinct_orders,
    units: item.units_sold,
    unitLabel: item.unit ?? "đơn vị",
  }));

  const hasComparisonLine = data.trend_series.some(
    (p) => p.comparison_revenue_vnd !== null,
  );
  const hasForecastLine = data.trend_series.some(
    (p) => p.forecast_revenue_vnd !== null,
  );

  return (
    <div className="space-y-5" data-testid="advisor-panel-sales">
      {/* Compact Control Row */}
      <div className="flex flex-col gap-3 rounded-xl border border-border bg-surface p-3.5 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Chế độ xem sức bán">
          {VIEW_MODES.map((m) => (
            <button
              key={m.key}
              type="button"
              onClick={() => onChangeViewMode(m.key)}
              data-testid={`advisor-sales-mode-${m.key}`}
              className={cn(
                "cursor-pointer rounded-lg px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                viewMode === m.key
                  ? "bg-primary text-white shadow-xs"
                  : "border border-border bg-surface-subtle/70 text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              {m.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-1.5 text-xs text-text-secondary">
            <span>Nhịp biểu đồ</span>
            <select
              aria-label="Mức gộp biểu đồ xu hướng"
              value={grain}
              onChange={(e) => onChangeGrain(e.target.value as MetricGrain)}
              className="h-8 rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus:outline-none focus:ring-2 focus:ring-primary"
            >
              <option value="day">Theo ngày</option>
              <option value="week">Theo tuần</option>
              <option value="month">Theo tháng</option>
            </select>
          </label>

          <label className="flex items-center gap-1.5 text-xs text-text-secondary">
            <ArrowDownUp className="h-3.5 w-3.5" aria-hidden="true" />
            <select
              aria-label="Sắp xếp danh sách mặt hàng"
              value={`${sortBy}:${sortDir}`}
              onChange={(e) => {
                const [nextBy, nextDir] = e.target.value.split(":") as [
                  AdvisorSalesSortBy,
                  "asc" | "desc",
                ];
                onChangeSort(nextBy, nextDir);
              }}
              className="h-8 rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus:outline-none focus:ring-2 focus:ring-primary"
            >
              <option value="revenue:desc">Doanh thu cao → thấp</option>
              <option value="revenue:asc">Doanh thu thấp → cao</option>
              <option value="distinct_orders:desc">Số đơn nhiều → ít</option>
              <option value="quantity:desc">Sản lượng cao → thấp</option>
              <option value="growth_pct:desc">Tăng mạnh nhất</option>
              <option value="growth_pct:asc">Giảm mạnh nhất</option>
            </select>
          </label>

          <Button
            size="sm"
            variant="outline"
            onClick={onExportCsv}
            disabled={exporting}
            data-testid="advisor-sales-export-csv"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{exporting ? "Đang xuất…" : "Xuất bảng"}</span>
          </Button>
        </div>
      </div>

      {/* Charts Row: Trend Comparison + Top Horizontal Bar */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <Card className="min-w-0 xl:col-span-7">
          <CardHeader className="pb-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle className="text-sm">
                  Xu hướng doanh thu theo thời gian
                </CardTitle>
                <CardDescription className="text-xs">
                  Ngày thiếu dữ liệu để trống rõ ràng, không làm mượt tạo biến động giả
                </CardDescription>
              </div>
              <button
                type="button"
                onClick={() => setShowTrendTable((prev) => !prev)}
                className="text-xs font-medium text-primary hover:underline"
              >
                {showTrendTable ? "Ẩn bảng số liệu" : "Xem bảng giá trị"}
              </button>
            </div>
          </CardHeader>
          <CardContent className="space-y-3 pt-1">
            {data.trend_series.length === 0 ? (
              <p className="py-12 text-center text-xs text-text-secondary">
                Chưa có dữ liệu chuỗi thời gian trong khoảng chọn.
              </p>
            ) : (
              <div className="h-[270px] w-full min-w-0">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={data.trend_series}
                    margin={{ top: 8, right: 12, left: 4, bottom: 4 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis
                      dataKey="label"
                      tick={{ fontSize: 11, fill: "#64748b" }}
                      interval="preserveStartEnd"
                    />
                    <YAxis
                      tickFormatter={(v: number) => formatCompactVnd(v)}
                      tick={{ fontSize: 11, fill: "#64748b" }}
                      width={62}
                    />
                    <Tooltip content={<SalesTrendTooltip />} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line
                      type="linear"
                      dataKey="revenue_vnd"
                      name="Kỳ đang xem"
                      stroke="#2457D6"
                      strokeWidth={2.2}
                      dot={false}
                      connectNulls={false}
                      isAnimationActive={false}
                    />
                    {hasComparisonLine ? (
                      <Line
                        type="linear"
                        dataKey="comparison_revenue_vnd"
                        name="Kỳ đối chiếu"
                        stroke="#94A3B8"
                        strokeWidth={1.6}
                        strokeDasharray="5 4"
                        dot={false}
                        connectNulls={false}
                        isAnimationActive={false}
                      />
                    ) : null}
                    {hasForecastLine ? (
                      <Line
                        type="linear"
                        dataKey="forecast_revenue_vnd"
                        name="Dự báo tổng doanh thu"
                        stroke="#0F766E"
                        strokeWidth={2}
                        strokeDasharray="3 3"
                        dot={{ r: 2.5 }}
                        connectNulls={false}
                        isAnimationActive={false}
                      />
                    ) : null}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}

            {data.forecast_series_note_vi ? (
              <p className="text-[11px] text-text-secondary">
                • {data.forecast_series_note_vi}
              </p>
            ) : null}

            {showTrendTable && data.trend_series.length > 0 ? (
              <div className="max-h-48 overflow-auto rounded-lg border border-border">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-surface-subtle text-text-secondary">
                    <tr>
                      <th className="px-2.5 py-1.5 font-medium">Mốc</th>
                      <th className="px-2.5 py-1.5 text-right font-medium">
                        Doanh thu kỳ
                      </th>
                      <th className="px-2.5 py-1.5 text-right font-medium">
                        Kỳ đối chiếu
                      </th>
                      <th className="px-2.5 py-1.5 text-right font-medium">
                        Số đơn
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {data.trend_series.map((pt) => (
                      <tr key={pt.bucket_key}>
                        <td className="px-2.5 py-1.5 font-medium">{pt.label}</td>
                        <td className="px-2.5 py-1.5 text-right tabular-nums">
                          {pt.revenue_vnd !== null
                            ? formatCurrency(pt.revenue_vnd)
                            : "Không ghi nhận"}
                        </td>
                        <td className="px-2.5 py-1.5 text-right tabular-nums text-text-secondary">
                          {pt.comparison_revenue_vnd !== null
                            ? formatCurrency(pt.comparison_revenue_vnd)
                            : "—"}
                        </td>
                        <td className="px-2.5 py-1.5 text-right tabular-nums">
                          {pt.orders_count !== null
                            ? formatNumberVi(pt.orders_count)
                            : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </CardContent>
        </Card>

        <Card className="min-w-0 xl:col-span-5">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">
              Mặt hàng nổi bật theo bộ lọc ({formatNumberVi(data.total_items)} mặt hàng)
            </CardTitle>
            <CardDescription className="text-xs">
              Bấm vào một thanh hoặc dòng trong bảng để mở chi tiết mặt hàng
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-1">
            {barData.length === 0 ? (
              <p className="py-12 text-center text-xs text-text-secondary">
                Không có mặt hàng nào khớp chế độ xem đang chọn.
              </p>
            ) : (
              <div className="h-[270px] w-full min-w-0">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={barData}
                    layout="vertical"
                    margin={{ top: 4, right: 16, left: 4, bottom: 4 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                    <XAxis
                      type="number"
                      tickFormatter={(v: number) => formatCompactVnd(v)}
                      tick={{ fontSize: 11, fill: "#64748b" }}
                    />
                    <YAxis
                      type="category"
                      dataKey="shortName"
                      width={132}
                      tick={{ fontSize: 11, fill: "#334155" }}
                    />
                    <Tooltip content={<ProductRankTooltip />} />
                    <Bar
                      dataKey="revenue"
                      fill="#2457D6"
                      radius={[0, 4, 4, 0]}
                      isAnimationActive={false}
                      className="cursor-pointer"
                      onClick={(entry) => {
                        const pid = (entry as unknown as { product_id?: string })
                          ?.product_id;
                        if (pid) onInspectProduct(pid);
                      }}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Category & Branch/Channel Mix + Denominator Explanations */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Card className="min-w-0 lg:col-span-8">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">
              Cơ cấu mua theo danh mục (Top 7 + Khác đối soát tổng)
            </CardTitle>
            <CardDescription className="text-xs">
              {data.order_penetration_note_vi}
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-1">
            {data.category_mix.length === 0 ? (
              <p className="py-6 text-center text-xs text-text-secondary">
                Chưa có doanh thu theo danh mục trong phạm vi này.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-border text-text-secondary">
                      <th className="py-2 pr-3 font-medium">Danh mục</th>
                      <th className="px-2 py-2 text-right font-medium">
                        Doanh thu
                      </th>
                      <th className="px-2 py-2 text-right font-medium">
                        Tỷ trọng DT
                      </th>
                      <th className="px-2 py-2 text-right font-medium">
                        Tỷ lệ đơn có nhóm hàng
                      </th>
                      <th className="py-2 pl-2 text-right font-medium">
                        So kỳ
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {data.category_mix.map((c) => {
                      const g = formatGrowthDisplayVi(
                        c.revenue_growth_pct,
                        c.growth_status,
                      );
                      return (
                        <tr key={c.category}>
                          <td className="py-2 pr-3 font-medium text-on-surface">
                            {c.category}
                          </td>
                          <td className="px-2 py-2 text-right font-semibold tabular-nums">
                            {formatCurrency(c.revenue_vnd)}
                          </td>
                          <td className="px-2 py-2 text-right tabular-nums">
                            {c.revenue_share_pct !== null
                              ? `${c.revenue_share_pct.toFixed(1).replace(".", ",")}%`
                              : "—"}
                          </td>
                          <td className="px-2 py-2 text-right tabular-nums text-text-secondary">
                            {c.order_penetration_pct !== null
                              ? `${c.order_penetration_pct.toFixed(1).replace(".", ",")}% (${formatNumberVi(c.distinct_orders)} đơn)`
                              : `${formatNumberVi(c.distinct_orders)} đơn`}
                          </td>
                          <td className="py-2 pl-2 text-right tabular-nums">
                            <span
                              className={cn(
                                "font-medium",
                                g.tone === "positive" && "text-emerald-700",
                                g.tone === "negative" && "text-red-700",
                                g.tone === "neutral" && "text-text-muted",
                              )}
                            >
                              {g.text}
                            </span>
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

        <Card className="min-w-0 lg:col-span-4">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Cơ cấu chi nhánh & kênh bán</CardTitle>
            <CardDescription className="text-xs">
              Phản ánh đúng giao dịch đã ghi nhận trong phạm vi được phép
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 pt-1 text-xs">
            <div className="space-y-1.5">
              <p className="font-semibold text-on-surface">Theo chi nhánh</p>
              {data.branch_mix.length === 0 ? (
                <p className="text-text-secondary">Chưa có dữ liệu.</p>
              ) : (
                data.branch_mix.map((b) => (
                  <div key={b.key} className="space-y-0.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-on-surface">{b.label}</span>
                      <span className="shrink-0 font-semibold tabular-nums">
                        {b.revenue_share_pct !== null
                          ? `${b.revenue_share_pct.toFixed(1).replace(".", ",")}%`
                          : "—"}
                      </span>
                    </div>
                    <div className="h-1.5 overflow-hidden rounded-full bg-surface-subtle">
                      <div
                        className="h-full rounded-full bg-primary"
                        style={{
                          width: `${Math.min(100, Math.max(0, b.revenue_share_pct ?? 0))}%`,
                        }}
                      />
                    </div>
                  </div>
                ))
              )}
            </div>

            {data.channel_mix.length > 0 ? (
              <div className="space-y-1.5 border-t border-border pt-2.5">
                <p className="font-semibold text-on-surface">Theo kênh bán</p>
                {data.channel_mix.map((ch) => (
                  <div key={ch.key} className="space-y-0.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-on-surface">{ch.label}</span>
                      <span className="shrink-0 font-semibold tabular-nums">
                        {ch.revenue_share_pct !== null
                          ? `${ch.revenue_share_pct.toFixed(1).replace(".", ",")}%`
                          : "—"}
                      </span>
                    </div>
                    <div className="h-1.5 overflow-hidden rounded-full bg-surface-subtle">
                      <div
                        className="h-full rounded-full bg-secondary"
                        style={{
                          width: `${Math.min(100, Math.max(0, ch.revenue_share_pct ?? 0))}%`,
                        }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            ) : null}

            <div className="rounded-lg border border-border bg-surface-subtle/60 p-2.5 text-[11px] leading-relaxed text-text-secondary space-y-1">
              <div className="flex items-start gap-1.5">
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
                <span>{data.unit_compatibility_note_vi}</span>
              </div>
              <p className="pl-5 text-text-muted">
                Tỷ lệ đơn có mặt hàng tính trên tổng số đơn trong kỳ, không phải số người mua riêng lẻ; hệ thống không suy diễn sở thích hay tỷ lệ mua lại khi thiếu định danh khách hàng.
              </p>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Full-Scope Ranked Product Table */}
      <Card>
        <CardHeader className="pb-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="text-sm">
                Xếp hạng đầy đủ mặt hàng trong phạm vi
              </CardTitle>
              <CardDescription className="text-xs">
                Phân nhóm Bán chạy / Bán chậm được xếp hạng tương đối theo kết quả trong kỳ đang lọc (ngưỡng tham khảo phân tích, không phải quy chuẩn cố định của doanh nghiệp). Đã bao gồm mặt hàng chưa phát sinh bán.
              </CardDescription>
            </div>
            <div className="flex flex-wrap gap-1.5 text-[11px]">
              <Badge variant="success">
                Bán tốt: {formatNumberVi(data.tier_counts.BEST_SELLER ?? 0)}
              </Badge>
              <Badge variant="warning">
                Bán chậm:{" "}
                {formatNumberVi(
                  (data.tier_counts.SLOW_MOVING ?? 0) +
                    (data.tier_counts.NO_SALES_IN_PERIOD ?? 0),
                )}
              </Badge>
              <Badge variant="danger">
                Hết hàng 0 đơn:{" "}
                {formatNumberVi(data.tier_counts.OUT_OF_STOCK_NO_SALES ?? 0)}
              </Badge>
            </div>
          </div>
        </CardHeader>
        <CardContent className="pt-1">
          {data.items.length === 0 ? (
            <p className="py-8 text-center text-xs text-text-secondary">
              Không có mặt hàng nào phù hợp bộ lọc đang chọn.
            </p>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-border text-text-secondary">
                      <th className="py-2 pr-2 font-medium">#</th>
                      <th className="px-2 py-2 font-medium">Mặt hàng</th>
                      <th className="px-2 py-2 font-medium">Phân nhóm</th>
                      <th className="px-2 py-2 text-right font-medium">
                        Doanh thu
                      </th>
                      <th className="px-2 py-2 text-right font-medium">
                        Sản lượng
                      </th>
                      <th className="px-2 py-2 text-right font-medium">
                        Tỷ trọng / Đơn
                      </th>
                      <th className="px-2 py-2 text-right font-medium">
                        So kỳ
                      </th>
                      {canSeeCost ? (
                        <th className="px-2 py-2 text-right font-medium">
                          Biên kỳ
                        </th>
                      ) : null}
                      <th className="py-2 pl-2 text-right font-medium">
                        Chi tiết
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {data.items.map((item) => {
                      const g = formatGrowthDisplayVi(
                        item.revenue_growth_pct,
                        item.growth_status,
                      );
                      return (
                        <tr
                          key={item.product_id}
                          className="transition-colors hover:bg-surface-subtle/60"
                        >
                          <td className="py-2.5 pr-2 font-medium tabular-nums text-text-muted">
                            {item.rank}
                          </td>
                          <td className="px-2 py-2.5">
                            <button
                              type="button"
                              onClick={() => onInspectProduct(item.product_id)}
                              className="text-left font-semibold text-on-surface hover:text-primary hover:underline"
                            >
                              {item.product_name}
                            </button>
                            <div className="text-[11px] text-text-muted">
                              {item.category}
                              {item.on_hand_quantity !== null
                                ? ` • Tồn hiện tại: ${formatNumberVi(item.on_hand_quantity)} ${item.unit ?? ""}`.trim()
                                : ""}
                            </div>
                          </td>
                          <td className="px-2 py-2.5">
                            <Badge
                              variant={getSalesTierBadgeVariant(item.sales_tier)}
                              title={item.tier_basis_vi}
                            >
                              {item.sales_tier_label_vi}
                            </Badge>
                            <div className="mt-0.5 max-w-[220px] truncate text-[10.5px] text-text-muted" title={item.tier_basis_vi}>
                              {item.tier_basis_vi}
                            </div>
                          </td>
                          <td className="px-2 py-2.5 text-right font-semibold tabular-nums">
                            {formatCurrency(item.revenue_vnd)}
                          </td>
                          <td className="px-2 py-2.5 text-right tabular-nums">
                            {formatNumberVi(item.units_sold)}{" "}
                            <span className="text-text-muted">
                              {item.unit ?? ""}
                            </span>
                          </td>
                          <td className="px-2 py-2.5 text-right tabular-nums text-text-secondary">
                            <div>
                              {item.revenue_share_pct !== null
                                ? `${item.revenue_share_pct.toFixed(1).replace(".", ",")}% DT`
                                : "—"}
                            </div>
                            <div className="text-[11px] text-text-muted">
                              {item.order_penetration_pct !== null
                                ? `${item.order_penetration_pct.toFixed(1).replace(".", ",")}% đơn (${formatNumberVi(item.distinct_orders)})`
                                : `${formatNumberVi(item.distinct_orders)} đơn`}
                            </div>
                          </td>
                          <td className="px-2 py-2.5 text-right tabular-nums">
                            <span
                              className={cn(
                                "font-medium",
                                g.tone === "positive" && "text-emerald-700",
                                g.tone === "negative" && "text-red-700",
                                g.tone === "warning" && "text-amber-700",
                                g.tone === "neutral" && "text-text-muted",
                              )}
                            >
                              {g.text}
                            </span>
                          </td>
                          {canSeeCost ? (
                            <td className="px-2 py-2.5 text-right tabular-nums">
                              {item.period_gross_margin_pct !== null
                                ? `${item.period_gross_margin_pct.toFixed(1).replace(".", ",")}%`
                                : "Chưa rõ"}
                            </td>
                          ) : null}
                          <td className="py-2.5 pl-2 text-right">
                            <Button
                              size="sm"
                              variant="outline"
                              aria-label={`Xem chi tiết ${item.product_name}`}
                              onClick={() => onInspectProduct(item.product_id)}
                            >
                              <Package className="h-3.5 w-3.5" aria-hidden="true" />
                              <span className="hidden sm:inline">Xem</span>
                            </Button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {data.total_pages > 1 ? (
                <div className="mt-3 flex items-center justify-between border-t border-border pt-3 text-xs text-text-secondary">
                  <span>
                    Trang {page} / {data.total_pages} ({formatNumberVi(data.total_items)} mặt hàng)
                  </span>
                  <div className="flex items-center gap-1.5">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={page <= 1}
                      onClick={() => onChangePage(page - 1)}
                    >
                      <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Trước</span>
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={page >= data.total_pages}
                      onClick={() => onChangePage(page + 1)}
                    >
                      <span>Sau</span>
                      <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Button>
                  </div>
                </div>
              ) : null}
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
