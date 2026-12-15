"use client";

import { useMemo, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Download,
  Info,
  Lock,
  Package,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatMarginDeltaPpVi } from "@/components/advisor/advisor-helpers";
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
  formatNumberVi,
} from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type {
  AdvisorProfitFilter,
  AdvisorProfitabilityResponse,
} from "@/types/advisor";

interface AdvisorProfitTabProps {
  canViewCost: boolean;
  data: AdvisorProfitabilityResponse | null;
  profitFilter: AdvisorProfitFilter;
  page: number;
  exporting: boolean;
  onChangeProfitFilter: (next: AdvisorProfitFilter) => void;
  onChangePage: (page: number) => void;
  onInspectProduct: (productId: string) => void;
  onExportCsv: () => void;
}

interface ProfitChartDatum {
  key: string;
  label: string;
  fullLabel: string;
  subLabel?: string;
  revenue: number;
  cogs: number | null;
  grossProfit: number;
  marginPct: number | null;
  coveragePct: number | null;
}

const PROFIT_FILTERS: readonly { key: AdvisorProfitFilter; label: string }[] = [
  { key: "all", label: "Tất cả" },
  { key: "loss", label: "Đang lỗ gộp" },
  { key: "low_margin", label: "Biên mỏng (<15%)" },
  { key: "healthy", label: "Biên ổn định / tốt" },
  { key: "missing_cost", label: "Chưa đủ giá vốn" },
] as const;

function ProfitChartTooltip({
  active,
  payload,
  periodLabel,
}: {
  active?: boolean;
  payload?: readonly { payload?: ProfitChartDatum }[];
  periodLabel: string;
}) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  return (
    <div className="rounded-lg border border-border bg-surface px-3 py-2 text-xs shadow-md">
      <p className="font-semibold text-on-surface">{row.fullLabel}</p>
      {row.subLabel ? (
        <p className="text-[11px] text-text-muted">{row.subLabel}</p>
      ) : null}
      <p className="text-[10px] text-text-muted">{periodLabel}</p>
      <div className="mt-1.5 space-y-0.5 text-text-secondary">
        <div className="flex items-center justify-between gap-4">
          <span>Doanh thu thuần:</span>
          <strong className="tabular-nums text-on-surface">
            {formatCurrency(row.revenue)}
          </strong>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span>Giá vốn ghi nhận:</span>
          <strong className="tabular-nums text-on-surface">
            {row.cogs !== null ? formatCurrency(row.cogs) : "Chưa đủ giá vốn"}
          </strong>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span>Lãi / lỗ gộp:</span>
          <strong
            className={cn(
              "tabular-nums",
              row.grossProfit < 0 ? "text-red-700" : "text-emerald-700",
            )}
          >
            {formatCurrency(row.grossProfit)}
          </strong>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span>Biên lãi gộp:</span>
          <strong className="tabular-nums text-on-surface">
            {row.marginPct !== null
              ? `${row.marginPct.toFixed(1).replace(".", ",")}%`
              : "—"}
          </strong>
        </div>
        {row.coveragePct !== null ? (
          <div className="flex items-center justify-between gap-4 border-t border-border pt-1">
            <span>Độ phủ giá vốn:</span>
            <strong className="tabular-nums text-on-surface">
              {row.coveragePct.toFixed(1).replace(".", ",")}%
            </strong>
          </div>
        ) : null}
      </div>
    </div>
  );
}

