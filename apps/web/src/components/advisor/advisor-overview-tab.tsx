"use client";

import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Banknote,
  Boxes,
  CalendarClock,
  CheckCircle2,
  Info,
  Package,
  ShoppingBag,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  formatGrowthDisplayVi,
  formatMarginDeltaPpVi,
  getActionBadgeVariant,
  getPriorityBadgeLabelVi,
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
  AdvisorOverviewResponse,
  AdvisorProfitFilter,
  AdvisorSalesViewMode,
  AdvisorStockFilter,
  AdvisorTabKey,
  AdvisorTrendPoint,
} from "@/types/advisor";

export interface OverviewDrilldownPreset {
  salesMode?: AdvisorSalesViewMode;
  stockFilter?: AdvisorStockFilter;
  profitFilter?: AdvisorProfitFilter;
}

interface AdvisorOverviewTabProps {
  data: AdvisorOverviewResponse;
  canViewInventory: boolean;
  canUseAi: boolean;
  onSelectTab: (tab: AdvisorTabKey, preset?: OverviewDrilldownPreset) => void;
  onInspectProduct: (productId: string) => void;
  onAskAi: (question: string) => void;
}

function OverviewTrendTooltip({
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
      <p className="font-semibold text-on-surface">{dateLabel}</p>
      <div className="mt-1 space-y-0.5 text-text-secondary">
        <div className="flex items-center justify-between gap-4">
          <span>Doanh thu kỳ này:</span>
          <strong className="tabular-nums text-primary">
            {pt.revenue_vnd !== null
              ? formatCurrency(pt.revenue_vnd)
              : "Không phát sinh"}
          </strong>
        </div>
        {pt.comparison_revenue_vnd !== null ? (
          <div className="flex items-center justify-between gap-4">
            <span>Kỳ đối chiếu:</span>
            <span className="tabular-nums text-on-surface">
              {formatCurrency(pt.comparison_revenue_vnd)}
            </span>
          </div>
        ) : null}
        {pt.orders_count !== null ? (
          <div className="flex items-center justify-between gap-4">
            <span>Số đơn hàng:</span>
            <span className="tabular-nums text-on-surface">
              {formatNumberVi(pt.orders_count)} đơn
            </span>
          </div>
        ) : null}
      </div>
    </div>
  );
}

