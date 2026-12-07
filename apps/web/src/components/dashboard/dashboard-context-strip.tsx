"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  CalendarRange,
  CheckCircle2,
  Clock,
  Database,
  Info,
  Layers,
  ShieldCheck,
} from "lucide-react";
import {
  countInclusiveCalendarDays,
  type DashboardFilterState,
  stripRawSnapshotIdsVi,
} from "@/components/dashboard/dashboard-helpers";
import {
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { mapSourceLayerLabel } from "@/lib/plain-language";
import type { BusinessAnalyticsResponse } from "@/types/dashboard";
import {
  getFreshnessSlaDisplay,
  type QualityOverviewResponse,
} from "@/types/quality";
import type { TenantContextResponse } from "@/types/tenant";

export interface DashboardContextStripProps {
  analytics: BusinessAnalyticsResponse | null;
  ordersCount?: number | null;
  appliedFilters: DashboardFilterState;
  canViewLakehouse: boolean;
  canViewDataQuality: boolean;
  qualityOverview: QualityOverviewResponse | null;
  tenantCtx: TenantContextResponse | null;
  lastUiRefreshedAt: string;
  uiRefreshDurationMs: number | null;
  isRefreshing: boolean;
  forecastReadyLabel?: string | null;
  onOpenTechInfo?: () => void;
}

export function DashboardContextStrip({
  analytics,
  ordersCount = null,
  appliedFilters,
  canViewLakehouse,
  canViewDataQuality,
  qualityOverview,
  tenantCtx,
  lastUiRefreshedAt,
  uiRefreshDurationMs,
  isRefreshing,
  forecastReadyLabel,
  onOpenTechInfo,
}: DashboardContextStripProps) {
  const [techInfoOpen, setTechInfoOpen] = useState(false);
  const popoverRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!techInfoOpen) {
      return;
    }
    const onPointerDown = (event: MouseEvent) => {
      if (
        popoverRef.current &&
        event.target instanceof Node &&
        !popoverRef.current.contains(event.target)
      ) {
        setTechInfoOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setTechInfoOpen(false);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [techInfoOpen]);

  if (!analytics) {
    return null;
  }

  const effectiveStart =
    appliedFilters.startDate || analytics.available_date_range?.start_date || "";
  const effectiveEnd =
    appliedFilters.endDate || analytics.available_date_range?.end_date || "";
  const dayCount = countInclusiveCalendarDays(effectiveStart, effectiveEnd);
  const categoryCount = analytics.available_categories.length;
  const productCount = analytics.product_breakdown.length;
  const slaDisplay = qualityOverview
    ? getFreshnessSlaDisplay(qualityOverview.freshness.sla_status)
    : null;
  const passRatePct = qualityOverview?.same_batch_pass_rate_pct ?? null;
  const safeForecastLabel = stripRawSnapshotIdsVi(forecastReadyLabel);

  return (
    <section
      aria-label="Ngữ cảnh dữ liệu tổng quan"
      data-testid="dashboard-context-strip"
      className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1.5 rounded-xl border border-border bg-surface px-4 py-2 text-xs shadow-[0_1px_2px_rgba(16,42,67,0.03)]"
    >
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-text-secondary">
        {/* 1. Kỳ dữ liệu & số ngày */}
        <span className="inline-flex items-center gap-1.5 tabular-nums">
          <CalendarRange
            className="h-3.5 w-3.5 shrink-0 text-primary"
            aria-hidden="true"
          />
          <strong className="font-semibold text-on-surface">
            {effectiveStart && effectiveEnd
              ? `${formatDateVi(effectiveStart)} – ${formatDateVi(effectiveEnd)}`
              : "Toàn bộ kỳ dữ liệu"}
          </strong>
          {dayCount !== null ? (
            <span className="text-text-muted">
              ({formatNumberVi(dayCount)} ngày)
            </span>
          ) : null}
        </span>

        <span className="hidden text-border-strong sm:inline" aria-hidden="true">
          ·
        </span>

        {/* 2. Quy mô đơn & dòng giao dịch */}
        <span className="inline-flex items-center gap-1.5 tabular-nums">
          <Database
            className="h-3.5 w-3.5 shrink-0 text-secondary"
            aria-hidden="true"
          />
          {typeof ordersCount === "number" ? (
            <>
              <strong className="font-semibold text-on-surface">
                {formatNumberVi(ordersCount)} đơn
              </strong>
              <span className="text-text-muted">·</span>
            </>
          ) : null}
          <span>
            <strong className="font-semibold text-on-surface">
              {formatNumberVi(analytics.total_records)}
            </strong>{" "}
            dòng giao dịch
          </span>
        </span>

        <span className="hidden text-border-strong md:inline" aria-hidden="true">
          ·
        </span>

        {/* 3. Số mặt hàng & danh mục */}
        <span className="inline-flex items-center gap-1 tabular-nums">
          <strong className="font-semibold text-on-surface">
            {formatNumberVi(productCount)}
          </strong>
          <span>mặt hàng</span>
          <span className="text-text-muted">·</span>
          <strong className="font-semibold text-on-surface">
            {formatNumberVi(categoryCount)}
          </strong>
          <span>danh mục</span>
        </span>

        <span className="hidden text-border-strong lg:inline" aria-hidden="true">
          ·
        </span>

        {/* 4. Chất lượng hợp lệ & trạng thái sẵn sàng */}
        <span className="inline-flex items-center gap-1.5 tabular-nums">
          {passRatePct !== null ? (
            <>
              <ShieldCheck
                className="h-3.5 w-3.5 shrink-0 text-secondary"
                aria-hidden="true"
              />
              <strong className="font-semibold text-success-text">
                Hợp lệ{" "}
                {passRatePct.toLocaleString("vi-VN", {
                  minimumFractionDigits: 1,
                  maximumFractionDigits: 1,
                })}
                %
              </strong>
            </>
          ) : (
            <>
              <CheckCircle2
                className="h-3.5 w-3.5 shrink-0 text-success-text"
                aria-hidden="true"
              />
              <span className="font-medium text-success-text">
                {isRefreshing ? "Đang cập nhật..." : "Sẵn sàng truy vấn"}
              </span>
            </>
          )}
          {safeForecastLabel ? (
            <span className="hidden text-text-muted xl:inline">
              · {safeForecastLabel}
            </span>
          ) : null}
        </span>
      </div>

      {/* 5. Popover Chi tiết nguồn */}
      <div ref={popoverRef} className="relative shrink-0">
        <button
          type="button"
          data-testid="dashboard-tech-context-btn"
          aria-expanded={techInfoOpen}
          onClick={() => {
            const nextOpen = !techInfoOpen;
            setTechInfoOpen(nextOpen);
            if (nextOpen && onOpenTechInfo) {
              onOpenTechInfo();
            }
          }}
          className="inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-lg border border-border bg-neutral/80 px-2.5 text-xs font-medium text-text-secondary transition-colors hover:border-primary/40 hover:bg-primary-soft/40 hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>Chi tiết nguồn</span>
        </button>

        {techInfoOpen ? (
          <div
            role="dialog"
            aria-label="Chi tiết nguồn và đồng bộ dữ liệu"
            className="absolute right-0 top-full z-40 mt-1.5 w-80 max-w-[90vw] space-y-2 rounded-xl border border-border bg-surface p-3.5 text-xs shadow-lg"
          >
            <p className="font-semibold text-on-surface">
              Chi tiết nguồn &amp; Mốc cập nhật
            </p>
            <div className="space-y-1.5 text-text-secondary">
              <p className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5">
                  <Layers
                    className="h-3.5 w-3.5 shrink-0 text-secondary"
                    aria-hidden="true"
                  />
                  <span>Nguồn phân tích:</span>
                </span>
                <strong className="text-on-surface">
                  {canViewLakehouse ? (
                    <Link
                      href="/ops?section=lakehouse&tab=flow"
                      data-testid="dashboard-source-lineage-link"
                      onClick={() => setTechInfoOpen(false)}
                      className="text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                    >
                      {mapSourceLayerLabel(analytics.source_layer)}
                    </Link>
                  ) : (
                    mapSourceLayerLabel(analytics.source_layer)
                  )}
                </strong>
              </p>

              <p className="flex items-center justify-between gap-2 tabular-nums">
                <span className="inline-flex items-center gap-1.5">
                  <Clock
                    className="h-3.5 w-3.5 shrink-0 text-primary"
                    aria-hidden="true"
                  />
                  <span>Công bố dữ liệu:</span>
                </span>
                <strong className="text-on-surface">
                  {analytics.updated_at
                    ? formatDateTimeVi(analytics.updated_at)
                    : "Chưa ghi nhận"}
                </strong>
              </p>

              {canViewDataQuality && slaDisplay ? (
                <p className="flex items-center justify-between gap-2">
                  <span>Độ mới theo chuẩn:</span>
                  <Link
                    href="/data-quality?tab=freshness"
                    data-testid="dashboard-d03-freshness-badge"
                    onClick={() => setTechInfoOpen(false)}
                    className="font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                  >
                    {slaDisplay.shortLabel}
                  </Link>
                </p>
              ) : null}

              {safeForecastLabel ? (
                <p className="flex items-center justify-between gap-2">
                  <span>Trạng thái dự báo:</span>
                  <strong className="text-on-surface">{safeForecastLabel}</strong>
                </p>
              ) : null}

              {tenantCtx ? (
                <p
                  data-testid="dashboard-tenant-scope-banner"
                  className="border-t border-border/70 pt-1.5"
                >
                  Đơn vị:{" "}
                  <strong className="text-on-surface">
                    {tenantCtx.active_tenant.tenant_name}
                  </strong>{" "}
                  · {tenantCtx.active_workspace.workspace_name}
                </p>
              ) : null}

              {lastUiRefreshedAt ? (
                <p className="border-t border-border pt-1.5 text-[11px] text-text-muted tabular-nums">
                  Trình duyệt tải lúc: {formatDateTimeVi(lastUiRefreshedAt)}
                  {typeof uiRefreshDurationMs === "number"
                    ? ` (${formatNumberVi(uiRefreshDurationMs)} ms)`
                    : ""}
                  . Thời điểm tải giao diện tách biệt với thời điểm công bố dữ liệu.
                </p>
              ) : null}
            </div>
          </div>
        ) : null}
      </div>
    </section>
  );
}