export function AdvisorProfitTab({
  canViewCost,
  data,
  profitFilter,
  page,
  exporting,
  onChangeProfitFilter,
  onChangePage,
  onInspectProduct,
  onExportCsv,
}: AdvisorProfitTabProps) {
  const [chartMode, setChartMode] = useState<"category" | "product">(
    "category",
  );

  const categoryChartModel = useMemo(() => {
    const cats = data?.category_profitability ?? [];
    const valid: ProfitChartDatum[] = [];
    let excludedMissing = 0;
    for (const c of cats) {
      if (c.gross_profit_vnd === null) {
        excludedMissing += 1;
        continue;
      }
      valid.push({
        key: c.category,
        label:
          c.category.length > 22 ? `${c.category.slice(0, 21)}…` : c.category,
        fullLabel: c.category,
        subLabel: `${formatNumberVi(c.products_count)} mặt hàng`,
        revenue: c.net_revenue_vnd,
        cogs: c.cogs_vnd,
        grossProfit: c.gross_profit_vnd,
        marginPct: c.gross_margin_pct,
        coveragePct: c.cost_coverage_pct,
      });
    }
    return { rows: valid.slice(0, 10), excludedMissing };
  }, [data?.category_profitability]);

  const productChartModel = useMemo(() => {
    const prods = data?.top_signed_products ?? [];
    const valid: ProfitChartDatum[] = [];
    let excludedMissing = 0;
    for (const p of prods) {
      if (p.period_gross_profit_vnd === null) {
        excludedMissing += 1;
        continue;
      }
      valid.push({
        key: p.product_id,
        label:
          p.product_name.length > 22
            ? `${p.product_name.slice(0, 21)}…`
            : p.product_name,
        fullLabel: p.product_name,
        subLabel: `${p.category} • ${p.cost_basis_label_vi}`,
        revenue: p.period_net_revenue_vnd,
        cogs: p.period_cogs_vnd,
        grossProfit: p.period_gross_profit_vnd,
        marginPct: p.period_gross_margin_pct,
        coveragePct: null,
      });
    }
    return { rows: valid.slice(0, 10), excludedMissing };
  }, [data?.top_signed_products]);

  if (!canViewCost) {
    return (
      <Card data-testid="advisor-profit-restricted">
        <CardContent className="flex flex-col items-center gap-3 py-12 text-center">
          <div className="rounded-full bg-surface-subtle p-3">
            <Lock className="h-6 w-6 text-text-secondary" aria-hidden="true" />
          </div>
          <div className="max-w-md space-y-1">
            <h3 className="text-sm font-semibold text-on-surface">
              Nội dung lãi gộp yêu cầu quyền xem giá vốn
            </h3>
            <p className="text-xs leading-relaxed text-text-secondary">
              Tài khoản hiện tại không được phân quyền truy cập giá gốc, giá vốn và biên lãi gộp.
              Các mục Sức bán & xu hướng, Tồn kho & hạn dùng và Việc nên làm (phi tài chính) vẫn hoạt động đầy đủ.
            </p>
          </div>
        </CardContent>
      </Card>
    );
  }

  if (!data) {
    return null;
  }

  const marginDelta = formatMarginDeltaPpVi(data.margin_delta_pp);
  const activeChart =
    chartMode === "category" ? categoryChartModel : productChartModel;

  return (
    <div className="space-y-5" data-testid="advisor-panel-profit">
      {/* Honest Accounting Boundary Notice */}
      <div className="flex flex-col gap-3 rounded-xl border border-border bg-surface-subtle/60 p-3.5 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-2.5 text-xs text-text-secondary">
          <Info
            className="mt-0.5 h-4 w-4 shrink-0 text-primary"
            aria-hidden="true"
          />
          <p className="leading-relaxed">{data.accounting_boundary_note_vi}</p>
        </div>
        <Button
          size="sm"
          variant="outline"
          onClick={onExportCsv}
          disabled={exporting}
          className="shrink-0"
          data-testid="advisor-profit-export-csv"
        >
          <Download className="h-3.5 w-3.5" aria-hidden="true" />
          <span>{exporting ? "Đang xuất…" : "Xuất lãi gộp"}</span>
        </Button>
      </div>

      {/* 4 Interactive Profitability Summary KPIs */}
      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-4">
        <button
          type="button"
          onClick={() => onChangeProfitFilter("all")}
          className={cn(
            "cursor-pointer rounded-xl border bg-surface p-4 text-left transition-colors hover:border-primary/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
            profitFilter === "all" ? "border-primary/50" : "border-border",
          )}
        >
          <span className="text-xs text-text-secondary">
            Lãi gộp trong kỳ ({data.cost_basis_label_vi})
          </span>
          <p
            className={cn(
              "mt-1.5 text-2xl font-bold tabular-nums",
              data.total_gross_profit_vnd !== null &&
                data.total_gross_profit_vnd < 0
                ? "text-red-700"
                : "text-on-surface",
            )}
          >
            {data.total_gross_profit_vnd !== null
              ? formatCurrency(data.total_gross_profit_vnd)
              : "Chưa đủ giá vốn"}
          </p>
          <p className="mt-1 text-xs text-text-muted">
            Giá vốn ghi nhận:{" "}
            {data.total_cogs_vnd !== null
              ? formatCurrency(data.total_cogs_vnd)
              : "Chưa xác định"}
          </p>
        </button>

        <button
          type="button"
          onClick={() => onChangeProfitFilter("healthy")}
          className={cn(
            "cursor-pointer rounded-xl border bg-surface p-4 text-left transition-colors hover:border-primary/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
            profitFilter === "healthy" ? "border-primary/50" : "border-border",
          )}
        >
          <span className="text-xs text-text-secondary">
            Biên lãi gộp tổng phạm vi
          </span>
          <p className="mt-1.5 text-2xl font-bold tabular-nums text-on-surface">
            {data.group_gross_margin_pct !== null
              ? `${data.group_gross_margin_pct.toFixed(2).replace(".", ",")}%`
              : "Chưa xác định"}
          </p>
          <p className="mt-1 text-xs text-text-muted">
            Tổng lãi gộp / doanh thu thuần có giá vốn •{" "}
            <span
              className={cn(
                "font-medium",
                marginDelta.tone === "positive" && "text-emerald-700",
                marginDelta.tone === "negative" && "text-red-700",
              )}
            >
              {marginDelta.text}
            </span>
          </p>
        </button>

        <button
          type="button"
          onClick={() => onChangeProfitFilter("missing_cost")}
          className={cn(
            "cursor-pointer rounded-xl border bg-surface p-4 text-left transition-colors hover:border-primary/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
            profitFilter === "missing_cost"
              ? "border-primary/50"
              : "border-border",
          )}
        >
          <span className="text-xs text-text-secondary">
            Độ phủ giá vốn trên doanh thu
          </span>
          <p className="mt-1.5 text-2xl font-bold tabular-nums text-on-surface">
            {data.cost_coverage_pct !== null
              ? `${data.cost_coverage_pct.toFixed(1).replace(".", ",")}%`
              : "0%"}
          </p>
          <p className="mt-1 text-xs text-text-muted">
            Chưa có giá vốn: {formatCurrency(data.uncovered_revenue_vnd)}
          </p>
        </button>

        <Card>
          <CardContent className="p-4">
            <span className="text-xs text-text-secondary">
              Mặt hàng cần rà soát biên
            </span>
            <p className="mt-1.5 text-xl font-bold tabular-nums text-on-surface">
              {formatNumberVi(data.loss_products_count)} lỗ ·{" "}
              {formatNumberVi(data.low_margin_products_count)} biên mỏng
            </p>
            <div className="mt-2 flex flex-wrap gap-1">
              <button
                type="button"
                onClick={() => onChangeProfitFilter("loss")}
                className={cn(
                  "cursor-pointer rounded-md px-2 py-0.5 text-[11px] font-medium transition-colors",
                  profitFilter === "loss"
                    ? "bg-red-600 text-white"
                    : "border border-red-200 bg-red-50 text-red-800 hover:bg-red-100",
                )}
              >
                Xem lỗ ({formatNumberVi(data.loss_products_count)})
              </button>
              <button
                type="button"
                onClick={() => onChangeProfitFilter("low_margin")}
                className={cn(
                  "cursor-pointer rounded-md px-2 py-0.5 text-[11px] font-medium transition-colors",
                  profitFilter === "low_margin"
                    ? "bg-amber-600 text-white"
                    : "border border-amber-200 bg-amber-50 text-amber-900 hover:bg-amber-100",
                )}
              >
                Biên mỏng ({formatNumberVi(data.low_margin_products_count)})
              </button>
              {data.missing_cost_products_count > 0 ? (
                <button
                  type="button"
                  onClick={() => onChangeProfitFilter("missing_cost")}
                  className={cn(
                    "cursor-pointer rounded-md px-2 py-0.5 text-[11px] font-medium transition-colors",
                    profitFilter === "missing_cost"
                      ? "bg-primary text-white"
                      : "border border-border bg-surface-subtle text-text-secondary hover:bg-neutral",
                  )}
                >
                  Thiếu giá gốc ({formatNumberVi(data.missing_cost_products_count)})
                </button>
              ) : null}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Signed Horizontal Gross Profit Bar Chart (Category or Product toggle) */}
      <Card>
        <CardHeader className="pb-2">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle className="text-sm">
                {chartMode === "category"
                  ? "Lãi và lỗ gộp theo nhóm hàng"
                  : "Lãi và lỗ gộp theo mặt hàng nổi bật"}
              </CardTitle>
              <CardDescription className="text-xs">
                Thể hiện trực tiếp cả giá trị dương (xanh) và âm nếu có lỗ gộp (đỏ); chỉ tính phần doanh thu đã có giá vốn ghi nhận
              </CardDescription>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => setChartMode("category")}
                className={cn(
                  "cursor-pointer rounded-lg px-2.5 py-1 text-xs font-medium transition-colors",
                  chartMode === "category"
                    ? "bg-primary text-white"
                    : "border border-border text-text-secondary hover:bg-neutral",
                )}
              >
                Theo nhóm hàng
              </button>
              <button
                type="button"
                onClick={() => setChartMode("product")}
                className={cn(
                  "cursor-pointer rounded-lg px-2.5 py-1 text-xs font-medium transition-colors",
                  chartMode === "product"
                    ? "bg-primary text-white"
                    : "border border-border text-text-secondary hover:bg-neutral",
                )}
              >
                Theo mặt hàng
              </button>
            </div>
          </div>
        </CardHeader>
        <CardContent className="pt-1">
          {activeChart.rows.length === 0 ? (
            <p className="py-10 text-center text-xs text-text-secondary">
              Chưa có đủ dữ liệu giá vốn để vẽ biểu đồ lãi gộp trong phạm vi đang lọc.
            </p>
          ) : (
            <>
              <div className="h-[280px] w-full min-w-0">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={activeChart.rows}
                    layout="vertical"
                    margin={{ top: 6, right: 20, left: 6, bottom: 4 }}
                  >
                    <CartesianGrid
                      strokeDasharray="3 3"
                      stroke="#e2e8f0"
                      horizontal={false}
                    />
                    <XAxis
                      type="number"
                      tickFormatter={(v: number) => formatCompactVnd(v)}
                      tick={{ fontSize: 11, fill: "#64748b" }}
                    />
                    <YAxis
                      type="category"
                      dataKey="label"
                      width={142}
                      tick={{ fontSize: 11, fill: "#334155" }}
                    />
                    <ReferenceLine x={0} stroke="#64748b" />
                    <Tooltip
                      content={
                        <ProfitChartTooltip
                          periodLabel={data.scope.period_label_vi}
                        />
                      }
                    />
                    <Bar
                      dataKey="grossProfit"
                      radius={[0, 4, 4, 0]}
                      isAnimationActive={false}
                    >
                      {activeChart.rows.map((entry) => (
                        <Cell
                          key={entry.key}
                          fill={entry.grossProfit < 0 ? "#dc2626" : "#059669"}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
              {activeChart.excludedMissing > 0 ? (
                <p className="mt-2 text-[11px] text-amber-800">
                  Đã không vẽ {formatNumberVi(activeChart.excludedMissing)}{" "}
                  {chartMode === "category" ? "nhóm hàng" : "mặt hàng"} chưa có dữ liệu giá vốn để tránh hiển thị nhầm thành 0 ₫.
                </p>
              ) : null}
            </>
          )}
        </CardContent>
      </Card>

      {/* Category Profitability Breakdown Table */}
      {data.category_profitability.length > 0 ? (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">
              Tổng hợp lãi gộp theo nhóm hàng ({formatNumberVi(data.category_profitability.length)} nhóm)
            </CardTitle>
            <CardDescription className="text-xs">
              Đối chiếu doanh thu thuần, giá vốn ghi nhận, lãi gộp và mức độ đầy đủ giá vốn của từng nhóm hàng
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-1">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border text-text-secondary">
                    <th className="py-2 pr-2 font-medium">Nhóm hàng</th>
                    <th className="px-2 py-2 text-right font-medium">
                      Doanh thu thuần
                    </th>
                    <th className="px-2 py-2 text-right font-medium">
                      Giá vốn ghi nhận
                    </th>
                    <th className="px-2 py-2 text-right font-medium">
                      Lãi gộp
                    </th>
                    <th className="px-2 py-2 text-right font-medium">
                      Biên lãi gộp
                    </th>
                    <th className="py-2 pl-2 text-right font-medium">
                      Độ phủ giá vốn
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {data.category_profitability.map((cat) => (
                    <tr
                      key={cat.category}
                      className="hover:bg-surface-subtle/60"
                    >
                      <td className="py-2 pr-2">
                        <span className="font-semibold text-on-surface">
                          {cat.category}
                        </span>
                        <span className="ml-1.5 text-[11px] text-text-muted">
                          ({formatNumberVi(cat.products_count)} mặt hàng
                          {cat.loss_products_count > 0
                            ? ` • ${formatNumberVi(cat.loss_products_count)} lỗ`
                            : ""}
                          )
                        </span>
                      </td>
                      <td className="px-2 py-2 text-right tabular-nums">
                        {formatCurrency(cat.net_revenue_vnd)}
                      </td>
                      <td className="px-2 py-2 text-right tabular-nums text-text-secondary">
                        {cat.cogs_vnd !== null
                          ? formatCurrency(cat.cogs_vnd)
                          : "Chưa đủ giá vốn"}
                      </td>
                      <td
                        className={cn(
                          "px-2 py-2 text-right font-semibold tabular-nums",
                          cat.gross_profit_vnd !== null &&
                            cat.gross_profit_vnd < 0 &&
                            "text-red-700",
                        )}
                      >
                        {cat.gross_profit_vnd !== null
                          ? formatCurrency(cat.gross_profit_vnd)
                          : "Chưa đủ giá vốn"}
                      </td>
                      <td className="px-2 py-2 text-right tabular-nums">
                        {cat.gross_margin_pct !== null
                          ? `${cat.gross_margin_pct.toFixed(1).replace(".", ",")}%`
                          : "—"}
                      </td>
                      <td className="py-2 pl-2 text-right tabular-nums text-text-secondary">
                        {cat.cost_coverage_pct !== null
                          ? `${cat.cost_coverage_pct.toFixed(1).replace(".", ",")}%`
                          : "0%"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Product Profitability Table */}
      <Card>
        <CardHeader className="pb-2">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle className="text-sm">
                Chi tiết lãi gộp theo mặt hàng ({formatNumberVi(data.total_items)})
              </CardTitle>
              <CardDescription className="text-xs">
                Tách riêng lãi gộp trong kỳ với biên tham chiếu danh mục; mặt hàng thiếu giá gốc hiển thị rõ trạng thái chưa đủ dữ liệu
              </CardDescription>
            </div>
            <div className="flex flex-wrap gap-1">
              {PROFIT_FILTERS.map((f) => (
                <button
                  key={f.key}
                  type="button"
                  onClick={() => onChangeProfitFilter(f.key)}
                  className={cn(
                    "cursor-pointer rounded-lg px-2.5 py-1 text-xs font-medium transition-colors",
                    profitFilter === f.key
                      ? "bg-primary text-white"
                      : "border border-border text-text-secondary hover:bg-neutral",
                  )}
                >
                  {f.label}
                </button>
              ))}
            </div>
          </div>
        </CardHeader>
        <CardContent className="pt-1">
          {data.items.length === 0 ? (
            <p className="py-8 text-center text-xs text-text-secondary">
              Không có mặt hàng nào thuộc nhóm biên lợi nhuận đang lọc.
            </p>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-border text-text-secondary">
                      <th className="py-2 pr-2 font-medium">Mặt hàng</th>
                      <th className="px-2 py-2 font-medium">Phân nhóm biên</th>
                      <th className="px-2 py-2 text-right font-medium">
                        Doanh thu kỳ
                      </th>
                      <th className="px-2 py-2 text-right font-medium">
                        Giá vốn ghi nhận
                      </th>
                      <th className="px-2 py-2 text-right font-medium">
                        Lãi gộp kỳ
                      </th>
                      <th className="px-2 py-2 text-right font-medium">
                        Biên kỳ / So kỳ
                      </th>
                      <th className="px-2 py-2 text-right font-medium">
                        Biên tham chiếu
                      </th>
                      <th className="py-2 pl-2 text-right font-medium">
                        Chi tiết
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {data.items.map((item) => {
                      const dpp = formatMarginDeltaPpVi(item.margin_delta_pp);
                      return (
                        <tr
                          key={item.product_id}
                          className="hover:bg-surface-subtle/60"
                        >
                          <td className="py-2.5 pr-2">
                            <button
                              type="button"
                              onClick={() => onInspectProduct(item.product_id)}
                              className="cursor-pointer text-left font-semibold text-on-surface hover:text-primary hover:underline"
                            >
                              {item.product_name}
                            </button>
                            <div className="text-[11px] text-text-muted">
                              {item.category} • {item.cost_basis_label_vi}
                            </div>
                          </td>
                          <td className="px-2 py-2.5">
                            <Badge
                              variant={
                                item.margin_band === "LOSS"
                                  ? "danger"
                                  : item.margin_band === "LOW_MARGIN"
                                    ? "warning"
                                    : item.margin_band === "HIGH_MARGIN" ||
                                        item.margin_band === "HEALTHY_MARGIN"
                                      ? "success"
                                      : "neutral"
                              }
                            >
                              {item.margin_band_label_vi}
                            </Badge>
                          </td>
                          <td className="px-2 py-2.5 text-right tabular-nums">
                            {formatCurrency(item.period_net_revenue_vnd)}
                            {item.period_uncovered_revenue_vnd > 0 ? (
                              <div className="text-[10px] text-amber-700">
                                Thiếu giá vốn:{" "}
                                {formatCurrency(
                                  item.period_uncovered_revenue_vnd,
                                )}
                              </div>
                            ) : null}
                          </td>
                          <td className="px-2 py-2.5 text-right tabular-nums text-text-secondary">
                            {item.period_cogs_vnd !== null
                              ? formatCurrency(item.period_cogs_vnd)
                              : "Chưa đủ giá vốn"}
                          </td>
                          <td
                            className={cn(
                              "px-2 py-2.5 text-right font-semibold tabular-nums",
                              item.period_gross_profit_vnd !== null &&
                                item.period_gross_profit_vnd < 0 &&
                                "text-red-700",
                            )}
                          >
                            {item.period_gross_profit_vnd !== null
                              ? formatCurrency(item.period_gross_profit_vnd)
                              : "Chưa đủ giá vốn"}
                          </td>
                          <td className="px-2 py-2.5 text-right tabular-nums">
                            <div className="font-medium">
                              {item.period_gross_margin_pct !== null
                                ? `${item.period_gross_margin_pct.toFixed(1).replace(".", ",")}%`
                                : "—"}
                            </div>
                            <div className="text-[11px] text-text-muted">
                              {item.margin_delta_pp !== null ? dpp.text : ""}
                            </div>
                          </td>
                          <td className="px-2 py-2.5 text-right tabular-nums text-text-secondary">
                            {item.reference_margin_pct !== null
                              ? `${item.reference_margin_pct.toFixed(1).replace(".", ",")}%`
                              : "Chưa có giá gốc"}
                          </td>
                          <td className="py-2.5 pl-2 text-right">
                            <Button
                              size="sm"
                              variant="outline"
                              aria-label={`Xem chi tiết ${item.product_name}`}
                              onClick={() => onInspectProduct(item.product_id)}
                            >
                              <Package className="h-3.5 w-3.5" aria-hidden="true" />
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
                    Trang {page} / {data.total_pages}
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
                      <ChevronRight
                        className="h-3.5 w-3.5"
                        aria-hidden="true"
                      />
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