export function AdvisorOverviewTab({
  data,
  canViewInventory,
  canUseAi,
  onSelectTab,
  onInspectProduct,
  onAskAi,
}: AdvisorOverviewTabProps) {
  const revGrowth = formatGrowthDisplayVi(
    data.revenue_growth_pct,
    data.revenue_growth_status,
  );
  const marginDelta = formatMarginDeltaPpVi(data.margin_delta_pp);
  const canSeeCost = data.scope.cost_visibility === "VISIBLE";
  const trendSeries = data.trend_series ?? [];
  const topCategories = data.top_categories ?? [];
  const topProducts = data.top_products ?? [];
  const hasComparisonLine = trendSeries.some(
    (pt) => pt.comparison_revenue_vnd !== null,
  );

  return (
    <div className="space-y-5" data-testid="advisor-panel-overview">
      {/* 4 Interactive Executive Summary Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <button
          type="button"
          onClick={() => onSelectTab("sales", { salesMode: "all" })}
          data-testid="advisor-kpi-revenue"
          className="group rounded-xl border border-primary/25 bg-surface p-4 text-left shadow-xs transition-colors hover:border-primary/50 hover:bg-primary-soft/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-text-secondary">
              Doanh thu trong kỳ
            </span>
            <Banknote className="h-4 w-4 text-primary" aria-hidden="true" />
          </div>
          <p className="mt-2 text-2xl font-bold tracking-tight tabular-nums text-on-surface">
            {formatCurrency(data.total_revenue_vnd)}
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
            <Badge
              variant={
                revGrowth.tone === "positive"
                  ? "success"
                  : revGrowth.tone === "negative"
                    ? "danger"
                    : revGrowth.tone === "warning"
                      ? "warning"
                      : "neutral"
              }
            >
              {revGrowth.text}
            </Badge>
            <span className="text-text-muted">
              {formatNumberVi(data.total_distinct_orders)} đơn hàng
            </span>
          </div>
          <p className="mt-2 inline-flex items-center gap-1 text-[11px] font-medium text-primary group-hover:underline">
            <span>Xem sức bán &amp; xu hướng</span>
            <ArrowRight className="h-3 w-3" aria-hidden="true" />
          </p>
        </button>

        <button
          type="button"
          onClick={() =>
            onSelectTab("sales", {
              salesMode:
                data.unsold_in_stock_count > 0 ? "no_sales" : "best_sellers",
            })
          }
          data-testid="advisor-kpi-coverage"
          className="group rounded-xl border border-border bg-surface p-4 text-left shadow-xs transition-colors hover:border-primary/40 hover:bg-surface-subtle/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-text-secondary">
              Độ phủ bán hàng danh mục
            </span>
            <ShoppingBag className="h-4 w-4 text-primary" aria-hidden="true" />
          </div>
          <p className="mt-2 text-2xl font-bold tracking-tight tabular-nums text-on-surface">
            {formatNumberVi(data.sold_products_count)} /{" "}
            {formatNumberVi(data.active_catalog_products_count)}
          </p>
          <p className="mt-2 text-xs text-text-secondary">
            mặt hàng có đơn •{" "}
            <span className="font-medium text-on-surface">
              {formatNumberVi(data.unsold_in_stock_count)}
            </span>{" "}
            còn tồn chưa phát sinh bán
          </p>
          <p className="mt-2 inline-flex items-center gap-1 text-[11px] font-medium text-primary group-hover:underline">
            <span>
              {data.unsold_in_stock_count > 0
                ? "Mở danh sách chưa phát sinh bán"
                : "Mở bảng xếp hạng mặt hàng"}
            </span>
            <ArrowRight className="h-3 w-3" aria-hidden="true" />
          </p>
        </button>

        {canSeeCost ? (
          <button
            type="button"
            onClick={() =>
              onSelectTab("profit", {
                profitFilter:
                  (data.loss_making_products_count ?? 0) > 0 ? "loss" : "all",
              })
            }
            data-testid="advisor-kpi-profit"
            className="group rounded-xl border border-border bg-surface p-4 text-left shadow-xs transition-colors hover:border-primary/40 hover:bg-surface-subtle/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-text-secondary">
                Lãi gộp trong kỳ
              </span>
              <TrendingUp
                className="h-4 w-4 text-emerald-600"
                aria-hidden="true"
              />
            </div>
            <p
              className={cn(
                "mt-2 text-2xl font-bold tracking-tight tabular-nums",
                data.total_gross_profit_vnd !== null &&
                  data.total_gross_profit_vnd < 0
                  ? "text-danger-text"
                  : "text-on-surface",
              )}
            >
              {data.total_gross_profit_vnd !== null
                ? formatCurrency(data.total_gross_profit_vnd)
                : "Chưa đủ giá vốn"}
            </p>
            <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
              {data.gross_margin_pct !== null ? (
                <Badge
                  variant={
                    data.gross_margin_pct < 0
                      ? "danger"
                      : data.gross_margin_pct < 15
                        ? "warning"
                        : "success"
                  }
                >
                  Biên {data.gross_margin_pct.toFixed(1).replace(".", ",")}%
                </Badge>
              ) : null}
              {data.margin_delta_pp !== null ? (
                <span className="text-text-muted">{marginDelta.text}</span>
              ) : null}
              {data.cost_basis_label_vi ? (
                <span className="text-text-muted">
                  • {data.cost_basis_label_vi}
                </span>
              ) : null}
            </div>
            <p className="mt-2 inline-flex items-center gap-1 text-[11px] font-medium text-primary group-hover:underline">
              <span>Mở chi tiết lãi gộp</span>
              <ArrowRight className="h-3 w-3" aria-hidden="true" />
            </p>
          </button>
        ) : (
          <button
            type="button"
            onClick={() => onSelectTab("sales", { salesMode: "all" })}
            data-testid="advisor-kpi-aov"
            className="group rounded-xl border border-border bg-surface p-4 text-left shadow-xs transition-colors hover:border-primary/40 hover:bg-surface-subtle/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-text-secondary">
                Giá trị đơn bình quân
              </span>
              <TrendingUp className="h-4 w-4 text-primary" aria-hidden="true" />
            </div>
            <p className="mt-2 text-2xl font-bold tracking-tight tabular-nums text-on-surface">
              {data.average_order_value_vnd !== null
                ? formatCurrency(data.average_order_value_vnd)
                : "Chưa có đơn"}
            </p>
            <p className="mt-2 text-xs text-text-secondary">
              Tính trên tổng số đơn duy nhất trong phạm vi
            </p>
            <p className="mt-2 inline-flex items-center gap-1 text-[11px] font-medium text-primary group-hover:underline">
              <span>Xem cơ cấu đơn hàng</span>
              <ArrowRight className="h-3 w-3" aria-hidden="true" />
            </p>
          </button>
        )}

        <button
          type="button"
          disabled={!canViewInventory}
          onClick={() =>
            canViewInventory &&
            onSelectTab("inventory", {
              stockFilter:
                data.expired_or_near_7d_lots_count > 0
                  ? "expiry_risk"
                  : data.out_of_stock_products_count > 0
                    ? "out_of_stock"
                    : data.low_stock_products_count > 0
                      ? "low_stock"
                      : "all",
            })
          }
          data-testid="advisor-kpi-inventory"
          className={cn(
            "group rounded-xl border border-border bg-surface p-4 text-left shadow-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
            canViewInventory
              ? "cursor-pointer hover:border-primary/40 hover:bg-surface-subtle/40"
              : "cursor-default opacity-80",
          )}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-text-secondary">
              Tồn kho &amp; hạn dùng ({formatDateVi(data.scope.inventory_as_of_date)})
            </span>
            <CalendarClock
              className="h-4 w-4 text-amber-600"
              aria-hidden="true"
            />
          </div>
          <p className="mt-2 text-2xl font-bold tracking-tight tabular-nums text-on-surface">
            {formatNumberVi(data.out_of_stock_products_count)} hết ·{" "}
            {formatNumberVi(data.low_stock_products_count)} sắp thiếu
          </p>
          <p className="mt-2 text-xs text-text-secondary">
            {data.has_lot_data ? (
              <>
                <span className="font-medium text-danger-text">
                  {formatNumberVi(data.expired_or_near_7d_lots_count)} lô
                </span>{" "}
                quá hạn/≤7 ngày • phủ lô{" "}
                {data.lot_coverage_pct !== null
                  ? `${data.lot_coverage_pct.toFixed(1).replace(".", ",")}%`
                  : "0%"}
              </>
            ) : (
              <span>Chưa có thông tin hạn dùng — cần bổ sung lô</span>
            )}
          </p>
          {canViewInventory ? (
            <p className="mt-2 inline-flex items-center gap-1 text-[11px] font-medium text-primary group-hover:underline">
              <span>Mở tồn kho &amp; hạn dùng</span>
              <ArrowRight className="h-3 w-3" aria-hidden="true" />
            </p>
          ) : null}
        </button>
      </div>

      {/* Executive Trend Chart + Top Contributing Groups & Products */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12 items-start">
        <Card className="xl:col-span-7">
          <CardHeader className="pb-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle className="text-sm">
                  Diễn biến doanh thu trong kỳ
                </CardTitle>
                <CardDescription className="text-xs">
                  Đường liền là kỳ đang xem, nét đứt là kỳ đối chiếu (nếu có dữ liệu)
                </CardDescription>
              </div>
              <button
                type="button"
                onClick={() => onSelectTab("sales", { salesMode: "all" })}
                className="inline-flex cursor-pointer items-center gap-1 text-xs font-medium text-primary hover:underline"
              >
                <span>Phân tích sâu</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>
          </CardHeader>
          <CardContent className="pt-1">
            {trendSeries.length === 0 ? (
              <p className="py-10 text-center text-xs text-text-secondary">
                Chưa có giao dịch theo ngày trong phạm vi lọc hiện tại.
              </p>
            ) : (
              <div className="h-[230px] w-full min-w-0">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={trendSeries}
                    margin={{ top: 8, right: 12, left: 4, bottom: 4 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#DCE5EF" />
                    <XAxis
                      dataKey="label"
                      tick={{ fontSize: 11, fill: "#526177" }}
                      interval="preserveStartEnd"
                    />
                    <YAxis
                      tickFormatter={(v: number) => formatCompactVnd(v)}
                      tick={{ fontSize: 11, fill: "#526177" }}
                      width={60}
                    />
                    <Tooltip content={<OverviewTrendTooltip />} />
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
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="xl:col-span-5">
          <CardHeader className="pb-2">
            <div className="flex items-center justify-between gap-2">
              <div>
                <CardTitle className="text-sm">
                  Nhóm đóng góp chính &amp; mặt hàng nổi bật
                </CardTitle>
                <CardDescription className="text-xs">
                  Bấm vào mặt hàng để xem chi tiết doanh số, tồn kho và đề xuất
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-3.5 pt-1 text-xs">
            {topCategories.length > 0 ? (
              <div className="space-y-2">
                <p className="font-semibold text-on-surface">
                  Nhóm hàng dẫn đầu doanh thu
                </p>
                {topCategories.slice(0, 4).map((cat) => (
                  <div key={cat.category} className="space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-medium text-on-surface">
                        {cat.category}
                      </span>
                      <span className="shrink-0 tabular-nums text-text-secondary">
                        <strong className="text-on-surface">
                          {formatCompactVnd(cat.revenue_vnd)}
                        </strong>{" "}
                        {cat.revenue_share_pct !== null
                          ? `(${cat.revenue_share_pct.toFixed(1).replace(".", ",")}%)`
                          : ""}
                      </span>
                    </div>
                    <div className="h-1.5 overflow-hidden rounded-full bg-surface-subtle">
                      <div
                        className="h-full rounded-full bg-primary"
                        style={{
                          width: `${Math.min(100, Math.max(2, cat.revenue_share_pct ?? 0))}%`,
                        }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            ) : null}

            {topProducts.length > 0 ? (
              <div className="space-y-1.5 border-t border-border pt-3">
                <div className="flex items-center justify-between">
                  <p className="font-semibold text-on-surface">
                    Mặt hàng bán chạy nhất kỳ này
                  </p>
                  <button
                    type="button"
                    onClick={() =>
                      onSelectTab("sales", { salesMode: "best_sellers" })
                    }
                    className="cursor-pointer text-[11px] font-medium text-primary hover:underline"
                  >
                    Xem toàn bộ
                  </button>
                </div>
                <div className="divide-y divide-border">
                  {topProducts.slice(0, 4).map((prod) => (
                    <div
                      key={prod.product_id}
                      className="flex items-center justify-between gap-2 py-1.5 first:pt-0 last:pb-0"
                    >
                      <button
                        type="button"
                        onClick={() => onInspectProduct(prod.product_id)}
                        className="min-w-0 flex-1 cursor-pointer truncate text-left font-medium text-on-surface hover:text-primary hover:underline"
                      >
                        {prod.product_name}
                      </button>
                      <span className="shrink-0 font-semibold tabular-nums text-on-surface">
                        {formatCurrency(prod.revenue_vnd)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
          </CardContent>
        </Card>
      </div>

      {/* Compact Health Summary + Highlights */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3 items-start">
        <Card className="lg:col-span-1">
          <CardHeader className="pb-2">
            <div className="flex items-center justify-between gap-2">
              <CardTitle className="flex items-center gap-1.5 text-sm">
                <Activity className="h-4 w-4 text-primary" aria-hidden="true" />
                <span>Sức khỏe doanh nghiệp</span>
              </CardTitle>
              <Link
                href={data.health_summary.detail_href}
                prefetch={false}
                className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
              >
                <span>Chi tiết 6 trụ cột</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
            <CardDescription className="text-xs">
              Đánh giá tổng hợp theo 6 nhóm chỉ số vận hành
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 pt-1">
            {data.health_summary.available &&
            data.health_summary.overall_score !== null ? (
              <>
                <div className="flex items-baseline gap-2">
                  <span className="text-3xl font-bold tabular-nums text-on-surface">
                    {data.health_summary.overall_score
                      .toFixed(1)
                      .replace(".", ",")}
                  </span>
                  <span className="text-xs font-medium text-text-muted">
                    / 100 điểm
                  </span>
                  {data.health_summary.health_grade_label_vi ? (
                    <Badge variant="teal">
                      {data.health_summary.health_grade_label_vi}
                    </Badge>
                  ) : null}
                </div>
                <dl className="space-y-1.5 text-xs">
                  {data.health_summary.strongest_pillar_vi ? (
                    <div className="flex items-center justify-between gap-2">
                      <dt className="text-text-secondary">Điểm mạnh nhất</dt>
                      <dd className="font-medium text-success-text">
                        {data.health_summary.strongest_pillar_vi}
                      </dd>
                    </div>
                  ) : null}
                  {data.health_summary.weakest_pillar_vi ? (
                    <div className="flex items-center justify-between gap-2">
                      <dt className="text-text-secondary">Cần cải thiện trước</dt>
                      <dd className="font-medium text-warning-text">
                        {data.health_summary.weakest_pillar_vi}
                      </dd>
                    </div>
                  ) : null}
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-text-secondary">Cảnh báo cần lưu ý</dt>
                    <dd className="font-semibold tabular-nums text-on-surface">
                      {formatNumberVi(data.health_summary.red_flags_count)}
                    </dd>
                  </div>
                </dl>
              </>
            ) : (
              <p className="text-xs text-text-secondary">
                Chưa đủ dữ liệu để tính tóm tắt sức khỏe cho phạm vi này.
              </p>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader className="pb-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle className="text-sm">
                  Cơ hội &amp; rủi ro nổi bật kỳ này
                </CardTitle>
                <CardDescription className="text-xs">
                  Tổng hợp từ số liệu bán hàng, tồn kho và lãi gộp trong phạm vi đang lọc
                </CardDescription>
              </div>
              {canUseAi ? (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    onAskAi(
                      "Vì sao kỳ này doanh thu thay đổi so với kỳ đối chiếu và quản lý nên kiểm tra điểm nào trước?",
                    )
                  }
                  data-testid="advisor-overview-ask-ai-btn"
                >
                  <Sparkles
                    className="h-3.5 w-3.5 text-primary"
                    aria-hidden="true"
                  />
                  <span>Hỏi AI giải thích kỳ này</span>
                </Button>
              ) : null}
            </div>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-4 pt-1 md:grid-cols-2">
            <div className="space-y-2 rounded-lg border border-success-border bg-success-bg/60 p-3">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-success-text">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Tín hiệu tích cực</span>
              </div>
              {data.top_opportunities_vi.length > 0 ? (
                <ul className="space-y-1.5 text-xs text-on-surface">
                  {data.top_opportunities_vi.map((item, idx) => (
                    <li key={idx} className="leading-relaxed">
                      • {item}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-text-secondary">
                  Chưa ghi nhận tín hiệu tăng trưởng vượt trội trong kỳ.
                </p>
              )}
            </div>

            <div className="space-y-2 rounded-lg border border-warning-border bg-warning-bg/70 p-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-warning-text">
                  <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Điểm cần kiểm tra sớm</span>
                </div>
                <button
                  type="button"
                  onClick={() => onSelectTab("actions")}
                  className="cursor-pointer text-[11px] font-semibold text-warning-text hover:underline"
                >
                  Xem việc ưu tiên →
                </button>
              </div>
              {data.top_risks_vi.length > 0 ? (
                <ul className="space-y-1.5 text-xs text-on-surface">
                  {data.top_risks_vi.map((item, idx) => (
                    <li key={idx} className="leading-relaxed">
                      • {item}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-text-secondary">
                  Chưa ghi nhận rủi ro lớn về tồn kho hay lợi nhuận trong phạm vi.
                </p>
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Top 5 Priority Actions */}
      <Card>
        <CardHeader className="pb-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="text-sm">
                Việc ưu tiên nên làm trước
              </CardTitle>
              <CardDescription className="text-xs">
                Chọn một mặt hàng để xem toàn bộ căn cứ số liệu hoặc chuyển sang mục Việc nên làm
              </CardDescription>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => onSelectTab("actions")}
              data-testid="advisor-overview-view-all-actions"
            >
              <span>Xem tất cả việc nên làm</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Button>
          </div>
        </CardHeader>
        <CardContent className="pt-1">
          {data.priority_actions.length === 0 ? (
            <p className="rounded-lg border border-dashed border-border p-4 text-center text-xs text-text-secondary">
              Chưa có đề xuất ưu tiên cao nào phát sinh trong phạm vi hiện tại.
            </p>
          ) : (
            <div className="divide-y divide-border">
              {data.priority_actions.map((act) => {
                const prio = getPriorityBadgeLabelVi(act.priority_level);
                return (
                  <div
                    key={act.action_key}
                    className="flex flex-col gap-2 py-3 first:pt-1 last:pb-1 sm:flex-row sm:items-start sm:justify-between"
                  >
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge variant={prio.variant}>{prio.label}</Badge>
                        <Badge variant={getActionBadgeVariant(act.action_code)}>
                          {act.action_label_vi}
                        </Badge>
                        <button
                          type="button"
                          onClick={() => onInspectProduct(act.product_id)}
                          className="cursor-pointer truncate text-left text-sm font-semibold text-on-surface hover:text-primary hover:underline"
                        >
                          {act.product_name}
                        </button>
                        <span className="text-xs text-text-muted">
                          ({act.category} · {act.location_name})
                        </span>
                      </div>
                      <p className="text-xs leading-relaxed text-text-secondary">
                        {act.summary_reason_vi}
                      </p>
                      {act.conflict_notes_vi.length > 0 ? (
                        <p className="text-xs font-medium text-warning-text">
                          Lưu ý xung đột: {act.conflict_notes_vi[0]}
                        </p>
                      ) : null}
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => onInspectProduct(act.product_id)}
                      >
                        <Package className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Xem căn cứ</span>
                      </Button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Honest Data Boundary Notes */}
      {data.data_honesty_notes_vi.length > 0 ? (
        <div className="flex items-start gap-2.5 rounded-xl border border-border bg-surface-subtle/60 p-3.5 text-xs text-text-secondary">
          <Info
            className="mt-0.5 h-4 w-4 shrink-0 text-primary"
            aria-hidden="true"
          />
          <div className="space-y-1">
            <p className="font-semibold text-on-surface">
              Phạm vi dữ liệu đang hiển thị
            </p>
            {data.data_honesty_notes_vi.map((note, idx) => (
              <p key={idx} className="leading-relaxed">
                • {note}
              </p>
            ))}
            <div className="flex flex-wrap gap-3 pt-1">
              <button
                type="button"
                onClick={() => onSelectTab("sales")}
                className="inline-flex cursor-pointer items-center gap-1 font-medium text-primary hover:underline"
              >
                <TrendingUp className="h-3 w-3" aria-hidden="true" />
                <span>Mở Sức bán &amp; xu hướng</span>
              </button>
              {canViewInventory ? (
                <button
                  type="button"
                  onClick={() => onSelectTab("inventory")}
                  className="inline-flex cursor-pointer items-center gap-1 font-medium text-primary hover:underline"
                >
                  <Boxes className="h-3 w-3" aria-hidden="true" />
                  <span>Mở Tồn kho &amp; hạn dùng</span>
                </button>
              ) : null}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
