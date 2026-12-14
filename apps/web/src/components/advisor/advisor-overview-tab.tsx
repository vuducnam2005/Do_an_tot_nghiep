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
  formatCurrency,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import type {
  AdvisorOverviewResponse,
  AdvisorTabKey,
} from "@/types/advisor";

interface AdvisorOverviewTabProps {
  data: AdvisorOverviewResponse;
  onSelectTab: (tab: AdvisorTabKey) => void;
  onInspectProduct: (productId: string) => void;
  onAskAi: (question: string) => void;
  canUseAi: boolean;
}

export function AdvisorOverviewTab({
  data,
  onSelectTab,
  onInspectProduct,
  onAskAi,
  canUseAi,
}: AdvisorOverviewTabProps) {
  const revGrowth = formatGrowthDisplayVi(
    data.revenue_growth_pct,
    data.revenue_growth_status,
  );
  const marginDelta = formatMarginDeltaPpVi(data.margin_delta_pp);
  const canSeeCost = data.scope.cost_visibility === "VISIBLE";

  return (
    <div className="space-y-5" data-testid="advisor-panel-overview">
      {/* 4 Core Executive Summary Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card className="border-primary/20 bg-surface">
          <CardContent className="p-4">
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
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-4">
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
          </CardContent>
        </Card>

        {canSeeCost ? (
          <Card>
            <CardContent className="p-4">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-text-secondary">
                  Lãi gộp trong kỳ
                </span>
                <TrendingUp className="h-4 w-4 text-emerald-600" aria-hidden="true" />
              </div>
              <p className="mt-2 text-2xl font-bold tracking-tight tabular-nums text-on-surface">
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
            </CardContent>
          </Card>
        ) : (
          <Card>
            <CardContent className="p-4">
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
            </CardContent>
          </Card>
        )}

        <Card>
          <CardContent className="p-4">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-text-secondary">
                Tồn kho & hạn dùng ({formatDateVi(data.scope.inventory_as_of_date)})
              </span>
              <CalendarClock className="h-4 w-4 text-amber-600" aria-hidden="true" />
            </div>
            <p className="mt-2 text-2xl font-bold tracking-tight tabular-nums text-on-surface">
              {formatNumberVi(data.out_of_stock_products_count)} hết ·{" "}
              {formatNumberVi(data.low_stock_products_count)} sắp thiếu
            </p>
            <p className="mt-2 text-xs text-text-secondary">
              {data.has_lot_data ? (
                <>
                  <span className="font-medium text-red-700">
                    {formatNumberVi(data.expired_or_near_7d_lots_count)} lô
                  </span>{" "}
                  quá hạn/≤7 ngày • phủ lô{" "}
                  {data.lot_coverage_pct !== null
                    ? `${data.lot_coverage_pct.toFixed(1).replace(".", ",")}%`
                    : "0%"}
                </>
              ) : (
                <button
                  type="button"
                  onClick={() => onSelectTab("inventory")}
                  className="font-medium text-primary underline-offset-2 hover:underline"
                >
                  Chưa có thông tin hạn dùng — Bổ sung lô ngay
                </button>
              )}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Compact Health Summary (Reusing V5-P5, NO duplicate scoring engine) + Highlights */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-1">
          <CardHeader className="pb-2">
            <div className="flex items-center justify-between gap-2">
              <CardTitle className="flex items-center gap-1.5 text-sm">
                <Activity className="h-4 w-4 text-primary" aria-hidden="true" />
                <span>Sức khỏe doanh nghiệp</span>
              </CardTitle>
              <Link
                href={data.health_summary.detail_href}
                className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
              >
                <span>Chi tiết 6 trụ cột</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
            <CardDescription className="text-xs">
              Tái dùng trực tiếp từ hệ thống chấm điểm sức khỏe hiện có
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
                      <dd className="font-medium text-emerald-700">
                        {data.health_summary.strongest_pillar_vi}
                      </dd>
                    </div>
                  ) : null}
                  {data.health_summary.weakest_pillar_vi ? (
                    <div className="flex items-center justify-between gap-2">
                      <dt className="text-text-secondary">Cần cải thiện trước</dt>
                      <dd className="font-medium text-amber-700">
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
                  Cơ hội & rủi ro nổi bật kỳ này
                </CardTitle>
                <CardDescription className="text-xs">
                  Tổng hợp tự động từ số liệu bán hàng, tồn kho và lợi nhuận trong phạm vi
                </CardDescription>
              </div>
              {canUseAi ? (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    onAskAi(
                      "Tóm tắt tình hình kinh doanh kỳ này và những điểm đáng chú ý nhất?",
                    )
                  }
                  data-testid="advisor-overview-ask-ai-btn"
                >
                  <Sparkles className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                  <span>Hỏi AI tóm tắt kỳ này</span>
                </Button>
              ) : null}
            </div>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-4 pt-1 md:grid-cols-2">
            <div className="space-y-2 rounded-lg border border-emerald-200/70 bg-emerald-50/40 p-3">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-800">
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

            <div className="space-y-2 rounded-lg border border-amber-200/70 bg-amber-50/40 p-3">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-800">
                <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Điểm cần kiểm tra sớm</span>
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

      {/* Top 3-5 Priority Actions */}
      <Card>
        <CardHeader className="pb-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="text-sm">
                Việc ưu tiên nên làm trước
              </CardTitle>
              <CardDescription className="text-xs">
                Chọn một mặt hàng để xem toàn bộ căn cứ số liệu hoặc chuyển sang tab Việc nên làm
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
                          className="truncate text-left text-sm font-semibold text-on-surface hover:text-primary hover:underline"
                        >
                          {act.product_name}
                        </button>
                        <span className="text-xs text-text-muted">
                          ({act.category})
                        </span>
                      </div>
                      <p className="text-xs leading-relaxed text-text-secondary">
                        {act.summary_reason_vi}
                      </p>
                      {act.conflict_notes_vi.length > 0 ? (
                        <p className="text-xs font-medium text-amber-800">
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
            <div className="flex flex-wrap gap-2 pt-1">
              <button
                type="button"
                onClick={() => onSelectTab("sales")}
                className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
              >
                <TrendingUp className="h-3 w-3" aria-hidden="true" />
                <span>Mở Sức bán & xu hướng</span>
              </button>
              <button
                type="button"
                onClick={() => onSelectTab("inventory")}
                className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
              >
                <Boxes className="h-3 w-3" aria-hidden="true" />
                <span>Mở Tồn kho & hạn dùng</span>
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
