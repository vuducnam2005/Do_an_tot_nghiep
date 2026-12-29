"use client";

import { ArrowRight } from "lucide-react";
import {
  getExecutionStatusMeta,
  getPlanStatusMeta,
} from "@/components/replenishment/replenishment-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FILTER_CONTROL } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import { formatCostVnd, formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import type { ReplenishmentPlansListResponse } from "@/types/replenishment";

export function ReplenishmentPlansList({
  plans,
  loading,
  error,
  status,
  onStatus,
  onRetry,
  onOpen,
}: {
  plans: ReplenishmentPlansListResponse | null;
  loading: boolean;
  error: string;
  status: string;
  onStatus: (next: string) => void;
  onRetry: () => void;
  onOpen: (planId: string) => void;
}) {
  return (
    <section data-testid="replenishment-plans-list-card" aria-label="Kế hoạch đã lưu" className="space-y-3">
      <select
        value={status}
        onChange={(event) => onStatus(event.target.value)}
        aria-label="Trạng thái kế hoạch"
        className={`${FILTER_CONTROL} w-full sm:w-52`}
      >
        <option value="">Tất cả trạng thái</option>
        <option value="DRAFT">Bản nháp</option>
        <option value="PENDING_APPROVAL">Chờ duyệt</option>
        <option value="APPROVED">Đã duyệt</option>
        <option value="REJECTED">Đã từ chối</option>
      </select>
      {loading ? (
        <div className="space-y-2.5" aria-label="Đang tải danh sách kế hoạch">
          <Skeleton className="h-16 w-full rounded-xl" />
          <Skeleton className="h-16 w-full rounded-xl" />
        </div>
      ) : error ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-danger-border bg-danger-bg px-4 py-3 text-sm text-danger-text"
        >
          {error}
          <Button size="sm" variant="outline" onClick={onRetry}>
            Thử lại
          </Button>
        </div>
      ) : !plans || plans.items.length === 0 ? (
        <p className="rounded-xl border border-border bg-surface py-10 text-center text-sm text-text-secondary">
          Chưa có kế hoạch nào.
        </p>
      ) : (
        <ul className="divide-y divide-border rounded-xl border border-border bg-surface px-4 sm:px-5">
          {plans.items.map((item) => {
            const state = getPlanStatusMeta(item.status);
            const documents = getExecutionStatusMeta(item.execution_status);
            return (
              <li
                key={item.plan_id}
                data-testid={`plan-row-${item.plan_code}`}
                className="flex flex-col gap-3 py-3.5 md:flex-row md:items-center md:justify-between"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-sm font-semibold text-on-surface">{item.title}</p>
                    <Badge variant={state.variant}>{state.label}</Badge>
                    {item.execution_status === "DRAFTS_CREATED" ? (
                      <Badge variant={documents.variant}>Đã tạo phiếu nháp</Badge>
                    ) : null}
                    {item.is_snapshot_stale ? <Badge variant="warning">Số liệu đã cũ</Badge> : null}
                  </div>
                  <p className="mt-0.5 text-xs text-text-secondary">
                    {item.plan_code} · {item.target_location_name ?? "Tất cả chi nhánh"} ·{" "}
                    {formatDateTimeVi(item.created_at)}
                  </p>
                </div>
                <div className="flex items-center justify-between gap-4">
                  <p className="text-sm text-on-surface tabular-nums md:text-right">
                    Chuyển {formatNumberVi(item.recommended_transfer_base_qty)} · Mua{" "}
                    {formatNumberVi(item.recommended_buy_base_qty)}
                    {item.estimated_total_buy_cost_vnd !== null ? (
                      <span className="block text-xs text-text-secondary">
                        {formatCostVnd(item.estimated_total_buy_cost_vnd)}
                      </span>
                    ) : null}
                  </p>
                  <Button
                    size="sm"
                    variant="outline"
                    data-testid={`open-plan-detail-${item.plan_code}`}
                    onClick={() => onOpen(item.plan_id)}
                  >
                    {item.status === "PENDING_APPROVAL" ? "Xem & duyệt" : "Xem chi tiết"}
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
