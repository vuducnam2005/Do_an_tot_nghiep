"use client";

import {
  AlertOctagon,
  Award,
  Flame,
  Truck,
} from "lucide-react";
import { formatQuantity } from "@/components/decisions/policy-helpers";
import { Skeleton } from "@/components/ui/skeleton";
import { formatCompactVnd } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { PolicyBoardResponse, PolicyLane } from "@/types/policy-board";

interface PolicyCommandKpisProps {
  board: PolicyBoardResponse | null;
  activeLane: PolicyLane | null;
  onSelectLane: (lane: PolicyLane | null) => void;
  onOpenOutcomes: () => void;
}

/** 4 color-coded Executive KPI cards designed to convey chain-wide decision impact in 3 seconds. */
export function PolicyCommandKpis({
  board,
  activeLane,
  onSelectLane,
  onOpenOutcomes,
}: PolicyCommandKpisProps) {
  if (!board) {
    return (
      <section
        aria-label="Đang tải tổng quan quyết định"
        className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4"
      >
        {[0, 1, 2, 3].map((idx) => (
          <Skeleton key={idx} className="h-28 w-full rounded-xl" />
        ))}
      </section>
    );
  }

  const kpis = board.kpis;
  const urgentCount = kpis.stockout_count;
  const revAtRisk = kpis.revenue_at_risk_vnd ?? 0;
  const transferCount = kpis.zero_cost_transfer_count ?? (board.lane_counts.TRANSFER ?? 0);
  const capitalSaved = kpis.zero_cost_capital_saved_vnd ?? null;
  const clearancePriceCount =
    kpis.clearance_and_price_count ??
    ((board.lane_counts.CLEAR_STOCK ?? 0) + (board.lane_counts.REVIEW_PRICE ?? 0));
  const clearanceSalvage = kpis.clearance_salvage_vnd ?? 0;
  const executedCount = kpis.executed_recent_count ?? 0;
  const executedValue = kpis.executed_protected_vnd ?? 0;

  return (
    <section
      aria-label="Chỉ số tổng quan quyết định"
      data-testid="policy-command-kpis"
      className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4"
    >
      {/* 1. Urgent Stockout & Revenue at Risk */}
      <button
        type="button"
        data-testid="kpi-urgent-restock"
        onClick={() => onSelectLane(activeLane === "RESTOCK" ? null : "RESTOCK")}
        className={cn(
          "group flex min-w-0 cursor-pointer flex-col justify-between rounded-xl border border-l-4 border-border border-l-rose-600 bg-surface p-4 text-left shadow-[0_1px_3px_rgba(16,42,67,0.05)] transition-all hover:border-rose-300 hover:bg-rose-50/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
          activeLane === "RESTOCK" && "border-rose-400 bg-rose-50/60",
        )}
      >
        <div className="flex items-start justify-between gap-2">
          <span className="text-xs font-semibold uppercase tracking-wide text-rose-700">
            Cần bù hàng khẩn
          </span>
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-rose-100 text-rose-700">
            <AlertOctagon className="h-4 w-4" aria-hidden="true" />
          </span>
        </div>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="text-2xl font-bold text-on-surface tabular-nums">
            {formatQuantity(urgentCount)}
          </span>
          <span className="text-xs font-medium text-text-secondary">
            mặt hàng ({formatQuantity(kpis.stockout_critical_count)} rất gấp)
          </span>
        </div>
        <p className="mt-1.5 text-xs font-semibold text-rose-700 tabular-nums">
          {revAtRisk > 0
            ? `Bảo vệ ~${formatCompactVnd(revAtRisk)} doanh thu`
            : "Tồn kho đang trong ngưỡng kiểm soát"}
        </p>
      </button>

      {/* 2. Zero-Cost Internal Transfers */}
      <button
        type="button"
        data-testid="kpi-zero-cost-transfer"
        onClick={() => onSelectLane(activeLane === "TRANSFER" ? null : "TRANSFER")}
        className={cn(
          "group flex min-w-0 cursor-pointer flex-col justify-between rounded-xl border border-l-4 border-border border-l-blue-600 bg-surface p-4 text-left shadow-[0_1px_3px_rgba(16,42,67,0.05)] transition-all hover:border-blue-300 hover:bg-blue-50/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
          activeLane === "TRANSFER" && "border-blue-400 bg-blue-50/60",
        )}
      >
        <div className="flex items-start justify-between gap-2">
          <span className="text-xs font-semibold uppercase tracking-wide text-blue-700">
            Điều chuyển 0 ₫ ngay
          </span>
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-blue-100 text-blue-700">
            <Truck className="h-4 w-4" aria-hidden="true" />
          </span>
        </div>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="text-2xl font-bold text-on-surface tabular-nums">
            {formatQuantity(transferCount)}
          </span>
          <span className="text-xs font-medium text-text-secondary">
            mặt hàng sẵn Kho tổng / Cơ sở dư
          </span>
        </div>
        <p className="mt-1.5 text-xs font-semibold text-blue-700 tabular-nums">
          {board.cost_visible && capitalSaved !== null && capitalSaved > 0
            ? `Tiết kiệm ~${formatCompactVnd(capitalSaved)} tiền nhập mới`
            : "Chi mua mới 0 ₫ · Cân đối toàn chuỗi"}
        </p>
      </button>

      {/* 3. Clearance & Thin-Margin Price Fixes */}
      <button
        type="button"
        data-testid="kpi-clearance-price"
        onClick={() => onSelectLane(activeLane === "CLEAR_STOCK" ? null : "CLEAR_STOCK")}
        className={cn(
          "group flex min-w-0 cursor-pointer flex-col justify-between rounded-xl border border-l-4 border-border border-l-amber-500 bg-surface p-4 text-left shadow-[0_1px_3px_rgba(16,42,67,0.05)] transition-all hover:border-amber-300 hover:bg-amber-50/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
          (activeLane === "CLEAR_STOCK" || activeLane === "REVIEW_PRICE") &&
            "border-amber-400 bg-amber-50/60",
        )}
      >
        <div className="flex items-start justify-between gap-2">
          <span className="text-xs font-semibold uppercase tracking-wide text-amber-800">
            Xả cận hạn &amp; Sửa giá lỗ
          </span>
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-amber-100 text-amber-800">
            <Flame className="h-4 w-4" aria-hidden="true" />
          </span>
        </div>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="text-2xl font-bold text-on-surface tabular-nums">
            {formatQuantity(clearancePriceCount)}
          </span>
          <span className="text-xs font-medium text-text-secondary">
            mục cần xử lý biên lãi &amp; hạn dùng
          </span>
        </div>
        <p className="mt-1.5 text-xs font-semibold text-amber-800 tabular-nums">
          {clearanceSalvage > 0
            ? `Thu hồi / chặn thất thoát ~${formatCompactVnd(clearanceSalvage)}`
            : "Giữ dòng tiền quay vòng khỏe"}
        </p>
      </button>

      {/* 4. Executed ROI Scoreboard Summary */}
      <button
        type="button"
        data-testid="kpi-executed-roi"
        onClick={onOpenOutcomes}
        className="group flex min-w-0 cursor-pointer flex-col justify-between rounded-xl border border-l-4 border-border border-l-emerald-600 bg-surface p-4 text-left shadow-[0_1px_3px_rgba(16,42,67,0.05)] transition-all hover:border-emerald-300 hover:bg-emerald-50/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
      >
        <div className="flex items-start justify-between gap-2">
          <span className="text-xs font-semibold uppercase tracking-wide text-emerald-700">
            Hiệu quả đã thực thi (30 ngày)
          </span>
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-emerald-100 text-emerald-700">
            <Award className="h-4 w-4" aria-hidden="true" />
          </span>
        </div>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="text-2xl font-bold text-on-surface tabular-nums">
            {formatQuantity(executedCount)}
          </span>
          <span className="text-xs font-medium text-text-secondary">quyết định đã hoàn tất</span>
        </div>
        <p className="mt-1.5 text-xs font-semibold text-emerald-700 tabular-nums">
          {executedValue > 0
            ? `Giá trị vận hành ~${formatCompactVnd(executedValue)} · Xem bảng điểm →`
            : "Xem bảng điểm ROI tự động →"}
        </p>
      </button>
    </section>
  );
}
