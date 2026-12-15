"use client";

import { useEffect, useRef } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ExternalLink,
  Plus,
  RefreshCw,
  Sparkles,
  X,
} from "lucide-react";
import {
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  formatGrowthDisplayVi,
  getActionBadgeVariant,
  getExpiryBucketTone,
  getSalesTierBadgeVariant,
} from "@/components/advisor/advisor-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  formatCompactVnd,
  formatCurrency,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import type { AdvisorItemDetailResponse } from "@/types/advisor";

interface AdvisorItemDrawerProps {
  open: boolean;
  loading: boolean;
  errorMsg: string;
  detail: AdvisorItemDetailResponse | null;
  canAdjustInventory: boolean;
  canUseAi: boolean;
  onClose: () => void;
  onRetry: () => void;
  onOpenLotModal: (productId: string) => void;
  onAskAiForItem: (productId: string, productName: string) => void;
}

export function AdvisorItemDrawer({
  open,
  loading,
  errorMsg,
  detail,
  canAdjustInventory,
  canUseAi,
  onClose,
  onRetry,
  onOpenLotModal,
  onAskAiForItem,
}: AdvisorItemDrawerProps) {
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);
  const prevFocusRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!open) return;
    prevFocusRef.current = document.activeElement as HTMLElement | null;
    closeBtnRef.current?.focus();
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      prevFocusRef.current?.focus?.();
    };
  }, [open, onClose]);

  if (!open) return null;

  const growth = detail
    ? formatGrowthDisplayVi(
        detail.sales.revenue_growth_pct,
        detail.sales.growth_status,
      )
    : null;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-950/40"
      role="dialog"
      aria-modal="true"
      aria-label="Chi tiết mặt hàng Cố vấn kinh doanh"
      data-testid="advisor-item-drawer"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="flex h-full w-full max-w-xl flex-col border-l border-border bg-surface shadow-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
          <div className="min-w-0">
            <h2 className="truncate text-base font-semibold text-on-surface">
              {detail ? detail.sales.product_name : "Chi tiết mặt hàng"}
            </h2>
            {detail ? (
              <p className="mt-0.5 text-xs text-text-secondary">
                {detail.sales.category} • {detail.scope.location_name} •{" "}
                {detail.scope.period_label_vi}
              </p>
            ) : null}
          </div>
          <button
            ref={closeBtnRef}
            type="button"
            onClick={onClose}
            aria-label="Đóng ngăn chi tiết mặt hàng"
            className="rounded-lg p-1.5 text-text-secondary hover:bg-neutral hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5 text-xs">
          {loading ? (
            <div className="space-y-3">
              <Skeleton className="h-24 w-full rounded-xl" />
              <Skeleton className="h-44 w-full rounded-xl" />
              <Skeleton className="h-32 w-full rounded-xl" />
            </div>
          ) : errorMsg ? (
            <div className="space-y-3 rounded-xl border border-red-200 bg-red-50 p-4 text-red-800">
              <div className="flex items-start gap-2">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{errorMsg}</span>
              </div>
              <Button size="sm" variant="outline" onClick={onRetry}>
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử tải lại</span>
              </Button>
            </div>
          ) : detail ? (
            <>
              {/* Recommendation Header */}
              <div className="space-y-2 rounded-xl border border-primary/20 bg-primary/5 p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge
                      variant={getActionBadgeVariant(
                        detail.recommendation.action_code,
                      )}
                    >
                      {detail.recommendation.action_label_vi}
                    </Badge>
                    <Badge
                      variant={getSalesTierBadgeVariant(detail.sales.sales_tier)}
                    >
                      {detail.sales.sales_tier_label_vi}
                    </Badge>
                  </div>
                  {canUseAi ? (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        onAskAiForItem(
                          detail.sales.product_id,
                          detail.sales.product_name,
                        )
                      }
                      data-testid="advisor-drawer-ask-ai-btn"
                    >
                      <Sparkles className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                      <span>Hỏi AI về mặt hàng này</span>
                    </Button>
                  ) : null}
                </div>
                <p className="leading-relaxed text-on-surface">
                  {detail.recommendation.summary_reason_vi}
                </p>
                {detail.recommendation.conflict_notes_vi.length > 0 ? (
                  <p className="font-medium text-amber-800">
                    Xung đột: {detail.recommendation.conflict_notes_vi.join(" ")}
                  </p>
                ) : null}
                <p className="text-text-secondary">
                  <strong>Bước tiếp theo:</strong>{" "}
                  {detail.recommendation.next_step_vi}
                </p>
              </div>

              {/* Key Metrics Grid */}
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                <div className="rounded-lg border border-border p-3">
                  <p className="text-[11px] text-text-secondary">Doanh thu kỳ</p>
                  <p className="mt-1 text-sm font-bold tabular-nums text-on-surface">
                    {formatCurrency(detail.sales.revenue_vnd)}
                  </p>
                  <p className="mt-0.5 text-[11px] text-text-muted">
                    {growth?.text}
                  </p>
                </div>
                <div className="rounded-lg border border-border p-3">
                  <p className="text-[11px] text-text-secondary">Sản lượng & đơn</p>
                  <p className="mt-1 text-sm font-bold tabular-nums text-on-surface">
                    {formatNumberVi(detail.sales.units_sold)}{" "}
                    {detail.sales.unit ?? ""}
                  </p>
                  <p className="mt-0.5 text-[11px] text-text-muted">
                    {formatNumberVi(detail.sales.distinct_orders)} đơn (
                    {detail.sales.order_penetration_pct !== null
                      ? `${detail.sales.order_penetration_pct.toFixed(1).replace(".", ",")}%`
                      : "—"}
                    )
                  </p>
                </div>
                <div className="rounded-lg border border-border p-3">
                  <p className="text-[11px] text-text-secondary">
                    Tồn khả dụng ({formatDateVi(detail.scope.inventory_as_of_date)})
                  </p>
                  <p className="mt-1 text-sm font-bold tabular-nums text-on-surface">
                    {detail.stock
                      ? `${formatNumberVi(detail.stock.sellable_quantity)} ${detail.sales.unit ?? ""}`.trim()
                      : "Chưa có sổ tồn"}
                  </p>
                  <p className="mt-0.5 text-[11px] text-text-muted">
                    {detail.stock?.estimated_days_of_cover !== null &&
                    detail.stock?.estimated_days_of_cover !== undefined
                      ? `Đủ bán ~${detail.stock.estimated_days_of_cover.toFixed(1).replace(".", ",")} ngày`
                      : "Chưa đủ nhịp bán"}
                  </p>
                </div>
              </div>

              {/* Profitability block (STRICTLY ONLY WHEN PERMITTED!) */}
              {detail.profitability ? (
                <div className="space-y-2 rounded-xl border border-border p-3.5">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="font-semibold text-on-surface">
                      Lãi gộp & biên lợi nhuận
                    </h3>
                    <Badge variant="neutral">
                      {detail.profitability.cost_basis_label_vi}
                    </Badge>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-xs">
                    <div>
                      <span className="text-text-secondary">Lãi gộp trong kỳ: </span>
                      <strong className="tabular-nums text-on-surface">
                        {detail.profitability.period_gross_profit_vnd !== null
                          ? formatCurrency(
                              detail.profitability.period_gross_profit_vnd,
                            )
                          : "Chưa đủ giá vốn"}
                      </strong>
                    </div>
                    <div>
                      <span className="text-text-secondary">Biên lãi gộp kỳ: </span>
                      <strong className="tabular-nums text-on-surface">
                        {detail.profitability.period_gross_margin_pct !== null
                          ? `${detail.profitability.period_gross_margin_pct.toFixed(1).replace(".", ",")}%`
                          : "—"}
                      </strong>
                    </div>
                    <div>
                      <span className="text-text-secondary">Giá bán danh mục: </span>
                      <span className="tabular-nums">
                        {detail.profitability.catalog_selling_price_vnd !== null
                          ? formatCurrency(
                              detail.profitability.catalog_selling_price_vnd,
                            )
                          : "—"}
                      </span>
                    </div>
                    <div>
                      <span className="text-text-secondary">Biên tham chiếu: </span>
                      <span className="tabular-nums">
                        {detail.profitability.reference_margin_pct !== null
                          ? `${detail.profitability.reference_margin_pct.toFixed(1).replace(".", ",")}%`
                          : "Chưa có giá gốc"}
                      </span>
                    </div>
                  </div>
                </div>
              ) : null}

              {/* Daily Trend Mini Chart */}
              {detail.daily_trend.length > 0 ? (
                <div className="space-y-2 rounded-xl border border-border p-3.5">
                  <h3 className="font-semibold text-on-surface">
                    Diễn biến doanh thu theo ngày
                  </h3>
                  <div className="h-[160px] w-full min-w-0">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={detail.daily_trend}>
                        <XAxis
                          dataKey="label"
                          tick={{ fontSize: 10, fill: "#64748b" }}
                          interval="preserveStartEnd"
                        />
                        <YAxis
                          tickFormatter={(v: number) => formatCompactVnd(v)}
                          tick={{ fontSize: 10, fill: "#64748b" }}
                          width={54}
                        />
                        <Tooltip
                          formatter={(v) => [
                            typeof v === "number"
                              ? formatCurrency(v)
                              : "Không phát sinh",
                            "Doanh thu",
                          ]}
                        />
                        <Line
                          type="linear"
                          dataKey="revenue_vnd"
                          stroke="#2563eb"
                          strokeWidth={2}
                          dot={false}
                          connectNulls={false}
                          isAnimationActive={false}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              ) : null}

              {/* Lots & Expiry List */}
              <div className="space-y-2 rounded-xl border border-border p-3.5">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="font-semibold text-on-surface">
                    Lô hàng & hạn sử dụng ({detail.lots.length} lô)
                  </h3>
                  {canAdjustInventory &&
                  detail.stock &&
                  detail.stock.on_hand_quantity > 0 ? (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => onOpenLotModal(detail.sales.product_id)}
                    >
                      <Plus className="h-3 w-3" aria-hidden="true" />
                      <span>Gắn lô</span>
                    </Button>
                  ) : null}
                </div>
                {detail.lots.length === 0 ? (
                  <p className="text-text-secondary">
                    Chưa có lô/hạn dùng cho mặt hàng này (
                    {detail.stock
                      ? `${formatNumberVi(detail.stock.untracked_stock_units)} đơn vị tồn chưa gắn lô`
                      : "không có tồn"}
                    ).
                  </p>
                ) : (
                  <div className="divide-y divide-border">
                    {detail.lots.map((lt) => {
                      const tone = getExpiryBucketTone(lt.expiry_bucket);
                      return (
                        <div
                          key={lt.public_id}
                          className="flex items-center justify-between gap-2 py-2 first:pt-0 last:pb-0"
                        >
                          <div>
                            <div className="flex items-center gap-1.5">
                              <span className="font-mono font-semibold text-on-surface">
                                {lt.lot_code}
                              </span>
                              <Badge
                                variant={
                                  tone === "danger"
                                    ? "danger"
                                    : tone === "warning"
                                      ? "warning"
                                      : tone === "success"
                                        ? "success"
                                        : "neutral"
                                }
                              >
                                {lt.expiry_bucket_label_vi}
                              </Badge>
                            </div>
                            <p className="text-[11px] text-text-muted">
                              {lt.location_name} • HSD:{" "}
                              {lt.expiry_date
                                ? formatDateVi(lt.expiry_date)
                                : "Không gắn hạn"}
                            </p>
                          </div>
                          <span className="font-semibold tabular-nums">
                            {formatNumberVi(lt.remaining_quantity)}{" "}
                            {lt.unit ?? ""}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* Cross-links to Existing Pages */}
              <div className="flex flex-wrap gap-2 pt-1">
                {detail.cross_links.products ? (
                  <Link
                    href={detail.cross_links.products}
                    prefetch={false}
                    className="inline-flex items-center gap-1 rounded-lg border border-border bg-surface-subtle px-2.5 py-1.5 text-xs font-medium text-on-surface hover:bg-neutral"
                  >
                    <span>Mở trong Sản phẩm</span>
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </Link>
                ) : null}
                {detail.cross_links.inventory ? (
                  <Link
                    href={detail.cross_links.inventory}
                    prefetch={false}
                    className="inline-flex items-center gap-1 rounded-lg border border-border bg-surface-subtle px-2.5 py-1.5 text-xs font-medium text-on-surface hover:bg-neutral"
                  >
                    <span>Mở Sổ kho</span>
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </Link>
                ) : null}
                {detail.cross_links.reports ? (
                  <Link
                    href={detail.cross_links.reports}
                    prefetch={false}
                    className="inline-flex items-center gap-1 rounded-lg border border-border bg-surface-subtle px-2.5 py-1.5 text-xs font-medium text-on-surface hover:bg-neutral"
                  >
                    <span>Mở Báo cáo</span>
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </Link>
                ) : null}
                {detail.cross_links.decisions ? (
                  <Link
                    href={detail.cross_links.decisions}
                    prefetch={false}
                    className="inline-flex items-center gap-1 rounded-lg border border-border bg-surface-subtle px-2.5 py-1.5 text-xs font-medium text-on-surface hover:bg-neutral"
                  >
                    <span>Hỗ trợ quyết định</span>
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </Link>
                ) : null}
              </div>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
