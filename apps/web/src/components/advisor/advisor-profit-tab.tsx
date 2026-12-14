"use client";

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

const PROFIT_FILTERS: readonly { key: AdvisorProfitFilter; label: string }[] = [
  { key: "all", label: "Tất cả" },
  { key: "loss", label: "Đang lỗ gộp" },
  { key: "low_margin", label: "Biên mỏng (<15%)" },
  { key: "healthy", label: "Biên ổn định / tốt" },
  { key: "missing_cost", label: "Chưa đủ giá vốn" },
] as const;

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
              Các tab Sức bán, Tồn kho & hạn dùng và Việc nên làm (phi tài chính) vẫn hoạt động đầy đủ.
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
  const catChartData = data.category_profitability.slice(0, 8).map((c) => ({
    category:
      c.category.length > 22 ? `${c.category.slice(0, 21)}…` : c.category,
    fullCategory: c.category,
    grossProfit: c.gross_profit_vnd ?? 0,
    margin: c.gross_margin_pct,
  }));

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

      {/* 4 Profitability Summary KPIs */}
      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardContent className="p-4">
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
              Giá vốn:{" "}
              {data.total_cogs_vnd !== null
                ? formatCurrency(data.total_cogs_vnd)
                : "Chưa xác định"}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-4">
            <span className="text-xs text-text-secondary">
              Biên lãi gộp tổng phạm vi
            </span>
            <p className="mt-1.5 text-2xl font-bold tabular-nums text-on-surface">
              {data.group_gross_margin_pct !== null
                ? `${data.group_gross_margin_pct.toFixed(2).replace(".", ",")}%`
                : "Chưa xác định"}
            </p>
            <p className="mt-1 text-xs text-text-muted">
              Tính theo tổng lãi gộp / doanh thu có giá vốn •{" "}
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
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-4">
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
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-4">
            <span className="text-xs text-text-secondary">
              Mặt hàng cần rà soát biên
            </span>
            <p className="mt-1.5 text-2xl font-bold tabular-nums text-on-surface">
              {formatNumberVi(data.loss_products_count)} lỗ ·{" "}
              {formatNumberVi(data.low_margin_products_count)} biên mỏng
            </p>
            <p className="mt-1 text-xs text-text-muted">
              {formatNumberVi(data.missing_cost_products_count)} mặt hàng chưa có giá gốc
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Signed Horizontal Gross Profit Bar Chart by Category */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">
            Lãi / lỗ gộp theo danh mục (biểu đồ thanh có dấu)
          </CardTitle>
          <CardDescription className="text-xs">
            Thể hiện trực tiếp cả giá trị dương và âm (nếu có lỗ gộp), tránh ép tròn 100% gây hiểu nhầm
          </CardDescription>
        </CardHeader>
        <CardContent className="pt-1">
          {catChartData.length === 0 ? (
            <p className="py-10 text-center text-xs text-text-secondary">
              Chưa có dữ liệu lãi gộp theo danh mục.
            </p>
          ) : (
            <div className="h-[260px] w-full min-w-0">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={catChartData}
                  layout="vertical"
                  margin={{ top: 6, right: 20, left: 6, bottom: 4 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                  <XAxis
                    type="number"
                    tickFormatter={(v: number) => formatCompactVnd(v)}
                    tick={{ fontSize: 11, fill: "#64748b" }}
                  />
                  <YAxis
                    type="category"
                    dataKey="category"
                    width={136}
                    tick={{ fontSize: 11, fill: "#334155" }}
                  />
                  <ReferenceLine x={0} stroke="#64748b" />
                  <Tooltip
                    formatter={(val) => [
                      typeof val === "number" ? formatCurrency(val) : "—",
                      "Lãi gộp trong kỳ",
                    ]}
                    labelFormatter={(_lbl, payload) =>
                      String(payload?.[0]?.payload?.fullCategory ?? "")
                    }
                  />
                  <Bar dataKey="grossProfit" radius={[0, 4, 4, 0]} isAnimationActive={false}>
                    {catChartData.map((entry) => (
                      <Cell
                        key={entry.fullCategory}
                        fill={entry.grossProfit < 0 ? "#dc2626" : "#059669"}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Product Profitability Table */}
      <Card>
        <CardHeader className="pb-2">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle className="text-sm">
                Chi tiết lãi gộp & biên tham chiếu theo mặt hàng ({formatNumberVi(data.total_items)})
              </CardTitle>
              <CardDescription className="text-xs">
                Tách riêng lãi gộp trong kỳ với biên tham chiếu danh mục; giá gốc trống không bao giờ bị ép về 0 ₫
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
                              className="text-left font-semibold text-on-surface hover:text-primary hover:underline"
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
                                {formatCurrency(item.period_uncovered_revenue_vnd)}
                              </div>
                            ) : null}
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
